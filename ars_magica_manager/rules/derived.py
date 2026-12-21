"""Derived character values: Size, the Damage Table's wound
ranges, Wound and Fatigue penalties, Encumbrance and Soak.

- Size: the typed base (0 for an adult human) plus Virtues and Flaws such as
  Large (+1), Giant Blood (+2), Small Frame (-1) and Dwarf (-2).
- Wound ranges: each band is max(1, 5 + Size) wide (Size 0: Light 1-5,
  Medium 6-10, Heavy 11-15, Incapacitating 16-20, Dead 21+).
- Wound Penalty: -1 per Light, -3 per Medium, -5 per Heavy wound, summed.
  Fatigue: Fresh 0, Winded 0, Weary -1, Tired -3, Dazed -5. Both apply to
  every roll (not Soak) and add together; Enduring Constitution makes each
  1 better (not past 0), Low Tolerance 1 worse.
- Encumbrance: Burden is the highest n whose n(n+1)/2 the total Load
  reaches; Encumbrance is Burden less a positive Strength (never below 0).
- Soak: Stamina + armour Protection (+ Virtues such as Tough), plus the
  adjustment typed on the sheet. The armour is one whole suit, or Lords of
  Men's pieces with their Protection and Load summed (rules.armour). A magus's Form bonus adds only against harm
  of that Form, so it is not part of the standing figure.

No screen uses wound_for() yet: it is a rule for a screen still to come, and
only the tests call it.
"""

from __future__ import annotations

from collections.abc import Sequence

from .. import catalog
from ..models import (
    PLAYED_AS_HEARTBEAST,
    Character,
    Condition,
    Possession,
    Saga,
    VirtueFlawInstance,
    Wounds,
)
from ..models.character import DiseaseStage, WoundSeverity
from ..models.common import FatigueLevel, value_for
from . import armour as armour_rules
from . import bjornaer, conditions, divine_state, effects, equipment, options
from . import xp as xp_rules
from .breakdown import Breakdown, Line
from .rounding import round_down, round_up
from .scores import character_source, effective_art, sources

#: The Magic Resistance the Divine gives the ordained and anointed, by
#: office; their wives share their husbands' (DE p. 420; Commanding Aura,
#: p. 74). Soak gains a fifth of it.
OFFICE_RESISTANCE: dict[str, int] = {
    "Archbishop": 10,
    "King (crowned)": 10,
    "Queen (a crowned king's wife)": 10,
    "Legatus missus": 15,
    "Cardinal or legatus a latere": 20,
    "Pope": 25,
    # The other faiths' leaders (Realms of Power: The Divine p. 43): their
    # kings and crowned eastern Christian rulers are "King (crowned)".
    "Greek patriarch": 20,
    "Head of another eastern church": 25,
    "Caliph or Shi'i imam": 25,
    "Chief qadi or mufti": 20,
    "Senior qadi or mufti": 10,
    "Sultan (invested)": 10,
    "Exilarch": 25,
    "Chief rabbi": 20,
    "Senior rabbi": 10,
}
OFFICE_SOURCE = (
    "Ars Magica Definitive Edition, Chapter 12: Church Officers and Sovereigns, p. 420"
)

SOURCE = (
    "Ars Magica Definitive Edition, Chapter Eleven: Obstacles, Combat Scores, Damage "
    "Table, Wounds, Fatigue and Encumbrance, pp. 393, 403-406"
)
ANIMAL_SOURCE = "Grogs, Chapter Seven: Horses & Hounds, p. 137"
SIZE_SOURCE = "Ars Magica Definitive Edition, Chapter Three: Characters, Size, p. 26"

WOUND_PENALTIES: dict[WoundSeverity, int] = {"light": -1, "medium": -3, "heavy": -5}
FATIGUE_PENALTIES: dict[FatigueLevel, int] = {
    "fresh": 0,
    "winded": 0,
    "weary": -1,
    "tired": -3,
    "dazed": -5,
    "unconscious": 0,  # no actions at all, rather than a penalty
}
WOUND_BANDS: tuple[str, ...] = ("Light", "Medium", "Heavy", "Incapacitating")


def size(character: Character) -> Breakdown:
    """The character's Size: the typed base plus Size Virtues and Flaws,
    in the shape the character is in."""
    character = bjornaer.as_played(character)
    found = effects.collect(sources(character), "size")
    return effects.combine(
        character.background.size,
        found,
        base_label="Base Size",
        base_source=SIZE_SOURCE,
    )


def wound_ranges(size: int) -> list[tuple[str, int, int | None]]:
    """The Damage Table for a Size: (wound, lowest, highest) for each band,
    the last (Dead) open-ended."""
    width = max(1, 5 + size)
    bands = [
        (name, width * i + 1, width * (i + 1)) for i, name in enumerate(WOUND_BANDS)
    ]
    return [*bands, ("Dead", width * len(WOUND_BANDS) + 1, None)]


def wound_for(excess: int, size: int) -> str | None:
    """The wound a blow that beats Soak by `excess` deals (None for none)."""
    if excess <= 0:
        return None
    for name, _low, high in wound_ranges(size):
        if high is None or excess <= high:
            return name
    return "Dead"  # pragma: no cover - the last band is open-ended


def _adjusted(
    penalty: int,
    virtues_flaws: Sequence[VirtueFlawInstance],
    applies_to: str,
    held: Sequence[Condition] = (),
) -> int:
    """A penalty made better (Enduring Constitution) or worse (Low
    Tolerance) by the character's Virtues and Flaws and the Conditions they
    are in (Ríastradh, which ignores it: x0); only a penalty there is
    changes, and a better one stops at 0."""
    if not penalty:
        return 0
    found = effects.collect(
        [character_source(virtues_flaws), conditions.source(held)], applies_to
    )
    return min(0, effects.combine(penalty, found).whole)


#: A disease's Disease Penalty by its stage (Art & Academe p. 46); a
#: Critical one has no number and allows no action at all.
DISEASE_PENALTIES: dict[DiseaseStage, int] = {"Minor": -1, "Serious": -3, "Major": -5}


def disease_penalty(wounds: Wounds) -> int:
    """The diseases' Disease Penalties together (none for one that gives
    Flaws instead)."""
    return sum(
        value_for(DISEASE_PENALTIES, d.level, 0) for d in wounds.diseases if d.penalty
    )


def wound_penalty(
    wounds: Wounds,
    virtues_flaws: Sequence[VirtueFlawInstance] = (),
    *,
    diseases: bool = True,
    conditions: Sequence[Condition] = (),
) -> int:
    """The Wound Penalty, with bruises' and (unless `diseases` is False)
    Disease Penalties, which work as a wound's (Lords of Men p. 132; Art &
    Academe p. 46); `conditions` are those the character is in."""
    bruises = wounds.bruises
    return _adjusted(
        wounds.light * WOUND_PENALTIES["light"]
        + wounds.medium * WOUND_PENALTIES["medium"]
        + wounds.heavy * WOUND_PENALTIES["heavy"]
        + sum(n * value_for(WOUND_PENALTIES, k, 0) for k, n in bruises.items())
        + (disease_penalty(wounds) if diseases else 0),
        virtues_flaws,
        "wound_penalty",
        conditions,
    )


def fatigue_penalty(
    level: str,
    virtues_flaws: Sequence[VirtueFlawInstance] = (),
    *,
    conditions: Sequence[Condition] = (),
) -> int:
    return _adjusted(
        value_for(FATIGUE_PENALTIES, level, 0),
        virtues_flaws,
        "fatigue_penalty",
        conditions,
    )


def character_wound_penalty(character: Character, *, diseases: bool = True) -> int:
    """The character's Wound Penalty, with their Virtues, Flaws and the
    Conditions they are in (a Living Ghost's Ghostly Body)."""
    return wound_penalty(
        character.wounds,
        character.virtues_flaws,
        diseases=diseases,
        conditions=character.conditions,
    )


def character_fatigue_penalty(character: Character) -> int:
    """The character's Fatigue penalty, with their Virtues, Flaws and the
    Conditions they are in (the Ríastradh)."""
    return fatigue_penalty(
        character.fatigue_level,
        character.virtues_flaws,
        conditions=character.conditions,
    )


BODY_SOURCE = (
    "Ars Magica Definitive Edition, Fatigue p. 403, Wounds p. 404 (all rolls and "
    "totals, Soak aside)"
)


def body_lines(character: Character, *, halved: bool = False) -> list[Line]:
    """The wound and Fatigue penalties a roll takes, each on its own line
    (on all rolls and totals but Soak, DE pp. 403-404); `halved` halves
    each (a Mastered Rune, Hedge Magic RE p. 121), rounded down as the
    rule names no rounding (DE p. 6): -3 halved is -2."""
    lines: list[Line] = []
    for label, penalty in (
        ("Wounds", character_wound_penalty(character)),
        ("Fatigue", character_fatigue_penalty(character)),
    ):
        amount = round_down(penalty / 2) if halved else penalty
        if amount:
            lines.append(Line(label, amount=amount, source=BODY_SOURCE))
    return lines


def burden(load: int) -> int:
    """The highest n with Load >= n(n+1)/2: the Art table's shape."""
    return xp_rules.score_from_xp(load, xp_rules.ART_FACTOR)


def encumbrance(load: int, strength: int) -> int:
    """Burden, less Strength when it's positive (spare Strength is no bonus)."""
    return max(0, burden(load) - max(strength, 0))


def carried_load(inventory: Sequence[Possession]) -> int:
    """The Load the character carries: the armour worn and the weapons
    carried, times how many of each (DE p. 403); an outfit of Lords of
    Men's pieces adds its pieces' Load, rounded up (p. 140). Other armour,
    and weapons not carried, are kept elsewhere."""
    weapons = sum(
        item.load * max(item.quantity, 1)
        for item in inventory
        if item.kind == "weapon" and item.carried
    )
    return weapons + armour_rules.load(inventory)


def walking_pace(character: Character, saga: Saga | None = None) -> int:
    """Paces a combat round at a walk: 10 + Quickness - Encumbrance (a
    hurry twice that, a run four times) (DE p. 395)."""
    played = bjornaer.as_played(character)
    enc = character_encumbrance(played, saga)
    return max(0, 10 + played.characteristics.quickness - enc)


def worn_armour(inventory: Sequence[Possession]) -> Possession | None:
    """The whole suit worn, or the body armour of an outfit of pieces (see
    rules.armour.worn for all of them)."""
    armour = armour_rules.worn(inventory)
    return armour[0] if armour else None


def primitive_armour(character: Character, armour: Possession) -> bool:
    """Primitive Equipment in armour that isn't Inexpensive: -1 to its
    Protection and Initiative, and +1 to Burden (DE p. 141)."""
    if not catalog.has_virtue(character, "vf_primitive_equipment"):
        return False

    definition = catalog.load_armor_catalog_by_id().get(
        armour.gear_id or ""
    ) or catalog.load_armor_piece_catalog_by_id().get(armour.gear_id or "")
    cost = definition.cost if definition is not None else armour.gear_quality
    return cost != "Inexpensive"


def weapon_cost(weapon: Possession) -> str:
    """The weapon's cost: its catalog entry's (none counts as Inexpensive),
    else the quality typed on the item."""
    definition = catalog.load_weapon_catalog_by_id().get(weapon.gear_id or "")
    if definition is not None:
        return definition.cost or "Inexpensive"
    return weapon.gear_quality


def primitive_weapon(character: Character, weapon: Possession) -> bool:
    """Primitive Equipment with a weapon that isn't Inexpensive: +1 to
    Burden (DE p. 141)."""
    if not catalog.has_virtue(character, "vf_primitive_equipment"):
        return False
    return weapon_cost(weapon) != "Inexpensive"


def primitive_weapons(character: Character) -> bool:
    """Primitive Equipment and any carried weapon that isn't Inexpensive
    (+1 Burden once, however many weapons) (DE p. 141)."""
    return any(
        primitive_weapon(character, item)
        for item in character.inventory
        if item.kind == "weapon" and item.carried
    )


def primitive_outfit(character: Character) -> bool:
    """Primitive Equipment and any worn armour, or piece of it, that isn't
    Inexpensive (-1 once, however many pieces) (DE p. 141)."""
    return any(
        primitive_armour(character, item)
        for item in armour_rules.worn(character.inventory)
    )


def primitive_burden(character: Character) -> int:
    """Extra Burden from Primitive Equipment: +1 for non-Inexpensive weapons
    and +1 for non-Inexpensive armour (DE p. 141)."""
    return int(primitive_weapons(character)) + int(primitive_outfit(character))


def character_burden(character: Character) -> int:
    """The character's Burden from carried Load plus Primitive Equipment's
    non-Inexpensive weapon/armour penalty (DE pp. 141, 403)."""
    played = bjornaer.as_played(character)
    return burden(carried_load(played.inventory)) + primitive_burden(played)


def effective_encumbrance_strength(
    character: Character, saga: Saga | None = None
) -> int:
    """Strength for Encumbrance: with Grogs in play, four-footed beasts
    multiply positive Strength by 1.5, rounded down (Grogs p. 48)."""
    played = bjornaer.as_played(character)
    if saga is not None and options.is_on(saga, options.FOUR_FOOTED_ENCUMBRANCE):
        return equipment.effective_strength(played)
    return played.characteristics.strength


def character_encumbrance(character: Character, saga: Saga | None = None) -> int:
    """The character's Encumbrance: Burden less Strength (with Grogs in
    play, four-footed beasts multiply Strength by 1.5, rounded down)
    (DE pp. 141, 403; Grogs p. 48)."""
    played = bjornaer.as_played(character)
    strength = effective_encumbrance_strength(played, saga)
    return max(0, character_burden(played) - max(strength, 0))


def _armour(character: Character) -> tuple[list[Line], int]:
    """The worn armour's Soak lines, Primitive Equipment's -1 among them,
    and what they add (none and 0 with no armour)."""
    lines = list(armour_rules.soak_lines(character.inventory))
    if not any(line.amount for line in lines):
        return [], 0
    total = armour_rules.protection(character.inventory)
    if primitive_outfit(character):
        lines.append(
            Line("Primitive Equipment (armour)", amount=-1, source="character")
        )
        total -= 1
    return lines, total


def armour_soak(character: Character) -> int:
    """What the armour worn adds to Soak: its Protection, less 1 for
    Primitive Equipment (0 with none). Damage armour doesn't stop leaves
    this out (Wizard's Icy Grip, DE p. 346)."""
    return _armour(bjornaer.as_played(character))[1]


def soak(character: Character) -> Breakdown:
    """Stamina + armour Protection + Soak Virtues + the typed adjustment,
    in the shape the character is in."""
    inner_soak = 0
    if bjornaer.in_inner(character):
        inner = bjornaer.inner_figures(character)
        if inner is not None:
            inner_soak = inner.soak_bonus
    character = bjornaer.as_played(character)
    lines = [Line("Stamina", amount=character.characteristics.stamina, source=SOURCE)]
    total = character.characteristics.stamina
    if character.animal is not None and character.animal.protection:
        lines.append(
            Line(
                "Natural Protection",
                amount=character.animal.protection,
                source=ANIMAL_SOURCE,
            )
        )
        total += character.animal.protection
    animal = character.heartbeast
    if character.shape == PLAYED_AS_HEARTBEAST and animal is not None:
        # The stat block prints Soak, which is Stamina + Protection (DE
        # p. 542), and fur or hide adds to Protection (DE p. 440). The book
        # gives no hide figure, so this reading takes what is left once the
        # animal's own Stamina and Soak Virtues are out, and never less
        # than no hide at all.
        printed = effects.collect([character_source(animal.virtues_flaws)], "soak")
        hide = animal.soak - animal.characteristics.stamina
        hide = max(0, hide - effects.amount_total(printed))
        if hide:
            lines.append(
                Line("Natural Protection", amount=hide, source=bjornaer.SOURCE)
            )
            total += hide
        if inner_soak:
            lines.append(Line("Anima", amount=inner_soak, source=bjornaer.INNER_SOURCE))
            total += inner_soak
    armour, worn = _armour(character)
    lines += armour
    total += worn
    for effect in effects.collect(sources(character), "soak"):
        amount = effect.amount or 0
        lines.append(Line(effect.name, amount=amount, source=effect.kind))
        total += amount
    office = OFFICE_RESISTANCE.get(character.background.church_rank, 0) // 5
    if divine_state.aura_withdrawn(character):
        office = 0
    if office:
        lines.append(
            Line(character.background.church_rank, amount=office, source=OFFICE_SOURCE)
        )
        total += office
    if form := divine_state.form_soak(character):
        lines.append(Line("Divine Form", amount=form, source=divine_state.SOURCE))
        total += form
    if character.wounds.soak:
        lines.append(Line("Adjustment", amount=character.wounds.soak))
        total += character.wounds.soak
    return Breakdown(total=round_down(total), lines=lines)


def terms(breakdown: Breakdown, *, skip_first_zero: bool = False) -> str:
    """A breakdown's terms in words: "Stamina +1, Tough +3"."""
    parts = []
    for i, line in enumerate(breakdown.lines):
        if line.amount is None:
            continue
        if skip_first_zero and i == 0 and not line.amount:
            continue
        parts.append(f"{line.label} {line.amount:+g}")
    return ", ".join(parts)


def form_bonus(character: Character, form: str) -> int:
    """A magus's Form Bonus: the Form's score / 5, rounded up (DE p. 206),
    the score counting Puissant Art (DE p. 105). It adds to Soak against
    harm of that Form and, for Vim, to avoiding Twilight."""
    score = effective_art(character, form)
    return max(0, round_up(score / 5))
