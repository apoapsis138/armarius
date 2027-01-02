"""What kinds of line the Diary has, who may read each and what it says of a
season, for the store, the seat view and every Command alike.

Pattern: Strategy, reduced to a dict. `DIARY_KINDS` has one row for each kind,
and a kind without a row is the storyguide's alone.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Literal, NamedTuple, get_args

from .records import NOT_PLAYER_IDS, SagaDate, one_line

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


@dataclass(frozen=True, slots=True, kw_only=True)
class Brief:
    """A season in short, for a list of lines: "Read The Lamp of Bonisagus" and
    "15 xp in Magic Theory"."""

    did: str
    #: `did` for a reader who doesn't know everyone the line's source names.
    unnamed: str
    gained: str
    #: The titles of books in the line's own words, in their order there.
    titles: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        words = self.did, self.unnamed, self.gained, *self.titles
        if not all(each.strip() for each in words):
            raise ValueError("A line in short needs words.")


#: The most letters in a typed entry's words, which a list shows on one line, and in
#: the longer text of any.
MOST_TYPED_WORDS: Final = 200
MOST_LONGER_TEXT: Final = 2_000


def tidied_longer_text(said: str) -> str:
    return said.replace("\r\n", "\n").strip()


def check_longer_text(text: str) -> None:
    """ValueError unless `text` is tidied, and one the Diary can keep."""
    if text != tidied_longer_text(text):
        raise ValueError("A longer text starts and ends with words.")
    if len(text) > MOST_LONGER_TEXT:
        raise ValueError(f"A longer text has at most {MOST_LONGER_TEXT:,} letters.")
    refuse_half_letters(text)


def check_reads_alike(longer_text: str, *told_apart: object) -> None:
    """ValueError if a line with a longer text has a part that some readers are
    told otherwise, as nothing would do so for the longer text."""
    if longer_text and any(told_apart):
        raise ValueError("A line read in two ways has no longer text.")


def refuse_half_letters(text: str) -> None:
    try:
        text.encode()
    except UnicodeEncodeError:
        raise ValueError("An entry holds half a letter.") from None


@dataclass(frozen=True, slots=True)
class DiaryLine:
    """One line for the Diary to keep. ValueError if its longer text is none that
    it can."""

    words: str
    kind: DiaryKind
    #: The ids of those its words name beyond those it is about.
    named: frozenset[str] = frozenset()
    #: What a season's words name, and what the season was spent on.
    source: DiarySource | None = None
    activity: Activity | None = None
    #: None for a line that a list says whole.
    brief: Brief | None = None
    #: What more is told of it, read by whoever reads its words.
    longer_text: str = ""

    def __post_init__(self) -> None:
        check_longer_text(self.longer_text)
        check_reads_alike(self.longer_text, self.source, self.brief)


#: The most typed entries one character's Diary has in use, and the most it keeps of
#: those Removed.
MOST_TYPED_IN_USE: Final = 1_000
MOST_REMOVED: Final = 50


@dataclass(frozen=True, slots=True, kw_only=True)
class TypedText:
    """What somebody types of one entry. ValueError if a Diary can't keep it.

    Pattern: Value Object."""

    date: SagaDate
    words: str
    activity: Activity | None = None
    longer_text: str = ""

    def __post_init__(self) -> None:
        if not self.words or self.words != one_line(self.words):
            raise ValueError("An entry is one line of words.")
        if len(self.words) > MOST_TYPED_WORDS:
            raise ValueError(f"An entry has at most {MOST_TYPED_WORDS} letters.")
        refuse_half_letters(self.words)
        check_longer_text(self.longer_text)
        if self.date.night:
            raise ValueError("An entry is dated by day.")
        if self.activity not in (None, *get_args(Activity)):
            raise ValueError("An entry has one of the Diary's activities.")


@dataclass(frozen=True, slots=True, kw_only=True)
class Removal:
    """Who Removed a typed entry, and in which role. ValueError if nobody could."""

    by: str
    as_player: bool
    #: Its place in the order that its character's were Removed, from 1.
    at: int

    def __post_init__(self) -> None:
        refuse_sentinel(self.by, as_player=self.as_player)
        if self.at < 1:
            raise ValueError("The first Removed is number 1.")


def refuse_sentinel(actor: str, *, as_player: bool) -> None:
    """ValueError for an `actor` that the Diary names nobody by in that role: the
    host, a storyguide, has no name there."""
    if actor in (NOT_PLAYER_IDS if as_player else NOT_PLAYER_IDS - {""}):
        raise ValueError("Nobody goes by that name.")


@dataclass(frozen=True, slots=True, kw_only=True)
class TypedMarks:
    """What a typed entry has beyond what every entry does."""

    #: Random, so that it says nothing of how many entries there are, and never
    #: another's, even once the entry is erased.
    id: str
    #: One more each time it is edited, Removed or Put Back.
    version: int = 1
    edited: bool = False
    removed: Removal | None = None
