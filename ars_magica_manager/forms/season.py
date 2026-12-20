"""Planning a character's season, independent of how it is drawn: the
Plan Season form (its fields, the plan its values describe, and what
refuses it), a grog's Yearly Update, and the Plan and Clear steps of the
character sheet's This Season and the covenant's Seasons lists
(commands.SectionOps).

Each field of the Plan Season form shows only for the activities that use
it. The form's Virtue and Flaw fields (an Initiation's) are "picker"
fields, chosen from the core's searchable list.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, get_args

from .. import (
    adventure_subjects,
    book_holds,
    book_kinds,
    catalog,
    seasons,
    seat,
    sourcebooks,
    teaching,
)
from .. import books as bk
from .. import lab_texts as lt
from .. import spells as spl
from ..arts import FORMS, TECHNIQUES
from ..commands import Command, Confirm, Form, Picked, Refuse, SectionOps
from ..form_spec import EMPHASIS_HINT, ChoiceReads, DialogField, attr, read_for_choice
from ..markup import escape
from ..models import (
    EPITOME_CHARACTERISTICS,
    REALMS,
    Character,
    Covenant,
    GrogYear,
    Laboratory,
    Saga,
    Season,
    SeasonPlan,
    VirtueFlawInstance,
    XpAllocation,
    is_season,
)
from ..models.definitions import CharacteristicKey
from ..rules import activities as season_rules
from ..rules import (
    apprentice_seasons,
    bjornaer,
    book_seasons,
    experiment,
    laboratory_seasons,
    library,
    merinita,
    mysteries,
    rhine_ranks,
    study,
    study_virtues,
    supplement_seasons,
)
from ..rules import disease as disease_rules
from ..rules import options as rule_options
from ..rules import supplement_work as sw
from ..rules import tradition_seasons as ts
from ..rules.season_work import initiation as initiation_work
from ..seasons import pairs, repeat
from ..seasons import plans as season_plans_text
from ..seasons.projection import as_then
from . import activity as activity_forms
from . import (
    alchemy_seasons,
    arithmetic_seasons,
    land_seasons,
    scholar_seasons,
    tme_book_seasons,
    tower_seasons,
    viresculture_seasons,
)
from . import character as character_forms
from . import church as church_forms
from . import script_components as script_forms
from . import virtue as virtue_forms

ShowIf = Callable[[dict[str, Any]], bool]


#: The Plan Season form's Season field: "Summer 1220".
WHEN = "when"
When = tuple[Season, int]


#: How many Supernatural Abilities Opening the Arts can convert, one
#: Virtue each (DE p. 271).
CONVERSIONS = 3


def when_value(when: When) -> str:
    return f"{when[0]} {when[1]}"


def _opened_for(saga: Saga, existing: SeasonPlan | None, when: When | None) -> When:
    """The season the form opens on: `when`, else the plan's, else the
    current one."""
    if when is not None:
        return when
    if existing is not None:
        return existing.season, existing.year
    return saga.current_season, saga.current_year


def when_of(
    saga: Saga,
    values: dict[str, Any],
    existing: SeasonPlan | None = None,
    when: When | None = None,
) -> When:
    """The season the form's values plan: its Season field, else the one
    it opened on."""
    chosen = values.get(WHEN)
    if isinstance(chosen, str) and " " in chosen:
        season, _, year = chosen.partition(" ")
        if is_season(season) and year.isdigit():
            return season, int(year)
    return _opened_for(saga, existing, when)


def save_season(
    saga: Saga,
    character: Character,
    values: dict[str, Any],
    existing: SeasonPlan | None = None,
    when: When | None = None,
) -> list[SeasonPlan]:
    """Lock in the plan the form's values describe, For the seasons its For
    field says (repeat.FOR_OPTIONS). Planned for more than this season, it
    replaces the later seasons of the plan it changes; for this season
    only, it stays one of them. Returns the plans added after the first."""
    plan = season_plan_from(saga, character, values, existing, when)
    teacher = saga.character(plan.teacher_id) if plan.teacher_id else None
    if (
        plan.activity == season_rules.TAUGHT
        and teacher is not None
        and not seat.may_plan(saga, teacher)
    ):
        # Not this seat's to plan: the teacher's Player is asked instead.
        subject = plan.allocations[0].subject if plan.allocations else ""
        teaching.ask(saga, character, teacher, subject, plan.season, plan.year)
        return []
    choice = values.get(repeat.FOR) or repeat.ONCE
    if existing is not None:
        pairs.drop_pairs(saga, existing)
        if choice == repeat.ONCE:
            plan.series, plan.until_done = existing.series, existing.until_done
            plan.more_needed = existing.more_needed
        else:
            repeat.drop_later(saga, existing)
        if existing in saga.season_plans:
            saga.season_plans.remove(existing)
    added = repeat.plan_repeats(saga, character, plan, choice)
    for each in [plan, *added]:
        pairs.make_pairs(saga, character, each)
    return added


def season_plan_from(
    saga: Saga,
    character: Character,
    values: dict[str, Any],
    existing: SeasonPlan | None = None,
    when: When | None = None,
) -> SeasonPlan:
    """The plan the season form's values describe (hidden fields are
    missing from `values`, so everything is read with a default);
    `existing`, the plan being changed, keeps what its Virtue and Flaw
    name when a drop-down chose the same entry; `when`, the season the
    form opened on."""
    season, year = when_of(saga, values, existing, when)
    values = _with_instances(values, existing)
    activity = values.get("activity") or ""
    if activity == season_rules.ADVENTURE:
        allocations = adventure_subjects.allocations_of(
            values.get(adventure_subjects.ADVENTURE_SUBJECTS)
        )
    else:
        allocations = [
            XpAllocation(values[f"subject_{n}"], values.get(f"points_{n}") or 0)
            for n in range(1, season_rules.MAX_SUBJECTS + 1)
            if values.get(f"subject_{n}")
        ]
    plan = SeasonPlan(
        character_id=character.id,
        year=year,
        season=season,
        activity=activity,
        allocations=allocations,
        source_quality=values.get("source_quality"),
        months_lost=values.get("months_lost") or 0,
        camp_disease=values.get("camp_disease") or "",
        in_lab=bool(values.get("in_lab", True)),
        wounded_month=bool(
            values.get("wounded_month", attr(existing, "wounded_month", True))
        ),
        details=values.get("details") or "",
        correspondence=values.get("correspondence") or "",
        research_kind=experiment.goal_kind(character, values.get("research")),
        **{
            # A supplement activity's title and level, unless the activity
            # reads its own.
            "title": _supplement_title(activity, values),
            "book_level": _supplement_level(activity, values),
            **read_for_choice(activity, values, _SEASON_READS),
        },
    )
    for key, value in _supplement_plan_values(character, activity, values).items():
        setattr(plan, key, value)
    return plan


#: The season form's fields that only some activities read, and the plan's
#: fields they set (Strategy, as a table); a plan's field no activity here
#: reads keeps its default.
_SEASON_READS: ChoiceReads = (
    (
        (season_rules.READ,),
        lambda v: {"book_id": v.get("book_id"), "gloss": bool(v.get("gloss"))},
    ),
    (
        (book_seasons.COPY_BOOK, book_seasons.TRANSLATE_BOOK),
        lambda v: {"book_id": v.get("copy_book_id")},
    ),
    ((book_seasons.COPY_TEXTS,), lambda v: {"book_id": v.get("text_id")}),
    ((book_seasons.WRITE_TABLET,), lambda v: {"spell_id": v.get("tablet_spell_id")}),
    (
        (
            book_seasons.WRITE_SUMMA,
            book_seasons.WRITE_TRACTATUS,
            book_seasons.EDIT_FLORILEGIUM,
        ),
        lambda v: {"title": v.get("title") or ""},
    ),
    ((laboratory_seasons.NEW,), lambda v: {"title": v.get("lab_name") or ""}),
    (
        (laboratory_seasons.TAKE_OVER,),
        lambda v: {"lab_id": v.get("take_over_lab_id")},
    ),
    ((book_seasons.WRITE_SUMMA,), lambda v: {"book_level": v.get("book_level")}),
    (
        (
            book_seasons.WRITE_SUMMA,
            book_seasons.WRITE_TRACTATUS,
            book_seasons.TRANSLATE_BOOK,
        ),
        lambda v: {"language": v.get("language") or ""},
    ),
    (
        (book_seasons.EDIT_FLORILEGIUM,),
        lambda v: {"florilegium_subject": v.get("florilegium_subject") or ""},
    ),
    ((book_seasons.COPY_BOOK,), lambda v: {"quick": bool(v.get("quick"))}),
    (
        (book_seasons.TRANSLATE_BOOK,),
        lambda v: {"culture_lore": bool(v.get("culture_lore"))},
    ),
    (
        (
            book_seasons.TEACH_ABBREVIATIONS,
            apprentice_seasons.TEACH_VIRTUE,
            season_rules.OPEN_TRADITION,
        ),
        lambda v: {"subject_id": v.get("student_id")},
    ),
    (
        (apprentice_seasons.OPEN_ARTS,),
        lambda v: {
            "subject_id": v.get("student_id"),
            "keep_supernatural": bool(v.get("keep_supernatural")),
            "conversions": [
                str(v[f"convert_{i}"])
                for i in range(CONVERSIONS)
                if v.get(f"convert_{i}")
            ],
        },
    ),
    (
        (season_rules.TEACH,),
        lambda v: {
            "subject_id": v.get("student_id"),
            "student_subject": (v.get("student_subject") or "")
            if v.get("student_id")
            else "",
        },
    ),
    ((experiment.INTEGRATE,), lambda v: {"research": v.get("research") or ""}),
    (
        (apprentice_seasons.TEACH_VIRTUE,),
        lambda v: {
            "effect_id": v.get("virtue_id"),
            "taught_flaw_id": v.get("taught_flaw") or None,
        },
    ),
    (
        ("undergo_initiation",),
        lambda v: {"effect_id": _vf_id(v.get("mystery_virtue"))},
    ),
    (
        (
            season_rules.TAUGHT,
            season_rules.TRAINED,
            laboratory_seasons.ASSIST,
            "undergo_initiation",
            "record_lectures",
            "make_wondrous_item",
        ),
        lambda v: {"teacher_id": v.get("teacher_id")},
    ),
    (
        (season_rules.READ, season_rules.VIS_STUDY),
        lambda v: {"art_present": bool(v.get("art_present"))},
    ),
    (
        (season_rules.READ, season_rules.TAUGHT, season_rules.VIS_STUDY),
        lambda v: {"insight_arts": list(v.get("insight_arts") or [])},
    ),
    (
        (
            season_rules.VIS_STUDY,
            *viresculture_seasons.PAYS_VIS,
            *arithmetic_seasons.PAYS_VIS,
            *alchemy_seasons.PAYS_VIS,
            *land_seasons.PAYS_VIS,
        ),
        lambda v: {"vis_from": v.get("vis_from") or "character"},
    ),
    # Art & Academe's artists and scholars: a work of art's choices, the
    # post sought, the lecture commentary edited.
    *scholar_seasons.READS,
    # Legends of Hermes: a Stirps Vitalized or Invigorated.
    *viresculture_seasons.READS,
    # The Mysteries Revised Edition: Rotes invented, a structure bound.
    *arithmetic_seasons.READS,
    # The Mysteries Revised Edition: the Lesser Elixir reinvented.
    *alchemy_seasons.READS,
    # Transforming Mythic Europe: the land project shaped.
    *land_seasons.READS,
    # Transforming Mythic Europe: books copied by magic.
    *tme_book_seasons.READS,
    # The Church: the grade an Ordination seeks, its examiner and die.
    *church_forms.READS,
    # Hermetic Projects: a master mason's season on a Great Tower.
    *tower_seasons.READS,
)


#: The supplement activities that give experience.
_SUPPLEMENT_XP: tuple[str, ...] = tuple(
    a.key for a in supplement_seasons.ACTIVITIES if not a.no_xp
)


_LP_ACTIVITIES = (
    "working_season",
    "workshop_production",
    "make_excellent_item",
    "make_wondrous_item",
    "tournament",
    "apothecary",
    "create_art",
)


_CHARACTERISTICS: tuple[str, ...] = get_args(CharacteristicKey)


_THEMES = (
    "Loyalty",
    "Calmness",
    "Kindness",
    "Bravery",
    "Wisdom",
    "Strength",
    "Justice",
)


#: Plan field -> (dialog key, activities) for the supplements' extra values.
_LEVEL_KEYS = {
    "craft_level": ("workshop_production", "make_excellent_item", "make_wondrous_item"),
    "might": ("tame_animal",),
    "target_level": ("pilgrimage",),
    "product_level": ("produce_remedies",),
    "score_written": ("inspeximus",),
    # Experimental philosophy: the level of a formula researched.
    "formula_level": ("research_formula",),
}


_BONUS_KEYS = {
    "workshop_bonus": (
        "workshop_production",
        "make_excellent_item",
        "make_wondrous_item",
        "create_art",
    ),
    "venture_lp": ("merchant_venture",),
    "elements": ("pilgrimage",),
    "script_bonus": ("undergo_initiation",),
    "sabbat_helpers": ("open_tradition_gift",),
    # Experimental philosophy: a concoction's Philosophic Bonuses.
    "philosophic_bonus": ("produce_remedies",),
}


_TITLE_KEYS = {
    "work_name": (
        "pilgrimage",
        "tame_animal",
        "create_art",
        "research_formula",
        "make_excellent_item",
        "make_wondrous_item",
        "record_lectures",
    ),
    "improve": ("improve_workshop",),
    "exam": ("attend_university",),
    "theme": ("care_of_souls",),
    "lore": ("undergo_initiation",),
    # Experimental philosophy: the formula concocted.
    "formula_name": ("produce_remedies",),
}


def _pick(activity: str, values: dict[str, Any], keys: dict[str, tuple[str, ...]]):
    for key, activities in keys.items():
        if activity in activities:
            return values.get(key)
    return None


def _supplement_level(activity: str, values: dict[str, Any]) -> int | None:
    value = _pick(activity, values, _LEVEL_KEYS)
    if isinstance(value, str):
        return int(value) if value.isdigit() else None
    return value


def _supplement_title(activity: str, values: dict[str, Any]) -> str:
    return _pick(activity, values, _TITLE_KEYS) or ""


def _initiation_plan_values(
    character: Character, values: dict[str, Any]
) -> dict[str, Any]:
    """The plan values of an Initiation: its Virtue, its Ordeal and what the
    Ordeal costs, the script (the hedge's, or the components chosen) and the
    sacrifice made."""
    found: dict[str, Any] = {}
    virtue = values.get("mystery_virtue")
    found["effect_params"] = dict(virtue.params) if virtue else {}
    kind = values.get("ordeal_kind") or ""
    found["ordeal_kind"] = kind
    flaw = values.get("ordeal_flaw") if kind in (sw.GAIN_FLAW, sw.RAISE_FLAW) else None
    found["device_id"] = flaw.vf_id if flaw else None
    found["ordeal_params"] = dict(flaw.params) if flaw else {}
    lost = _own_vf(
        character,
        values.get("ordeal_lost_virtue")
        if kind == sw.LOSE_VIRTUE
        else values.get("ordeal_raised_flaw")
        if kind == sw.RAISE_FLAW
        else None,
    )
    found["ordeal_lost_id"] = lost.vf_id if lost else None
    found["ordeal_lost_params"] = dict(lost.params) if lost else {}
    found["ordeal_condition"] = (values.get("ordeal_condition") or "").strip()
    found["familiar_ever_bound"] = bool(values.get("familiar_ever_bound"))
    found["script_variation"] = values.get("script_variation") or ""
    found["variation_bonus"] = (
        values.get("variation_bonus") or 0 if found["script_variation"] else 0
    )
    found["hedge_script"] = values.get("hedge_script") or ""
    found["refinement_characteristic"] = (
        (values.get("refinement_characteristic") or "")
        if bjornaer.refinement_key(found["hedge_script"]) == "characteristic"
        else ""
    )
    found["script_components"] = (
        [] if found["hedge_script"] else list(values.get(script_forms.KEY) or [])
    )
    found["knows_power"] = bool(values.get("knows_power"))
    found["sacrifice"] = values.get("sacrifice") or ""
    vis_given = found["sacrifice"] == "vis"
    found["sacrifice_art"] = (values.get("sacrifice_art") or "") if vis_given else ""
    found["sacrifice_pawns"] = (
        max(0, values.get("sacrifice_pawns") or 0) if vis_given else 0
    )
    experimental = bool(values.get("experimental_script"))
    found["experimental_script"] = experimental
    found["risk"] = values.get("script_risk") or 0 if experimental else 0
    found["script_sympathy"] = values.get("script_sympathy") or 0 if experimental else 0
    return found


def _supplement_plan_values(
    character: Character, activity: str, values: dict[str, Any]
) -> dict[str, Any]:
    """The rest of a supplement season's plan (decision 38)."""
    found: dict[str, Any] = {
        "other_modifier": _pick(activity, values, _BONUS_KEYS) or 0,
        "characteristic": (
            values.get("characteristic") or "" if activity in _LP_ACTIVITIES else ""
        ),
    }
    if activity == "workshop_production":
        found["quick"] = bool(values.get("manual"))
    if activity in _EXERTED:
        found["experimenting"] = bool(values.get("exert"))
    if activity == "produce_remedies":
        found["extra_vis"] = values.get("doses") or 0
    if activity == "undergo_initiation":
        found.update(_initiation_plan_values(character, values))
    if activity == "inspeximus":
        found["book_id"] = values.get("summa_id")
    if activity == "open_tradition_gift":
        found["site_aura"] = values.get("sabbat_aura")
    if activity == "make_wondrous_item":
        found["site_aura"] = values.get("workshop_aura")
        found["site_realm"] = values.get("workshop_realm") or ""
    return found


def _vf_id(instance: VirtueFlawInstance | None) -> str | None:
    return instance.vf_id if instance else None


def _vf_field(
    key: str,
    label: str,
    saga: Saga,
    character: Character,
    side: str,
    value: VirtueFlawInstance | None,
    show_if: ShowIf,
) -> DialogField:
    """A field choosing a Virtue or Flaw (`side`) for `character`, asking
    for anything the entry names (Delete clears it), from the core's
    searchable list (virtue_forms.choose_virtue_flaw)."""
    by_id = catalog.load_virtue_flaw_catalog_by_id()

    def display(instance: VirtueFlawInstance) -> str:
        definition = by_id.get(instance.vf_id)
        tier = f" ({definition.tier})" if definition else ""
        return catalog.describe_virtue_flaw(instance, by_id) + tier

    return DialogField(
        key,
        label,
        "picker",
        value,
        allow_blank=True,
        placeholder=f"(choose the {side}...)",
        choose=lambda _current: virtue_forms.choose_virtue_flaw(saga, character, side),
        display=display,
        show_if=show_if,
    )


def _with_instances(
    values: dict[str, Any], existing: SeasonPlan | None
) -> dict[str, Any]:
    """`values` with the Initiation's Virtue and Flaw as instances."""
    kept = {
        "mystery_virtue": VirtueFlawInstance(
            existing.effect_id, dict(existing.effect_params)
        )
        if existing and existing.effect_id
        else None,
        "ordeal_flaw": VirtueFlawInstance(
            existing.device_id, dict(existing.ordeal_params)
        )
        if existing and existing.device_id
        else None,
    }
    found = dict(values)
    for key, plan_own in kept.items():
        if key in found:
            found[key] = _vf_of(found[key], plan_own)
    return found


def _vf_of(value: Any, kept: VirtueFlawInstance | None) -> VirtueFlawInstance | None:
    """A Virtue/Flaw field's value as an instance: a picker's is one, a
    drop-down's is the entry's id (keeping what `kept`, the plan's own,
    names when it is the same entry)."""
    if not isinstance(value, str):
        return value
    if not value:
        return None
    if kept is not None and kept.vf_id == value:
        return kept
    return VirtueFlawInstance(value, {})


def _own_vf(character: Character, index: str | None) -> VirtueFlawInstance | None:
    """The character's Virtue or Flaw an "own_vf_options" choice names."""
    if (
        index is None
        or not index.isdigit()
        or int(index) >= len(character.virtues_flaws)
    ):
        return None
    return character.virtues_flaws[int(index)]


def _own_vf_options(
    character: Character, side: str, tiers: tuple[str, ...]
) -> list[tuple[str, str]]:
    """The character's own Virtues or Flaws (`side`) of `tiers`, as select
    options keyed by their place in the list."""
    by_id = catalog.load_virtue_flaw_catalog_by_id()
    return [
        (escape(f"{catalog.describe_virtue_flaw(vf, by_id)} ({entry.tier})"), str(i))
        for i, vf in enumerate(character.virtues_flaws)
        if (entry := by_id.get(vf.vf_id)) is not None
        and entry.side == side
        and entry.tier in tiers
    ]


def _own_vf_value(character: Character, vf_id: str | None, params: dict) -> str | None:
    """The select value of the character's Virtue or Flaw `vf_id`."""
    wanted = VirtueFlawInstance(vf_id or "", dict(params))
    return next(
        (str(i) for i, vf in enumerate(character.virtues_flaws) if vf == wanted), None
    )


def _ordeal_is(
    activity_is: Callable[..., Callable[[dict[str, Any]], bool]], *kinds: str
) -> Callable[[dict[str, Any]], bool]:
    initiation = activity_is("undergo_initiation")
    return lambda values: initiation(values) and values.get("ordeal_kind") in kinds


#: What makes a field's show_if from activity keys (`_activity_is`).
ActivityIs = Callable[..., Callable[[dict[str, Any]], bool]]


def _supplement_total_fields(
    plan: SeasonPlan | None, activity_is: ActivityIs
) -> list[DialogField]:
    """What a supplement season's total uses or aims at: the Characteristic,
    the level of the craft, the animal, the pilgrimage or the remedy, and
    the remedy's doses."""
    level = plan.book_level if plan else None
    return [
        DialogField(
            "characteristic",
            "Characteristic",
            "select",
            (plan.characteristic if plan else "") or None,
            options=[(c.title(), c) for c in _CHARACTERISTICS],
            allow_blank=True,
            placeholder="(the usual one)",
            show_if=activity_is(*_LP_ACTIVITIES),
        ),
        DialogField(
            "craft_level",
            "Craft Level",
            "optint",
            level,
            show_if=activity_is(*_LEVEL_KEYS["craft_level"]),
            hint="Blank: 6 (15 for an excellent item).",
        ),
        DialogField(
            "might",
            "Animal's Might",
            "optint",
            level,
            show_if=activity_is("tame_animal"),
        ),
        DialogField(
            "target_level",
            "Target Level",
            "select",
            str(level) if level in (18, 30) else "18",
            options=[("18 (minor pilgrimage)", "18"), ("30 (major pilgrimage)", "30")],
            show_if=activity_is("pilgrimage"),
        ),
        DialogField(
            "product_level",
            "Product level",
            "optint",
            level,
            placeholder="(the formula's)",
            show_if=activity_is("produce_remedies"),
        ),
        DialogField(
            "doses",
            "Doses",
            "optint",
            (plan.extra_vis if plan else 0) or None,
            placeholder="(as many as the Lab Total makes)",
            show_if=activity_is("produce_remedies"),
            hint="With a Laboratory Text, Lab Total / 5 doses at most (A&A p. 71).",
        ),
    ]


def _inspeximus_fields(
    saga: Saga,
    character: Character,
    plan: SeasonPlan | None,
    activity_is: ActivityIs,
) -> list[DialogField]:
    """An Inspeximus: the summa of the character's own it confirms, and
    their score when they wrote it."""
    return [
        DialogField(
            "score_written",
            "Score when written",
            "optint",
            plan.book_level if plan else None,
            show_if=activity_is("inspeximus"),
            hint="Blank: twice the summa's Level.",
        ),
        DialogField(
            "summa_id",
            "Summa",
            "select",
            plan.book_id if plan else None,
            options=[
                (escape(b.name), b.id)
                for b in saga.books
                if b.type in ("Art Summa", "Ability Summa")
                and b.author == character.name
            ],
            allow_blank=True,
            show_if=activity_is("inspeximus"),
        ),
    ]


def _supplement_bonus_fields(
    plan: SeasonPlan | None, activity_is: ActivityIs
) -> list[DialogField]:
    """What a supplement season adds to its total: a workshop's other
    bonuses, a venture's Labor Points, a pilgrimage's elements overcome and
    an Initiation Script's bonus."""
    bonus = plan.other_modifier if plan else 0
    return [
        DialogField(
            "workshop_bonus",
            "Other bonuses",
            "int",
            bonus,
            show_if=activity_is(*_BONUS_KEYS["workshop_bonus"]),
            hint="Assistants, a craft manual, a specialty...",
        ),
        DialogField(
            "venture_lp",
            "Labor Points gained",
            "int",
            bonus,
            show_if=activity_is("merchant_venture"),
        ),
        DialogField(
            "elements",
            "Elements overcome",
            "int",
            bonus,
            show_if=activity_is("pilgrimage"),
            hint="+3 a season is added for you; add the rest (+3 to +12 each).",
        ),
        DialogField(
            "script_bonus",
            "Script bonus",
            "int",
            bonus,
            show_if=activity_is("undergo_initiation"),
            hint="Leave out a Verditius's first Inner Mystery's Hubris Ordeal: "
            "its +3 is added for you (HoH:MC p. 117). At a folk witches' "
            "sabbat, add +1 for each helping witch with the Ability granted, "
            "at most the Magic aura (Hedge Magic RE p. 46).",
        ),
        DialogField(
            "sabbat_helpers",
            "Sabbat helpers",
            "int",
            bonus,
            show_if=activity_is("open_tradition_gift"),
            hint="Folk witches: Gifted witches helping at a sabbat, +1 each, at "
            "most the Magic aura at the sabbat's site (Hedge Magic RE p. 46).",
        ),
        DialogField(
            "sabbat_aura",
            "Sabbat aura (Magic)",
            "optint",
            plan.site_aura if plan else None,
            show_if=activity_is("open_tradition_gift"),
            hint="The Magic aura where the sabbat is held: no more helpers "
            "count than its strength (Hedge Magic RE pp. 45-46).",
        ),
        DialogField(
            "workshop_aura",
            "Aura where they work",
            "optint",
            plan.site_aura if plan else None,
            show_if=activity_is("make_wondrous_item"),
            hint="The aura of the workshop where the item is made, which "
            "adds by the Realm Interaction table (City & Guild p. 72); blank "
            "for none.",
        ),
        DialogField(
            "workshop_realm",
            "Its realm",
            "select",
            (plan.site_realm or "Magic") if plan else "Magic",
            options=[(r, r) for r in REALMS],
            show_if=activity_is("make_wondrous_item"),
        ),
    ]


def _supplement_title_fields(
    plan: SeasonPlan | None, activity_is: ActivityIs
) -> list[DialogField]:
    """What a supplement season names: the work, the workshop's
    improvement, the exam, the sermon's theme or the Mystagogue's Lore."""
    title = plan.title if plan else ""
    return [
        DialogField(
            "work_name",
            "Name",
            "text",
            title,
            placeholder="the pilgrimage, animal, work, formula or item",
            show_if=activity_is(*_TITLE_KEYS["work_name"]),
        ),
        DialogField(
            "improve",
            "Improve",
            "select",
            title or None,
            options=[("Innovation", "innovation"), ("Raw Materials", "raw materials")],
            allow_blank=True,
            show_if=activity_is("improve_workshop"),
        ),
        DialogField(
            "exam",
            "Exam",
            "select",
            title or None,
            options=[(e.title(), e) for e in ("baccalaureus", "magister", "doctor")],
            allow_blank=True,
            placeholder="(none)",
            show_if=activity_is("attend_university"),
        ),
        DialogField(
            "theme",
            "Sermon theme",
            "select",
            title or None,
            options=[(t, t) for t in _THEMES],
            allow_blank=True,
            show_if=activity_is("care_of_souls"),
        ),
        DialogField(
            "lore",
            "Mystagogue's Lore",
            "text",
            title,
            placeholder="e.g. Mercere Lore",
            show_if=activity_is("undergo_initiation"),
            hint="Not needed with a hedge Script: its tradition's Lore is used.",
        ),
    ]


def _initiation_fields(
    saga: Saga,
    character: Character,
    plan: SeasonPlan | None,
    activity_is: ActivityIs,
) -> list[DialogField]:
    """An Initiation: the Virtue initiated, and the kind of Ordeal."""
    return [
        _vf_field(
            "mystery_virtue",
            "Virtue initiated",
            saga,
            character,
            "Virtue",
            VirtueFlawInstance(plan.effect_id, dict(plan.effect_params))
            if plan and plan.effect_id
            else None,
            show_if=activity_is("undergo_initiation"),
        ),
        DialogField(
            "ordeal_kind",
            "Ordeal",
            "select",
            (sw.ordeal_kind(plan) if plan else "") or None,
            options=[(label, kind) for kind, label in sw.ORDEAL_KINDS.items()],
            allow_blank=True,
            placeholder="(none)",
            show_if=activity_is("undergo_initiation"),
        ),
        DialogField(
            "script_variation",
            "Vary the Script",
            "select",
            (plan.script_variation if plan else "") or None,
            options=[(label, kind) for kind, label in mysteries.VARY_LABELS.items()],
            allow_blank=True,
            placeholder="(no change)",
            show_if=activity_is("undergo_initiation"),
            hint="One change an Initiation: stress die + Intelligence + Lore "
            "against the Ease Factor; failing fails the Initiation.",
        ),
        DialogField(
            "variation_bonus",
            "The change adds",
            "int",
            plan.variation_bonus if plan else 0,
            show_if=lambda values: (
                activity_is("undergo_initiation")(values)
                and bool(values.get("script_variation"))
            ),
            hint="To the Script bonus; negative when removing a component.",
        ),
        DialogField(
            "refinement_characteristic",
            "Refined Characteristic",
            "select",
            (plan.refinement_characteristic if plan else "") or None,
            options=[(c.title(), c) for c in EPITOME_CHARACTERISTICS],
            required=True,
            allow_blank=True,
            placeholder="(pick to count earlier increases)",
            hint="Counts earlier Refinements to this Characteristic (+3 Ease Factor each, HoH:MC p. 33).",
            show_if=lambda values: (
                activity_is("undergo_initiation")(values)
                and bjornaer.refinement_key(values.get("hedge_script") or "")
                == "characteristic"
            ),
        ),
        *_script_fields(saga, character, plan, activity_is),
    ]


#: The sacrifices an Initiation's Script can make that aren't one of the
#: initiate's records (TMRE pp. 12, 15): wealth kept as a line in the
#: Diary, vis taken from his stock, a season of service the next season.
SACRIFICE_KINDS: list[tuple[str, str]] = [
    ("Mundane wealth", "wealth"),
    ("A season serving the cult (the next season)", "service"),
    ("Vis", "vis"),
]


def sacrifice_options(saga: Saga, character: Character) -> list[tuple[str, str]]:
    """What an Initiation can sacrifice (TMRE pp. 12, 15): the initiate's
    enchanted devices (a talisman among them), carried items, books and
    familiar, an apprentice, mundane wealth, vis or a season's service.
    What has been given up is gone, so it can be sacrificed only once
    (TMRE p. 16)."""
    devices = [
        (
            f"{escape(d.name)} ({'talisman' if d.talisman else 'device'})",
            f"device:{d.id}",
        )
        for d in saga.enchanted_devices
        if d.holder_kind == "character" and d.holder_id == character.id
    ]
    items = [(escape(i.name or "an item"), f"item:{i.id}") for i in character.inventory]
    books = [
        (f"{escape(b.name)} (book)", f"book:{b.id}")
        for b in saga.books
        if b.owner_kind == "character" and b.owner_id == character.id
    ]
    familiar = saga.familiar_of(character.id)
    bonded = (
        [
            (
                f"{escape(familiar.name or 'The familiar')} (familiar)",
                f"familiar:{familiar.id}",
            )
        ]
        if familiar is not None
        else []
    )
    apprentices = [
        (f"{escape(a.name)} (apprentice)", f"apprentice:{a.id}")
        for a in rhine_ranks.apprentices_of(saga, character)
    ]
    return devices + items + books + bonded + apprentices + SACRIFICE_KINDS


def _script_fields(
    saga: Saga, character: Character, plan: SeasonPlan | None, activity_is: ActivityIs
) -> list[DialogField]:
    """An Initiation's Script: a hedge tradition's, whether the Mystagogue
    knows the power, and an experimental Script's risk and sympathy."""
    initiation = activity_is("undergo_initiation")

    def experimental(values: dict[str, Any]) -> bool:
        return initiation(values) and bool(values.get("experimental_script"))

    def hermetic(values: dict[str, Any]) -> bool:
        return initiation(values) and not values.get("hedge_script")

    return [
        DialogField(
            "hedge_script",
            "Hedge Script",
            "select",
            (plan.hedge_script if plan else "") or None,
            options=ts.script_options(saga, character),
            allow_blank=True,
            placeholder="(none: a Hermetic Mystery)",
            show_if=initiation,
            hint="A hedge tradition's Script: its Ease Factor, Characteristic "
            "and Lore are used, and the Script bonus above is added to its own.",
        ),
        script_forms.components_field(
            initiation_work.components_for(character),
            plan.script_components if plan else [],
            show_if=hermetic,
            name=character.name,
        ),
        DialogField(
            "sacrifice",
            "Sacrificed",
            "select",
            (plan.sacrifice if plan else "") or None,
            options=sacrifice_options(saga, character),
            allow_blank=True,
            placeholder="(nothing given up)",
            show_if=initiation,
            hint="What the Script gives up, taken even if the Initiation fails: wealth,"
            " service, a talisman, familiar, device, books, vis or an apprentice "
            "(TMRE pp. 12, 15-16).",
        ),
        DialogField(
            "sacrifice_art",
            "Vis of",
            "select",
            (plan.sacrifice_art if plan else "") or None,
            options=[(a, a) for a in (*TECHNIQUES, *FORMS)],
            allow_blank=True,
            show_if=lambda v: initiation(v) and v.get("sacrifice") == "vis",
        ),
        DialogField(
            "sacrifice_pawns",
            "Pawns sacrificed",
            "int",
            plan.sacrifice_pawns if plan else 0,
            show_if=lambda v: initiation(v) and v.get("sacrifice") == "vis",
            hint="Taken from the initiate's own raw vis when the season is played.",
        ),
        DialogField(
            "knows_power",
            "Mystagogue knows the power",
            "check",
            bool(plan and plan.knows_power),
            show_if=initiation,
            hint="Counted anyway when they have the Virtue initiated; otherwise "
            "the Target rises (18 / 30, or a hedge Script's +3 / +9).",
        ),
        DialogField(
            "experimental_script",
            "Experimental Script",
            "check",
            bool(plan and plan.experimental_script),
            show_if=initiation,
            hint="No Script, or one that falls short: the bonus above is the proposed "
            "rite's; rolls Extraordinary Results and the rite's validity.",
        ),
        DialogField(
            "script_risk",
            "Risk (0-3)",
            "int",
            plan.risk if plan and plan.experimental_script else 0,
            show_if=experimental,
            hint="Added to the chart roll, the validity roll and the total.",
        ),
        DialogField(
            "script_sympathy",
            "Sympathy bonus",
            "int",
            plan.script_sympathy if plan else 0,
            show_if=experimental,
            hint="The storyguide's, for how well the rite fits the Virtue "
            "(-5 to +5); it doesn't raise the validity roll's Ease Factor.",
        ),
    ]


def _ordeal_fields(
    saga: Saga,
    character: Character,
    plan: SeasonPlan | None,
    activity_is: ActivityIs,
) -> list[DialogField]:
    """An Initiation's Ordeal: the Flaw it gains or raises, or the Virtue
    it loses."""
    lost = (
        _own_vf_value(character, plan.ordeal_lost_id, plan.ordeal_lost_params)
        if plan
        else None
    )
    return [
        _vf_field(
            "ordeal_flaw",
            "Flaw gained",
            saga,
            character,
            "Flaw",
            VirtueFlawInstance(plan.device_id, dict(plan.ordeal_params))
            if plan and plan.device_id
            else None,
            show_if=_ordeal_is(activity_is, sw.GAIN_FLAW, sw.RAISE_FLAW),
        ),
        DialogField(
            "ordeal_lost_virtue",
            "Virtue lost",
            "select",
            lost,
            options=_own_vf_options(character, "Virtue", ("Minor", "Major")),
            allow_blank=True,
            placeholder="(choose one of their Virtues)",
            show_if=_ordeal_is(activity_is, sw.LOSE_VIRTUE),
        ),
        DialogField(
            "ordeal_raised_flaw",
            "Minor Flaw raised",
            "select",
            lost,
            options=_own_vf_options(character, "Flaw", ("Minor",)),
            allow_blank=True,
            placeholder="(choose one of their Minor Flaws)",
            show_if=_ordeal_is(activity_is, sw.RAISE_FLAW),
        ),
        DialogField(
            "ordeal_condition",
            "Vulnerable Magic's condition",
            "text",
            plan.ordeal_condition if plan else "",
            placeholder="e.g. when touching iron",
            show_if=_always_gives_flaw(activity_is),
            hint="Glamour always brings Vulnerable Magic, with a condition the "
            "magus doesn't have it for already (HoH:MC pp. 87, 102).",
        ),
        DialogField(
            "familiar_ever_bound",
            "Has ever bound a familiar",
            "check",
            bool(plan and plan.familiar_ever_bound),
            show_if=_gives_heartbeast(activity_is),
            hint="One since dead or released, which the saga no longer holds: "
            "the Ritual of Twelve Years then fails (HoH:MC p. 24).",
        ),
    ]


def _gives_heartbeast(activity_is: ActivityIs) -> Callable[[dict[str, Any]], bool]:
    """Shown for House Bjornaer's Ritual of Twelve Years."""
    initiation = activity_is("undergo_initiation")
    return lambda values: (
        initiation(values)
        and bjornaer.gives_heartbeast(
            _vf_id(values.get("mystery_virtue")) or "", values.get("hedge_script") or ""
        )
    )


def _always_gives_flaw(activity_is: ActivityIs) -> Callable[[dict[str, Any]], bool]:
    """Shown for an Initiation into a Mystery that always brings a Flaw
    with a condition (Glamour)."""
    initiation = activity_is("undergo_initiation")
    return lambda values: (
        initiation(values)
        and (_vf_id(values.get("mystery_virtue")) in merinita.ALWAYS_GIVES)
    )


#: The workshop seasons a craftsman may exert himself in (City & Guild pp.
#: 73-74; Klaus exerts on a wondrous item, p. 76).
_EXERTED = ("workshop_production", "make_excellent_item", "make_wondrous_item")


def _workshop_production_fields(
    plan: SeasonPlan | None, activity_is: ActivityIs
) -> list[DialogField]:
    """Workshop production's choices: writing a craft manual, and exerting
    (in an excellent or wondrous item's season too)."""
    return [
        DialogField(
            "manual",
            "Write a craft manual",
            "check",
            bool(plan and plan.quick),
            show_if=activity_is("workshop_production"),
            hint="Costs 1 Labor Point; needs Artes Liberales 1.",
        ),
        DialogField(
            "exert",
            "Exert",
            "check",
            bool(plan and plan.experimenting),
            show_if=activity_is(*_EXERTED),
            hint="+ a simple die to the Workshop Total, and an Aging roll.",
        ),
    ]


def _philosophy_fields(
    character: Character, plan: SeasonPlan | None, activity_is: ActivityIs
) -> list[DialogField]:
    """Experimental philosophy's: the level of a formula researched, and
    the formula concocted with its Philosophic Bonuses (A&A pp. 70-71)."""
    level = plan.book_level if plan else None
    title = (plan.title if plan else "") or None
    return [
        DialogField(
            "formula_level",
            "Formula's level",
            "optint",
            level,
            placeholder="(set later)",
            show_if=activity_is("research_formula"),
            hint="Its guideline's base + magnitudes for its Detail, Alteration "
            "or Potency, as a spell's (A&A pp. 71-78).",
        ),
        DialogField(
            "formula_name",
            "Formula",
            "select",
            title if title in character.formulas else None,
            options=[(escape(name), name) for name in character.formulas],
            allow_blank=True,
            placeholder="(none learned: type the product's level)",
            show_if=activity_is("produce_remedies"),
        ),
        DialogField(
            "philosophic_bonus",
            "Philosophic Bonuses",
            "int",
            plan.other_modifier if plan else 0,
            show_if=activity_is("produce_remedies"),
            hint="Shape and Material, an experiment's Risk Modifier, the "
            "laboratory's: no more than the Ability counts (A&A p. 71).",
        ),
    ]


def _supplement_fields(
    saga: Saga,
    character: Character,
    existing: SeasonPlan | None,
    activity_is: ActivityIs,
) -> list[DialogField]:
    """The season form's fields for the supplement sub-systems."""
    plan = existing
    return [
        *_supplement_total_fields(plan, activity_is),
        *_inspeximus_fields(saga, character, plan, activity_is),
        *_supplement_bonus_fields(plan, activity_is),
        *_supplement_title_fields(plan, activity_is),
        *_initiation_fields(saga, character, plan, activity_is),
        *_ordeal_fields(saga, character, plan, activity_is),
        *_workshop_production_fields(plan, activity_is),
        *_philosophy_fields(character, plan, activity_is),
        # Art & Academe's artists and scholars.
        *scholar_seasons.fields(saga, character, plan, activity_is),
        # Legends of Hermes: Hermetic Viresculture's Stirps.
        *viresculture_seasons.fields(plan, activity_is),
        # The Mysteries Revised Edition: Rotes, an enchanted structure.
        *arithmetic_seasons.fields(plan, activity_is),
        # The Mysteries Revised Edition: the Lesser Elixir's ingredient.
        *alchemy_seasons.fields(plan, activity_is),
        # Transforming Mythic Europe: the land project shaped.
        *land_seasons.fields(saga, plan, activity_is),
        # Transforming Mythic Europe: the book copied by magic.
        *tme_book_seasons.fields(saga, character, plan, activity_is),
        # The Church: an Ordination's grade, examiner and die.
        *church_forms.season_fields(character, plan, activity_is),
        # Hermetic Projects: a master mason's season on a Great Tower.
        *tower_seasons.fields(plan, activity_is),
    ]


def studied_art(saga: Saga, values: dict[str, Any]) -> str | None:
    """The Art the season form's values study (a book's, or the first
    subject's), or None when it studies none yet."""
    subject = values.get("subject_1") or ""
    if values.get("activity") == season_rules.READ:
        book = next((b for b in saga.books if b.id == values.get("book_id")), None)
        subject = (season_rules.book_subject(book) if book else None) or ""
    kind, _, name = subject.partition(":")
    return name if kind == "art" else None


def insight_choice(
    saga: Saga, character: Character, current: Any, values: dict[str, Any]
) -> Form | Refuse:
    """Secondary Insight's Arts, ticked on a grid: the Forms when the
    season studies a Technique, the Techniques when a Form, each with its
    score; no more than the Virtue allows."""
    art = studied_art(saga, values)
    if art is None:
        return Refuse("Secondary Insight", "Choose the Art the season studies first.")
    pool, count, side = study_virtues.insight_pool(art)
    chosen = set(current or [])

    def label(name: str) -> str:
        return f"{name} ({season_rules.score(character, f'art:{name}')})"

    fields = [
        DialogField(
            "studied",
            "",
            "info",
            f"Studying {escape(art)}: tick up to {count} {side}, 1 xp each "
            "(no Affinity). None ticked: the lowest-scored.",
        ),
        *(DialogField(name, label(name), "check", name in chosen) for name in pool),
    ]

    def ticked(values: dict[str, Any]) -> list[str]:
        return [name for name in pool if values.get(name)]

    def too_many(values: dict[str, Any]) -> str | None:
        found = len(ticked(values))
        return (
            f"Tick no more than {count} {side} ({found} ticked)."
            if found > count
            else None
        )

    return Form(
        "Secondary Insight",
        lambda: fields,
        lambda values: Picked(ticked(values)),
        validate=too_many,
        save_label="Choose",
    )


def _activity_is(*keys: str) -> ShowIf:
    """A field's show_if: shown while the Activity is one of `keys`."""
    return lambda values: values.get("activity") in keys


def _book_options(saga: Saga, character: Character) -> list[tuple[str, str]]:
    found = [
        (escape(seasons.book_label(b)), b.id)
        for b in bk.studyable_books(saga, character)
    ]
    if rule_options.is_on(saga, rule_options.LARGE_LIBRARY):
        found += library_options(saga, character)
    return found


def library_options(saga: Saga, character: Character) -> list[tuple[str, str]]:
    """Each subject the covenant's library holds a summa on, studied as one
    (the Large Library rule): its Level and Quality."""
    subjects = sorted(
        {
            s
            for b in saga.books
            if b.owner_kind == "covenant"
            and b.owner_id == character.covenant_id
            and (s := season_rules.book_subject(b)) is not None
        }
    )
    found = []
    for subject in subjects:
        figures = season_rules.library_figures(saga, character, subject)
        if figures is None:
            continue
        name = subject.split(":", 1)[1]
        found.append(
            (
                f"The library on {escape(name)} (Level {figures.level}, Quality "
                f"{figures.quality})",
                season_rules.LIBRARY_PREFIX + subject,
            )
        )
    return found


def study_fields(
    saga: Saga, character: Character, existing: SeasonPlan | None
) -> list[DialogField]:
    """The Activity, and the Source Quality, book or teacher it studies from."""
    gloss = attr(existing, "gloss", False)
    hidden = _hidden_study_fields(saga, character, bool(gloss))
    fields = [
        DialogField(
            "activity",
            "Activity",
            "picker",
            attr(existing, "activity", None),
            required=True,
            placeholder="(choose the activity...)",
            choose=lambda current: activity_forms.choose_activity(
                saga, character, current
            ),
            display=activity_forms.activity_label,
            hint="Filter by Type or Book, or type to search. The line above "
            "Save shows what the season will give.",
        ),
        DialogField(
            "source_quality",
            "Source Quality",
            "optint",
            attr(existing, "source_quality", None),
            show_if=_activity_is(
                season_rules.PRACTICE, season_rules.ADVENTURE, *_SUPPLEMENT_XP
            ),
            hint=(
                "Practice: blank for 4 (5 for a spell's Mastery). Adventure: "
                "the storyguide's 5 to 10. Others: see the line above Save."
            ),
        ),
        *_reading_fields(saga, character, existing, gloss),
        _teacher_field(saga, character, existing),
    ]
    return [f for f in fields if f.key not in hidden]


def _hidden_study_fields(saga: Saga, character: Character, gloss: bool) -> set[str]:
    """The study fields left off the form: glossing with the book out of play
    (unless the plan already glosses), and the fields for a Virtue or Flaw
    only its holders see."""
    hidden = (
        set()
        if gloss or sourcebooks.rules_apply(saga, book_kinds.GLOSS.book)
        else {"gloss"}
    )
    if not study_virtues.needs_presence(character):
        hidden.add("art_present")
    if not study_virtues.shows_insight(character):
        hidden.add("insight_arts")
    return hidden


def _reading_fields(
    saga: Saga, character: Character, existing: SeasonPlan | None, gloss: Any
) -> list[DialogField]:
    """What reading a book and studying vis ask: the book, glossing it, the
    Art present and the Secondary Insight."""
    return [
        DialogField(
            "book_id",
            "Book",
            "select",
            attr(existing, "book_id", None),
            options=_book_options(saga, character),
            allow_blank=True,
            show_if=_activity_is(season_rules.READ),
            hint="The covenant's library and the character's own books.",
        ),
        DialogField(
            "gloss",
            "Gloss it (+1 Quality)",
            "check",
            bool(gloss),
            hint="A reader at least half as skilled as its Level, with better "
            "Communication than its author, glosses it while reading: +1, once.",
            show_if=_activity_is(season_rules.READ),
        ),
        DialogField(
            "art_present",
            "The Art is present",
            "check",
            bool(attr(existing, "art_present", False)),
            hint="Studying an Art beside its substance (a fire for Ignem): "
            "Study Bonus adds 2; Study Requirement needs it.",
            show_if=_activity_is(season_rules.READ, season_rules.VIS_STUDY),
        ),
        DialogField(
            "insight_arts",
            "Secondary Insight",
            "picker",
            list(attr(existing, "insight_arts", None) or []) or None,
            allow_blank=True,
            placeholder="(the lowest-scored)",
            hint="Tick the 4 Forms (studying a Technique) or 2 Techniques "
            "(a Form) that gain 1 xp.",
            choose=lambda current, values: insight_choice(
                saga, character, current, values
            ),
            choose_with_values=True,
            display=lambda arts: ", ".join(arts or []) or "(the lowest-scored)",
            show_if=_activity_is(
                season_rules.READ, season_rules.TAUGHT, season_rules.VIS_STUDY
            ),
        ),
    ]


def _teacher_field(
    saga: Saga, character: Character, existing: SeasonPlan | None
) -> DialogField:
    """The teacher, master, Mystagogue or assisted magus: the other
    characters, grogs last."""
    return DialogField(
        "teacher_id",
        "Teacher / master",
        "select",
        attr(existing, "teacher_id", None),
        options=[
            (escape(c.name), c.id)
            for c in saga.characters
            if c.id != character.id and c.type != "grog"
        ]
        + [
            (escape(c.name), c.id)
            for c in saga.characters
            if c.id != character.id and c.type == "grog"
        ],
        allow_blank=True,
        show_if=_activity_is(
            season_rules.TAUGHT,
            season_rules.TRAINED,
            laboratory_seasons.ASSIST,
            "undergo_initiation",
            "record_lectures",
            "make_wondrous_item",
        ),
        hint="A teacher plans Teach that season; the magus you assist plans lab work. "
        "Mystagogue: none for self-initiation. Wondrous item: one assistant (half "
        "their Craft).",
    )


def _subject_fields(
    saga: Saga, character: Character, existing: SeasonPlan | None
) -> list[DialogField]:
    """Where the season's experience goes: one subject for most activities,
    two for Exposure, up to three for Practice, each with its share of its
    Source Quality; an Adventure's any number, in a list of their own."""
    options = seasons.subject_options(saga, character)
    adventure = existing is not None and existing.activity == season_rules.ADVENTURE
    shares = existing.allocations if existing else []
    rows = [] if adventure else shares
    fields: list[DialogField] = []
    for n in range(1, season_rules.MAX_SUBJECTS + 1):
        allocation = rows[n - 1] if len(rows) >= n else None
        if n == 1:
            shown = _activity_is(
                season_rules.EXPOSURE,
                season_rules.CAMPAIGNING,
                season_rules.PRACTICE,
                season_rules.TAUGHT,
                season_rules.TEACH,
                season_rules.TRAINED,
                season_rules.VIS_STUDY,
                book_seasons.WRITE_SUMMA,
                book_seasons.WRITE_TRACTATUS,
                *_SUPPLEMENT_XP,
                *season_rules.TRADITION_ACTIVITIES,
            )
        elif n == 2:
            shown = _activity_is(
                season_rules.EXPOSURE,
                season_rules.CAMPAIGNING,
                season_rules.PRACTICE,
            )
        else:
            shown = _activity_is(season_rules.PRACTICE)
        fields.append(
            DialogField(
                f"subject_{n}",
                "Experience in" if n == 1 else f"...and in ({n})",
                "select",
                allocation.subject if allocation else None,
                options=options,
                allow_blank=True,
                show_if=shown,
                hint=(
                    "What the season's experience goes into (Teach: Teaching "
                    "or the language used)."
                    if n == 1
                    else "Exposure: 1 xp each in two. Practice: split its "
                    "Source Quality, the lowest of theirs."
                    if n == 2
                    else ""
                ),
            )
        )
        fields.append(
            DialogField(
                f"points_{n}",
                f"Source Quality to ({n})",
                "optint",
                allocation.points if allocation and allocation.points else None,
                show_if=_activity_is(season_rules.PRACTICE),
                hint="Practice in one subject: leave blank, it takes it all."
                if n == 1
                else "",
            )
        )
    fields.append(
        adventure_subjects.subjects_field(
            options,
            season_plans_text.spell_names(saga, character),
            shares if adventure else [],
            _activity_is(season_rules.ADVENTURE),
        )
    )
    return fields


def _book_work_fields(
    saga: Saga, character: Character, existing: SeasonPlan | None
) -> list[DialogField]:
    """Writing, copying and translating books, and copying Lab Texts."""
    return [
        DialogField(
            "title",
            "Title",
            "text",
            attr(existing, "title", ""),
            placeholder="blank: named for its subject",
            show_if=_activity_is(
                book_seasons.WRITE_SUMMA,
                book_seasons.WRITE_TRACTATUS,
                book_seasons.EDIT_FLORILEGIUM,
            ),
        ),
        DialogField(
            "book_level",
            "Summa Level",
            "optint",
            attr(existing, "book_level", None),
            placeholder="The most",
            show_if=_activity_is(book_seasons.WRITE_SUMMA),
            hint="Each Level below the most adds Quality (+1, +3 for an Ability).",
        ),
        DialogField(
            "language",
            "Language",
            "text",
            attr(existing, "language", "") or "Latin",
            show_if=_activity_is(
                book_seasons.WRITE_SUMMA,
                book_seasons.WRITE_TRACTATUS,
                book_seasons.TRANSLATE_BOOK,
            ),
            hint="Written in, or translated into.",
        ),
        DialogField(
            "copy_book_id",
            "Book",
            "select",
            attr(existing, "book_id", None),
            options=_book_options(saga, character),
            allow_blank=True,
            show_if=_activity_is(book_seasons.COPY_BOOK, book_seasons.TRANSLATE_BOOK),
        ),
        DialogField(
            "quick",
            "Quick copy (x3, Quality -1)",
            "check",
            attr(existing, "quick", False),
            show_if=_activity_is(book_seasons.COPY_BOOK),
        ),
        DialogField(
            "culture_lore",
            "Area Lore 3 of the source culture",
            "check",
            attr(existing, "culture_lore", False),
            show_if=_activity_is(book_seasons.TRANSLATE_BOOK),
            hint="Unticked, the translation loses a Quality point for the culture "
            "(never for a Hermetic text a magus translates).",
        ),
        DialogField(
            "text_id",
            "Lab Text",
            "select",
            attr(existing, "book_id", None),
            # Every text he can get at: one he can't read yet says so, and
            # the season refuses it with the reason.
            options=[
                (escape(b.name + lt.cant_read_tag(saga, character, b)), b.id)
                for b in saga.books
                if b.type in ("Lab Text", "Casting Tablet")
                and library.can_read(saga, character, b)
            ],
            allow_blank=True,
            show_if=_activity_is(book_seasons.COPY_TEXTS),
        ),
        DialogField(
            "florilegium_subject",
            "Florilegium subject",
            "select",
            attr(existing, "florilegium_subject", "") or None,
            options=_florilegium_subjects(saga, character),
            allow_blank=True,
            hint="The tractatus on it you can get at, not bound in a codex, are "
            "bound best first.",
            show_if=_activity_is(book_seasons.EDIT_FLORILEGIUM),
        ),
        DialogField(
            "tablet_spell_id",
            "Spell (mastered)",
            "select",
            attr(existing, "spell_id", None),
            options=_mastered_spells(saga, character),
            allow_blank=True,
            show_if=_activity_is(book_seasons.WRITE_TABLET),
        ),
    ]


def _new_lab_fields(
    character: Character, existing: SeasonPlan | None
) -> list[DialogField]:
    """Setting up a new laboratory: its name."""
    named = existing is not None and existing.activity == laboratory_seasons.NEW
    return [
        DialogField(
            "lab_name",
            "Laboratory's name",
            "text",
            existing.title if named and existing else "",
            placeholder=f"blank: {character.name}'s laboratory",
            show_if=_activity_is(laboratory_seasons.NEW),
            hint="Made in the magus's covenant when the season is applied.",
        )
    ]


def _take_over_fields(
    saga: Saga, character: Character, existing: SeasonPlan | None
) -> list[DialogField]:
    """Taking over a laboratory: which one (those with no owner, and the
    plan's own)."""
    current = (
        existing.lab_id
        if existing is not None and existing.activity == laboratory_seasons.TAKE_OVER
        else None
    )
    labs = laboratory_seasons.can_take_over(saga, character)
    chosen = saga.laboratory(current) if current else None
    if chosen is not None and chosen not in labs:
        labs.insert(0, chosen)

    def label(lab: Laboratory) -> str:
        covenant = saga.covenant(lab.covenant_id)
        if covenant is None or lab.covenant_id == character.covenant_id:
            return escape(lab.name)
        return escape(f"{lab.name} ({covenant.name})")

    return [
        DialogField(
            "take_over_lab_id",
            "Laboratory",
            "select",
            current,
            options=[(label(lab), lab.id) for lab in labs],
            allow_blank=True,
            show_if=_activity_is(laboratory_seasons.TAKE_OVER),
            hint="A laboratory with no owner. It becomes the magus's when the "
            "season is applied; one they already have is left without an owner.",
        )
    ]


def _florilegium_subjects(saga: Saga, character: Character) -> list[tuple[str, str]]:
    """The subjects the character can get at unbound tractatus on."""
    names = season_plans_text.spell_names(saga, character)
    found: dict[str, int] = {}
    for book in saga.books:
        subject = book_seasons.book_subject(book)
        if (
            book.type == "Tractatus"
            and subject
            and library.codex_of(saga, book) is None
            and library.can_read(saga, character, book)
        ):
            found[subject] = found.get(subject, 0) + 1
    return [
        (escape(f"{season_rules.subject_label(s, names)} ({n} tractatus)"), s)
        for s, n in found.items()
    ]


def _mastered_spells(saga: Saga, character: Character) -> list[tuple[str, str]]:
    """The spells the character has mastered, for writing Casting Tablets."""
    found = []
    for known in character.spells_known:
        spell = catalog.find_spell(saga, known.spell_id)
        if spell is not None and known.mastery_score >= 1:
            found.append((escape(f"{spell.name} ({spl.shorthand(spell)})"), spell.id))
    return found


def _student_and_research_fields(
    saga: Saga, character: Character, existing: SeasonPlan | None
) -> list[DialogField]:
    """The student taught, and the goal of a research season."""
    return [
        DialogField(
            "student_id",
            "Student",
            "select",
            attr(existing, "subject_id", None),
            options=[
                (escape(c.name), c.id)
                for c in saga.characters
                if c.id != character.id and c.type != "grog"
            ],
            allow_blank=True,
            show_if=_activity_is(
                book_seasons.TEACH_ABBREVIATIONS,
                apprentice_seasons.OPEN_ARTS,
                apprentice_seasons.TEACH_VIRTUE,
                season_rules.OPEN_TRADITION,
                season_rules.TEACH,
            ),
            hint="Teaching: the student's Be taught is planned with it.",
        ),
        DialogField(
            "keep_supernatural",
            "Keep Supernatural Abilities",
            "check",
            attr(existing, "keep_supernatural", False),
            show_if=_activity_is(apprentice_seasons.OPEN_ARTS),
            hint=(
                "Only if the Intellego Vim Lab Total is at least double what "
                "the apprentice's Supernatural Abilities need; otherwise they "
                "are lost (DE p. 271)."
            ),
        ),
        *(
            DialogField(
                f"convert_{i}",
                "Or convert them into" if i == 0 else f"And into ({i + 1})",
                "select",
                (
                    (attr(existing, "conversions", None) or [])[i]
                    if i < len(attr(existing, "conversions", None) or [])
                    else None
                ),
                options=apprentice_seasons.convertible(character),
                allow_blank=True,
                placeholder="(keep or lose them)" if i == 0 else "(none)",
                show_if=_activity_is(apprentice_seasons.OPEN_ARTS),
                hint="At double the Lab Total needed, each Supernatural Ability "
                "becomes a Hermetic Virtue of yours of its own size, Major for "
                "Major and Minor for Minor; the rest are lost (DE p. 271)."
                if i == 0
                else "",
            )
            for i in range(CONVERSIONS)
        ),
        DialogField(
            "student_subject",
            "Teaching them",
            "select",
            attr(existing, "student_subject", "") or None,
            options=seasons.subject_options(saga, character),
            allow_blank=True,
            show_if=lambda v: (
                v.get("activity") == season_rules.TEACH and bool(v.get("student_id"))
            ),
            hint="What the student is taught: up to the teacher's own score.",
        ),
        DialogField(
            "research",
            "Research goal",
            "select",
            attr(existing, "research", "") or None,
            options=character_forms.research_goal_options(character),
            required=True,
            allow_blank=True,
            placeholder="(add one on the Research tab first)",
            show_if=_activity_is(experiment.INTEGRATE),
            hint="The insight is toward it. Goals are added on the magus's "
            "Research tab.",
        ),
    ]


def _correspondence_fields(
    saga: Saga, character: Character, existing: SeasonPlan | None
) -> list[DialogField]:
    """Useful correspondence alongside the season (Covenants in play): the
    subject it is on, +1 xp in it."""
    if not sourcebooks.rules_apply(saga, "Covenants"):
        return []
    return [
        DialogField(
            "correspondence",
            "Correspondence on",
            "select",
            attr(existing, "correspondence", "") or None,
            options=seasons.subject_options(saga, character),
            allow_blank=True,
            placeholder="(none this season)",
            hint="Useful correspondence on a theme of your research or reading, "
            "with at least one letter received: +1 xp in it (one a season).",
        )
    ]


def _wound_fields(
    character: Character, existing: SeasonPlan | None
) -> list[DialogField]:
    """The wounded-a-month tick, for a character whose wounds are at -3 to
    -5 (study goes on, halved if they last a month or more: DE p. 405)."""
    if not study.wounds_may_halve(character):
        return []
    return [
        DialogField(
            "wounded_month",
            "Wounded a month or more of the season",
            "check",
            attr(existing, "wounded_month", True),
            show_if=lambda values: season_rules.wound_may_halve(
                values.get("activity") or ""
            ),
            hint="At a Wound Penalty of -3 to -5 for a month or more of the "
            "season, its Advancement Total is halved (DE p. 405). Untick it "
            "when the wounds heal sooner.",
        )
    ]


def _closing_fields(
    character: Character, existing: SeasonPlan | None
) -> list[DialogField]:
    """The Virtue taught, where vis comes from, the die, months lost and notes."""
    return [
        DialogField(
            "virtue_id",
            "Hermetic Virtue",
            "select",
            attr(existing, "effect_id", None),
            options=apprentice_seasons.teachable_virtues(character),
            allow_blank=True,
            show_if=_activity_is(apprentice_seasons.TEACH_VIRTUE),
        ),
        DialogField(
            "taught_flaw",
            "With a Hermetic Flaw",
            "select",
            attr(existing, "taught_flaw_id", None),
            options=apprentice_seasons.teachable_virtues(character, flaws=True),
            allow_blank=True,
            placeholder="(none)",
            show_if=_activity_is(apprentice_seasons.TEACH_VIRTUE),
            hint="One of the teacher's own: +3 (Minor) or +9 (Major) to the "
            "Source Quality, and the student gains it too (DE p. 271).",
        ),
        DialogField(
            "vis_from",
            "Vis from",
            "select",
            attr(existing, "vis_from", "") or "character",
            options=[
                ("Their own raw vis", "character"),
                ("Their laboratory's raw vis", "laboratory"),
                ("Their covenant's vis stores", "covenant"),
            ],
            show_if=_activity_is(
                season_rules.VIS_STUDY,
                *viresculture_seasons.PAYS_VIS,
                *arithmetic_seasons.PAYS_VIS,
                *alchemy_seasons.PAYS_VIS,
                *land_seasons.PAYS_VIS,
            ),
        ),
        DialogField(
            "camp_disease",
            "The camp's disease",
            "select",
            attr(existing, "camp_disease", "") or None,
            options=[(d.name, d.name) for d in disease_rules.CATALOG if d.avoidable],
            allow_blank=True,
            placeholder="(the Bloody Flux)",
            show_if=_activity_is(season_rules.CAMPAIGNING),
            hint="After a whole year with the army, a Disease Avoidance roll "
            "against it (Lords of Men p. 102; Art & Academe pp. 46-47).",
        ),
        DialogField(
            "months_lost",
            "Months lost (0-3)",
            "int",
            attr(existing, "months_lost", 0),
            show_if=_activity_is(
                season_rules.EXPOSURE,
                season_rules.CAMPAIGNING,
                season_rules.PRACTICE,
                season_rules.READ,
                season_rules.TAUGHT,
                season_rules.TRAINED,
                season_rules.VIS_STUDY,
                "undergo_initiation",
            ),
            hint="Each full month lost to distractions cuts the total by a third.",
        ),
        *_wound_fields(character, existing),
        DialogField(
            "in_lab",
            "In the laboratory",
            "check",
            attr(existing, "in_lab", True),
            show_if=_activity_is(
                season_rules.TAUGHT,
                season_rules.TRAINED,
                book_seasons.WRITE_SUMMA,
                book_seasons.COPY_BOOK,
                book_seasons.COPY_TEXTS,
                book_seasons.REWRITE_TEXTS,
            ),
            hint="Done in the teacher's or writer's laboratory: its Teaching "
            "Specialization (at most +3) or Texts Specialization helps (DE "
            "p. 291).",
        ),
        DialogField(
            "details",
            "Notes",
            "area",
            attr(existing, "details", ""),
            hint=EMPHASIS_HINT,
        ),
    ]


def _when_field(
    saga: Saga, existing: SeasonPlan | None, when: When | None
) -> DialogField:
    opened = _opened_for(saga, existing, when)
    options = [(when_value(w), when_value(w)) for w in seasons.planning_year(saga)]
    if when_value(opened) not in dict(options):
        options.insert(0, (when_value(opened), when_value(opened)))
    return DialogField(
        WHEN,
        "Season",
        "select",
        when_value(opened),
        options=options,
        hint="This season or one up to a year ahead, worked out from the seasons "
        "planned before it.",
    )


def _for_field(existing: SeasonPlan | None) -> DialogField:
    return DialogField(
        repeat.FOR,
        "For",
        "select",
        repeat.ONCE,
        options=repeat.FOR_OPTIONS,
        hint="Until it's done plans the seasons the work needs (reading a "
        "summa up to its Level, writing a summa, copying or translating), "
        "straight after this one, and works them out again as each is "
        "played. A number of seasons repeats the plan."
        + (" This season only keeps the seasons planned after it." if existing else ""),
    )


def season_plan_fields(
    saga: Saga,
    character: Character,
    existing: SeasonPlan | None,
    *,
    when: When | None = None,
) -> list[DialogField]:
    """The Plan Season form: the season, the activity, what its experience
    goes into, and notes. Each field shows only for the activities that
    use it."""
    return [
        _when_field(saga, existing, when),
        *study_fields(saga, character, existing),
        *_subject_fields(saga, character, existing),
        *_book_work_fields(saga, character, existing),
        *_new_lab_fields(character, existing),
        *_take_over_fields(saga, character, existing),
        *_student_and_research_fields(saga, character, existing),
        *_supplement_fields(saga, character, existing, _activity_is),
        *_correspondence_fields(saga, character, existing),
        *_closing_fields(character, existing),
        _for_field(existing),
    ]


def season_plan_title(
    saga: Saga, character: Character, when: When | None = None
) -> str:
    """ "Plan Tiberius's Season (Spring 1220)" (markup)."""
    season, year = when or (saga.current_season, saga.current_year)
    return f"Plan {escape(character.name)}'s Season ({season} {year})"


def season_plan_problem(
    saga: Saga,
    character: Character,
    values: dict[str, Any],
    existing: SeasonPlan | None = None,
    when: When | None = None,
) -> str | None:
    """Why the season the form describes can't be planned, or None."""
    plan = season_plan_from(saga, character, values, existing, when)
    there = seasons.plan_for(saga, character, plan.season, plan.year)
    if there is not None and there is not existing:
        return (
            f"{plan.season} {plan.year} is already planned "
            f"({seasons.plan_summary(saga, character, there)}): change that "
            "plan, or clear it first."
        )
    paired = pairs.pair_problem(saga, character, plan)
    if paired is not None:
        return paired
    held = book_holds.problem(saga, plan)
    if held is not None:
        return held
    with pairs.in_place(saga, character, plan):
        found = season_rules.problems(character, plan, saga)
    if not found and plan.activity == season_rules.OTHER and not plan.details:
        return "Say in Notes what the season is spent on."
    if (
        not found
        and values.get(repeat.FOR) == repeat.UNTIL_DONE
        and not repeat.can_run_until_done(plan.activity)
    ):
        return (
            "Only reading, writing a summa, copying or translating a book is "
            "planned until it's done: choose a number of seasons instead."
        )
    return found[0] if found else None


def season_plan_live(
    saga: Saga,
    character: Character,
    values: dict[str, Any],
    existing: SeasonPlan | None = None,
    when: When | None = None,
) -> str:
    """The line above Save: what the season will give, worked out as the
    form is filled in."""
    plan = season_plan_from(saga, character, values, existing, when)
    then, who = as_then(saga, character, plan.season, plan.year)
    with pairs.in_place(then, who, plan):
        text = seasons.live_text(then, who, plan)
    made = pairs.to_make(saga, character, plan)
    if made:
        text += f"\nAlso plans {escape(pairs.names(saga, made))}'s season."
    if values.get(repeat.FOR) == repeat.UNTIL_DONE:
        needed = repeat.seasons_needed(saga, character, plan)
        if needed:
            seasons_ = "season" if needed == 1 else "seasons"
            text += f"\nUntil it's done: {needed} {seasons_} as things stand."
    # The Church: an Ordination's examination and what each result does.
    if plan.activity == church_forms.ORDINATION:
        text += "\n" + church_forms.examination_text(saga, character, plan.title)
    return text


# -- a grog's Yearly Update ----------------------------------------------------


def grog_year_title(character: Character) -> str:
    return f"{escape(character.name)}'s Yearly Update"


def grog_year_fields(
    character: Character, existing: GrogYear | None
) -> list[DialogField]:
    """A grog's yearly update (Grogs Ch. 5): what the training,
    practice and exposure go into, and the year's story awards."""
    names = sorted({a.name for a in character.abilities})
    options = [(escape(n), n) for n in names]

    def ability(key: str, label: str, hint: str = "") -> DialogField:
        value = getattr(existing, key) if existing else ""
        pairs = options + (
            [(escape(value), value)] if value and value not in names else []
        )
        return DialogField(
            key,
            label,
            "select",
            value or None,
            options=pairs,
            allow_blank=True,
            hint=hint,
        )

    return [
        ability(
            "vocational",
            "Vocational training",
            "Usually Single Weapon, from the drill sergeant.",
        ),
        DialogField(
            "vocational_xp",
            "Vocational xp",
            "int",
            existing.vocational_xp if existing else 7,
            hint="7, or the teacher's Source Quality if known.",
        ),
        ability("practice", "Practice (4 xp)"),
        ability("exposure", "Exposure (2 xp)"),
        ability("exposure_2", "Exposure (2 xp), second"),
        DialogField(
            "story_awards",
            "Story awards this year",
            "int",
            existing.story_awards if existing else 0,
            hint="Each takes a season: exposure, vocational, practice, exposure.",
        ),
    ]


def grog_year_from(values: dict[str, Any]) -> GrogYear:
    return GrogYear(
        vocational=values.get("vocational") or "",
        vocational_xp=values.get("vocational_xp") or 0,
        practice=values.get("practice") or "",
        exposure=values.get("exposure") or "",
        exposure_2=values.get("exposure_2") or "",
        story_awards=values.get("story_awards") or 0,
    )


def grog_year_form(character: Character) -> Form:
    """Set up a grog's Yearly Update."""

    def apply(values: dict[str, Any]) -> None:
        character.grog_year = grog_year_from(values)

    return Form(
        grog_year_title(character),
        lambda: grog_year_fields(character, character.grog_year),
        apply,
        help_id="grog-year",
    )


# -- the steps: plan a season, clear it -----------------------------------------


def plan_season(
    saga: Saga,
    character: Character,
    *,
    when: When | None = None,
    copying: bool = False,
) -> Form:
    """Plan `character`'s season `when` (the current one by default), or
    change its plan; a grog's is the Yearly Update instead, unless
    `copying`: a grog's season of copying (DE p. 380), whose form offers
    only the activities a grog may plan."""
    if not season_rules.is_planned(character) and not copying:
        return grog_year_form(character)
    when = when or (saga.current_season, saga.current_year)
    existing = seasons.plan_for(saga, character, *when)

    def apply(values: dict[str, Any]) -> None:
        save_season(saga, character, values, existing, when)

    return Form(
        season_plan_title(saga, character, when),
        lambda: season_plan_fields(saga, character, existing, when=when),
        apply,
        validate=lambda values: season_plan_problem(
            saga, character, values, existing, when
        ),
        live=lambda values: season_plan_live(saga, character, values, existing, when),
        live_title=lambda values: season_plan_title(
            saga, character, when_of(saga, values, existing, when)
        ),
        help_id="plan-season",
    )


def copying_form(saga: Saga, character: Character | None) -> Command:
    """More's Plan Copying on a grog's This Season: a season's copying,
    planned like anyone's (DE p. 380); it takes a season of the yearly
    update."""
    if character is None:
        return Refuse("Plan Copying", "Choose a character first.")
    return plan_season(saga, character, copying=True)


def clear_copying_form(saga: Saga, character: Character | None) -> Command:
    if character is None:
        return Refuse("Clear Copying", "Choose a character first.")
    return clear_season(saga, character)


def clear_season(
    saga: Saga, character: Character, when: When | None = None
) -> Confirm | Form | Refuse:
    """Drop `character`'s plan for season `when` (the current one by
    default), after confirming; a plan with seasons planned after it to
    continue its work offers to clear those too."""
    season, year = when or (saga.current_season, saga.current_year)
    plan = seasons.plan_for(saga, character, season, year)
    if plan is None:
        return Refuse(
            "Clear the Season",
            f"Nothing is planned for {escape(character.name)} in {season} {year}.",
        )
    question = (
        f"Clear {escape(character.name)}'s plan for {season} {year} "
        f"({escape(seasons.plan_summary(saga, character, plan))})?"
    )
    later = repeat.later_seasons(saga, plan)
    paired = pairs.linked(saga, plan)
    if paired:
        question = question[:-1] + (
            f" {escape(pairs.names(saga, paired))}'s plan for {season} {year} "
            "is cleared with it."
        )

    def clear(chosen: list[SeasonPlan]) -> bool:
        pairs.clear_with(saga, [p for c in chosen for p in (c, *pairs.linked(saga, c))])
        return True

    if not later:
        return Confirm(question, lambda: clear([plan]), yes_label="Clear")

    def apply(values: dict[str, Any]) -> bool:
        return clear([plan, *(later if values.get("rest") else ())])

    last = later[-1]
    return Form(
        "Clear the Season",
        lambda: [
            DialogField("_question", "", "info", question),
            DialogField(
                "rest",
                f"Clear the later seasons of it too (to {last.season} {last.year})",
                "check",
                True,
                hint="Untick to keep the seasons planned after this one.",
            ),
        ],
        apply,
        save_label="Clear",
    )


def ahead_season_ops(saga: Saga, character: Character) -> SectionOps:
    """The character sheet's Seasons Ahead: Add plans the first free one,
    Edit plans (or changes) the season chosen, Delete clears it."""
    ahead = seasons.seasons_ahead(saga)

    def add() -> Command:
        free = [w for w in ahead if seasons.plan_for(saga, character, *w) is None]
        if not free:
            return Refuse(
                "Plan a Season Ahead",
                f"Every season ahead is planned for {escape(character.name)}: "
                "choose one to change it.",
            )
        return plan_season(saga, character, when=free[0])

    return SectionOps(
        add=add,
        edit=lambda index: plan_season(saga, character, when=ahead[index]),
        remove=lambda index: clear_season(saga, character, ahead[index]),
        rows=lambda: [text for _, text in seasons.ahead_rows(saga, character)],
    )


#: The desktop's names for a This Season section's three buttons.
PLAN_NOUNS = ("Plan", "Edit", "Clear")
GROG_NOUNS = ("Yearly Update", "Edit", "Clear")


def season_nouns(character: Character) -> tuple[str, str, str]:
    """What a This Season section's Add, Edit and Delete are called:
    Plan, Edit and Clear, or a grog's Yearly Update."""
    return PLAN_NOUNS if season_rules.is_planned(character) else GROG_NOUNS


def character_season_ops(saga: Saga, character: Character) -> SectionOps:
    """The character sheet's This Season: Plan while nothing is planned,
    then Edit and Clear for the plan (its one row). A grog's Plan is the
    Yearly Update, with nothing to clear."""
    if not season_rules.is_planned(character):
        return SectionOps(add=lambda: grog_year_form(character))

    def rows() -> list[str]:
        plan = seasons.plan_for(saga, character)
        return [] if plan is None else [seasons.plan_summary(saga, character, plan)]

    planned = seasons.plan_for(saga, character) is not None
    return SectionOps(
        add=None if planned else lambda: plan_season(saga, character),
        edit=lambda _index: plan_season(saga, character),
        remove=lambda _index: clear_season(saga, character),
        rows=rows,
    )


#: The desktop's names for a covenant Seasons list's buttons (it has no Add).
COVENANT_NOUNS = ("Add", "Plan", "Clear")


def covenant_season_ops(saga: Saga, covenant: Covenant, kind: str) -> SectionOps:
    """A covenant Seasons list of `kind` (seasons.SEASON_KINDS): Plan and
    Clear for the person chosen. Grogs are updated yearly, so their list
    has no Clear."""
    people = seasons.covenant_people(saga, covenant, kind)

    def plan(index: int) -> Command:
        return plan_season(saga, people[index])

    def clear(index: int) -> Command:
        return clear_season(saga, people[index])

    return SectionOps(
        edit=plan,
        remove=None if kind == "grog" else clear,
        rows=lambda: [c.name or "(unnamed)" for c in people],
    )
