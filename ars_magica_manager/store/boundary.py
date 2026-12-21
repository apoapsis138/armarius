"""The store's door: every record is checked here on its way in and out.

A record going in is checked against its dataclass's types and split into
its kind's columns and a JSON body; a row coming out is joined again and
checked the same way, so a damaged or hand-edited file is refused with the
record named, not handed to the rules.
"""

from __future__ import annotations

import json
from functools import cache
from typing import Any

from pydantic import TypeAdapter, ValidationError

from ..records import Record
from .errors import InvalidRecord
from .kinds import Kind

Columns = dict[str, Any]


@cache
def adapter(record_type: type[Record]) -> TypeAdapter[Any]:
    return TypeAdapter(record_type)


def _problem(error: ValidationError) -> str:
    first = error.errors()[0]
    where = ".".join(str(part) for part in first["loc"]) or "the record"
    return f"{where}: {first['msg']}"


def encode(kind: Kind, record: Record) -> tuple[Columns, str]:
    """The record's columns (with `id`) and its JSON body. InvalidRecord if
    a field holds a value its type doesn't allow."""
    checker = adapter(kind.record)
    try:
        fields: dict[str, Any] = checker.dump_python(
            checker.validate_python(record), mode="json"
        )
    except ValidationError as error:
        raise InvalidRecord(f"{kind.name} not saved, {_problem(error)}") from None
    columns = {
        name: fields.pop(name) for name in ("id", *kind.columns) if name in fields
    }
    return columns, json.dumps(fields, ensure_ascii=False, sort_keys=True)


def decode(kind: Kind, columns: Columns, body: str) -> Record:
    """The record a row holds, refused if the row doesn't make a valid one."""
    return validate(kind, {**json.loads(body), **columns}, found_in="saga")


def validate(kind: Kind, fields: dict[str, Any], *, found_in: str) -> Record:
    """`fields` as a checked record of `kind`. InvalidRecord, naming the
    record and where it was found, if they don't make one."""
    try:
        return adapter(kind.record).validate_json(json.dumps(fields))
    except ValidationError as error:
        record_id = fields.get("id", "?")
        raise InvalidRecord(
            f"{kind.name} {record_id!r} in the {found_in} is damaged, {_problem(error)}"
        ) from None
