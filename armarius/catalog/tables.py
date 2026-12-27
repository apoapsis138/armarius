"""The books' lookup tables."""

from __future__ import annotations

import itertools
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import get_args

from ..records import check_int, check_plain_id, choices_text
from .shapes import Authored, CatalogEntry, check_non_blank
from .vocabulary import (
    MOST_EASE_FACTOR,
    TABLE_MEASURES,
    ColumnType,
    TableCell,
    TableMeasure,
    TableMeasureSpec,
)


def _check_table_cell(value: object, column: str) -> TableCell:
    if isinstance(value, str):
        return check_non_blank(value, f"column {column!r}")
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


def measure_spec(measures: TableMeasure) -> TableMeasureSpec:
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
    spec = measure_spec(measures)
    if not columns:
        raise ValueError("a table must declare at least one column")
    checked: dict[str, ColumnType] = {}
    for name, col_type in columns.items():
        check_plain_id(name, "column name")
        if col_type not in get_args(ColumnType):
            raise ValueError(f"column type must be {choices_text(ColumnType)}")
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
        if spec.ease_factors:
            low, high = row_bounds
            if low is None or low != high or abs(low) > MOST_EASE_FACTOR:
                raise ValueError(
                    f"each row must be one Ease Factor from -{MOST_EASE_FACTOR} "
                    f"to {MOST_EASE_FACTOR}"
                )
        bounds.append(row_bounds)
    if not bounds and not spec.may_be_empty:
        raise ValueError("a table must hold at least one row")
    ordered = sorted(bounds, key=lambda pair: (pair[0] is not None, pair[0] or 0))
    for (_, prev_high), (curr_low, _) in itertools.pairwise(ordered):
        if prev_high is None or curr_low is None or curr_low <= prev_high:
            raise ValueError("table rows must not overlap")
    return MappingProxyType(checked)


@dataclass(frozen=True, slots=True, kw_only=True)
class TableRow(Authored):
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
        CatalogEntry.__post_init__(self)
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
