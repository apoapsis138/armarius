"""The Place each covenant of an older Armarius is given.

A saga's tables, a whole-saga export and a season snapshot each held covenants
that stood on none, and each gives them one through here: named as the covenant
is, known to the players if it is, run by whoever runs it, and with no aura set.
"""

from __future__ import annotations

import json
import secrets
from typing import cast

from ..records import place_name
from .errors import InvalidRecord


def place_for(covenant: dict[str, object]) -> dict[str, object]:
    """The JSON fields of a Place for a covenant with these. A field of the
    covenant's that is no such thing is left for the store's door to refuse."""
    name = covenant.get("name")
    return {
        "id": f"place-{secrets.token_hex(12)}",
        "name": place_name(name if isinstance(name, str) else ""),
        "known": covenant.get("known") is True,
        "storyguide_id": covenant.get("storyguide_id", ""),
    }


def _refuse_placed(fields: dict[str, object], name: str, found_in: str) -> None:
    if name in fields:
        raise InvalidRecord(
            f"The {found_in} is damaged: an older one holds a Place already."
        )


def with_places(text: str, *, found_in: str) -> str:
    """The JSON in `text`, an export or a season snapshot at format version 3,
    as version 4. What isn't shaped as its covenants are is left for the
    store's door to refuse. InvalidRecord if it holds a Place already, which
    nothing wrote at that version."""
    try:
        document = cast("dict[str, object]", json.loads(text))
    except ValueError as error:
        raise InvalidRecord(f"The {found_in} is damaged: {error}") from None
    records = document.get("records")
    if isinstance(records, dict):
        kinds = cast("dict[str, object]", records)
        _refuse_placed(kinds, "place", found_in)
        held = kinds.get("covenant")
        places: list[dict[str, object]] = []
        for each in cast("list[object]", held) if isinstance(held, list) else ():
            if isinstance(each, dict):
                covenant = cast("dict[str, object]", each)
                _refuse_placed(covenant, "place_id", found_in)
                place = place_for(covenant)
                covenant["place_id"] = place["id"]
                places.append(place)
        kinds["place"] = places
    return json.dumps({**document, "format_version": 4})
