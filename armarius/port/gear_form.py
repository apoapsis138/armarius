"""What the boxes for a House rule weapon and House rule armor ask, and what
is said of one."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final, cast

from ..catalog import (
    COST_CLASSES,
    MOST_GEAR_FIGURE,
    MOST_RANGE,
    WEAPON_TYPES,
    Ability,
    Armor,
    Catalog,
    CostClass,
    Coverage,
    Weapon,
    WeaponType,
)
from ..commands import ArmorDraft, CoverageDraft, Draft, WeaponDraft
from ..rules import count
from .sheet import Fact
from .virtue_form import FormBox

_TYPES: Final[Mapping[WeaponType, str]] = {
    each: each.capitalize() for each in WEAPON_TYPES
}
_COSTS: Final[Mapping[CostClass, str]] = {
    each: each.capitalize() for each in COST_CLASSES
}


def weapon_asked(box: FormBox, was: Draft | None, catalog: Catalog) -> WeaponDraft:
    old = was if isinstance(was, WeaponDraft) else None
    name = box.words(
        "name",
        "Name",
        old.name if old else "",
        example="e.g. War Scythe",
        missing="Give it a name.",
    )
    first: WeaponType = old.type if old else "melee"
    kind = cast("WeaponType", box.pick("type", "Type", _TYPES, first) or first)
    unarmed = kind == "melee" and box.yes(
        "unarmed",
        "Way to fight unarmed",
        bool(old and old.cost is None),
        "Like a kick. Nobody can buy or carry it.",
    )
    harmless = unarmed and box.yes(
        "harmless",
        "Can't hurt anyone",
        bool(old and old.damage is None),
        "Like a dodge.",
    )
    used = old.ability if old else ""
    ability = box.pick("ability", "Ability", _abilities(catalog, used), used)
    initiative = _figure(box, "initiative", "Initiative", old and old.initiative)
    attack = None if harmless else _figure(box, "attack", "Attack", old and old.attack)
    defense = _figure(box, "defense", "Defense", old and old.defense)
    damage = None if harmless else _figure(box, "damage", "Damage", old and old.damage)
    reach: int | None = None
    if kind == "missile":
        start = (old and old.range) or 5
        note = "In paces."
        reach = _figure(box, "range", "Range", start, 1, MOST_RANGE, note=note)
    strength: int | None = None
    load, cost = 0, None
    if not unarmed:
        strength = _figure(
            box, "min_strength", "Minimum Strength", old and old.min_strength
        )
        load = _figure(box, "load", "Load", old and old.load, 0)
        cost = _cost(box, old and old.cost)
    page, text, summary = box.described(was)
    return WeaponDraft(
        name=name,
        type=kind,
        ability=ability,
        initiative=initiative,
        attack=attack,
        defense=defense,
        damage=damage,
        min_strength=strength,
        load=load,
        cost=cost,
        range=reach,
        page=page,
        text=text,
        summary=summary,
    )


def armor_asked(box: FormBox, was: Draft | None) -> ArmorDraft:
    old = was if isinstance(was, ArmorDraft) else None
    name = box.words(
        "name",
        "Name",
        old.name if old else "",
        example="e.g. Boiled Hide",
        missing="Give it a name.",
    )
    partial = _worn(box, "partial", "Partial", old.partial if old else _NEW)
    full = _worn(box, "full", "Full", old.full if old else None)
    if partial is None and full is None:
        box.wrong("Armor is worn as partial, as full, or as either.")
    cost = _cost(box, old and old.cost)
    page, text, summary = box.described(was)
    return ArmorDraft(
        name=name,
        partial=partial,
        full=full,
        cost=cost,
        page=page,
        text=text,
        summary=summary,
    )


#: What new armor starts from: worn as partial, with its figures still to give.
_NEW: Final = CoverageDraft(protection=0, load=0)


def _worn(
    box: FormBox, key: str, label: str, start: CoverageDraft | None
) -> CoverageDraft | None:
    if not box.yes(key, f"Can be worn as {key} armor", start is not None):
        return None
    protection = _figure(
        box, f"{key}_protection", f"{label} Protection", start and start.protection, 0
    )
    load = _figure(box, f"{key}_load", f"{label} Load", start and start.load, 0)
    return CoverageDraft(protection=protection, load=load)


def _figure(
    box: FormBox,
    key: str,
    label: str,
    start: int | None,
    least: int = -MOST_GEAR_FIGURE,
    most: int = MOST_GEAR_FIGURE,
    *,
    note: str = "",
) -> int:
    figure = box.number(key, label, start or 0, note=note)
    if not least <= figure <= most:
        box.wrong(f"{label} is from {least} to {most}.")
    return figure


def _cost(box: FormBox, start: CostClass | None) -> CostClass:
    first: CostClass = start or "standard"
    return cast("CostClass", box.pick("cost", "Cost", _COSTS, first) or first)


def _abilities(catalog: Catalog, used: str) -> dict[str, str]:
    """The Abilities a weapon may be used with, those that weapons already use
    before the rest. The one it is `used` with is there even out of play."""
    entries = dict(catalog.entries)
    if (now := catalog.known(used)) is not None:
        entries[used] = now
    entries = entries.values()
    fights = {entry.ability for entry in entries if isinstance(entry, Weapon)}
    named = {
        entry.id: entry.name
        for entry in entries
        if isinstance(entry, Ability) and not (entry.has_blank or entry.never_rolled)
    }
    order = sorted(named, key=lambda each: (each not in fights, named[each]))
    return {each: named[each] for each in order}


def weapon_line(weapon: Weapon) -> str:
    if weapon.is_unarmed:
        return "Way to fight unarmed"
    return "Shield" if weapon.type == "shield" else f"{_TYPES[weapon.type]} weapon"


def weapon_facts(weapon: Weapon, catalog: Catalog) -> tuple[Fact, ...]:
    used = catalog.known(weapon.ability)
    figures = (
        ("Initiative", weapon.initiative),
        ("Attack", weapon.attack),
        ("Defense", weapon.defense),
        ("Damage", weapon.damage),
        ("Minimum Strength", weapon.min_strength),
    )
    reach = (
        (Fact(label="Range", value=count(weapon.range, "pace")),)
        if weapon.range is not None
        else ()
    )
    return (
        *((Fact(label="Ability", value=used.name),) if used else ()),
        *(
            Fact(label=label, value=_signed(figure))
            for label, figure in figures
            if figure is not None
        ),
        *reach,
        Fact(label="Load", value=str(weapon.load)),
        *((Fact(label="Cost", value=_COSTS[weapon.cost]),) if weapon.cost else ()),
    )


def armor_facts(armor: Armor) -> tuple[Fact, ...]:
    return (
        Fact(label="Partial", value=_said(armor.partial)),
        Fact(label="Full", value=_said(armor.full)),
        Fact(label="Cost", value=_COSTS[armor.cost]),
    )


def _said(worn: Coverage | None) -> str:
    if worn is None:
        return "Not worn this way"
    return f"Protection {worn.protection}, Load {worn.load}"


def _signed(figure: int) -> str:
    return f"{figure:+d}" if figure else "0"
