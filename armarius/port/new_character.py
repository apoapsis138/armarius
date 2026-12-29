"""What a new character is asked for before their sheet can open. The rest of
making one is Character Creation's, on the sheet (`creation.py`), unless they
start from one of the book's templates (`templates.py`)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from ..catalog import Catalog
from ..commands import Command, Create, CreateFromTemplate
from ..records import UNNAMED, Character, CharacterType, Covenant
from ..seats import Viewer, readable
from ..store import SagaReads
from .biography import ask_age
from .creation import covenants_by_name
from .forms import Answer, Asked, Choice, FormRequest, Question, actor_for
from .identity import TYPE_NAMES
from .templates import TemplateAsked, ask_template

_FIRST_TYPE: Final[CharacterType] = "magus"
#: The covenant pick's answers: none, or a covenant's id behind `_IN`, so that
#: no id can be taken for none.
_NO_COVENANT, _IN = "none", "in:"


@dataclass(frozen=True, slots=True, kw_only=True)
class NewCharacterForm:
    """Who a new character is. They have no storyguide: a player's is theirs
    to play, and a storyguide's is no one's yet. One from a template may start
    In Play, and any other is made In Creation."""

    def request(self, saga: SagaReads, viewer: Viewer, catalog: Catalog) -> FormRequest:
        with saga.snapshot():
            year = saga.info().year
            found = readable(saga, Covenant, viewer)
        covenants = covenants_by_name(found, viewer, {each.id for each in found})
        who = (
            Question(
                key="name", label="Name", kind="text", now="", example="e.g. Leandro"
            ),
            Question(
                key="type",
                label="Type",
                kind="pick",
                now=_FIRST_TYPE,
                choices=tuple(
                    Choice(value=each, label=label)
                    for each, label in TYPE_NAMES.items()
                ),
            ),
        )
        home = Question(
            key="covenant",
            label="Covenant",
            kind="pick",
            now=_NO_COVENANT,
            choices=(
                Choice(value=_NO_COVENANT, label="(no covenant)"),
                *(
                    Choice(value=f"{_IN}{each.id}", label=each.name or UNNAMED)
                    for each in covenants
                ),
            ),
        )
        starts = Question(
            key="in_play", label="Start in play?", kind="yes_no", now=True
        )

        def of_template(given: Mapping[str, Answer]) -> TemplateAsked | None:
            kind = _character_type(str(given.get("type", _FIRST_TYPE)))
            return ask_template(catalog, kind, given)

        def asks(given: Mapping[str, Answer]) -> Asked:
            # A name not given yet is not wrong yet.
            unnamed = "name" in given and not str(given["name"]).strip()
            no_name = "Name: give them one." if unnamed else ""
            asked = of_template(given)
            if asked and asked.template:
                return Asked(
                    questions=(*who, asked.question, *asked.blanks, home, starts),
                    says=asked.says,
                    problem=no_name or asked.problem,
                )
            aged = ask_age(given, year, example="e.g. 25")
            offered = (asked.question,) if asked else ()
            return Asked(
                questions=(*who, *offered, home, aged.question),
                says=asked.says if asked else "",
                problem=no_name or aged.problem,
            )

        def build(answers: Mapping[str, Answer]) -> Command:
            asked = of_template(answers)
            if asked and asked.template:
                return CreateFromTemplate(
                    actor=actor_for(viewer),
                    template_id=asked.template.id,
                    name=str(answers["name"]).strip(),
                    covenant_id=_covenant_id(answers),
                    answers=asked.answers,
                    start_in_play=answers["in_play"] is True,
                )
            made = _character(
                answers,
                "" if viewer.role == "storyguide" else viewer.id,
                ask_age(answers, year).year_of_birth,
            )
            return Create(
                actor=actor_for(viewer), record=made, words=f"{made.name} was made."
            )

        return FormRequest(
            title="New Character",
            confirm="Create",
            asks=asks,
            build=build,
        )


def made_to_change(saga: SagaReads, character_id: str) -> bool:
    """Whether someone just made is to be changed on their Creation Worksheet
    first: a template's character, not yet In Play. False if they are gone."""
    stored = saga.look_up(character_id)
    who = stored and stored.record
    return (
        isinstance(who, Character)
        and who.play_state == "In Creation"
        and bool(who.creation_ledger)
    )


def _character_type(raw: str) -> CharacterType:
    for each in TYPE_NAMES:
        if each == raw:
            return each
    raise KeyError(raw)


def _character(
    answers: Mapping[str, Answer], owner: str, year_of_birth: int | None
) -> Character:
    return Character(
        id="",
        name=str(answers["name"]).strip(),
        type=_character_type(str(answers["type"])),
        owner=owner,
        play_state="In Creation",
        covenant_id=_covenant_id(answers),
        year_of_birth=year_of_birth,
    )


def _covenant_id(answers: Mapping[str, Answer]) -> str | None:
    covenant = str(answers["covenant"])
    return None if covenant == _NO_COVENANT else covenant.removeprefix(_IN)
