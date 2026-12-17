"""Casting totals, Penetration and Magical Defenses for the non-Hermetic
traditions.

A tradition's ways of casting are data on its catalog record
(TraditionDef.casting, each a CastingRule), so one set of functions
works every tradition out:

    Casting Score = the scores the kind uses + Characteristic
                    + any added Abilities + the aura's modifier
                    + vis (per pawn)
    Casting Total = (Casting Score + die) / divisor, rounded down

- Kinds (KINDS, a Strategy registry): an art_pair adds a Technique and
  a Form, an ability kind one Ability, a rune kind the lowest rune the
  script uses.
- The total is rolled against the effect's level or Ease Factor; up to
  `failure_margin` short it still works, for a Fatigue level, and further
  short it fails (with the Fatigue still spent when there is a margin).
- An Ability whose magnitude is its score casts as a spell of 5 x score.
- Penetration Total = Casting Total + Penetration bonus - level, as for
  Hermetic magic.
- The aura's modifier is the realm table's for the tradition's realm.
- A magus may use Rego for a Goetic Art and Vim for the Realm Lore in a
  Goetic Art's total, when they are better (rules.hybrid_magic).

Magical Defenses: each of the tradition's Arts or Abilities may give one,
against its specialty. The bonus is a hedge Art's score / 5 (round up)
or a Supernatural Ability's score; Greater Magical Defenses doubles it,
No Magical Defenses takes them all. They never add up: only the best one
against an effect applies.

Rules: Generic Supernatural Ability casting, Limits of Magic and Magical
Defenses, each Hedge Magic tradition's Casting; Ceremony.

No screen uses best_defense(), ability_effect_level(),
leaderless_modifier() yet: they are the rules for screens still to come, and
only the tests call them.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from .. import catalog
from ..models import (
    CastingRule,
    Character,
    DispelRule,
    GroupCasting,
    Saga,
    TraditionDef,
)
from ..models.common import Realm, value_of
from ..models.definitions import CastingKind, DefenseKind
from . import conditions, penetration, realms, roll_engine, scores, stages
from . import hybrid_magic as hybrid
from .breakdown import Breakdown, Line
from .casting import magnitude
from .creation_access import ability_def, traditions_of
from .derived import body_lines
from .roll_engine import RollContext
from .rounding import round_down, round_up
from .scores import effective_ability, limit_ability

SOURCE = (
    "Hedge Magic, Revised Edition, Chapter One: Introduction, Magic Defenses, p. 10"
)
CEREMONY_SOURCE = "Realms of Power: The Divine, Ceremony, pp. 36-37"

GREATER_DEFENSES = "vf_greater_magical_defenses"
NO_DEFENSES = "vf_no_magical_defenses"
THE_GIFT = "vf_the_gift"

#: What each Magical Defense does, B being the bonus.
DEFENSE_EFFECTS: dict[DefenseKind, str] = {
    "Accelerated Expiry": (
        "spells on them end early, Diameter by B rounds, Sun by B hours, "
        "Moon by B days, Year by B weeks (never below the next shorter "
        "duration)"
    ),
    "Alacritous Fortune": "+B to Defense against aimed spells",
    "Confounding Magics": "+B to the caster's Concentration Ease Factor",
    "Immovable Object": (
        "each round, Strength + B - the effect's magnitude + a simple die "
        "against 9 resists control"
    ),
    "Magical Fortitude": "+B to Soak against damaging effects",
    "Strength of Form": (
        "Stamina + B + a simple die against 9 returns them to their own form"
    ),
}


def score(character: Character, name: str, *, season: bool = False) -> int:
    """An Art's or Ability's value in use: its score, its fixed bonus
    (Puissant) and each Condition on it (scores.effective_ability), only
    those lasting the season for `season` work and for what a score
    makes a character (a threshold, a trait)."""
    return effective_ability(character, name, season=season)


def holds(character: Character, name: str) -> bool:
    """Whether the character has the Art or Ability (a score of 0 counts)."""
    return any(a.name == name for a in character.abilities)


def gifted(character: Character) -> bool:
    return any(vf.vf_id == THE_GIFT for vf in character.virtues_flaws)


def _role(tradition: TraditionDef, role: str) -> list[str]:
    found = []
    for name in tradition.abilities:
        entry = ability_def(name)
        if entry is not None and entry.role == role:
            found.append(name)
    return found


def techniques(tradition: TraditionDef, rule: CastingRule) -> list[str]:
    """The rule's Techniques: a hunter's Practice Arts stand as Techniques
    (Against the Dark p. 132)."""
    return (
        rule.techniques or _role(tradition, "Technique") or _role(tradition, "Practice")
    )


def forms(tradition: TraditionDef, rule: CastingRule) -> list[str]:
    """The rule's Forms: a hunter's Foe Arts stand as Forms."""
    return rule.forms or _role(tradition, "Form") or _role(tradition, "Foe")


def rule_scores(tradition: TraditionDef, rule: CastingRule) -> list[str]:
    """The Abilities an ability kind casts with, or the runes."""
    if rule.scores:
        return list(rule.scores)
    if rule.kind == "rune":
        return _role(tradition, "Rune")
    return list(tradition.favored)


# ---------------------------------------------------------------------------
# What the character can cast: one Strategy per kind


@dataclass(frozen=True)
class Casting:
    """One thing the character can cast with a rule: its label ("Give
    Curse", "Healing", "Fehu") and the Arts or Abilities it adds."""

    label: str
    uses: tuple[str, ...]


def _art_pairs(
    character: Character, tradition: TraditionDef, rule: CastingRule
) -> list[Casting]:
    """Every Technique + Form pair whose two Arts the character has. A
    Form of a family ("Foe: Vampire") brings every Form of that family the
    character holds: any Foe Art pairs with any Practice Art (Against the
    Dark p. 132)."""
    return [
        Casting(f"{short_name(t)} {short_name(f)}", (t, f))
        for t in techniques(tradition, rule)
        if holds(character, t)
        for f in held_forms(character, tradition, rule)
    ]


def held_forms(
    character: Character, tradition: TraditionDef, rule: CastingRule
) -> list[str]:
    """The rule's Forms the character has, and the other members he has of
    a Form's family (the part before ": ")."""
    named = forms(tradition, rule)
    families = {f.split(": ", 1)[0] for f in named if ": " in f}
    found = [f for f in named if holds(character, f)]
    for ability in character.abilities:
        family = ability.name.split(": ", 1)[0]
        if ": " in ability.name and family in families and ability.name not in found:
            found.append(ability.name)
    return found


def _abilities(
    character: Character, tradition: TraditionDef, rule: CastingRule
) -> list[Casting]:
    return [
        Casting(name, (name,))
        for name in rule_scores(tradition, rule)
        if holds(character, name)
    ]


def _runes(
    character: Character, tradition: TraditionDef, rule: CastingRule
) -> list[Casting]:
    """The runes held, less any a grave Magical Deficiency bars (Hedge
    Magic RE pp. 122-123)."""
    _, barred = deficient_runes(character)
    return [
        casting
        for casting in _abilities(character, tradition, rule)
        if not any(name.casefold() in barred for name in casting.uses)
    ]


#: Strategy registry: kind -> what the character can cast with it.
KINDS: dict[
    CastingKind, Callable[[Character, TraditionDef, CastingRule], list[Casting]]
] = {
    "art_pair": _art_pairs,
    "ability": _abilities,
    # A song is cast by its own forms (forms.galdor), with its rules on
    # the ground, Duration and bargains, not by Cast a Power.
    "song": _abilities,
    # A rune script uses the lowest of its runes; each held rune is the
    # most a script of it alone can use.
    "rune": _runes,
}


def plain_casting(rule: CastingRule) -> bool:
    """Whether Cast a Power rolls the rule: not a Lab Total, nor a song."""
    return not rule.lab and rule.kind != "song"


def can_cast(character: Character) -> bool:
    """Whether one of the character's traditions has a way of casting
    (not only a Lab Total) for More's Cast a Power."""
    return any(
        plain_casting(rule) for t in traditions_of(character) for rule in t.casting
    )


def castings(
    character: Character, tradition: TraditionDef, rule: CastingRule
) -> list[Casting]:
    return KINDS[rule.kind](character, tradition, rule)


def short_name(name: str) -> str:
    """An Art's name without its tradition's prefix ("Gruagach Give" ->
    "Give", "Elementalist Air" -> "Air")."""
    for prefix in ("Gruagach ", "Elementalist "):
        if name.startswith(prefix):
            return name.removeprefix(prefix)
    return name


# ---------------------------------------------------------------------------
# Scores and totals


def characteristic_for(rule: CastingRule, uses: Sequence[str]) -> str:
    """The Characteristic a casting adds: the rule's, or the one named for
    the first Art or Ability it uses."""
    for name in uses:
        if name in rule.characteristics:
            return rule.characteristics[name]
    return rule.characteristic


#: The Ability a sahir summons with, whose realm is his own to have.
SIHR = "Sihr"

#: What a version of Sihr in another realm changes in the bargain (The
#: Cradle and the Crescent p. 47; its Summoning Total reads the aura by that
#: realm, DE p. 545).
SIHR_VERSIONS: dict[Realm, str] = {
    "Faerie": (
        "Bargaining adds his best good Reputation and takes off his worst bad "
        "one; no other bad Reputation counts against the Ease Factor."
    ),
    "Divine": (
        "No foreign aura takes from his Summoning Total, but he can offer no "
        "vis: the Bargaining Ease Factor is always up by twice the magnitude "
        "of the jinni's Might."
    ),
    "Infernal": (
        "A failed bargain doesn't free the jinni: he can hold it and try "
        "again for a Fatigue level each, the Ease Factor down 1 after a day, "
        "2 after a season and 3 after a year."
    ),
}


#: The other summoning arts a sahir may roll in place of Sihr that belong
#: to a realm of their own (The Cradle and the Crescent pp. 31-32). (Spirit)
#: Summoning has Faerie and Magic versions too (Realms of Power: Magic p.
#: 110); the Infernal is the usual.
SUMMONING_REALMS: dict[str, str] = {
    "(Faerie) Summoning": realms.FAERIE,
    "(Magic) Summoning": realms.HERMETIC,
    "Summoning": realms.INFERNAL,
}


def _own_realm(
    character: Character,
    tradition: TraditionDef,
    rule: CastingRule | None,
    uses: Sequence[str],
) -> str:
    """The realm of what a casting rolls: the tradition's, for a roll of
    Sihr the sahir's own version of it, or a summoning art's own. The book
    aligns only Sihr, so the Solomonic arts stay the tradition's."""
    held = {a.name for a in character.abilities}
    named = rule.scores if rule is not None else ()
    for name in uses or [s for s in named if s in held]:
        if name == SIHR and character.sihr_realm:
            return character.sihr_realm
        if name in SUMMONING_REALMS:
            return SUMMONING_REALMS[name]
    return tradition.realm


def power_realm(
    character: Character,
    tradition: TraditionDef,
    rule: CastingRule | None,
    uses: Sequence[str] = (),
    *,
    aura: int = 0,
    aura_realm: str = realms.HERMETIC,
) -> str:
    """The realm a casting's aura is read for. Yatu Magic treats all the
    sahir's effects as Magic or Faerie, whichever suits the aura best (The
    Cradle and the Crescent pp. 30-31); the books don't say what it does
    to an aligned Sihr, so its own realm is one more to choose from."""
    own = _own_realm(character, tradition, rule, uses)
    if tradition.outside_magic and aura_realm != realms.HERMETIC:
        own = tradition.outside_magic
    if not any(vf.vf_id == realms.YATU_MAGIC for vf in character.virtues_flaws):
        return own
    return max(
        (own, realms.HERMETIC, realms.FAERIE),
        key=lambda realm: realms.aura_modifier(realm, aura_realm, aura),
    )


def ability_realm(
    character: Character,
    name: str,
    *,
    aura: int = 0,
    aura_realm: str = realms.HERMETIC,
) -> str | None:
    """The realm a hedge Art or Ability is read for when rolled on its own,
    as a casting reads it, or None when none of the character's traditions
    holds it."""
    for tradition in traditions_of(character):
        if name in tradition.abilities:
            return power_realm(
                character, tradition, None, (name,), aura=aura, aura_realm=aura_realm
            )
    return None


def aura_modifier(
    tradition: TraditionDef, aura: int, aura_realm: str, realm: str = ""
) -> int:
    """What the aura does; `realm` in place of the tradition's own."""
    return realms.aura_modifier(realm or tradition.realm, aura_realm, aura)


def casting_score(
    character: Character,
    tradition: TraditionDef,
    rule: CastingRule,
    uses: Sequence[str],
    *,
    aura: int = 0,
    aura_realm: str = realms.HERMETIC,
    vis_pawns: int = 0,
    saga: Saga | None,
) -> Breakdown:
    """The Casting Score (or a lab rule's Lab Total), with its terms
    (HEDGE_CASTING lists them). A rune script counts only the lowest of
    its runes; a bound being adds its bond's bonus to the totals it
    applies to."""
    context = RollContext(roller=character, saga=saga, aura=aura, aura_realm=aura_realm)
    cast = _HedgeCast(tradition, rule, tuple(uses), vis_pawns)
    return roll_engine.run(HEDGE_CASTING, context, cast)


@dataclass(frozen=True)
class _HedgeCast:
    """A hedge casting's own inputs: the tradition, its rule, the Arts or
    Abilities used and the pawns of vis."""

    tradition: TraditionDef
    rule: CastingRule
    uses: tuple[str, ...]
    vis_pawns: int


def _with_conditions(
    character: Character, line: Line, name: str, *, season: bool
) -> list[Line]:
    """A score's line without the Conditions on `name`, then each of them
    on its own line (ADR 0002), only those lasting the season for a Lab
    Total. A Hermetic Art used in its place (Rego for a Goetic Art) is
    read as it is, with no hedge Condition in it, and so is an Ability
    the character can't use, which no Condition changes."""
    if line.source == hybrid.GOETIC_SOURCE or not scores.usable(character, name):
        return [line]
    held = scores.condition_parts(
        character,
        "ability_score_effective",
        name,
        scores.held_conditions(character, season=season),
    )
    if not held:
        return [line]
    own = (line.amount or 0) - sum(amount for _, amount in held)
    return [
        Line(line.label, amount=own, source=line.source),
        *(Line(n, amount=a, source=conditions.KIND) for n, a in held),
    ]


def _score_lines(context: RollContext, cast: _HedgeCast) -> list[Line]:
    """The Arts or Abilities the casting uses, the lowest rune alone for a
    script, with their Conditions; a score the rule caps is capped with
    its Conditions in it, as one line."""
    character, rule, uses = context.roller, cast.rule, cast.uses
    season = rule.lab
    if rule.kind == "rune":
        low = min(uses, key=lambda name: score(character, name, season=season))
        label = low if len(uses) == 1 else f"{low} (lowest rune)"
        line = Line(label, amount=score(character, low, season=season), source=SOURCE)
        return _with_conditions(character, line, low, season=season)
    lines: list[Line] = []
    for name in uses:
        used = _used(character, name, season=season)
        capped = _capped(character, rule, used, saga=context.saga)
        if capped is not used:
            lines.append(capped)
        else:
            lines += _with_conditions(character, used, name, season=season)
    return lines


def _characteristic_lines(context: RollContext, cast: _HedgeCast) -> list[Line]:
    """The Characteristic, the Abilities the rule adds, and the best of
    the rule's choices."""
    character, rule = context.roller, cast.rule
    season = rule.lab
    lines: list[Line] = []
    characteristic = characteristic_for(rule, cast.uses)
    if characteristic:
        value = getattr(character.characteristics, characteristic.lower(), 0)
        lines.append(Line(characteristic, amount=value, source=SOURCE))
    for name in rule.adds:
        line = Line(name, amount=score(character, name, season=season), source=SOURCE)
        lines += _with_conditions(character, line, name, season=season)
    if rule.best_of:
        found = [_used(character, name, season=season) for name in rule.best_of]
        best = max(found, key=lambda line: line.amount or 0)
        name = next(
            n for n, line in zip(rule.best_of, found, strict=True) if line is best
        )
        lines += _with_conditions(character, best, name, season=season)
    return lines


#: The vitki's Virtue that halves a script's casting penalties.
MASTERED_RUNE = "vf_mastered_rune"
MASTERED_RUNE_SOURCE = "Hedge Magic, Revised Edition, Mastered Rune, p. 121"
MASTERED_RUNE_BOTCH_DICE = 3


def _body_lines(context: RollContext, cast: _HedgeCast) -> list[Line]:
    """Wounds and Fatigue on a casting roll (DE pp. 403-404; Hedge Magic
    RE has no exception); none on a Lab Total. A script with a Mastered
    Rune halves them (Hedge Magic RE p. 121), the penalty rounded toward
    none."""
    if cast.rule.lab:
        return []
    character = context.roller
    halved = cast.rule.kind == "rune" and _mastered(character, cast.uses)
    lines = body_lines(character, halved=halved)
    if halved:
        return [replace(line, source=MASTERED_RUNE_SOURCE) for line in lines]
    return lines


def _mastered(character: Character, uses: Sequence[str]) -> bool:
    """Whether the vitki has mastered a rune the script uses."""
    return any(
        vf.vf_id == MASTERED_RUNE and vf.params.get("rune", "") in uses
        for vf in character.virtues_flaws
    )


MINOR_DEFICIENCY = "vf_minor_magical_deficiency"
MAJOR_DEFICIENCY = "vf_major_magical_deficiency"
DEFICIENCY_SOURCE = "Hedge Magic, Revised Edition, Magical Deficiency, pp. 122-123"
#: The most runes each Flaw names in its grave form, the rune unusable;
#: more (three for the Minor, an aett for the Major) halve a script.
_GRAVE_AT_MOST = {MINOR_DEFICIENCY: 1, MAJOR_DEFICIENCY: 3}


#: What a Runes count the book doesn't give is refused with, and the
#: counts each Flaw allows: its grave form's and its halving form's.
_DEFICIENCY_COUNTS = {
    MINOR_DEFICIENCY: (
        (1, 3),
        "A Minor names one rune or three (Hedge Magic RE p. 123).",
    ),
    MAJOR_DEFICIENCY: (
        (3, 8),
        "A Major names three runes or an aett's eight (Hedge Magic RE pp. 122-123).",
    ),
}


def _named_runes(typed: str, runes: set[str]) -> set[str]:
    """The runes among the words typed, casefolded."""
    return {word.casefold() for word in re.findall(r"[^\W\d_]+", typed)} & runes


def _vitkir_runes() -> set[str]:
    vitkir = catalog.load_tradition_catalog_by_id()["trad_vitkir"]
    return {
        name.casefold()
        for rule in vitkir.casting
        if rule.kind == "rune"
        for name in rule_scores(vitkir, rule)
    }


def deficiency_refusal(vf_id: str, params: dict[str, str]) -> str:
    """Why a Magical Deficiency's Runes can't be kept ("" if they can): a
    count of runes the book gives neither form for."""
    if vf_id not in _DEFICIENCY_COUNTS:
        return ""
    counts, refusal = _DEFICIENCY_COUNTS[vf_id]
    named = _named_runes(params.get("runes", ""), _vitkir_runes())
    return "" if len(named) in counts else refusal


def deficient_runes(character: Character) -> tuple[set[str], set[str]]:
    """The runes, casefolded, that halve a script and those the vitki
    can't use at all (Hedge Magic RE pp. 122-123)."""
    runes = {
        name.casefold()
        for tradition in traditions_of(character)
        for rule in tradition.casting
        if rule.kind == "rune"
        for name in rule_scores(tradition, rule)
    }
    halved: set[str] = set()
    barred: set[str] = set()
    for vf in character.virtues_flaws:
        most = _GRAVE_AT_MOST.get(vf.vf_id)
        if most is None:
            continue
        named = _named_runes(vf.params.get("runes", ""), runes)
        (barred if len(named) <= most else halved).update(named)
    return halved, barred


def _deficiency_lines(context: RollContext, cast: _HedgeCast) -> list[Line]:
    """A script holding a deficient rune casts at half, once however many
    it holds; a Lab Total isn't halved."""
    if cast.rule.lab or cast.rule.kind != "rune":
        return []
    halved, _ = deficient_runes(context.roller)
    held = [name for name in cast.uses if name.casefold() in halved]
    if not held:
        return []
    return [
        Line(
            f"Magical Deficiency ({held[0]})", multiplier=0.5, source=DEFICIENCY_SOURCE
        )
    ]


def _aura_lines(context: RollContext, cast: _HedgeCast) -> list[Line]:
    """The aura, read for the realm of what the casting rolls."""
    character, aura, aura_realm = context.roller, context.aura, context.aura_realm
    realm = power_realm(
        character,
        cast.tradition,
        cast.rule,
        cast.uses,
        aura=aura,
        aura_realm=aura_realm,
    )
    return [
        Line(
            f"Aura ({aura_realm} {aura})",
            amount=aura_modifier(cast.tradition, aura, aura_realm, realm),
            source=realms.SOURCE,
        )
    ]


def _bound_lines(context: RollContext, cast: _HedgeCast) -> list[Line]:
    """Each bound being's bonus to the totals its bond applies to."""
    applies = "lab" if cast.rule.lab else "casting"
    return [
        Line(f"{being.name} (bound)", amount=being.bonus, source=SOURCE)
        for being in context.roller.bound_beings
        if being.tradition == cast.tradition.id and being.applies_to == applies
    ]


def _vis_lines(_context: RollContext, cast: _HedgeCast) -> list[Line]:
    if not cast.vis_pawns:
        return []
    return [
        Line(
            f"{cast.vis_pawns} pawns of vis",
            amount=cast.rule.vis_per_pawn * cast.vis_pawns,
            source=SOURCE,
        )
    ]


#: A hedge casting's sources, in the order its Breakdown lists them.
HEDGE_CASTING = roll_engine.RollKind[_HedgeCast](
    "Hedge casting",
    sources=(
        _score_lines,
        _characteristic_lines,
        _body_lines,
        _aura_lines,
        _bound_lines,
        _vis_lines,
        _deficiency_lines,
    ),
)


def _capped(
    character: Character, rule: CastingRule, line: Line, *, saga: Saga | None
) -> Line:
    """A score no higher than the Ability that caps the rule's scores."""
    if not rule.capped_by:
        return line
    cap = limit_ability(character, rule.capped_by, saga=saga)
    if (line.amount or 0) <= cap:
        return line
    return Line(f"{line.label} (capped by {rule.capped_by})", amount=cap, source=SOURCE)


def _used(character: Character, name: str, *, season: bool = False) -> Line:
    """An Art or Ability a casting adds, or the Hermetic Art a magus may
    use in its place (Rego for a Goetic Art, Vim for a Realm Lore)."""
    own = Line(name, amount=score(character, name, season=season), source=SOURCE)
    instead = hybrid.goetic_substitute(character, name)
    if instead is None:
        return own
    label, amount = instead
    return Line(label, amount=amount, source=hybrid.GOETIC_SOURCE)


def casting_total(
    rule: CastingRule,
    casting_score: int,
    die: int = 0,
    *,
    carries: Sequence[Line] = (),
) -> int:
    """(Casting Score + die) / divisor, rounded down unless the rule rounds
    up, then the stages the score's multiplier lines (`carries`) make, each
    on its own (below 1 halves, rounded down; above 1 increases, rounded
    up: rules.stages); a lab rule adds no die."""
    if rule.lab or rule.die == "none":
        die = 0
    rounding = round_up if rule.rounds_up else round_down
    return stages.finished(
        casting_score + die,
        [
            stages.divide(f"Divided by {rule.divisor}", rule.divisor, rounding),
            *stages.from_lines(carries),
        ],
    )


@dataclass(frozen=True)
class Outcome:
    works: bool
    #: Whether it costs a Fatigue level (its own cost aside).
    fatigue: bool


def outcome(rule: CastingRule, total: int, level: int) -> Outcome:
    """Whether a total casts an effect of `level` (or Ease Factor)."""
    short = level - total
    if short <= 0:
        return Outcome(True, False)
    if rule.failure_margin:
        return Outcome(short <= rule.failure_margin, True)
    return Outcome(False, False)


def equivalent_level(rule: CastingRule, uses_score: int) -> int | None:
    """The level a Supernatural Ability's effect counts as (5 x score),
    or None when the effect has its own level."""
    return 5 * uses_score if rule.magnitude_is_score else None


def vis_cap(
    character: Character,
    tradition: TraditionDef,
    rule: CastingRule,
    uses: Sequence[str],
    *,
    saga: Saga | None,
) -> int:
    """The most pawns of vis one casting may use: each Art's score added
    up (the Hermetic rule), the score used, or the sum of the tradition's
    Forms, Puissant counted as the saga's setting says. 0 when it can't use
    vis (an unGifted member, where the rule says so)."""
    if rule.vis_cap == "none" or (not rule.ungifted_vis and not gifted(character)):
        return 0

    def cap(name: str) -> int:
        return limit_ability(character, name, saga=saga)

    if rule.vis_cap == "forms":
        return sum(cap(f) for f in forms(tradition, rule))
    values = [cap(name) for name in uses]
    if rule.vis_cap == "score":
        return min(values) if rule.kind == "rune" else max(values)
    return sum(values)


def penetration_bonus(character: Character) -> int:
    """The Penetration bonus with no Arcane Connection."""
    return int(penetration.penetration_bonus(character).total)


def penetration_total(
    character: Character, casting_total: int, level: int, bonus: int
) -> int:
    return penetration.penetration_total(casting_total, bonus, level, character)


def botch_dice(
    tradition: TraditionDef,
    rule: CastingRule,
    *,
    level: int = 0,
    vis_pawns: int = 0,
    aura: int = 0,
    aura_realm: str = realms.HERMETIC,
    in_regio: bool = False,
    realm: str = "",
    character: Character,
    uses: Sequence[str] = (),
) -> int:
    """How many botch dice a stressed casting with the rule rolls when its
    die shows 0: none for a lab total or a rule without a stress die. Most
    traditions botch as Hermetic magi do (Hedge Magic RE pp. 60, 71, 85,
    126; Rival Magic pp. 25, 65, 115): one die, one a pawn of vis, and a
    point a point of another realm's aura, twice that in a regio (DE p.
    227). An Amazon rite rolls its magnitude + the aura (Rival Magic p.
    25). The rule's own extra dice add to either (Wildfire's two, Rival
    Magic p. 104). The `character`'s Virtues, Flaws and Conditions that
    change a casting's botch dice (Cautious Sorcerer, Careless Sorcerer,
    Weird Magic, which a tradition lists as its own: Hedge Magic RE pp.
    36, 58, 83, 121) then count as they do for a magus, and a script
    that `uses` a rune the vitki has mastered rolls three fewer, never
    below one (Hedge Magic RE p. 121)."""
    if rule.lab or rule.die != "stress" or rule.botch == "none":
        return 0
    terms = _HedgeBotch(
        tradition, rule, level, vis_pawns, aura, aura_realm, in_regio, realm
    )
    dice = roll_engine.count_dice(HEDGE_BOTCH_DICE, None, terms)
    if rule.kind == "rune" and _mastered(character, uses):
        dice = scores.with_botch_change(dice, -MASTERED_RUNE_BOTCH_DICE)
    change, _ = scores.botch_dice_change(character, ("casting",))
    return scores.with_botch_change(dice, change)


@dataclass(frozen=True)
class _HedgeBotch:
    """What a hedge casting's botch dice are counted from, before the
    caster's own Virtues and Flaws."""

    tradition: TraditionDef
    rule: CastingRule
    level: int
    vis_pawns: int
    aura: int
    aura_realm: str
    in_regio: bool
    realm: str


def _rule_dice(_context: roll_engine.RollContext | None, terms: _HedgeBotch) -> int:
    """The rule's own count: its magnitude and the aura for an Amazon rite,
    or one die and one a pawn of vis."""
    if terms.rule.botch == "magnitude":
        return magnitude(terms.level) + max(terms.aura, 0)
    return 1 + terms.vis_pawns


def _aura_dice(_context: roll_engine.RollContext | None, terms: _HedgeBotch) -> int:
    """Another realm's aura, a die a point, twice that in a regio (an
    Amazon rite counts its aura in its own count)."""
    if terms.rule.botch == "magnitude":
        return 0
    realm = terms.realm or terms.tradition.realm
    return realms.extra_botch_dice(
        realm, terms.aura_realm, terms.aura, in_regio=terms.in_regio
    )


def _extra_dice(_context: roll_engine.RollContext | None, terms: _HedgeBotch) -> int:
    """The extra dice the tradition's rule names for every casting."""
    return terms.rule.botch_extra


#: The botch dice a hedge casting rolls before the caster's Virtues,
#: Flaws and Conditions change them (botch_dice).
HEDGE_BOTCH_DICE = roll_engine.BotchKind[_HedgeBotch](
    "Hedge casting botch dice", sources=(_rule_dice, _aura_dice, _extra_dice)
)


# ---------------------------------------------------------------------------
# Magical Defenses


@dataclass(frozen=True)
class DefenseRow:
    """A Magical Defense the character has: the Art or Ability giving it,
    the kind, what it works against, and its bonus."""

    source: str
    kind: str
    against: str
    bonus: int

    @property
    def effect(self) -> str:
        return value_of(DEFENSE_EFFECTS, self.kind).replace("B", str(self.bonus))


def defense_bonus(character: Character, name: str) -> int:
    """A hedge Art's score / 5 (round up), or a Supernatural Ability's
    score."""
    value = score(character, name)
    entry = ability_def(name)
    if entry is not None and entry.category == "Hedge Art":
        return round_up(value / 5)
    return value


def magical_defenses(character: Character, tradition: TraditionDef) -> list[DefenseRow]:
    """The tradition's Magical Defenses the character has: one per Art or
    Ability they hold, doubled by Greater Magical Defenses, none with No
    Magical Defenses."""
    held = {vf.vf_id for vf in character.virtues_flaws}
    if NO_DEFENSES in held:
        return []
    factor = 2 if GREATER_DEFENSES in held else 1
    return [
        DefenseRow(name, d.kind, d.against, factor * defense_bonus(character, name))
        for name, d in tradition.defenses.items()
        if holds(character, name)
    ]


def best_defense(rows: Sequence[DefenseRow], kind: str) -> DefenseRow | None:
    """The best of one kind (defenses never add up)."""
    found = [r for r in rows if r.kind == kind]
    return max(found, key=lambda r: r.bonus) if found else None


# ---------------------------------------------------------------------------
# Active dispelling and group casting


def dispel_needs(rule: DispelRule, effect_level: int) -> int:
    """What the dispelling must reach to end an effect of `effect_level`."""
    return rule.multiple * effect_level


def dispels(rule: DispelRule, total: int, effect_level: int) -> bool:
    return total >= dispel_needs(rule, effect_level)


def ability_effect_level(ability_score: int) -> int:
    """A Supernatural Ability's effect counts as a spell of 5 x its score
    when something dispels it."""
    return 5 * ability_score


def most_helpers(
    group: GroupCasting,
    *,
    aura: int = 0,
    aura_realm: str = realms.HERMETIC,
    leader_ceremony: int = 0,
) -> int:
    """How many helpers count: the aura's strength, the leader's Ceremony,
    or a fixed number. A sabbat's cap is the Magic aura at its site, so
    another realm's aura lets no one help (Hedge Magic RE pp. 45-46)."""
    if group.most == "aura":
        return max(aura, 0) if aura_realm == realms.HERMETIC else 0
    if group.most == "Ceremony":
        return max(leader_ceremony, 0)
    return int(group.most)


def group_bonus(
    group: GroupCasting,
    helpers: Sequence[int],
    *,
    aura: int = 0,
    aura_realm: str = realms.HERMETIC,
    leader_ceremony: int = 0,
) -> int:
    """What the helpers add to the focus's total. With Ceremony each
    counted helper adds their own Characteristic + score (`helpers`, best
    first); with a number, each adds that number."""
    counted = sorted(helpers, reverse=True)[
        : most_helpers(
            group, aura=aura, aura_realm=aura_realm, leader_ceremony=leader_ceremony
        )
    ]
    if group.helper == "Ceremony":
        return sum(counted)
    return int(group.helper) * len(counted)


def leaderless_modifier(ceremony_scores: Sequence[int]) -> int:
    """Ceremony without a leader: the sum of everyone's Ceremony less the
    number taking part (it may be negative)."""
    return sum(ceremony_scores) - len(ceremony_scores)
