"""The saga's records: frozen dataclasses the core reads and the store keeps.

A record knows nothing of how it is stored. `Kept` carries the settings the
store's door checks everything it keeps against (no unknown field, no value
of the wrong type), as a plain dict so the core never imports pydantic.
"""

from __future__ import annotations

from dataclasses import Field, dataclass
from typing import Any, ClassVar, Literal, get_args

Season = Literal["Spring", "Summer", "Autumn", "Winter"]
SEASONS: tuple[Season, ...] = get_args(Season)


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
class Character(Record):
    id: str
    name: str
    covenant_id: str | None = None
    #: The Remote seat that plays the character; empty for the storyguide.
    owner: str = ""
    #: The kept Picture of the character, by name.
    portrait: str | None = None
    concept: str = ""
    #: A character someone plays is known, whatever this says.
    known: bool = False
    storyguide_id: str = ""
    secrets: tuple[Secret, ...] = ()
    #: For the character's player and storyguide alone.
    private_notes: str = ""
