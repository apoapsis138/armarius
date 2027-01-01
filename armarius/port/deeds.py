"""The form that notes a deed for a character's Reputations (DE pp. 386-387)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Final

from ..catalog import Catalog
from ..commands import NoteDeed
from ..commands.character_command import told_in_a_line
from ..records import Reputation
from ..rules import (
    DeedFor,
    HeldReputation,
    NotedDeed,
    RuleContext,
    StartsReputation,
    highest_reputations,
    next_reputation_xp,
    note_deed,
    past_most_reputations,
    replaced_by,
    reputation_score,
    reputation_types,
)
from ..seats import Viewer
from ..store import SagaReads
from .creation import signed
from .description import type_name
from .entry_choices import Asking
from .forms import Answer, Asked, FormRequest
from .subject import run_by

#: Starts no other answer, as no type of Reputation starts with a space.
_NEW: Final = " new"
_GENERAL: Final = " general "

_COUNTED: Final = {2: "two", 3: "three", 4: "four", 5: "five"}


@dataclass(frozen=True, slots=True, kw_only=True)
class NoteDeedForm:
    """What they did before people who will talk of it."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = run_by(saga, viewer, self.character_id, catalog)
        if found is None:
            return None

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, _, _, says = _answered(found.context, given)
            return Asked(
                questions=tuple(asking.questions), says=says, problem=asking.problem
            )

        def build(answers: Mapping[str, Answer]) -> NoteDeed:
            _, to, deed, _ = _answered(found.context, answers)
            assert to is not None  # `asks` found nothing wrong with them
            return NoteDeed(
                actor=found.actor,
                read=found.read,
                character_id=self.character_id,
                deed=deed,
                to=to,
            )

        return FormRequest(title="Note a Deed", asks=asks, build=build, confirm="Note")


def _answered(
    context: RuleContext, given: Mapping[str, Answer]
) -> tuple[Asking, DeedFor | StartsReputation | None, str, str]:
    """What is asked, the deed the answers describe, and what it would do. None
    while it isn't said what the deed is for."""
    asking = Asking(context, given)
    held = _by_answer(context)
    replacing = {
        f"{_GENERAL}{key}": (key, old) for key, old in _replacing(context).items()
    }
    named = {
        **{key: _called(context, each) for key, each in held.items()},
        **{
            key: f"A general deed ({held[new].content})"
            if len(replacing) > 1
            else "A general deed"
            for key, (new, _) in replacing.items()
        },
        _NEW: "A new Reputation",
    }
    start = next(iter(named))
    picked = given.get("to", start)
    note = ""
    if picked in replacing:
        key, old = replacing[str(picked)]
        new = held[key]
        higher = new.line.amount > old.line.amount
        note = f"{new.content} replaces {old.content}, and is " + (
            "now the higher." if higher else "not the higher yet."
        )
    picked = asking.pick("to", "Reputation", named, start, note)
    if picked == _NEW:
        return _starting(asking)
    if not picked:
        return asking, None, _deed(asking), ""
    general = picked in replacing
    each = held[replacing[picked][0] if general else picked]
    deed = _deed(asking)
    xp = asking.number("xp", "Experience", 1)
    to = DeedFor(
        content=each.content, type=each.type, bad=each.bad, general=general, xp=xp
    )
    noted = _tried(asking, to)
    if noted and noted.old and noted.was:
        lower = asking.yes(
            "lower",
            f"Lower {noted.old.content} by 1 instead of raising {noted.was.content}",
            now=False,
        )
        if lower:
            to = replace(to, lowers_old=True)
            noted = _tried(asking, to)
    return asking, to, deed, _told(context, noted) if noted else ""


def _starting(asking: Asking) -> tuple[Asking, StartsReputation, str, str]:
    types = {
        table.id: type_name(table, table.id)
        for table in reputation_types(asking.context.catalog)
    }
    content = asking.words(
        "content",
        "Name",
        "",
        "Say what they are known for.",
        "e.g. Skilled Enchanter",
    )
    _fits_a_line(asking, content, "A Reputation")
    type = asking.pick("type", "Type", types, next(iter(types), ""))
    bad = asking.yes("bad", "Bad Reputation?", now=False)
    deed = _deed(asking)
    beyond = False
    if count := past_most_reputations(asking.context):
        which = "a third" if count == 2 else "another"
        beyond = asking.yes(
            "beyond_most",
            f"Start {which} Reputation",
            now=False,
            note="Most characters should have no more than two (DE p. 387).",
        )
        if not beyond:
            asking.wrong(
                f"They have {_COUNTED.get(count, count)} Reputations already. "
                f"Tick to start {which}."
            )
    to = StartsReputation(content=content, type=type, bad=bad, beyond_most=beyond)
    noted = None if asking.problem or asking.unmade else _tried(asking, to)
    says = f"{content} starts at {signed(1)}." if noted else ""
    return asking, to, deed, says


def _deed(asking: Asking) -> str:
    deed = asking.words("deed", "Deed", "", "Say what they did.")
    _fits_a_line(asking, deed, "A deed")
    return deed


def _fits_a_line(asking: Asking, said: str, what: str) -> None:
    if said:
        try:
            told_in_a_line(said, what, missing="")
        except ValueError as error:
            asking.wrong(str(error))


def _tried(asking: Asking, to: DeedFor | StartsReputation) -> NotedDeed | None:
    """What the deed would do, or None once why it can't be noted is said."""
    try:
        return note_deed(asking.context, to)
    except ValueError as error:
        asking.wrong(str(error))
        return None


def _by_answer(context: RuleContext) -> dict[str, HeldReputation]:
    """Each of their Reputations by the answer that means it."""
    return {_answer(held): held for held in highest_reputations(context)}


def _answer(held: HeldReputation | Reputation) -> str:
    content, type = held.key
    return f"{type} {'bad' if held.bad else 'good'} {content.canonical}"


def _replacing(context: RuleContext) -> dict[str, HeldReputation]:
    """Each bad Reputation that another is meant to replace, by that other's
    answer."""
    pairs = (
        (_answer(each), replaced_by(context, each))
        for each in context.character.reputations
    )
    return {key: old for key, old in pairs if old is not None}


def _called(context: RuleContext, held: HeldReputation | Reputation) -> str:
    table = context.catalog.table(held.type, measures="reputation_type")
    bad = ", bad" if held.bad else ""
    return f"{held.content} ({type_name(table, held.type)}{bad})"


def _told(context: RuleContext, noted: NotedDeed) -> str:
    """What the deed would do, before it is noted."""
    was, now = noted.was, noted.now
    assert was is not None
    before, after = reputation_score(was), reputation_score(now)
    if noted.lowered is not None:
        left = reputation_score(noted.lowered)
        fall = "is gone" if noted.gone else f"falls to {left}"
        stays = f"{'rises to' if after > before else 'stays at'} {after}"
        return f"{noted.lowered.content} {fall}, and {was.content} {stays}."
    if noted.old is not None:
        return f"{now.content} rises to {after}, unless you lower the old one."
    name = f"{_called(context, was)} {signed(before)}"
    if after > before:
        return f"{name} rises to {after}."
    most = next_reputation_xp(was)
    return f"{name}: {was.xp}/{most} experience becomes {now.xp}/{most}."
