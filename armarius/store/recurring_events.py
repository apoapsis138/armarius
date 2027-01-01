"""What an older Armarius kept of the events on a calendar.

A saga's tables, a whole-saga export and a season snapshot each held them, and
each is brought up to date through here. What has no day, isn't shaped as they
were or already says how it recurs is left as it stands, for the store's door
or the catalog to refuse.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Final, cast

from ..records import Recurrence
from . import boundary
from .errors import InvalidRecord

#: What an event may say that a `named_day` was refused for saying. One that
#: does stays refused, as its source would otherwise come into play.
_NOT_A_NAMED_DAYS: Final = frozenset(
    {"recurs", "recurrence", "year", "weekday", "which", "first_year", "last_year"}
)


def _has_a_day(said: dict[str, object]) -> bool:
    try:
        boundary.adapter(Recurrence).validate_json(json.dumps(said))
    except ValueError:
        return False
    return True


def _of(held: dict[str, object], *names: str) -> dict[str, object]:
    return {name: held[name] for name in names if held.get(name) is not None}


def name_recurrence(entry: dict[str, object]) -> bool:
    """Put a Calendar entry's `repeat` and date in a `recurrence`, and say
    whether they were there to move."""
    said = {"recurs": entry.get("repeat"), **_of(entry, "year", "month", "day")}
    if "recurrence" in entry or not _has_a_day(said):
        return False
    for name in ("repeat", "year", "month", "day"):
        entry.pop(name, None)
    entry["recurrence"] = said
    return True


def name_rated_events(place: dict[str, object]) -> bool:
    """Call the `named_day` an aura is rated for an `event`, and say whether
    there was one."""
    renamed = False
    for aura in _objects(place.get("auras")):
        for rating in _objects(aura.get("day_ratings")):
            if "named_day" in rating and "event" not in rating:
                rating["event"] = rating.pop("named_day")
                renamed = True
    return renamed


def event_text(text: str) -> str:
    """A Saga source's entry, written as JSON: a `named_day` as the `event` it
    is, and any other as it stands."""
    try:
        return _event_text(text)
    except ValueError, RecursionError:
        return text


def _event_text(text: str) -> str:
    read = json.loads(text)
    if not isinstance(read, dict):
        return text
    entry = cast("dict[str, object]", read)
    if entry.get("kind") != "named_day" or not _NOT_A_NAMED_DAYS.isdisjoint(entry):
        return text
    recurs = "yearly" if entry.get("easter_offset") is None else "easter"
    if not _has_a_day(
        {"recurs": recurs, **_of(entry, "month", "day", "easter_offset")}
    ):
        return text
    return json.dumps({**entry, "kind": "event", "recurs": recurs}, ensure_ascii=False)


def with_events(text: str, *, found_in: str) -> str:
    """The JSON in `text`, an export or a season snapshot at format version 4,
    as version 5."""
    try:
        document = cast("dict[str, object]", json.loads(text))
    except ValueError as error:
        raise InvalidRecord(f"The {found_in} is damaged: {error}") from None
    records = document.get("records")
    if isinstance(records, dict):
        kinds = cast("dict[str, object]", records)
        for entry in _objects(kinds.get("calendar_entry")):
            name_recurrence(entry)
        for place in _objects(kinds.get("place")):
            name_rated_events(place)
    for source in _objects(document.get("sources")):
        for entry in _objects(source.get("entries")):
            for copy in ("entry", "delivered"):
                if isinstance(said := entry.get(copy), str):
                    entry[copy] = event_text(said)
    return json.dumps({**document, "format_version": 5})


def _objects(held: object) -> Iterator[dict[str, object]]:
    for each in cast("list[object]", held) if isinstance(held, list) else ():
        if isinstance(each, dict):
            yield cast("dict[str, object]", each)
