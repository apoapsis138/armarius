"""Which entries a Virtue or Flaw names in what it changes at creation."""

from __future__ import annotations

from collections.abc import Iterable

from .abilities import Ability, AbilityGroup
from .creation import CreationStage
from .entries import House
from .entry_reference import EntryReference
from .shapes import CatalogEntry
from .virtues import VirtueOrFlaw


def creation_xp_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if not isinstance(entry, VirtueOrFlaw):
        return
    for field, spent in (
        ("creation_xp", entry.creation_xp),
        ("must_spend", entry.must_spend),
    ):
        for index, ref in enumerate(spent.abilities if spent else ()):
            yield EntryReference(
                where=f"{field}.abilities.{index}",
                target_id=ref.id,
                expected_kind=Ability,
                detail=ref.detail,
            )
    for index, blank in enumerate(entry.blanks):
        for at, left_out in enumerate(blank.leaves_out):
            yield EntryReference(
                where=f"blanks.{index}.leaves_out.{at}",
                target_id=left_out,
                expected_kind=House if blank.kind == "house" else Ability,
                # A book may leave out what isn't written yet, as a pack may not.
                may_await=":" not in entry.id,
            )
    if entry.creation_xp is None:
        return
    for index, more in enumerate(entry.creation_xp.also):
        for at, ref in enumerate(more.abilities):
            yield EntryReference(
                where=f"creation_xp.also.{index}.abilities.{at}",
                target_id=ref.id,
                expected_kind=Ability,
                detail=ref.detail,
            )
    for index, group in enumerate(entry.creation_xp.ability_groups):
        yield EntryReference(
            where=f"creation_xp.ability_groups.{index}",
            target_id=group,
            expected_kind=AbilityGroup,
        )


def creation_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    """What the rules of creation an entry changes are about."""
    if not isinstance(entry, VirtueOrFlaw):
        return
    for name, index, change in entry.creation.changes:
        where = f"creation.{name}.{index}"
        for at, group in enumerate(change.ability_groups):
            yield EntryReference(
                where=f"{where}.ability_groups.{at}",
                target_id=group,
                expected_kind=AbilityGroup,
            )
        if change.apart_from:
            yield EntryReference(
                where=f"{where}.apart_from",
                target_id=change.apart_from,
                expected_kind=CreationStage,
            )
