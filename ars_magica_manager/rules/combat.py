"""Combat totals, before the stress die:

    Initiative = Quickness + weapon Init - Encumbrance
    Attack     = Dexterity + Combat Ability + weapon Atk
    Defence    = Quickness + Combat Ability + weapon Dfn
    Damage     = Strength + weapon Dam (+ the Attack Advantage when it hits)

Wound and Fatigue penalties apply to every roll. Encumbrance doesn't reduce
Attack or Defence when it comes mostly from weapons and armour, so it only
comes off Initiative here. The Combat Ability is the one the weapon's
catalog entry names; a weapon typed in by hand has none.

A specialty in the Combat Ability that names the weapon adds 1 to Attack
and Defence (DE Chapter Five, Specialties); a Brawl one may use the book's
wordings ("kicking", "dodging", "punching"), and a Single Weapon one that
names a shield counts with any weapon fought with it (DE p. 171).
Virtues and Flaws add their combat_* modifiers, all or those for the
weapon's table or name (Lame, Missing Eye, Poor Eyesight, a natural
weapon's Qualities); Primitive Equipment takes 1 from Attack and Defence
with a weapon that isn't Inexpensive, and 1 from Initiative in armour
that isn't.

With a weapon and a shield, the two items' modifiers add together (DE p.
393): a weapon of Single Weapon (a lance too) is fought with the best
shield the character carries, and no other weapon is (DE p. 171); one
typed in by hand, whose Ability isn't known, keeps it. Against missiles
only a shield's Defence counts, with the Combat Ability (DE p. 395). A
lance is wielded from horseback; on foot it is a long spear (DE pp.
400-401).

How well an item is made adds to it (rules.equipment): +1 Attack for a
Superior weapon, +1 Defence for a Superior shield, an Excellent weapon's
bonus to both. A crossbow's Damage doesn't add Strength (Lords of Men p.
138). A weapon's minimum Strength is shown where the wielder's is lower
(DE p. 400 sets no penalty).

Mounted on a trained warhorse, a rider adds his Ride, at most +3, to
Attack and Defence, missile weapons included as the DE has it (Lords of
Men limits the Attack bonus to melee); a mounted charge adds his Combat
Ability to the Attack again, and the horse, not the rider, spends a
Fatigue level (Lords of Men).

A hand-held Greek Fire siphon (The Sundered Eagle p. 47) is a missile
weapon worked with Profession: Naffatun, the Ability its catalog entry
names. Its fire splashes round a shield: against it the shield's Defence
adds to the target's Soak instead (rules.fight).

No screen uses damage_dealt() yet: it is a rule for a screen still to come,
and only the tests call it.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from .. import catalog
from ..models import Character, Possession
from . import conditions, effects, equipment, roll_engine
from .breakdown import Breakdown, Line
from .derived import (
    carried_load,
    character_fatigue_penalty,
    character_wound_penalty,
    encumbrance,
    primitive_outfit,
)
from .roll_engine import RollContext
from .scores import ability_lines, effective_ability, sources

SOURCE = "Ars Magica Definitive Edition, Chapter 11: Obstacles, Combat, pp. 393-395"
CROSSBOW = "Crossbow"
LONG_SPEAR = "weapon_long_spear"


SPECIALTY_SOURCE = (
    "Ars Magica Definitive Edition, Chapter Five: Abilities, Specialties, p. 157; "
    "Single Weapon, p. 171"
)
VIRTUES_SOURCE = (
    "Ars Magica Definitive Edition, Chapter Four: Virtues and Flaws, pp. 59-154"
)
MOUNTED_SOURCE = (
    "Ars Magica Definitive Edition, Chapter Eleven: Obstacles, Mounted Combat, p. 397; "
    "Lords of Men, Chapter Nine: Optional Combat Rules, Mounted Combat, pp. 126-128; "
    "a lance from horseback a Single Weapon, on foot a Long Spear: Ars Magica "
    "Definitive Edition, Chapter Eleven: Equipment, pp. 400-401; Errata p. 65"
)
#: The most Ride adds to a mounted character's Attack and Defence.
MOUNTED_MAX = 3
#: A lance is wielded only from horseback; on foot it is a long spear.
LANCE = "weapon_lance"
PRIMITIVE = "vf_primitive_equipment"
#: The hand-held Greek Fire siphon, whose fire a shield doesn't stop.
GREEK_FIRE_SIPHON = "weapon_greek_fire_siphon"
GREEK_FIRE_SOURCE = (
    "The Sundered Eagle: The Theban Tribunal, Chapter Three, Greek Fire, p. 47"
)
INEXPENSIVE = "Inexpensive"
#: The Combat Ability fought with a weapon in one hand and possibly a
#: shield in the other (DE p. 171).
SINGLE_WEAPON = "Single Weapon"


@dataclass
class CombatTotals:
    ability: str | None
    initiative: Breakdown
    attack: Breakdown | None
    defence: Breakdown
    damage: Breakdown | None
    #: The shield fought with, if any.
    shield: Possession | None = None
    #: Defence against missiles: the weapon's own modifiers don't count, a
    #: carried shield's do (DE p. 395).
    missile_defence: Breakdown | None = None
    #: What a Single Weapon specialty naming the carried shield adds to
    #: missile_defence (0 or 1): it goes with the shield against Greek Fire.
    shield_specialty: int = 0


def carried_shield(character: Character) -> Possession | None:
    """The best shield the character carries: by its Defence, with the 1 a
    Single Weapon specialty naming it adds, and that one first on a tie."""
    specialty = _specialty(character, SINGLE_WEAPON)

    def rank(shield: Possession) -> tuple[int, bool]:
        named = bool(specialty) and specialty_names(specialty, shield)
        made = shield.weapon_defense + equipment.quality_bonus(shield)
        return made + named, named

    shields = [
        item
        for item in character.inventory
        if equipment.is_shield(item) and item.carried
    ]
    return max(shields, key=rank, default=None)


def takes_shield(weapon: Possession) -> bool:
    """Whether the weapon is fought with a shield: a weapon of Single
    Weapon that isn't a shield itself (DE p. 171). A great weapon, a bow,
    a crossbow, a thrown weapon and a Brawl weapon take none. A weapon
    typed in by hand has no known Ability, so it keeps the shield."""
    if equipment.is_shield(weapon):
        return False
    return weapon_ability(weapon) in (SINGLE_WEAPON, None)


def minimum_strength(weapon: Possession) -> int | None:
    """The weapon's minimum Strength (None: no minimum or not in the
    catalog)."""
    definition = catalog.load_weapon_catalog_by_id().get(weapon.gear_id or "")
    return definition.strength if definition is not None else None


def _on_foot(weapon: Possession) -> Possession:
    """A lance on foot is a long spear (DE pp. 400-401)."""
    if weapon.gear_id != LANCE:
        return weapon
    spear = catalog.load_weapon_catalog_by_id().get(LONG_SPEAR)
    if spear is None:
        return weapon
    return replace(
        weapon,
        gear_id=LONG_SPEAR,
        weapon_init=spear.init or 0,
        weapon_attack=spear.attack,
        weapon_defense=spear.defense or 0,
        weapon_damage=spear.damage,
    )


def row_label(weapon: Possession) -> str:
    """The weapon's name on its Combat totals row; the lance's row is the
    lance on foot, so it says so (DE p. 401; Errata p. 65)."""
    if _on_foot(weapon) is not weapon:
        return f"{weapon.name} (on foot, as Long Spear)"
    return weapon.name


def weapon_ability(weapon: Possession) -> str | None:
    """The Combat Ability the weapon's catalog entry names (None when it was
    typed in)."""
    if weapon.gear_id is None:
        return None
    definition = catalog.load_weapon_catalog_by_id().get(weapon.gear_id)
    return definition.ability if definition else None


def _table(weapon: Possession) -> str:
    """The weapon's table ("melee", "missile", "natural"; "melee" when
    typed in)."""
    definition = catalog.load_weapon_catalog_by_id().get(weapon.gear_id or "")
    return definition.table if definition else "melee"


def is_missile(weapon: Possession) -> bool:
    """Whether the weapon's catalog entry is on the Missile table."""
    return _table(weapon) == "missile"


def shield_defence(character: Character) -> int:
    """The Defence the carried shield adds, how well it is made
    included (0 for none)."""
    lines = _shield_lines(carried_shield(character)).get("defense", [])
    return int(sum(line.amount or 0 for line in lines))


def _names(weapon: Possession) -> set[str]:
    """What a target may call the weapon: its tables and its names."""
    table = _table(weapon)
    found = {table, weapon.name}
    if table == "natural":
        found.add("melee")
    definition = catalog.load_weapon_catalog_by_id().get(weapon.gear_id or "")
    if definition is not None:
        found.add(definition.name)
    return {name.strip().casefold() for name in found if name}


def _plain(name: str) -> str:
    return "".join(ch for ch in name.casefold() if ch.isalnum()).removesuffix("s")


#: The specialty words that name a Brawl weapon, the book's wordings
#: among them ("Brawl 3 (kicking)", DE p. 31). A weapon not here is named
#: by its own name.
_DODGING = frozenset({"dodge", "dodging"})
_SPECIALTY_WORDS: dict[str, frozenset[str]] = {
    "weapon_dodge": _DODGING,
    "natural_dodge": _DODGING,
    "weapon_kick": frozenset({"kick", "kicking"}),
    "weapon_fist": frozenset({"fist", "punch", "punching"}),
}


def specialty_names(specialty: str, item: Possession) -> bool:
    """Whether the specialty names the weapon or shield."""
    words = _SPECIALTY_WORDS.get(item.gear_id or "", frozenset())
    names = {
        _plain(name)
        for name in _names(item) | words
        if name not in ("melee", "missile", "natural")
    }
    return _plain(specialty) in names


def _specialty(character: Character, ability: str | None) -> str:
    """The specialty of the character's Ability ("" for none)."""
    found = next((a for a in character.abilities if a.name == ability), None)
    return (found.specialty or "") if found is not None else ""


def specialty_applies(
    character: Character,
    ability: str | None,
    weapon: Possession,
    shield: Possession | None,
) -> bool:
    """Whether the Combat Ability's specialty names the weapon, or, for
    Single Weapon, the shield fought with it: a shield specialty covers
    "that shield with any weapon" (DE p. 171)."""
    specialty = _specialty(character, ability)
    if not specialty:
        return False
    if specialty_names(specialty, weapon):
        return True
    return (
        ability == SINGLE_WEAPON
        and shield is not None
        and specialty_names(specialty, shield)
    )


def _cost(weapon: Possession) -> str:
    """The weapon's cost: its catalog entry's (none counts as Inexpensive),
    else the quality typed for it."""
    definition = catalog.load_weapon_catalog_by_id().get(weapon.gear_id or "")
    if definition is not None:
        return definition.cost or INEXPENSIVE  # a fist or a claw costs nothing
    return weapon.gear_quality


def virtue_lines(character: Character, weapon: Possession, kind: str) -> list[Line]:
    """The lines the character's Virtues and Flaws add to one combat total
    (`kind`: initiative, attack, defense or damage) with `weapon`."""
    names = _names(weapon)
    lines: list[Line] = []
    found = effects.collect(sources(character), f"combat_{kind}")
    for effect in found:
        if effect.target is not None and effect.target.strip().casefold() not in names:
            continue
        source = conditions.SOURCE if effect.kind == conditions.KIND else VIRTUES_SOURCE
        lines.append(Line(effect.name, amount=effect.amount or 0, source=source))
    if not any(vf.vf_id == PRIMITIVE for vf in character.virtues_flaws):
        return lines
    if kind in ("attack", "defense") and _cost(weapon) != INEXPENSIVE:
        lines.append(
            Line("Primitive Equipment (weapon)", amount=-1, source=VIRTUES_SOURCE)
        )
    if kind == "initiative" and primitive_outfit(character):
        lines.append(
            Line("Primitive Equipment (armour)", amount=-1, source=VIRTUES_SOURCE)
        )
    return lines


@dataclass(frozen=True)
class _Armed:
    """What a combat total is worked with: the weapon (a lance on foot
    already a long spear), the shield fought with it, and the shield
    carried, which counts against missiles."""

    weapon: Possession
    off: Possession | None
    carried: Possession | None

    @property
    def ability(self) -> str | None:
        return weapon_ability(self.weapon)


def _penalties(context: RollContext, _: _Armed) -> list[Line]:
    """Wound and Fatigue penalties, on every combat roll (DE p. 393)."""
    character = context.roller
    penalty = character_wound_penalty(character) + character_fatigue_penalty(character)
    return (
        [Line("Wounds and fatigue", amount=penalty, source=SOURCE)] if penalty else []
    )


def _virtues(kind: str) -> roll_engine.Source[_Armed]:
    def lines(context: RollContext, armed: _Armed) -> list[Line]:
        return virtue_lines(context.roller, armed.weapon, kind)

    return lines


def _made(weapon: Possession) -> list[Line]:
    made = equipment.quality_bonus(weapon)
    if not made:
        return []
    return [Line(f"{weapon.make} weapon", amount=made, source=equipment.QUALITY_SOURCE)]


def _initiative_lines(context: RollContext, armed: _Armed) -> list[Line]:
    """Quickness + weapon Init, the shield's, less Encumbrance."""
    c = context.roller.characteristics
    enc = encumbrance(carried_load(context.roller.inventory), c.strength)
    return [
        Line("Quickness", amount=c.quickness, source=SOURCE),
        Line("Weapon Init", amount=armed.weapon.weapon_init, source=SOURCE),
        *_shield_lines(armed.off).get("init", []),
        *([Line("Encumbrance", amount=-enc, source=SOURCE)] if enc else []),
    ]


def _attack_lines(context: RollContext, armed: _Armed) -> list[Line]:
    """Dexterity + the Combat Ability + weapon Atk, how well it is made
    and the shield's."""
    character, weapon = context.roller, armed.weapon
    return [
        Line("Dexterity", amount=character.characteristics.dexterity, source=SOURCE),
        *_skill_lines(character, armed.ability, weapon, armed.off),
        Line("Weapon Atk", amount=weapon.weapon_attack or 0, source=SOURCE),
        *_made(weapon),
        *_shield_lines(armed.off).get("attack", []),
    ]


def _defence_lines(context: RollContext, armed: _Armed) -> list[Line]:
    """Quickness + the Combat Ability + weapon Dfn and the shield's; an
    Excellent weapon's bonus is to Defence too, a Superior one's to
    Attack only."""
    character, weapon = context.roller, armed.weapon
    return [
        Line("Quickness", amount=character.characteristics.quickness, source=SOURCE),
        *_skill_lines(character, armed.ability, weapon, armed.off),
        Line("Weapon Dfn", amount=weapon.weapon_defense, source=SOURCE),
        *(_made(weapon) if weapon.make == equipment.EXCELLENT else []),
        *_shield_lines(armed.off).get("defense", []),
    ]


def _damage_lines(context: RollContext, armed: _Armed) -> list[Line]:
    """Strength + weapon Dam and the shield's; a crossbow's Damage is its
    own, with no Strength (Lords of Men p. 138)."""
    weapon = armed.weapon
    strength = context.roller.characteristics.strength
    return [
        *(
            []
            if armed.ability == CROSSBOW
            else [Line("Strength", amount=strength, source=SOURCE)]
        ),
        Line("Weapon Dam", amount=weapon.weapon_damage or 0, source=SOURCE),
        *_shield_lines(armed.off).get("damage", []),
    ]


def _missile_defence_lines(context: RollContext, armed: _Armed) -> list[Line]:
    """Quickness + the Combat Ability + the carried shield's Defence only,
    with a Single Weapon specialty that names it (DE p. 395)."""
    character = context.roller
    return [
        Line("Quickness", amount=character.characteristics.quickness, source=SOURCE),
        *_skill_lines(character, armed.ability, armed.weapon, armed.carried),
        *_shield_lines(armed.carried).get("defense", []),
    ]


INITIATIVE = roll_engine.RollKind[_Armed](
    "Combat Initiative",
    sources=(_initiative_lines, _virtues("initiative"), _penalties),
)
ATTACK = roll_engine.RollKind[_Armed](
    "Combat Attack", sources=(_attack_lines, _virtues("attack"), _penalties)
)
DEFENCE = roll_engine.RollKind[_Armed](
    "Combat Defence", sources=(_defence_lines, _virtues("defense"), _penalties)
)
#: Damage isn't rolled: no wound or Fatigue penalty takes from it.
DAMAGE = roll_engine.RollKind[_Armed](
    "Combat Damage", sources=(_damage_lines, _virtues("damage"))
)
MISSILE_DEFENCE = roll_engine.RollKind[_Armed](
    "Defence against missiles",
    sources=(_missile_defence_lines, _virtues("defense"), _penalties),
)


def combat_totals(
    character: Character,
    weapon: Possession,
    *,
    mounted_: bool = False,
    shield: Possession | None | bool = True,
) -> CombatTotals:
    """The totals with `weapon`, and the shield carried with it (`shield`:
    True for the best one carried, None or False for none, or the shield
    itself). On foot a lance counts as a long spear."""
    if not mounted_:
        weapon = _on_foot(weapon)
    carried = carried_shield(character)
    if shield is True:
        shield = carried if takes_shield(weapon) else None
    off: Possession | None = shield if isinstance(shield, Possession) else None
    armed = _Armed(weapon, off, carried)
    context = RollContext(roller=character)

    def run(kind: roll_engine.RollKind[_Armed]) -> Breakdown:
        return roll_engine.run(kind, context, armed)

    ability = armed.ability
    # A Single Weapon specialty that names the carried shield goes with it.
    by_shield = int(
        specialty_applies(character, ability, weapon, carried)
        and not specialty_applies(character, ability, weapon, None)
    )
    return CombatTotals(
        ability,
        run(INITIATIVE),
        None if weapon.weapon_attack is None else run(ATTACK),
        run(DEFENCE),
        None if weapon.weapon_damage is None else run(DAMAGE),
        off,
        run(MISSILE_DEFENCE),
        by_shield,
    )


def _skill_lines(
    character: Character,
    ability: str | None,
    weapon: Possession,
    shield: Possession | None,
) -> list[Line]:
    """The Combat Ability's line, each Condition on it on a line of its own
    (ADR 0002), and its specialty's when it names the weapon or the shield
    fought with it."""
    if not ability:
        return []
    lines = ability_lines(character, ability, SOURCE)
    if specialty_applies(character, ability, weapon, shield):
        lines.append(Line(f"{ability} specialty", amount=1, source=SPECIALTY_SOURCE))
    return lines


def _shield_lines(shield: Possession | None) -> dict[str, list[Line]]:
    """A shield's modifiers, to add to the weapon's (n/a counts as 0)."""
    if shield is None:
        return {}
    found: dict[str, list[Line]] = {}
    for key, value in (
        ("init", shield.weapon_init),
        ("attack", shield.weapon_attack),
        ("defense", shield.weapon_defense),
        ("damage", shield.weapon_damage),
    ):
        if value:
            found[key] = [Line(f"{shield.name} ({key})", amount=value, source=SOURCE)]
    made = equipment.quality_bonus(shield)
    if made:
        found.setdefault("defense", []).append(
            Line(f"{shield.make} shield", amount=made, source=equipment.QUALITY_SOURCE)
        )
    return found


def missile_defence(character: Character, weapon: Possession) -> Breakdown:
    """Defence against missiles: Quickness + the Combat Ability + the
    carried shield's Defence only (DE p. 395)."""
    totals = combat_totals(character, weapon)
    assert totals.missile_defence is not None
    return totals.missile_defence


@dataclass(frozen=True)
class Mounted:
    """A rider's totals on a trained warhorse: Ride (at most +3) added to
    Attack and Defence; charging adds the Combat Ability to Attack again
    (melee only), and the horse spends the Fatigue level. Initiative and
    Damage are the weapon's as fought from horseback (a lance as a Single
    Weapon, with the shield)."""

    ride: int
    initiative: int
    attack: int | None
    defence: int
    damage: int | None
    charge: int | None
    #: The shield fought with in the saddle; not part of the figures.
    shield: Possession | None = field(default=None, compare=False)


def mounted(character: Character, weapon: Possession) -> Mounted | None:
    """The weapon's totals on horseback (None for a character without
    Ride)."""
    ride = min(effective_ability(character, "Ride"), MOUNTED_MAX)
    if ride <= 0:
        return None
    totals = combat_totals(character, weapon, mounted_=True)
    # The Attack bonus is for melee only; a missile user gains the Defence
    # bonus alone (Lords of Men pp. 126-127, expanding DE p. 397).
    melee = _table(weapon) != "missile"
    attack = (
        None
        if totals.attack is None
        else int(totals.attack.total) + (ride if melee else 0)
    )
    ability = totals.ability
    charge = None
    if attack is not None and melee and ability:
        charge = attack + effective_ability(character, ability)
    return Mounted(
        ride=ride,
        initiative=int(totals.initiative.total),
        attack=attack,
        defence=int(totals.defence.total) + ride,
        damage=None if totals.damage is None else int(totals.damage.total),
        charge=charge,
        shield=totals.shield,
    )


def counted_text(totals: CombatTotals) -> str:
    """The specialty and the Virtues and Flaws in the totals, each with
    what it adds to which ("Poor Eyesight -3 Atk, -3 Dfn"); "" for none."""
    parts: dict[str, dict[str, float]] = {}
    for short, breakdown in (
        ("Init", totals.initiative),
        ("Atk", totals.attack),
        ("Dfn", totals.defence),
        ("Dam", totals.damage),
    ):
        for line in breakdown.lines if breakdown is not None else []:
            if line.source in (VIRTUES_SOURCE, SPECIALTY_SOURCE):
                found = parts.setdefault(line.label, {})
                found[short] = found.get(short, 0) + (line.amount or 0)
    return "; ".join(
        label + " " + ", ".join(f"{n:+g} {short}" for short, n in found.items())
        for label, found in parts.items()
    )


def hits(attack_total: int, defence_total: int) -> bool:
    """A hit needs the Attack Total to beat the Defence Total."""
    return attack_total > defence_total


def damage_dealt(damage_total: int, attack_total: int, defence_total: int) -> int:
    """The Damage Total of a hit: Damage plus the Attack Advantage."""
    return damage_total + (attack_total - defence_total)
