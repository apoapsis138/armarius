"""The armor Protection and Encumbrance an older Armarius had someone type.

A saga's tables, a whole-saga export and a season snapshot each held them, and
each loses them through here. No gear can be made from them: nothing says what
was worn or carried.
"""

from __future__ import annotations

import json
from typing import Final, cast

from .errors import InvalidRecord

_TYPED: Final = ("armor_protection", "encumbrance")


def drop_typed_gear(character: dict[str, object]) -> bool:
    """Take them out of a character's JSON fields, and say whether any were
    there."""
    had = [name for name in _TYPED if name in character]
    for name in had:
        del character[name]
    return bool(had)


def without_typed_gear(text: str, *, found_in: str) -> str:
    """The JSON in `text`, an export or a season snapshot at format version 2,
    as version 3. What isn't shaped as its characters are is left for the
    store's door to refuse."""
    try:
        document = cast("dict[str, object]", json.loads(text))
    except ValueError as error:
        raise InvalidRecord(f"The {found_in} is damaged: {error}") from None
    records = document.get("records")
    if isinstance(records, dict):
        held = cast("dict[str, object]", records).get("character")
        for each in cast("list[object]", held) if isinstance(held, list) else ():
            if isinstance(each, dict):
                drop_typed_gear(cast("dict[str, object]", each))
    return json.dumps({**document, "format_version": 3})
