"""What a new character is asked for before their sheet can open. The rest of
making one is Character Creation's, on the sheet (`creation.py`)."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from ..catalog import Catalog
from ..commands import Command, Create
from ..records import UNNAMED, Character, CharacterType, Covenant
from ..seats import Viewer, readable
from ..store import SagaReads
from .creation import covenants_by_name
from .forms import Answer, Asked, Choice, FormRequest, Question, actor_for

#: The types whose creation can be finished, by what each is called.
_TYPES: Final[Mapping[CharacterType, str]] = {
    "companion": "Companion",
    "Mythic Companion": "Mythic Companion",
    "grog": "Grog",
}
#: The covenant pick's answers: none, or a covenant's id behind `_IN`, so that
#: no id can be taken for none.
_NO_COVENANT, _IN = "none", "in:"


@dataclass(frozen=True, slots=True, kw_only=True)
class NewCharacterForm:
    """Who a new character is. They are made In Creation, with no storyguide:
    a player's is theirs to play, and a storyguide's is no one's yet."""

    def request(self, saga: SagaReads, viewer: Viewer, catalog: Catalog) -> FormRequest:
        with saga.snapshot():
            reached = saga.info().year
            found = readable(saga, Covenant, viewer)
        covenants = covenants_by_name(found, viewer, {each.id for each in found})
        questions = (
            Question(
                key="name", label="Name", kind="text", now="", example="e.g. Leandro"
            ),
            Question(
                key="type",
                label="Type",
                kind="pick",
                now="companion",
                choices=tuple(
                    Choice(value=each, label=label) for each, label in _TYPES.items()
                ),
                note="Magi come with a later version.",
            ),
            Question(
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
            ),
            Question(
                key="year_of_birth",
                label="Year of Birth",
                kind="text",
                now="",
                example="e.g. 1200",
            ),
        )

        def build(answers: Mapping[str, Answer]) -> Command:
            made = _character(answers, "" if viewer.role == "storyguide" else viewer.id)
            return Create(
                actor=actor_for(viewer), record=made, words=f"{made.name} was made."
            )

        return FormRequest(
            title="New Character",
            confirm="Create",
            asks=lambda given: Asked(
                questions=questions, problem=_problem(given, reached)
            ),
            build=build,
        )


def _problem(given: Mapping[str, Answer], reached: int) -> str:
    """What is wrong with the answers `given`, in a saga that has reached the
    year `reached`. One not given yet is not wrong yet."""
    if not str(given.get("name", "unanswered")).strip():
        return "Name: give them one."
    born = str(given.get("year_of_birth", "")).strip()
    if born and not re.fullmatch(r"[0-9]{1,6}", born):
        return "Year of Birth: a year such as 1200."
    if born and int(born) > reached:
        return f"Year of Birth: the saga has only reached {reached}."
    return ""


def _character_type(raw: str) -> CharacterType:
    for each in _TYPES:
        if each == raw:
            return each
    raise KeyError(raw)


def _character(answers: Mapping[str, Answer], owner: str) -> Character:
    covenant, born = str(answers["covenant"]), str(answers["year_of_birth"]).strip()
    return Character(
        id="",
        name=str(answers["name"]).strip(),
        type=_character_type(str(answers["type"])),
        owner=owner,
        play_state="In Creation",
        covenant_id=None if covenant == _NO_COVENANT else covenant.removeprefix(_IN),
        year_of_birth=int(born) if born else None,
    )
