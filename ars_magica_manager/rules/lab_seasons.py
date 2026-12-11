"""Lab work as a season: inventing a spell, from scratch or from
a Lab Text, in the magus's laboratory.

- The Lab Total is the spell's Technique + Form total (each Art at the
  lowest of it and its requisites), with the lab's "Spells" (or "Texts")
  Specialization, the magnitude of a similar spell the magus knows, and
  days away from the lab (0-10 nothing; 11-20 -10 to -30; more rules lab
  work out).
- Inventing: the Lab Total must be above the spell's level; each season
  adds Lab Total - level points, and the spell is invented when they reach
  its level (so in one season when the Lab Total is at least twice it).
- From a Lab Text: one season, if the Lab Total is at least the level. A
  General spell's text teaches the level it records, and the magus learns
  a version of his own at that level (DE p. 313).
- Every lab season gives Exposure (2 xp) in Magic Theory.

One-season lab work:

- Extracting vis: Creo Vim Lab Total / 10 pawns of Vim (rounded up), only
  in a Magic aura.
- Fixing an Arcane Connection: a season and 1 pawn of Vim; no Lab Total.
- A Longevity Ritual: the Creo Corpus Lab Total (+1 per extra pawn, halved
  for a subject with Difficult Longevity Ritual) / 5 is the aging-roll
  modifier (/ 10 for a mundane subject); 30+ to make one for someone else;
  vis = the subject's age / 5 (Creo, Corpus or Vim in any mix, or
  troupe-approved substitutes: longevity_payment), within the vis limit
  (twice Magic Theory designing it, TMRE p. 42). The subject spends the
  season with the magus. Performed again from its Lab Text, each Art's vis
  is at most the magus's score in that Art, as for a ritual spell (DE p.
  261; TMRE p. 42).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace

from .. import catalog
from ..arts import FORMS, TECHNIQUES, Art
from ..models import (
    SEASONS,
    SUPERNATURAL_CATEGORIES,
    TEXT_LONGEVITY,
    ArcaneConnection,
    Book,
    Character,
    Digestion,
    Laboratory,
    Saga,
    Season,
    SeasonPlan,
    Spell,
    SpellDesign,
)
from . import (
    aging,
    bjornaer,
    book_seasons,
    breakthroughs_moh,
    casting_virtues,
    common_magics,
    enchant_seasons,
    enchantment,
    experiment,
    familiar_seasons,
    general_spells,
    house_magic,
    lab,
    lab_stats,
    lab_virtues,
    laboratory_seasons,
    library,
    longevity_payment,
    scores,
    spell_levels,
    spell_teaching,
    supplement_work,
    tmre_alchemy,
    turbulence,
    verditius,
    warping,
)
from . import hybrid_magic as hybrid
from .breakdown import Line
from .casting import focus_line
from .lab_work import LabWork, vis_pool, whose_vis
from .rounding import round_up

SOURCE = (
    "Ars Magica Definitive Edition, Chapter 8: Laboratory, Inventing Spells, pp. "
    "251-252"
)
LAB_TEXT_SOURCE = (
    "Ars Magica Definitive Edition, Chapter 8: Laboratory, Using Laboratory Texts, p. "
    "262"
)

EXTRACT_SOURCE = (
    "Ars Magica Definitive Edition, Chapter 8: Laboratory, Vis Extraction, p. 250"
)
FIX_SOURCE = (
    "Ars Magica Definitive Edition, Chapter 8: Laboratory, Fixing Arcane Connections, "
    "p. 250"
)
LONGEVITY_SOURCE = (
    "Ars Magica Definitive Edition, Chapter 8: Laboratory, Longevity Rituals, p. 261"
)

TAMING = "hermetic_taming"
TAMING_SOURCE = (
    "Realms of Power: Magic, Chapter Five: Magic Animals, Taming Animals, p. 81"
)
INVENT = "invent_spell"
LAB_TEXT = "lab_text_spell"
#: Learning spells from a teacher (DE p. 251).
TAUGHT_SPELLS = "taught_spells"
EXTRACT = "extract_vis"
FIX_AC = "fix_arcane_connection"
LONGEVITY = "longevity_ritual"
#: Being the subject of someone's Longevity Ritual (planned for the subject
#: when the ritual is scheduled; not lab work of their own).
LONGEVITY_SUBJECT = "longevity_subject"
LAB_ACTIVITIES: tuple[str, ...] = (
    INVENT,
    LAB_TEXT,
    TAUGHT_SPELLS,
    EXTRACT,
    FIX_AC,
    LONGEVITY,
    *enchant_seasons.ACTIVITIES,
    book_seasons.DECODE_TEXT,
    TAMING,
    experiment.STABILIZE,
    *laboratory_seasons.ACTIVITIES,
    *familiar_seasons.ACTIVITIES,
)
#: Lab work about a spell (the rest take one season and make no spell).
SPELL_ACTIVITIES: tuple[str, ...] = (INVENT, LAB_TEXT)
#: The lab_total activity (Specializations, Virtues) of each lab activity.
_TOTAL_ACTIVITY = {
    INVENT: "invent_spells",
    LAB_TEXT: "learn_from_lab_text",
    TAUGHT_SPELLS: "invent_spells",
    EXTRACT: "extract_vis",
    LONGEVITY: "longevity_ritual",
}
#: The Lab Total activity of the work other modules plan, for the
#: helpers' Virtues.
_HELPER_ACTIVITY = {
    "instil_effect": "enchant_items",
    "lesser_enchantment": "enchant_items",
    "charged_item": "enchant_items",
    "open_item": "enchant_items",
    "investigate_item": "enchant_items",
    "bind_familiar": "bind_familiar",
    "empower_bond": "bind_familiar",
}
#: Work on the familiar itself, where it doesn't help.
_HELPER_ACTIVITY_SELF = ("bind_familiar", "empower_bond")
#: A Longevity Ritual for someone else needs at least this Lab Total.
LONGEVITY_FOR_OTHERS = 30
DIFFICULT_LONGEVITY = "vf_difficult_longevity_ritual"
DIFFICULT_LONGEVITY_SOURCE = (
    "Ars Magica Definitive Edition, Chapter Four: Virtues and Flaws, Difficult "
    "Longevity Ritual, p. 126"
)


def laboratory(saga: Saga, magus: Character, plan: SeasonPlan) -> Laboratory | None:
    """The plan's laboratory as it is that season: with the Servant Virtue
    of each servant helping in it (laboratory_seasons.with_servants)."""
    lab_ = saga.laboratory(plan.lab_id) if plan.lab_id else None
    if lab_ is None:
        return None
    return laboratory_seasons.with_servants(saga, magus, plan, lab_)


def the_spell(saga: Saga, plan: SeasonPlan) -> Spell | None:
    return catalog.find_spell(saga, plan.spell_id)


def lab_text_of(saga: Saga, plan: SeasonPlan) -> Book | None:
    return next((b for b in saga.books if b.id == plan.book_id), None)


def lab_texts(saga: Saga, magus: Character) -> list[Book]:
    """The Lab Texts `magus` may work from: readable (their covenant's
    library, their own, their laboratory's) and naming a spell they don't
    know yet."""
    return [
        b
        for b in saga.books
        if b.type == "Lab Text"
        and b.spell_id
        and _unknown_text(saga, magus, b)
        and library.can_read(saga, magus, b)
        and book_seasons.can_use_lab_text(magus, b)
    ]


def _unknown_text(saga: Saga, magus: Character, text: Book) -> bool:
    """Whether the text teaches `magus` something new: a spell he doesn't
    know, or any General spell's text (each version learned is a spell of
    its own, DE pp. 226, 313)."""
    return general_text(saga, text) or all(
        k.spell_id != text.spell_id for k in magus.spells_known
    )


#: The source of a General spell's version learned from a Lab Text, before
#: the text's name.
TEXT_SOURCE = "Lab Text: "


def general_text(saga: Saga, text: Book) -> bool:
    """Whether the Lab Text is of a General spell, the level its own."""
    spell = catalog.find_spell(saga, text.spell_id)
    return spell is not None and spell.level is None


def general_version(saga: Saga, spell: Spell) -> bool:
    """Whether `spell` is a General spell's version read from a Lab Text,
    not yet anyone's: the text's level on a spell the catalog has at none.
    Learning it gives the magus a spell of his own (text_spell)."""
    if spell.level is None:
        return False
    record = catalog.find_spell(saga, spell.id)
    return record is not None and record.level is None


def lab_texts_at_hand(saga: Saga, magus: Character) -> list[Book]:
    """Every spell's Lab Text `magus` can get at and doesn't know the spell
    of -- readable or not (a picker shows them all, tagging the ones to
    decode first)."""
    return [
        b
        for b in saga.books
        if b.type == "Lab Text"
        and b.spell_id
        and _unknown_text(saga, magus, b)
        and library.can_read(saga, magus, b)
    ]


def longevity_texts_at_hand(saga: Saga, magus: Character) -> list[Book]:
    """The Longevity Ritual Lab Texts `magus` can get at and use: the ones a
    fertile ritual could be made from (DE p. 281)."""
    return [
        b
        for b in saga.books
        if b.type == "Lab Text"
        and b.text_kind == TEXT_LONGEVITY
        and library.can_read(saga, magus, b)
        and book_seasons.can_use_lab_text(magus, b)
    ]


def project_points(saga: Saga, magus: Character, spell_id: str | None) -> int:
    return next(
        (
            p.points
            for p in saga.lab_projects
            if p.character_id == magus.id and p.spell_id == spell_id
        ),
        0,
    )


def design_level(design: SpellDesign) -> int | None:
    """A design's level: worked out from its base level and parameters, or
    as printed when it was started from a spell with no base level."""
    if design.base_level is not None:
        worked = spell_levels.spell_level(
            design.base_level,
            design.range,
            design.duration,
            design.target,
            extra_magnitudes=design.extra_magnitudes,
            ritual=design.ritual,
            custom_steps=design.custom_steps,
            recurring=design.recurring,
        )
        return worked.level if worked is not None else None
    return design.printed_level


def design_spell(design: SpellDesign) -> Spell | None:
    """The spell a design describes (not yet in the saga: it's added when
    invented); None until its Technique and Form are chosen."""
    if not design.technique or not design.form:
        return None
    return Spell(
        id=f"design:{design.key}",
        name=design.name or "(unnamed spell)",
        technique=design.technique,
        form=design.form,
        level=design_level(design),
        description=design.description,
        requisites=list(design.requisites),
        range=design.range,
        duration=design.duration,
        target=design.target,
        ritual=design.ritual,
        base_level=design.base_level,
    )


def same_spell(a: Spell, b: Spell) -> bool:
    """Whether two spells are the same spell: name, Arts, level and
    parameters (one left blank is a design's first step)."""
    fields_ = ("name", "technique", "form", "level")
    steps = {"range": "Personal", "duration": "Momentary", "target": "Individual"}
    return (
        all(getattr(a, f) == getattr(b, f) for f in fields_)
        and all(
            (getattr(a, f) or first) == (getattr(b, f) or first)
            for f, first in steps.items()
        )
        and sorted(a.requisites) == sorted(b.requisites)
    )


def requisite_arts(magus: Character, spell: Spell) -> tuple[str, str]:
    """The Technique and Form a spell's Lab Total uses: each the lowest of
    the Art and its requisites of the same kind."""
    return lab.requisite_arts(magus, spell.technique, spell.form, spell.requisites)


def _chosen_spell(
    saga: Saga, magus: Character, plan: SeasonPlan
) -> tuple[list[str], Spell | None]:
    """The spell a season of inventing or working from a Lab Text is
    for, or what stops it being chosen."""
    if plan.activity == LAB_TEXT:
        text = lab_text_of(saga, plan)
        if text is None:
            return ["Choose the Lab Text to work from."], None
        why, spell = text_spell(saga, magus, text)
        if spell is None:
            return [why], None
    elif plan.design is not None:
        design = plan.design
        if not design.name.strip():
            return ["Name the spell."], None
        spell = design_spell(design)
        if spell is None:
            return ["Choose the spell's Technique and Form."], None
        if spell.level is None:
            return [
                "Give the spell a base level (its level is worked out from it "
                "and the Range, Duration and Target)."
            ], None
    else:
        spell = the_spell(saga, plan)
        if spell is None:
            return ["Choose the spell to invent."], None
        if spell.level is None:
            return [f"{spell.name} is a General spell: choose its level."], None
    return [], spell


def text_spell(saga: Saga, magus: Character, text: Book) -> tuple[str, Spell | None]:
    """The spell a Lab Text teaches, or why `magus` can't work from it."""
    if not library.can_read(saga, magus, text):
        return f"{magus.name} can't get at {text.name}.", None
    if not book_seasons.can_use_lab_text(magus, text):
        return (
            f"{text.name} is {book_seasons.author_name(saga, text)}'s raw "
            "text: decode it first (or have it rewritten for general use)."
        ), None
    spell = catalog.find_spell(saga, text.spell_id)
    if spell is None:
        return f"{text.name} doesn't record a spell.", None
    if spell.level is None:
        # A General spell is known at the level of the version learned
        # (DE p. 313): the one the text records.
        level = library.level_of(text, saga)
        if not level:
            return (
                f"{text.name} records no level for this General spell: set "
                "its level on the Lab Text."
            ), None
        source = (
            text.name if text.name.startswith(TEXT_SOURCE) else TEXT_SOURCE + text.name
        )
        return "", replace(spell, level=level, source=source)
    return "", spell


def _more_texts(
    saga: Saga,
    magus: Character,
    plan: SeasonPlan,
    first: Spell,
    spell_total: Callable[[Spell], lab.LabTotal],
) -> tuple[str, list[tuple[Spell, lab.LabTotal]]]:
    """The other spells a season of Lab Texts learns: each of the first's
    Technique and Form, not yet known, with its Lab Total (DE p. 262)."""
    found: list[tuple[Spell, lab.LabTotal]] = []
    for book_id in plan.more_book_ids:
        text = next((b for b in saga.books if b.id == book_id), None)
        if text is None:
            continue
        why, spell = text_spell(saga, magus, text)
        if spell is None:
            return why, []
        if (spell.technique, spell.form) != (first.technique, first.form):
            return (
                f"{spell.name} is {spell.technique} {spell.form}: every spell "
                f"learned this season must be {first.technique} {first.form}."
            ), []
        if spell.level is None:
            return f"{spell.name} has no level.", []
        if spell.id == first.id or any(s.id == spell.id for s, _ in found):
            continue
        if not general_version(saga, spell) and any(
            k.spell_id == spell.id for k in magus.spells_known
        ):
            return f"{magus.name} already knows {spell.name}.", []
        found.append((spell, spell_total(spell)))
    return "", found


def work(
    saga: Saga,
    magus: Character,
    plan: SeasonPlan,
    *,
    experiment_die: int | None = None,
) -> tuple[list[str], LabWork | None]:
    """The problems with a lab plan, or what it does. `experiment_die` is
    the simple die an experimenting season rolled for its Lab Total (None:
    not rolled yet, a preview; 0: No Benefit's, the die and risk lost)."""
    beside = _digestion_problems(saga, magus, plan)
    if beside:
        return beside, None
    found, made = _work(saga, magus, plan, experiment_die)
    if made is not None and plan.experimenting and _tends_digestion(magus, plan):
        made.notes.append(
            "Experimenting while the extraction digests spoils it "
            f"({tmre_alchemy.PHILOSOPHIC_SOURCE})."
        )
    if made is not None and made.vis_cost:
        why = _waste(saga, magus, plan, made) or _over_limit(saga, magus, made)
        if why:
            return [why], None
    if made is not None and seeking(plan):
        goal = experiment.find_goal(magus, plan.research)
        name = made_name(made)
        if goal is not None and name and name in goal.discovered_from:
            return [
                f"{name.title()} already gave a Discovery toward {goal.name}: "
                "seek another with a different spell or enchantment."
            ], None
    return found, made


#: The activity categories (DE p. 291) each kind of lab work belongs to,
#: for the lab Flaws that forbid some (Missing Equipment, Elementary,
#: Restriction). Working from a Lab Text is work with texts too.
_CATEGORIES: dict[str, tuple[str, ...]] = {
    INVENT: ("Spells",),
    LAB_TEXT: ("Spells", "Texts"),
    TAUGHT_SPELLS: ("Spells",),
    EXTRACT: ("Vis Extraction",),
    LONGEVITY: ("Longevity Rituals",),
    "open_item": ("Items",),
    "instil_effect": ("Items",),
    "lesser_enchantment": ("Items",),
    "charged_item": ("Items",),
    "attune_talisman": ("Items",),
    "investigate_item": ("Items",),
    "bind_familiar": ("Familiar",),
    "empower_bond": ("Familiar",),
    "decode_lab_text": ("Texts",),
}


def categories(plan: SeasonPlan) -> tuple[str, ...]:
    """The activity categories a plan's lab work falls in, Experimentation
    among them when it is experimental."""
    found = _CATEGORIES.get(plan.activity, ())
    if plan.experimenting:
        found = (*found, lab.EXPERIMENTATION)
    return found


def _work(
    saga: Saga, magus: Character, plan: SeasonPlan, experiment_die: int | None
) -> tuple[list[str], LabWork | None]:
    lab_ = laboratory(saga, magus, plan)
    if lab_ is None:
        if plan.activity == laboratory_seasons.TAKE_OVER:
            return ["Choose the laboratory to take over."], None
        return ["Lab work needs a laboratory."], None
    taking = plan.activity == laboratory_seasons.TAKE_OVER and (
        laboratory_seasons.vacant(saga, lab_)
    )
    if lab_.owner_id != magus.id and not taking:
        if plan.activity == laboratory_seasons.TAKE_OVER:
            owner = saga.character(lab_.owner_id)
            who = owner.name if owner else "someone"
            return [
                f"{lab_.name} is {who}'s laboratory: only one with no owner "
                "can be taken over."
            ], None
        return [f"{magus.name} doesn't work in {lab_.name}."], None
    vf_ids = {vf.vf_id for vf in magus.virtues_flaws}
    if plan.experimenting:
        if plan.activity not in EXPERIMENTAL:
            return ["This lab work can't be done experimenting."], None
        if experiment.AVERSE in vf_ids:
            return [f"{magus.name} is Averse to Risk: no experimenting."], None
        # Seeking a Discovery limits the risk by Magic Theory; otherwise 0-3.
        most = (
            experiment.max_risk(experiment.risk_theory(magus, saga=saga))
            if seeking(plan)
            else experiment.MAX_RISK
        )
        if not 0 <= plan.risk <= most:
            return [
                f"The risk modifier is 0 to +{most}"
                + (" (by Magic Theory, seeking a Discovery)." if seeking(plan) else ".")
            ], None
    elif plan.activity in EXPERIMENTAL and experiment.PRONE in vf_ids:
        return [
            f"{magus.name} is Prone to Chance: this lab work must be experimental."
        ], None
    refused = lab_stats.forbidden(lab_, categories(plan))
    if refused:
        return [refused], None
    if plan.activity == experiment.STABILIZE:
        return _stabilize(saga, magus, plan)

    options = _options(saga, experiment_die)
    family = family_of(plan.activity)
    if family is not None:
        return family.work(saga, magus, plan, lab_, options)
    if plan.activity == TAUGHT_SPELLS:
        return _taught(saga, magus, plan, lab_)
    if plan.activity not in SPELL_ACTIVITIES:
        return _one_season_work(saga, magus, plan, lab_, options)
    return _spell_work(saga, magus, plan, lab_, experiment_die)


def recreated_spell(plan: SeasonPlan) -> str:
    """The flawed spell the plan recreates (its id in `plan.recreating`,
    "spell:<id>"), or ""."""
    kind, _, ident = plan.recreating.partition(":")
    return ident if kind == "spell" else ""


def _spell_work(
    saga: Saga,
    magus: Character,
    plan: SeasonPlan,
    lab_: Laboratory,
    experiment_die: int | None,
) -> tuple[list[str], LabWork | None]:
    """Inventing a spell, or learning spells from Lab Texts."""
    found, spell = _chosen_spell(saga, magus, plan)
    if spell is None:
        return found, None
    # Recreating a flawed spell invents the spell the magus knows again.
    flawed = recreated_spell(plan)
    if (
        spell.id != flawed
        and not general_version(saga, spell)
        and any(k.spell_id == spell.id for k in magus.spells_known)
    ):
        return [f"{magus.name} already knows {spell.name}."], None
    if needed := house_magic.learning_requirement(
        magus, spell, inventing=plan.activity == INVENT
    ):
        return [needed], None
    source = catalog.find_spell(
        saga, plan.design.source_spell_id if plan.design else None
    )
    if (
        source is not None
        and source.id != flawed
        and any(k.spell_id == source.id for k in magus.spells_known)
        and same_spell(source, spell)
    ):
        return [
            f"{magus.name} already knows {source.name}: change the design "
            "to invent a variant of it."
        ], None
    similar = lab.similar_spell_level(saga, magus, plan.similar_spell_id)
    # Working from a Lab Text is inventing the spell from it, its Lab Total
    # "calculated in exactly the same way" (DE p. 262): the Spells
    # Specialization and a similar spell count, with Texts besides.
    text = lab_text_of(saga, plan) if plan.activity == LAB_TEXT else None

    def spell_total(learned: Spell) -> lab.LabTotal:
        technique, form = requisite_arts(magus, learned)
        total = lab.lab_total(
            saga,
            magus,
            technique,
            form,
            lab_,
            activity=_TOTAL_ACTIVITY[INVENT]
            if plan.activity == LAB_TEXT
            else _TOTAL_ACTIVITY[plan.activity],
            days_missed=max(0, plan.days_away),
            experimenting=plan.experimenting,
            similar_spell_level=similar,
            from_lab_text=plan.activity == LAB_TEXT,
            others_text=text is not None and text.author_id != magus.id,
            hermetic_text=text is not None and hybrid.hermetic_source(saga, text),
        )
        return _with_options(
            magus,
            plan,
            technique,
            form,
            total,
            saga,
            [learned.technique, learned.form, *learned.requisites],
            experiment_die=experiment_die,
        )

    total = spell_total(spell)
    if lab.distraction_penalty(max(0, plan.days_away)) is None:
        return [
            f"{plan.days_away} days away from the laboratory: no lab work is "
            "possible this season (more than 20)."
        ], None
    level = spell.level
    if level is None:
        return [f"{spell.name} has no level."], None
    lab_total = int(total.total)
    result = LabWork(spell, total, level)
    if plan.activity == LAB_TEXT:
        why, more = _more_texts(saga, magus, plan, spell, spell_total)
        if why:
            return [why], None
        if more:
            # Several texts: the lowest of their Lab Totals against the sum
            # of their levels (DE pp. 262, 264).
            totals = [(lab_total, total), *((int(t.total), t) for _, t in more)]
            lab_total, total = min(totals, key=lambda pair: pair[0])
            level += sum(s.level or 0 for s, _ in more)
            result = LabWork(spell, total, level, more_spells=[s for s, _ in more])
            if lab_total < level:
                return [
                    f"Lab Total {lab_total} (the lowest) is below the "
                    f"{len(more) + 1} spells' levels together, {level}."
                ], None
        if lab_total < level:
            return [
                f"Lab Total {lab_total} is below {spell.name}'s level "
                f"{level}: the Lab Text can't be used yet."
            ], None
        result.finished = True
        return [], result
    if lab_total <= level:
        why = (
            f"Lab Total {lab_total} isn't above {spell.name}'s level "
            f"{level}: it can't be invented yet"
        )
        if not plan.experimenting:
            return [f"{why}."], None
        result.points_before = project_points(saga, magus, spell.id)
        result.too_low = experiment.too_low(why)
        return [], result
    result.points_before = project_points(saga, magus, spell.id)
    result.points_gained = lab.points_per_season(lab_total, level)
    result.finished = result.points_after >= level
    return [], result


def teacher_of(saga: Saga, plan: SeasonPlan) -> Character | None:
    return saga.character(plan.teacher_id) if plan.teacher_id else None


def _taught(
    saga: Saga, magus: Character, plan: SeasonPlan, lab_: Laboratory
) -> tuple[list[str], LabWork | None]:
    """A season learning spells from a teacher who knows them and spends
    the season teaching (DE p. 251)."""
    teacher = teacher_of(saga, plan)
    if teacher is None or teacher is magus:
        return ["Choose the magus who teaches the spells."], None
    teaching = next(
        (
            p
            for p in saga.season_plans
            if p.character_id == teacher.id
            and (p.season, p.year) == (plan.season, plan.year)
        ),
        None,
    )
    # "teach" is rules.activities.TEACH, which imports this module.
    if teaching is None or teaching.activity != "teach":
        return [
            f"{teacher.name} hasn't planned to Teach this season (teaching "
            "takes the teacher's season too)."
        ], None
    spells = [
        s
        for s in (catalog.find_spell(saga, i) for i in plan.taught_spell_ids)
        if s is not None
    ]
    if not spells:
        return ["Choose the spells to be taught."], None
    taught: list[spell_teaching.Taught] = []
    totals: list[lab.LabTotal] = []
    for spell in spells:
        if any(k.spell_id == spell.id for k in magus.spells_known):
            return [f"{magus.name} already knows {spell.name}."], None
        if not any(k.spell_id == spell.id for k in teacher.spells_known):
            return [f"{teacher.name} doesn't know {spell.name}."], None
        if spell.level is None:
            # A General spell is taught at the level the teacher knows it
            # (DE p. 313); one known at no level has none to teach.
            return [general_spells.not_set_reason(spell.name, teacher.name)], None
        if needed := house_magic.learning_requirement(magus, spell):
            return [needed], None
        technique, form = requisite_arts(magus, spell)
        mine = lab.lab_total(
            saga,
            magus,
            technique,
            form,
            lab_,
            activity="invent_spells",
            days_missed=max(0, plan.days_away),
        )
        mine = _with_options(
            magus,
            plan,
            technique,
            form,
            mine,
            saga,
            [spell.technique, spell.form, *spell.requisites],
        )
        technique, form = requisite_arts(teacher, spell)
        theirs = lab.lab_total(
            saga, teacher, technique, form, lab_, activity="invent_spells"
        )
        totals.append(mine)
        taught.append(spell_teaching.Taught(spell, int(mine.total), int(theirs.total)))
    found = spell_teaching.problems(taught, magus.name, teacher.name)
    if found:
        return found, None
    lowest = min(totals, key=lambda t: t.total)
    result = LabWork(
        spells[0],
        lowest,
        sum(one.level for one in taught),
        finished=True,
        more_spells=spells[1:],
    )
    return [], result


def vis_spent(work_: LabWork) -> dict[str, int]:
    """The pawns a season's work takes from the pool: its cost and any
    Waster of Vis wastes."""
    spent = dict(work_.vis_cost)
    for art, pawns in work_.vis_wasted.items():
        spent[art] = spent.get(art, 0) + pawns
    return spent


def _over_limit(saga: Saga, magus: Character, made: LabWork) -> str:
    """Why the season's vis is more than the magus can use in a season
    (twice Magic Theory, DE p. 250), whatever the work; "" when it isn't."""
    used = sum(vis_spent(made).values())
    # Verditius Elder Runes set the limit for enchanting a device.
    enchanting = made.device is not None
    limit_of = verditius.enchanting_vis_limit if enchanting else lab.vis_limit
    limit = limit_of(magus, saga=saga)
    if used <= limit:
        return ""
    why = verditius.vis_limit_text(magus) if enchanting else "twice Magic Theory"
    return (
        f"The season uses {used} pawns of vis; {magus.name} can handle {limit} "
        f"in a season ({why})." + lab_virtues.faerie_vis_note(magus, saga=saga)
    )


def _waste(saga: Saga, magus: Character, plan: SeasonPlan, made: LabWork) -> str:
    """Waster of Vis: the pawns it wastes, noted on the work; why the
    season can't be done when the pool or the magus's limit can't take
    them ("" when it can)."""
    made.vis_wasted = lab_virtues.wasted(magus, made.vis_cost)
    if not made.vis_wasted:
        return ""
    spent = vis_spent(made)
    limit = lab.vis_limit(magus, saga=saga)
    if sum(spent.values()) > limit:
        return (
            f"Waster of Vis: the work takes {sum(spent.values())} pawns with "
            f"those wasted; {magus.name} can handle {limit} in a season."
        )
    pool = vis_pool(saga, magus, plan)
    for art, pawns in spent.items():
        if pool.get(art.lower(), 0) < pawns:
            return (
                f"Waster of Vis: the work takes {pawns} pawns of {art} with "
                f"those wasted; {whose_vis(magus, plan)} raw vis has "
                f"{pool.get(art.lower(), 0)}."
            )
    return ""


def waste_note(work_: LabWork) -> str:
    """ "Waster of Vis: 1 pawn(s) of Vim wasted." ("" for none)."""
    if not work_.vis_wasted:
        return ""
    return (
        "Waster of Vis: "
        + ", ".join(f"{n} pawn(s) of {art}" for art, n in work_.vis_wasted.items())
        + " wasted."
    )


def lapsed(connection: ArcaneConnection, season: Season, year: int) -> bool:
    """Whether a temporary connection is no longer active in that season:
    its last season, when recorded, is before it (a year alone lasts to
    its Winter)."""
    if connection.fixed or connection.lasts_year is None:
        return False
    last = (
        SEASONS.index(connection.lasts_season)
        if connection.lasts_season in SEASONS
        else len(SEASONS) - 1
    )
    now = SEASONS.index(season) if season in SEASONS else 0
    return (year, now) > (connection.lasts_year, last)


def connection_of(saga: Saga, plan: SeasonPlan) -> ArcaneConnection | None:
    """The laboratory's Arcane Connection a plan fixes."""
    lab_ = saga.laboratory(plan.lab_id) if plan.lab_id else None
    if lab_ is None or not plan.connection_id:
        return None
    return next(
        (c for c in lab_.arcane_connections if c.id == plan.connection_id), None
    )


def subject_of(saga: Saga, magus: Character, plan: SeasonPlan) -> Character | None:
    """A Longevity Ritual's subject: the magus unless someone else is named."""
    if plan.subject_id and plan.subject_id != magus.id:
        return saga.character(plan.subject_id)
    return magus


def is_mundane(character: Character) -> bool:
    """Whether a Longevity Ritual works at half strength for `character`:
    neither a magus (nor anyone whose Arts are opened) nor someone with a
    Supernatural Ability (DE p. 262)."""
    if warping.opened_to_arts(character):
        return False
    return not any(a.category in SUPERNATURAL_CATEGORIES for a in character.abilities)


def age_of(saga: Saga, character: Character) -> int | None:
    born = character.background.year_born
    return None if born is None else saga.current_year - born


def longevity_vis(age: int) -> int:
    """Pawns a Longevity Ritual takes: the subject's age / 5, rounded up."""
    return max(0, round_up(age / 5))


def _short_of(pool: Mapping[str, int], cost: Mapping[Art, int], whose: str) -> str:
    """The first Art of a ritual's vis the pool hasn't enough of ("" when
    it has them all)."""
    for art, pawns in cost.items():
        held = pool.get(art.lower(), 0)
        if held < pawns:
            return (
                f"The ritual takes {pawns} pawns of {art} vis; {whose} raw vis "
                f"has {held}."
            )
    return ""


def _extraction(
    saga: Saga, magus: Character, plan: SeasonPlan, lab_: Laboratory, days: int
) -> tuple[list[str], LabWork | None]:
    """Extracting vis in a Magic aura: Vim, or a Form's with Hermetic
    Alchemy or its Extractor Virtue."""
    form = plan.extract_form
    if form and form not in lab_virtues.extraction_forms(magus):
        return [
            f"{magus.name} extracts only Vim vis: Form vis needs Hermetic "
            f"Alchemy or Extractor of {form} Vis."
        ], None
    # Form vis: the Creo Vim total with the Form as a requisite.
    art = "Vim"
    if form and scores.effective_art(magus, form, season=True) < scores.effective_art(
        magus, "Vim", season=True
    ):
        art = form
    total = lab.lab_total(
        saga,
        magus,
        "Creo",
        art,
        lab_,
        activity=_TOTAL_ACTIVITY[EXTRACT],
        days_missed=days,
        experimenting=plan.experimenting,
    )
    if lab_virtues.has(magus, lab_virtues.ALCHEMY) and plan.shape_bonus > 0:
        capped = min(plan.shape_bonus, lab.shape_material_cap(magus, saga=saga))
        total = lab.with_lines(
            total,
            [
                Line(
                    "Shape and material (Hermetic Alchemy)",
                    amount=capped,
                    source=lab_virtues.ALCHEMY_SOURCE,
                ),
            ],
        )
    total = _with_options(magus, plan, "Creo", art, total, saga)
    lab_total = max(0, int(total.total))
    if form:
        divisor = lab_virtues.form_extraction_divisor(magus, form)
        pawns = max(0, round_up(lab_total / divisor))
    else:
        pawns = lab.vis_extracted(lab_total)
    return [], LabWork(
        None,
        total,
        0,
        finished=True,
        vis_gained=pawns,
        vis_gained_art=form or "Vim",
    )


def _one_season_work(
    saga: Saga,
    magus: Character,
    plan: SeasonPlan,
    lab_: Laboratory,
    options: lab.LabOptions,
) -> tuple[list[str], LabWork | None]:
    """Extracting vis, fixing an Arcane Connection or a Longevity Ritual."""
    days = max(0, plan.days_away)
    if lab.distraction_penalty(days) is None:
        return [
            f"{plan.days_away} days away from the laboratory: no lab work is "
            "possible this season (more than 20)."
        ], None
    if plan.activity == FIX_AC:
        return _fix_connection(saga, magus, plan)
    if plan.activity == EXTRACT:
        return _extract(saga, magus, plan, lab_, days)
    return _longevity(saga, magus, plan, lab_, days, options)


def _fix_connection(
    saga: Saga, magus: Character, plan: SeasonPlan
) -> tuple[list[str], LabWork | None]:
    """Fixing an Arcane Connection: a pawn of Vim, while it is still active."""
    pool = vis_pool(saga, magus, plan)
    connection = connection_of(saga, plan)
    if connection is None:
        return [
            "Choose the Arcane Connection to fix (they're kept on the "
            "laboratory's Inventory tab)."
        ], None
    if connection.fixed:
        return [f"The Arcane Connection to {connection.to} is already fixed."], None
    if lapsed(connection, plan.season, plan.year):
        return [
            f"The Arcane Connection to {connection.to} is no longer active "
            f"by {plan.season} {plan.year}: fixing needs it active as the "
            "season starts (DE p. 250)."
        ], None
    if pool.get("vim", 0) < 1:
        return [
            f"Fixing an Arcane Connection takes 1 pawn of Vim vis; "
            f"{whose_vis(magus, plan)} raw vis has none."
        ], None
    total = lab.LabTotal(total=0, lines=[])
    return [], LabWork(None, total, 0, finished=True, vis_cost={"Vim": 1})


def _extract(
    saga: Saga, magus: Character, plan: SeasonPlan, lab_: Laboratory, days: int
) -> tuple[list[str], LabWork | None]:
    """Extracting vis: only in a Magic aura."""
    strength, realm = lab.lab_aura(saga, lab_)
    if realm != "Magic":
        return [
            f"Vis is extracted only in a Magic aura; {lab_.name}'s is {realm}."
        ], None
    if strength <= 0:
        return [
            f"Vis is extracted only where there is a Magic aura; "
            f"{lab_.name}'s is {strength} (DE p. 250)."
        ], None
    return _extraction(saga, magus, plan, lab_, days)


def _longevity(
    saga: Saga,
    magus: Character,
    plan: SeasonPlan,
    lab_: Laboratory,
    days: int,
    options: lab.LabOptions,
) -> tuple[list[str], LabWork | None]:
    """A Longevity Ritual, for the magus or for someone else."""
    pool = vis_pool(saga, magus, plan)
    subject = subject_of(saga, magus, plan)
    if subject is None:
        return ["Choose who the Longevity Ritual is for."], None
    if subject is not magus:
        busy = next(
            (
                p
                for p in saga.season_plans
                if p.character_id == subject.id
                and (p.season, p.year) == (plan.season, plan.year)
                and not (p.activity == LONGEVITY_SUBJECT and p.subject_id == magus.id)
            ),
            None,
        )
        if busy is not None:
            return [
                f"{subject.name} has other plans for {plan.season} {plan.year}: "
                "the subject spends the season with the magus."
            ], None
    age = age_of(saga, subject)
    if age is None:
        return [f"Set {subject.name}'s Year Born: the ritual's vis is by age."], None
    if plan.extra_vis < 0:
        return ["Extra vis can't be negative."], None
    total = lab.lab_total(
        saga,
        magus,
        "Creo",
        "Corpus",
        lab_,
        activity=_TOTAL_ACTIVITY[LONGEVITY],
        days_missed=days,
        experimenting=plan.experimenting,
    )
    total = options(magus, plan, "Creo", "Corpus", total)
    extra: list[Line] = []
    if plan.extra_vis:
        extra.append(Line("Extra vis", amount=plan.extra_vis, source=LONGEVITY_SOURCE))
    total = lab.with_lines(total, extra)
    if any(vf.vf_id == DIFFICULT_LONGEVITY for vf in subject.virtues_flaws):
        # Halves the whole Lab Total, rounded down (rounding.py).
        total = lab.with_lines(
            total,
            halvings=[
                Line(
                    f"Difficult Longevity Ritual ({subject.name}): halved",
                    multiplier=0.5,
                    source=DIFFICULT_LONGEVITY_SOURCE,
                ),
            ],
        )
    lab_total = int(total.total)
    if subject is not magus and lab_total < LONGEVITY_FOR_OTHERS:
        return [
            f"Lab Total {lab_total}: a Longevity Ritual for someone else needs "
            f"{LONGEVITY_FOR_OTHERS}."
        ], None
    pawns = longevity_vis(aging.effective_age(subject, age)) + plan.extra_vis
    limit = lab.vis_limit(magus, saga=saga)
    if pawns > limit:
        return [
            f"The ritual takes {pawns} pawns of vis; {magus.name} can handle "
            f"{limit} in a season designing it (twice Magic Theory; TMRE p. 42)."
        ], None
    wrong, cost = longevity_payment.payment(saga, pawns, plan.vis_art, plan.vis_mix)
    if wrong:
        return [wrong], None
    short = _short_of(pool, cost, whose_vis(magus, plan))
    if short:
        return [short], None
    result = LabWork(
        None,
        total,
        0,
        finished=True,
        vis_cost={art: pawns for art, pawns in cost.items()},
        subject=subject,
        longevity=lab.longevity_modifier(
            max(0, lab_total), mundane=is_mundane(subject)
        ),
        notes=[
            breakthroughs_moh.longevity_note(
                magus, subject, from_lab_text=plan.fertile_text
            )
        ],
    )
    return [], result


@dataclass(frozen=True)
class RitualAgain:
    """A Longevity Ritual performed again from its Lab Text:
    who it is for, the aging-roll modifier it restores, and the vis: its
    pawns, and the pawns of each Art paid."""

    subject: Character
    modifier: int
    pawns: int
    paid: dict[Art, int]


def ritual_subject(saga: Saga, text: Book) -> Character | None:
    """The character a Longevity Ritual's text was written for."""
    return next((c for c in saga.characters if c.name == text.ritual_subject), None)


def ritual_again(
    saga: Saga,
    magus: Character,
    lab_: Laboratory,
    text: Book,
    vis_art: str,
    vis_from: str,
    vis_mix: Mapping[Art, int] | None = None,
) -> tuple[list[str], RitualAgain | None]:
    """Performing a Longevity Ritual again from its Lab Text: no season,
    only the vis (the subject's age / 5 pawns, and the extra vis it was
    first made with, which must be spent every time), in `vis_art` and the
    other Arts of `vis_mix` (longevity_payment.payment), no more of each Art
    than the magus's score in it, as for a ritual spell (DE p. 261; TMRE
    p. 42). It is the same
    ritual, for the same subject, at the Lab Total it was made with (the
    text's level)."""
    if text.type != "Lab Text" or text.text_kind != TEXT_LONGEVITY:
        return [f"{text.name} isn't the Lab Text of a Longevity Ritual."], None
    if not library.can_read(saga, magus, text) and not lab_virtues.remembers(
        magus, text
    ):
        return [f"{magus.name} can't get at {text.name}."], None
    if not book_seasons.can_use_lab_text(magus, text):
        return [
            f"{text.name} is {book_seasons.author_name(saga, text)}'s raw text: "
            "decode it first (or have it rewritten for general use)."
        ], None
    subject = ritual_subject(saga, text)
    if subject is None:
        named = text.ritual_subject or "no one"
        return [
            f"{text.name} is for {named}, who isn't a character of this saga: "
            "a ritual is made for one person."
        ], None
    age = age_of(saga, subject)
    if age is None:
        return [f"Set {subject.name}'s Year Born: the ritual's vis is by age."], None
    pawns = longevity_vis(aging.effective_age(subject, age)) + max(
        0, text.ritual_extra_vis
    )
    wrong, cost = longevity_payment.payment(saga, pawns, vis_art, vis_mix or {})
    if wrong:
        return [wrong], None
    # Performed from its Lab Text: each Art's vis at most that Art's score.
    for art, paid in cost.items():
        over = lab.ritual_vis_problem(magus, art, paid, saga=saga)
        if over:
            return [over], None
    plan = SeasonPlan(
        magus.id,
        saga.current_year,
        saga.current_season,
        LONGEVITY,
        lab_id=lab_.id,
        vis_from=vis_from,
    )
    short = _short_of(vis_pool(saga, magus, plan), cost, whose_vis(magus, plan))
    if short:
        return [short], None
    modifier = lab.longevity_modifier(
        max(0, book_seasons.text_level(text, saga)), mundane=is_mundane(subject)
    )
    return [], RitualAgain(subject, modifier, pawns, cost)


def made_name(work_: LabWork) -> str:
    """The lower-case name of the spell or enchantment a lab work makes
    ("" for other work): what a Discovery is recorded against."""
    made = work_.spell or work_.effect
    return (getattr(made, "name", "") or "").strip().lower()


def made_arts(work_: LabWork, plan: SeasonPlan) -> tuple[str, str]:
    """The Technique and Form a lab work uses: its spell's, effect's or
    power's, Creo Corpus for a Longevity Ritual, else the plan's (Vim
    when none is named). A Discovery's experience goes to one of them."""
    made = work_.spell or work_.effect or work_.power
    technique = getattr(made, "technique", "") or ""
    form = getattr(made, "form", "") or ""
    if not (technique and form) and plan.activity == LONGEVITY:
        return "Creo", "Corpus"
    return (
        technique or plan.technique or "Vim",
        form or plan.form or "Vim",
    )


def seeking(plan: SeasonPlan) -> bool:
    """Whether an experiment seeks a Discovery (it names a research goal)."""
    return plan.experimenting and bool(plan.research.strip())


def _stabilize(
    saga: Saga, magus: Character, plan: SeasonPlan
) -> tuple[list[str], LabWork | None]:
    """Stabilizing a Discovery: the experiment that made it, repeated
    exactly: its seasons, Lab Total, risk and vis (in the first season)."""
    found = experiment.find_goal(magus, plan.research)
    if found is None or not found.pending_magnitude:
        return ["Choose a research goal with a Discovery to stabilize."], None
    if found.retry_season and (plan.season, plan.year) != (
        found.retry_season,
        found.retry_year,
    ):
        return [
            "A failed stabilization must be tried again the next season "
            f"({found.retry_season} {found.retry_year}); later, the Discovery "
            "is lost."
        ], None
    cost: dict[str, int] = {}
    if not found.stabilizing_seasons and found.discovery_vis:
        art = found.discovery_vis_art or "Vim"
        held = vis_pool(saga, magus, plan).get(art.lower(), 0)
        if held < found.discovery_vis:
            return [
                f"The experiment takes {found.discovery_vis} pawns of {art} vis; "
                f"{whose_vis(magus, plan)} raw vis has {held}."
            ], None
        cost = {art: found.discovery_vis}
    total = lab.LabTotal(
        total=found.discovery_lab_total,
        lines=[
            Line(
                "The Discovery's experiment, repeated",
                amount=found.discovery_lab_total,
                source=experiment.RESEARCH_SOURCE,
            )
        ],
    )
    seasons_ = max(1, found.discovery_seasons)
    work_ = LabWork(
        None,
        total,
        seasons_,
        points_before=found.stabilizing_seasons,
        points_gained=1,
        finished=found.stabilizing_seasons + 1 >= seasons_,
        vis_cost=cost,
    )
    work_.research_magnitude = found.pending_magnitude
    return [], work_


def _taming(
    saga: Saga,
    magus: Character,
    plan: SeasonPlan,
    lab_: Laboratory,
    options: lab.LabOptions,
) -> tuple[list[str], LabWork | None]:
    """Hermetic taming (Realms of Power: Magic): the creature housed in the
    lab; Rego + its Form Lab Total (+ Animal Handling + Animal Ken) - its
    Might each season, until the points exceed its Might (DE p. 384)."""
    if not plan.title.strip():
        return ["Name the creature."], None
    if not plan.form:
        return ["Choose the creature's Form."], None
    might = plan.book_level or 0
    if might <= 0:
        return ["Type the creature's Might."], None
    total = lab.lab_total(
        saga,
        magus,
        "Rego",
        plan.form,
        lab_,
        days_missed=max(0, plan.days_away),
        experimenting=plan.experimenting,
    )
    extra = [
        Line(name, amount=score, source=TAMING_SOURCE)
        for name in ("Animal Handling", "Animal Ken")
        if (score := scores.effective_ability(magus, name, season=True))
    ]
    # +1 for every 5 levels of the best taming Lab Text of the same Form
    # the magus can consult (DE p. 384).
    texts = [
        b.level or 0
        for b in saga.books
        if b.type == "Lab Text"
        and b.name.startswith("Lab Text: taming")
        and b.form == plan.form
        and library.can_read(saga, magus, b)
    ]
    if texts and max(texts) >= 5:
        extra.append(
            Line(
                f"Taming Lab Text (level {max(texts)})",
                amount=max(texts) // 5,
                source=TAMING_SOURCE,
            )
        )
    total = lab.with_lines(total, extra)
    total = options(magus, plan, "Rego", plan.form, total)
    gained = int(total.total) - might
    if gained <= 0:
        return [
            f"Lab Total {int(total.total)} isn't above the creature's Might {might}."
        ], None
    record = next(
        (
            p
            for p in magus.progress
            if p.kind == "taming" and p.name == plan.title.strip() and not p.done
        ),
        None,
    )
    # Only consecutive seasons keep the points (DE p. 384).
    before = supplement_work.kept_points(record, plan.season, plan.year)
    result = LabWork(
        None,
        total,
        might,
        points_before=before,
        points_gained=gained,
        points_needed=supplement_work.taming_need(might),
        finished=supplement_work.tames(before + gained, might),
    )
    more = supplement_work.more_tamed(
        gained, might, scores.effective_ability(magus, "Animal Handling", season=True)
    )
    if more:
        result.notes.append(
            f"Enough to tame {more} more of the same kind this season, sharing "
            "the points (at most Animal Handling more, DE p. 384)."
        )
    return [], result


def decode_key(magus: Character, author: str) -> str:
    return f"decode:{magus.id}:{author}"


def _decode(
    saga: Saga, magus: Character, plan: SeasonPlan, lab_: Laboratory
) -> tuple[list[str], LabWork | None]:
    """Decoding another magus's Lab Texts: the Lab Total in the text's
    Technique + Form each season, until the points reach its level; points
    start at the highest level of his already decoded."""
    text = lab_text_of(saga, plan)
    if text is None or text.type != "Lab Text":
        return ["Choose the Lab Text to decode."], None
    if not library.can_read(saga, magus, text):
        return [f"{magus.name} can't get at {text.name}."], None
    if book_seasons.can_use_lab_text(magus, text):
        return [f"{magus.name} can already read {text.name}."], None
    arts = book_seasons.decode_total_arts(saga, text)
    if arts is None:
        return [f"{text.name} doesn't record its Technique and Form."], None
    level = book_seasons.text_level(text, saga)
    total = lab.lab_total(
        saga,
        magus,
        arts[0],
        arts[1],
        lab_,
        activity="learn_from_lab_text",
        days_missed=max(0, plan.days_away),
        experimenting=plan.experimenting,
    )
    total = _with_options(magus, plan, arts[0], arts[1], total, saga)
    if lab.distraction_penalty(max(0, plan.days_away)) is None:
        return [
            f"{plan.days_away} days away from the laboratory: no lab work is "
            "possible this season (more than 20)."
        ], None
    author = book_seasons.author_key(text)
    before = max(
        project_points_key(saga, decode_key(magus, author)),
        book_seasons.access_level(magus, author),
    )
    gained = max(0, int(total.total))
    if gained <= 0:
        return ["The Lab Total is 0: no progress is possible."], None
    return [], LabWork(
        None,
        total,
        level,
        points_before=before,
        points_gained=gained,
        finished=before + gained >= level,
        access=(magus.id, author, level),
    )


def project_points_key(saga: Saga, key: str) -> int:
    return next((p.points for p in saga.lab_projects if p.spell_id == key), 0)


RECREATING_SOURCE = (
    "Ars Magica Definitive Edition, Arcane Experimentation, Extraordinary "
    "Results, p. 274"
)
#: A Magical Focus's parameter naming the Techniques and Forms it spans.
FOCUS_ARTS = "arts"


def focus_arts(magus: Character) -> frozenset[str]:
    """The Arts the magus's Magical Focus records it spans (none recorded:
    whether it applies is ticked on each plan)."""
    for vf in magus.virtues_flaws:
        if "magical_focus" in vf.vf_id:
            raw = str(vf.params.get(FOCUS_ARTS) or "")
            return frozenset(a.strip().title() for a in raw.split(",") if a.strip())
    return frozenset()


def in_focus(
    magus: Character, technique: str, form: str, requisites: Sequence[str] = ()
) -> bool:
    """Whether work with `technique` and `form` (and `requisites`) falls in
    the focus by its Arts: a Technique of the work's among those it names
    (any, if none), and a Form of the work's among those it names (any, if
    none). A requisite counts: the lowest applicable score may be a
    requisite's (DE p. 94). A focus narrower than its Arts (birds, within
    Animal) is the troupe's to untick."""
    arts = focus_arts(magus)
    if not arts:
        return False
    techniques = arts & set(TECHNIQUES)
    forms = arts & set(FORMS)
    work = {technique, form, *requisites}
    return (not techniques or bool(work & techniques)) and (
        not forms or bool(work & forms)
    )


def theory_specialty(magus: Character) -> str:
    """The magus's Magic Theory Specialty ("" without one)."""
    ability = next((a for a in magus.abilities if a.name == "Magic Theory"), None)
    return (ability.specialty or "") if ability else ""


def _options(saga: Saga, experiment_die: int | None = None) -> lab.LabOptions:
    """_with_options as the LabOptions a family's work calls, with the
    saga and the experiment's simple die (if any) already given."""

    def options(
        m: Character,
        p: SeasonPlan,
        technique: str,
        form: str,
        total: lab.LabTotal,
        requisites: Sequence[str] = (),
    ) -> lab.LabTotal:
        return _with_options(
            m,
            p,
            technique,
            form,
            total,
            saga,
            requisites,
            experiment_die=experiment_die,
        )

    return options


def _with_options(
    magus: Character,
    plan: SeasonPlan,
    technique: str,
    form: str,
    total: lab.LabTotal,
    saga: Saga | None = None,
    requisites: Sequence[str] = (),
    *,
    experiment_die: int | None = None,
) -> lab.LabTotal:
    """The Lab Total with the plan's options (`requisites`: every Art the
    work names, its own Technique and Form included, for its Magical Focus,
    since `technique` and `form` may be requisites standing in): a Magical
    Focus counts the lowest applicable Art twice, a requisite included (DE
    p. 94), a Magic Theory Specialty that applies adds 1, any
    other modifier the troupe allows, an experiment's simple die (work()'s
    `experiment_die`) and risk, and the Virtues and Flaws of
    rules.lab_virtues (Potent Magic, a Laboratory Horoscope... and the
    halvings, last)."""
    extra = _chosen_lines(
        magus, plan, technique, form, saga, requisites, experiment_die
    )
    if saga is not None:
        extra += _helper_lines(saga, magus, plan, technique, form)
    virtues, notes = lab_virtues.option_lines(
        magus,
        plan,
        enchanting=plan.activity in _ENCHANTING,
        talisman=_in_own_talisman(saga, magus, plan),
        binding=plan.activity == familiar_seasons.BIND,
        horoscope_score=lab_virtues.horoscope_score(magus),
        faerie_work=_faerie_work(saga, plan),
    )
    extra += virtues
    alchemy, why = common_magics.lab_lines(
        magus,
        enchanting=plan.activity in _ENCHANTING,
        experimenting=plan.experimenting and plan.activity in EXPERIMENTAL,
        saga=saga,
    )
    extra += alchemy
    notes += why
    # House Bjornaer's Sensory Magic adds Heartbeast inventing its spells.
    if plan.activity == INVENT:
        sensory = bjornaer.sensory_line(
            magus, plan.design or (the_spell(saga, plan) if saga is not None else None)
        )
        if sensory is not None:
            extra.append(sensory)
    # Philosophic Alchemy: tending a digestion distracts the other work.
    if _tends_digestion(magus, plan):
        extra.append(tmre_alchemy.tending_line(plan.days_away))
    halvings = lab_virtues.halving_lines(magus, plan, _design_range(saga, plan))
    return lab.with_lines(total, extra, halvings, notes)


def _chosen_lines(
    magus: Character,
    plan: SeasonPlan,
    technique: str,
    form: str,
    saga: Saga | None,
    requisites: Sequence[str],
    experiment_die: int | None,
) -> list[Line]:
    """The terms the plan itself asks for: a Magical Focus, Magic Theory
    Specialty, Chthonic Magic, a recreated experiment, another modifier, the
    lab's Mastery and the Experimentation die (`experiment_die`)."""
    extra: list[Line] = []
    focused = plan.focus or (
        plan.focus_by_arts and in_focus(magus, technique, form, requisites)
    )
    if focused and casting_virtues.has_focus(magus):
        extra.append(focus_line(magus, technique, form, requisites, season=True))
    if plan.theory_specialty and theory_specialty(magus):
        extra.append(
            Line(
                f"Magic Theory Specialty ({theory_specialty(magus)})",
                amount=1,
                source=lab.SOURCE,
            )
        )
    if plan.chthonic and (more := hybrid.chthonic_theory(magus)):
        extra.append(
            Line(
                "Chthonic Magic for Magic Theory",
                amount=more,
                source=hybrid.CHTHONIC_SOURCE,
            )
        )
    if plan.recreating_theory:
        extra.append(
            Line(
                "Recreating a flawed experiment (Magic Theory again)",
                amount=plan.recreating_theory,
                source=RECREATING_SOURCE,
            )
        )
    if plan.other_modifier:
        extra.append(Line("Other", amount=plan.other_modifier, source=""))
    extra += lab.lab_mastery_lines(saga, magus, plan.similar_spell_id)
    if plan.experimenting and plan.activity in EXPERIMENTAL:
        die = experiment_die
        # Seeking a Discovery, the risk goes on the chart roll only.
        risk = 0 if seeking(plan) else plan.risk
        # A die of 0 (a simple die never shows one) is No Benefit's: the
        # die and the risk lost.
        extra.append(
            Line(
                "Experimentation (No Benefit: die and risk lost)"
                if die == 0
                else f"Experimentation (simple die {die if die is not None else '?'}"
                + (f" + risk {risk})" if risk else ")"),
                amount=(die or 0) + risk,
                source=experiment.SOURCE,
            )
        )
    return extra


def _helper_lines(
    saga: Saga, magus: Character, plan: SeasonPlan, technique: str, form: str
) -> list[Line]:
    """What the assistants Leadership allows add, and a bound familiar's help."""
    extra: list[Line] = []
    activity = _TOTAL_ACTIVITY.get(plan.activity) or _HELPER_ACTIVITY.get(plan.activity)
    experimenting = plan.experimenting and plan.activity in EXPERIMENTAL
    helpers = laboratory_seasons.assistants(saga, magus, plan)
    for helper in helpers[: lab.max_assistants(magus, saga=saga)]:
        aid = lab.helper_lines(
            helper, technique, form, activity, experimenting=experimenting
        )
        extra += aid
        # An apprentice's uncontrolled Turbulence halves his aid
        # (Apprentices p. 56).
        extra += turbulence.halved_aid_lines(saga, helper, plan, aid)
    # A bound familiar with Magic Theory helps too, besides the
    # assistants Leadership allows (DE p. 265).
    familiar = saga.familiar_of(magus.id)
    if (
        familiar is not None
        and plan.activity not in _HELPER_ACTIVITY_SELF
        and scores.effective_ability(familiar, "Magic Theory", season=True)
    ):
        extra += lab.helper_lines(
            familiar,
            technique,
            form,
            activity,
            experimenting=experimenting,
            label="familiar",
        )
    return extra


#: Lab work that makes an enchanted device (Planetary Magic's horoscope).
_ENCHANTING: tuple[str, ...] = (
    enchant_seasons.INSTIL,
    enchant_seasons.LESSER_WORK,
    enchant_seasons.CHARGED_WORK,
)


def _in_own_talisman(saga: Saga | None, magus: Character, plan: SeasonPlan) -> bool:
    """Instilling an effect in the magus's own talisman (Hubris's)."""
    if saga is None or plan.activity != enchant_seasons.INSTIL:
        return False
    device = enchant_seasons.device_of(saga, plan)
    return (
        device is not None
        and device.talisman
        and enchantment.talisman_magus_id(device) == magus.id
    )


def _faerie_work(saga: Saga | None, plan: SeasonPlan) -> bool:
    """Whether the season draws on Faerie Magic: experimenting, or
    inventing a spell with the Mystery's own parameters (DE p. 238)."""
    if plan.experimenting and plan.activity in EXPERIMENTAL:
        return True
    if plan.activity != INVENT:
        return False
    spell = plan.design or (the_spell(saga, plan) if saga is not None else None)
    return spell is not None and spell_levels.FAERIE_MAGIC in {
        v
        for e in spell_levels.parameters_of(spell.range, spell.duration, spell.target)
        for v in e.granted_by
    }


def _design_range(saga: Saga | None, plan: SeasonPlan) -> str | None:
    """The Range of the spell or effect a season designs (Short-Ranged
    Magic's), or None for work that designs nothing."""
    if plan.activity == INVENT:
        if plan.design is not None:
            return plan.design.range
        spell = the_spell(saga, plan) if saga is not None else None
        return spell.range if spell is not None else None
    if saga is not None and plan.activity in _ENCHANTING:
        device = enchant_seasons.device_of(saga, plan)
        effect = enchant_seasons.effect_of(device, plan) if device else None
        return effect.range if effect is not None else None
    return None


#: Lab work that can be done experimenting (not from a Lab Text).
EXPERIMENTAL: tuple[str, ...] = (
    INVENT,
    LONGEVITY,
    enchant_seasons.INSTIL,
    enchant_seasons.LESSER_WORK,
    enchant_seasons.CHARGED_WORK,
    enchant_seasons.INVESTIGATE,
    familiar_seasons.BIND,
    familiar_seasons.EMPOWER,
    TAMING,
)
#: Lab work that can take several seasons, points carried between them.
MULTI_SEASON: tuple[str, ...] = (
    experiment.STABILIZE,
    TAMING,
    INVENT,
    enchant_seasons.INSTIL,
    familiar_seasons.EMPOWER,
    book_seasons.DECODE_TEXT,
)


def seasons_left(work_: LabWork) -> int:
    """Seasons still needed after this one (0 when this one finishes it)."""
    if work_.finished or not work_.points_gained:
        return 0
    remaining = (work_.points_needed or work_.level) - work_.points_after
    return round_up(remaining / work_.points_gained)


# -- Philosophic Alchemy: a digestion beside the season's lab work -------------


def _tends_digestion(magus: Character, plan: SeasonPlan) -> bool:
    """Whether the plan's lab work runs beside a digestion of the magus's
    (a vis extraction can't: one extraction at a time)."""
    return plan.activity != EXTRACT and (
        tmre_alchemy.digestion_in(magus, plan.season, plan.year) is not None
    )


def _digestion_problems(saga: Saga, magus: Character, plan: SeasonPlan) -> list[str]:
    """What a digestion running this season forbids: another vis
    extraction, a second laboratory, and lab work its seven days and the
    days away leave no time for."""
    digestion = tmre_alchemy.digestion_in(magus, plan.season, plan.year)
    if digestion is None or plan.activity == LONGEVITY_SUBJECT:
        return []
    if plan.activity == EXTRACT:
        return [
            f"{magus.name} has a digestion running: no other vis extraction this "
            f"season ({tmre_alchemy.PHILOSOPHIC_SOURCE})."
        ]
    if plan.lab_id and digestion.lab_id and plan.lab_id != digestion.lab_id:
        there = saga.laboratory(digestion.lab_id)
        return [
            f"The digestion is in {there.name if there else 'another laboratory'}: "
            "a magus can't keep two laboratories at once "
            f"({tmre_alchemy.PHILOSOPHIC_SOURCE})."
        ]
    why = tmre_alchemy.tending_problem(plan.days_away)
    return [why] if why else []


def digestion_specialty(magus: Character) -> str:
    """The magus's Magic Theory Specialty if it applies to a digestion: one
    naming Creo or Vim, the Arts of its extraction (DE pp. 158, 168; TMRE
    pp. 40-41). The Form of a Form's vis is a requisite and doesn't count,
    even when it is the lower Art."""
    specialty = theory_specialty(magus)
    words = specialty.casefold()
    return specialty if "creo" in words or "vim" in words else ""


def digestion_season(
    saga: Saga,
    magus: Character,
    digestion: Digestion,
    season: Season,
    year: int,
    days_away: int,
) -> tuple[list[str], LabWork | None]:
    """A season of a digestion of the magus's: its alchemical Creo Vim Lab
    Total (the Form as a requisite for a Form's vis), less its days away,
    worked out as a vis extraction in its laboratory's Magic aura -- spaces
    are always Creo Vim (TMRE p. 41)."""
    plan = SeasonPlan(
        magus.id,
        year,
        season,
        EXTRACT,
        lab_id=digestion.lab_id,
        days_away=max(0, days_away),
        extract_form=""
        if digestion.product == tmre_alchemy.DIGEST_SPACES
        else digestion.form,
        shape_bonus=digestion.shape_bonus,
        vis_from=digestion.vis_from,
        theory_specialty=digestion.theory_specialty
        and bool(digestion_specialty(magus)),
    )
    lab_ = laboratory(saga, magus, plan)
    if lab_ is None:
        return ["The digestion's laboratory is gone."], None
    return _one_season_work(saga, magus, plan, lab_, _options(saga))


# -- the families of lab work --
#
# Each family of lab work says how a season of it is worked out, and is
# named so seasons.lab_apply can apply it (its FAMILY_APPLIERS). The checks
# every lab season shares (a laboratory of the magus's own, experimenting,
# the lab's restrictions) stay in _work.
#
# Pattern: the activity registry (Strategy, reduced to a dict), as
# activities.HANDLERS: a new family is one entry here and one applier.

#: How a family works out one season: the plan's problems, or its work.
FamilyWork = Callable[
    [Saga, Character, SeasonPlan, Laboratory, lab.LabOptions],
    tuple[list[str], LabWork | None],
]

ENCHANTING, FAMILIAR, LAB_BUILDING, TAMING_FAMILY, DECODING = (
    "enchanting",
    "familiar",
    "laboratory",
    "taming",
    "decoding",
)


@dataclass(frozen=True)
class LabFamily:
    """One family of lab work: its name, its activities and how a season
    of it is worked out."""

    name: str
    activities: frozenset[str]
    work: FamilyWork


def _without_options(
    work_: Callable[
        [Saga, Character, SeasonPlan, Laboratory], tuple[list[str], LabWork | None]
    ],
) -> FamilyWork:
    """A family's work that needs no Lab Total options."""
    return lambda saga, magus, plan, lab_, _options: work_(saga, magus, plan, lab_)


FAMILIES: tuple[LabFamily, ...] = (
    LabFamily(ENCHANTING, frozenset(enchant_seasons.ACTIVITIES), enchant_seasons.work),
    LabFamily(FAMILIAR, frozenset(familiar_seasons.ACTIVITIES), familiar_seasons.work),
    LabFamily(
        LAB_BUILDING,
        frozenset(laboratory_seasons.ACTIVITIES),
        _without_options(laboratory_seasons.work),
    ),
    LabFamily(TAMING_FAMILY, frozenset({TAMING}), _taming),
    LabFamily(
        DECODING, frozenset({book_seasons.DECODE_TEXT}), _without_options(_decode)
    ),
)

#: Each activity of a family, and its family.
_FAMILY_OF: Mapping[str, LabFamily] = {
    activity: family for family in FAMILIES for activity in family.activities
}


def family_of(activity: str) -> LabFamily | None:
    """The family of lab work `activity` belongs to; None for the rest
    (spells, Stabilizing, being taught spells, one-season work)."""
    return _FAMILY_OF.get(activity)
