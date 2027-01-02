"""A character laid out for paper: the blocks of its printed sheet, in order,
and where the pages break between them.

This is the printed sheet's content and order, not its drawing: the
desktop measures each block at its column width, asks `paginate` where the
pages break, and draws them. So the paper is laid out once, here, in the
core, from the same `SheetView` the screen shows (`port/printing.py` reads
it).

The rules the pages keep: nothing is cut by a page edge (a block goes on a
page whole, or on the next). A section may run on to the next page: a
table is split between its rows with its header again at the top of each
part, and two columns side by side each run on. A heading goes on a page
only with the first part of what it heads, and the Combat box only with
Weapons and Equipment. A big part of a sheet (a magus's Arts) starts a
page only when less than about a third of the page is left; the Grimoire
and the story always start one.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Final, Literal

from .records import FORMS, TECHNIQUES
from .rules import (
    FATIGUE_LEVELS,
    WOUND_PENALTIES,
    in_points,
    short_arts,
    times,
    wound_ranges,
)
from .style.palettes import LIGHT_AND_DARK, SCRIPTORUM

if TYPE_CHECKING:
    from .catalog import Spell as Learned
    from .port.sheet import Entry as Listed
    from .port.sheet import SectionView, SheetView

# ---------------------------------------------------------------- options

type Paper = Literal["Letter", "A4"]
type Copy = Literal["player", "storyguide"]
type SheetKind = Literal["play", "full"]

LETTER: Final = "Letter"
A4: Final = "A4"
#: Each paper size in points (1/72 inch), portrait.
PAPER_POINTS: Final[dict[Paper, tuple[float, float]]] = {
    LETTER: (612.0, 792.0),
    A4: (595.0, 842.0),
}

#: Who a copy is for: the table (what the players may read) or the
#: storyguide (everything).
PLAYER_COPY: Final = "player"
STORYGUIDE_COPY: Final = "storyguide"
#: A character's sheet: a short one to play from, or the whole record.
PLAY_SHEET: Final = "play"
FULL_RECORD: Final = "full"
#: The theme a sheet is printed in: each in its House's colours (a magus,
#: their laboratory and familiar in their House's theme; anything else in
#: Scriptorum), or a theme by name (style.palettes).
HOUSE_COLOURS = "house"


@dataclass(frozen=True)
class PrintOptions:
    """What the person chooses before printing: the paper, whether the
    pages are textured parchment or plain white, who the copy is for, for
    a character a play sheet or the full record, and the theme
    (HOUSE_COLOURS or a theme's name); and, not chosen there but passed by
    the desktop, whether the app is dark, the brightness a sheet on the
    theme's paper prints in."""

    paper: Paper = LETTER
    textured: bool = True
    copy: Copy = PLAYER_COPY
    sheet: SheetKind = FULL_RECORD
    theme: str = HOUSE_COLOURS
    dark: bool = False

    @property
    def prints_dark(self) -> bool:
        """Whether the sheet is printed in its theme's dark palette: on the
        theme's paper in the app's brightness; on plain white never, so no
        pale ink is put on white."""
        return self.dark and self.textured


#: US Letter on textured parchment, a Player copy of the full record, each
#: in its House's colours.
DEFAULT_OPTIONS = PrintOptions()


# ---------------------------------------------------------------- blocks


@dataclass(frozen=True)
class Symbol:
    """A symbol drawn beside a word: an Art's ("art", "Creo"), or an
    Ability's mark ("ability", "Magic Theory", "Arcane")."""

    kind: Literal["art", "ability"]
    name: str
    category: str = ""


@dataclass(frozen=True)
class Cell:
    """A table cell: its text, how it is set ("" plain, "italic", "bold"),
    and any symbol before it."""

    text: str
    style: Literal["", "italic", "bold"] = ""
    symbol: Symbol | None = None


@dataclass(frozen=True)
class Column:
    """A table column: its title, its share of the width, its alignment
    ("l", "c", "r")."""

    title: str
    width: float
    align: Literal["l", "c", "r"] = "l"


@dataclass(frozen=True)
class Title:
    """The record's name in the title face, and the line under it."""

    name: str
    subtitle: str


@dataclass(frozen=True)
class Heading:
    """A chapter's (level 1) or section's (level 2) heading."""

    text: str
    level: int = 1
    symbol: Symbol | None = None


@dataclass(frozen=True)
class ScoreBoxes:
    """Scores in boxes side by side, a big number over a label: the
    Characteristics."""

    items: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Facts:
    """Labelled values in a grid, a small label over each value."""

    facts: tuple[tuple[str, str], ...]
    columns: int = 4


@dataclass(frozen=True)
class Paragraph:
    text: str
    #: Set small and in italic, as a note.
    note: bool = False


@dataclass(frozen=True)
class Table:
    """A ruled table. `groups` puts a group's name (an Ability category)
    above the row at its index. A `two_up` table sets its rows in two
    columns side by side, each with the header, the second going on where
    the first ends."""

    columns: tuple[Column, ...]
    rows: tuple[tuple[Cell, ...], ...]
    groups: tuple[tuple[int, str], ...] = ()
    two_up: bool = False

    def group_of(self, row: int) -> str:
        """The name of the group the row at `row` is in ("" for none)."""
        found = ""
        for index, name in self.groups:
            if index > row:
                break
            found = name
        return found


@dataclass(frozen=True)
class Entry:
    """A Virtue or Flaw: its name, its tier and category, a summary, set as
    one run of text to save the page."""

    name: str
    note: str
    summary: str


@dataclass(frozen=True)
class Flow:
    """Blocks set as one stream in two columns of equal height, the first
    going on into the second; a heading never ends a column. Over more
    than a page each page fills both columns, the last balanced."""

    blocks: tuple[Block, ...]


@dataclass(frozen=True)
class Columns:
    """Two runs of blocks side by side; each runs on to the next page where
    the page ends, between its blocks."""

    left: tuple[Block, ...]
    right: tuple[Block, ...]
    #: The left run's share of the width.
    split: float = 0.5


@dataclass(frozen=True)
class FatigueRow:
    name: str
    penalty: str
    recovery: str


@dataclass(frozen=True)
class WoundRow:
    name: str
    #: The damage that gives it, for the character's Size.
    range: str
    penalty: str


@dataclass(frozen=True)
class Condition:
    """Fatigue Levels beside Wounds, kept together, their boxes empty to tick
    in pencil."""

    fatigue: tuple[FatigueRow, ...]
    wounds: tuple[WoundRow, ...]


@dataclass(frozen=True)
class CombatSummary:
    """Soak and Encumbrance, with room for the armour worn, its modifiers and
    the Load."""

    soak: str
    encumbrance: str


#: The Weapons table's totals and the sums that make them.
WEAPON_SUMS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("Init", "Qik + Weap − Enc", ("+", "−", "=")),
    ("Atk", "Dex + Abil + Weap", ("+", "+", "=")),
    ("Dfn", "Qik + Abil + Weap", ("+", "+", "=")),
    ("Dam", "Str + Weap", ("+", "=")),
)


@dataclass(frozen=True)
class Weapons:
    """Blank rows to pencil weapons in, with the sums as the printed sheet
    gives them."""

    lines: int


@dataclass(frozen=True)
class Equipment:
    """Ruled lines in two columns, to pencil gear in."""

    lines: int


@dataclass(frozen=True)
class GrimoireTitle:
    """The Grimoire's own title, centred."""

    owner: str


@dataclass(frozen=True)
class Spell:
    """A spell as the book sets it: its name, arts and level, Range,
    Duration and Target, the Casting Total, and its description when the
    full Grimoire is chosen."""

    name: str
    arts: str
    parameters: str
    casting: str
    description: str = ""


@dataclass(frozen=True)
class Blanks:
    """Ruled lines in two columns, to pencil in what changes in play (raw
    vis not yet gathered, stores)."""

    lines: int = 2


@dataclass(frozen=True)
class NewPage:
    """The next block starts a page; a `soft` one only when less than
    about a third of the page is left."""

    soft: bool = False


Block = (
    Title
    | Heading
    | ScoreBoxes
    | Facts
    | Paragraph
    | Table
    | Entry
    | Flow
    | Columns
    | Condition
    | CombatSummary
    | Weapons
    | Equipment
    | GrimoireTitle
    | Spell
    | Blanks
    | NewPage
)


def keeps_with_next(block: Block) -> bool:
    """Whether `block` goes on a page only with the block after it: a
    heading with what it heads, and the Combat box with Weapons and
    Equipment, so those never sit alone on a page."""
    return isinstance(block, Heading | CombatSummary | Weapons)


@dataclass
class Document:
    """A record's printed sheet: its name (the running head), the line the
    foot of each page repeats, and its blocks in order."""

    title: str
    subtitle: str
    blocks: list[Block] = field(default_factory=list[Block])
    #: The House whose colours it may be printed in, by catalog id.
    house: str = ""


def theme_for(doc: Document, options: PrintOptions) -> str:
    """The theme `doc` prints in: the one chosen, or its House's; Scriptorum
    for a House with none, or no House."""
    named = {f"house_{name.lower().replace(' ', '_')}": name for name in LIGHT_AND_DARK}
    chosen = options.theme
    theme = named.get(doc.house, "") if chosen == HOUSE_COLOURS else chosen
    return theme if theme in LIGHT_AND_DARK else SCRIPTORUM.name


# ---------------------------------------------------------------- pagination


@dataclass(frozen=True)
class Piece:
    """A block as the paginator sees it: how tall it is, the space after
    it, and whether it must go on a page with what follows (a heading).

    A table also gives its header's and each row's height, so it can be
    split between rows; a `two_up` one sets its rows in two columns, and
    gives the rows a group starts at (`breaks`, where a column is best
    split) and the height of a group's name set again atop a column that
    starts inside it (`cont`). Columns side by side give each run's block
    heights (`runs`) and which of those are kept with the next
    (`run_keeps`). A `soft` new page breaks only when little is left."""

    height: float
    gap: float = 0.0
    keep_with_next: bool = False
    new_page: bool = False
    header: float = 0.0
    rows: tuple[float, ...] = ()
    soft: bool = False
    two_up: bool = False
    breaks: tuple[int, ...] = ()
    cont: float = 0.0
    runs: tuple[tuple[float, ...], ...] = ()
    run_keeps: tuple[tuple[bool, ...], ...] = ()
    #: Kept whole, from a new page if need be (a Grimoire's spell), and
    #: split between its rows only when it is longer than a page.
    whole: bool = False
    #: Room kept under its last row for what follows, which is never alone at
    #: the top of a page (not for a `two_up` table).
    tail: float = 0.0


@dataclass(frozen=True)
class Placement:
    """Where a piece goes on its page: `index` into the pieces, the top,
    and for part of a split table the rows (`first` to `last`, exclusive)
    and whether its header is repeated above them. Part of a two-up table
    or of columns side by side gives each column's span (`spans`, first
    and last, exclusive)."""

    index: int
    top: float
    first: int = 0
    last: int = 0
    header: bool = True
    spans: tuple[tuple[int, int], ...] = ()


#: The fewest rows of a table set at the foot of a page: a shorter table
#: moves whole.
MIN_ROWS = 3
#: A soft new page breaks when the page is filled past this share.
SOFT_BREAK = 2 / 3


def _inside_group(piece: Piece, row: int) -> bool:
    """Whether a group that starts above that row goes on at it. The rows above
    the first group are in none."""
    return row not in piece.breaks and any(start < row for start in piece.breaks)


def column_height(piece: Piece, first: int, last: int) -> float:
    """The height of a two-up table's rows `first` to `last` set as one
    column, with its group's name set again atop it when it starts inside
    a group."""
    if first >= last:
        return 0.0
    again = piece.cont if _inside_group(piece, first) else 0.0
    return again + sum(piece.rows[first:last])


def balance(piece: Piece, first: int, last: int) -> int:
    """Where a two-up table's rows `first` to `last` are best split between
    its two columns: as even as can be, at the start of a group where that
    costs little."""
    best, best_cost = last, float("inf")
    for split in range(first + 1, last + 1):
        tall = max(
            column_height(piece, first, split), column_height(piece, split, last)
        )
        inside = split < last and _inside_group(piece, split)
        cost = tall + (2 * piece.cont if inside else 0.0)
        if cost < best_cost:
            best, best_cost = split, cost
    return best


def two_up_height(piece: Piece) -> float:
    """A two-up table's height when it is set whole: its header and the
    taller of its balanced columns."""
    split = balance(piece, 0, len(piece.rows))
    n = len(piece.rows)
    return piece.header + max(
        column_height(piece, 0, split), column_height(piece, split, n)
    )


class _Paginator:
    """Lays pieces onto pages top to bottom, keeping track of the page
    being filled and how far down it is."""

    def __init__(self, pieces: Sequence[Piece], page_height: float) -> None:
        self.pieces = pieces
        self.height = page_height
        self.pages: list[list[Placement]] = [[]]
        self.y = 0.0

    def new_page(self) -> None:
        if self.pages[-1]:
            self.pages.append([])
        self.y = 0.0

    def splits(self, piece: Piece) -> bool:
        """Whether a piece may run on to the next page: columns side by
        side, a table long enough to leave the fewest rows on each, or any
        rows longer than a page with the room kept under them."""
        if piece.rows and piece.height + piece.tail > self.height:
            return True
        if piece.whole:
            return False
        return bool(piece.runs) or len(piece.rows) >= 2 * MIN_ROWS

    def first_part(self, piece: Piece) -> float:
        """The room a piece needs to start on this page."""
        if piece.runs:
            start = max(sum(run[:2]) for run in piece.runs)
            return min(piece.height, start)
        if self.splits(piece):
            return min(piece.height, piece.header + sum(piece.rows[:MIN_ROWS]))
        return piece.height + piece.tail

    def run_from(self, i: int) -> list[int]:
        """The piece at `i` with any it is kept with: a heading and the
        piece it heads, Combat & Condition's parts."""
        run = [i]
        while self.pieces[run[-1]].keep_with_next and run[-1] + 1 < len(self.pieces):
            if self.pieces[run[-1] + 1].new_page:
                break
            run.append(run[-1] + 1)
        return run

    def place(self, k: int) -> None:
        piece = self.pieces[k]
        if self.y and self.y + piece.height > self.height:
            self.new_page()
        self.pages[-1].append(Placement(k, self.y))
        self.y += piece.height + piece.gap

    def place_split(self, k: int) -> None:
        """A table that runs on, split between its rows, its header at the
        top of each part."""
        piece = self.pieces[k]
        first = 0
        while first < len(piece.rows):
            room = self.height - self.y - piece.header
            last = first
            while last < len(piece.rows) and piece.rows[last] <= room:
                room -= piece.rows[last]
                last += 1
            if last == first:
                if self.y:
                    self.new_page()
                    continue
                last = first + 1  # a row taller than a page
            if last == len(piece.rows) and room < piece.tail and last - first > 1:
                last -= 1
            left = len(piece.rows) - last
            if 0 < left < MIN_ROWS and last - first - (MIN_ROWS - left) >= MIN_ROWS:
                # Never leave a row or two alone at the top of a page.
                last -= MIN_ROWS - left
            self.pages[-1].append(Placement(k, self.y, first, last))
            self.y += piece.header + sum(piece.rows[first:last])
            first = last
            if first < len(piece.rows):
                self.new_page()
        self.y += piece.gap

    def fill(self, piece: Piece, first: int, room: float) -> int:
        """How far a two-up table's column starting at row `first` goes in
        `room`."""
        last = first
        while last < len(piece.rows) and (
            column_height(piece, first, last + 1) <= room
        ):
            last += 1
        return last

    def place_two_up(self, k: int) -> None:
        """A two-up table that runs on: on each page its first column is
        filled, then its second, and the last page's rows are balanced."""
        piece = self.pieces[k]
        n, first = len(piece.rows), 0
        while first < n:
            room = self.height - self.y - piece.header
            split = balance(piece, first, n)
            tall = max(
                column_height(piece, first, split), column_height(piece, split, n)
            )
            if tall <= room:
                self.pages[-1].append(
                    Placement(k, self.y, spans=((first, split), (split, n)))
                )
                self.y += piece.header + tall
                break
            middle = self.fill(piece, first, room)
            if middle == first:
                if self.y:
                    self.new_page()
                    continue
                middle = first + 1  # a row taller than a page
            last = max(self.fill(piece, middle, room), middle)
            self.pages[-1].append(
                Placement(k, self.y, spans=((first, middle), (middle, last)))
            )
            self.y += piece.header + max(
                column_height(piece, first, middle), column_height(piece, middle, last)
            )
            first = last
            if first < n:
                self.new_page()
        self.y += piece.gap

    def place_runs(self, k: int) -> None:
        """Columns side by side that run on: each column takes the blocks
        that fit, never ending on one kept with the next, and goes on on
        the next page."""
        piece = self.pieces[k]
        at = [0] * len(piece.runs)
        while any(a < len(run) for a, run in zip(at, piece.runs, strict=True)):
            room = self.height - self.y
            ends, used = list[int](), list[float]()
            for c, run in enumerate(piece.runs):
                end, tall = at[c], 0.0
                while end < len(run) and tall + run[end] <= room:
                    tall += run[end]
                    end += 1
                while end > at[c] and end < len(run) and piece.run_keeps[c][end - 1]:
                    end -= 1
                    tall -= run[end]
                ends.append(end)
                used.append(tall)
            if ends == at:
                if self.y:
                    self.new_page()
                    continue
                ends = [min(a + 1, len(run)) for a, run in zip(at, piece.runs)]
                used = [sum(run[a:e]) for a, e, run in zip(at, ends, piece.runs)]
            self.pages[-1].append(
                Placement(k, self.y, spans=tuple(zip(at, ends, strict=True)))
            )
            self.y += max(used)
            at = ends
            if any(a < len(run) for a, run in zip(at, piece.runs, strict=True)):
                self.new_page()
        self.y += piece.gap

    def lay_out(self) -> list[list[Placement]]:
        i = 0
        while i < len(self.pieces):
            piece = self.pieces[i]
            if piece.new_page:
                if not piece.soft or self.y > self.height * SOFT_BREAK:
                    self.new_page()
                i += 1
                continue
            run = self.run_from(i)
            need = sum(self.pieces[k].height + self.pieces[k].gap for k in run[:-1])
            need += self.first_part(self.pieces[run[-1]])
            if self.y and self.y + need > self.height:
                self.new_page()
            for k in run:
                piece = self.pieces[k]
                tall = piece.height + piece.tail
                if not self.splits(piece) or self.y + tall <= self.height:
                    self.place(k)
                elif piece.runs:
                    self.place_runs(k)
                elif piece.two_up:
                    self.place_two_up(k)
                else:
                    self.place_split(k)
            i = run[-1] + 1
        return [page for page in self.pages if page] or [[]]


def paginate(pieces: Sequence[Piece], page_height: float) -> list[list[Placement]]:
    """The pages, each a list of placements, for `pieces` on pages whose
    printed area is `page_height` tall."""
    return _Paginator(pieces, page_height).lay_out()


# ---------------------------------------------------------------- a character


@dataclass(frozen=True, slots=True, kw_only=True)
class KnownSpell:
    """A spell a magus knows. One the catalog lacks has only a name, and a
    note of why."""

    name: str
    note: str = ""
    spell: Learned | None = None
    #: Before the die, with any mark on it.
    casting_total: str = ""

    @property
    def arts_and_level(self) -> str:
        if (it := self.spell) is None:
            return self.note
        arts = short_arts(it.technique, it.form, it.requisites)
        return f"{arts} {it.level}" + (" · Ritual" if it.ritual else "")


@dataclass(frozen=True, slots=True, kw_only=True)
class PrintedCharacter:
    """A character as one copy's reader may have them: their sheet as it is
    shown, and what paper says that it doesn't."""

    sheet: SheetView
    spells: tuple[KnownSpell, ...]
    #: What the mark on their Casting Totals means; empty if none has one.
    marked: str = ""
    size: int
    soak: int
    encumbrance: int


def signed(n: int | None) -> str:
    """A modifier; "" where the book gives none."""
    return f"+{n}" if n and n > 0 else str("" if n is None else n).replace("-", "−")


def _time(minutes: int) -> str:
    if not minutes:
        return ""
    return f"{minutes} min." if minutes < 60 else f"{minutes // 60} hr."


def _damage(low: int, high: int | None) -> str:
    if high is None:
        return f"{low}+"
    return str(low) if low == high else f"{low}–{high}"


def condition(size: int) -> Condition:
    """Fatigue and Wounds for someone of that Size."""
    return Condition(
        tuple(
            FatigueRow(each.name, signed(each.penalty), _time(each.recovery))
            for each in FATIGUE_LEVELS
        ),
        tuple(
            WoundRow(
                each.name,
                _damage(each.low, each.high),
                signed(WOUND_PENALTIES[each.name]),
            )
            for each in wound_ranges(size)
        ),
    )


def _combat(character: PrintedCharacter, *, play: bool = False) -> list[Block]:
    """Combat & Condition, as the printed ArM5 sheet sets it out: fewer lines
    to pencil in on a play sheet."""
    lines = 1 if play else 5
    return [
        Heading("Combat & Condition"),
        condition(character.size),
        CombatSummary(signed(character.soak), str(character.encumbrance)),
        Weapons(lines),
        Equipment(lines),
    ]


def _cells(entry: Listed, columns: int) -> tuple[str, ...]:
    """What `entry` says under each column, its note where it says nothing."""
    said = (*entry.cells, entry.note) if entry.note else entry.cells
    return (*said, *[""] * columns)[:columns]


def _groups(section: SectionView) -> Iterator[tuple[str, tuple[Listed, ...]]]:
    """Its entries under each of its groups' titles, those in none first."""
    for key, title in (("", ""), *((g.key, g.title) for g in section.groups)):
        if found := tuple(e for e in section.entries if e.group == key):
            yield " ".join(title.split()), found


def _experience(cell: str) -> str:
    return cell.removesuffix(" xp").replace(" ", "")


def _told(section: SectionView) -> tuple[tuple[str, str], ...]:
    """Its facts, any nobody has recorded left off."""
    pairs = (_cells(entry, 2) for entry in section.entries if not entry.group)
    return tuple((label, value) for label, value in pairs if value)


def _abilities(section: SectionView) -> list[Block]:
    """In two columns, by category."""
    rows: list[tuple[Cell, ...]] = []
    groups: list[tuple[int, str]] = []
    for title, entries in _groups(section):
        groups += [(len(rows), title)] if title else []
        for entry in entries:
            name, specialty, score, xp = _cells(entry, 4)
            rows.append(
                (
                    Cell(name, symbol=Symbol("ability", name, title)),
                    Cell(specialty, "italic"),
                    Cell(score, "bold"),
                    Cell(_experience(xp)),
                )
            )
    columns = (
        Column("Ability", 0.45),
        Column("Specialty", 0.26),
        Column("Score", 0.13, "c"),
        Column("Exp.", 0.16, "r"),
    )
    table = Table(columns, tuple(rows), tuple(groups), two_up=True)
    return [Heading("Abilities"), table] if rows else []


def _taken(entries: Sequence[Listed]) -> list[Entry]:
    """Each Virtue or Flaw, run in on one line of text with what's wrong with
    it (✘) after its summary. One taken more than once is printed once, as
    "Great Intelligence × 2", to save the paper."""
    found: list[Entry] = []
    for entry in entries:
        name, *rest = _cells(entry, 3)
        note = " · ".join(filter(None, rest))
        found.append(Entry(name, note, entry.reads_as()[1]))
    return [
        replace(entry, name=times(entry.name, n)) for entry, n in Counter(found).items()
    ]


def _alone(entry: Listed) -> Listed:
    """`entry` under the name it goes by with nothing beside it."""
    return (
        replace(entry, cells=(entry.alone, *entry.cells[1:])) if entry.alone else entry
    )


def _virtues_and_flaws(section: SectionView) -> list[Block]:
    """The Virtues, then the Flaws, as one stream in two balanced columns."""
    stream: list[Block] = []
    for title, entries in _groups(section):
        stream += [Heading(title, 2)] if title else []
        stream += _taken(entries)
    return [Heading("Virtues & Flaws"), Flow(tuple(stream))] if stream else []


def _virtue_and_flaw_names(section: SectionView) -> list[Block]:
    """The Virtues beside the Flaws, by name only."""
    names = {
        title.split(" ·")[0]: Paragraph(
            ", ".join(e.name for e in _taken([_alone(each) for each in entries]))
        )
        for title, entries in _groups(section)
    }
    loose = [names.pop("")] if "" in names else []
    left, right = (
        (Heading(kind, 2), names[kind]) if kind in names else ()
        for kind in ("Virtues", "Flaws")
    )
    return [*loose, Columns(left, right)] if names else [*loose]


def _named_scores(section: SectionView) -> tuple[tuple[str, str], ...]:
    """Each entry's name and score, a negative one with a minus sign."""
    return tuple((e.cells[0], e.cells[1].replace("-", "−")) for e in section.entries)


def _characteristics(section: SectionView) -> list[Block]:
    return [ScoreBoxes(_named_scores(section))]


def _scores(section: SectionView) -> list[Block]:
    """Personality Traits or Reputations, with their scores."""
    pairs = _named_scores(section)
    return [Heading(section.title, 2), Facts(pairs)] if pairs else []


def _arts_table(section: SectionView, kind: str, *, two_up: bool = False) -> Table:
    rows = [_cells(entry, 3) for entry in section.entries if entry.group == kind]
    return Table(
        (Column("Art", 0.55), Column("Score", 0.2, "c"), Column("Exp.", 0.25, "r")),
        tuple(
            (
                Cell(name, "italic", Symbol("art", name)),
                Cell(score, "bold"),
                Cell(_experience(xp)),
            )
            for name, score, xp in rows
        ),
        two_up=two_up,
    )


def _arts(section: SectionView) -> list[Block]:
    """The Techniques beside the Forms, which are in two columns."""
    techniques = (_arts_table(section, "technique"),)
    forms = (_arts_table(section, "form", two_up=True),)
    return [Heading("Hermetic Arts"), Columns(techniques, forms, 1 / 3)]


def _casting_scores(section: SectionView) -> list[Block]:
    """Every Technique's row under every Form."""
    totals = {entry.key: entry.cells[2] for entry in section.entries}
    return [
        Heading("Casting Scores", 2),
        Table(
            (
                Column("", 0.17),
                *(Column(form[:2].capitalize(), 0.083, "c") for form in FORMS),
            ),
            tuple(
                (
                    Cell(
                        technique.capitalize(),
                        "italic",
                        Symbol("art", technique.capitalize()),
                    ),
                    *(Cell(totals[f"{technique} {form}"]) for form in FORMS),
                )
                for technique in TECHNIQUES
            ),
        ),
    ]


def _raw_vis(section: SectionView) -> list[Block]:
    """Each lot, then a line to pencil another in on."""
    shares = (0.2, 0.1, 0.42, 0.28)
    columns = tuple(
        Column(title, share, "r" if title in section.numeric_columns else "l")
        for title, share in zip(section.columns, shares, strict=True)
    )
    rows = tuple(
        (Cell(art, symbol=Symbol("art", art)), *map(Cell, rest))
        for art, *rest in (entry.cells for entry in section.entries)
    )
    table = [Table(columns, rows)] if rows else []
    return [Heading(section.title, 2), *table, Blanks(1)]


def _by_form(spells: Sequence[KnownSpell]) -> list[KnownSpell]:
    """The Grimoire's order: by Form, highest level first, then by name."""

    def order(spell: KnownSpell) -> tuple[int, int, str]:
        if (it := spell.spell) is None:
            return len(FORMS), 0, spell.name
        return FORMS.index(it.form), -it.level, spell.name

    return sorted(spells, key=order)


def _meaning(marked: str) -> list[Block]:
    return [Paragraph(marked, note=True)] if marked else []


def _spell_lines(spells: Sequence[KnownSpell], marked: str) -> list[Block]:
    """The spells one line each, then what the mark on any means."""
    if not spells:
        return []
    columns = (
        Column("Spell", 0.38),
        Column("Arts & Level", 0.18),
        Column("R / D / T", 0.32),
        Column("Casting", 0.12, "c"),
    )
    rows: list[tuple[Cell, ...]] = []
    for known in _by_form(spells):
        reach = total = ""
        if (it := known.spell) is not None:
            reach = f"{it.range} / {it.duration} / {it.target}"
            total = known.casting_total
        words = known.arts_and_level, reach, total
        rows.append((Cell(known.name, "bold"), *map(Cell, words)))
    return [Heading("Spells", 2), Table(columns, tuple(rows)), *_meaning(marked)]


def _grimoire(owner: str, spells: Sequence[KnownSpell], marked: str) -> list[Block]:
    """The spells by Form, each with its description. A spell is a block,
    so it is split between pages only when it is longer than one."""
    if not spells:
        return []
    blocks: list[Block] = [NewPage(), GrimoireTitle(owner), *_meaning(marked)]
    last = ""
    for known in _by_form(spells):
        it = known.spell
        form = it.form.capitalize() if it else "Unknown"
        if form != last:
            blocks.append(Heading(form, 2, Symbol("art", form) if it else None))
            last = form
        said = ("", "", "")
        if it is not None:
            reach = f"R: {it.range}, D: {it.duration}, T: {it.target}"
            said = reach, f"Casting Total {known.casting_total} + die", it.text
        blocks.append(Spell(known.name, known.arts_and_level, *said))
    return blocks


def _paragraphs(text: str) -> list[Block]:
    """Words as paragraphs, one for each run of lines a blank line ends."""
    return [Paragraph(part.strip()) for part in text.split("\n\n") if part.strip()]


def _secrets(section: SectionView) -> list[Block]:
    """Each under its title and marked revealed or not: whatever the copy's
    reader may read."""
    blocks: list[Block] = [Heading("Secrets")] if section.entries else []
    for entry in section.entries:
        title, state = _cells(entry, 2)
        hidden = state == "Not revealed"
        blocks += [
            Heading(title, 2),
            *_paragraphs(entry.details.description if entry.details else ""),
            Paragraph(f"{state} to the players" if hidden else state, note=True),
        ]
    return blocks


def _biography(section: SectionView) -> list[Block]:
    """The short facts, then what is written at length."""
    facts = _told(section)
    blocks: list[Block] = [Facts(facts)] if facts else []
    for title, entries in _groups(section):
        if title:
            blocks.append(Heading(title, 2))
            blocks += [b for e in entries for b in _paragraphs(e.cells[1])]
    return [Heading("Description & Biography"), *blocks] if blocks else []


def _notes(section: SectionView) -> list[Block]:
    words = [b for entry in section.entries for b in _paragraphs(entry.cells[0])]
    return [Heading(section.title), *words] if words else []


def _goals(section: SectionView) -> list[Block]:
    """Each in its own words, with what it aims at and whether it is met."""
    said: list[Block] = []
    for entry in section.entries:
        met, words, aim, _readers = _cells(entry, 4)
        after = ", ".join(each for each in (aim, met) if each)
        said.append(Paragraph(f"{words} ({after})" if after else words))
    return [Heading(section.title), *said] if said else []


def _hermetic_background(section: SectionView) -> list[Block]:
    facts = _told(section)
    blocks: list[Block] = [Facts(facts, 3)] if facts else []
    for group in section.groups:
        pairs = [e.cells for e in section.entries if e.group == group.key]
        under: list[Block] = [b for _, said in pairs for b in _paragraphs(said)]
        if group.short:
            under = [Facts(tuple((label, said) for label, said in pairs), 3)]
        if under:
            blocks += [Heading(group.title, 2), *under]
    return [Heading("Hermetic Background"), *blocks] if blocks else []


#: How each section of the sheet is set on the full record, by its key.
_FULL: dict[str, Callable[[SectionView], list[Block]]] = {
    "characteristics": _characteristics,
    "personality_traits": _scores,
    "reputations": _scores,
    "abilities": _abilities,
    "virtues_and_flaws": _virtues_and_flaws,
    "hermetic_background": _hermetic_background,
    "arts": _arts,
    "casting_scores": _casting_scores,
    "raw_vis": _raw_vis,
    "biographical_detail": _biography,
    "goals": _goals,
    "notes": _notes,
    "secrets": _secrets,
    "known_secrets": _secrets,
}
#: As `_FULL`, on a play sheet.
_PLAY = {**_FULL, "virtues_and_flaws": _virtue_and_flaw_names}


def _at_a_glance(sheet: SheetView) -> Facts:
    held = sheet.confidence
    confidence = f"{held.score} ({in_points(held.points)})" if held else ""
    facts = (*((f.label, f.value) for f in sheet.glance), ("Confidence", confidence))
    return Facts(tuple(fact for fact in facts if fact[1] not in ("", "—")))


def character_document(
    character: PrintedCharacter, options: PrintOptions = DEFAULT_OPTIONS
) -> Document:
    """A character's printed sheet, the play sheet or the full record as
    `options` chooses. A section they have none of, or that the copy's reader
    may not read, is left off."""
    play = options.sheet == PLAY_SHEET
    writers, sheet = _PLAY if play else _FULL, character.sheet

    def parts(*keys: str) -> list[Block]:
        found = {section.key: section for section in sheet.sections}
        return [b for key in keys if key in found for b in writers[key](found[key])]

    magic = parts("arts", "casting_scores")
    # A magus has the heading even with none, to pencil in what they gather.
    magic += parts("raw_vis") if magic else []
    held = any(s.key == "raw_vis" and s.entries for s in sheet.sections)
    alone = held and not magic
    vis = [Heading("Raw Vis"), *parts("raw_vis")[1:]] if alone else []
    blocks = [Title(sheet.name, sheet.subtitle), *parts("characteristics")]
    if play:
        blocks += parts(
            "virtues_and_flaws", "personality_traits", "reputations", "abilities"
        )
        blocks += [*_combat(character, play=True), *vis]
        if magic:
            blocks += [NewPage(soft=True), *magic]
            blocks += _spell_lines(character.spells, character.marked)
        return Document(sheet.name, sheet.subtitle, blocks, sheet.house)
    blocks.append(_at_a_glance(sheet))
    blocks += parts("personality_traits", "reputations", "abilities")
    blocks += [*_combat(character), *vis]
    blocks += parts("virtues_and_flaws")
    background = parts("hermetic_background")
    if background or magic:
        # Soft: the Virtues and Flaws running on from page 2 share its page.
        blocks += [NewPage(soft=True), *background, *magic]
    if story := parts(
        "biographical_detail", "goals", "notes", "secrets", "known_secrets"
    ):
        blocks += [NewPage(), *story]
    blocks += _grimoire(sheet.name, character.spells, character.marked)
    return Document(sheet.name, sheet.subtitle, blocks, sheet.house)
