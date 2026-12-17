"""Effective Art and Ability scores: the score the xp buys (rules.xp) plus
flat bonuses from Virtues such as Puissant, which add to the score whenever
it is used but are not part of the xp (the sheet's X+Y notation)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Final, Protocol, cast

from .. import catalog
from ..arts import FORMS, TECHNIQUES
from ..models import (
    Ability,
    AbilityDef,
    Character,
    Condition,
    Saga,
    VirtueFlawInstance,
)
from ..models.saga import PuissantLimits
from . import conditions, effects, rounding
from .breakdown import Line

SOURCE = (
    "Ars Magica Definitive Edition, Chapter Three: Characters, Advancement Table, p. 49 "
    "(X+Y(Z): Y is a fixed bonus, usually Puissant, not part of the xp score); "
    "Chapter Four: Virtues and Flaws, Puissant (Ability) and Puissant (Art), "
    "p. 105 (bonus whenever it is used); Chapter Five: Abilities, Abilities "
    "with no score and Specialties, p. 157"
)


def character_source(
    virtues_flaws: Sequence[VirtueFlawInstance],
) -> effects.EffectSource:
    """A character's (or familiar's) Virtues and Flaws as a source for the
    shared effect lookup."""
    return effects.EffectSource(
        "character", virtues_flaws, catalog.load_virtue_flaw_catalog_by_id()
    )


class HasAbilities(Protocol):
    """Anyone with Abilities and Virtues: a character, a familiar or a
    creature."""

    @property
    def abilities(self) -> list[Ability]: ...

    @property
    def virtues_flaws(self) -> list[VirtueFlawInstance]: ...


#: Whoever a bonus is looked up for: a character, familiar or creature
#: (its Virtues and any Conditions on it), or a bare list of Virtues.
Holder = HasAbilities | Sequence[VirtueFlawInstance]


def virtues_of(holder: Holder) -> Sequence[VirtueFlawInstance]:
    """The holder's Virtues and Flaws."""
    if isinstance(holder, Sequence):
        return cast("Sequence[VirtueFlawInstance]", holder)
    return cast("HasAbilities", holder).virtues_flaws


def sources(
    holder: Holder, held: Sequence[Condition] | None = None
) -> list[effects.EffectSource]:
    """Everything that changes a holder's totals: its Virtues and Flaws and
    the Conditions on it (ADR 0002), or only the `held` ones of them when a
    total spans a time some don't last. A bare list of Virtues holds none."""
    found = [character_source(virtues_of(holder))]
    if held is None:
        held = getattr(holder, "conditions", ())
    if held:
        found.append(conditions.source(held))
    return found


def season_sources(holder: Holder) -> list[effects.EffectSource]:
    """What changes a holder's totals for a season's work: its Virtues and
    Flaws and the Conditions that last the season."""
    return sources(holder, conditions.lasting_season(holder))


def effect_names(found: Iterable[effects.Effect]) -> list[str]:
    """What each effect comes from: a Virtue or Flaw as the sheet writes
    it, a Condition by its own name."""
    by_id = catalog.load_virtue_flaw_catalog_by_id()
    return [
        e.name
        if e.kind == conditions.KIND
        else catalog.describe_virtue_flaw(e.instance, by_id)
        for e in found
    ]


def _targeted(holder: Holder, applies_to: str, target: str) -> list[effects.Effect]:
    found = effects.collect(sources(holder), applies_to, target=target)
    # Only targeted bonuses: an untargeted one would raise every score.
    return [e for e in found if e.target is not None]


def _bonus(holder: Holder, applies_to: str, target: str) -> tuple[int, list[str]]:
    found = _targeted(holder, applies_to, target)
    return rounding.round_down(effects.amount_total(found)), effect_names(found)


def condition_parts(
    holder: Holder,
    applies_to: str,
    target: str,
    held: Sequence[Condition] | None = None,
) -> list[tuple[str, int]]:
    """The part of a targeted bonus each Condition on the holder (or each
    `held` one) gives, by name, for a breakdown that shows each Condition
    on its own line."""
    if held is None:
        held = getattr(holder, "conditions", ())
    if not held:
        return []
    found = effects.collect([conditions.source(held)], applies_to, target=target)
    return [
        (e.name, rounding.round_down(e.amount or 0))
        for e in found
        if e.target is not None and e.amount
    ]


def botch_dice_change(
    holder: Holder,
    activities: Sequence[str],
    held: Sequence[Condition] | None = None,
) -> tuple[int, list[str]]:
    """The botch dice the holder's Virtues, Flaws and Conditions (or only
    the `held` ones) add or take away for a roll that is any of
    `activities`, and what they come from."""
    found = [
        e
        for e in effects.collect(sources(holder, held), "botch_dice")
        if e.modifier.activity in (None, *activities)
    ]
    return int(effects.amount_total(found)), effect_names(found)


def with_botch_change(count: int, change: int) -> int:
    """`count` botch dice with a Virtue or Flaw's `change`: never below one
    by itself (Cautious Sorcerer), and none stay none (Careless Sorcerer)."""
    if count <= 0 or not change:
        return count
    return max(1, count + change)


def art_bonus(holder: Holder, art: str) -> tuple[int, list[str]]:
    """The flat bonus to one Art's score whenever it is used, and the
    Virtues and Conditions it comes from."""
    return _bonus(holder, "art_score_effective", art)


def ability_bonus(holder: Holder, ability: str) -> tuple[int, list[str]]:
    """The flat bonus to one Ability's score whenever it is used, and the
    Virtues and Conditions it comes from."""
    bonus, names = _bonus(holder, "ability_score_effective", ability)
    extra = _legacy_bonus(virtues_of(holder), ability)
    return bonus + extra, names + ["Faerie Legacy"] * bool(extra)


#: A Faerie Blood's Ability benefit Faerie Legacy makes stronger: the
#: kind of blood -> (the Ability, how much more).
LEGACY_ABILITIES: dict[str, tuple[str, int]] = {"goblin": ("Stealth", 1)}
#: The kinds of blood whose Legacy adds 1 more to one favoured Ability of
#: the kind they already raise.
LEGACY_FAVORED: dict[str, str] = {"dwarf": "Craft: ", "brownie": "Profession: "}


def _legacy_bonus(virtues_flaws: Sequence[VirtueFlawInstance], ability: str) -> int:
    legacy = next((vf for vf in virtues_flaws if vf.vf_id == "vf_faerie_legacy"), None)
    if legacy is None:
        return 0
    wanted = ability.casefold()
    favored = legacy.params.get("favored", "").casefold()
    for vf in virtues_flaws:
        if vf.vf_id in ("vf_faerie_blood", "vf_strong_faerie_blood"):
            blood = vf.params.get("blood", "").casefold()
            name, more = LEGACY_ABILITIES.get(blood, ("", 0))
            if name.casefold() == wanted:
                return more
            prefix = LEGACY_FAVORED.get(blood, "").casefold()
            if prefix and wanted.startswith(prefix) and favored == wanted:
                return 1
    return 0


def ability_def(name: str) -> AbilityDef | None:
    """The catalog entry an Ability name comes from: its own, or its
    family's ("Area Lore: Rhine" -> "Area Lore: {region}")."""
    for entry in catalog.load_ability_catalog():
        if not entry.parameters:
            if entry.name == name:
                return entry
        elif name.startswith(entry.name.split("{", 1)[0]):
            return entry
    return None


#: Kinds of Ability never used without experience, a saga's own included.
UNTRAINED_NEVER = frozenset({"Supernatural", "Hedge Art"})


def needs_experience(name: str) -> bool:
    """Whether the Ability `name` can't be used without experience in it
    (DE p. 157): an asterisked, Supernatural or hedge one, or one the
    catalog doesn't know."""
    entry = ability_def(name)
    return entry is None or entry.needs_experience or entry.category in UNTRAINED_NEVER


def _held(character: HasAbilities, name: str) -> Ability | None:
    return next((a for a in character.abilities if a.name == name), None)


def ability_score(character: HasAbilities, name: str) -> tuple[int, int]:
    """An Ability's score and its fixed bonus (Puissant, Faerie Legacy) as
    used (DE p. 105). Not held, one anyone may try counts as 0 plus its
    bonus, and one that needs experience is (0, 0) (DE p. 157); one held at
    0, such as a Supernatural Ability a Virtue grants, is used at 0. A
    Condition's change isn't in it, as art_score says."""
    ability = _held(character, name)
    if ability is None and needs_experience(name):
        return 0, 0
    bonus, _ = ability_bonus(character.virtues_flaws, name)
    return (ability.level if ability is not None else 0), bonus


def art_score(magus: Character, art: str) -> tuple[int, int]:
    """An Art's score (0 if unstudied) and its fixed bonus (Puissant), as
    the sheet writes it. A Condition's change to the score isn't in it:
    effective_art adds it, and a breakdown shows it on a line of its own
    (condition_parts)."""
    score = magus.arts.get(art.lower())
    bonus, _ = art_bonus(magus.virtues_flaws, art)
    return (score.level if score else 0), bonus


def held_conditions(
    holder: Holder, *, season: bool = False, days: float | None = None
) -> list[Condition]:
    """The Conditions a roll by `holder` counts: every one it holds, for
    `season` work only those that last the season, or for a roll over an
    interval of `days` those that hold it."""
    if season:
        return conditions.lasting_season(holder)
    if days is not None:
        return conditions.holding(holder, days)
    return list(getattr(holder, "conditions", ()))


def condition_amount(
    holder: Holder,
    applies_to: str,
    target: str,
    *,
    season: bool = False,
    days: float | None = None,
) -> int:
    """What the Conditions a roll counts (held_conditions) add to the Art
    or Ability `target` together."""
    held = held_conditions(holder, season=season, days=days)
    return sum(
        amount for _, amount in condition_parts(holder, applies_to, target, held)
    )


def usable(character: HasAbilities, name: str) -> bool:
    """Whether the character can use the Ability `name` at all: one they
    hold, or one that needs no experience (DE p. 157). A Condition on an
    Ability they can't use changes nothing."""
    return _held(character, name) is not None or not needs_experience(name)


def ability_conditions(
    character: HasAbilities, name: str, *, season: bool = False
) -> list[tuple[str, int]]:
    """Each held Condition's part of effective_ability for `name`, by name,
    for a breakdown that shows each on its own line: none on an Ability
    the character can't use, which no Condition changes."""
    if not usable(character, name):
        return []
    held = held_conditions(character, season=season)
    return condition_parts(character, "ability_score_effective", name, held)


def ability_lines(
    character: HasAbilities, name: str, source: str, *, season: bool = False
) -> list[Line]:
    """The Ability's line, citing `source`, and each Condition on it on a
    line of its own (ADR 0002): together they add up to effective_ability."""
    held = ability_conditions(character, name, season=season)
    own = effective_ability(character, name, season=season) - sum(a for _, a in held)
    return [
        Line(name, amount=own, source=source),
        *(Line(n, amount=a, source=conditions.KIND) for n, a in held),
    ]


def effective_ability(
    character: HasAbilities,
    name: str,
    specialty: str | None = None,
    *,
    season: bool = False,
    days: float | None = None,
) -> int:
    """An Ability's value whenever it is used: its score, its fixed bonuses
    (Puissant, DE p. 105), 1 when `specialty` is the character's own
    (DE p. 157), and each held Condition that changes it (ADR 0002), only
    those lasting the season for `season` work, or holding an interval of
    `days` for a roll over one; an Ability with no score
    as ability_score says, which no Condition makes usable. Every roll and
    total that uses an Ability reads it here; learning, teaching and
    writing about it read learned_level."""
    level, bonus = ability_score(character, name)
    held = _held(character, name)
    wanted = (specialty or "").strip().casefold()
    matches = bool(
        wanted
        and held is not None
        and (held.specialty or "").strip().casefold() == wanted
    )
    changed = (
        condition_amount(
            character, "ability_score_effective", name, season=season, days=days
        )
        if usable(character, name)
        else 0
    )
    return level + bonus + matches + changed


def effective_art(magus: Character, art: str, *, season: bool = False) -> int:
    """An Art's value in every total its score is part of: score plus
    Puissant (DE p. 105), the Art at 0 still taking the bonus, and each
    held Condition that changes it (ADR 0002), only those lasting the
    season for `season` work."""
    changed = condition_amount(magus, "art_score_effective", art, season=season)
    return sum(art_score(magus, art)) + changed


def lowest_art(
    magus: Character, art: str, requisites: Sequence[str], *, season: bool
) -> tuple[str, int]:
    """The Art (among `art` and its same-kind requisites) with the lowest
    score, counting fixed bonuses and Conditions (for `season` work only
    those lasting the season): a lower requisite stands in for its Art
    (DE pp. 311-312)."""
    kind = TECHNIQUES if art in TECHNIQUES else FORMS
    candidates = [art, *(r for r in requisites if r in kind)]
    scored = [(name, effective_art(magus, name, season=season)) for name in candidates]
    return min(scored, key=lambda pair: pair[1])


def score_words(score: int, bonus: int) -> str:
    """A score with its fixed bonus as the sheet writes it: "3+2", "3",
    "3-1"."""
    return f"{score}{bonus:+d}" if bonus else str(score)


#: The saga's settings for Puissant in the limits a score sets: it counts,
#: as in every total but learning, teaching and writing (DE p. 105), or it
#: never does.
COUNTS: Final[PuissantLimits] = "counts"
NEVER: Final[PuissantLimits] = "never"
PUISSANT_LIMITS: dict[PuissantLimits, str] = {
    COUNTS: "Counts",
    NEVER: "Never",
}
#: The Virtues the setting is about; any other fixed bonus (Faerie
#: Legacy, a Faerie Blood) is left as the rulings have it.
PUISSANT_VIRTUES = frozenset({"vf_puissant_ability", "vf_puissant_art"})


def puissant_counts(saga: Saga | None) -> bool:
    """Whether the saga counts Puissant in the limits a score sets."""
    return saga is None or saga.puissant_limits != NEVER


def _puissant_part(
    virtues_flaws: Sequence[VirtueFlawInstance], applies_to: str, target: str
) -> int:
    found = effects.collect(
        [character_source(virtues_flaws)], applies_to, target=target
    )
    return int(
        effects.amount_total(
            [
                e
                for e in found
                if e.target is not None and e.instance.vf_id in PUISSANT_VIRTUES
            ]
        )
    )


def puissant_bonus(character: HasAbilities, name: str) -> int:
    """What a Puissant Ability adds to the Ability `name` (0 without it)."""
    return _puissant_part(character.virtues_flaws, "ability_score_effective", name)


def prerequisite_level(character: HasAbilities, name: str) -> int:
    """The score a prerequisite or threshold reads from the Ability `name`:
    the score with Puissant, which counts in everything but learning,
    teaching and writing about the Ability (DE p. 105), and no other fixed
    bonus; 0 when it isn't held, as Puissant adds to a score, it gives
    none. The saga's setting is for limits, not this."""
    found = _held(character, name)
    if found is None:
        return 0
    return found.level + puissant_bonus(character, name)


def prerequisite_art(magus: Character, art: str) -> int:
    """The score a threshold reads from the Art `art`: the score with
    Puissant, the Art at 0 still taking it (DE p. 105), and no other fixed
    bonus."""
    score = magus.arts.get(art.lower())
    level = score.level if score else 0
    return level + _puissant_part(magus.virtues_flaws, "art_score_effective", art)


def best_prerequisite(character: HasAbilities, names: Iterable[str]) -> int:
    """The best prerequisite_level among an Ability's `names`, such as a
    House Lore under the book's names (Errata p. 54)."""
    return max((prerequisite_level(character, name) for name in names), default=0)


def _limit_parts(
    level: int, bonus: int, puissant: int, saga: Saga | None, other_bonuses: bool
) -> tuple[int, int]:
    """(score, the bonus the limit counts): the bonuses besides Puissant
    where the limit counts them, Puissant unless the saga says Never."""
    other = bonus - puissant
    counted = (other if other_bonuses else 0) + (
        puissant if puissant_counts(saga) else 0
    )
    return level, counted


def _ability_parts(
    character: HasAbilities, name: str, saga: Saga | None, other_bonuses: bool
) -> tuple[int, int]:
    level, bonus = ability_score(character, name)
    puissant = (
        _puissant_part(character.virtues_flaws, "ability_score_effective", name)
        if bonus
        else 0
    )
    return _limit_parts(level, bonus, puissant, saga, other_bonuses)


def limit_ability(
    character: HasAbilities,
    name: str,
    *,
    saga: Saga | None,
    other_bonuses: bool = True,
) -> int:
    """The value a limit reads from the Ability `name`: its score with
    Puissant, which counts in every total but learning, teaching and
    writing (DE p. 105), unless the saga's setting is Never.
    `other_bonuses` says whether its other fixed bonuses (a Faerie Blood,
    a Faerie Legacy) count too: they do in a limit on how many people or
    pounds a score handles (the default), and not in a vis limit."""
    return sum(_ability_parts(character, name, saga, other_bonuses))


def limit_ability_words(
    character: HasAbilities,
    name: str,
    *,
    saga: Saga | None,
    other_bonuses: bool = True,
) -> str:
    """The Ability a limit reads as a line writes it: "3+2" when Puissant
    counts in it, else "3"."""
    return score_words(*_ability_parts(character, name, saga, other_bonuses))


def limit_art(magus: Character, art: str, *, saga: Saga | None) -> int:
    """The most pawns of vis of `art` a magus can use at once (one casting,
    ritual or round of Certamen): the score with Puissant (DE p. 105),
    unless the saga's setting is Never."""
    level, bonus = art_score(magus, art)
    puissant = _puissant_part(magus.virtues_flaws, "art_score_effective", art)
    return sum(_limit_parts(level, bonus, puissant, saga, False))


def _condition_words(
    character: HasAbilities, name: str, *, season: bool = False
) -> tuple[str, int]:
    """What the held Conditions add to the Ability `name` in a roll, as
    words (" (+2 Condition)", "" for none) and as a number."""
    held = ability_conditions(character, name, season=season)
    if not held:
        return "", 0
    amount = sum(a for _, a in held)
    noun = "Condition" if len(held) == 1 else "Conditions"
    return f" ({amount:+d} {noun})", amount


def ability_words(character: HasAbilities, name: str, *, season: bool = False) -> str:
    """An Ability's value in use as a line writes it: "3+2" with Puissant,
    else "3", and what held Conditions add, "3 (+2 Condition)"."""
    words, _ = _condition_words(character, name, season=season)
    return score_words(*ability_score(character, name)) + words


def ability_line(character: HasAbilities, name: str, source: str) -> Line:
    """A breakdown line for an Ability's value in use, named "Bargain 3+2"
    when a fixed bonus counts, "Bargain 3 (+2 Condition)" when Conditions
    change it, else just "Bargain"."""
    level, bonus = ability_score(character, name)
    words, changed = _condition_words(character, name)
    label = f"{name} {score_words(level, bonus)}{words}" if bonus or words else name
    return Line(label, amount=level + bonus + changed, source=source)


def learned_level(character: HasAbilities, name: str) -> int:
    """The score the xp alone buys in the Ability `name`, 0 when it isn't
    held: the plain score, without Puissant. Only for what the books keep
    to it: learning, teaching and writing about the Ability (DE p. 105),
    and character creation, which is learning; and whether the character
    has learned the Ability at all, which Puissant can't give. A
    prerequisite is prerequisite_level; every other use is
    effective_ability."""
    found = _held(character, name)
    return found.level if found is not None else 0
