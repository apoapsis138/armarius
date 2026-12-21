"""A certamen duel played out (DE pp. 231-233), on rules.certamen's
totals:

- Initiative (Quickness + Finesse + a stress die) is rolled once; the one
  who wins it attacks first each round, then the other. It is combat's
  Initiative: a botch totals 0 at most (DE pp. 7, 393), and a tie is
  rolled again (DE p. 394).
- Each attack: Attack Total (Presence + the Art attacked with + a stress
  die) against the defender's Defense Total (Perception + the other Art +
  a stress die); a tie goes to the defender. The Attack Advantage adds to
  the Weakening Total (Intelligence + Penetration); less the Resistance
  Total (Stamina + Parma Magica), every five points or fraction cost a
  Fatigue level, whose penalty then counts against Attack and Defense.
- A pawn of vis of the Art used adds 2 to Attack or Defense for a round,
  at most the Art's score in pawns a round.
- It ends when a duelist falls unconscious (the victor may cast a spell
  of the duel's Arts at him, his Parma Magica circumvented) or concedes
  (his Parma Magica and Magic Resistance then stand). A magus can botch
  (p. 231), and the book says no more of what it does: a botch stops the
  duel here, for the storyguide to say what comes of it and the rest to be
  played at the table.

Each side's plan is fixed for the whole duel: which Art he attacks with
(the Technique, the Form, or the better for him: the one whose attack
beats the rival's defence with the other Art by more, vis counted, weighed
afresh each round, as a magus may switch his Arts from round to round, DE
p. 231), the vis he spends a
round, and the Fatigue penalty at which he concedes. A magus who would
change his plan mid-duel plays it round by round at the table instead.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field, replace

from .. import dice_text, roll_record
from ..models import FATIGUE_LEVELS, Character, Saga
from . import certamen, dice, roll_engine
from .derived import fatigue_penalty

SOURCE = "Ars Magica Definitive Edition, Certamen, pp. 231-233"
#: How many rounds a duel is played at most before it is called a draw.
MOST_ROUNDS = 40
#: The +2 a pawn of vis adds for a round.
VIS_BONUS = 2
TECHNIQUE, FORM, BETTER = "technique", "form", "better"
ATTACKS: dict[str, str] = {
    BETTER: "With whichever Art is better for them",
    TECHNIQUE: "With the Technique",
    FORM: "With the Form",
}


@dataclass
class Plan:
    """One duelist's plan: the Art he attacks with, the pawns of vis he
    spends on attack and on defense each round (of the Art used), and the
    Fatigue penalty at which he concedes (None: he fights on until he
    falls)."""

    magus: Character
    attack: str = BETTER
    attack_vis: int = 0
    defence_vis: int = 0
    concede_at: int | None = 3


@dataclass
class Side:
    plan: Plan
    level: int
    vis_left: dict[str, int]
    vis_spent: dict[str, int] = field(default_factory=dict)

    @property
    def magus(self) -> Character:
        return replace(self.plan.magus, fatigue_level=FATIGUE_LEVELS[self.level])

    @property
    def penalty(self) -> int:
        return fatigue_penalty(
            FATIGUE_LEVELS[self.level],
            self.plan.magus.virtues_flaws,
            conditions=self.plan.magus.conditions,
        )

    @property
    def down(self) -> bool:
        return self.level >= len(FATIGUE_LEVELS) - 1


@dataclass
class Duel:
    """What came of it: the rounds' lines, the winner (None for a draw) and
    how he won, and each side's Fatigue levels lost and vis spent."""

    lines: list[str]
    winner: Character | None
    how: str
    fatigue_lost: tuple[int, int]
    vis_spent: tuple[dict[str, int], dict[str, int]]
    #: Every roll as the standard card keeps it: the Initiative pair, then
    #: each attack and the defense against it.
    rolls: list[roll_record.Roll] = field(default_factory=list)


def _arts(
    saga: Saga | None, side: Side, rival: Side, technique: str, form: str
) -> tuple[str, str]:
    """(the Art he attacks with, the one he defends with). "Better" is the
    Art whose attack, with the vis he would spend on it, beats by more the
    rival's defence with the other Art and the vis the rival would spend
    there; a tie goes to the Technique."""
    if side.plan.attack == TECHNIQUE:
        return technique, form
    if side.plan.attack == FORM:
        return form, technique
    mine = certamen.certamen_totals(side.magus, technique, form)
    theirs = certamen.certamen_totals(rival.magus, technique, form)

    def edge(art: str, attack: int, other: str, defence: int) -> int:
        attack += VIS_BONUS * _pawns(saga, side, art, side.plan.attack_vis)
        defence += VIS_BONUS * _pawns(saga, rival, other, rival.plan.defence_vis)
        return attack - defence

    if edge(technique, mine.attack_technique, form, theirs.defence_form) >= edge(
        form, mine.attack_form, technique, theirs.defence_technique
    ):
        return technique, form
    return form, technique


def _pawns(saga: Saga | None, side: Side, art: str, wanted: int) -> int:
    """The pawns of `art` he would spend: what he wants, held and allowed."""
    held = side.vis_left.get(art.lower(), 0)
    allowed = certamen.max_vis(side.plan.magus, art, saga=saga)
    return max(0, min(wanted, held, allowed))


def _vis(saga: Saga | None, side: Side, art: str, wanted: int) -> int:
    """The pawns he spends this round, taken from what he holds."""
    pawns = _pawns(saga, side, art, wanted)
    if pawns:
        side.vis_left[art.lower()] -= pawns
        side.vis_spent[art] = side.vis_spent.get(art, 0) + pawns
    return pawns


def _total(
    totals: certamen.CertamenTotals, attacking: bool, art: str, technique: str
) -> int:
    if attacking:
        return totals.attack_technique if art == technique else totals.attack_form
    return totals.defence_technique if art == technique else totals.defence_form


def _attack(
    saga: Saga | None,
    rng: random.Random,
    attacker: Side,
    defender: Side,
    technique: str,
    form: str,
    rolls: list[roll_record.Roll],
    number: int,
) -> str:
    art, _ = _arts(saga, attacker, defender, technique, form)
    _, guard = _arts(saga, defender, attacker, technique, form)
    mine = certamen.certamen_totals(attacker.magus, technique, form)
    theirs = certamen.certamen_totals(defender.magus, technique, form)
    a_vis = _vis(saga, attacker, art, attacker.plan.attack_vis)
    d_vis = _vis(saga, defender, guard, defender.plan.defence_vis)
    botch = roll_engine.count_dice(certamen.BOTCH_DICE, None, None)
    a_die = dice.stress_die(rng, botch, saga=saga)
    d_die = dice.stress_die(rng, botch, saga=saga)
    name, other = attacker.plan.magus.name, defender.plan.magus.name
    attack = dice.rolled_total(
        _total(mine, True, art, technique) + VIS_BONUS * a_vis,
        a_die.value,
        a_die.botched,
    )
    defence = dice.rolled_total(
        _total(theirs, False, guard, technique) + VIS_BONUS * d_vis,
        d_die.value,
        d_die.botched,
    )
    rolls.extend(
        _exchange(
            Thrown(attacker, art, a_vis, a_die, attack),
            Thrown(defender, guard, d_vis, d_die, defence),
            technique,
            form,
            number,
        )
    )
    botched = [n for n, die in ((name, a_die), (other, d_die)) if die.botched]
    if botched:
        raise Botched(" and ".join(botched))
    advantage = certamen.attack_advantage(attack, defence)
    # Both sides' dice, each beside its total (DE p. 231).
    attacked = f"{attack} ({dice_text.die_text(a_die)})"
    defended = f"{defence} ({dice_text.die_text(d_die)})"
    if not advantage:
        return (
            f"{name} attacks with {art}: {attacked} against {other}'s {defended}; held."
        )
    lost = certamen.fatigue_lost(mine.weakening_base + advantage, theirs.resistance)
    defender.level = min(len(FATIGUE_LEVELS) - 1, defender.level + lost)
    return (
        f"{name} attacks with {art}: {attacked} against {other}'s {defended}, "
        f"Weakening {mine.weakening_base + advantage} against Resistance "
        f"{theirs.resistance}: {other} loses {lost} Fatigue level(s), now "
        f"{FATIGUE_LEVELS[defender.level]}."
    )


@dataclass(frozen=True)
class Thrown:
    """One side of an exchange: the side, the Art it uses, its pawns of
    vis, its die and its total."""

    side: Side
    art: str
    pawns: int
    die: dice.DieResult
    total: int


def _terms(
    thrown: Thrown, technique: str, form: str, *, attacking: bool
) -> list[roll_engine.Term]:
    terms = certamen.total_terms(
        thrown.side.magus, technique, form, thrown.art, attacking=attacking
    )
    pawns = thrown.pawns
    if pawns:
        terms.append(
            (f"Vis ({pawns} pawn{'s' if pawns != 1 else ''})", VIS_BONUS * pawns)
        )
    return terms


def _exchange(
    attacking: Thrown, defending: Thrown, technique: str, form: str, number: int
) -> list[roll_record.Roll]:
    """An attack and the defense against it, as the standard card keeps
    them: the defense is against the Attack Total, and a tie goes to the
    defender (DE p. 231). A botched total is 0 at most (DE p. 7), and the
    card says its zeroes."""
    attack, defence = attacking.total, defending.total
    name, other = attacking.side.plan.magus.name, defending.side.plan.magus.name
    a_botch = roll_record.botch_of(attacking.die)
    d_botch = roll_record.botch_of(defending.die)
    if d_botch:
        said = roll_record.botch_words(*d_botch)
    elif a_botch:
        said = ""
    else:
        said = roll_record.duel_verdict(
            name, attack, other, defence, ties_to_second=True
        )
    return [
        roll_record.check_roll(
            name,
            f"Round {number}: attacks with {attacking.art}",
            _terms(attacking, technique, form, attacking=True),
            attacking.die,
            attack,
            against=None,
            verdict=roll_record.botch_words(*a_botch) if a_botch else "",
        ),
        roll_record.check_roll(
            other,
            f"Round {number}: defends with {defending.art}",
            _terms(defending, technique, form, attacking=False),
            defending.die,
            defence,
            against=None if a_botch else attack,
            verdict=said,
        ),
    ]


class Botched(Exception):
    """A die botched mid-duel (the duelist's name or names): the duel stops
    for the storyguide."""


def _concedes(side: Side) -> bool:
    limit = side.plan.concede_at
    return limit is not None and not side.down and -side.penalty >= limit


def play(
    saga: Saga | None,
    first: Plan,
    second: Plan,
    technique: str,
    form: str,
    rng: random.Random,
) -> Duel:
    """Play the duel out, round by round, as the two plans say."""
    sides = [
        Side(p, FATIGUE_LEVELS.index(p.magus.fatigue_level), dict(p.magus.raw_vis))
        for p in (first, second)
    ]
    before = [s.level for s in sides]
    lines: list[str] = []
    kept: list[roll_record.Roll] = []
    said, order = _initiative(saga, rng, sides, kept)
    lines.append(
        f"Initiative: {said}; {sides[order[0]].plan.magus.name} attacks first."
    )
    winner: Character | None = None
    how = "a draw: neither gave way"
    for number in range(1, MOST_ROUNDS + 1):
        for a, d in (order, order[::-1]):
            attacker, defender = sides[a], sides[d]
            try:
                said = _attack(
                    saga, rng, attacker, defender, technique, form, kept, number
                )
            except Botched as botch:
                how = (
                    f"{botch} botches in round {number}: the storyguide says what "
                    "comes of it, and the duel goes on at the table (DE p. 231)"
                )
                lines.append(f"Round {number}: {how}.")
                break
            lines.append(f"Round {number}: {said}")
            if defender.down:
                winner = attacker.plan.magus
                loser = defender.plan.magus.name
                how = (
                    f"{loser} falls unconscious: {winner.name} may cast a spell "
                    f"of {technique} {form} at {loser}, whose Parma Magica is "
                    "circumvented"
                )
                break
            if _concedes(defender):
                winner = attacker.plan.magus
                how = (
                    f"{defender.plan.magus.name} concedes at "
                    f"{FATIGUE_LEVELS[defender.level]}, Parma Magica still "
                    "standing"
                )
                break
        if winner is not None or "botches" in how:
            break
    return Duel(
        lines,
        winner,
        how,
        (sides[0].level - before[0], sides[1].level - before[1]),
        (sides[0].vis_spent, sides[1].vis_spent),
        kept,
    )


def _initiative(
    saga: Saga | None,
    rng: random.Random,
    sides: list[Side],
    kept: list[roll_record.Roll],
) -> tuple[str, list[int]]:
    """Initiative, rolled once and the higher attacking first (DE p. 231),
    as combat's is: a botch totals 0 at most (DE pp. 7, 393), and a tie is rolled
    again to say who goes first (DE p. 394). What the duel's line says of
    it, and the sides in the order they attack; each pair of rolls is kept
    as the standard card shows it (`kept`). Past MOST_ROUNDS ties, the
    first duelist goes first."""
    first, second = (side.plan.magus.name for side in sides)
    terms = [certamen.initiative_terms(side.magus) for side in sides]
    initiatives = [certamen.initiative_total(side.magus) for side in sides]
    said: list[str] = []
    what = "Initiative"
    for _ in range(MOST_ROUNDS):
        botch = roll_engine.count_dice(certamen.BOTCH_DICE, None, None)
        thrown = [dice.stress_die(rng, botch, saga=saga) for _side in sides]
        totals = [
            dice.rolled_total(initiative, die.value, die.botched)
            for initiative, die in zip(initiatives, thrown, strict=True)
        ]
        shown = [
            f"{total} ({dice_text.die_text(die)})"
            for total, die in zip(totals, thrown, strict=True)
        ]
        said.append(f"{first} {shown[0]}, {second} {shown[1]}")
        tied = totals[0] == totals[1]
        botches = [roll_record.botch_of(die) for die in thrown]
        if botches[1]:
            verdict = roll_record.botch_words(*botches[1])
        elif tied:
            verdict = "Tie: rolled again"
        else:
            verdict = roll_record.duel_verdict(
                first, totals[0], second, totals[1], ties_to_second=False
            )
        kept += [
            roll_record.check_roll(
                first,
                what,
                terms[0],
                thrown[0],
                totals[0],
                against=None,
                verdict=roll_record.botch_words(*botches[0]) if botches[0] else "",
            ),
            roll_record.check_roll(
                second,
                what,
                terms[1],
                thrown[1],
                totals[1],
                against=None if tied else totals[0],
                verdict=verdict,
            ),
        ]
        if not tied:
            order = [0, 1] if totals[0] > totals[1] else [1, 0]
            return "; tied, rolled again: ".join(said), order
        what = "Initiative, rolled again"
    return "; tied, rolled again: ".join(said), [0, 1]
