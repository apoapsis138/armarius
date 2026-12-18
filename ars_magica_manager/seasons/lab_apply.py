"""Applying a season's lab work: inventing, enchanting, familiars,
supplement activities, book work, taming, experiments and Discoveries."""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping, MutableMapping, Sequence
from dataclasses import replace

from .. import (
    book_kinds,
    record_links,
    research_text,
    spell_parameters,
    staged_projects,
    storage,
    story_lines,
    vis,
)
from .. import books as bk
from .. import familiars as fam
from .. import spells as spl
from ..arts import Art, art_or
from ..markup import plural
from ..models import (
    SEASONS,
    TEXT_OTHER,
    Ability,
    ArcaneConnection,
    Book,
    Breakthrough,
    Character,
    DiaryEntry,
    Familiar,
    Laboratory,
    LabProject,
    Ordeal,
    Progress,
    ResearchAttempt,
    Saga,
    ScoredTrait,
    SeasonPlan,
    SeasonRecordLine,
    Spell,
    StationReached,
    Stirps,
    VirtueFlawInstance,
    assign_laboratory,
    new_instance_id,
    next_season,
)
from ..models.character import ORDEAL_SIZES, ResearchKind
from ..models.common import is_one_of
from ..rules import activities as rules
from ..rules import ancient_integrations as ancient
from ..rules import (
    apothecary,
    clergy,
    enchantment,
    hermetic_projects,
    lab_items,
    lab_seasons,
    longevity_payment,
    merchants,
    philosophy,
    research,
    rituals,
    scholarship,
    tmre_alchemy,
    verditius,
    work_virtues,
)
from ..rules import book_seasons as bs
from ..rules import creation_access as access
from ..rules import creation_characteristics as cch
from ..rules import enchant_seasons as es
from ..rules import experiment as ex
from ..rules import familiar_seasons as fs
from ..rules import lab as lab_rules
from ..rules import laboratory_seasons as ls
from ..rules import supplement_work as sw
from ..rules import viresculture as vc
from ..rules.season_work import city_guild as cg
from ..rules.xp import add_xp
from ..story_kinds import TALE, THREAT
from ..world import lives_seasons
from . import chance, twilight_held
from .character_effects import _add_xp, age_character
from .lab_queue import (
    _effect_text,
    _invented_spell,
    _lab_text_book,
    _longevity_text,
    _with_effects,
    project_key,
)
from .plans import plan_for, plan_subject, set_plan, work_text

_LAB_DIARY_ACTIVITY = {
    es.OPEN: "Open Item for Enchantment",
    es.INSTIL: "Instill Effect (Invested Device)",
    es.LESSER_WORK: "Lesser Enchantment",
    es.CHARGED_WORK: "Charged Item",
    es.ATTUNE: "Other",
    fs.BIND: "Bind Familiar",
    fs.EMPOWER: "Empower Familiar Bond",
    ls.BUILD: "Build/Modify Laboratory",
    ls.REFINE: "Refine Laboratory",
    ls.TAKE_OVER: "Build/Modify Laboratory",
    ls.MOVE: "Build/Modify Laboratory",
    bs.DECODE_TEXT: "Translate Lab Text",
    es.INVESTIGATE: "Other",
    lab_seasons.EXTRACT: "Extract Vis",
    lab_seasons.FIX_AC: "Fix Arcane Connection",
    lab_seasons.LONGEVITY: "Longevity Ritual",
}


def _pay_vis(
    saga: Saga, magus: Character, plan: SeasonPlan, work: lab_seasons.LabWork
) -> MutableMapping[str, int]:
    """The season's vis (and any a Waster of Vis wastes) taken from the
    pool it is paid from; the pool."""
    pool = lab_seasons.vis_pool(saga, magus, plan)
    _spend(pool, lab_seasons.vis_spent(work))
    return pool


def _spend[A: str](pool: MutableMapping[str, int], cost: Mapping[A, int]) -> None:
    """Take `cost` (Art -> pawns) from a raw vis pool, keyed by lower-case
    Art; an Art spent down to nothing leaves it."""
    for art, pawns in cost.items():
        key = art.lower()
        left = pool.get(key, 0) - pawns
        if left > 0:
            pool[key] = left
        else:
            pool.pop(key, None)


def _plan_next_season(saga: Saga, magus: Character, plan: SeasonPlan) -> None:
    """Work not finished goes on: the same plan next season, unless the
    magus has one there already."""
    season, year = next_season(plan.season, plan.year)
    if plan_for(saga, magus, season, year) is None:
        set_plan(saga, replace(plan, season=season, year=year, days_away=0))


def _drop_later_plans(
    saga: Saga,
    magus: Character,
    plan: SeasonPlan,
    *,
    activity: str = "",
    project: str | None = None,
) -> None:
    """Work finished: the magus's other plans made to carry on its project
    (`project`, the plan's by default; of `activity`, the plan's own by
    default) are no longer needed."""
    project = project or project_key(plan)
    activity = activity or plan.activity
    saga.season_plans = [
        p
        for p in saga.season_plans
        if not (
            p.character_id == magus.id
            and p.activity == activity
            and project_key(p) == project
            and (p.season, p.year) != (plan.season, plan.year)
        )
    ]


def _apply_one_season_work(
    saga: Saga,
    magus: Character,
    lab: Laboratory,
    outcome: rules.Outcome,
    work: lab_seasons.LabWork,
) -> None:
    """Extracting vis, fixing an Arcane Connection or a Longevity Ritual:
    vis paid or gained, the subject's Longevity modifier, the lab's Diary."""
    plan = outcome.plan
    pool = _pay_vis(saga, magus, plan, work)
    if work.vis_gained:
        key = work.vis_gained_art.lower()
        pool[key] = pool.get(key, 0) + work.vis_gained
    connection = lab_seasons.connection_of(saga, plan)
    if plan.activity == lab_seasons.FIX_AC and connection is not None:
        connection.fixed = True
        connection.lasts = ""
        connection.fixed_year, connection.fixed_season = plan.year, plan.season
    family = lab_seasons.family_of(plan.activity)
    if family is not None:
        FAMILY_APPLIERS[family.name](saga, magus, lab, plan, work)
    if work.subject is not None and work.longevity:
        # A new ritual replaces the old, with what experimenting left on it;
        # each step of potency moves the modifier by 1.
        steps = sum(e.potency for e in work.carried_effects)
        work.subject.aging.longevity_modifier = max(0, work.longevity + steps)
        # The Lesser Elixir is in a dose its alchemist made himself.
        tmre_alchemy.ritual_performed(work.subject, magus)
        work.subject.aging.longevity_effects = list(work.carried_effects)
        work.subject.aging.longevity_year = plan.year
        work.subject.aging.longevity_by = magus.name
        _write_text(
            saga,
            magus,
            plan,
            _longevity_text(
                saga,
                magus,
                lab,
                work.subject,
                int(work.lab_total.total),
                plan.extra_vis,
            ),
            subject=work.subject,
        )
    activity = rules.ACTIVITIES[plan.activity]
    subject = plan_subject(saga, magus, plan)
    lab.diary.append(
        DiaryEntry(
            year=plan.year,
            season=plan.season,
            name=f"{activity.label}: {subject}" if subject else activity.label,
            details=f"{magus.name}: {work_text(work, plan)}.",
            activity=_LAB_DIARY_ACTIVITY.get(plan.activity, activity.label),
        )
    )


def perform_ritual_again(
    saga: Saga,
    magus: Character,
    lab: Laboratory,
    text: Book,
    vis_art: str,
    vis_from: str,
    vis_mix: Mapping[Art, int] | None = None,
) -> list[str]:
    """Perform a Longevity Ritual again from its Lab Text, now:
    it takes no season, so nothing is planned -- the vis is paid (in
    `vis_art` and `vis_mix`'s other Arts), the subject's Longevity modifier
    is set, and the laboratory's and the subject's Diaries record it.
    Returns the problems (nothing is done with any)."""
    found, again = lab_seasons.ritual_again(
        saga, magus, lab, text, vis_art, vis_from, vis_mix
    )
    if again is None:
        return found
    plan = SeasonPlan(
        magus.id,
        saga.current_year,
        saga.current_season,
        lab_seasons.LONGEVITY,
        lab_id=lab.id,
        vis_from=vis_from,
    )
    _spend(lab_seasons.vis_pool(saga, magus, plan), again.paid)
    subject = again.subject
    subject.aging.longevity_modifier = again.modifier
    subject.aging.longevity_year = saga.current_year
    subject.aging.longevity_by = magus.name
    paid = longevity_payment.paid_text(again.paid)
    substitutes = longevity_payment.substitute_note(again.paid)
    if substitutes:
        paid = f"{paid} vis; {substitutes}"
    else:
        paid = f"{paid} vis"
    done = f"{paid}; aging rolls -{again.modifier}. From its Lab Text: no season taken."
    # The Lesser Elixir is in a dose its alchemist made himself.
    elixir = tmre_alchemy.ritual_performed(subject, magus)
    if elixir:
        done = f"{done} {elixir}"
    lab.diary.append(
        DiaryEntry(
            year=saga.current_year,
            season=saga.current_season,
            name=f"Longevity Ritual performed again: {subject.name}",
            details=f"{magus.name}: {done}",
            activity=_LAB_DIARY_ACTIVITY.get(lab_seasons.LONGEVITY, "Longevity Ritual"),
        )
    )
    subject.diary.append(
        DiaryEntry(
            year=saga.current_year,
            season=saga.current_season,
            name=f"Longevity Ritual performed again by {magus.name}",
            details=done,
        )
    )
    return []


def _apply_enchanting(
    saga: Saga,
    magus: Character,
    lab: Laboratory,
    plan: SeasonPlan,
    work: lab_seasons.LabWork,
) -> None:
    """What a season of enchanting does to its device; an
    effect instilled leaves a raw Lab Text in the laboratory."""
    device, effect = work.device, work.effect
    if device is None:
        return
    instilling = (es.LESSER_WORK, es.CHARGED_WORK, es.INSTIL)
    if effect is not None and plan.activity in instilling and work.finished:
        text = es.lab_text_of(saga, plan)
        if text is not None and not effect.experimental_effects:
            # A Lab Text reproduces the effect exactly, warts and all.
            effect.experimental_effects = [
                replace(e) for e in text.experimental_effects
            ]
            ex.apply_changes(effect, effect.experimental_effects)
        _write_text(saga, magus, plan, _effect_text(saga, magus, lab, device, effect))
    making = (es.OPEN, es.LESSER_WORK, es.CHARGED_WORK, es.ATTUNE)
    if plan.activity in making and not device.maker_id and not device.maker_name:
        device.maker_id = magus.id
    if effect is not None and plan.activity in instilling:
        # Who instilled it: a talisman's effects must all be its magus's.
        effect.instilled_by = magus.id
    attuned = es.attune(device, plan)
    if attuned:
        work.notes.append(attuned)
    if plan.activity == es.OPEN:
        device.pawns_opened += work.pawns_opened or work.vis_cost.get("Vim", 0)
    elif plan.activity == es.ATTUNE:
        device.talisman = True
    elif plan.activity == es.INVESTIGATE:
        for found in device.effects:
            if found.id in work.revealed:
                found.known = True
    elif plan.activity == es.CHARGED_WORK:
        device.lab_total = int(work.lab_total.total)
        # The season's charges: from a Lab Text, a fifth of the whole Lab
        # Total (DE p. 262), which the excess rule alone wouldn't give.
        device.charges_made = work.charges or None
        device.charges_left = None
    elif effect is not None and plan.activity == es.LESSER_WORK:
        effect.instilling_progress = None
    elif effect is not None and plan.activity == es.INSTIL:
        if work.finished:
            effect.instilling_progress = None
            _drop_later_plans(saga, magus, plan)
        else:
            effect.instilling_progress = work.points_after
            _plan_next_season(saga, magus, plan)


def _apply_familiar(
    saga: Saga,
    magus: Character,
    _lab: Laboratory,
    plan: SeasonPlan,
    work: lab_seasons.LabWork,
) -> None:
    """What a season of familiar work does."""
    familiar = work.familiar
    if familiar is None:
        return
    if plan.activity == fs.BIND:
        familiar.binding_technique = plan.technique
        familiar.binding_form = plan.form
        familiar.binding_lab_total = int(work.lab_total.total)
        familiar.target_binding_level = work.level
        familiar.vis_spent_binding += sum(work.vis_cost.values())
        familiar.golden_cord, familiar.silver_cord, familiar.bronze_cord = fs.cords_of(
            plan
        )
        if familiar.year_bound is None:
            familiar.season_bound, familiar.year_bound = plan.season, plan.year
        # The bond's True Friend and Loyal (Partner) +3 come with it.
        fam.grant_bond(familiar, magus)
        return
    power = work.power
    if power is None:
        return
    power.vis_spent += sum(work.vis_cost.values())
    if work.finished:
        power.instilling_progress = None
        _drop_later_plans(saga, magus, plan)
    else:
        power.instilling_progress = work.points_after
        _plan_next_season(saga, magus, plan)


def _copy_book(saga: Saga, book: Book) -> Book:
    ids = {b.id for b in saga.books}
    book_id, n = book.id, 2
    while book_id in ids:
        book_id, n = f"{book.id}_{n}", n + 1
    return replace(book, id=book_id)


def apply_supplement(
    saga: Saga, character: Character, plan: SeasonPlan, work: sw.SupplementWork
) -> None:
    """What a supplement season does besides experience (decision 38):
    Labor Points, a workshop's scores, progress records (finished ones
    noted), books written, Virtues gained, formulas, an Aging roll."""
    character.labor_points += work.labor_points
    if work.vis_cost:
        vis.pay(vis.season_pool(saga, character, plan), work.vis_cost)
    rituals.take_season_cost(character, work.ritual_fatigue)
    character.workshop_innovation += work.innovation
    character.workshop_raw_materials += work.raw_materials
    _keep_stirpes(character, work)
    _take_labor(saga, work)
    for kind, name, target, points in work.progress:
        record = sw.progress_of(character, kind, name)
        if record is None or record.done:
            record = Progress(kind, name, target)
            character.progress.append(record)
        record.points = sw.kept_points(record, plan.season, plan.year) + points
        record.last_season, record.last_year = plan.season, plan.year
        record.target = target or record.target
        if record.target and _points_finish(record) and not record.done:
            record.done = True
            if kind == "formula":
                character.formulas.append(name)
            if kind == "taming":
                _loyal(saga, character, name)
            character.diary.append(
                DiaryEntry(
                    year=plan.year,
                    season=plan.season,
                    name=f"Finished: {name}",
                    details=f"{record.points}/{record.target}: "
                    + _FINISHED.get(kind, "done."),
                    activity=rules.ACTIVITIES[plan.activity].label,
                )
            )
    for book in work.books:
        saga.books.append(_copy_book(saga, book))
    philosophy.record_work(
        character, work.formula_designs, work.lab_texts, work.products
    )
    for instance in work.remove_vfs:
        if instance in character.virtues_flaws:
            cch.unapply_virtue(saga, character, instance)
            character.virtues_flaws.remove(instance)
    for instance in work.add_vfs:
        if instance.vf_id:
            character.virtues_flaws.append(instance)
            cch.apply_virtue(saga, character, instance)
    if plan.activity == "undergo_initiation":
        _apply_initiation(character, work, plan, saga)
    _raise_summa(saga, work)
    if plan.activity == "bind_catalog":
        character.raw_vis["vim"] = character.raw_vis.get("vim", 0) - 1
        if not character.raw_vis["vim"]:
            del character.raw_vis["vim"]
        lab = saga.laboratory(character.assigned_lab_id)
        if lab is not None:
            lab.arcane_connections.append(
                ArcaneConnection(
                    new_instance_id(),
                    "the covenant library (its catalog)",
                    fixed=True,
                    fixed_year=plan.year,
                    fixed_season=plan.season,
                )
            )
    for ability, xp in work.ability_xp:
        _add_xp(character, f"ability:{ability}", xp)
    _apply_reputations(saga, character, work)
    if work.aging_roll:
        born = character.background.year_born
        if born is not None:
            age_character(
                saga,
                character,
                saga.current_year - born,
                chance.source(),
                young=work.aging_young,
            )
    # The Lesser Elixir reinvented, an ordination examination.
    _apply_gains(saga, character, plan, work)
    # Hermetic Projects: a master mason's season on a Great Tower.
    hermetic_projects.add_works(saga, work.project_works)


def _apply_gains(
    saga: Saga, character: Character, plan: SeasonPlan, work: sw.SupplementWork
) -> None:
    """The Lesser Elixir reinvented (TMRE pp. 42-43); an ordination
    examination's record, and the grade, Faith Point, Social Status and
    Reputation it brings, written in the Diary (The Church pp. 33-34)."""
    if work.elixir_ingredient is not None:
        tmre_alchemy.add_ingredient(character, work.elixir_ingredient, saga=saga)
    if work.ordination is None:
        return
    said = clergy.ordain(character, work.ordination, swap=plan.swap_status)
    character.diary.append(
        DiaryEntry(
            year=plan.year,
            season=plan.season,
            name=f"Ordination: {work.ordination.grade}",
            details=" ".join(said),
            activity="Ordination",
        )
    )


def _apply_initiation(
    character: Character,
    work: sw.SupplementWork,
    plan: SeasonPlan | None = None,
    saga: Saga | None = None,
) -> None:
    """An Initiation's Ordeals and House Verditius's Hubris. One that gave
    its Virtue used up a step of each past Ordeal's reduction (a failed one
    spends none); one past its third Initiation lowers nothing more."""
    if work.initiated:
        for ordeal in character.ordeals:
            ordeal.initiations_since += 1
        character.ordeals = [o for o in character.ordeals if o.initiations_since < 3]
    if is_one_of(work.ordeal, ORDEAL_SIZES):
        character.ordeals.append(Ordeal(work.ordeal))
    verditius.apply_hubris(
        character, work.hubris_start, work.hubris_xp, work.hubris_rises
    )
    if work.sacrifice and saga is not None and plan is not None:
        _make_sacrifice(saga, character, work.sacrifice, plan)
    done = {q.casefold() for q in character.quests}
    character.quests += [q for q in work.quests if q.casefold() not in done]
    # A Criamon station reached: when, for The Enigma's Stations.
    if work.enigma_station:
        season, year = (plan.season, plan.year) if plan is not None else ("", None)
        character.enigma.reached.append(
            StationReached(work.enigma_station, season, year)
        )


def _make_sacrifice(
    saga: Saga, character: Character, sacrifice: str, plan: SeasonPlan
) -> None:
    """Give up what an Initiation's Script sacrificed (The Mysteries
    Revised Edition pp. 12, 15-16), with a line in the Diary: a device,
    item, book or familiar is gone; an apprentice goes to the cult; a
    season serving the cult takes the next season, if it isn't planned."""
    kind, _, record_id = sacrifice.partition(":")
    name = ""
    details = "Given up in the Initiation's Script."
    if kind == "book":
        book = next((b for b in saga.books if b.id == record_id), None)
        if book is not None:
            bk.delete(saga, book)
            name = book.name
    elif kind == "familiar":
        familiar = next((f for f in saga.familiars if f.id == record_id), None)
        if familiar is not None:
            _lose_familiar(saga, familiar)
            name = familiar.name or "the familiar"
            details += " The bond is gone with it."
    elif kind == "apprentice":
        apprentice = saga.character(record_id)
        if apprentice is not None:
            name = apprentice.name
            details = "Given to the cult in the Initiation's Script."
    elif kind == "wealth":
        name = "mundane wealth"
    elif kind == "vis":
        art, pawns = plan.sacrifice_art, plan.sacrifice_pawns
        pool = vis.season_pool(saga, character, plan)
        taken = min(pawns, pool.get(art.lower(), 0)) if art else 0
        if taken:
            vis.pay(pool, {art: taken})
        name = f"{taken} pawns of {art} vis" if taken else "vis"
    elif kind == "service":
        name = "a season serving the cult"
        details = _serve_the_cult(saga, character, plan)
    elif kind == "device":
        device = next((d for d in saga.enchanted_devices if d.id == record_id), None)
        if device is not None:
            saga.enchanted_devices.remove(device)
            name = device.name
    elif kind == "item":
        item = next((i for i in character.inventory if i.id == record_id), None)
        if item is not None:
            character.inventory.remove(item)
            name = item.name
    if name:
        character.diary.append(
            DiaryEntry(
                year=plan.year,
                season=plan.season,
                name=f"Sacrificed: {name}",
                details=details,
                activity=rules.ACTIVITIES[plan.activity].label,
            )
        )


def _lose_familiar(saga: Saga, familiar: Familiar) -> None:
    """`familiar` is gone from the saga (given up or destroyed): what
    names it forgets it (record_links)."""
    if familiar in saga.familiars:
        saga.familiars.remove(familiar)
        record_links.forget(saga, record_links.FAMILIARS, familiar)


def _serve_the_cult(saga: Saga, character: Character, plan: SeasonPlan) -> str:
    """A sacrifice of time: the season after the Initiation is spent
    serving the cult (TMRE p. 12), planned as Other unless it already has a
    plan."""
    season, year = next_season(plan.season, plan.year)
    planned = any(
        p.character_id == character.id and p.year == year and p.season == season
        for p in saga.season_plans
    )
    when = f"{season} {year}"
    if planned:
        return f"{when} is owed to the cult; it is planned already: change it by hand."
    saga.season_plans.append(
        SeasonPlan(
            character.id,
            year,
            season,
            rules.OTHER,
            details="Serving the cult: the Initiation's sacrifice of time.",
        )
    )
    return f"{when} is spent serving the cult."


def _apply_reputations(
    saga: Saga, character: Character, work: sw.SupplementWork
) -> None:
    """A season's Reputation xp: a craftsman's or artist's in his trade,
    a scholar's Academic Reputation (his own or a recorded teacher's); and
    an edited lecture commentary's Quality, once."""
    for trade, xp in work.reputation_xp:
        cg.add_trade_reputation(character, trade, xp)
    for whose, xp in work.academic_xp:
        scholar = saga.character(whose) if whose else character
        if scholar is not None:
            scholarship.add_academic_xp(scholar, xp)
    for book_id, points in work.book_quality:
        book = next((b for b in saga.books if b.id == book_id), None)
        if book is not None and not book.glossed:
            book.quality = (book.quality or 0) + points
            book.glossed = True


def _loyal(saga: Saga, tamer: Character, name: str) -> None:
    """A tamed creature that is a character of the saga gains Loyal +0
    to its tamer, or its Loyal trait turns to him (DE p. 385)."""
    creature = next(
        (c for c in saga.characters if c.name == name and c is not tamer), None
    )
    if creature is None:
        return
    trait = next(
        (t for t in creature.personality_traits if t.name.startswith("Loyal")), None
    )
    if trait is None:
        creature.personality_traits.append(ScoredTrait(f"Loyal ({tamer.name})", 0))
    else:
        trait.name = f"Loyal ({tamer.name})"


def _points_finish(record: Progress) -> bool:
    """Whether a record's points finish it: reaching its target, but a
    taming's must exceed the creature's Might (DE p. 384)."""
    if record.kind == "taming":
        return sw.tames(record.points, record.target)
    return record.points >= record.target


#: What finishing each kind of progress means.
_FINISHED = {
    "item": "the item is made.",
    "pilgrimage": "the pilgrimage's Target Level is reached; its aim (a Virtue, "
    "a Flaw lost, a penance met...) is claimed with Pilgrimage.",
    "taming": "the animal is tamed.",
    "artwork": "the work of art is finished.",
    "formula": "the formula is known.",
    # Experimental philosophy's first concoction of a formula.
    "concoction": "the formula is concocted and its Laboratory Text written.",
    # A city's obvious lacunae found (HoH:S p. 57).
    "lacunae": "the city's obvious lacunae are found; later searches are Area "
    "Lore practice.",
    # Shaping the land (TME pp. 54-77).
    "land_shaping": "every Ritual of the land project is cast; Shape the "
    "Land settles manors on the new land.",
}


def _take_labor(saga: Saga, work: sw.SupplementWork) -> None:
    """Ingredients bought from another apothecary's store."""
    for keeper_id, points in work.labor_from:
        keeper = saga.character(keeper_id)
        if keeper is not None:
            keeper.labor_points -= points


def _raise_summa(saga: Saga, work: sw.SupplementWork) -> None:
    """A summa's new Level (inspeximus)."""
    if work.summa_level is None:
        return
    book_id, level = work.summa_level
    book = next((b for b in saga.books if b.id == book_id), None)
    if book is not None:
        book.level = level


def _keep_stirpes(character: Character, work: sw.SupplementWork) -> None:
    """The Stirpes Invigorated, with their Form and Might, for the harvest."""
    for name, form, level in work.stirpes:
        kept = [s for s in character.stirpes if s.name != name]
        character.stirpes = [*kept, Stirps(name, form, level)]


def season_stirpes(saga: Saga, rng: random.Random) -> list[SeasonRecordLine]:
    """Each Invigorated Stirps breeds once a year (Legends of Hermes p. 74),
    in its breeding season: the spring for animals, the autumn for plants
    (Herbam) (p. 75). A fifth of its Might in pawns of its Form goes into
    its magus's raw vis, each pawn one in ten a new, uninvigorated Stirps;
    one breeding season fewer is left. A magus oversees no more Stirpes
    than his Viresculture score: those past it don't breed (p. 75). Their
    care (12 Labor Points a year) is taken as given."""
    lines: list[SeasonRecordLine] = []
    for character in saga.characters:
        tended = 0
        for stirps in character.stirpes:
            record = sw.progress_of(character, vc.INVIGORATED, stirps.name)
            if record is None or record.points <= 0:
                continue
            if saga.current_season != vc.breeding_season(stirps.form):
                continue
            tended += 1
            if tended > vc.score(character):
                character.diary.append(
                    DiaryEntry(
                        year=saga.current_year,
                        season=saga.current_season,
                        name=f"Stirps untended: {stirps.name}",
                        details=(
                            f"{character.name} oversees no more Stirpes than their "
                            f"Viresculture score ({vc.score(character)}): "
                            f"{stirps.name} doesn't breed.\nRules: {vc.SOURCE}"
                        ),
                    )
                )
                continue
            pawns = vc.pawns_per_breeding(stirps.level)
            born = vc.roll_stirpes(rng, pawns)
            record.points -= 1
            key = stirps.form.lower()
            character.raw_vis[key] = character.raw_vis.get(key, 0) + pawns
            told = (
                f"{stirps.name} breeds: {pawns} pawn(s) of {stirps.form} vis"
                + (f", {born} of them new uninvigorated Stirpes" if born else "")
                + f"; {record.points} breeding season(s) left."
            )
            character.diary.append(
                DiaryEntry(
                    year=saga.current_year,
                    season=saga.current_season,
                    name=f"Stirps harvested: {stirps.name}",
                    details=f"{told}\nRules: {vc.SOURCE}",
                )
            )
            lines.append(
                SeasonRecordLine(
                    character.id,
                    character.name,
                    character.covenant_id,
                    "Stirps harvest",
                    stirps.name,
                    told,
                )
            )
    return lines


def year_end_business(saga: Saga) -> list[SeasonRecordLine]:
    """A business's yearly costs (City & Guild), in Winter: 36 Labor Points,
    and 5 for each point of Raw Materials."""
    lines: list[SeasonRecordLine] = []
    for character in saga.characters:
        # An apothecary's store also pays for the regimens it supplies.
        regimens = apothecary.regimen_drain(saga, character)
        if not lives_seasons(character) or (
            not character.labor_points
            and not character.workshop_raw_materials
            and not character.investments
            and not regimens
        ):
            continue
        cost = (
            sw.BUSINESS_UPKEEP
            + sw.RAW_MATERIALS_UPKEEP * character.workshop_raw_materials
            + regimens
        )
        # A merchant's investments pay back with the year's upkeep.
        virtues = work_virtues.yearly_labor(
            character, sw.multiplier(character)
        ) + merchants.year_returns(character, saga.current_year)
        cost -= sum(points for _, points in virtues)
        character.labor_points -= cost
        named = "".join(f"; {name} {points:+d}" for name, points in virtues)
        if regimens:
            named += f"; regimens supplied {-regimens:+d} (Art & Academe p. 65)"
        character.diary.append(
            DiaryEntry(
                year=saga.current_year,
                season=saga.current_season,
                name=f"Business upkeep: {-cost:+d} Labor Points",
                details=f"Labor Points now {character.labor_points}{named} "
                "(City & Guild).",
                activity="Aging",
            )
        )
        lines.append(
            SeasonRecordLine(
                character.id,
                character.name,
                character.covenant_id,
                "Business upkeep",
                "",
                f"{-cost:+d} Labor Points",
            )
        )
    return lines


def apply_book_work(
    saga: Saga, character: Character, plan: SeasonPlan, work: bs.BookWork
) -> None:
    """A season of book work: points toward a summa, the
    books made, Lab Texts rewritten, who can read whose Lab Texts."""
    key = bs.project_key(plan)
    saga.lab_projects = [p for p in saga.lab_projects if p.spell_id != key]
    if not work.finished:
        saga.lab_projects.append(LabProject(character.id, key, work.points_after))
        season, year = next_season(plan.season, plan.year)
        if plan_for(saga, character, season, year) is None:
            set_plan(saga, replace(plan, season=season, year=year))
        return
    if work.made is not None:
        for _ in range(max(1, work.copies)):
            saga.books.append(_copy_book(saga, work.made))
    for book in saga.books:
        if book.id in work.rewritten:
            book.raw = False
    if work.florilegium is not None:
        title, bound, bonus = work.florilegium
        codex = bk.new_codex(saga, title)
        codex.collection, codex.florilegium_bonus = book_kinds.FLORILEGIUM, bonus
        for book in saga.books:
            if book.id in bound:
                book.codex_id = codex.id
    if work.access is not None:
        reader_id, author, level = work.access
        reader = saga.character(reader_id)
        if reader is not None:
            bs.grant_access(reader, author, level, "taught")


def _apply_taming(
    saga: Saga,
    magus: Character,
    lab: Laboratory,
    plan: SeasonPlan,
    work: lab_seasons.LabWork,
) -> None:
    """A season of Hermetic taming: its points; tamed, a Lab Text of it."""
    name = plan.title.strip()
    record = sw.progress_of(magus, "taming", name)
    if record is None or record.done:
        record = Progress("taming", name, work.level)
        magus.progress.append(record)
    record.points = work.points_after
    record.last_season, record.last_year = plan.season, plan.year
    if work.finished:
        record.done = True
        _loyal(saga, magus, name)
        saga.books.append(
            Book(
                id=f"taming_{magus.id}_{new_instance_id()}",
                name=f"Lab Text: taming {name}",
                type="Lab Text",
                author=magus.name,
                author_id=magus.id,
                raw=True,
                owner_kind="laboratory",
                owner_id=lab.id,
                year_published=plan.year,
                level=work.level,
                text_kind=TEXT_OTHER,
                technique="Rego",
                form=plan.form,
                description=f"Taming a creature like {name} (Might {work.level}).",
            )
        )
    else:
        _plan_next_season(saga, magus, plan)


def _apply_decoding(
    saga: Saga,
    magus: Character,
    _lab: Laboratory,
    plan: SeasonPlan,
    work: lab_seasons.LabWork,
) -> None:
    """A season decoding an author's raw Lab Texts: done, the magus reads
    them to that level; not yet, the points carried and the work planned on."""
    if work.access is None:
        return
    key = lab_seasons.decode_key(magus, work.access[1])
    saga.lab_projects = [p for p in saga.lab_projects if p.spell_id != key]
    if work.finished:
        _, author, level = work.access
        bs.grant_access(magus, author, level, "decoded")
    else:
        saga.lab_projects.append(LabProject(magus.id, key, work.points_after))
        _plan_next_season(saga, magus, plan)


def _apply_laboratory(
    saga: Saga,
    magus: Character,
    lab: Laboratory,
    plan: SeasonPlan,
    work: lab_seasons.LabWork,
) -> None:
    """What a season of work on the laboratory does."""
    if plan.activity == ls.MOVE:
        for vf_id in work.loses_vf:
            ls.remove_vf(lab, vf_id)
        for vf_id in work.gains_vf:
            ls.add_vf(lab, vf_id)
        if plan.by_spell or work.finished:
            lab.location = plan.title.strip()
            lab.move_seasons = 0
        else:
            lab.move_seasons += 1
            _plan_next_season(saga, magus, plan)
        return
    if plan.activity == ls.BUILD:
        if work.second_season:
            ls.remove_vf(lab, ls.BASIC)
        else:
            ls.add_vf(lab, ls.BASIC)
            _plan_next_season(saga, magus, plan)
        return
    if plan.activity == ls.TAKE_OVER and lab.owner_id != magus.id:
        assign_laboratory(saga, magus, lab.id)
    # Refining or taking over: the Refinement it now has, and the roll's
    # Virtues and Flaws.
    lab.characteristics.refinement += work.refinement - ls.refinement(saga, lab)
    for vf_id in work.loses_vf:
        ls.remove_vf(lab, vf_id)
    for vf_id in work.gains_vf:
        ls.add_vf(lab, vf_id)


def _apply_experiment(
    saga: Saga,
    magus: Character,
    lab: Laboratory,
    plan: SeasonPlan,
    work: lab_seasons.LabWork,
) -> bool:
    """What the Extraordinary Results do (applied
    automatically and noted in the Diary): Discovery xp; a Disaster's Warping,
    lab Flaws and wounds; a destroyed creation; the effects the creation
    keeps; research points. True when nothing else of the season applies."""
    chart = work.experiment
    assert chart is not None
    for subject, xp in chart.xp:
        _add_xp(magus, subject, xp)
    lines = list(chart.results)
    lines += _disaster(saga, magus, lab, plan, chart)
    lines += _extra_vis(saga, magus, plan, chart)
    lines += _bonus_spells(saga, magus, lab, chart)
    lines += _stories(saga, magus, lab, plan, chart)
    creation = plan.activity in _CREATIONS
    investigating = plan.activity == es.INVESTIGATE
    if investigating and ex.destroys(chart):
        # The item investigated is destroyed, unless an effect of its own
        # protects it with a level above the Lab Total.
        if chart.protected:
            lines.append("An effect of the item's own protects it: it survives.")
        elif work.device is not None:
            lines.append(_destroy(saga, magus, plan, work, whole=True))
    elif chart.zeroes >= 2 or (chart.failure and chart.failure_die == 0 and creation):
        lines.append(_destroy(saga, magus, plan, work, whole=chart.zeroes < 2))
    elif chart.effects and not chart.wasted:
        if investigating and chart.protected:
            # The item's protection resists the effects that would harm it.
            kept = [
                (effect, target)
                for effect, target in zip(
                    chart.effects,
                    chart.targets + [""] * len(chart.effects),
                    strict=False,
                )
                if not ex.harmful(effect)
            ]
            if len(kept) < len(chart.effects):
                lines.append(
                    "An effect of the item's own protects it from the harmful results."
                )
            chart.effects = [effect for effect, _ in kept]
            chart.targets = [target for _, target in kept]
        _keep_effects(saga, magus, plan, work, chart)
    # A goal named on the plan and not yet on the sheet is made, of the
    # kind the plan chose.
    goal = (
        ex.goal(magus, plan.research, plan.research_kind)
        if plan.research.strip()
        else None
    )
    if chart.wasted and plan.activity != ex.STABILIZE:
        # The vis put into a wasted season is lost with it.
        _pay_vis(saga, magus, plan, work)
    if chart.abandoned:
        _drop_project(saga, magus, plan, work)
        _lose_progress(magus, plan, work)
        lines.append(
            "Without the experiment's die and risk the Lab Total is too low: "
            "the project is abandoned."
        )
    stop = chart.wasted
    points = goal.points if goal is not None else 0
    kind = "seek"
    if plan.activity == ex.STABILIZE and goal is not None:
        stop = True
        kind = "stabilize"
        lines += _stabilize(saga, magus, lab, plan, work, goal)
    elif goal is not None and goal.insights > 0 and work.finished and not chart.wasted:
        kind = "invent insight"
        lines.append(_invent_insight(work, goal))
    elif goal is not None and chart.discovery and not chart.wasted:
        lines.append(_record_discovery(plan, work, goal))
    if goal is not None:
        lines += _season_bonus_logged(magus, plan, lab, work, goal, kind, points)
        lines += _goal_reached(magus, goal)
    title = LAB_HAZARD if chart.lab_only else "Arcane Experimentation"
    lab.diary.append(
        DiaryEntry(
            year=plan.year,
            season=plan.season,
            name=title,
            details=f"{magus.name}: " + " ".join(lines),
            activity=title,
        )
    )
    return stop


#: The lab Diary's name for what an unsafe or Warping laboratory did to a
#: season's work that wasn't an experiment.
LAB_HAZARD = "Laboratory Mishap"


def _season_bonus_logged(
    magus: Character,
    plan: SeasonPlan,
    lab: Laboratory,
    work: lab_seasons.LabWork,
    goal: Breakthrough,
    kind: ResearchKind,
    points_before: int,
) -> list[str]:
    """A Grigori Secret's extra point for a season of research that wasn't
    wasted (Ancient Magic p. 67), then the season's line in the goal's
    Research log with every point it gained."""
    chart = work.experiment
    assert chart is not None
    lines = [] if chart.wasted else ancient.apply_season_bonus(magus, goal)
    _log_attempt(plan, lab, work, goal, kind, goal.points - points_before)
    return lines


def _log_attempt(
    plan: SeasonPlan,
    lab: Laboratory,
    work: lab_seasons.LabWork,
    goal: Breakthrough,
    kind: ResearchKind,
    points: int,
) -> None:
    """The season's line in the goal's Research log."""
    chart = work.experiment
    assert chart is not None
    stabilizing = kind == "stabilize"
    name = lab_seasons.made_name(work)
    if stabilizing:
        name = goal.discovered_from[-1] if goal.discovered_from else ""
    research.record(
        goal,
        ResearchAttempt(
            year=plan.year,
            season=plan.season,
            kind=kind,
            work=name,
            magnitude=(
                work.research_magnitude
                if stabilizing
                else spl.level_magnitude(work.level)
            ),
            lab_total=int(work.lab_total.total),
            risk=goal.discovery_risk if stabilizing else plan.risk,
            die=chart.die,
            botch_dice=chart.botch_dice,
            zeroes=chart.zeroes,
            move=chart.move,
            result=" ".join(chart.results),
            discovery=chart.discovery and not chart.wasted and not stabilizing,
            points=points,
            warping=(
                work.research_warping
                if stabilizing and (work.finished or chart.wasted or chart.no_benefit)
                else 0
            ),
            lab_id=lab.id,
            effects=[replace(e) for e in chart.effects],
        ),
    )


def _disaster(
    saga: Saga,
    magus: Character,
    lab: Laboratory,
    plan: SeasonPlan,
    chart: ex.Extraordinary,
) -> list[str]:
    """A botch's Warping for everyone in the lab, the lab Flaw it gives, and
    the wounds of a bad one; the Diary lines for the wounds (DE p. 275;
    Errata p. 31). A magus whose Twilight is held for their player
    (twilight_held) takes the wounds only on resisting it: one who
    chooses not to resist enters Twilight before the other effects."""
    lines: list[str] = []
    everyone = [magus, *ls.helpers(saga, magus, plan)]
    held: dict[str, twilight_held.Held] = {}
    if chart.zeroes:
        aura, _ = lab_rules.lab_aura(saga, lab)
        for person in everyone:
            asked = twilight_held.warp(
                saga,
                person.id,
                chart.zeroes,
                chance.source(),
                aura=aura,
                came_from=f"a Disaster in {lab.name}",
                opened=True,
            )
            if asked is not None:
                held[person.id] = asked
    if chart.lab_flaw:
        ls.add_vf(lab, chart.lab_flaw)
    # Held wounds are dealt only to those who resist Wizard's Twilight
    # (twilight_held): the line names them, and no one else.
    spared = [p.name for p in everyone if p.id in held and held[p.id].spares_wounds]
    unless = (
        f"; {', '.join(spared)} {'takes' if len(spared) == 1 else 'take'} none "
        "if they enter Twilight willingly (asked once the season is played)"
        if spared
        else ""
    )
    if chart.zeroes >= 4:
        for person in everyone:
            twilight_held.wound(person, held.get(person.id), heavy=2)
        lines.append(f"Two Heavy Wounds for everyone in the lab{unless}.")
    if chart.zeroes >= ex.DISASTER_CHOICE and chart.disaster_choice == "covenant":
        chart.stories.append(DISASTER_STORY)
    elif chart.zeroes >= ex.DISASTER_CHOICE:
        for person in everyone:
            twilight_held.wound(person, held.get(person.id), incapacitated=True)
        for flaw in _DESTROYED:
            ls.add_vf(lab, flaw)
        lines.append(
            "The laboratory is destroyed: it is Deformed and Unstable and must "
            "be rebuilt from nothing. An Incapacitating Wound for everyone in "
            f"the lab{unless}."
        )
    return lines


#: The Flaws of a laboratory a Disaster destroys, to be rebuilt from
#: nothing.
_DESTROYED = ("labvf_deformed", "labvf_unstable")


def _extra_vis(
    saga: Saga, magus: Character, plan: SeasonPlan, chart: ex.Extraordinary
) -> list[str]:
    """The extra vis a special result asked for, paid from the pool."""
    if not chart.extra_vis or chart.wasted:
        return []
    pool = lab_seasons.vis_pool(saga, magus, plan)
    for art, pawns in chart.extra_vis.items():
        key = art.lower()
        pool[key] = max(0, pool.get(key, 0) - pawns)
        if not pool[key]:
            del pool[key]
    return []


def _bonus_spells(
    saga: Saga, magus: Character, lab: Laboratory, chart: ex.Extraordinary
) -> list[str]:
    """The spells a special result let the magus also create: known, with
    a Lab Text in the laboratory."""
    lines = []
    for values in chart.bonus_spells:
        spell = spl.add_invented_spell(
            saga, magus, values["name"], values["technique"], values["form"]
        )
        for name, value in values.items():
            if name not in ("name", "technique", "form") and hasattr(spell, name):
                setattr(spell, name, value)
        spell.source = "Invented"
        spl.learn(saga, magus, spell.id)
        saga.books.append(_lab_text_book(saga, magus, lab, spell))
        lines.append(
            f"{magus.name} also creates {spell.name} ({spl.shorthand(spell)})."
        )
    return lines


#: The story a Disaster's after-effects bring the whole covenant (DE p.
#: 275): it concerns the covenant, where an experiment's story event
#: concerns the magus.
DISASTER_STORY = (
    "The Disaster's after-effects threaten the whole covenant (the storyguide's story)."
)


def _stories(
    saga: Saga,
    magus: Character,
    lab: Laboratory,
    plan: SeasonPlan,
    chart: ex.Extraordinary,
) -> list[str]:
    """Each story event, a line in the lab's Diary entry and a story in
    the saga's Stories, its Story Event line in the covenant's Diary: a
    Tale concerning the magus (DE p. 276), or a Disaster's Threat to the
    covenant (DE p. 275)."""
    covenant = saga.covenant(lab.covenant_id) if lab.covenant_id else None
    lines = []
    for story in chart.stories:
        lines.append(f"Story event: {story}")
        if covenant is None:
            continue
        disaster = story == DISASTER_STORY
        story_lines.make(
            saga,
            covenant,
            f"From {magus.name}'s experiment",
            story,
            kind=THREAT if disaster else TALE,
            concerning=[story_lines.concerns_of(covenant if disaster else magus)],
            when=(plan.year, plan.season),
        )
    return lines


def _stabilize(
    saga: Saga,
    magus: Character,
    lab: Laboratory,
    plan: SeasonPlan,
    work: lab_seasons.LabWork,
    goal: Breakthrough,
) -> list[str]:
    """A season stabilizing a Discovery: its vis spent, a season counted (or
    the count lost), and once finished the points and a Lab Text of it;
    research Warping when it ends."""
    chart = work.experiment
    assert chart is not None
    lines: list[str] = []
    pool = lab_seasons.vis_pool(saga, magus, plan)
    _spend(pool, lab_seasons.vis_spent(work))
    if chart.wasted or chart.no_benefit:
        goal.stabilizing_seasons = 0
        goal.retry_season, goal.retry_year = next_season(plan.season, plan.year)
        lines.append(
            "The Discovery isn't stabilized: try again next season "
            f"({goal.retry_season} {goal.retry_year}), or it is lost."
        )
    else:
        goal.retry_season, goal.retry_year = "", 0
        goal.stabilizing_seasons += 1
        if work.finished:
            goal.points += work.research_magnitude
            lines.append(
                f"Stabilized: +{plural(work.research_magnitude, 'point')} toward "
                f"{goal.name} ({goal.points}/{goal.target}); a Lab Text of it "
                "is written."
            )
            goal.pending_magnitude = 0
            goal.stabilizing_seasons = 0
            goal.discovery_shift = 0
            saga.books.append(_discovery_text(saga, magus, lab, goal, work))
    if work.finished or chart.wasted or chart.no_benefit:
        warping = work.research_warping
        if warping:
            aura, _ = lab_rules.lab_aura(saga, lab)
            twilight_held.warp(
                saga,
                magus.id,
                warping,
                chance.source(),
                aura=aura,
                came_from=f"stabilizing a Discovery toward {goal.name}",
            )
    return lines


def _invent_insight(work: lab_seasons.LabWork, goal: Breakthrough) -> str:
    """An insight's effect invented: its magnitude toward the goal."""
    magnitude = spl.level_magnitude(work.level)
    goal.points += magnitude
    goal.insights -= 1
    return (
        f"The insight's effect is invented: +{plural(magnitude, 'point')} toward "
        f"{goal.name} ({goal.points}/{goal.target})."
    )


def _record_discovery(
    plan: SeasonPlan, work: lab_seasons.LabWork, goal: Breakthrough
) -> str:
    """A Discovery toward the goal, kept on it to stabilize later."""
    goal.pending_magnitude = spl.level_magnitude(work.level)
    goal.discovery_seasons = max(1, lab_seasons.seasons_left(work) + 1)
    goal.discovery_lab_total = int(work.lab_total.total)
    goal.discovery_risk = plan.risk
    goal.discovery_vis = sum(work.vis_cost.values())
    goal.discovery_vis_art = art_or(next(iter(work.vis_cost), ""), "")
    made = work.spell or work.effect
    goal.discovery_technique = made.technique if made else plan.technique
    goal.discovery_form = made.form if made else plan.form
    goal.retry_season, goal.retry_year = "", 0
    name = lab_seasons.made_name(work)
    if name and name not in goal.discovered_from:
        goal.discovered_from.append(name)
    return (
        f"A Discovery toward {goal.name}: stabilize it (magnitude "
        f"{goal.pending_magnitude}) in a later season."
    )


#: Lab work whose creation a Complete Failure (a simple die of 0) destroys.
_CREATIONS = (
    es.INSTIL,
    es.LESSER_WORK,
    es.CHARGED_WORK,
    fs.BIND,
    fs.EMPOWER,
)


def _destroy(
    saga: Saga,
    magus: Character,
    plan: SeasonPlan,
    work: lab_seasons.LabWork,
    *,
    whole: bool,
) -> str:
    """A creation destroyed: an invention's or instilling's progress lost
    (Disaster), or with `whole` (a Complete Failure's 0) the item or the
    familiar itself."""
    _drop_project(saga, magus, plan, work)
    device, effect = work.device, work.effect
    if device is not None and (
        whole or plan.activity in (es.LESSER_WORK, es.CHARGED_WORK)
    ):
        if device in saga.enchanted_devices:
            saga.enchanted_devices.remove(device)
            lab_items.forget_device(saga, device.id)
        return f"{device.name} is destroyed."
    if device is not None and effect is not None:
        if effect in device.effects:
            device.effects.remove(effect)
            lab_items.forget_device(saga, device.id, effect.id)
        return f"{enchantment.effect_name(effect)} is lost from {device.name}."
    familiar = work.familiar
    if familiar is not None and whole and plan.activity in (fs.BIND, fs.EMPOWER):
        _lose_familiar(saga, familiar)
        return f"{familiar.name} is destroyed."
    return _lose_progress(magus, plan, work)


def _drop_project(
    saga: Saga, magus: Character, plan: SeasonPlan, work: lab_seasons.LabWork
) -> None:
    """The project's points so far, and the plans made to continue it, are
    gone."""
    key = project_key(plan)
    saga.lab_projects = [
        p
        for p in saga.lab_projects
        if not (
            p.character_id == magus.id
            and p.spell_id == (work.spell.id if work.spell else key)
        )
    ]
    saga.season_plans = [
        p
        for p in saga.season_plans
        if not (
            p.character_id == magus.id
            and key is not None
            and project_key(p) == key
            and (p.year, SEASONS.index(p.season))
            > (plan.year, SEASONS.index(plan.season))
        )
    ]


def _lose_progress(
    magus: Character, plan: SeasonPlan, work: lab_seasons.LabWork
) -> str:
    """Progress kept outside the lab projects (a bond power's, a taming's)
    lost, and the Diary's words for it."""
    if work.power is not None:
        work.power.instilling_progress = 0
        return f"{work.power.name}'s progress is lost."
    if plan.activity == lab_seasons.TAMING:
        record = sw.progress_of(magus, "taming", plan.title.strip())
        if record is not None:
            record.points = 0
        return "The taming's progress is lost."
    return "The work so far is lost."


def _keep_effects(
    saga: Saga,
    magus: Character,
    plan: SeasonPlan,
    work: lab_seasons.LabWork,
    chart: ex.Extraordinary,
) -> None:
    """Side effects and modified effects stay with the creation ("warts and
    all"): an item's effect (or, investigating, the power the storyguide
    named) and a bond power take them at once, with any new Range,
    Duration or Target; a familiar's binding taints the bond; an invention
    and a Longevity Ritual carry them to the spell or ritual they make."""
    effects = list(chart.effects)
    theory = ls.magic_theory(magus)
    for effect in effects:
        effect.year, effect.season = plan.year, plan.season
        effect.magic_theory = theory
    device = work.device
    if plan.activity == es.INVESTIGATE and device is not None:
        for index, effect in enumerate(effects):
            target_id = chart.targets[index] if index < len(chart.targets) else ""
            power = next((e for e in device.effects if e.id == target_id), None)
            if power is None and device.effects:
                power = device.effects[0]
            if power is not None:
                power.experimental_effects.append(effect)
                ex.apply_changes(power, [effect])
    elif work.effect is not None:
        work.effect.experimental_effects += effects
        ex.apply_changes(work.effect, effects)
    elif work.power is not None:
        work.power.experimental_effects += effects
    elif work.familiar is not None and plan.activity == fs.BIND:
        work.familiar.experimental_effects += effects
    elif plan.activity in (lab_seasons.INVENT, lab_seasons.LONGEVITY):
        work.carried_effects = effects


def _goal_reached(magus: Character, goal: Breakthrough) -> list[str]:
    """A research goal reaching its target grants what it names
    automatically: an Ability (the points as its xp), or a
    Virtue."""
    if goal.reached or goal.points < goal.target:
        return []
    goal.reached = True
    lines = [f"The {goal.kind} Breakthrough {goal.name} is made."]
    if goal.grant_kind == "Ability" and goal.grant:
        found = next((a for a in magus.abilities if a.name == goal.grant), None)
        if found is None:
            found = Ability(
                goal.grant,
                category="Arcane",
                xp_table=access.ability_xp_table(goal.grant),
            )
            magus.abilities.append(found)
        add_xp(found, goal.points)
        lines.append(f"{goal.grant}: +{goal.points} xp.")
    elif goal.grant_kind == "Virtue" and goal.grant:
        magus.virtues_flaws.append(VirtueFlawInstance(goal.grant))
        lines.append("Its Virtue is added.")
    elif goal.grant_kind == "Parameter" and spell_parameters.parse_grant(goal.grant):
        names = ", ".join(p.name for p in spell_parameters.parse_grant(goal.grant))
        lines.append(f"Invent Spell now offers {magus.name} {names}.")
    else:
        lines.append("The troupe records what it grants.")
    return lines


def _discovery_text(
    saga: Saga,
    magus: Character,
    lab: Laboratory,
    goal: Breakthrough,
    work: lab_seasons.LabWork,
) -> Book:
    return Book(
        id=f"discovery_{magus.id}_{new_instance_id()}",
        name=f"Lab Text: Discovery toward {goal.name}",
        type="Lab Text",
        author=magus.name,
        author_id=magus.id,
        raw=True,
        owner_kind="laboratory",
        owner_id=lab.id,
        year_published=saga.current_year,
        level=5 * work.research_magnitude,
        text_kind=TEXT_OTHER,
        technique=goal.discovery_technique,
        form=goal.discovery_form,
    )


def set_up_new_lab(saga: Saga, magus: Character, outcome: rules.Outcome) -> Laboratory:
    """The first season of setting up a laboratory where there was none: it
    is made in the magus's covenant, theirs, with the Basic Flaw, and the
    season is written in its Diary."""
    plan = outcome.plan
    name = ls.new_lab_name(magus, plan)
    lab = Laboratory(
        id=storage.generate_unique_id(name, [lab.id for lab in saga.laboratories]),
        covenant_id=magus.covenant_id,
        name=name,
        owner_id=magus.id,
    )
    ls.add_vf(lab, ls.BASIC)
    lab.diary.append(
        DiaryEntry(
            year=plan.year,
            season=plan.season,
            name=rules.ACTIVITIES[ls.NEW].label,
            details=f"{magus.name}: the laboratory works, with the Basic Flaw "
            "until a second season's work in it.",
            activity=_LAB_DIARY_ACTIVITY[ls.BUILD],
        )
    )
    saga.laboratories.append(lab)
    return lab


def plan_lab_finish(
    saga: Saga, outcome: rules.Outcome, new_lab_id: str
) -> SeasonPlan | None:
    """After a new laboratory's first season (`new_lab_id`, the one set up for
    the magus): its second, planned as lab
    work in it for the magus's next season (the saga's season once the
    date has moved on), unless they already have a plan for it."""
    magus = saga.character(outcome.character_id)
    lab = saga.laboratory(new_lab_id)
    if magus is None or lab is None:
        return None
    season, year = next_season(outcome.plan.season, outcome.plan.year)
    if plan_for(saga, magus, season, year) is not None:
        return None
    plan = SeasonPlan(magus.id, year, season, ls.BUILD, lab_id=lab.id)
    set_plan(saga, plan)
    return plan


def _write_text(
    saga: Saga,
    magus: Character,
    plan: SeasonPlan,
    book: Book,
    *,
    subject: Character | None = None,
) -> None:
    """Put the Lab Text `magus` wrote in the library, understood by each
    who assisted, and by a magus who was the subject of the Longevity
    Ritual, without decoding it (DE p. 263)."""
    saga.books.append(book)
    level = bs.text_level(book, saga)
    readers = ls.assistants(saga, magus, plan)
    if subject is not None and subject.id != magus.id and subject.type == "magus":
        readers.append(subject)
    for reader in readers:
        bs.grant_access(reader, bs.author_key(book), level, "assisted")


def _clean_copy(saga: Saga, magus: Character, flawed: Spell) -> Spell:
    """A new spell of the magus's own recreating `flawed` without its
    experimental effects. A Range, Duration or Target an effect changed
    stays as it now is, for the troupe to set back on the spell."""
    return spl.own_copy(saga, magus, flawed, "Invented")


def _learned(saga: Saga, magus: Character, spell: Spell) -> Spell:
    """The spell a magus knows for one learned from a Lab Text: a General
    spell's version is a spell of his own at the text's level, apart from
    any other magus's (DE pp. 226, 313); any other is the text's spell."""
    if lab_seasons.general_version(saga, spell):
        return spl.own_copy(saga, magus, spell, spell.source)
    return spell


def apply_lab_work(saga: Saga, magus: Character, outcome: rules.Outcome) -> None:
    """A season of lab work: the invention's points, and when it's done, the
    spell known, a Lab Text in the laboratory and the lab's Diary entry."""
    work = outcome.lab_work
    plan = outcome.plan
    lab = saga.laboratory(plan.lab_id)
    if work is None or lab is None:
        return
    if plan.project_stage:
        staged_projects.spend_season(
            saga,
            magus,
            plan.project_stage,
            work.spell.name
            if work.spell is not None
            else rules.ACTIVITIES[plan.activity].label
            if plan.activity in rules.ACTIVITIES
            else plan.activity,
            plan.season,
            plan.year,
        )
    if work.experiment is not None and _apply_experiment(saga, magus, lab, plan, work):
        return
    spell = work.spell
    if spell is None:
        _apply_one_season_work(saga, magus, lab, outcome, work)
        return
    carried = (
        next(
            (
                p.effects
                for p in saga.lab_projects
                if p.character_id == magus.id and p.spell_id == spell.id
            ),
            [],
        )
        + work.carried_effects
    )
    saga.lab_projects = [
        p
        for p in saga.lab_projects
        if not (p.character_id == magus.id and p.spell_id == spell.id)
    ]
    if work.finished:
        project = spell.id
        flawed = lab_seasons.recreated_spell(plan)
        if plan.design is not None:
            spell = _invented_spell(saga, magus, plan.design, fresh=bool(flawed))
        elif flawed and spell.id == flawed:
            spell = _clean_copy(saga, magus, spell)
        else:
            spell = _learned(saga, magus, spell)
        if carried:
            spell = _with_effects(saga, magus, spell, carried)
        for learned in (spell, *(_learned(saga, magus, s) for s in work.more_spells)):
            spl.learn(saga, magus, learned.id)
        if flawed and work.retire_flawed and flawed != spell.id:
            magus.spells_known = [k for k in magus.spells_known if k.spell_id != flawed]
            work.notes.append("The flawed spell was retired.")
        # One Lab Text for every effect created, from a Lab Text too (DE p.
        # 262).
        if plan.activity in (lab_seasons.INVENT, lab_seasons.LAB_TEXT):
            _write_text(saga, magus, plan, _lab_text_book(saga, magus, lab, spell))
        # Plans made to continue it are no longer needed.
        _drop_later_plans(
            saga, magus, plan, activity=lab_seasons.INVENT, project=project
        )
    else:
        saga.lab_projects.append(
            LabProject(magus.id, spell.id, work.points_after, carried)
        )
        _plan_next_season(saga, magus, plan)
    lab.diary.append(
        DiaryEntry(
            year=plan.year,
            season=plan.season,
            name=", ".join(
                f"{s.name} ({spl.shorthand(s)})" for s in (spell, *work.more_spells)
            ),
            details=f"{magus.name}: {work_text(work, plan)}."
            + (
                " A Lab Text was written."
                if work.finished and plan.activity == lab_seasons.INVENT
                else ""
            ),
            activity="Invent Spell",
        )
    )


def discovery_moves(
    saga: Saga, worked: Sequence[rules.Outcome]
) -> list[tuple[rules.Outcome, str]]:
    """The experiments seeking a Discovery whose chart roll the risk
    modifier can move onto 10, with the question to ask."""
    found: list[tuple[rules.Outcome, str]] = []
    for outcome in worked:
        work = outcome.lab_work
        chart = work.experiment if work is not None else None
        if chart is None or chart.discovery_shift is None:
            continue
        character = saga.character(outcome.character_id)
        if character is None:
            continue
        found.append(
            (
                outcome,
                research_text.move_card(
                    saga,
                    character,
                    outcome.plan.research.strip(),
                    outcome.plan.risk,
                    chart,
                ),
            )
        )
    return found


def take_discovery_move(saga: Saga, outcome: rules.Outcome, yes: bool) -> None:
    """Record the answer: with yes, a Discovery besides the roll's own
    result, and the move kept on the goal."""
    work = outcome.lab_work
    chart = work.experiment if work is not None else None
    character = saga.character(outcome.character_id)
    if work is None or chart is None or chart.discovery_shift is None:
        return
    if character is None or not yes:
        chart.discovery_shift = None
        return
    goal = ex.goal(character, outcome.plan.research, outcome.plan.research_kind)
    goal.discovery_shift = chart.discovery_shift
    ex.move_to_discovery(chart)
    outcome.notes = [
        n for n in outcome.notes if not n.startswith("Extraordinary Results: ")
    ] + ["Extraordinary Results: " + " ".join(chart.results)]


#: How a season of each family of lab work (lab_seasons.FAMILIES) changes
#: the saga, between what every lab season does (vis paid, the lab's
#: Diary). Pattern: the activity registry (Strategy, reduced to a dict),
#: as advance.EFFECT_APPLIERS.
FamilyApplier = Callable[
    [Saga, Character, Laboratory, SeasonPlan, lab_seasons.LabWork], None
]
FAMILY_APPLIERS: dict[str, FamilyApplier] = {
    lab_seasons.ENCHANTING: _apply_enchanting,
    lab_seasons.FAMILIAR: _apply_familiar,
    lab_seasons.LAB_BUILDING: _apply_laboratory,
    lab_seasons.TAMING_FAMILY: _apply_taming,
    lab_seasons.DECODING: _apply_decoding,
}
