"""The store's door: every record is checked here on its way in and out.

A record going in is checked against its dataclass's types and split into
its kind's columns and a JSON body; a row coming out is joined again and
checked the same way, so a damaged or hand-edited file is refused with the
record named, not handed to the rules.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import asdict
from functools import cache
from typing import Any

from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from ..records import (
    ROLES,
    Character,
    Kept,
    Role,
    SagaDate,
    choices_text,
    is_whole_number,
)
from .errors import DamagedSaga, InvalidRecord
from .kinds import Kind

Columns = dict[str, Any]

_JSON_SPACE = " \t\n\r"


def check_role(value: str) -> Role:
    """`value` as a valid Player `Role`, or InvalidRecord."""
    if value in ROLES:
        return value
    raise InvalidRecord(f"Player role must be {choices_text(Role)}.")


@cache
def adapter(record_type: type[Kept]) -> TypeAdapter[Any]:
    return TypeAdapter(record_type)


def problem(error: ValidationError, whole: str = "the record") -> str:
    """The first thing pydantic found wrong, as where it is and what."""
    first = error.errors()[0]
    where = ".".join(str(part) for part in first["loc"]) or whole
    return f"{where}: {first['msg']}"


def encode[K: Kept](kind: Kind[K], record: K) -> tuple[Columns, str]:
    """The record's columns (with `id`) and its JSON body. InvalidRecord if
    a field holds a value its type doesn't allow, or the id of it or of a piece
    of gear is empty."""
    checker = adapter(kind.record)
    try:
        fields: dict[str, Any] = checker.dump_python(
            checker.validate_python(record), mode="json"
        )
    except ValidationError as error:
        raise InvalidRecord(f"{kind.name} not saved, {problem(error)}") from None
    if fields.get("id") == "":
        raise InvalidRecord(f"{kind.name} not saved, id: it is empty")
    if _has_gear_without_id(record):
        raise InvalidRecord(f"{kind.name} not saved, a piece of gear has no id")
    columns = {
        name: fields.pop(name) for name in ("id", *kind.columns) if name in fields
    }
    return columns, json.dumps(fields, ensure_ascii=False, sort_keys=True)


def _has_gear_without_id(record: Kept) -> bool:
    """Whether the character has a piece that no Command could name."""
    return isinstance(record, Character) and not all(each.id for each in record.gear)


class _Header(BaseModel):
    """What a document says it is, whatever else it holds."""

    model_config = ConfigDict(extra="ignore", strict=True)
    format: str
    format_version: int


def format_version(text: str, format: str) -> int | None:
    """The format version of a `format` document, to be read before the rest
    is checked, since each version has its own shape. None if it isn't one."""
    try:
        header = _Header.model_validate_json(text)
    except ValidationError:
        return None
    return header.format_version if header.format == format else None


def date_columns(date: SagaDate) -> Columns:
    """The columns a table keeps a Saga date in: year, month, day and night,
    in that order, which a statement may count on."""
    return asdict(date)


def date_of(year: int, month: int, day: int, night: int) -> SagaDate:
    """The Saga date in a row's columns. DamagedSaga if they don't make one."""
    try:
        if not is_whole_number(night) or night not in (0, 1):
            raise ValueError("It is neither by day nor by night.")
        return SagaDate(year=year, month=month, day=day, night=bool(night))
    except ValueError as error:
        raise DamagedSaga(f"A date in the saga is damaged: {error}") from None


def parse_date(raw: object) -> SagaDate:
    """The Saga date `raw` is as JSON. InvalidRecord if it isn't one."""
    try:
        return adapter(SagaDate).validate_json(json.dumps(raw))
    except ValidationError as error:
        raise InvalidRecord(f"That isn't a date, {problem(error, 'it')}") from None


def _as_json(value: object) -> object:
    """A column's value as a record holds it, as its row's columns have it."""
    return asdict(value) if isinstance(value, SagaDate) else value


def decode[K: Kept](kind: Kind[K], columns: Columns, body: object) -> K:
    """The record a row holds, refused if the row doesn't make a valid one:
    its body must be an object that says nothing else of the row's columns."""
    text = body.strip(_JSON_SPACE) if isinstance(body, str) else ""
    if text.startswith("{"):
        # Joined as text, so the body is parsed once. The columns go first, so
        # the last value a body gives one is the value compared below.
        rest = text[1:].lstrip(_JSON_SPACE)
        joined = json.dumps(columns)[:-1] + ("}" if rest == "}" else f", {rest}")
        record = kept(kind, joined, columns)
        read = [_as_json(getattr(record, name)) for name in columns]
        # `==` alone would take 1220.0 for 1220.
        if [(type(value), value) for value in read] == [
            (type(value), value) for value in columns.values()
        ]:
            return record
    raise DamagedSaga(
        f"{kind.name} {columns.get('id', '')!r} in the saga is damaged, "
        "its body doesn't fit its row."
    )


def kept[K: Kept](kind: Kind[K], text: str, known: Mapping[str, object]) -> K:
    """The record of `kind` the saga's own file holds as `text`. DamagedSaga,
    naming the id in `known`, if it doesn't make one."""
    try:
        return _saved(kind, text, known, found_in="saga")
    except InvalidRecord as error:
        raise DamagedSaga(str(error)) from None


def kept_json(text: str, what: str) -> object:
    """The value the saga's own file holds as `text`. DamagedSaga, saying `what`
    it is, if it isn't JSON."""
    try:
        return json.loads(text)
    except ValueError:
        raise DamagedSaga(f"{what} in the saga is damaged, it isn't JSON.") from None


def first_duplicate(keys: Iterable[tuple[object, ...]]) -> str | None:
    """The first key appearing more than once, formatted for an error, or None."""
    for key, count in Counter(keys).items():
        if count > 1:
            return " ".join(repr(part) for part in key)
    return None


def validate[K: Kept](kind: Kind[K], fields: dict[str, Any], *, found_in: str) -> K:
    """`fields` as a checked record of `kind`, as it was saved. InvalidRecord,
    naming the record and where it was found, if they don't make one."""
    return _saved(kind, json.dumps(fields), fields, found_in=found_in)


def validate_edit[K: Kept](
    kind: Kind[K], fields: Mapping[str, object], *, found_in: str
) -> K:
    """As `validate`, for a record that someone asks to have saved: a new piece
    of gear has no id yet, which the writer gives it."""
    return _parsed(kind, json.dumps(fields), fields, found_in=found_in)


def _saved[K: Kept](
    kind: Kind[K], text: str, known: Mapping[str, object], *, found_in: str
) -> K:
    record = _parsed(kind, text, known, found_in=found_in)
    if _has_gear_without_id(record):
        raise InvalidRecord(
            f"{_damaged(kind.name, known, found_in)}, a piece of gear has no id"
        )
    return record


def _damaged(kind_name: str, known: Mapping[str, object], found_in: str) -> str:
    return f"{kind_name} {known.get('id', '?')!r} in the {found_in} is damaged"


def _parsed[K: Kept](
    kind: Kind[K], text: str, known: Mapping[str, object], *, found_in: str
) -> K:
    """The record `text` holds, checked, its refusal naming the id in `known`."""
    try:
        return adapter(kind.record).validate_json(text)
    except ValidationError as error:
        raise InvalidRecord(
            f"{_damaged(kind.name, known, found_in)}, {problem(error)}"
        ) from None
