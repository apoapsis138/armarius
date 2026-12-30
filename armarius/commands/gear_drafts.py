"""Weapons and armor as their House rule forms ask for them.

Pattern: Data Transfer Object.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from ..catalog import Armor, Citation, CostClass, Coverage, Weapon, WeaponType
from .field_sides import (
    CITATION,
    EVERY_ENTRY,
    NO_FIELDS,
    FieldSides,
    Written,
    described,
)

WEAPON_FIELDS: Final[Mapping[type[object], FieldSides]] = MappingProxyType(
    {
        Weapon: EVERY_ENTRY.and_also(
            asked="type ability initiative attack defense damage min_strength load "
            "cost range text summary"
        ),
        Citation: CITATION,
    }
)
ARMOR_FIELDS: Final[Mapping[type[object], FieldSides]] = MappingProxyType(
    {
        Armor: EVERY_ENTRY.and_also(asked="partial full cost text summary"),
        Coverage: NO_FIELDS.and_also(asked="protection load"),
        Citation: CITATION,
    }
)


@dataclass(frozen=True, slots=True, kw_only=True)
class WeaponDraft:
    """A weapon or shield as its form asks for it."""

    name: str
    type: WeaponType
    ability: str
    initiative: int
    attack: int | None
    defense: int
    damage: int | None
    #: None, as `cost` is, for a way to fight unarmed.
    min_strength: int | None
    load: int
    cost: CostClass | None
    range: int | None = None
    page: int | None = None
    text: str = ""
    summary: str = ""

    kind = "weapon"
    ids = "weapon"

    def written(self) -> Written:
        """Its fields as an entry has them, None for one to leave out."""
        return {
            "name": self.name.strip(),
            "type": self.type,
            "ability": self.ability,
            "initiative": self.initiative,
            "attack": self.attack,
            "defense": self.defense,
            "damage": self.damage,
            "min_strength": self.min_strength,
            "load": self.load,
            "cost": self.cost,
            "range": self.range,
            **described(self.page, self.text, self.summary),
        }


@dataclass(frozen=True, slots=True, kw_only=True)
class CoverageDraft:
    """What armor gives and weighs, worn partial or full."""

    protection: int
    load: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ArmorDraft:
    """Armor as its form asks for it."""

    name: str
    #: Each is None if the armor isn't worn so.
    partial: CoverageDraft | None
    full: CoverageDraft | None
    cost: CostClass
    page: int | None = None
    text: str = ""
    summary: str = ""

    kind = "armor"
    ids = "armor"

    def written(self) -> Written:
        """Its fields as an entry has them, None for one to leave out."""
        return {
            "name": self.name.strip(),
            "partial": _worn(self.partial),
            "full": _worn(self.full),
            "cost": self.cost,
            **described(self.page, self.text, self.summary),
        }


def _worn(draft: CoverageDraft | None) -> Written | None:
    return draft and {"protection": draft.protection, "load": draft.load}


def weapon_draft_of(entry: Weapon) -> WeaponDraft:
    return WeaponDraft(
        name=entry.name,
        type=entry.type,
        ability=entry.ability,
        initiative=entry.initiative,
        attack=entry.attack,
        defense=entry.defense,
        damage=entry.damage,
        min_strength=entry.min_strength,
        load=entry.load,
        cost=entry.cost,
        range=entry.range,
        page=entry.citation.page,
        text=entry.text,
        summary=entry.summary,
    )


def armor_draft_of(entry: Armor) -> ArmorDraft:
    partial, full = (
        worn and CoverageDraft(protection=worn.protection, load=worn.load)
        for worn in (entry.partial, entry.full)
    )
    return ArmorDraft(
        name=entry.name,
        partial=partial,
        full=full,
        cost=entry.cost,
        page=entry.citation.page,
        text=entry.text,
        summary=entry.summary,
    )


def gear_rules_changed(
    before: WeaponDraft | ArmorDraft, now: WeaponDraft | ArmorDraft
) -> bool:
    """Whether they differ in more than their name, page and prose."""
    prose = {"name", "page", "text", "summary"}
    was, is_now = (
        {key: said for key, said in each.written().items() if key not in prose}
        for each in (before, now)
    )
    return was != is_now
