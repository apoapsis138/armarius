"""Debate at Tribunal (Houses of Hermes: Societates, House Tytalus, The
Fine Arts of Debate), worked like certamen:

    Initiative = Perception + stress die
    Attack     = Communication + Attack Ability + Attack Modifier + stress die
    Defence    = Intelligence + Defence Ability + stress die
    Weakening  = Presence + Attack Advantage
    Resistance = highest positive Reputation + Confidence Score (+3 Strong
                 Willed)

The Attack Abilities are Folk Ken, Intrigue and Artes Liberales, the
Defence Abilities Charm, Guile and Leadership; each pairing gives the
attacker a modifier (ATTACK_MODIFIERS). A hit beats the Defence Total
and costs ceil((Weakening - Resistance) / 5) debate Fatigue levels when
positive; levels lost are penalties to both totals (Clear Thinker eases
them by one). The debate ends when one side has lost 5 levels or the
rounds run out; the side that lost fewer is the victor, and the
difference is its Argument Strength.

Each testimony a side holds is used once, in a round of its choosing:
the prosecution's to raise an Attack Total, the defence's a Defence
Total. A proposal (a motion) loses Argument Strength by how far it
changes the Code, and 1 more at the Grand Tribunal; its proposer debates
the whole Tribunal, a different questioner each round. A flawed thesis
starts levels down, and a side argued knowing it false loses its
Truthful Trait from each Defence Total (The Power of Truth). Certamen
may take a debate's place, binding the case, in a personal charge
between two magi that names no violation of the Code (not an appeal,
since certamen can't over-rule a Tribunal, DE p. 230); or settle one
point of a case, its Fatigue levels lost counting as the debate's.

The Argument Strength wins the victor a share of the neutral votes, and
from 5 up a share of the hostile ones (SWAY)."""

from __future__ import annotations

import random
from dataclasses import dataclass, field, replace

from ..models import Character, Saga
from . import code_of_hermes, dice, hermetic_law, reputations, work_virtues
from .lab import ability_score
from .rounding import round_nearest, round_up

SOURCE = (
    "Houses of Hermes: Societates, House Tytalus, The Fine Art of Debate, "
    "pp. 90-93; Ars Magica Definitive Edition, Botches (p. 7), Certamen (p. 230)"
)

ATTACKS = ("Folk Ken", "Intrigue", "Artes Liberales")
DEFENCES = ("Charm", "Guile", "Leadership")
#: The subjects of Artes Liberales a debating attack uses.
DEBATE_SUBJECTS = ("logic", "rhetoric")

#: The attacker's modifier, by its Attack Ability and the defender's
#: Defence Ability.
ATTACK_MODIFIERS: dict[tuple[str, str], int] = {
    ("Folk Ken", "Charm"): 3,
    ("Folk Ken", "Guile"): -3,
    ("Folk Ken", "Leadership"): 0,
    ("Intrigue", "Charm"): 0,
    ("Intrigue", "Guile"): 3,
    ("Intrigue", "Leadership"): -3,
    ("Artes Liberales", "Charm"): -3,
    ("Artes Liberales", "Guile"): 0,
    ("Artes Liberales", "Leadership"): 3,
}

#: Debate Fatigue levels that end a debate at once.
KNOCKED_OUT = 5

#: The rounds a praeco usually allows (the book: typically 5-10).
DEFAULT_ROUNDS = 5
MAX_ROUNDS = 10

#: What each kind of proposal costs its Argument Strength.
PROPOSALS: dict[str, int] = {"Clarification": 0, "Addition": -1, "Alteration": -3}

#: Argument Strength -> (its name, % of the neutral vote, % of the
#: hostile vote) the victor wins; 7 and more are a Landslide.
SWAY: dict[int, tuple[str, int, int]] = {
    1: ("Inconclusive", 0, 0),
    2: ("Edge", 10, 0),
    3: ("Upper Hand", 20, 0),
    4: ("Clear Victory", 30, 0),
    5: ("Triumphant Victory", 40, 10),
    6: ("Momentous Victory", 50, 20),
    7: ("Landslide Victory", 60, 30),
}

#: A testimony's bonus by who gives it, looked for in its words (the
#: most a line names wins; a Quaesitor's examination adds +3 more).
TESTIMONY_WORDS: tuple[tuple[tuple[str, ...], int], ...] = (
    (("magus", "maga", "magi", "peer"), 3),
    (("apprentice", "familiar", "servant", "grog"), 2),
)


def testimony_bonus(words: str) -> int:
    """A testimony's bonus: +1 written or from a mundane, +2 from a social
    inferior, +3 from a peer; +3 more if a Quaesitor examined it."""
    text = words.casefold()
    bonus = 1
    for found, value in TESTIMONY_WORDS:
        if any(word in text for word in found):
            bonus = max(bonus, value)
    if "quaesitor" in text:
        bonus += 3
    return bonus


@dataclass(frozen=True)
class Debater:
    """What a debater brings: the scores the totals use. A speaker with no
    scores written down debates at a skill (SKILLS)."""

    name: str
    perception: int = 0
    communication: int = 0
    intelligence: int = 0
    presence: int = 0
    attacks: dict[str, int] = field(default_factory=dict)
    defences: dict[str, int] = field(default_factory=dict)
    resistance: int = 0
    clear_thinker: bool = False
    found: bool = False
    #: The Power of Truth (p. 91): the debate Fatigue levels a flawed or
    #: despised thesis starts with, and what is taken from each Defence
    #: Total by arguing a side known to be false (the Truthful Trait).
    handicap: int = 0
    falsehood: int = 0
    #: The bonus (or penalty) a circulated argument buys, on every Attack
    #: and Defense roll (Transforming Mythic Europe p. 31).
    polemic: int = 0

    def attack(self) -> str:
        """The Attack Ability it is best at (the first on a tie): where a
        round's choice starts, for the side's person to change (p. 90)."""
        return max(ATTACKS, key=lambda a: self.attacks.get(a, 0))

    def defence(self) -> str:
        return max(DEFENCES, key=lambda d: self.defences.get(d, 0))


#: A magus at Tribunal with nothing written down: 2 in each Ability.
AVERAGE_ABILITY = 2

#: How well a speaker with no scores written down debates (the rules give
#: no figures, so these are the app's): each Characteristic a debate uses,
#: each Attack and Defence Ability, and the Reputation that is their
#: Resistance. Middling is an ordinary magus.
MIDDLING, ABLE, FORMIDABLE = "Middling", "Able", "Formidable"
SKILLS: dict[str, tuple[int, int, int]] = {
    MIDDLING: (0, AVERAGE_ABILITY, 0),
    ABLE: (1, 4, 0),
    FORMIDABLE: (2, 6, 3),
}


def skilled(name: str, skill: str = MIDDLING) -> Debater:
    """`name` debating at `skill` (SKILLS), for a speaker with no scores."""
    characteristic, ability, reputation = SKILLS.get(skill, SKILLS[MIDDLING])
    return Debater(
        name,
        perception=characteristic,
        communication=characteristic,
        intelligence=characteristic,
        presence=characteristic,
        attacks=dict.fromkeys(ATTACKS, ability),
        defences=dict.fromkeys(DEFENCES, ability),
        resistance=reputation,
    )


def has_scores(character: Character) -> bool:
    """Whether `character` has any score a debate uses written down: a
    Characteristic or one of the Attack and Defence Abilities."""
    c = character.characteristics
    if any((c.perception, c.communication, c.intelligence, c.presence)):
        return True
    return any(sum(ability_score(character, a)) for a in (*ATTACKS, *DEFENCES))


def debater(name: str, character: Character | None, skill: str = MIDDLING) -> Debater:
    """`name` as a debater: `character`'s scores, or (with none written
    down) a speaker's of `skill`."""
    if character is None or not has_scores(character):
        return skilled(name, skill)
    c = character.characteristics
    reputation = reputations.highest_good(character.reputations)
    names = {vf.vf_id for vf in character.virtues_flaws}
    strong = 3 if "vf_strong_willed" in names else 0
    return Debater(
        name,
        perception=c.perception,
        communication=c.communication,
        intelligence=c.intelligence,
        presence=c.presence,
        attacks={a: sum(ability_score(character, a)) for a in ATTACKS}
        | {
            "Artes Liberales": sum(ability_score(character, "Artes Liberales"))
            + sum(
                n for _, n in work_virtues.artes_liberales(character, DEBATE_SUBJECTS)
            )
        },
        defences={d: sum(ability_score(character, d)) for d in DEFENCES},
        resistance=reputation + character.background.confidence_score + strong,
        clear_thinker="vf_clear_thinker" in names,
        found=True,
    )


#: The penalty for each debate Fatigue level lost, as the Fatigue
#: levels give it (Winded 0, Weary -1, Tired -3, Dazed -5).
_PENALTIES = (0, 0, -1, -3, -5)


def fatigue_penalty(lost: int, clear_thinker: bool) -> int:
    penalty = _PENALTIES[min(lost, len(_PENALTIES) - 1)]
    if clear_thinker and penalty < 0:
        penalty += 1
    return penalty


def starting_levels(side: Debater) -> int:
    """The levels a side has lost before the first round: its thesis's
    handicap (The Power of Truth, p. 91), at most a knockout."""
    return min(KNOCKED_OUT, max(0, side.handicap))


@dataclass(frozen=True)
class Throws:
    """One side's dice in a round: its Initiative, Attack and Defence
    stress dice (a botch reads 0) and which of them botched. A botched
    roll's total is no higher than 0 (DE p. 7)."""

    initiative: int
    attack: int
    defence: int
    initiative_botched: bool = False
    attack_botched: bool = False
    defence_botched: bool = False

    def record(self) -> list[int]:
        """The dice as a debate record keeps them: the three dice, then
        1 for each that botched and 0 for each that didn't."""
        return [
            self.initiative,
            self.attack,
            self.defence,
            int(self.initiative_botched),
            int(self.attack_botched),
            int(self.defence_botched),
        ]

    @classmethod
    def kept(cls, record: list[int]) -> Throws:
        """The dice a debate record keeps (record()); one kept before
        botches were has none."""
        initiative, attack, defence, *botched = record
        flags = [bool(b) for b in botched] + [False] * (3 - len(botched))
        return cls(
            initiative,
            attack,
            defence,
            initiative_botched=flags[0],
            attack_botched=flags[1],
            defence_botched=flags[2],
        )


def _stress_die(rng: random.Random, label: str, saga: Saga | None) -> dice.DieResult:
    dice.rolling(rng, label)
    return dice.stress_die(rng, saga=saga)


def throw(rng: random.Random, name: str, *, saga: Saga | None = None) -> Throws:
    """`name`'s three dice for a round, each named for what it is for."""
    initiative, attack, defence = (
        _stress_die(rng, f"{name}'s {what}", saga)
        for what in ("Initiative", "Attack", "Defence")
    )

    def read(die: dice.DieResult) -> int:
        return 0 if die.botched else die.value

    return Throws(
        read(initiative),
        read(attack),
        read(defence),
        initiative_botched=initiative.botched,
        attack_botched=attack.botched,
        defence_botched=defence.botched,
    )


@dataclass(frozen=True)
class Tactics:
    """What a side chose for a round (p. 90): its Attack and Defence
    Ability, the bonus of the testimony it uses (0 for none: the
    prosecution's raises its Attack, the defence's its Defence) and the
    storyguide's modifier on both its totals."""

    attack: str
    defence: str
    testimony: int = 0
    modifier: int = 0


@dataclass(frozen=True)
class Played:
    """A round played: the levels each side has lost after it (the
    prosecution's first), a line for each attack, and whether a knockout
    ended the debate."""

    lost: tuple[int, int]
    lines: list[str]
    ended: bool


def _total(value: int, testimony: int, modifier: int, botched: bool) -> str:
    """A total as a round's line shows it, with what changed it: on a
    botch, only that, the rest cancelled (DE p. 7)."""
    if botched:
        return f"{value}: a botch"
    parts = [
        *([f"testimony {testimony:+d}"] if testimony else []),
        *([f"storyguide {modifier:+d}"] if modifier else []),
    ]
    return f"{value}: {', '.join(parts)}" if parts else str(value)


def play_round(
    number: int,
    speaking: tuple[Debater, Debater],
    tactics: tuple[Tactics, Tactics],
    throws: tuple[Throws, Throws],
    lost: tuple[int, int],
) -> Played:
    """Round `number` between the two sides `speaking` (in a proposal the
    second is that round's questioner, p. 92), from what each chose and
    threw, starting with the levels already `lost`. The higher Initiative
    (the prosecution on a tie) attacks first, then the other side; levels
    lost are penalties to both totals, a side arguing what it knows is
    false loses its falsehood from its Defence, and a knockout (5 levels)
    ends the round, and the debate, at once."""
    now = list(lost)
    lines: list[str] = []
    initiative = [
        dice.rolled_total(side.perception, thrown.initiative, thrown.initiative_botched)
        for side, thrown in zip(speaking, throws, strict=True)
    ]
    # A botched Initiative changes who speaks first: the round says so.
    lines.extend(
        f"Round {number}: {side.name}'s Initiative is a botch ({total})."
        for side, thrown, total in zip(speaking, throws, initiative, strict=True)
        if thrown.initiative_botched
    )
    first = 0 if initiative[0] >= initiative[1] else 1
    for attacker in (first, 1 - first):
        defender = 1 - attacker
        a, d = speaking[attacker], speaking[defender]
        chose, faced = tactics[attacker], tactics[defender]
        boost = chose.testimony if attacker == 0 else 0
        guard = faced.testimony if defender == 1 else 0
        attacking, defending = throws[attacker], throws[defender]
        attack = dice.rolled_total(
            a.communication
            + a.attacks.get(chose.attack, 0)
            + ATTACK_MODIFIERS[(chose.attack, faced.defence)]
            + fatigue_penalty(now[attacker], a.clear_thinker)
            + boost
            + chose.modifier
            + a.polemic,
            attacking.attack,
            attacking.attack_botched,
        )
        defence = dice.rolled_total(
            d.intelligence
            + d.defences.get(faced.defence, 0)
            + fatigue_penalty(now[defender], d.clear_thinker)
            + guard
            + faced.modifier
            + d.polemic
            - d.falsehood,
            defending.defence,
            defending.defence_botched,
        )
        said = (
            f"Round {number}: {a.name}'s {chose.attack} "
            f"({_total(attack, boost, chose.modifier, attacking.attack_botched)})"
        )
        against = (
            f"{d.name}'s {faced.defence} "
            f"({_total(defence, guard, faced.modifier, defending.defence_botched)})"
        )
        if attack <= defence:
            lines.append(f"{said} fails against {against}.")
            continue
        weakening = a.presence + attack - defence
        hit = (
            0 if weakening <= d.resistance else round_up((weakening - d.resistance) / 5)
        )
        # Knocked out at five levels: no more can be lost.
        now[defender] = min(KNOCKED_OUT, now[defender] + hit)
        lines.append(
            f"{said} beats {against}: {hit} level{'' if hit == 1 else 's'} lost."
        )
        if now[defender] >= KNOCKED_OUT:
            return Played((now[0], now[1]), lines, True)
    return Played((now[0], now[1]), lines, False)


def sway(strength: int) -> tuple[str, int, int]:
    """The Argument Strength's name and the shares of the neutral and
    hostile votes it wins."""
    if strength <= 0:
        return ("No victory", 0, 0)
    return SWAY[min(strength, max(SWAY))]


def swayed(strength: int, neutral: int, hostile: int) -> tuple[int, int]:
    """How many neutral and hostile votes the victor wins."""
    _name, from_neutral, from_hostile = sway(strength)
    return (
        min(neutral, round_nearest(neutral * from_neutral / 100)),
        min(hostile, round_nearest(hostile * from_hostile / 100)),
    )


# -- proposals, the Power of Truth and certamen (pp. 91-93) --

#: A proposal heard at the Grand Tribunal loses 1 more Argument Strength,
#: on top of its kind's penalty (p. 93).
GRAND_TRIBUNAL_PENALTY = -1

#: Where a proposal is heard: the Tribunal's own Peripheral Code, the
#: same with a recommendation to the next Grand Tribunal (a regional
#: Tribunal can change only its Peripheral Code, p. 93), or the Grand
#: Tribunal itself.
LOCAL, RECOMMENDED, AT_GRAND = "local", "recommended", "grand"
PROPOSAL_FORUMS: dict[str, str] = {
    LOCAL: "The Peripheral Code",
    RECOMMENDED: "The Peripheral Code, and recommended to the Grand Tribunal",
    AT_GRAND: "Heard at the Grand Tribunal (1 more off its strength)",
}


def proposal_penalty(kind: str, forum: str = LOCAL) -> int:
    """What a proposal of `kind` costs its Argument Strength where it is
    heard (both 0 or less)."""
    penalty = PROPOSALS.get(kind, 0)
    return penalty + (GRAND_TRIBUNAL_PENALTY if forum == AT_GRAND else 0)


#: How a side argues (the Power of Truth, p. 91): in good faith; knowing
#: its side is false (its Truthful Trait comes off each Defence Total);
#: or a patently flawed or despised thesis, which starts the debate
#: already a level or more down (the storyguide judges how many).
GOOD_FAITH, KNOWN_FALSE = "good", "false"
FLAWED = {"flawed_1": 1, "flawed_2": 2, "flawed_3": 3}
THESES: dict[str, str] = {
    GOOD_FAITH: "In good faith",
    KNOWN_FALSE: "Knowing it false (its Truthful Trait counts against it)",
    "flawed_1": "A flawed thesis: starts 1 level down",
    "flawed_2": "A despised thesis: starts 2 levels down",
    "flawed_3": "A preposterous thesis: starts 3 levels down",
}


def truthful(character: Character | None) -> int:
    """The character's Truthful Personality Trait, if positive (0 for none):
    what arguing a side it knows is false takes from its Defence Totals.
    A deceitful Trait gives no bonus (p. 91)."""
    if character is None:
        return 0
    return max(
        (
            t.score
            for t in character.personality_traits
            if t.name.strip().casefold() == "truthful"
        ),
        default=0,
    )


def arguing(side: Debater, thesis: str, character: Character | None) -> Debater:
    """`side` as it argues `thesis` (THESES)."""
    if thesis == KNOWN_FALSE:
        return replace(side, falsehood=truthful(character))
    if thesis in FLAWED:
        return replace(side, handicap=FLAWED[thesis])
    return side


#: How a charge is heard: by debate; by certamen in the debate's place,
#: whose result binds the case with no vote; or by certamen on one point
#: of it, whose actual Fatigue levels lost stand in for the debate's
#: (p. 92, Using Certamen Instead of Debate).
BY_DEBATE, BY_CERTAMEN, ON_A_POINT = "debate", "certamen", "point"
HEARD_BY: dict[str, str] = {
    BY_DEBATE: "Debate",
    BY_CERTAMEN: "Certamen in its place (binding, no vote)",
    ON_A_POINT: "Certamen on one point (its Fatigue levels lost count)",
}


def binding_certamen_bar(kind: str, charge: str, *, between_magi: bool) -> str:
    """Why certamen can't take the place of a case's debate, or "" when it
    may. It may decide a personal charge between two magi (p. 92), but it
    can't over-rule a Tribunal, so not an appeal against its ruling, nor
    require a violation of the Code or a magus to overlook one, so not a
    charge of one (DE p. 230). A motion changes the Code and is debated.
    Certamen on one point of a bigger case is still allowed: it doesn't
    decide the vote."""
    if kind == "motion":
        return "A motion is debated: certamen can't change the Code."
    if kind == "appeal":
        return (
            "Certamen can't over-rule a Tribunal (DE p. 230): an appeal "
            "against its ruling is debated."
        )
    if not between_magi:
        return (
            "Binding certamen decides only a personal charge between two magi "
            "(Houses of Hermes: Societates p. 92)."
        )
    crime = code_of_hermes.high_crime(charge)
    named = crime.name if crime is not None else None
    if named is None:
        low = hermetic_law.low_crime(charge)
        named = low[0] if low is not None else None
    if named is not None:
        return (
            f"The charge is a violation of the Code ({named}): certamen can't "
            "require one or a magus to overlook one (DE p. 230)."
        )
    return ""
