"""What a sheet is made of, as plain data: sections of entries under named
columns, each entry with its facts, its page and its worked total. None of it
says how it is drawn.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Final, Literal, Protocol

from ..catalog import (
    LONG_TEXT,
    Ability,
    Armor,
    ArtEntry,
    BookCodes,
    Catalog,
    Citation,
    House,
    MagicalTradition,
    Spell,
    VirtueOrFlaw,
    Weapon,
)
from ..records import (
    STAINED_GLASS,
    Art,
    Character,
    MedallionSet,
    PlayState,
    SagaInfo,
    Season,
)
from ..rules import (
    NO_AURA,
    ActingAura,
    Breakdown,
    Mark,
    RuleContext,
    hermetic_arts_open,
    times,
)
from ..seats import FIELDS, SeenCharacter, Standing
from .forms import Act

if TYPE_CHECKING:
    from .identity import ScoreEdits
    from .known import KnownSeal
    from .portrait import PortraitEdits


@dataclass(frozen=True, slots=True, kw_only=True)
class DatePanel:
    """The Saga date as every page says it, and what its viewer may do to it."""

    #: Such as "Wed 10 June".
    date: str
    night: bool
    #: What brings on the night, or after it the next morning.
    turn: Act | None = None
    advance_season: Act | None = None
    #: None while there is no move to undo.
    undo: Act | None = None
    #: The change that move was; None for someone who can't undo it.
    moved_at: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class PageView:
    """What every page says of its saga, read in one snapshot with the rest of
    the page, so that a front-end asks the saga nothing more to head it."""

    saga_name: str
    season: Season
    year: int
    panel: DatePanel
    #: Book and Saga source short codes active for this page.
    book_codes: BookCodes
    #: Which medallion set draws the page's season medallions.
    medallions: MedallionSet = STAINED_GLASS


@dataclass(frozen=True, slots=True, kw_only=True)
class Fact:
    """One named fact of a record or entry, in plain words."""

    label: str
    value: str
    #: Where a linked entry's text is printed, when `details` is set.
    citation: Citation | None = None
    #: Details opened when this fact is chosen; None for a plain fact.
    details: Summary | None = None
    #: Whether it goes on the line of the fact before it.
    runs_on: bool = False
    #: Whether it says that something is wrong.
    problem: bool = False
    #: The character whose sheet opens when it is chosen; empty for none.
    opens: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class Passage:
    """Lines of plain words under a title of their own, which may open a
    sentence that `lead` ends."""

    title: str = ""
    lead: str = ""
    lines: tuple[str, ...] = ()
    #: Whether it says that something is wrong.
    problem: bool = False
    #: Names its lines may hold, to be told from the rest.
    names: tuple[str, ...] = ()
    #: Whether it is a result, such as a roll's.
    figure: bool = False
    #: A word to be typed as it stands, ending the title.
    code: str = ""
    #: Whether its lines are words to be typed as they stand.
    typed: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class Remark:
    """What the rules say of an entry: that it breaks one (✘), or what should
    be so (☞)."""

    mark: Mark
    words: str
    #: What its words open with that stands out from the rest.
    opens: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class Summary:
    """A record or entry in brief: its title, line under it, named facts,
    remarks, passages, description (if any) and note."""

    title: str
    subtitle: str = ""
    facts: tuple[Fact, ...] = ()
    remarks: tuple[Remark, ...] = ()
    passages: tuple[Passage, ...] = ()
    description: str = ""
    #: True when `description` is the short summary of a longer book entry.
    abridged: bool = False
    #: The unabridged book entry text when `abridged` is True.
    full_description: str = ""
    #: The titles of books in a `description` of plain words, in their order there;
    #: None for a description with Markdown of its own.
    titles: tuple[str, ...] | None = None
    note: str = ""


def with_text(
    details: Summary,
    entry: Ability
    | Armor
    | ArtEntry
    | House
    | MagicalTradition
    | Spell
    | VirtueOrFlaw
    | Weapon,
) -> Summary:
    """`details` with what the book says of `entry`: all of it, or its summary
    with the whole beside it if that is long."""
    if len(entry.text) <= LONG_TEXT or not entry.summary:
        return replace(details, description=entry.text)
    return replace(
        details,
        description=entry.summary,
        abridged=True,
        full_description=entry.text,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class CellPick:
    """A cell of an entry that the viewer changes where it stands. The cell
    says the label of the choice in force."""

    #: The column it is under.
    column: str
    #: One for each thing it may be, each a change made at once.
    choices: tuple[Act, ...]


#: What a season was spent at, as a calendar of seasons tells one kind from
#: another.
SeasonKind = Literal[
    "laboratory", "study", "writing", "work", "adventure", "recovery", "other"
]
#: What each of them is called, in the order they are listed.
SEASON_KINDS: Final[Mapping[SeasonKind, str]] = {
    "laboratory": "Laboratory",
    "study": "Study",
    "writing": "Teaching & Writing",
    "work": "Work",
    "adventure": "Adventure",
    "recovery": "Recovery",
    "other": "Other",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class SeasonMark:
    """Where a season goes in a calendar, and how it is marked there."""

    season: Season
    year: int
    kind: SeasonKind
    #: Whether it is still to come.
    planned: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Entry:
    """One thing a section lists."""

    #: What tells it from the rest of its section, the same each time the sheet
    #: is worked out for as long as the character holds it.
    key: str
    #: What it says under each of its section's columns, in their order,
    #: its name first. Columns it says nothing under are left off the end.
    cells: tuple[str, ...]
    #: Its name where nothing beside it says which one it is, if the first cell
    #: isn't enough for that.
    alone: str = ""
    #: What is said of it in place of the cells it lacks.
    note: str = ""
    #: The words its last cell ends in that are said apart from the rest of it.
    ends_apart: str = ""
    #: Extra words search matches alongside `cells`, such as a spell's text.
    search_text: str = ""
    #: The `key` of the group it is listed in; empty for none.
    group: str = ""
    #: The Art it is, or the Form of what it is.
    art: Art | None = None
    #: How far its experience has come from its score to the next one, 0 to 1;
    #: None for what no experience buys.
    progress: float | None = None
    #: The score a bar is drawn of; None for what has none.
    score: int | None = None
    #: What a long list of these may be narrowed by, in one order for them all.
    facets: tuple[Fact, ...] = ()
    #: Whether a long list leaves it out until all of it is asked for.
    is_beyond: bool = False
    #: Where it is printed; None for one the catalog lacks.
    citation: Citation | None = None
    #: A total among its cells as the rules work it out, term by term.
    breakdown: Breakdown | None = None
    #: What the entry says in full when chosen.
    details: Summary | None = None
    #: What the viewer may do with it.
    acts: tuple[Act, ...] = ()
    #: None where none of its cells is changed in its list.
    pick: CellPick | None = None
    #: Whether its name in the list says that it breaks a rule.
    is_broken: bool = False
    #: Whether it says instead that there is advice about it.
    is_advised: bool = False
    #: Whether it is listed though it no longer holds, such as what was undone.
    is_over: bool = False
    #: What tells it from one that reads the same, such as what it gave.
    apart: tuple[str, ...] = ()
    #: None for anything but a season of a calendar.
    season: SeasonMark | None = None
    #: The character whose sheet opens when it is chosen; empty for none.
    opens: str = ""

    def __post_init__(self) -> None:
        if not self.cells:
            raise ValueError(f"{self.key} has no name to list it by.")

    def reads_as(self) -> tuple[tuple[str, ...], str]:
        """Its cells and what's said of it, its flaws of the rules included."""
        details = self.details
        if details is None:
            return self.cells, ""
        wrong = [r.words for r in details.remarks if r.mark == "\u2718"]
        return self.cells, " ".join(filter(None, (details.description, *wrong)))


def stacked(entries: Iterable[Entry]) -> tuple[tuple[Entry, int], ...]:
    """Each of `entries` once, with how many read the same as it. One that
    stands for several keeps the first's key and has the last's acts, so
    taking it off leaves the rest where they were."""
    alike: dict[object, list[Entry]] = {}
    for entry in entries:
        labels = tuple(act.label for act in entry.acts)
        same = (entry.reads_as(), entry.group, entry.note, entry.apart, labels)
        alike.setdefault(same, []).append(entry)
    return tuple(
        (
            replace(
                first,
                cells=(times(first.cells[0], len(found)), *first.cells[1:]),
                acts=found[-1].acts,
            ),
            len(found),
        )
        for found in alike.values()
        for first in found[:1]
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Group:
    """A heading some of a section's entries are listed under."""

    key: str
    title: str
    #: Whether its entries are short facts, set side by side.
    short: bool = False
    #: What is said under it when it has no entries.
    empty: str = ""
    #: What the viewer may do there with none of its entries in particular.
    acts: tuple[Act, ...] = ()
    #: The labels of what they may do with one of its entries, though not with
    #: every one: an entry has the acts open for it.
    entry_acts: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class Filter:
    """A facet a list is always narrowed by, however little that leaves out."""

    facet: str
    #: Values offered whether or not an entry has them.
    values: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class SectionView:
    #: Which section it is, as `SECTIONS` names it.
    key: str
    title: str
    #: What each cell of an entry is, in order.
    columns: tuple[str, ...]
    entries: tuple[Entry, ...]
    #: Columns in `columns` whose cells sort numerically.
    numeric_columns: tuple[str, ...] = ()
    #: In the order they are shown; an entry in none comes after them all.
    groups: tuple[Group, ...] = ()
    #: False where the groups only order the entries, and none is headed.
    headed: bool = True
    #: What it says when it lists nothing.
    empty: str = ""
    #: What the viewer may do there with none of its entries in particular. An
    #: entry with an act of the same label has that one done while it is chosen.
    acts: tuple[Act, ...] = ()
    #: As `Group.entry_acts`, for a list of no groups.
    entry_acts: tuple[str, ...] = ()
    #: As `acts`, but shown after what may be done with one entry.
    then: tuple[Act, ...] = ()
    #: What the rules say of what it lists, each on a line of its own before it.
    advice: tuple[str, ...] = ()
    #: What to know of what it lists, each on a line of its own after it.
    notes: tuple[str, ...] = ()
    #: The filters it has while it lists anything. Its entries' other facets
    #: are offered only where they differ.
    filters: tuple[Filter, ...] = ()
    #: The key of the entry marked as the one picked, in a form's table; empty for
    #: none.
    chosen: str = ""
    #: The key of the question that choosing one of its entries answers, in a form's
    #: table; empty for one that only tells. An entry whose key is none of that
    #: question's choices can't be chosen.
    answers: str = ""
    #: What the button is called that each entry to choose has of its own, in the
    #: last column with those for its acts; empty where the entry itself is chosen.
    #: With this and no `answers`, each entry's button asks, in a box of its own,
    #: the question whose key is that entry's.
    chosen_by: str = ""

    @property
    def is_each_asked(self) -> bool:
        """Whether each of its entries answers a question of its own."""
        return bool(self.chosen_by) and not self.answers

    def __post_init__(self) -> None:
        keys = [entry.key for entry in self.entries]
        groups = [group.key for group in self.groups]
        for each in (keys, groups):
            if "" in each or len(set(each)) < len(each):
                raise ValueError(f"{self.title} lists two that can't be told apart.")
        if not set(self.numeric_columns) <= set(self.columns):
            raise ValueError(f"{self.title} names a numeric column it lacks.")
        if self.chosen and self.chosen not in keys:
            raise ValueError(f"{self.title} marks one it doesn't list.")
        for entry in self.entries:
            if entry.group and entry.group not in groups:
                raise ValueError(f"{self.title} has no group {entry.group!r}.")
            if len(entry.cells) + bool(entry.note) > len(self.columns):
                raise ValueError(f"{self.title} lists more than it has columns for.")
            if entry.pick and dict(zip(self.columns, entry.cells, strict=False)).get(
                entry.pick.column
            ) not in {each.label for each in entry.pick.choices}:
                raise ValueError(f"{entry.key} is none of what it may be changed to.")


@dataclass(frozen=True, slots=True, kw_only=True)
class Confidence:
    score: int
    #: Those left to spend.
    points: int


@dataclass(frozen=True, slots=True, kw_only=True)
class StateLabel:
    """One thing that weighs on a character, in a few words for their header."""

    words: str
    #: `danger` for harm, `warning` for anything else so of them.
    tone: Literal["danger", "warning"]


@dataclass(frozen=True, slots=True, kw_only=True)
class SheetView(PageView):
    """A record's sheet as one viewer may have it."""

    id: str
    name: str
    subtitle: str
    summary: Summary
    sections: tuple[SectionView, ...]
    play_state: PlayState
    #: What moves them to the other state, for whoever may.
    move: Act | None = None
    #: What deletes them, for whoever may.
    delete: Act | None = None
    #: Whether the viewer may open their Creation Worksheet.
    has_worksheet: bool = False
    #: Whether the viewer may open their Diary.
    has_diary: bool = False
    #: Their kept portrait, by name; empty for none.
    portrait: str = ""
    #: None for a viewer who may not change it.
    portraits: PortraitEdits | None = None
    #: A magus's House, by catalog id; empty for anyone else.
    house: str = ""
    #: None for one who has no Confidence.
    confidence: Confidence | None = None
    #: What of the season now under way won't keep them well; None for nothing.
    season_remark: Remark | None = None
    #: Who they are in a few facts.
    glance: tuple[Fact, ...] = ()
    #: What weighs on them now, the worst first.
    labels: tuple[StateLabel, ...] = ()
    is_dead: bool = False
    #: What the viewer may change of who they are.
    acts: tuple[Act, ...] = ()
    #: None for a viewer who may not change a score.
    scores: ScoreEdits | None = None
    #: Whether the players know of them; None for whoever may not change it.
    seal: KnownSeal | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SeenContext:
    """A sheet's read context whose character has been projected through
    `seats.as_seen` for one viewer, so strict pyright refuses a raw
    `Character` at the port seam."""

    saga: SagaInfo
    seen: SeenCharacter
    catalog: Catalog
    aura: ActingAura = NO_AURA

    @property
    def character(self) -> Character:
        return self.seen.character

    @property
    def standing(self) -> Standing:
        return self.seen.standing

    @property
    def rules(self) -> RuleContext:
        return RuleContext(
            saga=self.saga,
            character=self.seen.character,
            aura=self.aura,
            catalog=self.catalog,
        )


class SectionSlot(Protocol):
    """What one section of a character's sheet lists. The character in
    `context` has been projected through `seats.as_seen` for the sheet's
    viewer."""

    def __call__(self, context: SeenContext) -> tuple[Entry, ...]: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Section:
    title: str
    #: What each cell of its entries is, in order.
    columns: tuple[str, ...]
    #: The `Character` fields it shows or works its totals out from: a viewer
    #: who may not read every one is shown no such section.
    reads: tuple[str, ...]
    entries: SectionSlot
    #: Columns in `columns` whose cells sort numerically.
    numeric_columns: tuple[str, ...] = ()
    #: The groups its entries are in.
    groups: Callable[[SeenContext], tuple[Group, ...]] = lambda _: ()
    #: What it says when it lists nothing.
    empty: str = ""
    #: Whether this section applies to the projected character in `context`.
    given: Callable[[SeenContext], bool] = lambda _context: True

    def __post_init__(self) -> None:
        if not set(self.reads) <= set(FIELDS[Character].fields):
            raise ValueError(f"{self.title} reads what no character has.")


def for_magi(context: SeenContext) -> bool:
    """`Section.given` for Hermetic magic sections (DE pp. 270-271): shown to
    any character whose Hermetic Arts are open."""
    return hermetic_arts_open(context.rules)
