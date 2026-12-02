"""Ids that stay put from one build of a pack to the next.

A pack's sub-records (a Link, a Secret, a Virtue taken, a lab feature)
get a random id when made (models.traits.new_instance_id), so every
rebuild of the shipped packs would rewrite every one of them. Before a
pack is written, each such id is replaced by one made from where it
first sits in the pack (the record and the field holding it), and every
other mention of it (a stage's Gives away naming a Secret, a key) by the
same, so a rebuild with nothing changed rewrites nothing and a change
rewrites only the ids it moves."""

from __future__ import annotations

import hashlib
import re
from typing import Any

from ..packs import RANDOM_ID


def stable(data: Any) -> Any:
    """`data` with each random id replaced by one made from where it
    first sits."""
    found: dict[str, str] = {}
    made: set[str] = set()

    def renamed(text: str, where: str) -> str:
        def one(match: re.Match[str]) -> str:
            old = match.group(0)
            if old not in found:
                new, salt = _hashed(where), 0
                while new in made:
                    salt += 1
                    new = _hashed(f"{where}#{salt}")
                found[old] = new
                made.add(new)
            return found[old]

        return RANDOM_ID.sub(one, text)

    def walk(value: Any, where: str) -> Any:
        if isinstance(value, dict):
            found_keys = {key: renamed(key, f"{where}/{key}") for key in value}
            return {
                found_keys[key]: walk(item, f"{where}/{found_keys[key]}")
                for key, item in value.items()
            }
        if isinstance(value, list):
            return [
                walk(item, f"{where}/{_step(item, i)}") for i, item in enumerate(value)
            ]
        return renamed(value, where) if isinstance(value, str) else value

    return walk(data, "")


def _step(item: Any, index: int) -> str:
    """A list item's part of a path: a record's own id where it has one
    that isn't random, so records added before it don't move it; else its
    place in the list."""
    if isinstance(item, dict):
        own = item.get("id")
        if isinstance(own, str) and own and not RANDOM_ID.fullmatch(own):
            return own
    return str(index)


def _hashed(where: str) -> str:
    return hashlib.sha1(where.encode("utf-8")).hexdigest()[:12]
