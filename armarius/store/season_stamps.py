"""The years and seasons an older Armarius saved, made into Saga dates.

A saga's tables, a whole-saga export and a season snapshot each held them, and
each is upgraded through here, so one moment lands on one date whichever file
it is read from: the first morning of its season. A year the calendar lacks
moves to the nearest it has, so that the saga still opens. What isn't a year
and season is left as it is, for the store's door to refuse.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Final, cast

from ..records import FIRST_YEAR, LAST_YEAR, Season, is_whole_number
from .errors import InvalidRecord

#: The month each season began in when a season was all a saga kept. What was
#: saved doesn't change, so neither does this, whatever the reckoning says.
FIRST_MONTHS: Final[dict[Season, int]] = {
    "Spring": 3,
    "Summer": 6,
    "Autumn": 9,
    "Winter": 12,
}


def _dated(year: object, season: object) -> dict[str, object] | None:
    if (
        not is_whole_number(year)
        or not isinstance(season, str)
        or season not in FIRST_MONTHS
    ):
        return None
    return {
        "year": min(max(year, FIRST_YEAR), LAST_YEAR),
        "month": FIRST_MONTHS[season],
        "day": 1,
        "night": False,
    }


def refuse_dated(fields: dict[str, object], name: str, *, found_in: str) -> None:
    """No older Armarius wrote a Saga date, so one there is damage."""
    if name in fields:
        raise InvalidRecord(
            f"The {found_in} is damaged: an older one holds a Saga date already."
        )


def _objects(held: object) -> Iterable[dict[str, object]]:
    """The JSON objects in `held`, if it is a list."""
    for each in cast("list[object]", held) if isinstance(held, list) else ():
        if isinstance(each, dict):
            yield cast("dict[str, object]", each)


def date_season(
    fields: object,
    *,
    found_in: str,
    year: str = "year",
    season: str = "season",
    date: str = "date",
) -> None:
    """Put a Saga date in `fields`, a JSON object, for its year and season."""
    if not isinstance(fields, dict):
        return
    held = cast("dict[str, object]", fields)
    refuse_dated(held, date, found_in=found_in)
    if (made := _dated(held.get(year), held.get(season))) is not None:
        del held[year], held[season]
        held[date] = made


def date_secrets(record: dict[str, object], *, found_in: str) -> bool:
    """Date when each Secret in a record's JSON fields was revealed, and say
    whether it had any. One with no year is hidden, and one with a year and no
    season was revealed that Spring."""
    changed = False
    for secret in _objects(record.get("secrets")):
        refuse_dated(secret, "revealed", found_in=found_in)
        year, season = secret.get("revealed_year"), secret.get("revealed_season")
        season = "Spring" if season is None else season
        made = _dated(FIRST_YEAR if year is None else year, season)
        if made is None:
            continue
        secret.pop("revealed_year", None)
        secret.pop("revealed_season", None)
        secret["revealed"] = None if year is None else made
        changed = True
    return changed


def dated_document(text: str, *, found_in: str) -> dict[str, object]:
    """The JSON object in `text`, an export or a season snapshot, with its
    saga, its records' Secrets and its Diary, if it has one, dated."""
    try:
        document = cast("dict[str, object]", json.loads(text))
    except ValueError as error:
        raise InvalidRecord(f"The {found_in} is damaged: {error}") from None
    date_season(document.get("info"), found_in=found_in)
    for line in _objects(document.get("diary")):
        date_season(line, found_in=found_in)
    records = document.get("records")
    if isinstance(records, dict):
        for kind in cast("dict[str, object]", records).values():
            for record in _objects(kind):
                date_secrets(record, found_in=found_in)
    return document
