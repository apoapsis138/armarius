"""Immutable catalog value types (ADR 0002, ADR 0049).

These are frozen dataclasses with no pydantic import; `loader.py` validates
authored JSON at the boundary and hands these types to the core.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Final, Literal

from ..records import (
    CHARACTERISTICS,
    Art,
    Form,
    Technique,
    check_int,
    check_plain_id,
)

DE_BOOK: Final[str] = "Ars Magica Fifth Edition: Definitive Edition"

NAME_BLANK: Final = re.compile(r"\{([a-z]+(?: [a-z]+)*)\}")

TotalKind = Literal[
    "soak",
    "attack",
    "defense",
    "formulaic_casting",
    "ability",
    "characteristic",
    "size",
    "characteristic_points",
    "confidence_score",
    "confidence_points",
]
#: What a `Modifier` may name as its target, for each kind of total that is
#: worked out once per target. Any other kind takes none.
TARGETS: Final[Mapping[TotalKind, tuple[str, ...]]] = MappingProxyType(
    {"characteristic": CHARACTERISTICS}
)
AbilityType = Literal["general", "academic", "arcane", "martial", "supernatural"]
VirtueKind = Literal["virtue", "flaw"]
#: The structural rules an entry may name; `rules/structural.py` holds each.
HandlerName = Literal["lowest_art_again"]
VirtueSize = Literal["free", "minor", "major"]
VirtueCategory = Literal[
    "general",
    "hermetic",
    "supernatural",
    "social_status",
    "personality",
    "story",
    "special",
]
ColumnType = Literal["text", "number"]
TableCell = str | int
TableMeasure = Literal[
    "ease_factor",
    "characteristic_benchmark",
    "ability_benchmark",
    "reputation_type",
]
TableMultiplicity = Literal["one", "several"]


@dataclass(frozen=True, slots=True, kw_only=True)
class TableMeasureSpec:
    """How many tables a measure holds and which columns each must declare."""

    multiplicity: TableMultiplicity
    required_columns: Mapping[str, ColumnType] = MappingProxyType({})

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "required_columns", MappingProxyType(dict(self.required_columns))
        )


#: Known table measures: single-table measures are found by what they measure
#: (`Catalog.table_for`), never by entry id; multi-table measures are found by
#: id (`Catalog.table`).
TABLE_MEASURES: Final[Mapping[TableMeasure, TableMeasureSpec]] = MappingProxyType(
    {
        "ease_factor": TableMeasureSpec(
            multiplicity="one", required_columns={"label": "text"}
        ),
        "characteristic_benchmark": TableMeasureSpec(
            multiplicity="one", required_columns={"label": "text"}
        ),
        "ability_benchmark": TableMeasureSpec(
            multiplicity="one", required_columns={"label": "text"}
        ),
        "reputation_type": TableMeasureSpec(multiplicity="several"),
    }
)


def _check_non_blank(value: object, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{what} must not be empty.")
    return value


def check_target(total: TotalKind, target: str | None) -> None:
    """Require a target `total` has, or none if it has none, without echoing
    rejected text."""
    allowed = TARGETS.get(total)
    if allowed is None:
        if target is not None:
            raise ValueError("this total takes no target")
    elif target not in allowed:
        raise ValueError(f"target should be one of {', '.join(allowed)}")


def _check_bool(value: object, what: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{what} must be a bool.")
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class Citation:
    """Where a rule or catalog entry is printed, and whether it is verified."""

    book: str
    page: int
    verified: bool

    def __post_init__(self) -> None:
        _check_non_blank(self.book, "Citation book")
        check_int(self.page, "Citation page", minimum=1)
        _check_bool(self.verified, "Citation verified")


@dataclass(frozen=True, slots=True, kw_only=True)
class HasState:
    """True while the character holds `state` (a plain id)."""

    state: str

    def __post_init__(self) -> None:
        check_plain_id(self.state, "state")


Condition = HasState


@dataclass(frozen=True, slots=True, kw_only=True)
class Modifier:
    """One data-driven numeric effect carried by a catalog entry (ADR 0002)."""

    total: TotalKind
    #: Which of that kind it changes, such as the Characteristic it raises.
    target: str | None = None
    amount: int
    when: Condition | None = None

    def __post_init__(self) -> None:
        check_target(self.total, self.target)
        check_int(self.amount, "Modifier amount")


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogEntry:
    """What every authored entry has. Its `name` may hold one `{blank}` that
    whoever holds the entry fills in, as `Area Lore: {region}` does."""

    id: str
    name: str
    citation: Citation

    @property
    def verified(self) -> bool:
        return self.citation.verified

    @property
    def has_blank(self) -> bool:
        return NAME_BLANK.search(self.name) is not None

    def label(self, detail: str = "") -> str:
        """The name with its blank filled by `detail`, or by the blank's own
        word while there is none."""
        return NAME_BLANK.sub(lambda blank: detail or blank[1], self.name)


@dataclass(frozen=True, slots=True, kw_only=True)
class VirtueOrFlaw(CatalogEntry):
    kind: VirtueKind
    size: VirtueSize
    category: VirtueCategory
    #: DE p. 63: most Virtues and Flaws may be taken only once.
    repeatable: bool = False
    modifiers: tuple[Modifier, ...] = ()
    #: The structural rule that works out what a `Modifier` can't say.
    handler: HandlerName | None = None
    #: Whether whoever holds it has no Confidence at all.
    removes_confidence: bool = False
    #: Ids of what it lets its holder choose that their type alone doesn't,
    #: such as the House a Redcap may join (DE p. 105).
    opens: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for opened in self.opens:
            check_plain_id(opened, "opened id")


@dataclass(frozen=True, slots=True, kw_only=True)
class Ability(CatalogEntry):
    type: AbilityType
    #: Whether a character with no experience in it can't use it at all, as
    #: the book's asterisk says (DE p. 157).
    needs_experience: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class EntryRef:
    """A catalog entry named by another, with what fills its name's blank."""

    id: str
    detail: str = ""

    def __post_init__(self) -> None:
        check_plain_id(self.id, "entry id")
        if self.detail != self.detail.strip():
            raise ValueError("detail must not start or end with spaces.")


@dataclass(frozen=True, slots=True, kw_only=True)
class PickOne:
    """A free entry chosen from a few the book names."""

    key: str
    name: str
    options: tuple[EntryRef, ...]

    def __post_init__(self) -> None:
        check_plain_id(self.key, "choice key")
        _check_non_blank(self.name, "choice name")
        if len(self.options) < 2 or len(set(self.options)) != len(self.options):
            raise ValueError("a choice needs two or more different options")


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenSlot:
    """A free entry of the player's own finding, of the kind described."""

    key: str
    name: str
    kind: VirtueKind
    size: VirtueSize
    #: The category it must be in, or the one it must not be in.
    category: VirtueCategory | None = None
    outside_category: VirtueCategory | None = None
    #: What else it must be, in words, for the troupe to judge.
    about: str = ""

    def __post_init__(self) -> None:
        check_plain_id(self.key, "choice key")
        _check_non_blank(self.name, "choice name")


@dataclass(frozen=True, slots=True, kw_only=True)
class Grants:
    """What an entry gives whoever chooses it, at no cost."""

    entries: tuple[EntryRef, ...] = ()
    picks: tuple[PickOne, ...] = ()
    slots: tuple[OpenSlot, ...] = ()
    #: Abilities given at a score of 1.
    abilities: tuple[EntryRef, ...] = ()

    def __post_init__(self) -> None:
        keys = [choice.key for choice in self.choices]
        for named, what in (
            (keys, "choice keys"),
            (self.entries, "entries"),
            (self.abilities, "abilities"),
        ):
            if len(set(named)) != len(named):
                raise ValueError(f"{what} must not repeat")

    @property
    def choices(self) -> tuple[PickOne | OpenSlot, ...]:
        return (*self.picks, *self.slots)


@dataclass(frozen=True, slots=True, kw_only=True)
class PendingWarping:
    """Warping Points a character starts with under a condition nothing here
    judges."""

    points: int
    condition: str
    citation: Citation

    def __post_init__(self) -> None:
        check_int(self.points, "Warping Points", minimum=1)
        _check_non_blank(self.condition, "condition")


@dataclass(frozen=True, slots=True, kw_only=True)
class House(CatalogEntry):
    """A Hermetic House (DE pp. 45-46). Its `name` leaves out "House"."""

    grants: Grants = Grants()
    warping: PendingWarping | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class CharacteristicEntry(CatalogEntry):
    """One of the eight Characteristics. Its id is the name a character's
    record keeps it under."""

    description: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Spell(CatalogEntry):
    """An authored spell. The catalog has only Formulaic ones so far: nothing
    here says whether a spell is a Ritual."""

    technique: Technique
    form: Form
    requisites: tuple[Art, ...] = ()
    level: int


def _check_table_cell(value: object, column: str) -> TableCell:
    if isinstance(value, str):
        return _check_non_blank(value, f"column {column!r}")
    return check_int(value, f"column {column!r}")


def validate_row_bounds(
    low: int | None, high: int | None
) -> tuple[int | None, int | None]:
    """Validate inclusive row bounds: exact integers, at least one bound, and
    `low <= high`."""
    if low is not None:
        check_int(low, "row low bound")
    if high is not None:
        check_int(high, "row high bound")
    if low is None and high is None:
        raise ValueError("each row needs at least one bound")
    if low is not None and high is not None and low > high:
        raise ValueError("row low bound must not exceed high bound")
    return low, high


def validate_row_values(
    values: Mapping[str, object],
) -> MappingProxyType[str, TableCell]:
    """Validate non-empty row cells with plain-id column names and non-blank
    text or exact integer values."""
    if not values:
        raise ValueError("each row must hold at least one value")
    checked: dict[str, TableCell] = {}
    for name, cell in values.items():
        check_plain_id(name, "column name")
        checked[name] = _check_table_cell(cell, name)
    return MappingProxyType(checked)


def _measure_spec(measures: TableMeasure) -> TableMeasureSpec:
    spec = TABLE_MEASURES.get(measures)
    if spec is None:
        raise ValueError("unknown table measure")
    return spec


def validate_table(
    measures: TableMeasure,
    columns: Mapping[str, ColumnType],
    rows: Iterable[tuple[tuple[int | None, int | None], Mapping[str, TableCell]]],
) -> MappingProxyType[str, ColumnType]:
    """Validate a table's measure, column schema, row cells and disjointness,
    returning its frozen column map."""
    spec = _measure_spec(measures)
    if not columns:
        raise ValueError("a table must declare at least one column")
    checked: dict[str, ColumnType] = {}
    for name, col_type in columns.items():
        check_plain_id(name, "column name")
        if col_type not in ("text", "number"):
            raise ValueError("column type must be 'text' or 'number'")
        checked[name] = col_type
    for req_name, req_type in spec.required_columns.items():
        if checked.get(req_name) != req_type:
            raise ValueError(
                f"tables measuring {measures!r} need {req_type} column {req_name!r}"
            )
    expected = checked.keys()
    bounds: list[tuple[int | None, int | None]] = []
    for row_bounds, values in rows:
        if values.keys() != expected:
            raise ValueError("every row must hold the table's declared columns")
        for col_name, col_type in checked.items():
            if (col_type == "text") != isinstance(values[col_name], str):
                raise ValueError(f"column {col_name!r} must hold {col_type} values")
        bounds.append(row_bounds)
    if not bounds:
        raise ValueError("a table must hold at least one row")
    ordered = sorted(bounds, key=lambda pair: (pair[0] is not None, pair[0] or 0))
    for (_, prev_high), (curr_low, _) in itertools.pairwise(ordered):
        if prev_high is None or curr_low is None or curr_low <= prev_high:
            raise ValueError("table rows must not overlap")
    return MappingProxyType(checked)


@dataclass(frozen=True, slots=True, kw_only=True)
class TableRow:
    """One row of a `CitedTable`: an inclusive bound (open on at most one end)
    mapped to named text or integer cells."""

    low: int | None = None
    high: int | None = None
    values: Mapping[str, TableCell]
    _hash: int = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        validate_row_bounds(self.low, self.high)
        frozen = validate_row_values(self.values)
        object.__setattr__(self, "values", frozen)
        object.__setattr__(
            self,
            "_hash",
            hash((self.low, self.high, tuple(sorted(frozen.items())))),
        )

    def __hash__(self) -> int:
        return self._hash

    def matches(self, value: int) -> bool:
        """True when `value` falls within this row's inclusive bounds."""
        check_int(value, "table lookup value")
        if self.low is not None and value < self.low:
            return False
        return self.high is None or value <= self.high

    def text(self, column: str) -> str:
        cell = self.values[column]
        if not isinstance(cell, str):
            raise ValueError(f"Column {column!r} holds a number, not text.")
        return cell

    def number(self, column: str) -> int:
        cell = self.values[column]
        if isinstance(cell, str):
            raise ValueError(f"Column {column!r} holds text, not a number.")
        return cell


@dataclass(frozen=True, slots=True, kw_only=True)
class CitedTable(CatalogEntry):
    """A book's lookup table: numbers or ranges mapped to named text or
    integer columns, found by what it `measures`."""

    measures: TableMeasure
    columns: Mapping[str, ColumnType]
    rows: tuple[TableRow, ...]
    _hash: int = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        check_plain_id(self.id, "entry id")
        _check_non_blank(self.name, "CitedTable name")
        frozen = validate_table(
            self.measures,
            self.columns,
            (((row.low, row.high), row.values) for row in self.rows),
        )
        object.__setattr__(self, "columns", frozen)
        object.__setattr__(
            self,
            "_hash",
            hash(
                (
                    self.id,
                    self.name,
                    self.citation,
                    self.measures,
                    tuple(sorted(frozen.items())),
                    self.rows,
                )
            ),
        )

    def __hash__(self) -> int:
        return self._hash

    @property
    def is_only_one(self) -> bool:
        """Whether this table's measure allows at most one table per catalog."""
        return TABLE_MEASURES[self.measures].multiplicity == "one"

    def lookup(self, value: int) -> TableRow | None:
        """The unique row matching `value`, or None if none matches."""
        check_int(value, "table lookup value")
        for row in self.rows:
            if row.matches(value):
                return row
        return None


@dataclass(frozen=True, slots=True)
class Catalog:
    """Read-only lookup over loaded catalog entries, keyed by plain id."""

    entries: Mapping[str, CatalogEntry]
    _hash: int = field(init=False, repr=False, compare=False)
    _tables_by_measure: Mapping[TableMeasure, tuple[CitedTable, ...]] = field(
        init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        frozen = MappingProxyType(dict(self.entries))
        by_measure: dict[TableMeasure, list[CitedTable]] = {}
        for key, entry in frozen.items():
            if key != entry.id:
                raise ValueError(
                    f"Catalog key {key!r} does not match entry id {entry.id!r}."
                )
            if isinstance(entry, CitedTable):
                group = by_measure.setdefault(entry.measures, [])
                if entry.is_only_one and group:
                    raise ValueError(
                        f"Measure {entry.measures!r} holds only one table."
                    )
                group.append(entry)
        object.__setattr__(self, "entries", frozen)
        object.__setattr__(
            self,
            "_tables_by_measure",
            MappingProxyType({key: tuple(items) for key, items in by_measure.items()}),
        )
        object.__setattr__(self, "_hash", hash(tuple(sorted(frozen.items()))))

    def __hash__(self) -> int:
        return self._hash

    def get(self, entry_id: str) -> CatalogEntry | None:
        return self.entries.get(entry_id)

    def table_for(self, measures: TableMeasure) -> CitedTable | None:
        """The single table for a measure that holds one, or None if unloaded."""
        if _measure_spec(measures).multiplicity != "one":
            raise ValueError(
                f"Measure {measures!r} holds several tables; look one up by id."
            )
        found = self._tables_by_measure.get(measures)
        return found[0] if found else None

    def table(self, entry_id: str, *, measures: TableMeasure) -> CitedTable | None:
        """A loaded table by id, for a measure that holds several."""
        if _measure_spec(measures).multiplicity != "several":
            raise ValueError(
                f"Measure {measures!r} holds one table; look it up with table_for."
            )
        entry = self.entries.get(entry_id)
        if isinstance(entry, CitedTable) and entry.measures == measures:
            return entry
        return None

    def __contains__(self, entry_id: object) -> bool:
        return entry_id in self.entries

    def __len__(self) -> int:
        return len(self.entries)
