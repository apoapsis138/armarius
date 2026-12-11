"""Logic behind a Familiar's sheet -- no UI in here.

The sheet's sections: Identity & Cords, Characteristics, Combat &
Health, Abilities, Bond Powers.
"""

from __future__ import annotations

from . import catalog, entry_reading, experiment_text, storage
from . import possessions as pos
from . import sheet_text as st
from .markup import escape
from .models import (
    FULL,
    BondPower,
    Character,
    Familiar,
    Saga,
    ScoredTrait,
    VirtueFlawInstance,
)
from .rules.enchantment import bond_power_breakdown, bond_power_level
from .rules.familiar_seasons import HEARTBEAST, cord_cost


def unbonded_magi(saga: Saga) -> list[Character]:
    """Full magi with no Familiar bound yet -- one per magus at a time. A
    line or sketch magus has no sheet to bind one to, and a Bjornaer can't
    bind one (DE p. 234)."""
    bonded = {f.character_id for f in saga.familiars}
    return [
        c
        for c in saga.characters
        if c.type == "magus"
        and c.detail == FULL
        and c.id not in bonded
        and not any(vf.vf_id == HEARTBEAST for vf in c.virtues_flaws)
    ]


def bind_familiar(
    saga: Saga, magus: Character, name: str, *, bound: bool = True
) -> Familiar:
    """Add a new Familiar called `name` for `magus` to the saga. One
    `bound` already (before play) has the bond's gifts at once; otherwise
    they come when the binding season is played (grant_bond). It starts as
    an animal mind, with Cunning: most familiars are beasts."""
    familiar = Familiar(
        id=storage.generate_unique_id(name, [f.id for f in saga.familiars]),
        character_id=magus.id,
        name=name,
        cunning=True,
    )
    saga.familiars.append(familiar)
    if bound:
        grant_bond(familiar, magus)
    return familiar


def grant_bond(familiar: Familiar, magus: Character) -> list[str]:
    """The binding gives both partners the True Friend Virtue and a Loyal
    (Partner) +3 Personality Trait, and a familiar with only Cunning human
    intelligence at -3 (DE p. 267); each once. Returns which partners were
    given the Virtue or the Trait."""
    if familiar.cunning:
        familiar.characteristics.intelligence = -3
        familiar.cunning = False
    granted = bond_virtue_ids()
    given: list[str] = []
    for partner in (familiar, magus):
        held = {vf.vf_id for vf in partner.virtues_flaws}
        new = [vf_id for vf_id in granted if vf_id not in held]
        partner.virtues_flaws += [VirtueFlawInstance(vf_id=vf_id) for vf_id in new]
        if not any(t.name == "Loyal (Partner)" for t in partner.personality_traits):
            partner.personality_traits.append(
                ScoredTrait(name="Loyal (Partner)", score=3)
            )
            given.append(partner.name)
        elif new:
            given.append(partner.name)
    return given


def bond_virtue_ids() -> dict[str, str]:
    """The Virtues the binding grants both partners (True Friend), id to
    name."""
    return {
        entry.id: entry.name
        for entry in catalog.load_virtue_flaw_catalog()
        if "familiar_bond" in entry.granted_by
    }


def is_bound(familiar: Familiar) -> bool:
    """Whether the bond has been made: it has a year bound, or the familiar
    holds the bond's Virtue."""
    granted = bond_virtue_ids()
    return familiar.year_bound is not None or any(
        vf.vf_id in granted for vf in familiar.virtues_flaws
    )


def magus_of(saga: Saga, familiar: Familiar) -> Character | None:
    """The magus who bound `familiar`."""
    return saga.character(familiar.character_id)


def identity_text(saga: Saga, familiar: Familiar) -> str:
    magus = magus_of(saga, familiar)
    lines = [
        f"Magus Partner: {escape(magus.name) if magus is not None else '(unknown)'}",
        f"Species / Description: {escape(familiar.species) or '(not set)'}",
        "Season / Year Bound: "
        + (
            f"{familiar.season_bound} {familiar.year_bound}"
            if familiar.season_bound and familiar.year_bound is not None
            else "(not set)"
        ),
        f"Magic Might Score: {familiar.magic_might}"
        + (
            f" (Current Pool: {familiar.might_pool})"
            if familiar.might_pool is not None
            else ""
        ),
        f"Size: {familiar.size} (Wound Multiplier: {familiar.wound_multiplier})",
    ]
    return "\n".join(lines)


def binding_text(familiar: Familiar) -> str:
    f = familiar
    return "\n".join(
        [
            "Binding Arts Used: "
            + (
                f"{f.binding_technique} / {f.binding_form}"
                if f.binding_technique or f.binding_form
                else "(not set)"
            ),
            f"Initial Binding Lab Total: {f.binding_lab_total}",
            f"Target Binding Level: {f.target_binding_level}",
            f"Cumulative Vis Spent on Binding: {f.vis_spent_binding} pawns",
            *experiment_text.effect_lines(
                f.experimental_effects, "What experimenting left on the bond"
            ),
        ]
    )


#: (attribute, display label, mechanical-effect blurb) for the three Cords,
#: in sheet order.
CORDS: tuple[tuple[str, str, str], ...] = (
    (
        "golden_cord",
        "Golden Cord",
        "Subtracts score from Magic & Lab Botch Dice (min 1 botch die remaining).",
    ),
    (
        "silver_cord",
        "Silver Cord",
        "Bonus to Personality Trait rolls & Mental Resistance (add it at the "
        "table: the app rolls neither). "
        "Mind-Freeing Roll: Stress Die + Score >= 9.",
    ),
    (
        "bronze_cord",
        "Bronze Cord",
        "Bonus to Base Soak, Healing rolls, Deprivation rolls, and Aging rolls.",
    ),
)


def cords_text(familiar: Familiar) -> str:
    lines = []
    for attribute, label, blurb in CORDS:
        score = getattr(familiar, attribute)
        lines.append(f"{label}: +{score} ({cord_cost(score)} pts) — {blurb}")
    return "\n".join(lines)


def characteristics_text(familiar: Familiar) -> str:
    """The Characteristics as on the Character sheet, plus the two
    derived-defense figures. Base Soak and Magic Resistance are typed in, not
    computed (see Familiar.base_soak/magic_resistance)."""
    return (
        f"{st.characteristics_text(familiar.characteristics, cunning=familiar.cunning)}\n\n"
        f"Base Soak: {familiar.base_soak}    "
        f"Magic Resistance: {familiar.magic_resistance}"
    )


def vf_rows(familiar: Familiar, vf_type: str) -> list[tuple[int | None, str]]:
    return st.vf_rows(familiar.virtues_flaws, vf_type)


def vf_info_text(
    familiar: Familiar,
    index: int | None,
    read_hint: str | None = entry_reading.READ_HINT,
) -> str:
    return st.vf_info_text(familiar.virtues_flaws, index, read_hint)


def personality_trait_rows(familiar: Familiar) -> list[tuple[int | None, str]]:
    return st.trait_rows(familiar.personality_traits)


def reputation_rows(familiar: Familiar) -> list[tuple[int | None, str]]:
    return st.trait_rows(familiar.reputations)


def wounds_text(familiar: Familiar) -> str:
    return st.wounds_text(familiar.wounds)


def fatigue_text(familiar: Familiar) -> str:
    return st.fatigue_text(familiar.fatigue_level)


def natural_weapon_rows(familiar: Familiar) -> list[tuple[int, str]]:
    return [
        (index, pos.row_label(pos.PossessionEntry("weapon", weapon)))
        for index, weapon in enumerate(familiar.natural_weapons)
    ]


def natural_weapon_info_text(familiar: Familiar, index: int | None) -> str:
    if index is None:
        return "[dim]Select an attack to see its details.[/]"
    weapon = familiar.natural_weapons[index]
    return pos.detail_text(pos.PossessionEntry("weapon", weapon))


def ability_rows(familiar: Familiar) -> list[tuple[int | None, str]]:
    return st.ability_rows(familiar.abilities, familiar.virtues_flaws)


def ability_info_text(
    familiar: Familiar,
    index: int | None,
    read_hint: str | None = entry_reading.READ_HINT,
) -> str:
    return st.ability_info_text(
        familiar.abilities, index, familiar.virtues_flaws, read_hint
    )


def bond_power_rows(familiar: Familiar) -> list[tuple[int, str]]:
    return [
        (index, escape(power.name) or "(unnamed)")
        for index, power in enumerate(familiar.bond_powers)
    ]


def _bond_level_text(power: BondPower) -> str:
    """ "20" as typed, or "25 = 10 + 10 (Concentration...)" worked out."""
    parts = bond_power_breakdown(power)
    if len(parts) == 1:
        return str(power.level)
    breakdown = " + ".join(
        [str(parts[0][1]), *(f"{levels} ({label})" for label, levels in parts[1:])]
    )
    return f"{bond_power_level(power)} = {breakdown}"


def bond_power_info_text(familiar: Familiar, index: int | None) -> str:
    if index is None:
        return "[dim]Select a Bond Power to see its details.[/]"
    power = familiar.bond_powers[index]
    tech_form = " / ".join(t for t in (power.technique, power.form) if t) or "(none)"
    lines = [
        f"[b]Name:[/] {escape(power.name) or '(unnamed)'}",
        f"[b]Level:[/] {_bond_level_text(power)}",
        f"[b]Technique / Form:[/] {escape(tech_form)}",
        f"[b]Target & Controller:[/] {escape(power.target_controller) or '(not set)'}",
        f"[b]Uses/Day:[/] {power.uses_per_day}",
        f"[b]Penetration:[/] {power.penetration}",
        f"[b]Vis Spent:[/] {power.vis_spent}",
        f"[b]Cosmetic Trait:[/] {escape(power.cosmetic_trait) or '(none)'}",
        *experiment_text.effect_lines(power.experimental_effects),
    ]
    return "\n".join(lines)
