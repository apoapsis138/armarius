"""A spell cast at the table, outside a fight (forms.cast_spell): the
Casting Total, then Penetration against the target's Magic Resistance or,
for an indirect spell, the aim against its Defence, then what the spell's
effects would do where they land (rules.spell_effects). Nothing here
changes the saga: the caster's Fatigue, a botch's zeros (its Warping, DE
p. 228) and the effects are returned, for the form to take or to leave for
the storyguide.

A Formulaic spell's Casting Total is its Casting Score + a stress die; one
short of its level by 10 or less is still cast, for a Fatigue level, and
one further short fails but costs the level all the same (DE p. 213). A
Spontaneous spell's is (score + stress die) / 2 for a Fatigue level, or
score / 5 with no die and no Fatigue, and it takes effect only at or above
the level declared (DE p. 214). The caster's Virtues and Flaws change
those levels (casting.fatigue_levels). The Penetration Total is the Casting Total
+ the Penetration bonus - the level, and must beat Magic Resistance (DE
pp. 215, 221; the bonus as Errata p. 26, already in the Definitive
Edition). An indirect spell ignores Magic Resistance but is aimed:
Perception + Finesse + stress die against Defence + stress die (DE p.
223). Damage is a stress die + X against Soak + Form Bonus + stress die
(DE p. 394).

Pattern: a plain function over a small value (`Casting`), as rules.rituals
does for Cast a Ritual; the effects go through spell_effects' Strategy
table."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, field, replace

from .. import roll_record
from ..models import Character, Combatant, Condition, KnownSpell, Saga, Spell
from ..models.conflicts import CHARACTER_FIGHTER
from . import (
    casting,
    casting_virtues,
    derived,
    dice,
    magic_combat,
    penetration,
    spell_effects,
)
from .breakdown import Breakdown
from .fight import Fighter, whose

SOURCE = (
    "Ars Magica Definitive Edition, Chapter 7: Hermetic Magic, Formulaic and "
    "Spontaneous spells, pp. 213-214; Penetration, p. 215; Magic Resistance, p. 221; "
    "Aiming, p. 223; Spell Damage, p. 394; Errata p. 26"
)


@dataclass(frozen=True)
class Target:
    """Who a spell is cast at: its name, Magic Resistance against the
    spell's Form (None: it has none), Soak, Size and Defence against an
    aimed spell, its Form Bonus against a Form, and the character it is
    (None for another target, typed)."""

    name: str
    resistance: int | None = None
    soak: int = 0
    size: int = 0
    defence: int = 0
    form_bonus: Callable[[str], int] = field(default=lambda _form: 0)
    character: Character | None = None
    #: What its armour adds to `soak` (0 when typed: not known).
    armour: int = 0


def resistance_of(
    saga: Saga, character: Character, form: str, aura: int, aura_realm: str
) -> int | None:
    """A character's Magic Resistance against `form`, the highest it has (they
    don't add): a magus's Form and Parma in the aura, else True Faith, an
    office or relic, or Angelic Might (DE pp. 221, 419-420). None for a
    character with none."""
    faith = penetration.faith_magic_resistance(character, saga)
    if character.arts:
        parma = int(
            penetration.magic_resistance(
                character, form, aura=aura, aura_realm=aura_realm
            ).total
        )
        return max(parma, faith)
    return faith or None


def character_target(
    saga: Saga, character: Character, form: str, aura: int, aura_realm: str
) -> Target:
    """A saga character as a target: Soak, Size and Defence against a
    missile from its sheet, as a fight takes them."""
    figures = Fighter(
        saga, Combatant(kind=CHARACTER_FIGHTER, ref_id=character.id)
    ).figures()
    return Target(
        character.name,
        resistance_of(saga, character, form, aura, aura_realm),
        figures.soak,
        figures.size,
        figures.missile_defence,
        lambda each: derived.form_bonus(character, each),
        character,
        figures.armour,
    )


@dataclass(frozen=True)
class Casting:
    """A spell about to be cast: who casts it, its name, Arts and level,
    its Casting Score in the aura, its Penetration bonus, how it is cast,
    and at whom."""

    magus: Character
    name: str
    technique: str
    form: str
    level: int
    score: Breakdown
    penetration: Breakdown
    aura: int = 0
    aura_realm: str = ""
    spell: Spell | None = None
    known: KnownSpell | None = None
    spontaneous: bool = False
    fatiguing: bool = False
    aimed: bool = False
    target: Target | None = None
    #: What a Condition the spell leaves starts from (its Session and date).
    leaves: Condition = field(default_factory=lambda: Condition(""))


def formulaic(
    magus: Character,
    spell: Spell,
    known: KnownSpell | None,
    *,
    aura: int,
    aura_realm: str,
    aura_kind: str = "",
    arcane_connection: str | None = None,
    target: Target | None = None,
    aimed: bool = False,
    leaves: Condition | None = None,
) -> Casting:
    """A Formulaic spell the magus knows, cast in the aura (of the kind
    `aura_kind`: an aligned Magic aura counts again, RoP: Magic p. 16)."""
    mastery = known.mastery_score if known is not None else 0
    score = casting.spell_casting_score(
        magus,
        spell,
        aura=aura,
        aura_realm=aura_realm,
        aura_kind=aura_kind,
        mastery=mastery,
        mastery_abilities=magic_combat.mastery_abilities(known),
    )
    return Casting(
        magus,
        spell.name,
        spell.technique,
        spell.form,
        spell.level or 0,
        score,
        _bonus(magus, known, arcane_connection, target),
        aura,
        aura_realm,
        spell=spell,
        known=known,
        aimed=aimed or magic_combat.is_indirect(spell),
        target=target,
        leaves=_leaves(spell, leaves),
    )


def spontaneous(
    magus: Character,
    technique: str,
    form: str,
    level: int,
    *,
    fatiguing: bool,
    aura: int,
    aura_realm: str,
    arcane_connection: str | None = None,
    target: Target | None = None,
    aimed: bool = False,
) -> Casting:
    """A Spontaneous spell of the Arts and level declared."""
    score = casting.casting_score(
        magus,
        technique,
        form,
        aura=aura,
        aura_realm=aura_realm,
        spontaneous=True,
    )
    return Casting(
        magus,
        f"A spontaneous {technique} {form} spell",
        technique,
        form,
        level,
        score,
        _bonus(magus, None, arcane_connection, target),
        aura,
        aura_realm,
        spontaneous=True,
        fatiguing=fatiguing,
        aimed=aimed,
        target=target,
    )


def _bonus(
    magus: Character,
    known: KnownSpell | None,
    arcane_connection: str | None,
    target: Target | None,
) -> Breakdown:
    """The Penetration bonus (DE pp. 219-220, 226)."""
    arcane = (
        arcane_connection
        if arcane_connection in penetration.ARCANE_CONNECTIONS
        else None
    )
    return penetration.penetration_bonus(
        magus,
        arcane_connection=arcane,
        mastery=magic_combat.penetration_mastery(known),
        target=target.character if target is not None else None,
    )


def _leaves(spell: Spell, given: Condition | None) -> Condition:
    base = given if given is not None else Condition("")
    return Condition(
        "",
        spell_id=spell.id,
        spell_name=spell.name,
        duration=spell.duration,
        session_id=base.session_id,
        date=base.date,
    )


@dataclass
class Cast:
    """What came of a casting: whether it took effect, its total, the
    Fatigue levels it cost the caster, what its effects would do to the
    target, the sentence that says so, the working, line by line, and the
    zeros on the botch dice of a botched Casting Total, each a Warping
    Point for the form to take (DE p. 228)."""

    took_effect: bool
    total: int | None
    fatigue: int
    harms: list[spell_effects.Harm]
    said: str
    lines: list[str] = field(default_factory=list)
    botch_zeros: int = 0
    #: The Casting Total's roll, as the standard roll card keeps it.
    roll: roll_record.Roll | None = None


def botch_dice(saga: Saga | None, casting_: Casting) -> int:
    """The casting roll's botch dice: one, more in a foreign aura, fewer for
    Mastery and the caster's Virtues (DE pp. 82, 183, 225, 411)."""
    magus = casting_.magus
    return casting.botch_dice(
        saga=saga,
        magus=magus,
        aura=casting_.aura,
        aura_realm=casting_.aura_realm,
        mastery=casting_.known.mastery_score if casting_.known is not None else 0,
        virtues_flaws=magus.virtues_flaws,
    )


def _record(
    c: Casting, die: dice.DieResult | None, total: int, divisor: int = 1
) -> roll_record.Roll:
    """The casting's roll as the standard card keeps it, its verdict to
    come once the total is read against the level."""
    return roll_record.Roll(
        who=c.magus.name,
        what=c.name,
        terms=roll_record.terms_of(c.score),
        score=int(c.score.total),
        die=die,
        total=total,
        divisor=divisor,
        multiplier=roll_record.multiplier_of(c.score),
        against=c.level,
    )


def _total(
    saga: Saga | None, c: Casting, rng: random.Random, lines: list[str]
) -> tuple[int | None, int, roll_record.Roll]:
    """The Casting Total, the Fatigue it costs and its roll; on a botch,
    None and the zeros on the botch dice."""
    if c.spontaneous and not c.fatiguing:
        total = casting.spontaneous_total(c.score)
        roll = _record(c, None, total, divisor=5)
        lines.append(roll_record.casting_line(roll))
        return total, 0, roll
    dice.rolling(rng, whose(c.magus.name, "Casting Total"))
    die = dice.stress_die(rng, botch_dice(saga, c), saga=saga)
    if die.botched:
        lines.append(f"Casting: a botch ({die.botches} on the botch dice)")
        roll = _record(c, die, 0, divisor=2 if c.spontaneous else 1)
        verdict = roll_record.verdict(0, c.level, cast=False, botches=die.botches)
        return None, die.botches, replace(roll, verdict=verdict)
    if c.spontaneous:
        total = casting.spontaneous_total(c.score, die.value)
        roll = _record(c, die, total, divisor=2)
        lines.append(f"{roll_record.casting_line(roll)}; it costs Fatigue")
        return total, 1, roll
    total = casting.casting_total(c.score, die.value)
    roll = _record(c, die, total)
    lines.append(roll_record.casting_line(roll))
    return total, 0, roll


def _roll(
    rng: random.Random,
    saga: Saga | None,
    label: str,
    base: int,
    lines: list[str],
    botch_dice_: int = 1,
    who: str = "",
) -> tuple[int, bool]:
    dice.rolling(rng, whose(who, label) if who else label)
    die = dice.stress_die(rng, botch_dice_, saga=saga)
    if die.botched:
        lines.append(f"{label}: {base:+d} + a botch ({die.botches} on the botch dice)")
        return min(0, base), True
    lines.append(f"{label}: {base:+d} + stress die {die.value} = {base + die.value}")
    return base + die.value, False


def cast(saga: Saga | None, c: Casting, rng: random.Random) -> Cast:
    """Cast `c`: its Casting Total, whether it reaches its level, then
    Penetration or the aim against its target, then its effects there,
    rolled but not applied."""
    lines: list[str] = []
    magus = c.magus
    fatigue = 0
    if casting_virtues.painful(magus):
        fatigue += 1
        lines.append("Painful Magic: a level of pain (DE p. 140).")
    total, cost_or_zeros, roll = _total(saga, c, rng, lines)
    if total is None:
        return Cast(
            False,
            None,
            fatigue,
            [],
            f"{magus.name} botches {c.name}: the storyguide says what goes wrong.",
            lines,
            botch_zeros=cost_or_zeros,
            roll=roll,
        )
    if c.spontaneous:
        cost = _cost(c, cost_or_zeros)
        fatigue += cost
        took = total >= c.level
        roll = replace(
            roll,
            verdict=roll_record.verdict(
                total, c.level, cast=took, cost=roll_record.fatigue_words(cost)
            ),
        )
        if not took:
            return Cast(
                False,
                total,
                fatigue,
                [],
                f"{magus.name}'s spell falls short of level {c.level} ({total}).",
                lines,
                roll=roll,
            )
    else:
        outcome = casting.formulaic_outcome(total, c.level)
        cost = _cost(c, outcome.fatigue)
        fatigue += cost
        roll = replace(
            roll,
            verdict=roll_record.verdict(
                total,
                c.level,
                cast=outcome.cast,
                cost=roll_record.fatigue_words(cost),
            ),
        )
        if not outcome.cast:
            lines.append(
                "More than 10 short: it fails, and costs Fatigue all the same."
            )
            return Cast(
                False,
                total,
                fatigue,
                [],
                f"{magus.name} fails to cast {c.name}: {total} against level "
                f"{c.level}.",
                lines,
                roll=roll,
            )
        if outcome.fatigue:
            lines.append("Short of the level: it costs Fatigue.")
    target = c.target
    if target is None:
        return Cast(
            True,
            total,
            fatigue,
            [],
            f"{magus.name} casts {c.name}: {total} against level {c.level}.",
            lines,
            roll=roll,
        )
    if c.aimed:
        missed = _aim(saga, c, target, rng, lines)
        if missed:
            return Cast(False, total, fatigue, [], missed, lines, roll=roll)
    else:
        pierce = penetration.penetration_total(
            total, int(c.penetration.total), c.level, magus.virtues_flaws
        )
        resistance = target.resistance
        if (
            resistance
            and c.spell is not None
            and magic_combat.resists_doubly(target.character, c.spell.id)
        ):
            resistance *= 2
            lines.append(
                f"{target.name} has mastered {c.spell.name} with Magic Resistance: "
                "doubled against it (DE p. 226)."
            )
        lines.append(f"Penetration {pierce} against {against(resistance)}")
        if not penetration.penetrates(pierce, resistance):
            return Cast(
                False,
                total,
                fatigue,
                [],
                f"{target.name} resists {c.name} (Penetration {pierce} against "
                f"{resistance}).",
                lines,
                roll=roll,
            )
    harms = _effects(saga, c, target, rng, lines)
    told = "; ".join(f"{target.name} {harm.text}" for harm in harms)
    said = f"{c.name} takes {target.name}" + (f": {told}." if told else ".")
    return Cast(True, total, fatigue, harms, said, lines, roll=roll)


def _cost(c: Casting, levels: int) -> int:
    """The Fatigue levels `levels` cost the caster, after their Virtues
    and Flaws (Enfeebled, Withstand Casting, Mythic Blood...)."""
    kind = "spontaneous" if c.spontaneous else "formulaic"
    return casting.fatigue_levels(levels, c.magus.virtues_flaws, kind)


def against(resistance: int | None) -> str:
    """A Magic Resistance as the working says it."""
    return (
        "no Magic Resistance"
        if resistance is None
        else f"Magic Resistance {resistance}"
    )


def _aim(
    saga: Saga | None, c: Casting, target: Target, rng: random.Random, lines: list[str]
) -> str:
    """The aim of an indirect spell: Perception + Finesse + stress die
    against Defence + stress die (DE p. 223). Why it missed, or ""."""
    lines.append(f"{c.name} is aimed: Magic Resistance doesn't stop it (DE p. 223).")
    abilities = magic_combat.mastery_abilities(c.known)
    precise = abilities.get(casting.PRECISE_CASTING, 0)
    aim = int(magic_combat.aiming(c.magus, precise=precise).total)
    hit, botched = _roll(
        rng,
        saga,
        "Aiming",
        aim,
        lines,
        magic_combat.aim_botch_dice(precise),
        c.magus.name,
    )
    guard, _ = _roll(rng, saga, "Defence", target.defence, lines, who=target.name)
    if botched:
        return (
            f"{c.magus.name} botches the aim of {c.name}: the storyguide says "
            "what it strikes instead."
        )
    if hit <= guard:
        return f"{c.name} misses {target.name}."
    return ""


def _effects(
    saga: Saga | None, c: Casting, target: Target, rng: random.Random, lines: list[str]
) -> list[spell_effects.Harm]:
    """What the spell's own effects would do to the target (a spontaneous
    spell has none the app knows)."""
    if c.spell is None or not c.spell.effects:
        return []
    return spell_effects.resolve(
        list(c.spell.effects),
        spell_effects.Landing(
            spell=c.name,
            form=c.form,
            target=target.name,
            size=target.size,
            soak=target.soak,
            form_bonus=target.form_bonus,
            roll=lambda label, base, who: _roll(rng, saga, label, base, lines, who=who)[
                0
            ],
            lines=lines,
            leaves=c.leaves,
            armour=target.armour,
        ),
    )
