"""What kinds of line the Diary has, who may read each and what it says of a
season, for the store, the seat view and every Command alike.

Pattern: Strategy, reduced to a dict. `DIARY_KINDS` has one row for each kind,
and a kind without a row is the storyguide's alone.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Literal, NamedTuple

Activity = Literal[
    "Laboratory",
    "Study",
    "Teaching & Writing",
    "Work",
    "Adventure",
    "Recovery",
    "Other",
]

#: A kind is saved with its line, so a name here never comes to mean another.
DiaryKind = Literal[
    "aside",
    "bound",
    "book",
    "book given",
    "change",
    "change by storyguide",
    "condition",
    "confidence",
    "creation",
    "date",
    "deed",
    "fatigue",
    "gear",
    "goal",
    "plan",
    "play",
    "prophecy",
    "roll",
    "saga",
    "season",
    "taint",
    "typed",
    "unlisted",
    "virtue",
    "vis",
    "vis hunger",
    "wound",
]


class KindRow(NamedTuple):
    #: Whether someone who plays the character may read it, if they also know of
    #: everyone and everything it is about or names.
    for_players: bool
    #: Whether a Diary leaves it out until asked for everything.
    bookkeeping: bool


_TOLD = KindRow(for_players=True, bookkeeping=False)
_TOLD_BOOKKEEPING = KindRow(for_players=True, bookkeeping=True)
_KEPT = KindRow(for_players=False, bookkeeping=False)
_KEPT_BOOKKEEPING = KindRow(for_players=False, bookkeeping=True)

DIARY_KINDS: Final[Mapping[DiaryKind, KindRow]] = MappingProxyType(
    {
        # What only the storyguide may read of a change that has a line beside it.
        "aside": _KEPT,
        # That it was rolled says that an aura fell short.
        "bound": _KEPT,
        "book": _TOLD_BOOKKEEPING,
        "book given": _TOLD,
        # A change a player asked for, in words that they may have sent.
        "change": _TOLD_BOOKKEEPING,
        # What the writer makes of one that a storyguide asked for, whose words may
        # tell of a Secret.
        "change by storyguide": _KEPT_BOOKKEEPING,
        "condition": _TOLD,
        "confidence": _TOLD,
        "creation": _TOLD_BOOKKEEPING,
        "date": _KEPT,
        # A storyguide says in their own words what the deed was.
        "deed": _KEPT,
        "fatigue": _TOLD,
        "gear": _TOLD,
        "goal": _TOLD_BOOKKEEPING,
        "plan": _TOLD_BOOKKEEPING,
        # A character begins play.
        "play": _TOLD,
        # It tells whether a Death Prophecy has been met.
        "prophecy": _KEPT,
        "roll": _TOLD,
        # A change to the saga, a Place, a Calendar entry or a source.
        "saga": _KEPT_BOOKKEEPING,
        "season": _TOLD,
        "taint": _KEPT,
        # An entry somebody typed. Undo Advance leaves it as it is.
        "typed": _TOLD,
        # What writes it names no kind.
        "unlisted": _KEPT,
        "virtue": _TOLD,
        "vis": _TOLD,
        "vis hunger": _TOLD,
        "wound": _TOLD,
    }
)
_ROWS: Final[Mapping[str, KindRow]] = {**DIARY_KINDS}


def row_of(kind: str | None) -> KindRow:
    """What the table says of `kind`. One it doesn't have, None for a line from
    before lines had kinds included, is for no player and is no bookkeeping."""
    return _ROWS.get(kind or "", _KEPT)


@dataclass(frozen=True, slots=True, kw_only=True)
class DiarySource:
    """The teacher or the books that a line names apart from whom it is about, so
    that it outlives them: of a season, a plan for one, or a book given away or
    deleted."""

    #: At least one, with "" for one whose id another has taken.
    record_ids: frozenset[str]
    #: The line's words for a reader who doesn't know them all.
    unnamed: str
    #: Once one is gone, whether the character's player knew it as it went.
    player_knew: bool = False
    #: Once one is gone, the storyguides who knew it as it went; None if any would.
    known_to: frozenset[str] | None = None


@dataclass(frozen=True, slots=True)
class DiaryLine:
    """One line for the Diary to keep."""

    words: str
    kind: DiaryKind
    #: The ids of those its words name beyond those it is about.
    named: frozenset[str] = frozenset()
    #: What a season's words name, and what the season was spent on.
    source: DiarySource | None = None
    activity: Activity | None = None
