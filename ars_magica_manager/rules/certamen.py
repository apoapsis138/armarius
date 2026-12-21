"""Certamen totals, before the stress die:

    Initiative = Quickness + Finesse
    Attack     = Presence + one Art (the Technique or the Form)
    Defence    = Perception + the other Art
    Weakening  = Intelligence + Penetration + Attack Advantage
    Resistance = Stamina + Parma Magica (not x5)

A hit needs the Attack Total to beat the Defence Total (a tie goes to the
defender), and costs ceil((Weakening - Resistance) / 5) Fatigue levels when
positive. Each pawn of vis matching the Art adds +2 to Attack or Defence for
a round, up to the score in that Art. Wound and Fatigue penalties apply to
Attack and Defence, and a Deficient Art halves the total it is in (DE pp.
125, 404). Every Tremere has a Minor Magical Focus in certamen: the lower
of the two Arts counts double, and no other Focus applies (DE p. 233).

The schools of certamen (HoH: True Lineages pp. 135-139) are rows in
`certamen_styles`; styled_totals() and traded() add what a row changes to
these totals.

No screen uses attack_advantage(), fatigue_lost() or the style
functions yet: they are the rules for screens still to come, and only the
tests call them.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from ..models import Character, Saga
from . import bjornaer, effects, roll_engine, scores
from . import certamen_styles as styles
from .breakdown import Breakdown, Line
from .derived import body_lines
from .roll_engine import RollContext
from .rounding import round_down, round_up
from .scores import effective_ability, effective_art, limit_art

SOURCE = (
    "Ars Magica Definitive Edition, Chapter 7: Hermetic Magic, Certamen, pp. 231-233"
)
TREMERE = "house_tremere"
FOCUS = "vf_minor_magical_focus"


@dataclass(frozen=True)
class CertamenTotals:
    initiative: int
    #: Attacking with the Technique (and defending with the Form)...
    attack_technique: int
    defence_form: int
    #: ...or attacking with the Form (and defending with the Technique).
    attack_form: int
    defence_technique: int
    weakening_base: int  # before the Attack Advantage
    resistance: int


def certamen_focus(magus: Character) -> bool:
    """Whether the magus has the Tremere Focus in certamen: a member of
    House Tremere, or a Minor Magical Focus named for certamen."""
    return magus.hermetic.house == TREMERE or any(
        vf.vf_id == FOCUS and "certamen" in str(vf.params.get("focus", "")).casefold()
        for vf in magus.virtues_flaws
    )


def _halving(magus: Character, art: str) -> float:
    """What a Deficiency in `art` does to a certamen total using it."""
    found = effects.collect(
        [scores.character_source(magus.virtues_flaws)], "casting_total"
    )
    factor = 1.0
    for e in found:
        if (
            e.modifier.multiplier is not None
            and e.target is not None
            and e.target.casefold() == art.casefold()
        ):
            factor *= e.modifier.multiplier
    return factor


def _certamen_terms(magus: Character, art: str | None) -> list[tuple[str, float]]:
    """What the magus's Virtues, Flaws and Conditions add to certamen
    rolls, each by name: with `art`, those for every roll and those for
    that Art's; without, those for every roll alone (Hornet Fire's penalty
    to all rolls, DE p. 345). A fraction stays, for the total to round
    once."""
    return [
        (e.name, e.amount or 0)
        for e in effects.collect(scores.sources(magus), "certamen_total", target=art)
        if e.amount and (art is not None or e.target is None)
    ]


def certamen_totals(magus: Character, technique: str, form: str) -> CertamenTotals:
    magus = bjornaer.as_played(magus)
    c = magus.characteristics

    def total(attacking: bool, art: str) -> int:
        return _exchange(magus, _Exchange(technique, form, art, attacking))[1]

    every = round_down(sum(amount for _name, amount in _certamen_terms(magus, None)))
    return CertamenTotals(
        initiative=initiative_total(magus),
        attack_technique=total(True, technique),
        defence_form=total(False, form),
        attack_form=total(True, form),
        defence_technique=total(False, technique),
        weakening_base=c.intelligence + effective_ability(magus, "Penetration") + every,
        resistance=c.stamina + effective_ability(magus, "Parma Magica") + every,
    )


def initiative_terms(magus: Character) -> list[roll_engine.Term]:
    """The Initiative Total's terms, as the roll card names them (DE
    p. 231), with the wound and Fatigue penalties (DE pp. 403-404), each
    as it adds in: a half stays a half, since the total rounds once."""
    played = bjornaer.as_played(magus)
    found = roll_engine.run(INITIATIVE, RollContext(roller=played), None)
    return list(roll_engine.to_terms(found))


def initiative_total(magus: Character) -> int:
    """The Initiative Total, its terms summed and rounded down once (DE
    p. 6)."""
    played = bjornaer.as_played(magus)
    return roll_engine.run(INITIATIVE, RollContext(roller=played), None).whole


def _initiative_lines(context: RollContext, _: None) -> list[Line]:
    magus = context.roller
    return [
        Line("Quickness", amount=magus.characteristics.quickness, source=SOURCE),
        *scores.ability_lines(magus, "Finesse", SOURCE),
        *(
            Line(name, amount=amount, source=SOURCE)
            for name, amount in _certamen_terms(magus, None)
        ),
    ]


def _body(context: RollContext, _: object) -> list[Line]:
    return body_lines(context.roller)


INITIATIVE = roll_engine.RollKind[None](
    "Certamen Initiative", sources=(_initiative_lines, _body)
)


def _one_die(_context: roll_engine.RollContext | None, _: object) -> int:
    """A magus can botch in certamen (DE p. 231): one botch die, as the
    book gives no more."""
    return 1


#: Every certamen roll's botch dice.
BOTCH_DICE = roll_engine.BotchKind[object]("Certamen", sources=(_one_die,))


def total_terms(
    magus: Character, technique: str, form: str, art: str, *, attacking: bool
) -> list[roll_engine.Term]:
    """The Attack (Presence) or Defence (Perception) Total's terms with
    `art`, one of the duel's `technique` and `form`, as the roll card names
    them: the Tremere Focus doubles the lower Art (DE p. 233), Wounds and
    Fatigue take from it (DE pp. 403-404), and a Deficiency halves it (DE
    p. 125), shown as what the halving takes. Each Condition on the Art,
    and each on certamen, is a term of its own, a half kept as a half."""
    magus = bjornaer.as_played(magus)
    found, halved = _exchange(magus, _Exchange(technique, form, art, attacking))
    terms = list(roll_engine.to_terms(found))
    if halved != found.whole:
        terms.append((f"Deficient {art} (halved)", halved - found.whole))
    return terms


def _exchange(magus: Character, exchange: _Exchange) -> tuple[Breakdown, int]:
    """The played magus's exchange total before a Deficiency, and after it
    halves the whole total (DE p. 125)."""
    found = roll_engine.run(EXCHANGE, RollContext(roller=magus), exchange)
    return found, round_down(found.whole * _halving(magus, exchange.art))


@dataclass(frozen=True)
class _Exchange:
    """One side of a certamen exchange: the duel's Arts, the Art this
    total uses, and whether it attacks or defends."""

    technique: str
    form: str
    art: str
    attacking: bool


def _characteristic(context: RollContext, exchange: _Exchange) -> list[Line]:
    """Presence to attack, Perception to defend (DE p. 231)."""
    c = context.roller.characteristics
    if exchange.attacking:
        return [Line("Presence", amount=c.presence, source=SOURCE)]
    return [Line("Perception", amount=c.perception, source=SOURCE)]


def _art_lines(context: RollContext, exchange: _Exchange) -> list[Line]:
    """The Art, then each Condition on it, the lower Art doubled by the
    Tremere Focus (DE p. 233)."""
    magus, art = context.roller, exchange.art
    technique, form = exchange.technique, exchange.form
    held = scores.condition_parts(magus, "art_score_effective", art)
    tech, frm = (effective_art(magus, name) for name in (technique, form))
    # The Art's own term leaves out its Conditions, each a term of its own.
    own = (tech if art == technique else frm) - sum(a for _, a in held)
    doubled = ""
    if certamen_focus(magus):
        doubled = technique if tech <= frm else form
    times, note = (2, " (doubled by the certamen Focus)") if art == doubled else (1, "")
    return [
        Line(f"{art}{note}", amount=own * times, source=SOURCE),
        *(
            Line(f"{name}{note}", amount=amount * times, source=SOURCE)
            for name, amount in held
        ),
    ]


def _certamen_lines(context: RollContext, exchange: _Exchange) -> list[Line]:
    return [
        Line(name, amount=amount, source=SOURCE)
        for name, amount in _certamen_terms(context.roller, exchange.art)
    ]


EXCHANGE = roll_engine.RollKind[_Exchange](
    "Certamen Attack or Defence",
    sources=(_characteristic, _art_lines, _body, _certamen_lines),
)


def attack_advantage(attack_total: int, defence_total: int) -> int:
    """How far the attack beat the defence; 0 when it didn't (a tie goes to
    the defender)."""
    return max(0, attack_total - defence_total)


def fatigue_lost(
    weakening_total: int,
    resistance_total: int,
    *,
    divisor: int = 5,
    most: int | None = None,
) -> int:
    """Fatigue levels a hit costs: ceil((Weakening - Resistance) / 5) when
    positive (1-5 -> 1, 6-10 -> 2...). A Scissor's hit after a skipped
    attack divides by 3 (4 in his style), and a Saggitarius' hit costs at
    `most` 1 (HoH: TL p. 138)."""
    excess = weakening_total - resistance_total
    levels = 0 if excess <= 0 else round_up(excess / divisor)
    return levels if most is None else min(levels, most)


def max_vis(magus: Character, art: str, *, saga: Saga | None) -> int:
    """Pawns of an Art's vis usable in one round: the score in that Art
    (DE p. 233), as scores.limit_art reads it."""
    return limit_art(magus, art, saga=saga)


# -- Styles of certamen (HoH: True Lineages pp. 135-139) ---------------------


def school_of(magus: Character) -> styles.CertamenStyle | None:
    """The school the magus was trained in, or None when none is recorded."""
    school = magus.hermetic.certamen_school
    return styles.style(school) if school else None


def _rule(magus: Character, style_id: str, follower: bool) -> styles.StyleRule:
    """The style's rule for this way of fighting; ValueError when the magus
    can't fight so (a follower must belong to the school, a House's style
    is its members' alone, and some styles have no followers)."""
    found = styles.style(style_id)
    if found.house and magus.hermetic.house != found.house:
        raise ValueError(f"The {found.name} is for members of {found.house} only")
    if follower and magus.hermetic.certamen_school != style_id:
        raise ValueError(f"{magus.name} is not a follower of the {found.name}")
    rule = found.rule(follower)
    if rule is None:
        way = "follower of" if follower else "duelist in the style of"
        raise ValueError(f"No {way} the {found.name} is known")
    return rule


def _is(art: str, name: str) -> bool:
    return art.casefold() == name.casefold()


def style_score(magus: Character, style_id: str, technique: str) -> int:
    """The score a style's limits count in: Finesse, or a Bestiarius'
    Heartbeast in a Muto duel (HoH: TL p. 136)."""
    if style_id == "bestiarius" and _is(technique, "Muto"):
        return effective_ability(magus, "Heartbeast")
    return effective_ability(magus, "Finesse")


def styled_totals(
    magus: Character, technique: str, form: str, style_id: str, *, follower: bool
) -> CertamenTotals:
    """The duel's totals for a magus fighting as a follower of a school, or
    in its style: the Definitive Edition's totals, with what the style
    changes for the whole duel (only the Bestiarius' Heartbeast does).

    A follower uses Heartbeast for Finesse (the Initiative Total's, DE
    p. 231) only in a Muto duel, and adds twice it to Resistance only in
    Muto Corpus or Muto Animal; a Bjornaer fighting in the style adds his
    Heartbeast to Resistance in every duel, as the text gives no limit
    (HoH: TL p. 136)."""
    _rule(magus, style_id, follower)
    totals = certamen_totals(magus, technique, form)
    if style_id != "bestiarius":
        return totals
    heartbeast = effective_ability(magus, "Heartbeast")
    if not follower:
        return replace(totals, resistance=totals.resistance + heartbeast)
    if not _is(technique, "Muto"):
        return totals
    finesse = effective_ability(magus, "Finesse")
    totals = replace(totals, initiative=totals.initiative - finesse + heartbeast)
    if _is(form, "Corpus") or _is(form, "Animal"):
        totals = replace(totals, resistance=totals.resistance + 2 * heartbeast)
    return totals


def trade_limit(
    magus: Character, style_id: str, technique: str, *, follower: bool
) -> int:
    """The most points the style's trade takes in one round (0 for a style
    with none)."""
    trade = _rule(magus, style_id, follower).trade
    if trade is None:
        return 0
    return trade.up_to * style_score(magus, style_id, technique)


def _shift(totals: CertamenTotals, total: str, by: int) -> CertamenTotals:
    if total == styles.ATTACK:
        return replace(
            totals,
            attack_technique=totals.attack_technique + by,
            attack_form=totals.attack_form + by,
        )
    if total == styles.DEFENCE:
        return replace(
            totals,
            defence_form=totals.defence_form + by,
            defence_technique=totals.defence_technique + by,
        )
    if total == styles.INITIATIVE:
        return replace(totals, initiative=totals.initiative + by)
    if total == styles.RESISTANCE:
        return replace(totals, resistance=totals.resistance + by)
    # The next rounds' Attack Advantage (advantage_cost), or a noose's
    # gain that only a declined hit spends.
    return totals


def traded(
    magus: Character,
    totals: CertamenTotals,
    style_id: str,
    technique: str,
    points: int,
    *,
    follower: bool,
) -> CertamenTotals:
    """A round's totals after the style's trade of `points`: each point
    raises its gain and lowers its cost by the row's amounts."""
    trade = _rule(magus, style_id, follower).trade
    if trade is None:
        raise ValueError(f"The {styles.style(style_id).name} makes no trade")
    limit = trade_limit(magus, style_id, technique, follower=follower)
    if not 0 <= points <= limit:
        raise ValueError(f"A trade of {points} is outside 0-{limit}")
    totals = _shift(totals, trade.cost, -trade.cost_per * points)
    return _shift(totals, trade.gain, trade.gain_per * points)


def advantage_cost(style_id: str, points: int, *, follower: bool) -> int:
    """What a trade takes off the Attack Advantage in each of the next
    three rounds: the Retiarius', twice the points (HoH: TL p. 138)."""
    rule = styles.style(style_id).rule(follower)
    trade = None if rule is None else rule.trade
    if trade is None or trade.cost != styles.ADVANTAGE:
        return 0
    return trade.cost_per * points


def held_back(
    magus: Character,
    totals: CertamenTotals,
    style_id: str,
    technique: str,
    *,
    follower: bool,
) -> CertamenTotals:
    """A round's totals when the duelist declines to attack: a
    Hoplomachus' Defence gains three times his Finesse, twice in his
    style (HoH: TL p. 137)."""
    times = _rule(magus, style_id, follower).hold_back
    return _shift(
        totals, styles.DEFENCE, times * style_score(magus, style_id, technique)
    )


def worn_resistance(
    resistance_total: int, finesse: int, style_id: str, *, follower: bool
) -> int:
    """The foe's Resistance after a Velitus declines a hit's damage: less
    Finesse // 2, which may go below zero, or Finesse // 3 in his style,
    to no less than zero (HoH: TL p. 138)."""
    rule = styles.style(style_id).rule(follower)
    if rule is None or rule.resistance_cut is None:
        return resistance_total
    worn = resistance_total - finesse // rule.resistance_cut
    return worn if rule.below_zero else max(0, worn)


def school_text(magus: Character) -> str:
    """The sheet's note on the magus's school of certamen ("" when none is
    recorded)."""
    school = school_of(magus)
    if school is None:
        return ""
    rule = school.follower
    summary = f": {rule.summary}" if rule is not None else ""
    house = (
        " (not their House's style)"
        if school.house and magus.hermetic.house != school.house
        else ""
    )
    return (
        f"Certamen school: {school.name}, the {school.school}{house}"
        f"{summary} (HoH: TL p. {school.page})."
    )
