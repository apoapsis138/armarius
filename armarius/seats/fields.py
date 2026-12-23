"""Who may read and change each field of everything the saga keeps.

Pattern: a declarative table, so what a seat may never see is one thing to
read and one thing to test. It fails closed: a kind or field with no entry
here is read and changed by nobody.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from ..records import (
    CHARACTERISTICS,
    AbilityXp,
    ArtXp,
    Character,
    Covenant,
    Kept,
    PersonalityTrait,
    Record,
    Reputation,
    RuleChoice,
    SagaInfo,
    Secret,
    TakenEntry,
)
from .viewer import Standing, Viewer

_RANK: Mapping[Standing, int] = {"anyone": 0, "player": 1, "storyguide": 2}


def reaches(standing: Standing, needed: Standing | None) -> bool:
    return needed is not None and _RANK[standing] >= _RANK[needed]


@dataclass(frozen=True, slots=True)
class Field:
    #: The least a viewer must be to the record to read it, and to change it
    #: by an edit; None if no edit may, only a Command of its own.
    read: Standing
    change: Standing | None = "storyguide"
    #: Whether it holds another record's id (or None), read as None by who
    #: can't read that record.
    link: bool = False
    #: Whether it names a kept Picture (or None), which only someone whose
    #: view already shows that Picture may choose.
    picture: bool = False
    #: Whether, for the record as the saga has it, an edit that alters this is
    #: refused to all but its storyguide, `change` notwithstanding. For what a
    #: Command of its own changes. The refusal says that the value differs, so
    #: only a field every reader reads whole may have one.
    closed: Callable[[Any], bool] | None = None

    def __post_init__(self) -> None:
        if self.closed and (self.read != "anyone" or self.link or self.picture):
            raise ValueError("Only a field every reader reads whole may be closed.")


@dataclass(frozen=True, slots=True)
class Shape:
    fields: Mapping[str, Field]
    #: Whether someone who doesn't run the record may know this exists.
    shown: Callable[[Any], bool]


Table = Mapping[type[Kept], Shape]


def _always(_: Kept) -> bool:
    return True


def _known(covenant: Covenant) -> bool:
    return covenant.known


def _known_or_played(character: Character) -> bool:
    return character.known or character.owner != ""


def _revealed(secret: Secret) -> bool:
    return secret.revealed_year is not None


def _open(*names: str) -> Shape:
    """These fields read by anyone who can read what holds them."""
    return Shape({name: Field("anyone") for name in names}, shown=_always)


FIELDS: Table = {
    SagaInfo: _open("name", "year", "season", "rule_choices"),
    RuleChoice: _open("key", "on"),
    Secret: Shape(
        {
            "id": Field("anyone"),
            "title": Field("anyone"),
            "text": Field("anyone"),
            "revealed_year": Field("anyone"),
            "revealed_season": Field("anyone"),
        },
        shown=_revealed,
    ),
    Covenant: Shape(
        {
            "id": Field("anyone"),
            "name": Field("anyone"),
            "known": Field("storyguide"),
            "storyguide_id": Field("storyguide"),
            "secrets": Field("anyone"),
        },
        shown=_known,
    ),
    TakenEntry: _open("id", "detail"),
    ArtXp: _open("art", "xp"),
    AbilityXp: _open("id", "detail", "xp", "specialty"),
    PersonalityTrait: _open("name", "score"),
    Reputation: _open("content", "type", "xp"),
    Character: Shape(
        {
            # A player names the id and owner of a character they make; the
            # rule for `Put` holds the owner to themself.
            "id": Field("anyone", change="player"),
            "name": Field("anyone", change="player"),
            "covenant_id": Field("anyone", change="player", link=True),
            "owner": Field("anyone", change="player"),
            "portrait": Field("anyone", change="player", picture=True),
            "concept": Field("anyone", change="player"),
            "type": Field("anyone", change="player"),
            "year_of_birth": Field("anyone", change="player"),
            "play_state": Field("anyone", closed=_always),
            **{name: Field("anyone", closed=_always) for name in CHARACTERISTICS},
            "armor_protection": Field("anyone", change="player"),
            "encumbrance": Field("anyone", change="player"),
            "arts": Field("anyone", change="player"),
            "abilities": Field("anyone", change="player"),
            "spells": Field("anyone", change="player"),
            "virtues_and_flaws": Field("anyone", change="player"),
            "confidence_gained": Field("anyone", change=None),
            "confidence_spent": Field("anyone", change=None),
            "confidence_raises": Field("anyone", change=None),
            "personality_traits": Field("anyone", change="player"),
            "reputations": Field("anyone", closed=_always),
            "states": Field("anyone", change="player"),
            "known": Field("storyguide"),
            "storyguide_id": Field("storyguide"),
            "secrets": Field("anyone"),
            "private_notes": Field("player", change="player"),
        },
        shown=_known_or_played,
    ),
}


def can_read(viewer: Viewer, record: Record, table: Table = FIELDS) -> bool:
    """Whether `viewer` may know that `record` exists."""
    shape = table.get(type(record))
    return shape is not None and (viewer.runs(record) or shape.shown(record))
