"""Which entries a quick start and a sample childhood name."""

from __future__ import annotations

from collections.abc import Iterable

from .abilities import Ability, AbilityGroup
from .creation import CreationStage
from .entries import MythicCompanionKind
from .entry_reference import EntryReference
from .quick_starts import QuickStart, SampleChildhood
from .shapes import CatalogEntry
from .virtues import VirtueOrFlaw


def quick_start_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if not isinstance(entry, QuickStart):
        return
    if entry.mythic_kind:
        yield EntryReference(
            where="mythic_kind",
            target_id=entry.mythic_kind,
            expected_kind=MythicCompanionKind,
        )
    if entry.social_status:
        yield EntryReference(
            where="social_status",
            target_id=entry.social_status,
            expected_kind=VirtueOrFlaw,
            category="social_status",
        )
    blanks = [
        (f"versions.{at}.blanks.{nth}", blank)
        for at, version in enumerate(entry.versions)
        for nth, blank in enumerate(version.blanks)
    ]
    named = (
        *((f"versions.{at}.entries", v.entries) for at, v in enumerate(entry.versions)),
        *((f"slots.{at}.options", slot.options) for at, slot in enumerate(entry.slots)),
        *((f"slots.{at}.beside", slot.beside) for at, slot in enumerate(entry.slots)),
        *((f"{where}.takes", blank.takes) for where, blank in blanks),
    )
    for where, ids in named:
        for each in ids:
            yield EntryReference(
                where=where, target_id=each, expected_kind=VirtueOrFlaw
            )
    for where, blank in blanks:
        for each in blank.ability_groups:
            yield EntryReference(
                where=f"{where}.ability_groups",
                target_id=each,
                expected_kind=AbilityGroup,
            )


def childhood_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if not isinstance(entry, SampleChildhood):
        return
    yield EntryReference(
        where="stage", target_id=entry.stage, expected_kind=CreationStage
    )
    for index, ability in enumerate(entry.abilities):
        yield EntryReference(
            where=f"abilities.{index}",
            target_id=ability.id,
            expected_kind=Ability,
            detail=ability.detail,
            needs_detail=True,
        )
