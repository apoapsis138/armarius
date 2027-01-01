"""The armor Protection and Encumbrance an older Armarius had someone type.

A saga's tables, a whole-saga export and a season snapshot each held them, and
each loses them through here. No gear can be made from them: nothing says what
was worn or carried.
"""

from __future__ import annotations

from typing import Final, cast

_TYPED: Final = ("armor_protection", "encumbrance")


def drop_typed_gear(character: dict[str, object]) -> bool:
    """Take them out of a character's JSON fields, and say whether any were
    there."""
    had = [name for name in _TYPED if name in character]
    for name in had:
        del character[name]
    return bool(had)


def drop_all_typed_gear(document: dict[str, object]) -> None:
    """Take them out of every character in an export or a season snapshot at
    format version 2. What isn't shaped as its characters are is left for the
    store's door to refuse."""
    records = document.get("records")
    if isinstance(records, dict):
        held = cast("dict[str, object]", records).get("character")
        for each in cast("list[object]", held) if isinstance(held, list) else ():
            if isinstance(each, dict):
                drop_typed_gear(cast("dict[str, object]", each))
