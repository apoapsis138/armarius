"""An entry a book defines as the same as another: it is given what the other
does as the catalog loads, so no rule reads it any differently.

Pattern: Prototype. The entry written `same_as` X keeps its own name, page,
blanks and what it asks of its holder, and never counts as X.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import MISSING, fields, replace
from typing import Final

from .reading import CatalogError
from .shapes import BadField, CatalogEntry
from .virtues import VirtueOrFlaw

#: What is copied from the other entry.
COPIED: Final = ("modifiers", "grants", "facts", "handler")
#: What else an entry may do to its holder, which is not copied.
_NOT_COPIED: Final = (
    "creation_xp",
    "replaces_stages",
    "must_spend",
    "trait_limit",
    "creation",
)


def _written(entry: VirtueOrFlaw, names: tuple[str, ...]) -> list[str]:
    """Those of its fields `names` that say anything."""
    unsaid = {
        each.name: each.default
        if each.default_factory is MISSING
        else each.default_factory()
        for each in fields(entry)
    }
    return [name for name in names if getattr(entry, name) != unsaid[name]]


def with_copied(
    label: str, entry: CatalogEntry, loaded: Mapping[str, CatalogEntry]
) -> CatalogEntry:
    """`entry` with what the one it is the same as does. CatalogError if either
    can't be copied so. One that names no Virtue or Flaw is left as it is, for
    `check_references` to refuse."""
    if not isinstance(entry, VirtueOrFlaw) or not entry.same_as:
        return entry
    other = loaded.get(entry.same_as)
    if not isinstance(other, VirtueOrFlaw):
        return entry
    said = f"{label}: entry {entry.id!r} same_as"
    if own := _written(entry, COPIED):
        raise CatalogError(
            f"{said}: it takes its {own[0]} from {other.id!r}, so it can't "
            "have its own."
        )
    if other.same_as:
        raise CatalogError(
            f"{said} names {other.id!r}, which is itself the same as "
            f"{other.same_as!r}. Name an entry that says what it does."
        )
    if lost := _written(other, _NOT_COPIED):
        raise CatalogError(
            f"{said} names {other.id!r}, whose {lost[0]} can't be copied. Write "
            "out what the entry does instead."
        )
    if other.grants.choices:
        raise CatalogError(
            f"{said} names {other.id!r}, whose grants have a choice to make, "
            "which can't be copied. Write out what the entry does instead."
        )
    try:
        return replace(entry, **{name: getattr(other, name) for name in COPIED})
    except BadField as error:
        where = ".".join(map(str, error.path))
        raise CatalogError(
            f"{said}: copied from {other.id!r}, {where}: {error}"
        ) from None
