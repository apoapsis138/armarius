"""Ids made from names: a slug, kept unique among the ids already used.
Below storage, so a module that makes records while a saga loads
(story_lines) can make their ids too."""

from __future__ import annotations

import re
from collections.abc import Iterable

_SLUG_RE = re.compile(r"[^a-z0-9]+")

#: The most of a name an id made from it keeps: more than any shipped id
#: needs, and short enough that an id built around one
#: ("labtext_longevity_<id>_<hex>") stays a plain id (shapes.PLAIN_ID).
SLUG_LENGTH = 120


def slugify(text: str) -> str:
    slug = _SLUG_RE.sub("_", text.strip().lower()).strip("_")
    return slug[:SLUG_LENGTH].rstrip("_") or "id"


def generate_unique_id(name: str, existing_ids: Iterable[str]) -> str:
    """A slug derived from `name`, disambiguated against `existing_ids`.

    Used for saga ids (checked against ids on disk) and for covenant/
    character/laboratory/book ids (checked against ids already in that
    saga) -- anywhere we need a filesystem- and JSON-key-safe id from a
    human-entered name.
    """
    base = slugify(name)
    existing = set(existing_ids)
    if base not in existing:
        return base
    suffix = 2
    while f"{base}_{suffix}" in existing:
        suffix += 1
    return f"{base}_{suffix}"
