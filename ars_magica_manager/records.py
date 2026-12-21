"""The saga's records: frozen dataclasses the core reads and the store keeps.

A record knows nothing of how it is stored. `Kept` carries the settings the
store's door checks everything it keeps against (no unknown field, no value
of the wrong type), as a plain dict so the core never imports pydantic.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar, Literal, get_args

Season = Literal["Spring", "Summer", "Autumn", "Winter"]
SEASONS: tuple[Season, ...] = get_args(Season)


class Kept:
    """Something the saga keeps: a frozen dataclass checked at the door."""

    __slots__ = ()
    __pydantic_config__: ClassVar[dict[str, Any]] = {
        "extra": "forbid",
        "strict": True,
        "revalidate_instances": "always",
    }


class Record(Kept):
    """One of the saga's records, which others link to by its `id`."""

    __slots__ = ()
    id: str


@dataclass(frozen=True, slots=True, kw_only=True)
class SagaInfo(Kept):
    """The saga itself: its name and the season it has reached."""

    name: str
    year: int
    season: Season


@dataclass(frozen=True, slots=True, kw_only=True)
class Covenant(Record):
    id: str
    name: str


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
