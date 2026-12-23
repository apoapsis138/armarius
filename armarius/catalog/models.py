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


@dataclass(frozen=True, slots=True, kw_only=True)
class Ability(CatalogEntry):
    type: AbilityType
    #: Whether a character with no experience in it can't use it at all, as
    #: the book's asterisk says (DE p. 157).
    needs_experience: bool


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


def check_bounds_disjoint(
    bounds: Iterable[tuple[int | None, int | None]],
) -> None:
    """Refuse any pair of inclusive intervals (open on at most one end) that
    share an integer."""
    ordered = sorted(bounds, key=lambda pair: (pair[0] is not None, pair[0] or 0))
    for (_, prev_high), (curr_low, _) in itertools.pairwise(ordered):
        if prev_high is None or curr_low is None or curr_low <= prev_high:
            raise ValueError("Table rows must not overlap.")


@dataclass(frozen=True, slots=True, kw_only=True)
class TableRow:
    """One row of a `CitedTable`: an inclusive bound (open on at most one end)
    mapped to named text or integer cells."""

    low: int | None = None
    high: int | None = None
    values: Mapping[str, TableCell]
    _hash: int = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self.low is not None:
            check_int(self.low, "TableRow low")
        if self.high is not None:
            check_int(self.high, "TableRow high")
        if self.low is None and self.high is None:
            raise ValueError("A table row must give at least one bound.")
        if self.low is not None and self.high is not None and self.low > self.high:
            raise ValueError("A table row's low bound must not exceed its high bound.")
        if not self.values:
            raise ValueError("A table row must hold at least one column value.")
        checked: dict[str, TableCell] = {}
        for name, cell in self.values.items():
            check_plain_id(name, "column name")
            checked[name] = _check_table_cell(cell, name)
        frozen = MappingProxyType(checked)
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
        """Return the text cell for `column`, or raise ValueError if numeric."""
        cell = self.values[column]
        if not isinstance(cell, str):
            raise ValueError(f"Column {column!r} holds a number, not text.")
        return cell

    def number(self, column: str) -> int:
        """Return the integer cell for `column`, or raise ValueError if text."""
        cell = self.values[column]
        if not isinstance(cell, int) or isinstance(cell, bool):
            raise ValueError(f"Column {column!r} holds text, not a number.")
        return cell


def _check_table_columns(
    measures: TableMeasure, columns: Mapping[str, ColumnType]
) -> MappingProxyType[str, ColumnType]:
    spec = TABLE_MEASURES.get(measures)
    if spec is None:
        raise ValueError("Unknown table measure.")
    if not columns:
        raise ValueError("A table must declare at least one column.")
    checked: dict[str, ColumnType] = {}
    for name, col_type in columns.items():
        check_plain_id(name, "column name")
        if col_type not in ("text", "number"):
            raise ValueError("Column type must be 'text' or 'number'.")
        checked[name] = col_type
    for req_name, req_type in spec.required_columns.items():
        if checked.get(req_name) != req_type:
            raise ValueError(
                f"Tables measuring {measures!r} need {req_type} column {req_name!r}."
            )
    return MappingProxyType(checked)


@dataclass(frozen=True, slots=True, kw_only=True)
class CitedTable(CatalogEntry):
    """A book's lookup table: numbers or ranges mapped to named text or
    integer columns, found by what it `measures`."""

    measures: TableMeasure
    columns: Mapping[str, ColumnType]
    rows: tuple[TableRow, ...]
    _hash: int = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        frozen = _check_table_columns(self.measures, self.columns)
        if not self.rows:
            raise ValueError("A table must hold at least one row.")
        expected = frozen.keys()
        for row in self.rows:
            if row.values.keys() != expected:
                raise ValueError("Every row must hold the table's declared columns.")
            for col_name, col_type in frozen.items():
                if (col_type == "text") != isinstance(row.values[col_name], str):
                    raise ValueError(
                        f"Column {col_name!r} must hold {col_type} values."
                    )
        check_bounds_disjoint((row.low, row.high) for row in self.rows)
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
                if TABLE_MEASURES[entry.measures].multiplicity == "one" and group:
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
        spec = TABLE_MEASURES.get(measures)
        if spec is None:
            raise ValueError("Unknown table measure.")
        if spec.multiplicity != "one":
            raise ValueError(
                f"Measure {measures!r} holds several tables; look one up by id."
            )
        found = self._tables_by_measure.get(measures)
        return found[0] if found else None

    def tables_for(self, measures: TableMeasure) -> tuple[CitedTable, ...]:
        """Every loaded table measuring `measures`."""
        if measures not in TABLE_MEASURES:
            raise ValueError("Unknown table measure.")
        return self._tables_by_measure.get(measures, ())

    def table(self, entry_id: str, *, measures: TableMeasure) -> CitedTable | None:
        """A loaded table by id, for a measure that holds several."""
        spec = TABLE_MEASURES.get(measures)
        if spec is None:
            raise ValueError("Unknown table measure.")
        if spec.multiplicity != "several":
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
