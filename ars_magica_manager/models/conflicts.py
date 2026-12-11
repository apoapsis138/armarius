"""Battles, fights and sieges: the saga's Conflicts.

A Fight is two sides of combatants, some in combat groups, with the order
they act in and a chronicle of every blow (rules.fight plays them). A
Siege is a castle, its garrison and the army besieging it, with the time
the siege has run and a chronicle of its events (rules.siege).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, cast

from .character import Condition, Wounds
from .common import AuraRealm, FatigueLevel, Season, known_fields
from .traits import new_instance_id

#: A castle's or an outwork's Defenses, and its Supplies (Lords of Men
#: p. 111): rules.siege.DEFENSES's and SUPPLIES's keys.
SiegeQuality = Literal["Shoddy", "Standard", "Superior", "Excellent"]
#: A battlefield event's Maneuver, Enemy and Size (Lords of Men p. 104):
#: rules.battle.MANEUVERS's, ENEMIES's and SIZES's keys.
BattleManeuver = Literal[
    "Defend", "Attack", "Run the Gauntlet", "Take", "Heroic Gesture"
]
BattleEnemy = Literal["Inexpensive", "Standard", "Expensive", "Special", "Baggage"]
BattleSize = Literal["Lesser", "Even", "Outnumbered", "Overwhelmed", "I Stand Alone"]

#: A combatant drawn from a character's sheet, from a Bestiary creature,
#: or typed in.
CHARACTER_FIGHTER, CREATURE_FIGHTER, TYPED_FIGHTER = "character", "creature", "typed"
#: The four walls every besieged castle is taken to have (Lords of Men p.
#: 111).
WALLS: tuple[str, ...] = ("North", "East", "South", "West")


@dataclass
class Combatant:
    """One fighter. A character's figures come from its sheet, with the
    weapon `weapon_id` names, and its wounds and Fatigue go onto the sheet;
    a creature's or a typed fighter's figures are kept here, copied from
    the Bestiary (its attack `weapon_id`) or typed, with their own wounds
    and Fatigue, so ten boglins from one stat block are ten fighters."""

    name: str = ""
    kind: str = TYPED_FIGHTER
    #: The character's or creature's id.
    ref_id: str = ""
    weapon_id: str = ""
    init: int = 0
    attack: int | None = 0
    #: None: the book's Defense n/a (a creature's attack, DE pp. 455, 456,
    #: 466, 479), which makes no Defence roll (rules.fight.odds).
    defence: int | None = 0
    damage: int | None = 0
    soak: int = 0
    size: int = 0
    #: The Combat Ability, for Exertion and a trained group's bonus.
    ability: int = 0
    leadership: int = 0
    #: Fighting from horseback; a typed fighter's or creature's Ride score
    #: (a character's comes from its sheet).
    mounted: bool = False
    ride: int = 0
    #: The id of a combatant on its side it defends, as a shield grog
    #: defends a magus; "" for none.
    defends: str = ""
    #: A typed fighter's or creature's Magic Resistance (a creature's
    #: Might), against spells and devices; a character's comes from its
    #: sheet.
    resistance: int = 0
    wounds: Wounds = field(default_factory=Wounds)
    fatigue_level: FatigueLevel = "fresh"
    #: Invisible: how clear the signs that betray it are (a key of
    #: rules.magic_combat.CLARITIES); "" when it can be seen.
    invisible: str = ""
    #: Invisible: it fights with a non-magical weapon picked up after
    #: turning invisible, which Magic Resistance doesn't keep out (older
    #: saves load without one).
    weapon_after_invisible: bool = False
    #: A typed fighter's or creature's weapon is blunted, so with Lords of
    #: Men's Bruises option it deals Bruises with no Attack penalty (p.
    #: 132); a character's weapon item says for itself. Older saves load
    #: without one.
    blunted_weapon: bool = False
    #: Why it no longer fights ("Disengaged", "Fled"); "" while it does.
    out: str = ""
    #: The states spells have left on a typed fighter or creature, while
    #: they hold; a character's are on its sheet.
    conditions: list[Condition] = field(default_factory=list)
    id: str = field(default_factory=new_instance_id)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Combatant:
        d = dict(data)
        d["wounds"] = Wounds.from_dict(d.get("wounds") or {})
        d["conditions"] = [Condition.from_dict(x) for x in d.get("conditions") or []]
        return cls(**known_fields(cls, d))


@dataclass
class FightGroup:
    """A combat group: its members' ids, the vanguard first; a trained
    group's leader, and whether its bonus goes to Attack or Defence."""

    name: str = ""
    members: list[str] = field(default_factory=list)
    trained: bool = False
    leader: str = ""
    bonus_to: str = "attack"
    #: Its spirit under the Morale and Discipline option (rules.
    #: group_morale): "" steady, "disordered", "disordered_untrained",
    #: "routed".
    state: str = ""
    id: str = field(default_factory=new_instance_id)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FightGroup:
        d = dict(data)
        d["members"] = [str(m) for m in d.get("members") or []]
        return cls(**known_fields(cls, d))


@dataclass
class FightSide:
    """One side of a fight: its combatants and their groups (a Composite:
    a group acts as one, with its vanguard's figures). A side may fight
    under a covenant's arms."""

    name: str = ""
    covenant_id: str = ""
    combatants: list[Combatant] = field(default_factory=list)
    groups: list[FightGroup] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FightSide:
        d = dict(data)
        d["combatants"] = [Combatant.from_dict(c) for c in d.get("combatants") or []]
        d["groups"] = [FightGroup.from_dict(g) for g in d.get("groups") or []]
        return cls(**known_fields(cls, d))


@dataclass
class FightEntry:
    """A line of the fight's chronicle, with the working of the blow."""

    round: int
    text: str
    lines: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FightEntry:
        d = dict(data)
        d["lines"] = [str(x) for x in d.get("lines") or []]
        return cls(**known_fields(cls, d))


@dataclass
class Grip:
    """A grapple: `held` is held by `by` with Grapple Strength `strength`
    (both units' ids)."""

    held: str
    by: str
    strength: int = 0

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Grip:
        d = dict(data)
        if "held" not in d or "by" not in d:
            raise ValueError(f"A grapple needs who is held and by whom: {d!r}")
        return cls(str(d["held"]), str(d["by"]), int(d.get("strength") or 0))


@dataclass
class Fight:
    """A fight in the saga. `round` is 0 until initiative is rolled; then
    `order` lists who acts (a group's or a lone combatant's id), highest
    Initiative first, and `turn` is the one acting now."""

    name: str
    place: str = ""
    year: int = 1220
    season: Season = "Spring"
    sides: list[FightSide] = field(default_factory=list)
    round: int = 0
    order: list[str] = field(default_factory=list)
    initiative: dict[str, int] = field(default_factory=dict)
    turn: int = 0
    #: Who attacked each of the units this round and last (for
    #: disengaging), and each unit's tries at disengaging.
    attacked_by: dict[str, list[str]] = field(default_factory=dict)
    attacked_last: dict[str, list[str]] = field(default_factory=dict)
    disengage_tries: dict[str, int] = field(default_factory=dict)
    #: Range increments between the sides: 0 hand to hand.
    range: int = 0
    #: The aura where they fight, for the spells cast in it, and the
    #: realm of the Scene playing when it began ("" for none).
    aura: int = 0
    aura_realm: str = ""
    #: The aura's realm as chosen on Edit a Fight, which wins over the
    #: Scene's ("" for none chosen: the Scene's, else Magic).
    own_aura_realm: AuraRealm | Literal[""] = ""
    #: The kind of the Scene's aura when the fight took it (its Place's
    #: alignment, rules.aura_kinds; "" for none).
    aura_kind: str = ""
    grips: list[Grip] = field(default_factory=list)
    #: Each group's successful splits this round, by its unit id.
    splits: dict[str, int] = field(default_factory=dict)
    #: The units that have located each invisible combatant, by its id.
    located: dict[str, list[str]] = field(default_factory=dict)
    log: list[FightEntry] = field(default_factory=list)
    #: How it ended ("The fight goes to The Covenant."); "" while it goes on.
    over: str = ""
    #: Whether its ending is written in its fighters' Diaries.
    recorded: bool = False
    #: The battle whose next event it plays out ("" for a fight of its own),
    #: and that event's choices as the Battle Event form made them.
    battle_id: str = ""
    battle_event: dict[str, Any] = field(default_factory=dict)
    #: Fought amid a battle, though not one of its events: spells need a
    #: Concentration roll (Lords of Men p. 109), as in an event's fight.
    part_of_battle: bool = False
    #: The Session it was begun in while Under way, and the use of a Scene
    #: playing then ("" for none): a fight in a Session posts to its
    #: Chronicle (fight_posts.py).
    session_id: str = ""
    scene_use_id: str = ""
    #: The Player its shared grogs are handed to for this fight, who acts
    #: for them ("" for each one's Steward; table_rules.acts_for).
    grogs_to: str = ""
    id: str = field(default_factory=new_instance_id)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Fight:
        d = dict(data)
        d["sides"] = [FightSide.from_dict(s) for s in d.get("sides") or []]
        d["log"] = [FightEntry.from_dict(e) for e in d.get("log") or []]
        d["grips"] = [Grip.from_dict(g) for g in d.get("grips") or []]
        d["splits"] = {str(k): int(v) for k, v in (d.get("splits") or {}).items()}
        d["order"] = [str(x) for x in d.get("order") or []]
        d["initiative"] = {
            str(k): int(v) for k, v in (d.get("initiative") or {}).items()
        }
        for key in ("attacked_by", "attacked_last"):
            d[key] = {
                str(k): [str(x) for x in v] for k, v in (d.get(key) or {}).items()
            }
        d["disengage_tries"] = {
            str(k): int(v) for k, v in (d.get("disengage_tries") or {}).items()
        }
        d["located"] = {
            str(k): [str(x) for x in v] for k, v in (d.get("located") or {}).items()
        }
        return cls(**known_fields(cls, d))


@dataclass
class Outwork:
    """An external defense the besiegers must take before the castle
    (Lords of Men p. 114, optional): its name, Defense Quality, walls'
    damage levels left (None: whole) and whether it has fallen. It shares
    the castle's Supplies and Garrison."""

    name: str = ""
    defenses: SiegeQuality = "Superior"
    walls: int | None = None
    taken: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Outwork:
        return cls(**known_fields(cls, data))


@dataclass
class SiegeEvent:
    """A line of the siege's chronicle: the day it came (from the siege's
    start), what it was, and its working."""

    day: int
    kind: str
    text: str
    lines: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SiegeEvent:
        d = dict(data)
        d["lines"] = [str(x) for x in d.get("lines") or []]
        return cls(**known_fields(cls, d))


def _four(values: Any, default: int = 0) -> list[int]:
    found = [int(v) for v in values or []][: len(WALLS)]
    return found + [default] * (len(WALLS) - len(found))


@dataclass
class Siege:
    """A siege (Lords of Men pp. 111-116): the castle's Garrison (combat
    groups), Defenses and Supplies, its four walls' damage levels, the
    besieging army's miners, engines and soldiers and where they stand,
    each side's experts, and the days the siege has run."""

    name: str
    castle: str = ""
    holder: str = ""
    besieger: str = ""
    year: int = 1220
    season: Season = "Spring"
    size: int = 9
    garrison: int = 10
    defenses: SiegeQuality = "Standard"
    supplies: SiegeQuality = "Standard"
    enchanted: bool = False
    moat: bool = False
    #: Each wall's damage levels left (North, East, South, West); None
    #: until the first blow lands, meaning every wall whole.
    walls: list[int] | None = None
    #: A whole wall's damage levels, fixed when the siege's first event is
    #: played (Defense Bonus x the size's modifier, Lords of Men p. 112), so
    #: a mine that lowers the Defenses leaves the walls' measure alone.
    #: None until then: worked out from the Defenses and Size as they stand.
    wall_max: int | None = None
    miners: int = 0
    #: Siege engines by kind (rules.siege.ENGINES keys): how many.
    engines: dict[str, int] = field(default_factory=dict)
    soldiers: int = 0
    #: The besiegers' combat groups at each wall, and the garrison's.
    besieger_walls: list[int] = field(default_factory=lambda: [0, 0, 0, 0])
    garrison_walls: list[int] = field(default_factory=lambda: [0, 0, 0, 0])
    #: The experts' totals before the die: the besiegers' Intelligence +
    #: Profession: Sapper and Intelligence + Siege Weapon; the castle's
    #: Intelligence + Profession: Sapper and + Profession: Siege Engineer.
    sapper: int = 0
    gunner: int = 0
    counter_sapper: int = 0
    engineer: int = 0
    #: The characters who are those experts, by role ("sapper", "gunner",
    #: "counter_sapper", "engineer"): their figures replace the typed ones.
    experts: dict[str, str] = field(default_factory=dict)
    #: The characters inside the castle: -2 Living Conditions for a year
    #: with a season under siege (Lords of Men p. 112).
    inside: list[str] = field(default_factory=list)
    #: The garrison's own engines by kind, and its engine master's total
    #: (Intelligence + Siege Weapon) for firing them (pp. 111, 115-116).
    garrison_engines: dict[str, int] = field(default_factory=dict)
    garrison_gunner: int = 0
    #: Outworks to take first, in order (p. 114).
    outworks: list[Outwork] = field(default_factory=list)
    #: Raise the Veronese Flag's illusion holds the walls until this day:
    #: none looks undefended (Lords of Men p. 116); None: no flag raised.
    flag_until: int | None = None
    days: int = 0
    supply_rolls: int = 0
    #: The day the next supplies roll comes due: the last one's day plus
    #: the Supplies interval as it then stood (Lords of Men p. 112). None
    #: before the first interval is counted: the interval from day 0.
    next_supply_day: int | None = None
    #: Conjuration of Bread's +7 holds for the supplies rolls before this
    #: day (Lords of Men p. 116); None: no bread conjured.
    bread_until: int | None = None
    events: list[SiegeEvent] = field(default_factory=list)
    #: How it ended ("Surrendered", "Breached", "Raised"); "" while it runs.
    ended: str = ""
    #: Whether its ending is written in the linked records' Diaries.
    recorded: bool = False
    #: The records whose diaries its ending is written into: the covenant
    #: that holds or besieges the castle, the castle as a neighbour (a lord
    #: or a place) and the besieging lord.
    covenant_id: str = ""
    castle_id: str = ""
    besieger_id: str = ""
    id: str = field(default_factory=new_instance_id)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Siege:
        d = dict(data)
        d["outworks"] = [Outwork.from_dict(o) for o in d.get("outworks") or []]
        d["events"] = [SiegeEvent.from_dict(e) for e in d.get("events") or []]
        d["engines"] = {str(k): int(v) for k, v in (d.get("engines") or {}).items()}
        d["garrison_engines"] = {
            str(k): int(v) for k, v in (d.get("garrison_engines") or {}).items()
        }
        if d.get("walls") is not None:
            d["walls"] = _four(d["walls"])
        d["besieger_walls"] = _four(d.get("besieger_walls"))
        d["garrison_walls"] = _four(d.get("garrison_walls"))
        return cls(**known_fields(cls, d))


@dataclass
class BattleSide:
    """One army in a battle: who it is (a neighbour of the Region, such as
    a lord, or a covenant, or just a name), its combat groups now, its
    commander's Deployment Total and its baggage groups."""

    name: str = ""
    neighbour_id: str = ""
    covenant_id: str = ""
    groups: int = 0
    deployment: int = 0
    baggage: int = 0
    #: Fighting on its home ground: only then does a lord's title raise
    #: his levies (Lords of Men pp. 31, 102).
    at_home: bool = False
    # A fleet battle (Tales of Power pp. 106-110): the side's ships.
    #: The ids of its covenant's ship Possessions that sail with it.
    ships: list[str] = field(default_factory=list)
    #: Ships besides those, kept on no covenant's Possessions.
    other_ships: int = 0
    #: The character whose seafaring Ability takes Area Lore's place in
    #: its Deployment Total ("" for none named).
    pilot_id: str = ""
    #: Its ships are bearded: iron plates on their prows.
    bearded: bool = False
    #: Its groups by kind, as they were raised or hired ("knights": 4,
    #: "allies": 6); counted in `groups`, which may hold more of no kind.
    mix: dict[str, int] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BattleSide:
        d = known_fields(cls, data)
        name = str(d.get("name") or "a battle's side")
        ships = d.get("ships") or []
        if not isinstance(ships, list):
            raise ValueError(f"Battle side {name}: ships must be a list of ids")
        d["ships"] = [str(s) for s in cast(list[Any], ships)]
        mix = d.get("mix") or {}
        if not isinstance(mix, dict) or any(
            isinstance(n, bool) or not isinstance(n, int) or n < 0
            for n in cast(dict[str, Any], mix).values()
        ):
            raise ValueError(f"Battle side {name}: its groups by kind must be counts")
        d["mix"] = {str(k): int(n) for k, n in cast(dict[str, Any], mix).items()}
        other = d.get("other_ships", 0)
        if isinstance(other, bool) or not isinstance(other, int) or other < 0:
            raise ValueError(
                f"Battle side {name}: other_ships must be a whole number, not {other!r}"
            )
        return cls(**d)


@dataclass
class BattleEvent:
    """A battlefield event played: the character at its heart (an id) and
    the side they fought on, the maneuver, the enemy unit and its size,
    whether the initiative was given up, its Event Total, whether that
    side won it, and the combat groups the losing side lost."""

    who: str = ""
    side: int = 0
    maneuver: BattleManeuver = "Defend"
    enemy: BattleEnemy = "Standard"
    size: BattleSize = "Even"
    initiative: bool = False
    total: int = 0
    won: bool = False
    losses: int = 0
    #: The losing commander's Morale roll after it (None: not rolled), and
    #: the rally older saves kept beside it when that failed; a rally is now
    #: made at the next event's beginning, kept in Battle.rallies.
    morale: int | None = None
    rally: int | None = None
    # At sea (Tales of Power pp. 106-110).
    #: What the event was, told at sea (a key of rules.fleet_battle.
    #: FLEET_EVENTS); "" on land.
    deed: str = ""
    #: The ship Possessions engaged in it, on either side, and each side's
    #: other ships engaged (first side, second side).
    engaged_ships: list[str] = field(default_factory=list)
    engaged_other: list[int] = field(default_factory=lambda: [0, 0])
    #: The enemy threw naptha bombs.
    naptha: bool = False
    #: The fight it was played out as ("" when it wasn't), and the
    #: Maneuver's condition it was won or lost by (battle_fights).
    fight_id: str = ""
    win_condition: str = ""
    #: A player character's rally of a failing army at this event's start
    #: (Lords of Men pp. 106, 135): who, the army's side, and either his
    #: roll (Presence + Leadership + stress die against 9) or how the
    #: story event played as one went ("won" or "lost").
    rally_by: str = ""
    rally_side: int = 0
    rally_roll: int | None = None
    rally_story: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BattleEvent:
        d = known_fields(cls, data)
        ships = d.get("engaged_ships") or []
        other = d.get("engaged_other") or [0, 0]
        if not isinstance(ships, list) or not isinstance(other, list):
            raise ValueError("A battle event's engaged ships must be lists")
        d["engaged_ships"] = [str(s) for s in cast(list[Any], ships)]
        counts: list[int] = []
        for value in cast(list[Any], other)[:2]:
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(
                    f"A battle event's other ships engaged must be whole "
                    f"numbers, not {value!r}"
                )
            counts.append(value)
        d["engaged_other"] = counts + [0] * (2 - len(counts))
        return cls(**d)


@dataclass
class BattleRally:
    """The rally a losing commander's failed Morale calls for, made at the
    beginning of the next event (Lords of Men p. 106): the event it opened
    (its place among the battle's events), the army, and either the
    commander's total against 9 (None: not attempted) or a player
    character's who took command in their place, by a roll against 9 or a
    story event played for it ("won" or "lost"). With `lift`, a player
    character's rally of a disordered army made as an event played out as
    a fight began (pp. 106, 135): held, it lifts the army a step."""

    before: int = 0
    side: int = 0
    total: int | None = None
    by: str = ""
    roll: int | None = None
    story: str = ""
    lift: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BattleRally:
        made = cls(**known_fields(cls, data))
        if made.side not in (0, 1) or made.before < 0:
            raise ValueError(
                f"A battle's rally must be of army 0 or 1 at an event's place, "
                f"not army {made.side!r} at {made.before!r}"
            )
        return made


@dataclass
class Battle:
    """A battle between two armies (Lords of Men, Massed Combat), kept once
    in the saga and shown on the page of each lord it names."""

    name: str
    place: str = ""
    year: int = 1220
    season: Season = "Spring"
    sides: list[BattleSide] = field(default_factory=list)
    events: list[BattleEvent] = field(default_factory=list)
    id: str = field(default_factory=new_instance_id)
    #: Fought at sea, between fleets (Tales of Power pp. 106-110).
    at_sea: bool = False
    #: How the day ended, once it has ("" while it goes on).
    ended: str = ""
    #: An escalade fought as one battle (Lords of Men pp. 114-115): the
    #: siege, the wall, and what the garrison's side (the second) takes in
    #: place of Weight of Numbers and Territorial Advantage: its Garrison
    #: row's Weight of Numbers and the castle's Defense Bonus there.
    siege_id: str = ""
    siege_wall: int = 0
    siege_weight: int = 0
    siege_defense: int = 0
    #: The covenant whose land an army put to chevauchee in the campaign:
    #: those returning to it take -2 on their next Aging roll (LoM p. 103).
    chevauchee_on: str = ""
    #: The army whose commander's Morale failed at the last event, its
    #: rally awaited at the next one's beginning (None: none awaits), and
    #: that commander ("" for one with no sheet, whose total is typed).
    rally_due: int | None = None
    rally_commander: str = ""
    #: The rallies made so (Lords of Men p. 106).
    rallies: list[BattleRally] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Battle:
        d = dict(data)
        d["sides"] = [BattleSide.from_dict(s) for s in d.get("sides") or []]
        d["events"] = [BattleEvent.from_dict(e) for e in d.get("events") or []]
        d["rallies"] = [BattleRally.from_dict(r) for r in d.get("rallies") or []]
        due = d.get("rally_due")
        if due is not None and (isinstance(due, bool) or due not in (0, 1)):
            raise ValueError(f"A battle's rally_due must be 0, 1 or empty, not {due!r}")
        return cls(**known_fields(cls, d))


def battle_from_lord(lord_id: str, index: int, entry: dict[str, Any]) -> Battle:
    """A battle as older saves kept it, in its lord's details ({"name",
    "enemy", "ours", "theirs", "our_deployment", "their_deployment",
    "baggage", "events"}), as a saga's Battle with the lord its first
    side. Its id comes from the lord's and its place in his list, so reading
    the same old file twice gives the same saga."""

    def number(key: str) -> int:
        value = entry.get(key) or 0
        if (
            not isinstance(value, int | float | str)
            or not str(value).lstrip("-").isdigit()
        ):
            raise ValueError(f"A battle's {key} should be a number, not {value!r}.")
        return int(value)

    return Battle(
        str(entry.get("name") or "A battle"),
        sides=[
            BattleSide(
                neighbour_id=lord_id,
                groups=number("ours"),
                deployment=number("our_deployment"),
                baggage=number("baggage"),
            ),
            BattleSide(
                str(entry.get("enemy") or ""),
                groups=number("theirs"),
                deployment=number("their_deployment"),
            ),
        ],
        events=[BattleEvent.from_dict(e) for e in entry.get("events") or []],
        id=f"{lord_id}-battle-{index}",
    )
