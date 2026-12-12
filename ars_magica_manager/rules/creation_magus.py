"""Creation checks for a magus's Apprenticeship step: 240 xp
between Arts and non-Supernatural Abilities (Supernatural ones only with
their Virtue) and 120 levels of spells, each spell no higher than a Lab
Total with an aura of 3 (Technique + Form + Int + Magic Theory + 3, every
Virtue and Flaw that changes a Lab Total applying; with requisites, the
lower Art). A magus must leave apprenticeship with Parma Magica, Magic
Theory and Latin at 1; the book advises Latin 4 and Artes Liberales 1, and
Parma Magica above 1 is very rare.

The worksheet records spells as "apprenticeship_spells" entries (the spell
id, its level); the spell itself is on the Known Spells list.

Rules: Apprenticeship budget;
Maximum level of a spell learned at creation; Required and recommended
Abilities at Gauntlet.

With the saga's standard apprenticeship option (Apprentices p. 14), a
magus still in apprenticeship has the model's xp and spell levels for the
years so far instead (rules.childhood.model_budget).
"""

from __future__ import annotations

from .. import catalog
from ..arts import FORMS, TECHNIQUES
from ..models import Character, Saga, Spell
from . import (
    animal_aging,
    casting_virtues,
    childhood,
    house_magic,
    hybrid_magic,
    lab_virtues,
    options,
    spell_levels,
)
from . import creation_access as access
from .creation_base import CHARACTER_CHECKS, Check, Record, Status, check, judged
from .creation_character import DEFAULT_APPRENTICESHIP_AGE, age, aging_age
from .creation_xp import entries, is_art, spent
from .scores import effective_ability, effective_art, learned_level

SOURCE = (
    "Ars Magica Definitive Edition, Chapter Three: Characters, Magus Only — "
    "Apprenticeship, pp. 44, 49-50"
)
MINIMUMS_SOURCE = (
    "Ars Magica Definitive Edition, Chapter Three: Characters, Hermetic Magi "
    "Recommended Minimum Abilities, p. 50"
)

APPRENTICESHIP_XP = 240
APPRENTICESHIP_LEVELS = 120
#: Skilled Parens adds this much to the apprenticeship; Weak Parens takes
#: as much away.
SKILLED_PARENS_XP, SKILLED_PARENS_LEVELS = 60, 30
CREATION_AURA = 3
LATIN = "Dead Language: Latin"
#: (Ability, score) a magus must have at Gauntlet, and what's advised.
REQUIRED: tuple[tuple[str, int], ...] = (
    ("Parma Magica", 1),
    ("Magic Theory", 1),
    (LATIN, 1),
)
ADVISED: tuple[tuple[str, int], ...] = (
    (LATIN, 4),
    ("Artes Liberales", 1),
    ("Magic Theory", 3),
)
SPELLS_STEP = "apprenticeship_spells"
#: The specialty a magus gives the language they learnt the Art in.
HERMETIC_USAGE = "Hermetic usage"


def minimum_level(character: Character, name: str) -> int:
    """The learned score that counts toward a REQUIRED minimum. Latin's is
    met by the language the magus learnt the Art in, where that is not
    Latin: Classical Greek in the Theban Tribunal (The Sundered Eagle p.
    29), marked by its Hermetic usage specialty."""
    level = learned_level(character, name)
    if name != LATIN:
        return level
    return max(
        [level]
        + [
            learned_level(character, a.name)
            for a in character.abilities
            if a.specialty == HERMETIC_USAGE
        ]
    )


def _parens(character: Character) -> int:
    """+1 for a Skilled Parens, -1 for a Weak one, 0 for neither."""
    ids = [vf.vf_id for vf in character.virtues_flaws]
    return ("vf_skilled_parens" in ids) - ("vf_weak_parens" in ids)


def years_apprenticed(saga: Saga, character: Character) -> int | None:
    """The years of apprenticeship the magus has served while still in it
    (None once past Gauntlet, or with no age)."""
    years = age(saga, character)
    if years is None:
        return None
    start = character.hermetic.age_of_apprenticeship
    start = start if start is not None else DEFAULT_APPRENTICESHIP_AGE
    served = max(0, years - start)
    return served if served < APPRENTICESHIP_YEARS else None


def standard_model(
    saga: Saga | None, character: Character
) -> childhood.ModelBudget | None:
    """The standard apprenticeship model's budget, when the saga uses it
    and the magus is still an apprentice (Apprentices p. 14)."""
    if saga is None or not options.is_on(saga, options.STANDARD_APPRENTICESHIP):
        return None
    served = years_apprenticed(saga, character)
    if served is None:
        return None
    return childhood.model_budget(served, _parens(character))


def xp_budget(character: Character, saga: Saga | None = None) -> int:
    """The apprenticeship's xp: 240 (Skilled Parens 60 more, Weak 60
    less), or the standard model's so far for an apprentice."""
    if (model := standard_model(saga, character)) is not None:
        return model.xp
    return APPRENTICESHIP_XP + SKILLED_PARENS_XP * _parens(character)


def level_budget(character: Character, saga: Saga | None = None) -> int:
    if (model := standard_model(saga, character)) is not None:
        return model.levels
    return APPRENTICESHIP_LEVELS + SKILLED_PARENS_LEVELS * _parens(character)


def targets(character: Character) -> list[str]:
    """What apprenticeship xp may buy: every Art and the Abilities open to a
    magus in apprenticeship."""
    return [
        *TECHNIQUES,
        *FORMS,
        *access.learnable_abilities(character, apprenticed=True),
    ]


def allowed(character: Character, target: str) -> bool:
    return is_art(target) or access.may_learn(character, target, apprenticed=True)


def spell_cap(
    saga: Saga, character: Character, spell: Spell, *, field_bonus: bool = False
) -> int:
    """Creation Lab Total with aura 3 (DE pp. 44, 49-50). A field bonus
    applies only if the troupe judges the spell within the field."""
    arts = [spell.technique, spell.form, *spell.requisites]
    elemental = {"Aquam", "Auram", "Ignem", "Terram"}
    if spell.form in elemental and lab_virtues.has(character, "vf_elemental_magic"):
        arts = [art for art in arts if art == spell.form or art not in elemental]
    technique, form = (
        min(
            [primary, *(art for art in arts if art in kind)],
            key=lambda art: effective_art(character, art),
        )
        for primary, kind in ((spell.technique, TECHNIQUES), (spell.form, FORMS))
    )
    scores = [effective_art(character, art) for art in (technique, form)]
    holy = (
        hybrid_magic.HOLY in hybrid_magic.styles(character)
        or "trad_karaites" in character.traditions
    )
    ability = "Holy Magic" if holy else "Magic Theory"
    theory = effective_ability(character, ability)
    specialty = not holy and theory_specialty_applies(character, technique, form)
    total = (
        sum(scores)
        + character.characteristics.intelligence
        + theory
        + specialty
        + CREATION_AURA
    )
    if field_bonus:
        total += lab_virtues.potent_bonus(character)
        if casting_virtues.has_focus(character):
            total += min(scores)
    deficient = {
        str(value).casefold()
        for vf in character.virtues_flaws
        if vf.vf_id in {"vf_deficient_technique", "vf_deficient_form"}
        for value in vf.params.values()
    }
    halvings = len(deficient.intersection(art.casefold() for art in arts))
    if (
        spell.range
        and spell.range not in lab_virtues.NEAR_RANGES
        and lab_virtues.has(character, lab_virtues.SHORT_RANGED)
    ):
        halvings += 1
    return total // (2**halvings)


#: Words in a Magic Theory specialty that make it apply to learning a
#: spell at creation: the book's "inventing spells", or spells in general.
SPELL_SPECIALTIES = ("invent", "spell")


def theory_specialty_applies(character: Character, technique: str, form: str) -> bool:
    """Whether the magus's Magic Theory specialty applies to a creation
    spell of `technique` and `form`: one in inventing spells, or one naming
    either Art ("Ignem")."""
    ability = next((a for a in character.abilities if a.name == "Magic Theory"), None)
    words = (ability.specialty or "").casefold() if ability else ""
    if not words:
        return False
    return any(w in words for w in SPELL_SPECIALTIES) or any(
        art.casefold() in words for art in (technique, form)
    )


def levels_spent(character: Character, step: str) -> int:
    if access.GILD_POOL not in access.virtue_xp(character):
        return spent(character, step)
    return sum(
        entry.xp for entry in entries(character, step) if entry.note != access.GILD_POOL
    )


def spell_entries(character: Character, step: str = SPELLS_STEP):
    return entries(character, step)


def _check(
    label: str,
    ok: bool,
    detail: str,
    source: str = SOURCE,
    *,
    advice: bool = False,
    todo: bool = False,
):
    return judged("apprenticeship", label, ok, detail, source, advice=advice, todo=todo)


def spell_assessment(
    saga: Saga, character: Character, spell: Spell, level: int | None
) -> tuple[Status, str]:
    """Whether the level is possible, including bonuses the troupe judges."""
    cap = spell_cap(saga, character, spell)
    if level is None:
        level = spell_levels.RITUAL_MINIMUM if spell.ritual else 1
        detail = f"General, Lab Total {cap}"
    else:
        detail = f"level {level}, Lab Total {cap}"
    if requirement := house_magic.learning_requirement(character, spell):
        return "warn", detail + " (" + requirement + ")"
    if spell.ritual and level < spell_levels.RITUAL_MINIMUM:
        return "warn", detail + " (a Ritual starts at level 20)"
    if not spell.ritual and level > spell_levels.MAX_NON_RITUAL:
        return "warn", detail + " (a formulaic spell ends at level 50)"
    if casting_virtues.incompatible(
        character, spell.technique, spell.form, tuple(spell.requisites)
    ):
        return "warn", detail + " (Incompatible Arts)"
    if spell.ritual and lab_virtues.has(character, "vf_unstructured_caster"):
        return "warn", detail + " (Unstructured Caster)"
    if level > cap:
        if level <= spell_cap(saga, character, spell, field_bonus=True):
            return "advice", detail + " (if the field applies)"
        return "warn", detail
    if spell.ritual and lab_virtues.has(character, casting_virtues.RIGID):
        return "advice", detail + " (Rigid Magic prevents casting)"
    return "pass", detail


def spell_checks(saga: Saga, character: Character, step: str) -> list[Check]:
    """Each spell at or under its creation cap (for `step`'s spells)."""
    found = []
    for entry in spell_entries(character, step):
        spell = catalog.find_spell(saga, entry.target)
        if spell is None:
            found.append(
                Check(
                    step.removesuffix("_spells"),
                    "Spell exists",
                    "warn",
                    entry.target,
                    SOURCE,
                )
            )
            continue
        status, detail = spell_assessment(saga, character, spell, entry.xp)
        found.append(
            Check(
                step.removesuffix("_spells"),
                f"{spell.name} at most the Lab Total",
                status,
                detail,
                SOURCE,
            )
        )
    return found


@check("apprenticeship", CHARACTER_CHECKS)
def apprenticeship_checks(saga: Saga, record: Record) -> list[Check]:
    assert isinstance(record, Character)
    character = record
    model = standard_model(saga, character)
    if model is not None:
        return _model_checks(saga, character, model)
    budget = xp_budget(character)
    used = spent(character, "apprenticeship")
    found = [
        _check(
            f"Apprenticeship xp: {budget}",
            used <= budget,
            f"{used} spent" + (f", {used - budget} too many" if used > budget else ""),
        )
    ]
    if used < budget:
        found.append(
            _check(
                "Apprenticeship xp spent",
                False,
                f"{budget - used} unspent",
                advice=True,
            )
        )
    found += _wrong_targets(character)
    levels = level_budget(character)
    used_levels = levels_spent(character, SPELLS_STEP)
    found.append(
        _check(
            f"Spell levels: {levels}",
            used_levels <= levels,
            f"{used_levels} learned"
            + (f", {used_levels - levels} too many" if used_levels > levels else ""),
        )
    )
    if used_levels < levels:
        found.append(
            _check(
                "Spell levels spent",
                False,
                f"{levels - used_levels} unspent",
                advice=True,
            )
        )
    found += spell_checks(saga, character, SPELLS_STEP)
    found += _gauntlet_minimums(character)
    return found


def _wrong_targets(character: Character) -> list[Check]:
    wrong = sorted(
        {
            x.target
            for x in entries(character, "apprenticeship")
            if not allowed(character, x.target)
        }
    )
    if not wrong:
        return []
    return [
        _check("Only Arts and Abilities open to an apprentice", False, ", ".join(wrong))
    ]


def _model_checks(
    saga: Saga, character: Character, model: childhood.ModelBudget
) -> list[Check]:
    """An apprentice's checks under the standard model: the xp and spell
    levels together within the years so far (either may buy the other),
    and the minimums at Gauntlet only as advice, being still to come."""
    used, learned = (
        spent(character, "apprenticeship"),
        levels_spent(character, SPELLS_STEP),
    )
    total = used + learned
    found = [
        _check(
            f"Standard apprenticeship, {model.years} years: {model.xp} xp and "
            f"{model.levels} spell levels",
            total <= model.points,
            f"{used} xp and {learned} levels, {total} of {model.points}"
            + (f", {total - model.points} too many" if total > model.points else ""),
            childhood.MODEL_SOURCE,
        )
    ]
    if total < model.points:
        found.append(
            _check(
                "Apprenticeship xp and spell levels spent",
                False,
                f"{model.points - total} unspent",
                childhood.MODEL_SOURCE,
                advice=True,
            )
        )
    found += _wrong_targets(character)
    found += spell_checks(saga, character, SPELLS_STEP)
    found += [
        _check(
            f"{name.removeprefix('Dead Language: ')} at least {least} by Gauntlet",
            minimum_level(character, name) >= least,
            f"{minimum_level(character, name)}",
            MINIMUMS_SOURCE,
            advice=True,
        )
        for name, least in REQUIRED
    ]
    return found


def _gauntlet_minimums(character: Character) -> list[Check]:
    """The Abilities a magus must have at Gauntlet, and those advised."""
    found: list[Check] = []
    for name, least in REQUIRED:
        level = minimum_level(character, name)
        found.append(
            _check(
                f"{name.removeprefix('Dead Language: ')} at least {least}",
                level >= least,
                f"{level}",
                MINIMUMS_SOURCE,
                # None learned yet: not done, rather than wrong.
                todo=level == 0,
            )
        )
    for name, least in ADVISED:
        level = learned_level(character, name)
        found.append(
            _check(
                f"{name.removeprefix('Dead Language: ')} should be {least} "
                "to read the Order's books",
                level >= least,
                f"{level}" + ("" if level >= least else f", {least - level} too few"),
                MINIMUMS_SOURCE,
                advice=True,
            )
        )
    parma = learned_level(character, "Parma Magica")
    if parma > 1:
        found.append(
            _check(
                "Parma Magica above 1 at Gauntlet is very rare",
                False,
                f"{parma}",
                MINIMUMS_SOURCE,
                advice=True,
            )
        )
    return found


# -- Years past Gauntlet and pre-play aging --

GAUNTLET_SOURCE = (
    "Ars Magica Definitive Edition, Chapter Three: Characters, Magus Only — After "
    "Apprenticeship, pp. 50-51"
)
AGING_SOURCE = (
    "Ars Magica Definitive Edition, Chapter Three: Characters, Starting Character Age, "
    "p. 43"
)
APPRENTICESHIP_YEARS = 15
POINTS_A_YEAR = 30
LAB_SEASON_COST = 10
SEASONS_A_YEAR = 4
GAUNTLET_SPELLS = "gauntlet_spells"


def gauntlet_age(character: Character) -> int:
    """The age the magus passed Gauntlet: the start of apprenticeship
    (10 if not set) plus 15 years."""
    start = character.hermetic.age_of_apprenticeship
    start = start if start is not None else DEFAULT_APPRENTICESHIP_AGE
    return start + APPRENTICESHIP_YEARS


def years_past_gauntlet(saga: Saga, character: Character) -> int:
    years = age(saga, character)
    return max(0, years - gauntlet_age(character)) if years is not None else 0


def lab_season_cost(lab_seasons: int) -> int:
    """The points the lab seasons take, packed four to a year (the most
    efficient way: a year's cost never goes past its 30 points)."""
    full, rest = divmod(lab_seasons, SEASONS_A_YEAR)
    return full * POINTS_A_YEAR + min(POINTS_A_YEAR, rest * LAB_SEASON_COST)


def gauntlet_points(saga: Saga, character: Character) -> int:
    years = years_past_gauntlet(saga, character)
    seasons = character.creation_conditions.lab_seasons
    return max(0, years * POINTS_A_YEAR - lab_season_cost(seasons))


def gauntlet_spent(character: Character) -> int:
    """Points spent: xp in Arts and Abilities, and levels of spells."""
    return spent(character, "gauntlet") + levels_spent(character, GAUNTLET_SPELLS)


def gauntlet_targets(character: Character) -> list[str]:
    return targets(character)


def _g(
    label: str,
    ok: bool,
    detail: str,
    source: str = GAUNTLET_SOURCE,
    *,
    advice: bool = False,
):
    return judged("gauntlet", label, ok, detail, source, advice=advice)


@check("gauntlet", CHARACTER_CHECKS)
def gauntlet_checks(saga: Saga, record: Record) -> list[Check]:
    assert isinstance(record, Character)
    character = record
    years = years_past_gauntlet(saga, character)
    seasons = character.creation_conditions.lab_seasons
    found = [
        _g(
            "Lab seasons fit in the years past Gauntlet",
            seasons <= years * SEASONS_A_YEAR,
            f"{seasons} of {years * SEASONS_A_YEAR}",
        )
    ]
    points = gauntlet_points(saga, character)
    used = gauntlet_spent(character)
    found.append(
        _g(
            f"Points: {years} years at {POINTS_A_YEAR}, less lab seasons",
            used <= points,
            f"{used} of {points}"
            + (f", {used - points} too many" if used > points else ""),
        )
    )
    if used < points:
        found.append(_g("Points spent", False, f"{points - used} unspent", advice=True))
    wrong = sorted(
        {
            x.target
            for x in entries(character, "gauntlet")
            if not allowed(character, x.target)
        }
    )
    if wrong:
        found.append(
            _g("Only Arts and Abilities open to a magus", False, ", ".join(wrong))
        )
    found += spell_checks(saga, character, GAUNTLET_SPELLS)
    return found


def aging_due(saga: Saga, character: Character) -> int:
    """The pre-play aging rolls not yet made (one a year from 35, or the
    age a Virtue starts aging at)."""
    years = age(saga, character)
    if years is None or years <= aging_age(character):
        return 0
    done = character.creation_conditions.aged_to
    start = aging_age(character) if done is None else done + 1
    if animal_aging.figures(character) is not None:
        return animal_aging.rolls_between(character, start, years)
    return max(0, years - start)


def aging_check(saga: Saga, character: Character, step: str) -> list[Check]:
    years = age(saga, character)
    if years is None or years <= aging_age(character):
        return []
    due = aging_due(saga, character)
    return [
        Check(
            step,
            "Pre-play aging rolled",
            "pass" if not due else "todo",
            "done" if not due else f"{due} roll(s) to make",
            AGING_SOURCE,
        )
    ]


@check("gauntlet", CHARACTER_CHECKS)
def magus_aging(saga: Saga, record: Record) -> list[Check]:
    assert isinstance(record, Character)
    return aging_check(saga, record, "gauntlet")


@check("finish", CHARACTER_CHECKS)
def other_aging(saga: Saga, record: Record) -> list[Check]:
    """Non-magi make their pre-play aging rolls on the last step."""
    assert isinstance(record, Character)
    if record.type == "magus":
        return []
    return aging_check(saga, record, "finish")
