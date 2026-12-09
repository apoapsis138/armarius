"""Effective Art and Ability scores: the score the xp buys (rules.xp) plus
flat bonuses from Virtues such as Puissant, which add to the score whenever
it is used but are not part of the xp (the sheet's X+Y notation)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Final, Protocol

from .. import catalog
from ..models import Ability, AbilityDef, Character, Saga, VirtueFlawInstance
from ..models.saga import PuissantLimits
from . import conditions, effects
from .breakdown import Line

SOURCE = (
    "Ars Magica Definitive Edition, Chapter Three: Characters, Advancement Table, p. 49 "
    "(X+Y(Z): Y is a fixed bonus, usually Puissant, not part of the xp score); "
    "Chapter Four: Virtues and Flaws, Puissant (Ability) and Puissant (Art), "
    "p. 105 (bonus whenever it is used); Chapter Five: Abilities, Abilities "
    "with no score and Specialties, p. 157; Errata (Ars Magica 5th Edition) "
    "pp. 16 and 22 (vis limits keep the plain score)"
)


def character_source(
    virtues_flaws: Sequence[VirtueFlawInstance],
) -> effects.EffectSource:
    """A character's (or familiar's) Virtues and Flaws as a source for the
    shared effect lookup."""
    return effects.EffectSource(
        "character", virtues_flaws, catalog.load_virtue_flaw_catalog_by_id()
    )


def sources(character: Character) -> list[effects.EffectSource]:
    """Everything that changes a character's totals: its Virtues and Flaws
    and the Conditions on it."""
    return [
        character_source(character.virtues_flaws),
        conditions.source(character.conditions),
    ]


def _bonus(
    virtues_flaws: Sequence[VirtueFlawInstance], applies_to: str, target: str
) -> tuple[int, list[str]]:
    found = effects.collect(
        [character_source(virtues_flaws)], applies_to, target=target
    )
    # Only targeted bonuses: an untargeted one would raise every score.
    found = [e for e in found if e.target is not None]
    names = [
        catalog.describe_virtue_flaw(
            e.instance, catalog.load_virtue_flaw_catalog_by_id()
        )
        for e in found
    ]
    return int(effects.amount_total(found)), names


def botch_dice_change(
    virtues_flaws: Sequence[VirtueFlawInstance], activities: Sequence[str]
) -> tuple[int, list[str]]:
    """The botch dice Virtues and Flaws add or take away for a roll that is
    any of `activities`, and the Virtues and Flaws they come
    from."""
    found = [
        e
        for e in effects.collect([character_source(virtues_flaws)], "botch_dice")
        if e.modifier.activity in (None, *activities)
    ]
    names = [
        catalog.describe_virtue_flaw(
            e.instance, catalog.load_virtue_flaw_catalog_by_id()
        )
        for e in found
    ]
    return int(effects.amount_total(found)), names


def with_botch_change(count: int, change: int) -> int:
    """`count` botch dice with a Virtue or Flaw's `change`: never below one
    by itself (Cautious Sorcerer), and none stay none (Careless Sorcerer)."""
    if count <= 0 or not change:
        return count
    return max(1, count + change)


def art_bonus(
    virtues_flaws: Sequence[VirtueFlawInstance], art: str
) -> tuple[int, list[str]]:
    """The flat bonus to one Art's score whenever it is used, and the
    Virtues it comes from."""
    return _bonus(virtues_flaws, "art_score_effective", art)


def ability_bonus(
    virtues_flaws: Sequence[VirtueFlawInstance], ability: str
) -> tuple[int, list[str]]:
    """The flat bonus to one Ability's score whenever it is used, and the
    Virtues it comes from."""
    bonus, names = _bonus(virtues_flaws, "ability_score_effective", ability)
    extra = _legacy_bonus(virtues_flaws, ability)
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


class HasAbilities(Protocol):
    """Anyone with Abilities and Virtues: a character, a familiar or a
    creature."""

    @property
    def abilities(self) -> list[Ability]: ...

    @property
    def virtues_flaws(self) -> list[VirtueFlawInstance]: ...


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
    0, such as a Supernatural Ability a Virtue grants, is used at 0."""
    ability = _held(character, name)
    if ability is None and needs_experience(name):
        return 0, 0
    bonus, _ = ability_bonus(character.virtues_flaws, name)
    return (ability.level if ability is not None else 0), bonus


def art_score(magus: Character, art: str) -> tuple[int, int]:
    """An Art's score (0 if unstudied) and its fixed bonus (Puissant)."""
    score = magus.arts.get(art.lower())
    bonus, _ = art_bonus(magus.virtues_flaws, art)
    return (score.level if score else 0), bonus


def effective_ability(
    character: HasAbilities, name: str, specialty: str | None = None
) -> int:
    """An Ability's value whenever it is used: its score, its fixed bonuses
    (Puissant, DE p. 105) and 1 when `specialty` is the character's own
    (DE p. 157); an Ability with no score as ability_score says. Every
    roll and total that uses an Ability reads it here; learning, teaching
    and writing about it read learned_level."""
    level, bonus = ability_score(character, name)
    held = _held(character, name)
    wanted = (specialty or "").strip().casefold()
    matches = bool(
        wanted
        and held is not None
        and (held.specialty or "").strip().casefold() == wanted
    )
    return level + bonus + matches


def effective_art(magus: Character, art: str) -> int:
    """An Art's value in every total its score is part of: score plus
    Puissant (DE p. 105), the Art at 0 still taking the bonus."""
    return sum(art_score(magus, art))


def score_words(score: int, bonus: int) -> str:
    """A score with its fixed bonus as the sheet writes it: "3+2", "3",
    "3-1"."""
    return f"{score}{bonus:+d}" if bonus else str(score)


#: The saga's settings for Puissant in the limits a score sets: the
#: rulings' own split, never, or always.
AS_RULED: Final[PuissantLimits] = "as_ruled"
NEVER: Final[PuissantLimits] = "never"
ALWAYS: Final[PuissantLimits] = "always"
PUISSANT_LIMITS: dict[PuissantLimits, str] = {
    AS_RULED: "As ruled",
    NEVER: "Never",
    ALWAYS: "Always",
}
#: The Virtues the setting is about; any other fixed bonus (Faerie
#: Legacy, a Faerie Blood) is left as the rulings have it.
PUISSANT_VIRTUES = frozenset({"vf_puissant_ability", "vf_puissant_art"})


def _puissant_counts(saga: Saga | None, as_ruled: bool) -> bool:
    setting = saga.puissant_limits if saga is not None else AS_RULED
    if setting == NEVER:
        return False
    if setting == ALWAYS:
        return True
    return as_ruled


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


def _limit_parts(
    level: int, bonus: int, puissant: int, saga: Saga | None, as_ruled: bool
) -> tuple[int, int]:
    """(score, the bonus the limit counts): the bonuses besides Puissant
    where the rulings count a bonus at all, Puissant where the setting
    says."""
    other = bonus - puissant
    counted = (other if as_ruled else 0) + (
        puissant if _puissant_counts(saga, as_ruled) else 0
    )
    return level, counted


def _ability_parts(
    character: HasAbilities, name: str, saga: Saga | None, as_ruled: bool
) -> tuple[int, int]:
    level, bonus = ability_score(character, name)
    puissant = (
        _puissant_part(character.virtues_flaws, "ability_score_effective", name)
        if bonus
        else 0
    )
    return _limit_parts(level, bonus, puissant, saga, as_ruled)


def limit_ability(
    character: HasAbilities, name: str, *, saga: Saga | None, as_ruled: bool = True
) -> int:
    """The value a limit reads from the Ability `name`. `as_ruled` says
    whether the rulings count its fixed bonus in this limit: they do in a
    limit on how many people or pounds a score handles (the default), and
    not in a vis limit, which keeps the plain score. The saga's setting
    then counts Puissant Never or Always instead (DE p. 105 adds Puissant
    to totals; Errata pp. 16 and 22 keep vis limits plain)."""
    return sum(_ability_parts(character, name, saga, as_ruled))


def limit_ability_words(
    character: HasAbilities, name: str, *, saga: Saga | None, as_ruled: bool = True
) -> str:
    """The Ability a limit reads as a line writes it: "3+2" when Puissant
    counts in it, else "3"."""
    return score_words(*_ability_parts(character, name, saga, as_ruled))


def limit_art(magus: Character, art: str, *, saga: Saga | None) -> int:
    """The most pawns of vis of `art` a magus can use at once (one casting,
    ritual or round of Certamen): the plain
    score as ruled (Errata pp. 16 and 22), with Puissant only when the
    saga's setting is Always."""
    level, bonus = art_score(magus, art)
    puissant = _puissant_part(magus.virtues_flaws, "art_score_effective", art)
    return sum(_limit_parts(level, bonus, puissant, saga, False))


def ability_words(character: HasAbilities, name: str) -> str:
    """An Ability's value in use as a line writes it: "3+2" with Puissant,
    else "3"."""
    return score_words(*ability_score(character, name))


def ability_line(character: HasAbilities, name: str, source: str) -> Line:
    """A breakdown line for an Ability's value in use, named "Bargain 3+2"
    when a fixed bonus counts, else just "Bargain"."""
    level, bonus = ability_score(character, name)
    label = f"{name} {score_words(level, bonus)}" if bonus else name
    return Line(label, amount=level + bonus, source=source)


def learned_level(character: HasAbilities, name: str) -> int:
    """The score the xp alone buys in the Ability `name`, 0 when it isn't
    held: the plain score, without Puissant. Only for what the books keep
    to it: learning, teaching and writing about the Ability (DE p. 105),
    prerequisites and thresholds, creation checks, and Power or level
    counts the books exclude. Every other use is effective_ability."""
    found = _held(character, name)
    return found.level if found is not None else 0


def best_learned(character: HasAbilities, names: Iterable[str]) -> int:
    """The best plain score among an Ability's `names`, such as a House
    Lore under the book's names (Errata p. 54): what a prerequisite needs,
    which Puissant doesn't make up (DE p. 105)."""
    return max((learned_level(character, name) for name in names), default=0)
