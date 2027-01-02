"""The frozen context every rule-engine calculation requires.

Pattern: Parameter Object. The saga, character, aura and catalog have no
defaults, so pyright refuses a caller that omits one. Only a roll has claimed
circumstances and picked amounts, so those default to none.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from ..calendarium import SeasonYear, season_of
from ..catalog import (
    TAUGHT_SOURCES,
    BeingKind,
    Catalog,
    Citation,
    CreationStage,
    StudyRole,
    StudySource,
    Tradition,
    VirtueFlawAllowance,
)
from ..records import (
    REALMS,
    STRONGEST_AURA,
    AbilityKey,
    Activity,
    Art,
    Book,
    BookWork,
    Character,
    Realm,
    SagaInfo,
    TypedTeacher,
    check_int,
    check_plain_id,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ActingAura:
    """The aura a character acts in: its realm and rating (DE p. 410: mundane
    places have aura 0; supernatural auras rate 1 to 10)."""

    realm: Realm
    rating: int
    #: Whether it is the aura of a regio level (DE p. 421).
    in_regio: bool = False
    #: What of today gives it another rating than its usual one.
    because_of: tuple[str, ...] = ()
    #: Whether whoever reads the total may know which realm's it is.
    realm_told: bool = True
    #: Whether they may know that it is in a regio.
    regio_told: bool = True

    def __post_init__(self) -> None:
        if self.realm not in REALMS:
            raise ValueError(f"{self.realm!r} is not a known realm.")
        check_int(self.rating, "aura")
        if self.realm == "mundane":
            if self.rating != 0:
                raise ValueError("A mundane place has aura 0.")
            if self.in_regio:
                raise ValueError("A regio has an aura.")
        elif not 1 <= self.rating <= STRONGEST_AURA:
            raise ValueError(
                f"A {self.realm} aura must be between 1 and {STRONGEST_AURA}."
            )


#: For a total no aura can change.
NO_AURA = ActingAura(realm="mundane", rating=0)

#: The most circumstances one roll may claim. The book has no limit; this keeps
#: a hostile message small.
MOST_CLAIMED = 50


def check_claimed[C: (tuple[str, ...], list[str])](claimed: C) -> C:
    """`claimed`, holding distinct plain ids. ValueError, repeating none of
    them, otherwise."""
    # A bare word would otherwise pass as a claim of each of its letters.
    if not isinstance(claimed, (tuple, list)):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise ValueError("Circumstances must be a list.")
    if len(claimed) > MOST_CLAIMED:
        raise ValueError(
            f"At most {MOST_CLAIMED} circumstances can be claimed on a roll."
        )
    for each in claimed:
        check_plain_id(each, "circumstance")
    if len(set(claimed)) != len(claimed):
        raise ValueError("Each circumstance can be claimed once.")
    return claimed


@dataclass(frozen=True, slots=True, kw_only=True)
class GiftExcuse:
    """Why The Gift of another does nothing, and where it is printed."""

    words: str
    citation: Citation


@dataclass(frozen=True, slots=True, kw_only=True)
class OtherPerson:
    """Whom a character deals with: what of them a rule may turn on, and no
    more. `the_gift.other_person` reads it from a record."""

    #: Every kind of being they count as.
    kinds: frozenset[BeingKind]
    has_the_gift: bool = False
    #: The ways of working magic they have both The Gift and training for.
    trained_in: frozenset[Tradition] = frozenset()
    covenant_id: str | None = None
    #: The id of their House, if they are of one; ask `is_of_house`.
    house: str | None = None
    #: What makes The Gift of others nothing to them, whoever has it.
    protections: tuple[GiftExcuse, ...] = ()
    #: Whether they have a Parma Magica they can use; ask `kept_by_parma`.
    has_parma: bool = False
    #: The same person as whoever asked may read them, if that is less. What
    #: only the whole record says is then left out of a total.
    as_read: OtherPerson | None = None

    def is_a(self, kind: BeingKind, or_trained_in: Tradition | None = None) -> bool:
        """Whether they count as that kind, or have that training, and whoever
        asked may know it."""
        so = kind in self.kinds or or_trained_in in self.trained_in
        return so and (self.as_read is None or self.as_read.is_a(kind, or_trained_in))

    def is_of_house(self, house: str) -> bool:
        """Whether they are of that House, and whoever asked may know it."""
        return self.house == house and (
            self.as_read is None or self.as_read.is_of_house(house)
        )

    @property
    def kept_by_parma(self) -> bool:
        """Whether a Parma Magica protects them, or whoever asked may only
        know of one that would."""
        return self.has_parma or (
            self.as_read is not None and self.as_read.kept_by_parma
        )


@dataclass(frozen=True, slots=True)
class StudyPart:
    """The source of a season's study, and the character's part in it."""

    source: StudySource
    role: StudyRole
    #: Whether they study an Art where it is present.
    in_presence_of_art: bool = False

    def __post_init__(self) -> None:
        if self.role == "learner" and self.source == "writing":
            raise ValueError("Nobody learns from writing a book.")
        if self.role == "teacher" and self.source not in TAUGHT_SOURCES:
            raise ValueError(f"Nobody teaches in a season of {self.source}.")


@dataclass(frozen=True, slots=True, kw_only=True)
class ThrownForVis:
    """What the die thrown for a season's study of raw vis came to."""

    result: int
    botched: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class InLesson:
    """Somebody in a lesson."""

    context: RuleContext
    #: How many days of its season their storyguide says they are away.
    days_away: int = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class Lesson:
    """A lesson somebody is to give in a season (DE pp. 377-378), and who else is
    in it than the character whose season is being worked out."""

    season: SeasonYear
    teacher: InLesson
    #: What its teacher does.
    activity: Activity
    #: Whether the teacher's Parma Magica covers whom it can.
    parma_covers_students: bool
    students: tuple[InLesson, ...]
    #: How far the teacher's Communication is above the most a score may be, where
    #: no Virtue of theirs says so.
    great_communication: int = 0
    #: Why its teacher can't spend that season on it; empty if they can.
    teacher_busy: str = ""
    #: What was typed of a teacher who is no character of the saga's.
    typed: TypedTeacher | None = None
    #: Whether they are the master its student is apprenticed to.
    by_master: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class Reading:
    """A book somebody is to read in a season (DE p. 378), and what of others and
    of their other seasons bears on it."""

    book: Book
    #: Who wrote it, if that is somebody in the saga.
    author: RuleContext | None = None
    #: Whether another of their seasons goes to the same work.
    read_before: bool = False
    #: Whether another reads this copy then, and nobody lets the two share it.
    is_taken: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class Making:
    """A book somebody is to write or copy in a season (DE pp. 379-381), and what
    of the saga's other books bears on it."""

    work: BookWork
    #: The unfinished book they go on with; None if they begin one, or it is gone.
    begun: Book | None = None
    #: What they copy, once for each copy. Empty if they don't have all of it.
    sources: tuple[Book, ...] = ()
    #: The title of each tractatus they have written, or are to write before then,
    #: on the subject they begin one on.
    written: frozenset[str] = frozenset()
    #: What the unfinished copy they go on with was copied from so far, of the
    #: books they still have.
    copied: tuple[Book, ...] = ()


@dataclass(frozen=True, slots=True)
class BrokenSeason:
    """A season that can't be spent as it was planned, and why."""

    season: SeasonYear
    words: str


@dataclass(frozen=True, slots=True)
class FewerLevels:
    """How many fewer levels of spells a season may teach, and what takes them."""

    levels: int
    because: str


@dataclass(frozen=True, slots=True)
class ArtsOpening:
    """How an apprenticeship planned season by season opens their Arts."""

    #: Who opens them, for a reader who may read them; None if no season does.
    master: str | None
    #: The Arts that leaves them a Deficiency in they don't hold, for that reader.
    below_five: tuple[Art, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class RuleContext:
    """Everything the rule engine reads to compute a total."""

    saga: SagaInfo
    character: Character
    aura: ActingAura
    catalog: Catalog
    #: What the roller says is so, such as that the roll involves sight. The
    #: troupe judges whether it is.
    claimed_circumstances: frozenset[str] = frozenset()
    #: What the storyguide picked for this roll within a printed range, by the
    #: id of the held entry that has it (DE p. 92, Luck).
    picked_amounts: Mapping[str, int] = field(
        default_factory=dict[str, int], hash=False
    )
    #: Whom the character deals with, if the total is based on social interaction.
    other: OtherPerson | None = None
    #: The character who tends the wound a Recovery roll is for, if one does.
    medic: Character | None = None
    #: Their part in the study being worked out, if any is.
    study: StudyPart | None = None
    #: The lesson they are to give or be a student in, if there is one.
    lesson: Lesson | None = None
    #: The book they are to read, if there is one and they have it.
    reading: Reading | None = None
    #: What study improved earlier in the season's year, for one whom something
    #: they hold allows that once a year.
    improved_this_year: frozenset[Art | AbilityKey] = frozenset()
    #: Whether their storyguide lets the season take them past a score that
    #: something they hold stops them at.
    limit_lifted: bool = False
    #: Whether no Parma Magica protects them, whatever score they have in it.
    lacks_parma: bool = False
    #: The book they are to write or copy, if anyone said.
    making: Making | None = None
    #: The die thrown for the raw vis they study; None until it is.
    vis_die: ThrownForVis | None = None
    #: Whether the raw vis they study is nobody's to count, as before play.
    vis_uncounted: bool = False
    #: The most pawns a study of raw vis may be planned with, for a season by which
    #: they are to have learned more. None for as many as it takes them now.
    most_pawns: int | None = None
    #: The Source Quality their season has from outside of them: what their
    #: storyguide gave an Adventure or Practice, or the Divine aura where they
    #: worship. None if there is none.
    season_quality: int | None = None
    #: What stands in the way of the seasons planned for them before play, for a
    #: check of their creation.
    broken_seasons: tuple[BrokenSeason, ...] = ()
    #: Whether their master is still to open their Arts, in a season before play.
    arts_unopened: bool = False
    #: For a check of their creation: how the seasons planned for them open their
    #: Arts. None if they are no apprentice's.
    arts_opening: ArtsOpening | None = None
    #: What their apprenticeship takes from the spells of this season.
    fewer_levels: FewerLevels | None = None

    @property
    def year(self) -> int:
        """The year ages are counted in: the one the saga's season belongs to,
        so that no one grows older partway through a Winter."""
        return season_of(self.saga.date).year

    @property
    def allowance(self) -> VirtueFlawAllowance | None:
        """What is so of everyone of the character's type. While the catalog has
        none for it no rule of a type applies: they have Confidence, are of no
        House or kind of Mythic Companion by type, and have what The Gift lets
        anyone have."""
        return self.catalog.allowance_for(self.character.type)

    def budget(self, entry_id: str) -> CreationStage | None:
        """As `Catalog.budget`, with what their own copies chose."""
        return self.catalog.budget(entry_id, self.character.virtues_and_flaws)
