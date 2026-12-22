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
    Record,
    RuleChoice,
    SagaInfo,
    Secret,
    TakenEntry,
)
from .viewer import Standing, Viewer

_RANK: Mapping[Standing, int] = {"anyone": 0, "player": 1, "storyguide": 2}


def reaches(standing: Standing, needed: Standing) -> bool:
    return _RANK[standing] >= _RANK[needed]


@dataclass(frozen=True, slots=True)
class Field:
    #: The least a viewer must be to the record to read it, and to change it.
    read: Standing
    change: Standing = "storyguide"
    #: Whether it holds another record's id (or None), read as None by who
    #: can't read that record.
    link: bool = False
    #: Whether it names a kept Picture (or None), which only someone whose
    #: view already shows that Picture may choose.
    picture: bool = False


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


FIELDS: Table = {
    SagaInfo: Shape(
        {
            "name": Field("anyone"),
            "year": Field("anyone"),
            "season": Field("anyone"),
            "rule_choices": Field("anyone"),
        },
        shown=_always,
    ),
    RuleChoice: Shape({"key": Field("anyone"), "on": Field("anyone")}, shown=_always),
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
    TakenEntry: Shape(
        {
            "id": Field("anyone"),
            "detail": Field("anyone"),
        },
        shown=_always,
    ),
    ArtXp: Shape({"art": Field("anyone"), "xp": Field("anyone")}, shown=_always),
    AbilityXp: Shape(
        {
            "id": Field("anyone"),
            "detail": Field("anyone"),
            "xp": Field("anyone"),
            "specialty": Field("anyone"),
        },
        shown=_always,
    ),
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
            **{name: Field("anyone", change="player") for name in CHARACTERISTICS},
            "armor_protection": Field("anyone", change="player"),
            "encumbrance": Field("anyone", change="player"),
            "arts": Field("anyone", change="player"),
            "abilities": Field("anyone", change="player"),
            "spells": Field("anyone", change="player"),
            "virtues_and_flaws": Field("anyone", change="player"),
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
