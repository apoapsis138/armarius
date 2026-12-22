"""The saga's records: frozen dataclasses the core reads and the store keeps.

A record knows nothing of how it is stored. `Kept` carries the settings the
store's door checks everything it keeps against (no unknown field, no value
of the wrong type), as a plain dict so the core never imports pydantic.
"""

from __future__ import annotations

import re
from dataclasses import Field, dataclass
from typing import Any, ClassVar, Literal, get_args

Season = Literal["Spring", "Summer", "Autumn", "Winter"]
SEASONS: tuple[Season, ...] = get_args(Season)

CharacterState = Literal["berserk"]
CHARACTER_STATES: tuple[CharacterState, ...] = get_args(CharacterState)

#: Plain id (ADR 0028).
PLAIN_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,199}$")


def check_plain_id(value: object, what: str = "id") -> str:
    """Require a plain id (ADR 0028) without echoing rejected text."""
    if not isinstance(value, str) or not PLAIN_ID.fullmatch(value):
        raise ValueError(f"{what} must be a plain id.")
    return value


def check_int(value: object, what: str, *, minimum: int | None = None) -> int:
    """Require an exact integer (not a bool or float), optionally >= `minimum`."""
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"{what} must be an integer.")
    if minimum is not None and value < minimum:
        if minimum == 1:
            raise ValueError(f"{what} must be a positive integer.")
        if minimum == 0:
            raise ValueError(f"{what} must not be negative.")
        raise ValueError(f"{what} must be at least {minimum}.")
    return value


class Kept:
    """Something the saga keeps: a frozen dataclass checked at the door."""

    __slots__ = ()
    __dataclass_fields__: ClassVar[dict[str, Field[Any]]]
    __pydantic_config__: ClassVar[dict[str, Any]] = {
        "extra": "forbid",
        "strict": True,
        "revalidate_instances": "always",
    }


class Record(Kept):
    """One of the saga's records, which others link to by its `id`. Who may
    read and change each field is declared in `seats/fields.py`; a field left
    out of it reaches no seat."""

    __slots__ = ()
    id: str
    #: Whether the players know of it. A new record is hidden until it's said
    #: to be known.
    known: bool
    #: The storyguide who runs it (ADR 0015); empty when it is unassigned.
    storyguide_id: str


@dataclass(frozen=True, slots=True, kw_only=True)
class SagaInfo(Kept):
    """The saga itself: its name and the season it has reached."""

    name: str
    year: int
    season: Season


@dataclass(frozen=True, slots=True, kw_only=True)
class Secret(Kept):
    """Something about a record only its storyguide knows until it is
    revealed."""

    id: str
    title: str
    text: str
    #: When the players learnt it; None while it is hidden.
    revealed_year: int | None = None
    revealed_season: Season | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Covenant(Record):
    id: str
    name: str
    known: bool = False
    storyguide_id: str = ""
    secrets: tuple[Secret, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class TakenEntry(Kept):
    """One catalog entry held by a character, named by its catalog id."""

    id: str

    def __post_init__(self) -> None:
        check_plain_id(self.id, "entry id")


@dataclass(frozen=True, slots=True, kw_only=True)
class Character(Record):
    id: str
    name: str
    covenant_id: str | None = None
    #: The Remote seat that plays the character; empty for the storyguide.
    owner: str = ""
    #: The kept Picture of the character, by name.
    portrait: str | None = None
    concept: str = ""
    #: Characteristics and combat inputs (DE p. 44, p. 394).
    stamina: int = 0
    armor_protection: int = 0
    #: Virtues and Flaws held by the character, by catalog id.
    virtues_and_flaws: tuple[TakenEntry, ...] = ()
    #: Active states on the character that conditional modifiers read.
    states: tuple[CharacterState, ...] = ()
    #: A character someone plays is known, whatever this says.
    known: bool = False
    storyguide_id: str = ""
    secrets: tuple[Secret, ...] = ()
    #: For the character's player and storyguide alone.
    private_notes: str = ""

    def __post_init__(self) -> None:
        check_int(self.stamina, "stamina")
        check_int(self.armor_protection, "armor_protection", minimum=0)
        if len(set(self.virtues_and_flaws)) != len(self.virtues_and_flaws):
            raise ValueError("virtues_and_flaws must not contain duplicate entries.")
        invalid_states = [s for s in self.states if s not in CHARACTER_STATES]
        if invalid_states:
            raise ValueError(f"{invalid_states[0]!r} is not a known character state.")
        if len(set(self.states)) != len(self.states):
            raise ValueError("states must not contain duplicate entries.")
