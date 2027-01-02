"""Each kind of record the store keeps, and how its fields split between its
table's columns and its JSON body.

Pattern: Registry, a plain dict. Moving a field from the body to a column is
a migration plus a change to its entry's `columns`; nothing outside the
store sees either.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..records import (
    Book,
    CalendarEntry,
    Character,
    Covenant,
    Kept,
    Place,
    Record,
    SagaInfo,
    SeasonPlan,
    TeachingRequest,
)
from .errors import InvalidRecord


@dataclass(frozen=True, slots=True)
class Kind[K: Kept]:
    #: The kind's name, which is also its table's.
    name: str
    record: type[K]
    #: The fields kept as typed columns beside `id`; the rest go in `body`.
    columns: tuple[str, ...] = ()


#: Every kind, in any order: records of two kinds may link to each other.
KINDS: tuple[Kind[Record], ...] = (
    Kind("covenant", Covenant, ("place_id",)),
    Kind(
        "character",
        Character,
        ("covenant_id", "owner", "portrait", "sigil_holder_id", "parens_id"),
    ),
    Kind("calendar_entry", CalendarEntry),
    Kind("place", Place, ("parent_id",)),
    Kind(
        "season_plan",
        SeasonPlan,
        (
            "character_id",
            "year",
            "season",
            "place_id",
            "teacher_id",
            "book_id",
            "making_id",
        ),
    ),
    Kind("book", Book, ("character_id", "covenant_id", "author_id", "maker_id")),
    Kind(
        "teaching_request",
        TeachingRequest,
        ("student_id", "teacher_id", "year", "season"),
    ),
)

#: The saga's own row, kept apart from the records. Its date is a column for
#: each part of it.
SAGA = Kind("saga", SagaInfo, ("date",))

BY_RECORD: dict[type[Record], Kind[Record]] = {kind.record: kind for kind in KINDS}
BY_NAME: dict[str, Kind[Record]] = {kind.name: kind for kind in KINDS}


def kind_of(record_type: type[Record]) -> Kind[Record]:
    try:
        return BY_RECORD[record_type]
    except KeyError:
        raise TypeError(
            f"{record_type.__name__} isn't a kind the store keeps"
        ) from None


def id_taken(record_type: type[Record], record_id: str) -> InvalidRecord:
    """The refusal of a new record whose id another record has."""
    return InvalidRecord(
        f"{kind_of(record_type).name} not saved: {record_id!r} already names "
        "another record."
    )
