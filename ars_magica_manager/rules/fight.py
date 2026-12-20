"""Playing a fight blow by blow (DE Chapter Eleven, Combat, pp. 393-398).

- **Initiative** is rolled once for the whole fight (Init + stress die,
  p. 393) and stays the same every round; each party acts in order of
  decreasing Initiative, the tied re-rolling among themselves until the
  tie breaks, the re-roll ordering only them (p. 394).
- **A blow**: the attacker's Attack + stress die against the defender's
  Defence + stress die; a hit beats it, by the Attack Advantage. The
  Damage Total (Damage + the Advantage) less the defender's Soak is read
  on the Damage Table for his Size (p. 394). Against missiles only a
  shield's Defence counts, with the Combat Ability (p. 395). A Greek
  Fire siphon's fire splashes round a shield: its Defence comes off the
  target's Defence and adds to his Soak (The Sundered Eagle p. 47).
- **Groups** act as one, with the vanguard's figures; a trained group's
  other members add their Combat Abilities (at most 3 x the leader's
  Leadership) to its Attack or its Defence. A group's hit lands once for
  each member, spread as evenly as can be over the other group, the
  vanguard taking at least as many blows; the defending group's Soak is
  its vanguard's. When the vanguard or leader falls, the group splits into
  individuals (pp. 395-397).
- **Magic** (rules.magic_combat; DE pp. 214, 219-226; Houses of Hermes:
  Societates pp. 25-33): a spell's Casting Score counts its Mastery, and
  its Penetration the Penetration Mastery, an Arcane Connection and
  sympathetic connections; an indirect spell isn't resisted but is aimed
  like a missile; an invisible fighter can't be struck until located,
  strikes with surprise and is harder to hit. A Personal spell is aimed
  at its caster alone and isn't stopped by their own Magic Resistance
  (DE pp. 221, 303; Errata p. 26).
- **Options** (pp. 397-398): Exertion spends a Fatigue level (each member's,
  in a group) for the Combat Ability on the Attack; disengaging is a
  Defence Total against every attacker of the last round, +3 for each try
  after the first; a scuffle turns the wound into Fatigue (Scuffle
  Effects), -3 to Attack and no weapon Damage with a real weapon; a
  special effect (disarm, trip...) needs its Attack Advantage instead of
  doing damage.

A character's figures come from its sheet, wounds and Fatigue included,
and the wounds it takes are written onto the sheet; a creature's or a
typed fighter's are the Combatant's own.

Pattern: a side is a Composite of combatants and groups; Unit gives both
the same face, so the fight loop never asks which it has.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace

from .. import catalog, roll_record
from ..arts import FORMS, TECHNIQUES
from ..models import (
    CHARACTER_FIGHTER,
    CREATURE_FIGHTER,
    FATIGUE_LEVELS,
    Character,
    Combatant,
    Condition,
    Creature,
    Fight,
    FightEntry,
    FightGroup,
    FightSide,
    Grip,
    Possession,
    Saga,
    Session,
    Spell,
    SpellEffect,
    VirtueFlawInstance,
    Wounds,
)
from . import (
    bjornaer,
    body,
    casting,
    casting_virtues,
    combat,
    combat_groups,
    conditions,
    derived,
    dice,
    effects,
    fatigue,
    general_spells,
    group_morale,
    harm,
    magic_combat,
    magical_focus,
    options,
    penetration,
    realms,
    roll_engine,
    spell_effects,
    virtue_states,
)
from .apprentice_seasons import gifted
from .breakdown import Breakdown, Line
from .disputatio import GENTLE_GIFT
from .roll_engine import RollContext
from .scores import ability_words, effective_ability

SOURCE = (
    "Ars Magica Definitive Edition, Chapter Eleven: Obstacles, Combat, pp. 393-398;"
    " Chapter Twelve: Realms, the Realm Interaction Table, pp. 410-411;"
    " Chapter Seven: Hermetic Magic, casting and botches, pp. 213-215, 227;"
    " Chapter Four: Virtues and Flaws, Withstand Casting, p. 116"
)
MISSILE_ABILITIES = ("Bows", "Thrown Weapon", "Crossbow")
#: The actions a unit may take on its turn.
ATTACK, EXERTION, SCUFFLE, DISENGAGE, WAIT = (
    "Attack",
    "Attack with Exertion",
    "Scuffle",
    "Disengage",
    "Wait",
)
GRAPPLE, BREAK_FREE, SPLIT, CAST, DEVICE = (
    "Grapple",
    "Break free",
    "Split the group",
    "Cast a spell",
    "Use a device",
)
#: A charge: move and attack with the Combat Ability on the Attack, a
#: Fatigue level spent (the horse's, mounted), and a mounted charge's
#: shock may unhorse or knock down its target (Lords of Men pp. 123,
#: 126-127).
CHARGE = "Charge"
#: A warhorse's Size when the charge's form says none (a riding or war
#: horse's +2, the Bestiary's horse).
HORSE_SIZE = 2
#: The actions fought with bare hands, not a weapon.
BARE_ACTIONS = (SCUFFLE, GRAPPLE, BREAK_FREE)
#: With Lords of Men's Bruises option, the weapon blows that may be pulled
#: to bruise, for -3 to the Attack Total; a blunted weapon (a practice
#: sword, a tournament lance) always bruises, with no penalty (p. 132).
BRUISABLE = (ATTACK, EXERTION, CHARGE)
BRUISE_PENALTY = -3
#: What a hit leaves: a wound, a Scuffle's Fatigue, or a bruise.
WOUND, BRUISE = "wound", "bruise"
#: Searching a round for an invisible foe (HoH:S p. 32); offered only
#: while one is unlocated.
LOCATE = "Locate the unseen"
ACTIONS: tuple[str, ...] = (
    ATTACK,
    EXERTION,
    CHARGE,
    SCUFFLE,
    GRAPPLE,
    BREAK_FREE,
    *combat_groups.SPECIAL_EFFECTS,
    SPLIT,
    CAST,
    DEVICE,
    DISENGAGE,
    WAIT,
)
#: The value of Spontaneous magic among a magus's spells.
SPONTANEOUS = "spontaneous"
ART_PAIRS: tuple[str, ...] = tuple(f"{t} {f}" for t in TECHNIQUES for f in FORMS)
SCUFFLE_PENALTY = combat_groups.SCUFFLE_WEAPON_PENALTY
DOWN = "Out of the fight"


@dataclass
class Figures:
    """A fighter's totals before the die, penalties included."""

    init: int
    attack: int | None
    #: None: Defense n/a, no Defence roll at all (odds).
    defence: int | None
    damage: int | None
    soak: int
    size: int
    #: Defence against missiles (a shield's, not the weapon's).
    missile_defence: int | None
    ability: int
    leadership: int
    #: Damage with no weapon in it, for a scuffle.
    bare_damage: int
    missile: bool = False
    #: The Defence its carried shield adds (in missile_defence).
    shield_defence: int = 0
    #: The 1 a Single Weapon specialty naming that shield adds (in
    #: missile_defence; DE p. 171).
    shield_specialty: int = 0
    #: Its weapon is a Greek Fire siphon, whose fire splashes round shields.
    splashes: bool = False
    #: What its armour adds to `soak` (0 when typed: not known).
    armour: int = 0


FIST = "weapon_fist"


def bare_hands() -> Possession:
    """The book's Fist, for a character who carries no weapon (DE p. 400)."""
    fist = catalog.load_weapon_catalog_by_id()[FIST]
    return Possession(
        kind="weapon",
        name=fist.name,
        id=FIST,
        gear_id=FIST,
        weapon_init=fist.init,
        weapon_attack=fist.attack,
        weapon_defense=fist.defense,
        weapon_damage=fist.damage,
    )


def _weapon(character: Character, weapon_id: str) -> Possession:
    """The weapon the character fights with: the one chosen, else the
    first carried, else bare hands."""
    weapons = [i for i in character.inventory if i.kind == "weapon"]
    chosen = next((w for w in weapons if w.id == weapon_id), None)
    return chosen or (weapons[0] if weapons else bare_hands())


class Fighter:
    """A combatant as the fight sees it, whatever it was drawn from."""

    def __init__(self, saga: Saga, combatant: Combatant) -> None:
        self.saga, self.combatant = saga, combatant
        self.character = (
            saga.character(combatant.ref_id)
            if combatant.kind == CHARACTER_FIGHTER
            else None
        )

    @property
    def id(self) -> str:
        return self.combatant.id

    @property
    def played(self) -> Character | None:
        """The sheet as play reads it: in heartbeast shape, the animal's
        figures and natural weapons (DE p. 441). Wounds and Fatigue are
        still borne by `character`."""
        return None if self.character is None else bjornaer.as_played(self.character)

    @property
    def name(self) -> str:
        if self.character is not None:
            return self.character.name
        return self.combatant.name or "A fighter"

    def is_animal(self) -> bool:
        """A beast: an animal grog, or a creature with an animal mind."""
        if self.character is not None:
            return self.character.animal is not None
        if self.combatant.kind == CREATURE_FIGHTER:
            creature = self.saga.creature(self.combatant.ref_id)
            return creature is not None and creature.cunning
        return False

    def holder(self) -> Character | Creature | None:
        """The sheet or Bestiary entry it was drawn from (None when typed)."""
        if self.character is not None:
            return self.character
        if self.combatant.kind == CREATURE_FIGHTER:
            return self.saga.creature(self.combatant.ref_id)
        return None

    def signs(self) -> magic_combat.Clarity | None:
        """How clear the signs of its invisibility are (None: visible)."""
        return magic_combat.clarity(self.combatant.invisible)

    def hidden(self) -> bool:
        """Invisible with signs an observer can't simply see."""
        signs = self.signs()
        return signs is not None and not signs.seen

    def magical_blow(self, action: str) -> bool:
        """Whether its blow is kept out by Magic Resistance because it is
        invisible: its touch and the weapon it turned invisible with are
        both magical; only a non-magical weapon picked up after turning
        invisible gets through, never bare hands (HoH:S p. 32). Obvious
        signs alone don't change that."""
        if self.signs() is None:
            return False
        if not self.combatant.weapon_after_invisible or action in BARE_ACTIONS:
            return True
        c = self.played
        return c is not None and _weapon(c, self.combatant.weapon_id).gear_id == FIST

    def handling(self) -> int:
        """Its Animal Handling, which leads a group of tamed animals in
        place of Leadership (DE p. 385)."""
        if self.character is None:
            return 0
        return effective_ability(self.character, "Animal Handling")

    def figures(self, *, bare: bool = False) -> Figures:
        """Its figures with its weapon, or with bare hands (`bare`, for a
        grapple, which needs Brawl and free hands)."""
        c = self.played
        weapon = (
            (bare_hands() if bare else _weapon(c, self.combatant.weapon_id))
            if c is not None
            else None
        )
        if c is not None and weapon is not None:
            # On horseback a lance is a Single Weapon; on foot a long spear
            # (DE pp. 400-401; Lords of Men p. 126). Ride's bonus is not in
            # these totals: ride_bonus() adds it to each blow.
            totals = combat.combat_totals(
                c, weapon, mounted_=self.combatant.mounted, saga=self.saga
            )

            def whole(part: Breakdown | None) -> int | None:
                return None if part is None else int(part.total)

            # The Ability the totals were worked with (a lance on foot is
            # fought with Great Weapon).
            ability = totals.ability
            skill = effective_ability(c, ability) if ability else 0
            return Figures(
                init=int(totals.initiative.total),
                attack=whole(totals.attack),
                defence=int(totals.defence.total),
                damage=whole(totals.damage),
                soak=int(derived.soak(c).total),
                size=int(derived.size(c).total),
                missile_defence=int((totals.missile_defence or totals.defence).total),
                ability=skill,
                leadership=effective_ability(c, "Leadership"),
                bare_damage=c.characteristics.strength,
                missile=ability in MISSILE_ABILITIES or combat.is_missile(weapon),
                shield_defence=combat.shield_defence(c),
                shield_specialty=totals.shield_specialty,
                splashes=weapon.gear_id == combat.GREEK_FIRE_SIPHON,
                armour=derived.armour_soak(c),
            )
        typed = self.combatant

        def figure(label: str, written: int, applies_to: str, *, penalty: bool) -> int:
            inputs = FigureInputs(label, written, penalty, applies_to)
            if c is not None:
                sheet = RollContext[Character](roller=c, saga=self.saga)
                return int(roll_engine.run(SHEET_FIGURE, sheet, inputs).total)
            own = RollContext[Combatant](roller=typed, saga=self.saga)
            return int(roll_engine.run(FIGHTER_FIGURE, own, inputs).total)

        defence = (
            None
            if typed.defence is None
            else figure("Defence", typed.defence, "combat_defense", penalty=True)
        )
        return Figures(
            init=figure("Initiative", typed.init, "combat_initiative", penalty=True),
            attack=(
                None
                if typed.attack is None
                else figure("Attack", typed.attack, "combat_attack", penalty=True)
            ),
            defence=defence,
            damage=None
            if typed.damage is None
            else figure("Damage", typed.damage, "combat_damage", penalty=False),
            soak=figure("Soak", typed.soak, "soak", penalty=False),
            size=figure("Size", typed.size, "size", penalty=False),
            missile_defence=defence,
            ability=typed.ability,
            leadership=typed.leadership,
            bare_damage=typed.damage or 0,
        )

    @property
    def wounds(self) -> Wounds:
        """The sheet's wounds, or the combatant's own."""
        return (
            self.character.wounds
            if self.character is not None
            else self.combatant.wounds
        )

    def wound_penalty(self) -> int:
        """The fighter's Wound Penalty (Fatigue apart)."""
        c = self.played
        wounds = c.wounds if c is not None else self.combatant.wounds
        return derived.wound_penalty(
            wounds,
            c.virtues_flaws if c is not None else [],
            conditions=self.bearer().conditions,
        )

    def down(self) -> bool:
        """Out of the fight: dead, incapacitated, unconscious, or gone."""
        if self.combatant.out:
            return True
        level = (
            self.character.fatigue_level
            if self.character is not None
            else self.combatant.fatigue_level
        )
        return (
            self.wounds.dead
            or self.wounds.incapacitated
            or level == "unconscious"
            or (
                harm.knocked_out(self.wounds)
                and (
                    self.saga is None
                    or options.is_on(self.saga, options.BRUISES, self.character)
                )
            )
        )

    def wound(self, severity: harm.WoundResult) -> None:
        harm.take_wound(
            self.bearer(),
            severity,
            crushing=None,
            when=body.today(self.saga),
        )

    def bruise(self, severity: str) -> str:
        """A bruise of the Damage Table's `severity` ("dead": a Fatal
        Bruise); the bruise's own severity."""
        return harm.add_bruise(self.wounds, severity)

    def blunted(self) -> bool:
        """Whether it fights with a blunted weapon, which deals Bruises: a
        character's weapon item says, a typed fighter or creature its own
        tick."""
        c = self.played
        if c is not None:
            return _weapon(c, self.combatant.weapon_id).blunted
        return self.combatant.blunted_weapon

    def weapon_name(self) -> str:
        """What it fights with, as the inspector names it: a character's
        weapon item, else just "weapon"."""
        c = self.played
        if c is not None:
            return _weapon(c, self.combatant.weapon_id).name or "weapon"
        return "weapon"

    def bearer(self) -> Character | Combatant:
        """Who bears its wounds and Fatigue: the sheet, else the combatant."""
        return self.character if self.character is not None else self.combatant

    def tire(self, levels: int = 1) -> None:
        """Lose `levels` Fatigue levels (unconscious at the last)."""
        fatigue.tire(self.bearer(), levels)


@dataclass
class Unit:
    """Who acts on a turn: a group, or a combatant fighting alone."""

    id: str
    name: str
    side: int
    fighters: list[Fighter]
    group: FightGroup | None = None

    def standing(self) -> list[Fighter]:
        return [f for f in self.fighters if not f.down()]

    @property
    def vanguard(self) -> Fighter:
        return self.fighters[0]

    def down(self) -> bool:
        return not self.standing() or self.vanguard.down()

    def directed_by(self) -> list[Fighter]:
        """Who directs the unit, first first: a group's leader, then its
        vanguard, each while standing; a lone fighter, itself."""
        leader = self.group.leader if self.group is not None else ""
        led = [f for f in self.fighters if leader and f.combatant.id == leader]
        return [f for f in [*led, self.vanguard] if not f.down()]

    def bonus(self) -> int:
        """A trained group's bonus: the other members' Combat Abilities, at
        most three times its leader's Leadership, while the leader can
        coordinate them all."""
        group = self.group
        if group is None or not group.trained:
            return 0
        if not group_morale.state_of(group).trained_counts:
            # Disordered, it fights as an untrained group (LoM p. 134).
            return 0
        # Fighters who can't see one another can't fight as a trained
        # group (HoH:S p. 33).
        if any(f.signs() is not None for f in self.standing()):
            return 0
        leader = next((f for f in self.fighters if f.id == group.leader), None)
        if leader is None:
            return 0
        lead = leads_with(self.fighters, leader)
        if len(self.fighters) > lead:
            return 0
        others = sum(f.figures().ability for f in self.standing()[1:])
        return min(others, combat_groups.BONUS_PER_LEADERSHIP * lead)


def leads_with(fighters: Sequence[Fighter], leader: Fighter) -> int:
    """How many the leader can coordinate: his Leadership, or for a group
    of tamed animals his Animal Handling (DE p. 385)."""
    others = [f for f in fighters if f is not leader]
    if others and all(f.is_animal() for f in others):
        return leader.handling()
    return leader.figures().leadership


def units(saga: Saga, fight: Fight) -> dict[str, Unit]:
    """Every unit of the fight, by id: each group, then each combatant in
    none."""
    found: dict[str, Unit] = {}
    for index, side in enumerate(fight.sides):
        by_id = {c.id: c for c in side.combatants}
        grouped: set[str] = set()
        for group in side.groups:
            members = [Fighter(saga, by_id[m]) for m in group.members if m in by_id]
            if members:
                grouped.update(group.members)
                found[group.id] = Unit(
                    group.id, group.name or members[0].name, index, members, group
                )
        for combatant in side.combatants:
            if combatant.id not in grouped:
                fighter = Fighter(saga, combatant)
                found[combatant.id] = Unit(combatant.id, fighter.name, index, [fighter])
    return found


def side_name(fight: Fight, index: int) -> str:
    side = fight.sides[index] if index < len(fight.sides) else FightSide()
    return side.name or ("The first side", "The second side")[min(index, 1)]


# -- initiative --


#: Each Initiative roll: what entered dice ask it as, and its chronicle word.
_FIRST = ("Initiative", "Init")
_REROLL = ("Initiative re-roll", "re-roll")


def _initiative_total(
    saga: Saga,
    unit: Unit,
    rng: random.Random,
    roll: tuple[str, str],
    lines: list[str],
) -> int:
    """A unit's Initiative Total, its vanguard's Init + a stress die (DE
    p. 393), its chronicle line added to `lines`. A botch's total is never
    above 0, so a negative Init stays negative (p. 7; p. 393)."""
    asked, said = roll
    dice.rolling(rng, whose(unit.name, asked))
    die = dice.stress_die(
        rng, roll_engine.count_dice(BOTCH_DICE, None, None), saga=saga
    )
    init = unit.vanguard.figures().init
    total = dice.rolled_total(init, die.value, die.botched)
    lines.append(f"{unit.name}: {said} {total}{' (a botch)' if die.botched else ''}")
    return total


def _in_order(
    saga: Saga,
    rolled: dict[str, int],
    every: dict[str, Unit],
    rng: random.Random,
    lines: list[str],
    *,
    again: bool = False,
) -> list[str]:
    """The units of `rolled`, highest total first, each tie re-rolled among
    the tied only, a fresh Initiative Total that orders only them, again
    while they still tie (DE p. 394, "Initiative Ties"). `again`: `rolled`
    holds re-rolls, so a tie there is a tie again."""
    order: list[str] = []
    for total in sorted(set(rolled.values()), reverse=True):
        tied = [u for u in rolled if rolled[u] == total]
        if len(tied) == 1:
            order += tied
            continue
        names = ", ".join(every[u].name for u in tied)
        lines.append(f"Tied {'again ' if again else ''}at {total}: {names} re-roll.")
        rerolled: dict[str, int] = {}
        for u in tied:
            rerolled[u] = _initiative_total(saga, every[u], rng, _REROLL, lines)
        order += _in_order(saga, rerolled, every, rng, lines, again=True)
    return order


def roll_initiative(saga: Saga, fight: Fight, rng: random.Random) -> list[str]:
    """Roll every unit's Initiative (Init + stress die, a botch at most 0) and set
    the order, highest first, ties re-rolled among themselves. Returns
    the chronicle's lines."""
    every = units(saga, fight)
    rolled: dict[str, int] = {}
    lines: list[str] = []
    for unit in every.values():
        rolled[unit.id] = _initiative_total(saga, unit, rng, _FIRST, lines)
    fight.initiative = rolled
    fight.order = _in_order(saga, rolled, every, rng, lines)
    # An invisible fighter nobody has located goes first in the first
    # round (HoH:S p. 32); from the second the rolled order stands.
    surprising = [u for u in fight.order if every[u].vanguard.hidden()]
    if surprising:
        fight.order = surprising + [u for u in fight.order if u not in surprising]
        lines += [
            f"{every[u].name} is unseen: it acts first this round (HoH:S p. 32)."
            for u in surprising
        ]
    fight.round, fight.turn = 1, 0
    fight.attacked_by, fight.attacked_last = {}, {}
    return lines


# -- a blow --


@dataclass
class Blow:
    """What the actor does on its turn."""

    action: str = ATTACK
    target: str = ""
    #: Cast a Spell: the spell's id, or SPONTANEOUS with its Arts ("Creo
    #: Ignem"), level and whether it is fatiguing; Use a Device: the
    #: effect ("<device id>|<effect id>"). The damage either does, if any.
    spell: str = ""
    arts: str = ""
    level: int = 0
    fatiguing: bool = True
    #: Amid a battle, casting from outside the melee (LoM p. 109).
    standing_off: bool = False
    #: A charge's horse's Size, and whether the target's saddle is cantled
    #: (+3) or has no stirrups (-3) for resisting its shock (LoM p. 127).
    horse_size: int = HORSE_SIZE
    saddle: str = ""
    effect: str = ""
    damage: int | None = None
    #: Cast a Spell: the Arts chosen as casting requisites for what it is
    #: used on (DE p. 312).
    casting_requisites: tuple[str, ...] = ()
    #: An indirect spell or effect: not resisted, but aimed (DE p. 223);
    #: the size steps past a basic Individual it is aimed with.
    indirect: bool = False
    aim_steps: int = 0
    #: Cast a Spell: the Arcane Connection to the target (a key of
    #: penetration.ARCANE_CONNECTIONS, "" for none) and the sympathetic
    #: connections used with it (DE pp. 219-220; HoH:S p. 27).
    arcane: str = ""
    named: bool = False
    symbol: bool = False
    #: With the Bruises option, a weapon blow pulled to bruise, at -3 to
    #: Attack (Lords of Men p. 132).
    to_bruise: bool = False
    #: A Spontaneous spell the player says is within the caster's Magical
    #: Focus (DE p. 94). Not saved: a blow lives only while it is played.
    in_focus: bool = False


@dataclass
class Played:
    """One turn played: the chronicle's line and the working. `actor` and
    `target`: the units' ids ("" for none); `attack` and `defence`: the
    rolled totals of a blow struck (None when none was rolled), and `hit`
    whether the attack beat the defence. A spell that lands names its
    `victim` (the combatant's id) and either the effects `pending` the
    storyguide's confirmation or those `applied` (spell_effects)."""

    text: str
    lines: list[str] = field(default_factory=list)
    actor: str = ""
    target: str = ""
    attack: int | None = None
    defence: int | None = None
    hit: bool | None = None
    victim: str = ""
    pending: list[spell_effects.Harm] = field(default_factory=list)
    applied: list[spell_effects.Applied] = field(default_factory=list)
    #: A blow on one who cannot be harmed by mundane means (a Defense of
    #: n/a): its `pending` harm is the blow's (a wound, bruise or Fatigue).
    undefended: bool = False
    #: The zeros on a botched casting's botch dice, each a Warping Point for
    #: the caster (DE pp. 228, 390); none for an aim's botch (DE p. 223).
    #: Said here, not applied: the sheet's Warping is changed by the form.
    botch_zeros: int = 0


#: The storyguide's Confirm of a blow on a Defense n/a (Played.undefended).
UNDEFENDED = "Harm by Mundane Means"

#: What can't be done to a fighter whose Defense is n/a, as its refusal
#: says it: "The Air Elemental cannot be grappled."
_CANNOT = {
    GRAPPLE: "be grappled",
    SPLIT: "be split",
    "Disarm": "be disarmed",
    "Trip": "be tripped",
    "Grab worn item": "have a worn item grabbed",
    "Take the weapon your opponent is using": "have its weapon taken",
}


def unharmed(name: str) -> str:
    """The book's words for a Defense n/a, which the app says instead of
    the stat: our interpretation of the text is that such a creature
    cannot be harmed by mundane means (DE pp. 454-456, 466, 479)."""
    return f"{name} cannot be harmed by mundane means"


def whose(name: str, roll: str) -> str:
    """Whose roll it is, for a person entering its dice: "Sir Bero's
    Defence"; "Initiative for A knight of the Baron's" when the name is
    itself a possessive."""
    if name.endswith(("'s", "’s")):
        return f"{roll} for {name}"
    return f"{name}'s {roll}"


def _roll(
    rng: random.Random,
    saga: Saga,
    label: str,
    base: int,
    lines: list[str],
    botch_dice: int | None = None,
    who: str = "",
) -> tuple[int, bool]:
    """A stress roll on `base`, its chronicle line added to `lines`; its
    botch dice a combat roll's (BOTCH_DICE) unless given."""
    if botch_dice is None:
        botch_dice = roll_engine.count_dice(BOTCH_DICE, None, None)
    dice.rolling(rng, whose(who, label) if who else label)
    die = dice.stress_die(rng, botch_dice, saga=saga)
    if die.botched:
        lines.append(f"{label}: {base:+d} + a botch ({die.botches} on the botch dice)")
        # A botch adds nothing, so a negative base stays negative (DE p. 393).
        return min(0, base), True
    lines.append(f"{label}: {base:+d} + stress die {die.value} = {base + die.value}")
    return base + die.value, False


def default_target(saga: Saga, fight: Fight, actor: Unit) -> Unit | None:
    """Who the actor strikes when nobody is chosen: whoever attacked it
    last, else the first enemy still standing in the order."""
    every = units(saga, fight)
    grip = grip_on(fight, actor.id)
    if grip is not None and grip.by in every:
        return every[grip.by]

    def open_(found: Unit | None) -> bool:
        return (
            found is not None
            and found.side != actor.side
            and not found.down()
            and not defenders_of(saga, fight, found)
            and not unseen(fight, actor, found)
        )

    for unit_id in reversed(fight.attacked_by.get(actor.id, [])):
        if open_(found := every.get(unit_id)):
            return found
    for unit_id in [*fight.order, *every]:
        if open_(found := every.get(unit_id)):
            return found
    return next(
        (u for u in every.values() if u.side != actor.side and not u.down()), None
    )


def app_plays(unit: Unit) -> bool:
    """Whether Next Blow plays `unit`'s turn as Next Round would, asking
    nothing: none of its fighters is a character, only creatures and
    fighters typed in. A character's turn, a foe's too, the storyguide
    plays by hand."""
    return all(f.combatant.kind != CHARACTER_FIGHTER for f in unit.fighters)


def app_turn(saga: Saga, fight: Fight, unit: Unit) -> tuple[str, Unit | None]:
    """What `play` does with a turn nobody chose for (Next Round's, or one
    the app plays): its action, and whom at. One held breaks free."""
    held = grip_on(fight, unit.id) is not None
    return BREAK_FREE if held else ATTACK, default_target(saga, fight, unit)


def actor(saga: Saga, fight: Fight) -> Unit | None:
    """The unit whose turn it is, skipping any that are down."""
    every = units(saga, fight)
    while fight.turn < len(fight.order):
        found = every.get(fight.order[fight.turn])
        if found is not None and not found.down():
            return found
        fight.turn += 1
    return None


@dataclass
class Term:
    """One part of a total: its amount, and the chronicle's line for it
    ("" for the base figure, which the roll's own line shows)."""

    label: str
    amount: int
    line: str = ""


@dataclass
class Odds:
    """A blow worked out before the dice: the terms of its Attack,
    Defence, Damage (before the Advantage) and Soak, the Advantage it
    needs, and why it can't be struck at all ("" when it can). The
    inspector shows it; the blow rolls it."""

    attack: list[Term] = field(default_factory=list)
    defence: list[Term] = field(default_factory=list)
    damage: list[Term] = field(default_factory=list)
    soak: list[Term] = field(default_factory=list)
    #: The least Attack Advantage that does what the action wants: 1 to
    #: hit, a special effect's own, 0 to split a group.
    need: int = 1
    blocked: str = ""
    #: The target's Defense is n/a: it makes no Defence roll, the Attack
    #: beats a Defence of 0, and what a hit would do waits for the
    #: storyguide (our interpretation of the text, DE pp. 454-455, 466, 479).
    undefended: bool = False

    def total(self, part: str) -> int:
        terms: list[Term] = getattr(self, part)
        return sum(t.amount for t in terms)


#: Wooden weapons, whose blows a Herbam Form Bonus soaks; other weapons
#: are metal or stone (Terram), bare hands human (Corpus), and a
#: creature's teeth and claws an animal's (Animal) (DE pp. 208-209).
WOODEN_WEAPONS = frozenset(
    {"weapon_club", "weapon_cudgel", "weapon_staff", "weapon_bludgeon"}
)
UNARMED = frozenset({"weapon_fist", "weapon_kick", "natural_grapple"})


def harm_form(attacker: Fighter) -> str:
    """The Form whose Bonus soaks the attacker's blows."""
    if attacker.combatant.kind == CREATURE_FIGHTER:
        return "Animal"
    if attacker.character is None:
        return ""
    weapon = _weapon(attacker.character, attacker.combatant.weapon_id)
    gear = weapon.gear_id or ""
    if gear in UNARMED:
        return "Corpus"
    return "Herbam" if gear in WOODEN_WEAPONS else "Terram"


def range_penalty(fight: Fight) -> int:
    """A missile's penalty: -3 for each range increment past the first
    (DE p. 395)."""
    return -3 * max(0, fight.range - 1)


def defenders_of(saga: Saga, fight: Fight, unit: Unit) -> list[Fighter]:
    """The fighters still standing who defend one of `unit`'s. Allies
    can't defend one who is invisible (HoH:S p. 33)."""
    mine = {f.id for f in unit.fighters if not f.hidden()}
    return [
        f
        for u in units(saga, fight).values()
        for f in u.standing()
        if f.combatant.defends in mine
    ]


# -- fighting the invisible (HoH:S pp. 32-33) --


def engaged(fight: Fight, one: Unit, other: Unit) -> bool:
    """Whether the two are engaged in melee: one struck the other hand to
    hand this round or last. Melee range locates a foe by sound and touch
    (HoH:S p. 32)."""
    if fight.range > 0:
        return False
    for a, b in ((one, other), (other, one)):
        struck = fight.attacked_by.get(b.id, []) + fight.attacked_last.get(b.id, [])
        if a.id in struck and not a.vanguard.figures().missile:
            return True
    return False


def sees(fight: Fight, seer: Unit, unit: Unit) -> bool:
    """Whether `seer` knows where `unit`'s vanguard is: it is visible, its
    signs are obvious, `seer` located it, or the two are engaged in melee
    (HoH:S p. 32)."""
    if not unit.vanguard.hidden():
        return True
    return seer.id in fight.located.get(unit.vanguard.id, []) or engaged(
        fight, seer, unit
    )


def unseen(fight: Fight, seer: Unit, unit: Unit) -> bool:
    """`unit` is invisible and `seer` hasn't found it: it can't be engaged,
    shot or targeted (HoH:S p. 32)."""
    return not sees(fight, seer, unit)


def foes_seen(saga: Saga, fight: Fight, seer: Unit) -> list[Unit]:
    """The foes still standing that `seer` sees, in the fight's own order:
    what its turn may strike."""
    return [
        u
        for u in units(saga, fight).values()
        if u.side != seer.side and not u.down() and sees(fight, seer, u)
    ]


def _shielded(saga: Saga, fight: Fight, fighter: Fighter) -> bool:
    """Whether the fighter has Magic Resistance at all, which keeps out an
    invisible weapon (DE pp. 221, 223): a magus always does, anyone else
    when it is above 0."""
    c = fighter.character
    if c is not None and c.arts:
        return True
    return resistance_of(saga, fight, fighter, "Imaginem") > 0


def _invisible_block(
    saga: Saga, fight: Fight, who: Unit, target: Unit, action: str
) -> str:
    """Why invisibility stops the blow ("" when it doesn't): the target
    can't be found, or the attacker's invisible weapon or touch can't pass
    the target's Magic Resistance (DE p. 223; HoH:S p. 32)."""
    if unseen(fight, who, target):
        return (
            f"{who.name} doesn't know where the invisible {target.name} is: "
            "locate it first (HoH:S p. 32)."
        )
    if who.vanguard.magical_blow(action) and _shielded(saga, fight, target.vanguard):
        return (
            f"{who.name}'s invisible weapon or touch is kept out by "
            f"{target.name}'s Magic Resistance (DE p. 223; HoH:S p. 32): only a "
            "non-magical weapon picked up after turning invisible gets through."
        )
    return ""


@dataclass(frozen=True)
class Fray:
    """Where a blow is struck: the fight, in its saga. A blow's roll kinds
    run over it rather than a character's RollContext, as a typed fighter
    or a creature has no character."""

    saga: Saga
    fight: Fight


@dataclass(frozen=True)
class Swing:
    """One blow before the dice: who strikes whom with which action, both
    vanguards' figures (the attacker's bare-handed to grapple), and
    whether it is pulled to bruise."""

    who: Unit
    target: Unit
    action: str
    mine: Figures
    theirs: Figures
    to_bruise: bool = False

    @classmethod
    def of(
        cls, who: Unit, target: Unit, action: str, *, to_bruise: bool = False
    ) -> Swing:
        mine = who.vanguard.figures(bare=action == GRAPPLE)
        return cls(who, target, action, mine, target.vanguard.figures(), to_bruise)


_BLOW = "DE pp. 393-394"
_GROUPS = "DE pp. 395-397"
_MOUNTED = "DE p. 397"
_OPTIONS = "DE pp. 397-398"
_INVISIBLE = "HoH:S pp. 32-33"
_GREEK_FIRE = "The Sundered Eagle p. 47"
_RANGE = "DE p. 395"
_BRUISES = "Lords of Men p. 132"
_FORM_BONUS = "DE pp. 208-209"


def _group_bonus_to(unit: Unit, to: str) -> int:
    """A trained group's bonus when its leader puts it to `to` ("attack"
    or "defence"), else 0."""
    if unit.group is None or unit.group.bonus_to != to:
        return 0
    return unit.bonus()


def _invisible_defence(target: Unit, *, named: bool) -> list[Line]:
    """An invisible target's bonus to Defence, its note `named` for it."""
    signs = target.vanguard.signs()
    if signs is None:
        return []
    who = f"{target.name} invisible" if named else "Invisible"
    note = f"{who} ({signs.label}): +{signs.defence} to Defence"
    return [Line("Invisible", amount=signs.defence, source=_INVISIBLE, note=note)]


def _attack_base(_: Fray, swing: Swing) -> list[Line]:
    return [Line("Attack", amount=swing.mine.attack or 0, source=_BLOW)]


def _attack_group(_: Fray, swing: Swing) -> list[Line]:
    """A trained group's bonus, when it goes to Attack."""
    bonus = _group_bonus_to(swing.who, "attack")
    if not bonus:
        return []
    note = f"Group bonus +{bonus} to Attack"
    return [Line("Group bonus", amount=bonus, source=_GROUPS, note=note)]


def _attack_mounted(_: Fray, swing: Swing) -> list[Line]:
    ride = ride_bonus(swing.who.vanguard)
    if not ride:
        return []
    note = f"Mounted: +{ride} to Attack"
    return [Line("Mounted", amount=ride, source=_MOUNTED, note=note)]


def _attack_range(fray: Fray, swing: Swing) -> list[Line]:
    """A missile's range increments past the first (DE p. 395)."""
    penalty = range_penalty(fray.fight)
    if not swing.mine.missile or not penalty:
        return []
    note = f"{fray.fight.range} range increments: {penalty}"
    return [Line("Range", amount=penalty, source=_RANGE, note=note)]


def _attack_exerted(_: Fray, swing: Swing) -> list[Line]:
    """Exertion and a charge add the Combat Ability for a Fatigue level,
    a mounted charge the horse's."""
    action, ability = swing.action, swing.mine.ability
    if action not in (EXERTION, CHARGE):
        return []
    horse = action == CHARGE and ride_bonus(swing.who.vanguard)
    note = (
        f"{action}: +{ability} (a Fatigue level spent"
        + (", the horse's" if horse else "")
        + ")"
    )
    return [Line(action, amount=ability, source=_OPTIONS, note=note)]


def _attack_scuffling(_: Fray, swing: Swing) -> list[Line]:
    mine = swing.mine
    if swing.action != SCUFFLE or mine.damage == mine.bare_damage:
        return []
    note = f"Scuffling with a weapon: {SCUFFLE_PENALTY}"
    label = "Scuffling with a weapon"
    return [Line(label, amount=SCUFFLE_PENALTY, source=_OPTIONS, note=note)]


def _attack_pulled(fray: Fray, swing: Swing) -> list[Line]:
    """A blow pulled to bruise, under the Bruises option."""
    if not (
        swing.to_bruise
        and swing.action in BRUISABLE
        and offers_to_bruise(fray.saga, swing.who)
    ):
        return []
    note = f"To bruise: {BRUISE_PENALTY} ({_BRUISES})"
    return [Line("To bruise", amount=BRUISE_PENALTY, source=_BRUISES, note=note)]


def _attack_invisible(fray: Fray, swing: Swing) -> list[Line]:
    """The invisible attacker's melee bonus, and +3 for a surprise attack
    on a foe who hasn't located him."""
    signs = swing.who.vanguard.signs()
    if signs is None:
        return []
    lines: list[Line] = []
    if not swing.mine.missile:
        note = f"Invisible ({signs.label}): +{signs.attack} to a melee Attack"
        lines.append(
            Line("Invisible", amount=signs.attack, source=_INVISIBLE, note=note)
        )
    if unseen(fray.fight, swing.target, swing.who):
        surprise = magic_combat.SURPRISE_ATTACK
        note = f"A surprise attack on a foe who hasn't located it: +{surprise}"
        lines.append(Line("Surprise", amount=surprise, source=_INVISIBLE, note=note))
    return lines


def _defence_base(_: Fray, swing: Swing) -> list[Line]:
    base = _defence_against(swing.mine, swing.theirs)
    return [] if base is None else [Line("Defence", amount=base, source=_BLOW)]


def _defence_group(_: Fray, swing: Swing) -> list[Line]:
    bonus = _group_bonus_to(swing.target, "defence")
    if not bonus:
        return []
    note = f"{swing.target.name}'s group bonus +{bonus} to Defence"
    return [Line("Group bonus", amount=bonus, source=_GROUPS, note=note)]


def _defence_mounted(_: Fray, swing: Swing) -> list[Line]:
    ride = ride_bonus(swing.target.vanguard)
    if not ride:
        return []
    note = f"{swing.target.name} mounted: +{ride}"
    return [Line("Mounted", amount=ride, source=_MOUNTED, note=note)]


def _defence_invisible(_: Fray, swing: Swing) -> list[Line]:
    return _invisible_defence(swing.target, named=True)


def _splash(swing: Swing) -> int:
    """Greek Fire splashes round a shield: the shield's Defence (0 for
    none) comes off the target's Defence and adds to his Soak."""
    mine = swing.mine
    return swing.theirs.shield_defence if mine.splashes and mine.missile else 0


def _defence_splashed(_: Fray, swing: Swing) -> list[Line]:
    """A specialty naming the shield comes off with its Defence."""
    splash = _splash(swing)
    if not splash:
        return []
    lost = splash + swing.theirs.shield_specialty
    note = f"Greek Fire splashes round the shield: -{lost}"
    return [Line("Shield", amount=-lost, source=_GREEK_FIRE, note=note)]


def _damage_base(_: Fray, swing: Swing) -> list[Line]:
    """A scuffle and a grapple deal bare-handed damage."""
    mine = swing.mine
    bare = swing.action in (SCUFFLE, GRAPPLE)
    damage = mine.bare_damage if bare else mine.damage or 0
    return [Line("Damage", amount=damage, source=_BLOW)]


def _soak_base(_: Fray, swing: Swing) -> list[Line]:
    return [Line("Soak", amount=swing.theirs.soak, source=_BLOW)]


def _soak_splashed(_: Fray, swing: Swing) -> list[Line]:
    """The shield's Defence adds to Soak against Greek Fire; its
    specialty doesn't."""
    splash = _splash(swing)
    if not splash:
        return []
    note = f"The shield's Defence to Soak against Greek Fire: +{splash}"
    return [Line("Shield", amount=splash, source=_GREEK_FIRE, note=note)]


def _soak_form(_: Fray, swing: Swing) -> list[Line]:
    """A Form Bonus against the blow's Form (DE pp. 208-209)."""
    form = harm_form(swing.who.vanguard)
    shield = swing.target.vanguard.character
    bonus = derived.form_bonus(shield, form) if shield and form else 0
    if not bonus:
        return []
    note = f"{form} Form Bonus +{bonus}"
    return [Line(f"{form} Form Bonus", amount=bonus, source=_FORM_BONUS, note=note)]


ATTACK_ROLL = roll_engine.RollKind[Swing, Fray](
    "Fight Attack",
    sources=(
        _attack_base,
        _attack_group,
        _attack_mounted,
        _attack_range,
        _attack_exerted,
        _attack_scuffling,
        _attack_pulled,
        _attack_invisible,
    ),
)
#: Run only when the target has a Defence (not n/a): nothing adds to a
#: Defence roll it doesn't make.
DEFENCE_ROLL = roll_engine.RollKind[Swing, Fray](
    "Fight Defence",
    sources=(
        _defence_base,
        _defence_group,
        _defence_mounted,
        _defence_invisible,
        _defence_splashed,
    ),
)
#: Before the Attack Advantage, which the blow adds once it lands.
DAMAGE_ROLL = roll_engine.RollKind[Swing, Fray]("Fight Damage", sources=(_damage_base,))
SOAK_ROLL = roll_engine.RollKind[Swing, Fray](
    "Fight Soak", sources=(_soak_base, _soak_splashed, _soak_form)
)


def _terms[I, C](kind: roll_engine.RollKind[I, C], context: C, inputs: I) -> list[Term]:
    """The roll kind's Breakdown as the inspector's and the chronicle's
    terms, in its order: roll_engine.to_terms, with each line's note."""
    found = roll_engine.run(kind, context, inputs)
    return [
        Term(label, int(amount), line.note)
        for (label, amount), line in zip(
            roll_engine.to_terms(found), roll_engine.term_lines(found), strict=True
        )
    ]


def _blocked(
    saga: Saga, fight: Fight, who: Unit, target: Unit, action: str, mine: Figures
) -> str:
    """Why the blow can't be struck ("" if it can): a defender to strike
    first, out of reach, or an invisible foe not yet located."""
    guards = defenders_of(saga, fight, target)
    if guards and action not in (SPLIT, BREAK_FREE):
        names = ", ".join(f.name for f in guards)
        return f"{target.name} is defended by {names}: strike them first (DE p. 397)."
    if fight.range > 0 and not mine.missile:
        return f"{who.name} can't reach {target.name} at range."
    return _invisible_block(saga, fight, who, target, action)


def _defence_against(mine: Figures, theirs: Figures) -> int | None:
    """The target's Defence against this weapon (its missile Defence
    against a missile), None for a Defense n/a."""
    return theirs.missile_defence if mine.missile else theirs.defence


def _action_need(
    fight: Fight, chances: Odds, who: Unit, target: Unit, action: str
) -> None:
    """The special effects some actions need to succeed, and the blows that
    can't be struck (a group that can't be split, a foe already held)."""
    if action in combat_groups.SPECIAL_EFFECTS:
        chances.need = combat_groups.SPECIAL_EFFECTS[action]
    elif action == SPLIT:
        chances.need = 0
        if target.group is None or len(target.standing()) < 2:
            chances.blocked = f"{target.name} is no group to split."
    elif action == GRAPPLE:
        held = grip_on(fight, target.id)
        if held is not None and held.by != who.id:
            chances.blocked = f"{target.name} is already held."


def odds(
    saga: Saga,
    fight: Fight,
    who: Unit,
    target: Unit,
    action: str,
    *,
    to_bruise: bool = False,
) -> Odds:
    """`who`'s blow at `target` with `action`, before the dice; pulled
    `to_bruise` with the Bruises option, -3 to Attack (Lords of Men p.
    132). Each part's terms are its roll kind's Breakdown."""
    swing = Swing.of(who, target, action, to_bruise=to_bruise)
    if swing.mine.attack is None:
        return Odds(blocked=f"{who.name} has no attack and waits.")
    blocked = _blocked(saga, fight, who, target, action, swing.mine)
    if blocked:
        return Odds(blocked=blocked)
    fray = Fray(saga, fight)
    undefended = _defence_against(swing.mine, swing.theirs) is None
    chances = Odds(
        attack=_terms(ATTACK_ROLL, fray, swing),
        # No Defence roll, so nothing (invisibility included) adds to one.
        defence=[] if undefended else _terms(DEFENCE_ROLL, fray, swing),
        damage=_terms(DAMAGE_ROLL, fray, swing),
        soak=_terms(SOAK_ROLL, fray, swing),
        undefended=undefended,
    )
    _action_need(fight, chances, who, target, action)
    if chances.undefended and action in _CANNOT and not chances.blocked:
        chances.blocked = f"{target.name} cannot {_CANNOT[action]}."
    return chances


def unharmed_target(saga: Saga, fight: Fight, unit: Unit) -> Unit | None:
    """Whom `unit`'s turn, played as Next Round plays it, would strike
    with a blow only the storyguide can let harm (a Defense n/a), or None."""
    action, target = app_turn(saga, fight, unit)
    if action != ATTACK or target is None:
        return None
    chances = odds(saga, fight, unit, target, action)
    return target if chances.undefended and not chances.blocked else None


def _strike(
    saga: Saga,
    fight: Fight,
    who: Unit,
    target: Unit,
    action: str,
    rng: random.Random,
    blow: Blow | None = None,
) -> Played:
    if who.group is not None and group_morale.state_of(who.group).flees:
        return Played(
            f"{who.name} is routed: it tries to disengage and flee (LoM p. "
            "135); rally it first."
        )
    chances = odds(
        saga, fight, who, target, action, to_bruise=blow is not None and blow.to_bruise
    )
    if chances.blocked:
        return Played(chances.blocked)
    lines = [term.line for term in chances.attack + chances.defence if term.line]
    if action == EXERTION or (action == CHARGE and not who.vanguard.combatant.mounted):
        for f in who.standing():
            f.tire()
    hit_total, botched = _roll(
        rng,
        saga,
        "Attack",
        chances.total("attack"),
        lines,
        group_dice(who, lines),
        who.name,
    )
    if chances.undefended:
        guard, guard_botched = 0, False
        lines.append(
            f"{target.name} makes no Defence roll: it cannot be harmed by "
            "mundane means."
        )
    else:
        guard, guard_botched = _roll(
            rng,
            saga,
            "Defence",
            chances.total("defence"),
            lines,
            group_dice(target, lines),
            target.name,
        )
    played = _landed(
        saga,
        fight,
        (who, target, action),
        chances,
        (hit_total, botched, guard, guard_botched),
        lines,
        rng,
        blow,
    )
    played.attack = hit_total
    played.defence = None if chances.undefended else guard
    played.hit = not botched and (chances.undefended or hit_total > guard)
    return played


def _landed(
    saga: Saga,
    fight: Fight,
    struck: tuple[Unit, Unit, str],
    chances: Odds,
    rolled: tuple[int, bool, int, bool],
    lines: list[str],
    rng: random.Random,
    blow: Blow | None,
) -> Played:
    """What a blow does once its Attack and Defence are rolled: `struck`
    is who strikes whom with which action, `chances` its odds, `rolled`
    the Attack total and whether it botched, then the Defence's."""
    who, target, action = struck
    hit_total, botched, guard, guard_botched = rolled
    if guard_botched:
        lines.append(f"{target.name} botches the defence.")
    fight.attacked_by.setdefault(target.id, []).append(who.id)
    fight.disengage_tries.pop(who.id, None)
    if botched:
        return Played(
            f"{who.name} botches the attack on {target.name}: the storyguide says "
            "what goes wrong.",
            lines,
        )
    if action == SPLIT:
        return _split_by(saga, fight, who, target, hit_total - guard, lines)
    # A Defense n/a: any Attack that doesn't botch lands (our interpretation).
    if hit_total <= guard and not chances.undefended:
        return Played(f"{who.name} strikes at {target.name} and misses.", lines)
    advantage = hit_total - guard
    lines.append(f"Attack Advantage {advantage}")
    if action == GRAPPLE:
        return _take_hold(fight, who, target, advantage, lines)
    if action == BREAK_FREE:
        return _break_free(fight, who, target, advantage, lines)
    if action in combat_groups.SPECIAL_EFFECTS:
        need = combat_groups.SPECIAL_EFFECTS[action]
        done = advantage >= need
        return Played(
            f"{who.name} tries to {action.lower()} {target.name}: "
            + ("done." if done else f"fails (needs an Advantage of {need})."),
            lines,
        )
    damage = chances.total("damage") + advantage
    soak = chances.total("soak")
    lines += [term.line for term in chances.soak if term.line]
    excess = damage - soak
    lines.append(f"Damage {damage} against Soak {soak}: {max(0, excess)} through")
    if excess <= 0:
        return Played(f"{who.name} hits {target.name}, but the blow is soaked.", lines)
    victims = target.standing()
    exposed = _exposed(saga, fight, target) if guard_botched else []
    if exposed:
        lines.append(
            f"{target.name} botched defending: the blow reaches "
            + ", ".join(f.name for f in exposed)
            + " (DE p. 397)."
        )
        victims = exposed
    blows = group_morale.hits(who.group, len(who.standing()))
    if blows < len(who.standing()):
        lines.append(
            f"{who.name} is disordered: {blows} of its attacks hit (LoM p. 135)."
        )
    leaves = (
        BRUISE
        if bruises(saga, who, action, blow is not None and blow.to_bruise)
        else SCUFFLE
        if action == SCUFFLE
        else WOUND
    )
    if chances.undefended:
        return _undefended(
            saga,
            who,
            target,
            victims,
            blows=blows,
            excess=excess,
            leaves=leaves,
            lines=lines,
        )
    told = _land(victims, blows, excess, leaves)
    lines += told
    if action == CHARGE and who.vanguard.combatant.mounted:
        lines += shock_of_the_charge(saga, blow or Blow(CHARGE), target, damage, rng)
    fallen = [f.name for f in victims if f.down()]
    text = f"{who.name} hits {target.name}: " + "; ".join(told) + "."
    if fallen:
        text += " " + ", ".join(fallen) + (" falls." if len(fallen) == 1 else " fall.")
    lines += morale_due(saga, target)
    return Played(text, lines)


def _undefended(
    saga: Saga,
    who: Unit,
    target: Unit,
    victims: list[Fighter],
    *,
    blows: int,
    excess: int,
    leaves: str,
    lines: list[str],
) -> Played:
    """A hit on one who cannot be harmed by mundane means (a Defense of
    n/a): `blows` of `excess` through Soak, each leaving what `_land` would
    (`leaves`), spread over `victims` as any blow's. On each who cannot be
    harmed by mundane means it waits for the storyguide's Confirm and lands
    only if confirmed; a member whose own Defence is a number takes it at
    once. Our interpretation of the text: the DE never says what Defense
    n/a means (pp. 454-455, 466, 479)."""
    harms: list[spell_effects.Harm] = []
    told: list[str] = []
    spread = combat_groups.blows(blows, len(victims))
    for fighter, count in zip(victims, spread, strict=True):
        if fighter.figures().defence is not None:
            told += _land([fighter], count, excess, leaves)
            continue
        band = derived.wound_for(excess, fighter.figures().size)
        if band is not None:
            harms += _harms_of(band.lower(), leaves, fighter.id) * count
    lines += told
    if told:
        lines += morale_due(saga, target)
    if not harms:
        if told:
            return Played(
                f"{who.name} hits {target.name}: " + "; ".join(told) + ".", lines
            )
        return Played(f"{who.name} hits {target.name}, but leaves no wound.", lines)
    names = {f.id: f.name for f in victims}
    lines.append(
        "; ".join(f"{names[h.holder]} {h.text}" for h in harms)
        + spell_effects.FOR_CONFIRM
    )
    waiting = " and ".join(dict.fromkeys(names[h.holder] for h in harms))
    landed_now = ": " + "; ".join(told) if told else ""
    return Played(
        f"{who.name} hits {target.name}{landed_now}. {unharmed(waiting)}: no harm "
        "lands unless the storyguide confirms it.",
        lines,
        victim=target.vanguard.id,
        pending=harms,
        undefended=True,
    )


def _harms_of(severity: str, leaves: str, holder: str) -> list[spell_effects.Harm]:
    """What one hit of `severity` would leave on `holder`, as `_land` would
    leave it (`leaves`): a wound, a bruise, or the Scuffle Effects."""
    if leaves == BRUISE:
        one = [spell_effects.Harm(bruise=severity)]
    elif leaves == SCUFFLE:
        levels, wound = combat_groups.scuffle(severity)
        one = [spell_effects.Harm(fatigue=levels)]
        one += [spell_effects.Harm(wound=wound)] if wound else []
    else:
        one = [spell_effects.Harm(wound=severity)]
    return [replace(spell_effects.worded(h), holder=holder) for h in one]


def shock_of_the_charge(
    saga: Saga, blow: Blow, target: Unit, damage: int, rng: random.Random
) -> list[str]:
    """A mounted charge's shock on a target smaller than the horse: it
    stays upright on Dexterity + Ride + saddle (mounted) or Strength +
    Size + Combat Ability (on foot) + stress die against the Damage Total
    before Soak + the horse's Size; failing, it falls or is knocked down
    (Lords of Men p. 127)."""
    horse = blow.horse_size
    struck = target.vanguard
    figures = struck.figures()
    if figures.size >= horse or struck.down():
        return []
    mounted = struck.combatant.mounted
    played = struck.played
    if mounted:
        ride = struck.combatant.ride
        if played is not None:
            ride = effective_ability(played, "Ride")
        dexterity = played.characteristics.dexterity if played else 0
        base = dexterity + ride + {"cantled": 3, "no stirrups": -3}.get(blow.saddle, 0)
    else:
        strength = played.characteristics.strength if played else 0
        base = strength + figures.size + figures.ability
    dice.rolling(rng, whose(struck.name, "Shock of the charge"))
    die = dice.stress_die(
        rng, roll_engine.count_dice(BOTCH_DICE, None, None), saga=saga
    )
    total = dice.rolled_total(base, die.value, die.botched)
    against = damage + horse
    line = (
        f"Shock of the charge: {struck.name} {base} + stress die = {total} "
        f"against {against}"
    )
    if total >= against:
        return [line + ": stays upright."]
    if mounted:
        struck.combatant.mounted = False
        return [line + ": unhorsed, and lands prone (falling damage the gait's)."]
    return [line + ": knocked down, prone."]


def morale_due(saga: Saga, target: Unit) -> list[str]:
    """Under the Morale and Discipline option, the Morale check a blow has
    brought on the group struck: its leader or vanguard down, or every
    member at -3 or worse (Lords of Men p. 134)."""
    group = target.group
    if group is None or not options.is_on(saga, options.MORALE_DISCIPLINE):
        return []
    leader = next((f for f in target.fighters if f.id == group.leader), None)
    if target.vanguard.down() or (leader is not None and leader.down()):
        return [
            f"{target.name} must make a Morale check against "
            f"{group_morale.LEADER_DOWN_EASE}: its leader or vanguard is down "
            "(Discipline or Morale)."
        ]
    standing = target.standing()
    if standing and all(f.wound_penalty() <= -3 for f in standing):
        return [
            f"{target.name} must make a Morale check against "
            f"{group_morale.ALL_WOUNDED_EASE}: every member is at -3 or worse "
            "(Discipline or Morale)."
        ]
    return []


def _one_die(_context: roll_engine.RollContext | None, _: Unit | None) -> int:
    """A combat roll's own botch die."""
    return 1


def _invisible_members(
    _context: roll_engine.RollContext | None, unit: Unit | None
) -> int:
    """One more for each invisible member of a group (HoH:S p. 33); none
    for a lone fighter, or a roll no unit makes."""
    if unit is None or unit.group is None:
        return 0
    return magic_combat.group_botch_dice(
        sum(1 for f in unit.standing() if f.signs() is not None)
    )


#: A combat roll's botch dice, for the unit that rolls (None for one that
#: counts no group: Initiative, a charge's shock, disengaging, locating).
BOTCH_DICE = roll_engine.BotchKind[Unit | None](
    "Combat", sources=(_one_die, _invisible_members)
)


def group_dice(unit: Unit, lines: list[str] | None = None) -> int:
    """A unit's botch dice on its Attack and Defence (BOTCH_DICE), with a
    chronicle line for its invisible members' when `lines` is given."""
    extra = _invisible_members(None, unit)
    if extra and lines is not None:
        lines.append(
            f"{unit.name}: {extra} more botch dice for its invisible members "
            "(HoH:S p. 33)"
        )
    return roll_engine.count_dice(BOTCH_DICE, None, unit)


def _land(victims: list[Fighter], blows: int, excess: int, leaves: str) -> list[str]:
    """A hit landing once per attacker, spread over the defenders (the
    vanguard first): each a wound for the defender's Size (`leaves` WOUND),
    in a scuffle the Scuffle Effects' Fatigue (SCUFFLE), or with Lords of
    Men's option a bruise of the same severity (BRUISE; pp. 131-132)."""
    told: list[str] = []
    spread = combat_groups.blows(blows, len(victims))
    for fighter, count in zip(victims, spread, strict=True):
        for _ in range(count):
            if fighter.down():
                break
            band = derived.wound_for(excess, fighter.figures().size)
            if band is None:
                continue
            severity = band.lower()
            if leaves == BRUISE:
                bruise = fighter.bruise(severity)
                told.append(f"{fighter.name} takes {_a(bruise.title())} Bruise")
            elif leaves == SCUFFLE:
                levels, wound = combat_groups.scuffle(severity)
                fighter.tire(levels)
                if wound:
                    fighter.wound(harm.wound_result(wound))
                told.append(
                    f"{fighter.name} loses {levels} Fatigue level(s)"
                    + (f" and takes {_a(wound.title())} Wound" if wound else "")
                )
            else:
                fighter.wound(harm.SEVERITY_OF_BAND[band])
                told.append(f"{fighter.name} takes {_a(band)} Wound")
    return told


def bruises(saga: Saga, who: Unit, action: str, to_bruise: bool) -> bool:
    """Whether `who`'s hit with `action` leaves a bruise: with the Bruises
    option, a Scuffle always, and a weapon blow pulled to bruise or struck
    with a blunted weapon (Lords of Men pp. 131-132)."""
    if not harm.bruising(saga):
        return False
    if action == SCUFFLE:
        return True
    if action not in BRUISABLE:
        return False
    return who.vanguard.blunted() or (to_bruise and _strikes_in_melee(who))


def offers_to_bruise(saga: Saga, who: Unit | None) -> bool:
    """Whether a turn offers "To bruise": the option on, the weapon not
    blunted (a blunted one bruises anyway, with no -3), and not a missile
    weapon: pulling a blow is striking "with the flat of the blade or the
    butt of the spear" (Lords of Men p. 132)."""
    return (
        who is not None
        and harm.bruising(saga)
        and not who.vanguard.blunted()
        and _strikes_in_melee(who)
    )


def offers_focus(who: Unit | None) -> bool:
    """Whether a turn offers "Within my Focus" on a Spontaneous spell: the
    unit's magus has a Magical Focus (DE p. 94)."""
    magus = who.vanguard.character if who is not None else None
    return magus is not None and casting_virtues.has_focus(magus)


def _strikes_in_melee(who: Unit) -> bool:
    """Whether `who` fights with a melee weapon, not a missile one."""
    return not who.vanguard.figures().missile


def _a(word: str) -> str:
    """The word with its article: "an Incapacitating", "a Heavy"."""
    return f"{'an' if word[:1].lower() in 'aeiou' else 'a'} {word}"


def _disengage(saga: Saga, fight: Fight, who: Unit, rng: random.Random) -> Played:
    every = units(saga, fight)
    foes = [
        every[u]
        for u in dict.fromkeys(
            fight.attacked_last.get(who.id, []) + fight.attacked_by.get(who.id, [])
        )
        if u in every and not every[u].down()
    ]
    tries = fight.disengage_tries.get(who.id, 0) + 1
    fight.disengage_tries[who.id] = tries
    lines: list[str] = []
    if not foes:
        escaped = True
        lines.append("Nobody attacked it since its last turn: it leaves freely.")
    else:
        extra = combat_groups.disengage_bonus(tries)
        guard, botched = _roll(
            rng,
            saga,
            "Defence",
            # Its own Disengage counts a Defense n/a as 0 (struck, it makes
            # no Defence roll at all).
            (who.vanguard.figures().defence or 0) + extra,
            lines,
            who=who.name,
        )
        escaped = not botched
        for foe in foes:
            figures = foe.vanguard.figures()
            hit, _ = _roll(
                rng, saga, f"{foe.name}'s Attack", figures.attack or 0, lines
            )
            escaped = escaped and guard > hit
    if escaped:
        for f in who.fighters:
            f.combatant.out = f.combatant.out or "Disengaged"
        return Played(f"{who.name} disengages and leaves the fight.", lines)
    return Played(f"{who.name} tries to disengage, but is held.", lines)


def _split(saga: Saga, fight: Fight) -> list[str]:
    """Split every group whose vanguard or leader is down into
    individuals, each taking the group's place in the order."""
    told: list[str] = []
    for side in fight.sides:
        by_id = {c.id: c for c in side.combatants}
        for group in list(side.groups):
            members = [Fighter(saga, by_id[m]) for m in group.members if m in by_id]
            if not members:
                side.groups.remove(group)
                continue
            leader_down = bool(group.leader) and any(
                f.id == group.leader and f.down() for f in members
            )
            if not (members[0].down() or leader_down):
                continue
            side.groups.remove(group)
            standing = [f.id for f in members if not f.down()]
            if group.id in fight.order:
                at = fight.order.index(group.id)
                fight.order[at : at + 1] = standing
                for member in standing:
                    fight.initiative[member] = fight.initiative.get(group.id, 0)
                if at < fight.turn:
                    fight.turn += len(standing) - 1
            if standing:
                told.append(f"{group.name or 'The group'} splits up.")
    return told


def winner(saga: Saga, fight: Fight) -> int | None:
    """The side left standing when the other has nobody, else None."""
    every = units(saga, fight).values()
    standing = {u.side for u in every if not u.down()}
    if len(standing) == 1 and len(fight.sides) > 1:
        return standing.pop()
    return None


def begin(saga: Saga, fight: Fight, rng: random.Random) -> FightEntry | None:
    """Roll Initiative, if the fight hasn't begun: its log entry, or None."""
    if fight.round != 0:
        return None
    begun = roll_initiative(saga, fight, rng)
    entry = FightEntry(1, "Initiative is rolled.", begun)
    fight.log.append(entry)
    return entry


def play(saga: Saga, fight: Fight, blow: Blow, rng: random.Random) -> Played:
    """Play the turn of the unit acting now, then move on (a new round
    after the last). Rolls Initiative first if the fight hasn't begun."""
    begin(saga, fight, rng)
    who = actor(saga, fight)
    if who is None:
        _next_round(saga, fight)
        who = actor(saga, fight)
    if who is None:
        return Played("Nobody is left to act.")
    action = blow.action
    grip = grip_on(fight, who.id)
    if grip is not None and action not in (BREAK_FREE, CAST, DEVICE, WAIT):
        action = BREAK_FREE
    if action == WAIT:
        played = Played(f"{who.name} waits.")
    elif action == LOCATE:
        played = _locate(saga, fight, who, blow.target, rng)
    elif action == DISENGAGE:
        played = _disengage(saga, fight, who, rng)
    elif action == BREAK_FREE and grip is None:
        played = Played(f"{who.name} is held by nobody.")
    else:
        every = units(saga, fight)
        target = every.get(blow.target) if blow.target else None
        if action == BREAK_FREE and grip is not None:
            target = every.get(grip.by)
        if aims_at_caster(saga, blow) and blow.target in ("", who.id):
            target = who
        elif target is None or target.down() or target.side == who.side:
            target = default_target(saga, fight, who)
        if target is None:
            played = Played(f"{who.name} finds nobody to strike.")
        elif action in (CAST, DEVICE):
            played = _magic(saga, fight, who, target, action, blow, rng)
        else:
            played = _strike(saga, fight, who, target, action, rng, blow)
        if target is not None:
            played.target = target.id
    played.actor = who.id
    played.lines += _knocked_out(saga, fight)
    played.lines += _split(saga, fight)
    played.lines += _loosen(saga, fight)
    fight.log.append(FightEntry(fight.round, played.text, played.lines))
    fight.turn += 1
    if not _decided(saga, fight) and actor(saga, fight) is None:
        _next_round(saga, fight)
    return played


def landed(saga: Saga, fight: Fight, text: str) -> list[str]:
    """After a spell's effects the storyguide confirmed land (`text`):
    groups split and loosen as after any turn, the log keeps it, and the
    fight ends if a side is left alone. The working's lines."""
    lines = [*_knocked_out(saga, fight), *_split(saga, fight), *_loosen(saga, fight)]
    if fight.over:
        # Confirmed after the fight ended: a Diameter Condition is spent.
        lines += conditions.lapse(saga, fight, every=True)
    fight.log.append(FightEntry(fight.round, text, lines))
    if not fight.over:
        _decided(saga, fight)
    return lines


def _knocked_out(saga: Saga, fight: Fight) -> list[str]:
    """After a turn: the Ríastradh of each fighter it left Unconscious
    ends (virtue_states.unconscious), however the Fatigue was lost."""
    return [
        line
        for unit in units(saga, fight).values()
        for fighter in unit.fighters
        for line in virtue_states.end_at_unconscious(
            fighter.bearer(), knocked_out=harm.knocked_out(fighter.wounds)
        )
    ]


def fighter_of(saga: Saga, fight: Fight, combatant_id: str) -> Fighter | None:
    """Combatant `combatant_id` of `fight` as it fights, or None."""
    return next(
        (
            Fighter(saga, c)
            for side in fight.sides
            for c in side.combatants
            if c.id == combatant_id
        ),
        None,
    )


def _decided(saga: Saga, fight: Fight) -> bool:
    """End the fight if one side is left standing: whether it is over."""
    side = winner(saga, fight)
    if side is None:
        return False
    # A side's name is typed and has no number, so no verb agrees with it.
    fight.over = f"The fight goes to {side_name(fight, side)}."
    fight.log.append(FightEntry(fight.round, fight.over))
    ended = conditions.lapse(saga, fight, every=True)
    if ended:
        fight.log.append(FightEntry(fight.round, " ".join(ended), []))
    return True


def _next_round(saga: Saga, fight: Fight) -> None:
    fight.round += 1
    fight.turn = 0
    ended = conditions.lapse(saga, fight)
    if ended:
        fight.log.append(FightEntry(fight.round, " ".join(ended), []))
    if fight.round == 2 and any(
        c.invisible for side in fight.sides for c in side.combatants
    ):
        # The unseen went first in the first round only (HoH:S p. 32).
        fight.order.sort(key=lambda u: -fight.initiative.get(u, 0))
    fight.attacked_last, fight.attacked_by = fight.attacked_by, {}
    fight.splits = {}


def play_round(
    saga: Saga,
    fight: Fight,
    rng: random.Random,
    *,
    each: Callable[[], random.Random] | None = None,
    stop: Callable[[Unit], bool] | None = None,
) -> list[Played]:
    """Play the turns left in this round, each striking its default
    target (a new fight's first round from its start). With `each`, every
    turn takes the source `each` gives (one recording that turn's dice).
    With `stop`, Initiative is rolled first and the round stops before the
    first turn of a unit `stop` holds back."""
    played: list[Played] = []
    if stop is not None:
        begin(saga, fight, rng)
    start = fight.round or 1
    for _ in range(4 * max(1, len(units(saga, fight)))):
        if fight.over or (fight.round > start):
            break
        if stop is not None and (who := actor(saga, fight)) is not None and stop(who):
            break
        played.append(play(saga, fight, Blow(), each() if each else rng))
    return played


def restart(saga: Saga, fight: Fight) -> None:
    """Back to before Initiative: the order, round and chronicle cleared,
    and the Diameter Conditions the fight left ended. Wounds taken stay
    where they were written."""
    conditions.lapse(saga, fight, every=True)
    fight.round, fight.turn, fight.order, fight.initiative = 0, 0, [], {}
    fight.attacked_by, fight.attacked_last, fight.disengage_tries = {}, {}, {}
    fight.log, fight.over, fight.recorded = [], "", False
    fight.grips, fight.splits, fight.located = [], {}, {}
    for side in fight.sides:
        for combatant in side.combatants:
            combatant.out = ""


# -- spells and devices --


def spells_of(saga: Saga, character: Character | None) -> list[tuple[str, str]]:
    """The spells a character knows, as Cast a Spell offers them: (name
    and level, spell id)."""
    if character is None:
        return []
    found: list[tuple[str, str]] = []
    for known in character.spells_known:
        spell = catalog.find_spell(saga, known.spell_id)
        if spell is None:
            continue
        if general_spells.at_no_level(spell):
            label = f"{spell.name} ({general_spells.LEVEL_NOT_SET})"
        elif spell.name.endswith(f"({spell.level})"):
            label = spell.name  # a General spell's version, named with it
        else:
            label = f"{spell.name} ({spell.level})"
        found.append((label, spell.id))
    return found


def _personal(saga: Saga, spell_id: str) -> bool:
    """Whether the spell `spell_id` is of Personal Range."""
    spell = catalog.find_spell(saga, spell_id) if spell_id else None
    return spell is not None and spell.range == penetration.PERSONAL


def personal_spells(saga: Saga, character: Character | None) -> list[str]:
    """The ids of the Personal spells a character knows: what Cast a Spell
    aims at its caster (DE p. 303)."""
    return [i for _label, i in spells_of(saga, character) if _personal(saga, i)]


def aims_at_caster(saga: Saga, blow: Blow) -> bool:
    """Whether `blow` casts a Personal spell, which affects only its
    caster (DE p. 303): the one blow a unit may aim at itself."""
    return blow.action == CAST and _personal(saga, blow.spell)


def spell_damages(saga: Saga, character: Character | None) -> dict[str, int]:
    """The +X of each spell a character knows that does damage, by its id:
    what Cast a Spell fills in as its Damage (DE p. 394)."""
    found: dict[str, int] = {}
    for _label, spell_id in spells_of(saga, character):
        spell = catalog.find_spell(saga, spell_id)
        own = (
            next(
                (e for e in spell.effects if e.kind == spell_effects.DAMAGE),
                None,
            )
            if spell is not None
            else None
        )
        if own is not None:
            found[spell_id] = own.amount
    return found


def device_effects(saga: Saga, character: Character | None) -> list[tuple[str, str]]:
    """The effects of the devices a character holds, as Use a Device
    offers them: (device: effect, "<device id>|<effect id>")."""
    if character is None:
        return []
    return [
        (f"{d.name}: {e.name or 'effect'}", f"{d.id}|{e.id}")
        for d in saga.enchanted_devices
        if d.holder_kind == "character" and d.holder_id == character.id
        for e in d.effects
        if e.known
    ]


# -- what a unit may do --


def grip_on(fight: Fight, unit_id: str) -> Grip | None:
    """The grapple holding `unit_id`, if one does."""
    return next((g for g in fight.grips if g.held == unit_id), None)


def grips_by(fight: Fight, unit_id: str) -> list[Grip]:
    """The grapples `unit_id` holds."""
    return [g for g in fight.grips if g.by == unit_id]


def actions_for(saga: Saga, fight: Fight, who: Unit | None) -> tuple[str, ...]:
    """The actions open to `who` on its turn. One held in a grapple may
    only try to break free, or do what needs no moving about (DE p. 398);
    at range, only missiles strike (p. 395); a spell or a device is one
    fighter's, not a group's; splitting needs an enemy group and a second
    unit on one's own side to press it (p. 398)."""
    if who is None:
        return ACTIONS
    alone = who.group is None
    character = who.vanguard.character
    magic = tuple(
        a
        for a, open_ in (
            (CAST, alone and character is not None and bool(character.arts)),
            (DEVICE, alone and bool(device_effects(saga, character))),
        )
        if open_
    )
    every = units(saga, fight)
    search = (
        (LOCATE,)
        if any(
            u.side != who.side and not u.down() and unseen(fight, who, u)
            for u in every.values()
        )
        else ()
    )
    if grip_on(fight, who.id) is not None:
        return (BREAK_FREE, *magic, WAIT)
    if fight.range > 0 and not who.vanguard.figures().missile:
        return (*magic, *search, DISENGAGE, WAIT)
    allies = [u for u in every.values() if u.side == who.side and not u.down()]
    enemy_groups = [
        u
        for u in every.values()
        if u.side != who.side and u.group is not None and len(u.standing()) > 1
    ]
    blows = tuple(
        a
        for a in ACTIONS
        if a not in (BREAK_FREE, CAST, DEVICE, DISENGAGE, WAIT)
        and (a != GRAPPLE or alone)
        and (a != SPLIT or (bool(enemy_groups) and len(allies) > 1))
    )
    return (*blows, *magic, *search, DISENGAGE, WAIT)


def _locate(
    saga: Saga, fight: Fight, who: Unit, target_id: str, rng: random.Random
) -> Played:
    """A round's search for an invisible foe: Perception + Awareness +
    stress die against his Dexterity + Stealth - Encumbrance + Stealth
    bonus + stress die; beating it locates him (HoH:S p. 32)."""
    every = units(saga, fight)
    hidden = [
        u
        for u in every.values()
        if u.side != who.side and not u.down() and unseen(fight, who, u)
    ]
    target = next((u for u in hidden if u.id == target_id), None) or next(
        iter(hidden), None
    )
    if target is None:
        return Played(f"{who.name} looks about, but nobody is hidden from it.")
    signs = target.vanguard.signs()
    assert signs is not None  # unseen() holds only for the invisible
    lines: list[str] = []
    if signs.unseeable:
        lines.append(f"{target.name} leaves no signs: found by sound alone.")
    seek = magic_combat.locate_base(who.vanguard.holder())
    hide = magic_combat.hide_base(target.vanguard.holder(), signs, saga)
    found, botched = _roll(
        rng, saga, "Perception + Awareness", int(seek.total), lines, who=who.name
    )
    cover, _ = _roll(
        rng, saga, "Dexterity + Stealth", int(hide.total), lines, who=target.name
    )
    if botched or found <= cover:
        return Played(
            f"{who.name} searches for {target.name}, but can't find it.", lines
        )
    fight.located.setdefault(target.vanguard.id, []).append(who.id)
    return Played(
        f"{who.name} locates the invisible {target.name}: it may now be struck.",
        lines,
    )


#: The most Ride adds to a mounted fighter's Attack and Defence (DE p. 397).
MOST_RIDE = 3


def ride_bonus(fighter: Fighter) -> int:
    """What riding adds to Attack and Defence: Ride, at most +3; none on
    foot (DE p. 397)."""
    if not fighter.combatant.mounted:
        return 0
    c = fighter.played
    ride = effective_ability(c, "Ride") if c is not None else fighter.combatant.ride
    return max(0, min(MOST_RIDE, ride))


def tags(saga: Saga, fight: Fight, unit: Unit) -> list[str]:
    """What a unit's card says besides its figures: riding, whom it
    defends, and the grapples it is in."""
    every = units(saga, fight)
    named = {f.id: f.name for u in every.values() for f in u.fighters}
    named.update({u.id: u.name for u in every.values()})
    found: list[str] = []
    for f in unit.fighters:
        if f.combatant.mounted:
            found.append(f"Mounted, Ride {ride_bonus(f):+d}")
        if f.combatant.defends:
            found.append(f"Defends {named.get(f.combatant.defends, '(gone)')}")
        signs = f.signs()
        if signs is not None:
            found.append(f"Invisible ({signs.label})")
            seers = [named.get(u, "(gone)") for u in fight.located.get(f.id, [])]
            if seers:
                found.append("Located by " + ", ".join(seers))
    grip = grip_on(fight, unit.id)
    if grip is not None:
        found.append(f"Held by {named.get(grip.by, '(gone)')} (grip {grip.strength})")
    for g in grips_by(fight, unit.id):
        found.append(f"Holding {named.get(g.held, '(gone)')} (grip {g.strength})")
    return list(dict.fromkeys(found))


def range_text(fight: Fight) -> str:
    """ "Hand to hand", or the range increments between the sides."""
    if fight.range <= 0:
        return "Hand to hand"
    return f"{fight.range} range increment{'' if fight.range == 1 else 's'} apart"


def unsettles_horses(character: Character) -> bool:
    """Whether a horse will throw this rider: the Gift, unless it is the
    Gentle Gift (DE pp. 82, 205)."""
    return gifted(character) and not any(
        vf.vf_id == GENTLE_GIFT for vf in character.virtues_flaws
    )


# -- the magic a fighter brings --


@dataclass
class MagicOdds:
    """A spell or a device's effect before the dice: what it is, its
    Arts, level and Casting Score (none for a device), its Penetration
    bonus (a device's own Penetration), and the target's Magic
    Resistance against its Form."""

    name: str
    technique: str
    form: str
    level: int
    score: int | None
    penetration: int
    resistance: int
    spontaneous: bool = False
    #: A spell's Casting Score in full, for a spontaneous spell's total.
    breakdown: Breakdown | None = None
    requisites: tuple[str, ...] = ()
    #: Indirect: not resisted, but aimed with this roll (before the die)
    #: and these botch dice (DE p. 223).
    indirect: bool = False
    aim: Breakdown | None = None
    aim_botch_dice: int = 1
    #: The Mastery score, which also takes botch dice off (DE p. 225).
    mastery: int = 0
    #: The casting roll's botch dice: one, a point of a foreign aura each
    #: (DE p. 411), less the Mastery score (casting.botch_dice).
    botch_dice: int = 1
    #: The Penetration bonus's working, and why the target is out of
    #: reach ("" when it isn't).
    penetration_breakdown: Breakdown | None = None
    blocked: str = ""
    #: A Personal spell on its caster: the line saying their own Magic
    #: Resistance doesn't stop it (DE p. 221; Errata p. 26); "" otherwise.
    own_note: str = ""
    #: Notes for the inspector: the target's doubled resistance, the
    #: caster's schools of magical combat.
    notes: list[str] = field(default_factory=list)
    #: The spell's own effects (none for a spontaneous spell or a device).
    effects: tuple[SpellEffect, ...] = ()
    #: The spell's id and Duration, which a Condition it leaves keeps.
    spell_id: str = ""
    duration: str = ""


def aura_realm(fight: Fight) -> str:
    """The realm of the fight's aura: the one chosen for it, else its
    Scene's, else Magic."""
    return fight.own_aura_realm or fight.aura_realm or realms.HERMETIC


def resistance_of(saga: Saga, fight: Fight, fighter: Fighter, form: str) -> int:
    """A fighter's Magic Resistance against `form`, the highest it has
    (resistances don't add): a magus's Form and Parma in the fight's aura;
    a character's True Faith, office and relic, or Angelic Might; a
    creature's Might + the aura's modifier for its realm (DE pp. 412,
    419-420); else what was typed for it."""
    c = fighter.character
    if c is not None:
        found = penetration.resistance(saga, c, form, fight.aura, aura_realm(fight))
        return found or 0
    found = creature_resistance(saga, fight, fighter)
    if found is not None:
        return int(found.total)
    return fighter.combatant.resistance


def creature_resistance(saga: Saga, fight: Fight, fighter: Fighter) -> Breakdown | None:
    """A creature fighter's Magic Resistance in the fight's aura, never
    below 0; None for any other fighter, and for a creature with no realm,
    which is mundane."""
    if fighter.combatant.kind != CREATURE_FIGHTER:
        return None
    creature = saga.creature(fighter.combatant.ref_id)
    if creature is None or not creature.realm:
        return None
    found = roll_engine.run(
        CREATURE_RESISTANCE, fighter_context(saga, fight, fighter), creature
    )
    return Breakdown(max(0, found.total), found.lines)


def roll_context(saga: Saga, fight: Fight, roller: Character) -> RollContext:
    """What a roll of `roller`'s in `fight` starts from: the fight's aura
    and realm, and that aura's kind, so an aligned aura counts (RoP: Magic
    p. 16): in a Scene, the kind it took from the Scene's Place; else the
    kind of the aura they are in when it is that one."""
    realm = aura_realm(fight)
    kind = (
        fight.aura_kind
        if fight.scene_use_id
        else realms.kind_of_aura(saga, roller, fight.aura, realm)
    )
    return RollContext(
        roller=roller, saga=saga, aura=fight.aura, aura_realm=realm, aura_kind=kind
    )


type Bearer = Character | Combatant


def fighter_context(saga: Saga, fight: Fight, fighter: Fighter) -> RollContext[Bearer]:
    """What a roll of a fighter's in `fight` starts from: whoever bears its
    wounds (the sheet, else the combatant), in the fight's aura."""
    return RollContext[Bearer](
        roller=fighter.bearer(),
        saga=saga,
        aura=fight.aura,
        aura_realm=aura_realm(fight),
    )


@dataclass(frozen=True)
class FigureInputs:
    """One figure written for a creature or typed fighter: its label and
    amount, whether the Wound and Fatigue Penalties come off it (they do
    off Initiative, Attack and Defence), and the total a Condition
    changes."""

    label: str
    written: int
    takes_penalty: bool
    applies_to: str


def _written[R: Bearer](_context: RollContext[R], inputs: FigureInputs) -> list[Line]:
    return [Line(inputs.label, amount=inputs.written)]


def _penalty_lines(
    bearer: Bearer, inputs: FigureInputs, vfs: list[VirtueFlawInstance]
) -> list[Line]:
    if not inputs.takes_penalty:
        return []
    held = bearer.conditions
    found = (
        ("Wound Penalty", derived.wound_penalty(bearer.wounds, vfs, conditions=held)),
        (
            "Fatigue Penalty",
            derived.fatigue_penalty(bearer.fatigue_level, vfs, conditions=held),
        ),
    )
    return [Line(label, amount=amount) for label, amount in found if amount]


def _sheet_penalties(
    context: RollContext[Character], inputs: FigureInputs
) -> list[Line]:
    return _penalty_lines(context.roller, inputs, context.roller.virtues_flaws)


def _typed_penalties(
    context: RollContext[Combatant], inputs: FigureInputs
) -> list[Line]:
    return _penalty_lines(context.roller, inputs, [])


def _held_conditions[R: Bearer](
    context: RollContext[R], inputs: FigureInputs
) -> list[effects.Effect]:
    return effects.collect([conditions.source(context.conditions)], inputs.applies_to)


#: A creature's or typed fighter's figure: what was written, less its
#: penalties, with the Conditions it holds and no Virtues.
FIGHTER_FIGURE = roll_engine.RollKind[FigureInputs, RollContext[Combatant]](
    "A fighter's figure",
    sources=(_written, _typed_penalties),
    effects=_held_conditions,
)
SHEET_FIGURE = roll_engine.RollKind[FigureInputs, RollContext[Character]](
    "A sheet's written figure",
    sources=(_written, _sheet_penalties),
    effects=_held_conditions,
)


def _might(_context: RollContext[Bearer], creature: Creature) -> list[Line]:
    return [Line("Might", amount=creature.might)]


def _might_in_aura(context: RollContext[Bearer], creature: Creature) -> list[Line]:
    amount = realms.aura_modifier(creature.realm, context.aura_realm, context.aura)
    return [Line(f"{context.aura_realm} aura", amount=amount)] if amount else []


#: A creature's Magic Resistance: Might + the aura's modifier for its
#: realm (DE p. 412). The sum can fall below 0; creature_resistance
#: floors it, so read it there.
CREATURE_RESISTANCE = roll_engine.RollKind[Creature, RollContext[Bearer]](
    "Creature Magic Resistance", sources=(_might, _might_in_aura)
)


def spell_odds(
    saga: Saga, fight: Fight, who: Unit, target: Unit, blow: Blow
) -> MagicOdds | None:
    """The spell Cast a Spell would cast: its Casting Score in the fight's
    aura (DE p. 214), Penetration bonus, and the target's Magic
    Resistance."""
    magus = who.vanguard.character
    if magus is None:
        return None
    context = roll_context(saga, fight, magus)
    requisites: tuple[str, ...] = ()
    known = None
    spell = None
    if blow.spell == SPONTANEOUS:
        technique, _, form = (blow.arts or "Creo Ignem").partition(" ")
        level = blow.level
        score = casting.casting_score_in(
            context,
            technique,
            form,
            spontaneous=True,
            requisites=blow.casting_requisites,
            focus=magical_focus.counts(None, blow.in_focus),
        )
        name = f"A spontaneous {technique} {form} spell"
        requisites = blow.casting_requisites
    else:
        spell = catalog.find_spell(saga, blow.spell)
        if spell is None:
            return None
        known = magic_combat.known_spell(magus, spell.id)
        technique, form, level = spell.technique, spell.form, spell.level or 0
        score = casting.spell_casting_score_in(
            context,
            spell,
            casting_requisites=blow.casting_requisites,
            mastery=known.mastery_score if known else 0,
            mastery_abilities=magic_combat.mastery_abilities(known),
            focus=known is not None and magical_focus.counts(known),
        )
        name = spell.name
        requisites = (*spell.requisites, *blow.casting_requisites)
    abilities = magic_combat.mastery_abilities(known)
    pierce = _penetration(magus, target, blow, magic_combat.penetration_mastery(known))
    victim = target.vanguard.character
    own = spell is not None and penetration.personal_on_caster(
        spell.range, magus, victim
    )
    resistance = 0 if own else resistance_of(saga, fight, target.vanguard, form)
    notes: list[str] = []
    if (
        spell is not None
        and resistance
        and magic_combat.resists_doubly(victim, spell.id)
    ):
        resistance *= 2
        notes.append(
            f"{target.name} has mastered {spell.name} with Magic Resistance: "
            "doubled against it (DE p. 226)."
        )
    school = magic_combat.schools_text(magus)
    if school:
        notes.append(school)
    limit = magic_combat.indirect_note(spell)
    if limit:
        notes.append(limit)
    indirect = blow.indirect or magic_combat.is_indirect(spell)
    named = magic_combat.indirect_spell(spell)
    harmless = (
        f"{named.name} holds or traps and does no harm itself (HoH:S p. 30): "
        "leave Damage blank."
        if named is not None and named.harmless and blow.damage is not None
        else ""
    )
    # A General spell is cast only at the level known (DE p. 314).
    unset = (
        general_spells.not_set_reason(spell.name)
        if spell is not None and general_spells.at_no_level(spell)
        else ""
    )
    precise = abilities.get(casting.PRECISE_CASTING, 0)
    return MagicOdds(
        name,
        technique,
        form,
        level,
        int(score.total),
        int(pierce.total),
        resistance,
        spontaneous=blow.spell == SPONTANEOUS,
        breakdown=score,
        requisites=requisites,
        indirect=indirect,
        aim=(
            magic_combat.aiming(magus, precise=precise, steps=blow.aim_steps)
            if indirect
            else None
        ),
        aim_botch_dice=magic_combat.aim_botch_dice(precise),
        mastery=known.mastery_score if known else 0,
        botch_dice=casting.botch_dice(
            aura=fight.aura,
            aura_realm=aura_realm(fight),
            mastery=known.mastery_score if known else 0,
            golden_cord=casting.golden_cord(saga, magus),
            magus=magus,
            saga=saga,
        ),
        penetration_breakdown=pierce,
        blocked=unset or harmless or _unreached(fight, who, target, spell, own),
        own_note=penetration.own_resistance_note(name, magus) if own else "",
        notes=notes,
        effects=tuple(spell.effects) if spell is not None else (),
        spell_id=spell.id if spell is not None else "",
        duration=spell.duration if spell is not None else "",
    )


def _penetration(magus: Character, target: Unit, blow: Blow, mastery: int) -> Breakdown:
    """The Penetration bonus: (Penetration + Penetration Mastery) x (1 +
    the Arcane Connection + the sympathetic connections with it) (DE pp.
    219-220, 226; HoH:S p. 27)."""
    arcane = blow.arcane if blow.arcane in penetration.ARCANE_CONNECTIONS else None
    by_name = {s.name: s for s in penetration.SYMPATHIES}
    sympathies = [
        by_name[name]
        for name, used in (
            (magic_combat.NAME_SYMPATHY, blow.named),
            (magic_combat.SYMBOL_SYMPATHY, blow.symbol),
        )
        if used and name in by_name
    ]
    return penetration.penetration_bonus(
        magus,
        arcane_connection=arcane,
        sympathies=sympathies,
        mastery=mastery,
        target=target.vanguard.character,
    )


def _unreached(
    fight: Fight, who: Unit, target: Unit, spell: Spell | None, own: bool
) -> str:
    """Why the spell can't be aimed at the target: a Personal spell at
    anyone but its caster (DE p. 303), else what _out_of_reach says; a
    Personal spell on its caster always reaches. "" when it can."""
    if own:
        return ""
    if spell is None:
        return _out_of_reach(fight, who, target, "", "")
    if spell.range == penetration.PERSONAL:
        return penetration.ONLY_ITS_CASTER
    return _out_of_reach(fight, who, target, spell.range, spell.target)


def _out_of_reach(
    fight: Fight, who: Unit, target: Unit, range_: str, target_kind: str
) -> str:
    """Why a spell or effect can't be aimed at the target: Eye range needs
    both to see each other; an unlocated invisible foe is reached only by
    an area spell or through an Arcane Connection (HoH:S p. 32). "" when
    it can."""
    if range_ == magic_combat.EYE_RANGE and (
        who.vanguard.signs() is not None or target.vanguard.signs() is not None
    ):
        return (
            "Eye range needs the two to see each other: no invisible fighter "
            "casts it or is caught by it (HoH:S p. 32)."
        )
    if unseen(fight, who, target) and not magic_combat.reaches_unlocated(
        range_, target_kind
    ):
        return (
            f"{who.name} doesn't know where the invisible {target.name} is: only "
            "an area spell or an Arcane Connection reaches it (HoH:S p. 32)."
        )
    return ""


def device_odds(
    saga: Saga, fight: Fight, target: Unit, blow: Blow, who: Unit | None = None
) -> MagicOdds | None:
    """The effect Use a Device would use: its Penetration as enchanted
    (DE p. 259) against the target's Magic Resistance; an indirect one is
    aimed with the wielder's Perception + Finesse instead (DE p. 223)."""
    device_id, _, effect_id = blow.effect.partition("|")
    device = next((d for d in saga.enchanted_devices if d.id == device_id), None)
    effect = (
        next((e for e in device.effects if e.id == effect_id), None) if device else None
    )
    if device is None or effect is None:
        return None
    user = who.vanguard.character if who is not None else None
    return MagicOdds(
        f"{device.name}: {effect.name or 'its effect'}",
        effect.technique,
        effect.form,
        effect.level,
        None,
        effect.penetration,
        resistance_of(saga, fight, target.vanguard, effect.form),
        indirect=blow.indirect and user is not None,
        aim=(
            magic_combat.aiming(user, steps=blow.aim_steps)
            if blow.indirect and user is not None
            else None
        ),
        blocked=(
            _out_of_reach(fight, who, target, effect.range, effect.target)
            if who is not None
            else ""
        ),
    )


# -- grappling, splitting and shield grogs --


def _take_hold(
    fight: Fight, who: Unit, target: Unit, advantage: int, lines: list[str]
) -> Played:
    """A grapple's Advantage becomes, or adds to, its Grapple Strength
    (DE p. 398)."""
    grip = grip_on(fight, target.id)
    if grip is None:
        grip = Grip(target.id, who.id, 0)
        fight.grips.append(grip)
    grip.strength += advantage
    lines.append(f"Grapple Strength {grip.strength}")
    return Played(f"{who.name} grapples {target.name} (grip {grip.strength}).", lines)


def _break_free(
    fight: Fight, who: Unit, holder: Unit, advantage: int, lines: list[str]
) -> Played:
    """An escape's Advantage comes off the Grapple Strength; at 0 or less
    the held one is free and the holder takes a Light Wound (DE p. 398)."""
    grip = grip_on(fight, who.id)
    if grip is None:
        return Played(f"{who.name} is held by nobody.", lines)
    grip.strength -= advantage
    if grip.strength > 0:
        lines.append(f"Grapple Strength {grip.strength}")
        return Played(
            f"{who.name} loosens {holder.name}'s grip (now {grip.strength}).", lines
        )
    fight.grips.remove(grip)
    holder.vanguard.wound("light")
    return Played(
        f"{who.name} breaks free of {holder.name}, who takes a Light Wound.", lines
    )


def _loosen(saga: Saga, fight: Fight) -> list[str]:
    """Let go every grapple whose holder or held one is down or gone."""
    every = units(saga, fight)
    told: list[str] = []
    for grip in list(fight.grips):
        held, by = every.get(grip.held), every.get(grip.by)
        if held is None or by is None or held.down() or by.down():
            fight.grips.remove(grip)
            if held is not None and by is not None:
                told.append(f"{by.name} lets go of {held.name}.")
    return told


def _exposed(saga: Saga, fight: Fight, unit: Unit) -> list[Fighter]:
    """Whom `unit`'s fighters defend: they are struck when their
    defenders botch (DE p. 397)."""
    guarded = {f.combatant.defends for f in unit.fighters if f.combatant.defends}
    return [
        f for u in units(saga, fight).values() for f in u.standing() if f.id in guarded
    ]


def _split_by(
    saga: Saga, fight: Fight, who: Unit, target: Unit, advantage: int, lines: list[str]
) -> Played:
    """An Advantage of 0 or more splits the group: in half, or in thirds
    when three or more press it and a second split succeeds this round
    (DE p. 398)."""
    lines.append(f"Attack Advantage {advantage}")
    group = target.group
    if advantage < 0 or group is None:
        return Played(f"{who.name} presses {target.name} but can't split it.", lines)
    fight.splits[target.id] = fight.splits.get(target.id, 0) + 1
    pressing = len(set(fight.attacked_by.get(target.id, [])))
    parts = 3 if fight.splits[target.id] >= 2 and pressing >= 3 else 2
    names = split_group(saga, fight, target, parts)
    return Played(f"{who.name} splits {target.name}: " + ", ".join(names) + ".", lines)


def split_group(saga: Saga, fight: Fight, unit: Unit, parts: int) -> list[str]:
    """Divide a group's standing members as evenly as can be into `parts`
    (the first keeps the group, its vanguard first); a part of one fights
    alone. Each new part acts at the group's place in the order. Returns
    the parts' names."""
    group = unit.group
    if group is None:
        return [unit.name]
    side = fight.sides[unit.side]
    standing = [f.id for f in unit.standing()]
    parts = max(1, min(parts, len(standing)))
    size, extra = divmod(len(standing), parts)
    chunks: list[list[str]] = []
    at = 0
    for k in range(parts):
        n = size + (1 if k < extra else 0)
        chunks.append(standing[at : at + n])
        at += n
    group.members = chunks[0]
    made: list[str] = []
    for k, chunk in enumerate(chunks[1:], start=2):
        if len(chunk) == 1:
            made.append(chunk[0])
        else:
            new = FightGroup(f"{group.name or unit.name} ({k})", chunk)
            side.groups.append(new)
            made.append(new.id)
    if group.id in fight.order:
        at = fight.order.index(group.id) + 1
        fight.order[at:at] = made
        for ident in made:
            fight.initiative[ident] = fight.initiative.get(group.id, 0)
        if at <= fight.turn:
            fight.turn += len(made)
    every = units(saga, fight)
    return [every[i].name for i in [group.id, *made] if i in every]


# -- casting and devices in the fight --


def _magic(
    saga: Saga,
    fight: Fight,
    who: Unit,
    target: Unit,
    action: str,
    blow: Blow,
    rng: random.Random,
) -> Played:
    """A spell cast or a device used on `target`: the Casting Total
    against the level (a spell), then Penetration against its Magic
    Resistance, then any damage: stress die + X against Soak (with the
    Form's Bonus) + stress die (DE pp. 214, 259, 394)."""
    lines: list[str] = []
    odds_ = (
        spell_odds(saga, fight, who, target, blow)
        if action == CAST
        else device_odds(saga, fight, target, blow, who)
    )
    if odds_ is None:
        return Played(f"{who.name} has nothing to cast or use.", lines)
    if odds_.blocked:
        return Played(odds_.blocked, lines)
    if action == CAST:
        magus = who.vanguard.character
        if magus is not None and casting_virtues.incompatible(
            magus, odds_.technique, odds_.form, odds_.requisites
        ):
            return Played(
                f"{who.name} can't cast {odds_.name}: Incompatible Arts (DE p. 134).",
                lines,
            )
        if in_battle(fight) and not _battle_concentration(saga, who, blow, rng, lines):
            return Played(
                f"{who.name} loses {odds_.name} in the press of battle (Lords of "
                "Men p. 109).",
                lines,
            )
        total, zeros = _casting_total(saga, who, odds_, blow, rng, lines)
        botched = zeros > 0
        if magus is not None and casting_virtues.painful(magus):
            who.vanguard.tire(1)
            lines.append("Painful Magic: a level of pain (DE p. 140).")

        def read(sentence: str) -> Played:
            return Played(
                roll_record.read_botch(sentence, botched), lines, botch_zeros=zeros
            )

        if odds_.spontaneous:
            short = _spontaneous_short(who, odds_, blow, total, lines, botched)
            if short is not None:
                return read(short)
        else:
            outcome = casting.formulaic_outcome(total, odds_.level)
            _tire_casting(who, outcome.fatigue, "formulaic")
            if not outcome.cast:
                lines.append(roll_record.FAILS_NOTE)
                return read(f"{who.name} fails to cast {odds_.name}.")
            if outcome.fatigue:
                lines.append(roll_record.SHORT_NOTE)
        if botched:
            _attacked(fight, who, target)
            lines.append(roll_record.botched_at(odds_.name, target.name))
            return read(f"{who.name} casts {odds_.name}.")
        pierce = total - odds_.level + odds_.penetration
    else:
        pierce = odds_.penetration
    _attacked(fight, who, target)
    if odds_.own_note:
        lines.append(odds_.own_note)
    elif odds_.indirect:
        missed = _aim(saga, fight, who, target, odds_, rng, lines)
        if missed is not None:
            return Played(missed, lines)
    else:
        lines.append(
            f"Penetration {pierce} against Magic Resistance {odds_.resistance}"
        )
        if not penetration.penetrates(pierce, odds_.resistance or None):
            return Played(f"{target.name} resists {odds_.name}.", lines)
    effects = blow_effects(odds_.effects, blow.damage)
    if not effects:
        return Played(f"{odds_.name} takes {target.name}.", lines)
    return _lands(saga, fight, odds_, target.vanguard, effects, rng, lines)


def _attacked(fight: Fight, who: Unit, target: Unit) -> None:
    """Count `who` among those who attacked `target` this round."""
    if target.id != who.id:
        fight.attacked_by.setdefault(target.id, []).append(who.id)


def _tire_casting(who: Unit, levels: int, kind: str) -> None:
    """Spend the Fatigue levels a casting costs, after the caster's Virtues
    and Flaws (Enfeebled, Withstand and Vulnerable Casting, Mythic Blood),
    as at the table."""
    magus = who.vanguard.character
    if magus is not None:
        levels = casting.fatigue_levels(levels, magus.virtues_flaws, kind)
    if levels:
        who.vanguard.tire(levels)


def _began(saga: Saga, fight: Fight, odds_: MagicOdds) -> Condition:
    """What a Condition the spell leaves starts from: the spell, its
    Duration, and when it began (the round, the Session and its date)."""
    return Condition(
        "",
        spell_id=odds_.spell_id,
        spell_name=odds_.name,
        duration=odds_.duration,
        fight_id=fight.id,
        round=fight.round,
        session_id=fight.session_id,
        date=fought_on(saga, fight),
    )


def fought_on(saga: Saga, fight: Fight) -> str:
    """The season and year of `fight`: its Session's, else the saga's; only
    the parts that are set ("" for neither)."""
    session = next((s for s in saga.sessions if s.id == fight.session_id), None)
    return dated(saga, session)


def dated(saga: Saga, session: Session | None) -> str:
    """The season and year of `session`, else the saga's; only the parts
    that are set ("" for neither)."""
    if session is not None and session.year is not None:
        season, year = session.season, session.year
    else:
        season, year = saga.current_season, saga.current_year
    return " ".join(str(part) for part in (season, year) if part)


def blow_effects(
    effects: Sequence[SpellEffect], damage: int | None
) -> list[SpellEffect]:
    """What a spell or device does where it lands: its own effects, its
    damage the blow's (as typed or filled in from the spell, none when
    blank) with the spell's Form and Soak."""
    own = next((e for e in effects if e.kind == spell_effects.DAMAGE), None)
    rest = [e for e in effects if e.kind != spell_effects.DAMAGE]
    if damage is None:
        return rest
    hurt = SpellEffect(
        spell_effects.DAMAGE,
        amount=damage,
        form=own.form if own else "",
        no_soak=own.no_soak if own else False,
        no_armour=own.no_armour if own else False,
    )
    return [hurt, *rest]


def _lands(
    saga: Saga,
    fight: Fight,
    odds_: MagicOdds,
    victim: Fighter,
    effects: list[SpellEffect],
    rng: random.Random,
    lines: list[str],
) -> Played:
    """The effects landing on the victim: rolled, then offered to the
    storyguide (the house rule CONFIRM_SPELL_EFFECTS) or applied at once."""
    shield = victim.character
    figures = victim.figures()
    harms = spell_effects.resolve(
        effects,
        spell_effects.Landing(
            spell=odds_.name,
            form=odds_.form,
            target=victim.name,
            size=figures.size,
            soak=figures.soak,
            form_bonus=lambda form: derived.form_bonus(shield, form) if shield else 0,
            roll=lambda label, base, who: _roll(rng, saga, label, base, lines, who=who)[
                0
            ],
            lines=lines,
            leaves=_began(saga, fight, odds_),
            armour=figures.armour,
        ),
    )
    if not harms:
        return Played(f"{odds_.name} strikes {victim.name}, who shrugs it off.", lines)
    told = spell_effects.said_of(victim.name, harms)
    if options.is_on(saga, options.CONFIRM_SPELL_EFFECTS):
        return Played(
            f"{odds_.name} strikes {victim.name}: {told}{spell_effects.FOR_CONFIRM}",
            lines,
            victim=victim.id,
            pending=harms,
        )
    when = body.today(saga)
    applied = [spell_effects.apply(harm, victim.bearer(), when) for harm in harms]
    told = spell_effects.retold(told, victim.name, harms, applied)
    lines.append(told)
    return Played(
        f"{odds_.name} strikes {victim.name}: {told}.",
        lines,
        victim=victim.id,
        applied=applied,
    )


def aim_defence(fight: Fight, target: Unit) -> list[Term] | None:
    """What an aimed spell rolls against: the target's Defence against a
    missile (aimed spells are treated like missiles, HoH:S p. 32), with its
    group's bonus and its invisibility's (DE p. 223). None for a Defense
    n/a, which makes no Defence roll, as against a blow."""
    defence = target.vanguard.figures().missile_defence
    if defence is None:
        return None
    return _terms(AIM_DEFENCE_ROLL, fight, Aimed(target, defence))


@dataclass(frozen=True)
class Aimed:
    """An aimed spell's target and its missile Defence."""

    target: Unit
    defence: int


def _aimed_at_base(_: Fight, aimed: Aimed) -> list[Line]:
    return [Line("Defence", amount=aimed.defence, source=_RANGE)]


def _aimed_at_group(_: Fight, aimed: Aimed) -> list[Line]:
    bonus = _group_bonus_to(aimed.target, "defence")
    if not bonus:
        return []
    note = f"Group bonus +{bonus} to Defence"
    return [Line("Group bonus", amount=bonus, source=_GROUPS, note=note)]


def _aimed_at_invisible(_: Fight, aimed: Aimed) -> list[Line]:
    return _invisible_defence(aimed.target, named=False)


#: The Defence an aimed spell rolls against, run over the fight.
AIM_DEFENCE_ROLL = roll_engine.RollKind[Aimed, Fight](
    "Defence against an aimed spell",
    sources=(_aimed_at_base, _aimed_at_group, _aimed_at_invisible),
)


def _aim(
    saga: Saga,
    fight: Fight,
    who: Unit,
    target: Unit,
    odds_: MagicOdds,
    rng: random.Random,
    lines: list[str],
) -> str | None:
    """An indirect spell's aiming roll: Perception + Finesse + stress die,
    as an attack total, against the target's Defence + stress die; Magic
    Resistance doesn't stop it (DE p. 223). Returns why it missed, or None
    when it hits."""
    lines.append(
        f"{odds_.name} is indirect: Magic Resistance doesn't stop it, but it "
        "must be aimed (DE p. 223)."
    )
    guard_terms = aim_defence(fight, target)
    lines += [t.line for t in guard_terms or [] if t.line]
    aim = int(odds_.aim.total) if odds_.aim is not None else 0
    hit, botched = _roll(
        rng, saga, "Aiming", aim, lines, odds_.aim_botch_dice, who.name
    )
    guard = 0
    if guard_terms is None:
        lines.append(f"{target.name} makes no Defence roll.")
    else:
        guard, _ = _roll(
            rng,
            saga,
            "Defence",
            sum(t.amount for t in guard_terms),
            lines,
            who=target.name,
        )
    if botched:
        return (
            f"{who.name} botches the aim of {odds_.name}: the storyguide says "
            "what it strikes instead."
        )
    if guard_terms is not None and hit <= guard:
        return f"{odds_.name} misses {target.name}."
    return None


def _spontaneous_short(
    who: Unit,
    odds_: MagicOdds,
    blow: Blow,
    total: int,
    lines: list[str],
    botched: bool = False,
) -> str | None:
    """A spontaneous spell reaches the level declared only if its total
    does (DE p. 214), else it fails; with Life-Linked Spontaneous Magic, a
    fatiguing one still takes effect for a Fatigue level more for each 5
    short, and past the last level a wound of the levels still owed (DE p.
    91). A botched one pays those levels on its total of 0 and fails all
    the same (DE p. 116). Returns why it failed, or None when it takes
    effect."""
    if total >= odds_.level:
        return None
    falls_short = f"{who.name}'s spell falls short of level {odds_.level} ({total})."
    magus = who.vanguard.character
    if magus is None or not blow.fatiguing or not casting_virtues.life_linked(magus):
        return falls_short
    owed = casting_virtues.life_linked_cost(odds_.level, total)
    fighter = who.vanguard
    left = len(FATIGUE_LEVELS) - 1 - FATIGUE_LEVELS.index(magus.fatigue_level)
    spent = min(owed, left)
    fighter.tire(spent)
    lines.append(f"Life-Linked: {spent} more Fatigue level(s)")
    if owed > spent:
        band = derived.wound_for(owed - spent, fighter.figures().size)
        if band is not None:
            fighter.wound(harm.SEVERITY_OF_BAND[band])
            lines.append(
                f"Life-Linked: {owed - spent} levels still owed, {_a(band)} Wound"
            )
    return falls_short if botched else None


#: Casting amid a battle: Concentration against 12 engaged, 9 standing
#: off (Lords of Men p. 109); a failed roll loses the spell (DE p. 215).
ENGAGED_CONCENTRATION, STANDING_OFF_CONCENTRATION = 12, 9


def in_battle(fight: Fight) -> bool:
    """Whether the fight is part of a battle: one of its events, or marked
    so."""
    return bool(fight.battle_id) or fight.part_of_battle


def _battle_concentration(
    saga: Saga, who: Unit, blow: Blow, rng: random.Random, lines: list[str]
) -> bool:
    """Stamina + Concentration + stress die against the battle's Ease
    Factor (Lords of Men p. 109; the roll, DE p. 215)."""
    caster = who.vanguard.character
    stamina = caster.characteristics.stamina if caster is not None else 0
    score = effective_ability(caster, "Concentration") if caster is not None else 0
    words = ability_words(caster, "Concentration") if caster is not None else "0"
    ease = STANDING_OFF_CONCENTRATION if blow.standing_off else ENGAGED_CONCENTRATION
    dice.rolling(rng, whose(who.name, "Concentration"))
    die = dice.stress_die(rng, 1, saga=saga)
    total = dice.rolled_total(stamina + score, die.value, die.botched)
    lines.append(
        f"Concentration amid the battle: Stamina {stamina:+d} + Concentration "
        f"{words} + stress die {'(a botch)' if die.botched else die.value} = "
        f"{total} against {ease}"
    )
    return total >= ease


def _casting_total(
    saga: Saga,
    who: Unit,
    odds_: MagicOdds,
    blow: Blow,
    rng: random.Random,
    lines: list[str],
) -> tuple[int, int]:
    """The Casting Total, and the zeros on its botch dice (none unless it
    botched): Casting Score + stress die for a Formulaic spell;
    (score + stress die) / 2 for a fatiguing spontaneous one, which costs a
    Fatigue level, and score / 5 for a non-fatiguing one (DE pp. 214-215); a
    Deficient Art halves each after the die (DE p. 125, TtA p. 78). A botch
    makes it 0, still read against the level (DE pp. 213, 227)."""
    score = odds_.score or 0
    breakdown = odds_.breakdown
    # A Deficient Art's ½, shown after the die it halves (TtA p. 78).
    times = casting.times_text(breakdown) if breakdown is not None else ""
    botch_dice = odds_.botch_dice
    if odds_.spontaneous and not blow.fatiguing:
        total = (
            casting.spontaneous_total(breakdown)
            if breakdown is not None
            else score // 5
        )
        lines.append(f"Casting Total {score} / 5{times} = {total}")
        return total, 0
    dice.rolling(rng, whose(who.name, "Casting Total"))
    die = dice.stress_die(rng, botch_dice, saga=saga)
    if odds_.spontaneous:
        _tire_casting(who, 1, "spontaneous")
    if die.botched:
        lines.append(roll_record.botch_note(die))
        lines.append(
            "Casting Total 0; a Fatigue level spent"
            if odds_.spontaneous
            else "Casting Total 0"
        )
        return 0, die.botches
    if odds_.spontaneous:
        total = (
            casting.spontaneous_total(breakdown, die.value)
            if breakdown is not None
            else (score + die.value) // 2
        )
        lines.append(
            f"Casting Total ({score} + stress die {die.value}) / 2{times} = "
            f"{total}; a Fatigue level spent"
        )
        return total, 0
    total = (
        casting.casting_total(breakdown, die.value)
        if breakdown is not None
        else score + die.value
    )
    rolled = f"{score} + stress die {die.value}"
    lines.append(
        f"Casting Total ({rolled}){times} = {total}"
        if times
        else f"Casting Total {rolled} = {total}"
    )
    return total, 0
