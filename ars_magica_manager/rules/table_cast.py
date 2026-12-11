"""A spell cast at the table, outside a fight (forms.cast_spell): the
Casting Total, then Penetration against the target's Magic Resistance or,
for an indirect spell, the aim against its Defence, then what the spell's
effects would do where they land (rules.spell_effects). Nothing here
changes the saga: the caster's Fatigue, a botch's zeros (its Warping, DE
p. 228) and the effects are returned, for the form to take or to leave for
the storyguide.

A Formulaic spell's Casting Total is its Casting Score + a simple die
when the magus is calm, a stress die under pressure; a mastered spell
always rolls a stress die, with no botch dice when calm (DE pp. 213,
225). One short of its level by 10 or less is still cast, for a Fatigue
level, and one further short fails but costs the level all the same (DE
p. 213). A
Spontaneous spell's is (score + stress die) / 2 for a Fatigue level, or
score / 5 with no die and no Fatigue, and it takes effect only at or above
the level declared (DE p. 214). A botched die makes the Casting Total 0,
read against the level as any total for whether the spell is cast and its
Fatigue (DE pp. 213, 227); in general it still goes off, as the
storyguide decides, so no Penetration or effects are rolled for it. The
caster's Virtues and Flaws change
those levels (casting.fatigue_levels). The Penetration Total is the Casting Total
+ the Penetration bonus - the level, and must beat Magic Resistance (DE
pp. 215, 221; the bonus as Errata p. 26, already in the Definitive
Edition). An indirect spell ignores Magic Resistance but is aimed:
Perception + Finesse + stress die against Defence + stress die (DE p.
223). Damage is a stress die + X against Soak + Form Bonus + stress die
(DE p. 394). A target magus may lower their Parma to receive a spell:
concentrating, they suppress it and their Form resistance, which leaves
them no Magic Resistance at all; an unconscious magus can't (DE p. 221).

Pattern: a plain function over a small value (`Casting`), as rules.rituals
does for Cast a Ritual; the effects go through spell_effects' Strategy
table."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, field

from .. import roll_record
from ..models import Character, Combatant, Condition, KnownSpell, Saga, Spell
from ..models.conflicts import CHARACTER_FIGHTER
from . import (
    casting,
    casting_virtues,
    derived,
    dice,
    magic_combat,
    options,
    penetration,
    spell_effects,
)
from .breakdown import Breakdown
from .fight import Fighter, whose

SOURCE = (
    "Ars Magica Definitive Edition, Chapter 7: Hermetic Magic, Formulaic and "
    "Spontaneous spells, pp. 213-214; Penetration, p. 215; Magic Resistance, p. 221; "
    "Aiming, p. 223; Spell Mastery, p. 225; Botches, pp. 227-228; "
    "Spell Damage, p. 394; Chapter Twelve: Realms, Regiones, p. 422; Errata "
    "p. 26; Realms of Power: Magic pp. 16, 22"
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
    #: A magus who lowers their Parma to receive the spell (DE p. 221).
    lowered: bool = False


#: Where a magus suppresses their Parma, and what that leaves.
LOWERED_SOURCE = "DE p. 221"
#: Why an unconscious magus can't lower it.
UNCONSCIOUS_CAN_T_LOWER = (
    "An unconscious magus can't lower their Parma: their Magic Resistance "
    f"stands even against helpful magic ({LOWERED_SOURCE})."
)


def may_lower(character: Character | None) -> bool:
    """Whether `character` has a Parma and Form resistance to lower: a
    Hermetic magus's, as magic_resistance counts it."""
    return character is not None and bool(character.arts)


def why_not_lowered(character: Character | None) -> str | None:
    """Why `character` can't lower their Parma now: an unconscious magus
    may not (DE p. 221). None when they can, or have none to lower."""
    if (
        character is not None
        and may_lower(character)
        and character.fatigue_level == "unconscious"
    ):
        return UNCONSCIOUS_CAN_T_LOWER
    return None


def lowered_note(name: str) -> str:
    """The working's line for a target who lowers their Parma."""
    return (
        f"{name} lowers their Parma: concentrating, they suppress it and their "
        f"Form resistance ({LOWERED_SOURCE})."
    )


def resistance_of(
    saga: Saga,
    character: Character,
    form: str,
    aura: int,
    aura_realm: str,
    *,
    lowered: bool = False,
) -> int | None:
    """A character's Magic Resistance against `form`, the highest it has (they
    don't add): a magus's Form and Parma in the aura, else True Faith, an
    office or relic, or Angelic Might (DE pp. 221, 419-420). None for a
    character with none. A magus who has `lowered` their Parma (may_lower)
    suppresses it and their Form resistance, which "leaves him with no
    Magic Resistance against anything" (DE p. 221): None."""
    if lowered:
        return None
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
    saga: Saga,
    character: Character,
    form: str,
    aura: int,
    aura_realm: str,
    *,
    lowered: bool = False,
) -> Target:
    """A saga character as a target: Soak, Size and Defence against a
    missile from its sheet, as a fight takes them; `lowered`, a magus who
    lowers their Parma to receive the spell."""
    figures = Fighter(
        saga, Combatant(kind=CHARACTER_FIGHTER, ref_id=character.id)
    ).figures()
    # A character's Defence comes from its sheet: never n/a.
    assert figures.missile_defence is not None
    lowered = lowered and may_lower(character)
    return Target(
        character.name,
        resistance_of(saga, character, form, aura, aura_realm, lowered=lowered),
        figures.soak,
        figures.size,
        figures.missile_defence,
        lambda each: derived.form_bonus(character, each),
        character,
        figures.armour,
        lowered,
    )


@dataclass(frozen=True)
class AuraSite:
    """What the place a spell is cast at gives its aura: its kind (an
    aligned Magic aura counts again, RoP: Magic p. 16), whether it is a
    regio level's, where a foreign aura's botch dice double (DE p. 422),
    and a Magic Realm boundary's botch dice there (RoP: Magic p. 22)."""

    kind: str = ""
    in_regio: bool = False
    boundary_dice: int = 0


PLAIN_SITE = AuraSite()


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
    #: Cast under no pressure: a Formulaic spell's simple die, or for a
    #: mastered one a stress die with no botch dice (DE pp. 213, 225).
    calm: bool = False
    site: AuraSite = PLAIN_SITE

    @property
    def mastery(self) -> int:
        """Its Spell Mastery score (0: none, or a Spontaneous spell)."""
        return self.known.mastery_score if self.known is not None else 0

    @property
    def simple_die(self) -> bool:
        """Whether its Casting Total takes a simple die
        (`casting.takes_simple_die`)."""
        return casting.takes_simple_die(
            calm=self.calm, mastery=self.mastery, spontaneous=self.spontaneous
        )


def formulaic(
    magus: Character,
    spell: Spell,
    known: KnownSpell | None,
    *,
    aura: int,
    aura_realm: str,
    site: AuraSite = PLAIN_SITE,
    arcane_connection: str | None = None,
    target: Target | None = None,
    aimed: bool = False,
    leaves: Condition | None = None,
    calm: bool = False,
) -> Casting:
    """A Formulaic spell the magus knows, cast in the aura at the `site`,
    `calm` or under pressure."""
    mastery = known.mastery_score if known is not None else 0
    score = casting.spell_casting_score(
        magus,
        spell,
        aura=aura,
        aura_realm=aura_realm,
        aura_kind=site.kind,
        mastery=mastery,
        mastery_abilities=magic_combat.mastery_abilities(known),
        focus=known is not None and known.in_focus,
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
        leaves=leaves_of(spell, leaves),
        calm=calm,
        site=site,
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
    site: AuraSite = PLAIN_SITE,
    arcane_connection: str | None = None,
    target: Target | None = None,
    aimed: bool = False,
    focus: bool = False,
) -> Casting:
    """A Spontaneous spell of the Arts and level declared, cast in the aura
    at the `site`, as `formulaic`. `focus`: the player says it
    is within the magus's Magical Focus, so its lowest Art counts again in
    the Casting Score, divided with the rest (DE pp. 94, 214)."""
    score = casting.casting_score(
        magus,
        technique,
        form,
        aura=aura,
        aura_realm=aura_realm,
        aura_kind=site.kind,
        spontaneous=True,
        focus=focus,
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
        site=site,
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


def leaves_of(spell: Spell, given: Condition | None) -> Condition:
    """What a Condition `spell` leaves starts from: the spell, its
    Duration, and `given`'s Session and date."""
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
    zeros on the botch dice of a botched Casting Total (a total of 0, DE p.
    227), each a Warping Point for the form to take (DE p. 228)."""

    took_effect: bool
    total: int
    fatigue: int
    harms: list[spell_effects.Harm]
    said: str
    lines: list[str] = field(default_factory=list)
    botch_zeros: int = 0
    #: The Casting Total's roll, as the standard roll card keeps it.
    roll: roll_record.Roll | None = None


def botch_dice(saga: Saga | None, casting_: Casting) -> int:
    """The casting roll's botch dice: one, more in a foreign aura (twice
    that in a regio, DE p. 422) and at a Magic Realm boundary (RoP: Magic
    p. 22), fewer for Mastery and the caster's Virtues (DE pp. 82, 183,
    225, 411); none for a mastered spell cast calmly, even in a foreign
    aura (DE p. 225)."""
    magus = casting_.magus
    return casting.botch_dice(
        saga=saga,
        magus=magus,
        aura=casting_.aura,
        aura_realm=casting_.aura_realm,
        in_regio=casting_.site.in_regio,
        boundary_dice=casting_.site.boundary_dice,
        mastery=casting_.mastery,
        virtues_flaws=magus.virtues_flaws,
        calm=casting_.calm,
    )


def die_named(saga: Saga | None, c: Casting) -> str:
    """The die the Casting Total takes, as the form's line names it: a
    simple die cast calmly (`_die`), or in a saga that rolls simple dice
    only."""
    simple = c.simple_die or options.is_on(saga, "simple_dice_only")
    return dice.SIMPLE if simple else dice.STRESS


def _die(saga: Saga | None, c: Casting, rng: random.Random) -> dice.DieResult:
    """The Casting Total's die: a simple die for a Formulaic spell cast
    calmly, else a stress die, which a mastered spell always rolls (DE pp.
    213-214, 225)."""
    dice.rolling(rng, whose(c.magus.name, "Casting Total"))
    return casting.casting_die(
        rng, simple=c.simple_die, botches=botch_dice(saga, c), saga=saga
    )


def _record(
    c: Casting, die: dice.DieResult | None, total: int, divisor: int = 1
) -> roll_record.Roll:
    """The casting's roll as the standard card keeps it, its verdict to
    come once the total is read against the level."""
    return roll_record.casting_roll(
        c.magus.name, c.name, c.score, die, total, against=c.level, divisor=divisor
    )


@dataclass(frozen=True)
class _Total:
    """A Casting Total, the Fatigue levels a Spontaneous spell's costs, its
    roll, and the zeros on its botch dice (0 unless it botched)."""

    total: int
    levels: int
    roll: roll_record.Roll
    zeros: int = 0


def _total(
    saga: Saga | None, c: Casting, rng: random.Random, lines: list[str]
) -> _Total:
    """The Casting Total and what goes with it. A botch makes it 0, read
    against the level as any total (DE pp. 213, 227)."""
    if c.spontaneous and not c.fatiguing:
        total = casting.spontaneous_total(c.score)
        roll = _record(c, None, total, divisor=5)
        lines.append(roll_record.casting_line(roll))
        return _Total(total, 0, roll)
    die = _die(saga, c, rng)
    levels = 1 if c.spontaneous else 0
    if die.botched:
        lines.append(roll_record.botch_note(die))
        roll = _record(c, die, 0, divisor=2 if c.spontaneous else 1)
        return _Total(0, levels, roll, die.botches)
    if c.spontaneous:
        total = casting.spontaneous_total(c.score, die.value)
        roll = _record(c, die, total, divisor=2)
        lines.append(f"{roll_record.casting_line(roll)}; {roll_record.COSTS_FATIGUE}")
        return _Total(total, levels, roll)
    total = casting.casting_total(c.score, die.value)
    roll = _record(c, die, total)
    lines.append(roll_record.casting_line(roll))
    return _Total(total, levels, roll)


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
    rolled = _total(saga, c, rng, lines)
    total, zeros = rolled.total, rolled.zeros

    def read(took: bool, sentence: str, roll: roll_record.Roll) -> Cast:
        """The casting read against its level alone, before any target: a
        botch's sentence then says the storyguide decides what the spell
        does (DE p. 227)."""
        if zeros:
            sentence = f"{sentence} {roll_record.BOTCHED}"
        return Cast(
            took, total, fatigue, [], sentence, lines, botch_zeros=zeros, roll=roll
        )

    if c.spontaneous:
        cost = _cost(c, rolled.levels)
        fatigue += cost
        took = total >= c.level
        roll = roll_record.casting_verdict(rolled.roll, cast=took, fatigue=cost)
        if not took:
            return read(False, roll_record.short_sentence(roll), roll)
    else:
        outcome = casting.formulaic_outcome(total, c.level)
        cost = _cost(c, outcome.fatigue)
        fatigue += cost
        roll = roll_record.casting_verdict(rolled.roll, cast=outcome.cast, fatigue=cost)
        if not outcome.cast:
            lines.append(roll_record.FAILS_NOTE)
            return read(False, roll_record.failed_sentence(roll), roll)
        if outcome.fatigue:
            lines.append(roll_record.SHORT_NOTE)
    target = c.target
    if target is not None and zeros:
        # A botched spell goes off as the storyguide decides: no
        # Penetration or effects of its own are rolled at its target.
        lines.append(
            f"Botched: what {c.name} does to {target.name} is the storyguide's "
            "(DE p. 227)."
        )
    if target is None or zeros:
        return read(True, roll_record.cast_sentence(roll), roll)
    if c.aimed:
        missed = _aim(saga, c, target, rng, lines)
        if missed:
            return Cast(False, total, fatigue, [], missed, lines, roll=roll)
    else:
        pierce = penetration.penetration_total(
            total, int(c.penetration.total), c.level, magus
        )
        why = resisted(magus, c.spell, c.name, target, pierce, lines)
        if why:
            return Cast(False, total, fatigue, [], why, lines, roll=roll)
    harms, said = landing(saga, c.spell, c.name, c.form, target, c.leaves, rng, lines)
    return Cast(True, total, fatigue, harms, said, lines, roll=roll)


def resisted(
    caster: Character,
    spell: Spell | None,
    name: str,
    target: Target,
    pierce: int,
    lines: list[str],
) -> str:
    """Why `target` resists the spell `name` at Penetration `pierce`; ""
    when it penetrates. A Personal spell on its caster isn't stopped by
    their own Magic Resistance (DE p. 221; Errata p. 26); one mastered
    with Magic Resistance by the target meets it doubled (DE p. 226). A
    target who lowered their Parma resists with what is left (DE p. 221)."""
    if spell is not None and penetration.personal_on_caster(
        spell.range, caster, target.character
    ):
        lines.append(penetration.own_resistance_note(name, caster))
        return ""
    if target.lowered:
        lines.append(lowered_note(target.name))
    resistance = target.resistance
    if (
        resistance
        and spell is not None
        and magic_combat.resists_doubly(target.character, spell.id)
    ):
        resistance *= 2
        lines.append(
            f"{target.name} has mastered {spell.name} with Magic Resistance: "
            "doubled against it (DE p. 226)."
        )
    lines.append(f"Penetration {pierce} against {against(resistance)}")
    if penetration.penetrates(pierce, resistance):
        return ""
    return f"{target.name} resists {name} (Penetration {pierce} against {resistance})."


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


def landing(
    saga: Saga | None,
    spell: Spell | None,
    name: str,
    form: str,
    target: Target,
    leaves: Condition,
    rng: random.Random,
    lines: list[str],
) -> tuple[list[spell_effects.Harm], str]:
    """What the spell's own effects would do to the target it reached (a
    spontaneous spell has none the app knows), and the sentence that says
    so. Cast a Ritual lands a Ritual's the same way."""
    harms = _effects(saga, spell, name, form, target, leaves, rng, lines)
    told = spell_effects.said_of(target.name, harms)
    return harms, f"{name} takes {target.name}" + (f": {told}." if told else ".")


def _effects(
    saga: Saga | None,
    spell: Spell | None,
    name: str,
    form: str,
    target: Target,
    leaves: Condition,
    rng: random.Random,
    lines: list[str],
) -> list[spell_effects.Harm]:
    if spell is None or not spell.effects:
        return []
    return spell_effects.resolve(
        list(spell.effects),
        spell_effects.Landing(
            spell=name,
            form=form,
            target=target.name,
            size=target.size,
            soak=target.soak,
            form_bonus=target.form_bonus,
            roll=lambda label, base, who: _roll(rng, saga, label, base, lines, who=who)[
                0
            ],
            lines=lines,
            leaves=leaves,
            armour=target.armour,
        ),
    )
