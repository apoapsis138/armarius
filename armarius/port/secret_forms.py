"""The forms for a character's Secrets, which only their storyguide writes: one
added, changed, split by its paragraphs or deleted.

No Diary words here say anything of a Secret but that there is one."""

from __future__ import annotations

import re
import secrets
from collections.abc import Mapping
from dataclasses import dataclass, replace
from textwrap import shorten
from typing import Final

from ..catalog import Catalog
from ..commands import Applied, Put
from ..records import Character, Secret
from ..seats import FIELDS, Viewer
from ..store import SagaReads, StoreError
from .biography import FORMATTING
from .creation import Subject, called, run_by
from .description import secret_name
from .entry_choices import Asking
from .forms import Act, Answer, Asked, FormRequest, Told
from .sheet import SectionView

_BETWEEN_PARAGRAPHS: Final = re.compile(r"\n[ \t]*\n")
#: How many letters of each paragraph are shown before a Secret is split.
_MOST_SHOWN: Final = 60


def _fresh_id() -> str:
    return f"secret-{secrets.token_hex(12)}"


def _paragraphs(secret: Secret) -> list[str]:
    parts = _BETWEEN_PARAGRAPHS.split(secret.text)
    return [part.strip() for part in parts if part.strip()]


def _held(found: Subject, secret_id: str) -> Secret | None:
    held = found.character.secrets
    return next((each for each in held if each.id == secret_id), None)


def _put(found: Subject, secret_id: str, made: tuple[Secret, ...], did: str) -> Put:
    """`made` in the place of the Secret with that id."""
    who = found.character
    kept = tuple(
        new
        for each in who.secrets
        for new in (made if each.id == secret_id else (each,))
    )
    return _keeping(found, kept, did)


def _keeping(found: Subject, kept: tuple[Secret, ...], did: str) -> Put:
    who = found.character
    return Put(
        actor=found.actor,
        read=found.read,
        record=replace(who, secrets=kept),
        words=f"A Secret of {called(found.seen)}'s was {did}.",
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class SecretForm:
    """A Secret of theirs, changed or new."""

    character_id: str
    #: The one to change; empty for a new one.
    secret_id: str = ""

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = run_by(saga, viewer, self.character_id, catalog)
        before = _held(found, self.secret_id) if found else None
        if found is None or (self.secret_id and before is None):
            return None
        start = before or Secret(id=_fresh_id(), title="", text="")

        def answered(given: Mapping[str, Answer]) -> tuple[Asking, Secret]:
            asking = Asking(found.context, given)
            title = asking.words(
                "title",
                "Title",
                start.title,
                note="A few words: what the list shows.",
            )
            text = asking.long_words(
                "text",
                "Secret",
                start.text,
                f"Only the storyguide reads this until it is revealed. {FORMATTING}",
            )
            if not text.strip():
                asking.wrong("Say what the Secret is.")
            return asking, replace(start, title=title, text=text)

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, _ = answered(given)
            return Asked(questions=tuple(asking.questions), problem=asking.problem)

        def build(answers: Mapping[str, Answer]) -> Put:
            _, made = answered(answers)
            if before is None:
                return _keeping(found, (*found.character.secrets, made), "added")
            return _put(found, before.id, (made,), "changed")

        return FormRequest(
            title=f"Edit Secret of {called(found.seen)}" if before else "Add a Secret",
            asks=asks,
            build=build,
            confirm="Save" if before else "Add",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteSecretForm:
    character_id: str
    secret_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = run_by(saga, viewer, self.character_id, catalog)
        gone = _held(found, self.secret_id) if found else None
        if found is None or gone is None:
            return None
        says = f"Delete {secret_name(gone)}?"
        return FormRequest(
            title="Are you sure?",
            asks=lambda _: Asked(questions=(), says=says),
            build=lambda _: _put(found, gone.id, (), "deleted"),
            confirm="Delete",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class SplitSecretForm:
    """Whether to make a Secret of several paragraphs one for each of them."""

    character_id: str
    secret_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = run_by(saga, viewer, self.character_id, catalog)
        whole = _held(found, self.secret_id) if found else None
        if found is None or whole is None or len(parts := _paragraphs(whole)) < 2:
            return None
        title = "Split by Paragraph"
        shown = "\n".join(
            f"{at}. {shorten(part, _MOST_SHOWN, placeholder='…')}"
            for at, part in enumerate(parts, start=1)
        )
        says = (
            f"Split {secret_name(whole)} into {len(parts)} secrets, one for each "
            f"paragraph?\n\n{shown}"
        )
        first, *others = parts

        def build(_: Mapping[str, Answer]) -> Put:
            made = (
                replace(whole, text=first),
                *(replace(whole, id=_fresh_id(), title="", text=t) for t in others),
            )
            return _put(found, whole.id, made, "split by its paragraphs")

        def done(_answers: Mapping[str, Answer], _: Applied) -> Told:
            words = f"Split into {len(parts)} secrets: give each a title with Edit."
            return Told(title=title, words=words)

        return FormRequest(
            title=title,
            asks=lambda _: Asked(questions=(), says=says),
            build=build,
            confirm="Split",
            done=done,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class RevealSecretForm:
    """Whether to let the players read a Secret, or to hide it again."""

    character_id: str
    secret_id: str
    reveal: bool

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = run_by(saga, viewer, self.character_id, catalog)
        held = _held(found, self.secret_id) if found else None
        if (
            found is None
            or held is None
            or self.reveal == (held.revealed_year is not None)
        ):
            return None
        name, who = secret_name(held), found.character
        if self.reveal:
            title, confirm, did = "Reveal the Secret", "Reveal", "revealed"
            says = (
                f"Reveal {name} to the players? It shows in {called(found.seen)}'s "
                "Known section."
            )
            if not FIELDS[Character].shown(who):
                says += (
                    f" They don't know of {called(found.seen)} yet, so it shows only once "
                    "that is revealed too."
                )
            told = f"Revealed {name}."
        else:
            title, confirm, did = "Hide the Secret Again", "Hide", "hidden again"
            says = f"Hide {name} from the players again?"
            told = f"{name} is the storyguide's again."

        def build(_: Mapping[str, Answer]) -> Put:
            if not self.reveal:
                made = replace(held, revealed_year=None, revealed_season=None)
                return _put(found, held.id, (made,), did)
            try:
                # The season it is as they agree, not as they were asked.
                now = saga.info()
            except StoreError:
                # Nothing can be saved, and the writer says why.
                now = found.context.saga
            made = replace(held, revealed_year=now.year, revealed_season=now.season)
            return _put(found, held.id, (made,), did)

        return FormRequest(
            title=title,
            asks=lambda _: Asked(questions=(), says=says),
            build=build,
            confirm=confirm,
            done=lambda _answers, _: Told(title=title, words=told),
        )


#: What may be done with a Secret, in the order it is offered.
_ORDER: Final = ("Edit", "Delete", "Reveal", "Hide Again", "Split")


def with_secret_acts(found: Subject, listed: SectionView) -> SectionView:
    """All their Secrets, which are listed for their storyguide alone, with
    what may be done with each."""
    id = found.character.id

    def acts(secret: Secret) -> tuple[Act, ...]:
        edit = SecretForm(character_id=id, secret_id=secret.id)
        delete = DeleteSecretForm(character_id=id, secret_id=secret.id)
        split = SplitSecretForm(character_id=id, secret_id=secret.id)
        hidden = secret.revealed_year is None
        turn = RevealSecretForm(character_id=id, secret_id=secret.id, reveal=hidden)
        return (
            Act(label="Edit", form=edit),
            Act(label="Delete", form=delete),
            Act(label="Reveal" if hidden else "Hide Again", form=turn),
            *(
                (Act(label="Split", form=split),)
                if len(_paragraphs(secret)) > 1
                else ()
            ),
        )

    of = {secret.id: acts(secret) for secret in found.character.secrets}
    add = Act(label="Add", form=SecretForm(character_id=id), in_full="Add a Secret")
    entries = tuple(replace(entry, acts=of[entry.key]) for entry in listed.entries)
    offered = {act.label for entry in entries for act in entry.acts}
    return replace(
        listed,
        entries=entries,
        acts=(add,),
        entry_acts=tuple(label for label in _ORDER if label in offered),
    )
