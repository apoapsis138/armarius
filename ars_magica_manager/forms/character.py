"""A character's Description forms, independent of how they are drawn: the
fields each asks for (form_spec.DialogField lists) and what saving one
does to the character.

The desktop draws a form from its fields and hands the result to its
`apply`.
A commands.Form bundles the two as the step a sheet's Edit button runs.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import Any

from .. import (
    catalog,
    creation,
    faith,
    health_edits,
    seasons,
    sourcebooks,
    storage,
    table_rolls,
    warping_response,
)
from .. import players as pl
from .. import possessions as pos
from .. import sheet_text as st
from ..arts import ART_ABBREVIATIONS, ARTS, FORMS, TECHNIQUES, Art
from ..commands import (
    Choice,
    Choose,
    Form,
    PickerKind,
    SectionOps,
    Then,
    delete,
    names,
    notes,
)
from ..form_spec import (
    EMPHASIS_HINT,
    DialogField,
    covenant_options,
    pairs,
    year_born_field,
)
from ..markup import a_or_an, add_title, escape, problem
from ..models import (
    COMPANION_TYPES,
    FATIGUE_LEVELS,
    FULL,
    REALMS,
    Aging,
    ArtScore,
    Background,
    Breakthrough,
    Character,
    Characteristics,
    Description,
    HermeticBackground,
    Player,
    Possession,
    PossessionKind,
    Saga,
    VirtueFlawInstance,
    Wounds,
    assign_laboratory,
    known_fields,
)
from ..models.character import MERCURIAN_MAGIC
from ..models.definitions import CHARACTERISTIC_SHORT, ROLL_CHARACTERISTICS
from ..models.religion import RELIGIONS, religion_from_text
from ..rules import aging as aging_rules
from ..rules import (
    body,
    certamen_styles,
    complexion,
    confidence,
    creation_characteristics,
    disease,
    experiment,
    integrations,
    medicine,
    options,
    realm_warping,
    realms,
    research,
    scores,
    sigils,
    tmre_alchemy,
)
from ..rules import warping as warping_rules
from ..rules import xp as xp_rules
from ..rules.activities import FLUCTUATING_FORTUNE
from ..rules.derived import OFFICE_RESISTANCE
from . import possession as possession_forms

HANDEDNESS_OPTIONS: list[tuple[str, str]] = [
    ("Right", "right"),
    ("Left", "left"),
    ("Ambidextrous", "ambidextrous"),
]

#: Biographical Detail's free-text Background fields, as (label, attribute),
#: before and after Year Born.
_BIOGRAPHY_TEXT_FIELDS: list[tuple[str, str]] = [
    ("Player", "player"),
    ("Birth Name", "birth_name"),
]
_BIOGRAPHY_TEXT_FIELDS_AFTER_YEAR: list[tuple[str, str]] = [
    ("Race/Nationality", "race_nationality"),
    ("Place of Origin", "place_of_origin"),
]


def played_by_field(
    background: Background, players: Sequence[Player], may_assign: bool
) -> list[DialogField]:
    """Who plays the character, from the saga's players: one, several
    (troupe-style) or everyone in the troupe. Only when the saga has
    players, and only the storyguide may change it."""
    if not players:
        return []
    keeper = next((p for p in players if p.id == background.steward_id), None)
    if not may_assign:
        shown = [
            DialogField(
                "_played_by", "Played by", "info", pl.played_by(background, players)
            )
        ]
        if keeper is not None and not background.player_ids:
            shown.append(DialogField("_steward", "Steward", "info", keeper.name))
        return shown
    roster = [p for p in players if p.role == pl.PLAYER]

    def one_by_one(values: dict[str, Any]) -> bool:
        return not values.get("everyone_plays")

    def no_one_named(values: dict[str, Any]) -> bool:
        return values.get("everyone_plays") or not any(
            values.get(f"{PLAYS}{p.id}") for p in roster
        )

    return [
        DialogField(
            "everyone_plays",
            "Played by the whole troupe",
            "check",
            background.everyone_plays,
            hint="A shared grog, say: every player may change it.",
        ),
        *(
            DialogField(
                f"{PLAYS}{p.id}",
                f"Played by {escape(p.name)}",
                "check",
                p.id in background.player_ids,
                show_if=one_by_one,
            )
            for p in roster
        ),
        DialogField(
            "steward_id",
            "Steward",
            "select",
            background.steward_id if not background.player_ids else "",
            options=[("(none)", "")] + [(escape(p.name), p.id) for p in players],
            show_if=no_one_named,
            hint="Keeps the character between Sessions and plans its seasons.",
        ),
    ]


#: The key of a "Played by <player>" tick, before the player's id.
PLAYS = "plays_"


def biographical_fields(
    background: Background,
    description: Description,
    players: Sequence[Player] = (),
    *,
    may_assign: bool = True,
    academe: bool = False,
) -> list[DialogField]:
    """The Background fields not in the top panel, then every Description
    field; with Art & Academe's medicine (or one already recorded), the
    complexion."""
    d = description
    return [
        *(
            DialogField(attribute, label, "text", getattr(background, attribute))
            for label, attribute in _BIOGRAPHY_TEXT_FIELDS
        ),
        *played_by_field(background, players, may_assign),
        year_born_field(background.year_born),
        *(
            DialogField(attribute, label, "text", getattr(background, attribute))
            for label, attribute in _BIOGRAPHY_TEXT_FIELDS_AFTER_YEAR
        ),
        religion_field(background.religion),
        DialogField(
            "title_profession", "Title/Profession", "text", background.title_profession
        ),
        DialogField("height", "Height", "optfloat", d.height),
        DialogField("weight", "Weight", "optfloat", d.weight),
        DialogField("hair", "Hair", "text", d.hair),
        DialogField("eyes", "Eyes", "text", d.eyes),
        DialogField(
            "handedness",
            "Handedness",
            "select",
            d.handedness,
            options=HANDEDNESS_OPTIONS,
        ),
        DialogField(
            "physical_description",
            "Physical Description",
            "text",
            d.physical_description,
        ),
        DialogField("biography", "Biography", "area", d.biography, hint=EMPHASIS_HINT),
        *(complexion_fields(d) if academe or d.complexion else []),
    ]


def religion_field(religion: str) -> DialogField:
    """Religion, from the list; blank counts as Christian."""
    return DialogField(
        "religion",
        "Religion",
        "select",
        religion or None,
        options=[(name, name) for name in RELIGIONS],
        allow_blank=True,
        placeholder="(not set: counts as Christian)",
        hint="Their faith decides what the Religion chapter offers them.",
    )


def complexion_fields(description: Description) -> list[DialogField]:
    """Art & Academe's complexion: the blend, and a touch of a third."""
    return [
        DialogField(
            "complexion",
            "Complexion",
            "select",
            description.complexion or None,
            options=complexion.options(),
            allow_blank=True,
            placeholder="(not recorded)",
            hint="The principal humour first; sanguine never mixes with "
            "choleric, nor melancholic with phlegmatic (A&A p. 40).",
        ),
        DialogField(
            "complexion_minor",
            "A touch of",
            "select",
            description.complexion_minor or None,
            options=[(name.title(), name) for name in complexion.NAMES],
            allow_blank=True,
            placeholder="(nothing more)",
            show_if=lambda v: "-" in str(v.get("complexion") or ""),
        ),
    ]


def biographical_problem(values: dict[str, Any]) -> str | None:
    """Why the Biographical Detail can't be saved as typed, or None."""
    return complexion.problem(
        str(values.get("complexion") or ""), str(values.get("complexion_minor") or "")
    )


def apply_biographical(character: Character, result: dict[str, Any]) -> None:
    for attribute in known_fields(Background, result):
        setattr(character.background, attribute, result[attribute])
    ticks = {k.removeprefix(PLAYS): v for k, v in result.items() if k.startswith(PLAYS)}
    if ticks or "everyone_plays" in result:
        character.background.everyone_plays = bool(result.get("everyone_plays"))
        # Players not offered (a storyguide) keep their place.
        kept = [i for i in character.background.player_ids if i not in ticks]
        character.background.player_ids = kept + [i for i, on in ticks.items() if on]
    if character.background.player_ids:
        # A character with named Players has no Steward.
        character.background.steward_id = ""
    elif "steward_id" in result:
        character.background.steward_id = str(result["steward_id"] or "")
    if "religion" in result:
        character.background.religion = religion_from_text(
            str(result["religion"] or "")
        )
    old = character.description
    found = known_fields(Description, result)
    for key in ("complexion", "complexion_minor"):
        found[key] = str(found.get(key) or "") if key in found else getattr(old, key)
    if not complexion.parts(found["complexion"])[1:]:
        found["complexion_minor"] = ""
    character.description = Description(**found)


def aging_fields(
    aging: Aging, saga: Saga | None = None, character: Character | None = None
) -> list[DialogField]:
    """The Aging & Warping form; with Art & Academe in play, a physician's
    regimen too, and for a magus with Miraculous Abilities the choice of the
    Divine Ascent in place of Twilight."""
    return [
        DialogField("decrepitude", "Decrepitude", "int", aging.decrepitude),
        DialogField("effects", "Effects of Aging", "text", aging.effects),
        *_aging_record_fields(aging),
        DialogField(
            "twilight_scars",
            "Twilight Scars",
            "area",
            aging.twilight_scars,
            hint="One a line; Resolve Twilight adds each Twilight's.",
        ),
        DialogField("warping_score", "Warping Score", "int", aging.warping_score),
        DialogField("warping_points", "Warping Points", "int", aging.warping_points),
        DialogField(
            "aura_time",
            "Time in their home aura",
            "select",
            aging.aura_time or warping_rules.ALWAYS,
            options=[(label, key) for key, label in warping_rules.AURA_TIMES.items()],
            hint="Sets the yearly Warping from a strong aura (DE p. 390).",
        ),
        DialogField(
            "gain_warping",
            "Gain Warping Points now",
            "int",
            0,
            hint="From one event (a powerful effect, a botch...): 2 or more "
            "take a magus to the edge of Wizard's Twilight, to resist or "
            "enter once saved.",
        ),
        DialogField(
            "warping_cause",
            "What gave them",
            "select",
            ONE_EVENT,
            options=WARPING_CAUSES,
            show_if=lambda v: (v.get("gain_warping") or 0) > 0,
            hint="Points from transits or taken leaving Faerie come apart, "
            "and bring no Twilight (RoP: Faerie p. 30; TME p. 114).",
        ),
        DialogField(
            "warping_realm",
            "Its realm",
            "select",
            "Magic",
            options=pairs(REALMS),
            show_if=lambda v: (v.get("gain_warping") or 0) > 0 and _one_event(v),
            hint="For Susceptibility to Warping (+1 a realm a year's Warping came from,"
            " DE p. 146) and the main source its effects show (DE p. 391).",
        ),
        DialogField(
            "faerie_days",
            "Days spent in Faerie",
            "int",
            0,
            show_if=lambda v: (
                (v.get("gain_warping") or 0) > 0
                and v.get("warping_cause") == LEAVING_FAERIE
            ),
        ),
        DialogField(
            "fable_score",
            "Final fable score",
            "int",
            0,
            show_if=lambda v: (
                (v.get("gain_warping") or 0) > 0
                and v.get("warping_cause") == LEAVING_FAERIE
            ),
            hint="Each point taken lowers it by 1, and with it how long each "
            "day there lasted (RoP: Faerie p. 30).",
        ),
        DialogField(
            "warping_aura",
            "Aura where it happened",
            "optint",
            None,
            show_if=lambda v: (v.get("gain_warping") or 0) >= 2 and _one_event(v),
            hint="Blank: the aura where they live (DE p. 228).",
        ),
        *_ascent_fields(aging, saga, character),
        *_regimen_fields(aging, saga),
    ]


def _aging_record_fields(aging: Aging) -> list[DialogField]:
    """What aging rolls and a Longevity Ritual record, to correct by hand."""
    return [
        DialogField(
            "aging_points",
            "Aging Points",
            "grid",
            {
                key.lower(): aging.aging_points.get(key.lower(), 0)
                for key in ROLL_CHARACTERISTICS
            },
            options=[
                (CHARACTERISTIC_SHORT[key], key.lower()) for key in ROLL_CHARACTERISTICS
            ],
        ),
        DialogField(
            "apparent_age",
            "Apparent age",
            "optint",
            aging.apparent_age,
            hint="Blank: their actual age.",
        ),
        DialogField(
            "longevity_modifier",
            "Longevity Ritual bonus",
            "int",
            aging.longevity_modifier,
            hint="0: no ritual.",
        ),
        DialogField(
            "longevity_year",
            "Ritual made in",
            "optint",
            aging.longevity_year,
            hint="Blank: not recorded.",
        ),
        DialogField("longevity_by", "Ritual made by", "text", aging.longevity_by),
    ]


def _ascent_fields(
    aging: Aging, saga: Saga | None, character: Character | None
) -> list[DialogField]:
    if (
        saga is None
        or character is None
        or not realm_warping.may_seek_ascent(character)
        or not options.is_on(saga, options.DIVINE_ASCENT, character)
    ):
        return []
    return [
        DialogField(
            "seeks_ascent",
            "Seeks Divine Ascent, not Twilight"
            if character.type == "magus"
            else "Seeks Divine Ascent",
            "check",
            aging.seeks_ascent,
            hint="A character with Hermetic Arts or hedge magic and Miraculous Abilities has one form of Warping "
            "for life, chosen by the troupe (RoP: The Divine p. 63).",
        )
    ]


#: What gave Warping Points, on the Aging & Warping form.
ONE_EVENT, LEAVING_FAERIE, TRANSITS = "event", "faerie", "transits"
WARPING_CAUSES: list[tuple[str, str]] = [
    ("One event (a powerful effect, a botch...)", ONE_EVENT),
    ("Taken leaving Faerie", LEAVING_FAERIE),
    ("Instant transport, a point a transit", TRANSITS),
]


def _one_event(values: dict[str, Any]) -> bool:
    return (values.get("warping_cause") or ONE_EVENT) == ONE_EVENT


def _regimen_fields(aging: Aging, saga: Saga | None) -> list[DialogField]:
    if saga is None or not medicine.on(saga):
        return []
    physicians = [c for c in saga.characters if medicine.medicine(c) > 0]
    if not physicians and not aging.regimen:
        return []
    return [
        DialogField(
            "regimen",
            "Regimen",
            "select",
            str(aging.regimen),
            options=[
                ("None", "0"),
                ("+1 (Medicine 1; up to Medicine x 5 clients)", "1"),
                ("+2 (Medicine 4; up to Medicine clients)", "2"),
                ("+3 (Medicine 7; a single client)", "3"),
            ],
            hint="A physician's diet and bloodletting: its bonus to Living "
            "Conditions for aging, once lived under for a year.",
        ),
        DialogField(
            "regimen_by",
            "Its physician",
            "select",
            aging.regimen_by or None,
            options=[(escape(c.name), c.id) for c in physicians],
            allow_blank=True,
        ),
        DialogField("regimen_since", "Begun in (year)", "optint", aging.regimen_since),
    ]


#: The Aging & Warping section's help, which the Twilight question opens.
AGING_HELP_ID = "section-aging"


def _sets_off(saga: Saga, character: Character, values: dict[str, Any]) -> str | None:
    """The realm whose answer the Warping typed on the Aging & Warping
    form sets off (seasons.sets_off), with Seeks Divine Ascent as the
    form has it, so ticking it in the same save counts."""
    gained = values.get("gain_warping") or 0
    at_once = (values.get("warping_cause") or ONE_EVENT) == ONE_EVENT
    seeks = bool(values.get("seeks_ascent", character.aging.seeks_ascent))
    saved = replace(character, aging=replace(character.aging, seeks_ascent=seeks))
    return seasons.sets_off(saved, gained, saga=saga, at_once=at_once)


def drop_old_ritual(character: Character, result: dict[str, Any]) -> None:
    """A Longevity Ritual removed by hand, or typed where there was none,
    takes the old one's effects and Lesser Elixir with it."""
    aging = character.aging
    typed = result.get("longevity_modifier", aging.longevity_modifier)
    if bool(typed) == bool(aging.longevity_modifier):
        return
    if not typed:
        result.update(longevity_year=None, longevity_by="")
    aging.longevity_effects = []
    tmre_alchemy.end_elixir(character)


def apply_aging(
    saga: Saga,
    character: Character,
    result: dict[str, Any],
    rng: random.Random,
) -> list[str] | Then:
    """Save the Aging & Warping form; the notes Warping gained now gives.
    Points that risk Wizard's Twilight (or Vituperation) are added, then
    the player is asked next whether to resist it or enter it willingly
    (warping_response, DE p. 228; RoP: The Infernal p. 95), the notes kept
    with the question; any other answer is rolled at once, from `rng`. At a Session, one who may not roll that
    question for the character changes nothing, so no Warping is kept
    without its roll."""
    if _sets_off(saga, character, result) in realm_warping.CHOSEN and (
        problem := warping_response.why_not_ask(saga, character.id)
    ):
        return notes(problem)
    result = dict(result)
    gained = result.pop("gain_warping", 0) or 0
    aura = result.pop("warping_aura", None)
    realm = result.pop("warping_realm", None) or "Magic"
    cause = result.pop("warping_cause", None) or ONE_EVENT
    days = result.pop("faerie_days", 0) or 0
    fable = result.pop("fable_score", 0) or 0
    if "regimen" in result:
        result["regimen"] = int(result["regimen"] or 0)
        result["regimen_by"] = result.get("regimen_by") or ""
    aging = character.aging
    decrepitude = result.pop("decrepitude", aging.decrepitude)
    typed_decrepitude = decrepitude != aging.decrepitude
    if "aging_points" in result:
        aging_rules.set_aging_points(aging, result.pop("aging_points"))
    # The score the points already give keeps every one of them.
    if typed_decrepitude and decrepitude != aging.decrepitude:
        aging_rules.set_decrepitude(aging, decrepitude)
    drop_old_ritual(character, result)
    score = result.pop("warping_score", aging.warping_score)
    points = result.pop("warping_points", aging.warping_points)
    warping_rules.set_total(character, warping_rules.points_for(score) + points)
    # Only the fields on the form: the rest stays.
    for key, value in result.items():
        setattr(aging, key, value)
    if gained <= 0:
        return []
    lines: list[str] = []
    if cause == LEAVING_FAERIE:
        realm = "Faerie"
        lines.append(realm_warping.leaving_note(days, fable, gained))
    elif cause == TRANSITS:
        realm = "Magic"
        lines.append(realm_warping.transits_note(gained))
        after = warping_rules.score_for(warping_rules.total_points(character) + gained)
        lines += realm_warping.travel_effects(
            saga, character.aging.warping_score, after
        )
    warped = seasons.add_warping(
        saga, character, gained, realm=realm, at_once=cause == ONE_EVENT, lines=lines
    )
    if aura is None:
        aura, _ = realms.home_aura(saga, character)
    told = [escape(line) for line in warped.lines]
    follow = warping_response.respond_or_ask(
        saga, character, warped, rng, aura=aura, told=told, help_id=AGING_HELP_ID
    )
    if isinstance(follow, Form):
        return Then(follow, told=tuple(told))
    return [*warped.lines, *follow]


def _negative_problem(values: dict[str, Any]) -> str | None:
    if any(n < 0 for n in (values.get("aging_points") or {}).values()):
        return "Aging Points can't be below 0."
    if (values.get("longevity_modifier") or 0) < 0:
        return "A Longevity Ritual's bonus can't be below 0."
    if (values.get("apparent_age") or 0) < 0:
        return "Apparent age can't be below 0."
    return None


def aging_problem(values: dict[str, Any]) -> str | None:
    """Why the Aging & Warping form can't save as typed: a figure below 0,
    or Warping Points past the next Score. The storyguide sees why rather
    than the app quietly changing what was typed."""
    return (
        _negative_problem(values)
        or aging_rules.decrepitude_problem(values.get("decrepitude") or 0)
    ) or warping_rules.typed_problem(
        values.get("warping_score") or 0, values.get("warping_points") or 0
    )


def aging_form(saga: Saga, character: Character) -> Form:
    """The Aging & Warping form, on the one wrapper away from any scene:
    Warping gained now rolls a tradition's answer for them or with the dice
    entered, the Dice choice shown only while the gain sets one off.
    Wizard's Twilight is asked next instead (apply_aging), the question
    with dice of its own: at a Session, a Table roll the host draws. The
    character must be kept in the saga, as the wrapper looks them up
    there."""

    def build(on: Saga, found: Character, source: random.Random) -> Form:
        return Form(
            "Edit Aging & Warping",
            lambda: aging_fields(found.aging, on, found),
            lambda result: apply_aging(on, found, result, source),
            validate=aging_problem,
        )

    def rolls(values: dict[str, Any]) -> bool:
        answer = _sets_off(saga, character, values)
        return answer is not None and answer not in realm_warping.CHOSEN

    return table_rolls.away_for(saga, character, None, build, dice_if=rolls)


def wounds_fields(
    wounds: Wounds,
    *,
    soak: bool = True,
    academe: bool = False,
    cause: bool = False,
) -> list[DialogField]:
    """Wound counts and Dead; a character's Soak and cause of death too (a
    Familiar's Soak lives with its Characteristics instead); with Art &
    Academe's medicine, the Recovery Modifiers of where the patient heals
    and a disease cured by other means."""
    fields = (
        [
            DialogField(
                "soak",
                "Soak adjustment",
                "int",
                wounds.soak,
                hint="Added to the Soak worked out from Stamina, armour and Virtues.",
            )
        ]
        if soak
        else []
    )
    return fields + [
        DialogField("light", "Light Wounds (-1 each)", "int", wounds.light),
        DialogField("medium", "Medium Wounds (-3 each)", "int", wounds.medium),
        DialogField("heavy", "Heavy Wounds (-5 each)", "int", wounds.heavy),
        DialogField(
            "incapacitating",
            "Incapacitating Wounds",
            "int",
            body.incapacitating_count(wounds),
        ),
        DialogField("dead", "Dead", "check", wounds.dead),
        *([death_cause_field(wounds)] if cause else []),
        *(academe_fields(wounds) if academe else []),
    ]


def death_cause_field(wounds: Wounds) -> DialogField:
    return DialogField(
        "death_cause",
        "Cause of death",
        "text",
        wounds.death_cause,
        hint="Written in the Diary with the date; unticking Dead takes the entry out.",
        show_if=lambda v: bool(v.get("dead")),
    )


def academe_fields(wounds: Wounds) -> list[DialogField]:
    return [
        *(
            DialogField(
                f"condition_{key}",
                f"{label} ({amount:+d})",
                "check",
                key in wounds.conditions,
            )
            for key, (label, amount) in disease.CONDITIONS.items()
        ),
        *(
            DialogField(
                f"cured_{index}",
                f"{escape(d.name)} cured",
                "check",
                False,
                hint="By magic, a saint or a surgeon: it goes.",
            )
            for index, d in enumerate(wounds.diseases)
        ),
    ]


def apply_wounds(wounds: Wounds, result: dict[str, Any]) -> Wounds:
    """Wounds as the Edit Wounds form leaves them."""
    found = dict(result)
    conditions = [
        key for key in disease.CONDITIONS if found.pop(f"condition_{key}", False)
    ]
    cured = {i for i in range(len(wounds.diseases)) if found.pop(f"cured_{i}", False)}
    updated = body.with_counts(wounds, **found)
    if any(f"condition_{key}" in result for key in disease.CONDITIONS):
        updated.conditions = conditions
        updated.diseases = [d for i, d in enumerate(wounds.diseases) if i not in cured]
    return updated


def fatigue_fields(level: str) -> list[DialogField]:
    return [
        DialogField(
            "level",
            "Level",
            "select",
            level,
            options=[(level.title(), level) for level in FATIGUE_LEVELS],
        )
    ]


def is_mercurian(character: Character) -> bool:
    return any(vf.vf_id == MERCURIAN_MAGIC for vf in character.virtues_flaws)


def hermetic_fields(
    hermetic: HermeticBackground,
    *,
    mercurian: bool = False,
) -> list[DialogField]:
    """The Hermetic Background form; `mercurian` adds whether a Mercurian
    magus has learned Road Magic. Who holds their sigil is set in their
    Tribunal section (forms/proxy.py)."""
    h = hermetic
    return [
        DialogField(
            "house",
            "House",
            "select",
            h.house,
            options=[(house.name, house.id) for house in catalog.load_house_catalog()],
            allow_blank=True,
            placeholder="(none selected)",
        ),
        DialogField("domus_magna", "Domus Magna", "text", h.domus_magna),
        DialogField("primus", "Primus", "text", h.primus),
        DialogField("parens", "Parens", "text", h.parens),
        DialogField(
            "covenant_of_apprenticeship",
            "Covenant of Apprenticeship",
            "text",
            h.covenant_of_apprenticeship,
        ),
        DialogField(
            "age_of_apprenticeship",
            "Age of Apprenticeship",
            "optint",
            h.age_of_apprenticeship,
        ),
        DialogField("wizards_sigil", "Wizard's Sigil", "area", h.wizards_sigil),
        DialogField(
            "holds_own_sigil",
            "Holds own voting sigil",
            "check",
            h.holds_own_sigil,
            show_if=lambda values: values.get("house") == sigils.TREMERE,
            hint="House Tremere: a parens holds their filius's sigil until the filius "
            "beats them in certamen or the parens dies (DE p. 16).",
        ),
        DialogField(
            "sigil_challenged",
            "Has challenged for their sigil",
            "check",
            h.sigil_challenged,
            show_if=lambda values: (
                values.get("house") == sigils.TREMERE
                and not values.get("holds_own_sigil")
            ),
            hint="They may challenge their parens once when they choose, then at each "
            "House Decennial (HoH: TL p. 123).",
        ),
        DialogField(
            "held_sigils",
            "Sigils held",
            "area",
            "\n".join(h.held_sigils),
            hint="The sigils of magi not in the saga that they hold, one owner's "
            "name a line; each is a seat with theirs.",
        ),
        DialogField(
            "certamen_school",
            "School of certamen",
            "select",
            h.certamen_school,
            options=[("(none recorded)", "")]
            + [(f"{s.name} ({s.school})", s.id) for s in certamen_styles.SCHOOLS],
            hint="The style they trained in, or joined by a season's study with a "
            "member (HoH: TL p. 135).",
        ),
        *(
            [
                DialogField(
                    "road_magic",
                    "Has learned Road Magic",
                    "check",
                    h.road_magic,
                    hint="Mercurian Magic: Road and Road Network after a season's "
                    "teaching; a starting magus may have them from their parens "
                    "(TMRE p. 116).",
                )
            ]
            if mercurian
            else []
        ),
        DialogField(
            "renounced_year",
            "Renounced (year)",
            "optint",
            h.renounced_year,
            hint="Cast out by a Wizard's March: closing the meeting that Marched them "
            "sets it (DE p. 18).",
        ),
        DialogField(
            "renounced_by",
            "Renounced by",
            "text",
            h.renounced_by,
            show_if=lambda values: values.get("renounced_year") is not None,
        ),
    ]


def description_edits(
    saga: Saga, character: Character, *, may_assign: bool = True
) -> dict[str, Form]:
    """The Description chapter's Edit buttons, by the section they edit."""
    c = character

    def set_wounds(result: dict[str, Any]) -> None:
        found = dict(result)
        cause = str(found.pop("death_cause", "") or "").strip()
        was = (c.wounds.dead, c.wounds.death_cause)
        dead = bool(found.get("dead", False))
        if dead and was != (True, cause):
            body.mark_dead(c, cause, saga.current_year, saga.current_season)
        elif was[0] and not dead:
            body.unmark_dead(c)
        c.wounds = apply_wounds(c.wounds, found)

    def set_fatigue(result: dict[str, Any]) -> list[str] | None:
        return health_edits.fatigue_to(c, result["level"])

    def set_hermetic(result: dict[str, Any]) -> None:
        held = str(result.get("held_sigils") or "").splitlines()
        result = result | {
            "held_sigils": [name.strip() for name in held if name.strip()],
        }
        # The proxy and standing leanings are the Tribunal section's.
        c.hermetic = replace(c.hermetic, **result)

    edits = {
        "Biographical Detail": Form(
            "Edit Biographical Detail",
            lambda: biographical_fields(
                c.background,
                c.description,
                saga.players,
                may_assign=may_assign,
                academe=disease.on(saga),
            ),
            lambda result: apply_biographical(c, result),
            validate=biographical_problem,
        ),
        "Wounds": Form(
            "Edit Wounds",
            lambda: wounds_fields(
                c.wounds,
                academe=disease.on(saga) or bool(c.wounds.diseases),
                cause=True,
            ),
            set_wounds,
        ),
        "Fatigue": Form(
            "Edit Fatigue Level",
            lambda: fatigue_fields(c.fatigue_level),
            set_fatigue,
        ),
        "Aging": aging_form(saga, c),
    }
    if c.type == "magus":
        edits["Hermetic Background"] = Form(
            "Edit Hermetic Background",
            lambda: hermetic_fields(c.hermetic, mercurian=is_mercurian(c)),
            set_hermetic,
        )
    return edits


# -- the header: Character Info and Characteristics --

#: The eight Characteristics as (label, attribute), in the book's order.
CHARACTERISTIC_FIELDS: list[tuple[str, str]] = [
    ("Intelligence (Int)", "intelligence"),
    ("Perception (Per)", "perception"),
    ("Presence (Pre)", "presence"),
    ("Communication (Com)", "communication"),
    ("Strength (Str)", "strength"),
    ("Stamina (Sta)", "stamina"),
    ("Dexterity (Dex)", "dexterity"),
    ("Quickness (Qik)", "quickness"),
]

#: The types a companion may be changed between, as select options.
COMPANION_TYPE_OPTIONS: list[tuple[str, str]] = [
    ("Companion", "companion"),
    ("Mythic Companion", "mythic companion"),
]

#: Every kind of character, as select options: a character In Creation
#: may still be changed to any of them.
CHARACTER_TYPE_OPTIONS: list[tuple[str, str]] = [
    ("Magus", "magus"),
    *COMPANION_TYPE_OPTIONS,
    ("Grog", "grog"),
]


def characteristics_fields(characteristics: Characteristics) -> list[DialogField]:
    return [
        DialogField(attribute, label, "int", getattr(characteristics, attribute))
        for label, attribute in CHARACTERISTIC_FIELDS
    ]


def characteristics_from(values: dict[str, Any]) -> Characteristics:
    return Characteristics(
        **{attribute: values[attribute] for _, attribute in CHARACTERISTIC_FIELDS}
    )


def characteristics_live(
    saga: Saga, character: Character
) -> Callable[[dict[str, Any]], str] | None:
    """While the character is In Creation, the points spent and left as
    each score is typed; otherwise no live line."""
    if not character.in_creation:
        return None
    return lambda values: creation_characteristics.points_text(saga, character, values)


def characteristic_points(
    saga: Saga, character: Character, name: str, score: int
) -> str | None:
    """The Characteristics form's live points line (characteristics_live)
    with `name` at `score`, the score being typed in its card before it is
    saved: None unless the character is In Creation."""
    live = characteristics_live(saga, character)
    if live is None:
        return None
    values = {
        attribute: getattr(character.characteristics, attribute)
        for _, attribute in CHARACTERISTIC_FIELDS
    }
    return live(values | {name: score})


def characteristics_form(saga: Saga, character: Character) -> Form:
    def apply(values: dict[str, Any]) -> None:
        character.characteristics = characteristics_from(values)

    return Form(
        "Edit Characteristics",
        lambda: characteristics_fields(character.characteristics),
        apply,
        live=characteristics_live(saga, character),
    )


def character_info_fields(saga: Saga, character: Character) -> list[DialogField]:
    """The top panel's Edit form: name, the type (any while In Creation,
    else a companion's, Companion or Mythic Companion), covenant, a
    magus's laboratory, and the Background figures shown there."""
    b = character.background
    fields = [
        DialogField("name", "Name", "text", character.name, required=True),
    ]
    if character.detail != FULL:
        # A Line or Sketch character has no Biography: this says who they are.
        fields.append(
            DialogField(
                "summary",
                "In the Saga",
                "area",
                character.summary,
                placeholder="Who they are and what they want, in a sentence or two",
            )
        )
    if (
        character.in_creation
        and character.type in dict(CHARACTER_TYPE_OPTIONS).values()
    ):
        fields.append(
            DialogField(
                "type",
                "Type",
                "select",
                character.type,
                options=CHARACTER_TYPE_OPTIONS,
                hint="While In Creation. The worksheet's steps follow the "
                "type; what earlier steps recorded is kept but no longer "
                "counts.",
            )
        )
    elif character.type in COMPANION_TYPES:
        fields.append(
            DialogField(
                "type",
                "Type",
                "select",
                character.type,
                options=COMPANION_TYPE_OPTIONS,
            )
        )
    fields.append(
        DialogField(
            "covenant_id",
            "Covenant",
            "select",
            character.covenant_id,
            options=covenant_options(saga, keep=character.covenant_id),
            allow_blank=True,
            placeholder="(unassigned)",
        )
    )
    if character.type == "magus":
        fields.append(
            DialogField(
                "laboratory_id",
                "Assigned Laboratory",
                "select",
                character.assigned_lab_id,
                options=[(escape(lab.name), lab.id) for lab in saga.laboratories],
                allow_blank=True,
                placeholder="(unassigned)",
            )
        )
    return fields + [
        DialogField("setting", "Setting", "text", b.setting),
        DialogField("confidence_score", "Confidence Score", "int", b.confidence_score),
        DialogField(
            "confidence_points", "Confidence Points", "int", b.confidence_points
        ),
        DialogField(
            "true_faith_score",
            "True Faith Score",
            "int",
            b.true_faith_score,
            hint="Only with the True Faith Virtue; made with 2+, it's a Mythic "
            "Companion.",
        ),
        DialogField("faith_points", "Faith Points", "int", b.faith_points),
        DialogField(
            "church_rank",
            "Office or crown",
            "select",
            b.church_rank,
            options=[("None", ""), *pairs(tuple(OFFICE_RESISTANCE))],
            hint="The Divine's protection: Magic Resistance (Pope 25 ... "
            "Archbishop or crowned King 10) and a fifth of it to Soak (DE p. "
            "420).",
        ),
        DialogField(
            "relic_faith",
            "Relic relied on (Faith score)",
            "int",
            b.relic_faith,
            hint="Its bearer gains 10 x its Faith score as Magic Resistance; "
            "only one relic at a time (DE p. 419).",
        ),
        DialogField("size", "Size", "int", b.size),
        *(
            [
                DialogField(
                    "fortune_wealthy_in",
                    "Fluctuating Fortune: Wealthy in",
                    "select",
                    b.fortune_wealthy_in,
                    options=[("Even years", "even"), ("Odd years", "odd")],
                    hint="Poor in the others: one working season, then three "
                    "(DE p. 130).",
                )
            ]
            if any(vf.vf_id == FLUCTUATING_FORTUNE for vf in character.virtues_flaws)
            else []
        ),
        DialogField(
            "silver",
            "Silver (pounds)",
            "int",
            character.silver,
            hint="What they carry, counted as a covenant's Wealth is. Give "
            "moves it to another character or a covenant.",
        ),
    ]


def character_info_live(character: Character) -> Callable[[dict[str, Any]], str]:
    """Warns (not refuses) as the True Faith Score is typed if the
    character can't have it (faith.faith_warnings)."""

    def live(values: dict[str, Any]) -> str:
        score = values.get("true_faith_score") or 0
        kind = values.get("type") or character.type
        warnings = faith.faith_warnings(character, score, kind)
        return "\n".join(problem(escape(w)) for w in warnings)

    return live


def apply_character_info(
    saga: Saga, character: Character, result: dict[str, Any]
) -> None:
    character.name = result["name"]
    character.summary = result.get("summary", character.summary)
    new_type = result.get("type", character.type)
    if new_type != character.type and character.in_creation:
        # A new type while In Creation: its Default Interests apply again.
        character.interests_chosen = False
    character.type = new_type
    character.covenant_id = result["covenant_id"]
    if character.type == "magus":
        assign_laboratory(saga, character, result.get("laboratory_id"))
    background = character.background
    if not character.in_creation:
        faith.gain_in_play(
            saga,
            character,
            int(result.get("true_faith_score") or 0),
            int(result.get("faith_points") or 0),
        )
    for key in (
        "setting",
        "confidence_score",
        "true_faith_score",
        "faith_points",
        "size",
    ):
        setattr(background, key, result[key])
    confidence.set_points(character, result["confidence_points"])
    background.church_rank = result.get("church_rank") or ""
    if result.get("fortune_wealthy_in") in ("even", "odd"):
        background.fortune_wealthy_in = result["fortune_wealthy_in"]
    background.relic_faith = max(0, int(result.get("relic_faith") or 0))
    character.silver = max(0, result.get("silver", character.silver) or 0)


def character_info_form(saga: Saga, character: Character) -> Form:
    return Form(
        "Edit Character Info",
        lambda: character_info_fields(saga, character),
        lambda result: apply_character_info(saga, character, result),
        validate=lambda values: confidence.points_problem(
            values.get("confidence_points") or 0
        ),
        live=character_info_live(character),
    )


# -- the Arts --


def arts_fields(arts: dict[str, ArtScore]) -> list[DialogField]:
    """Every Art's total xp, the Techniques then the Forms."""
    return [
        DialogField(
            f"art_{art.lower()}",
            f"{art} ({ART_ABBREVIATIONS[art]}) XP",
            "int",
            arts.get(art.lower(), ArtScore()).xp,
        )
        for art in ARTS
    ]


def arts_problem(values: dict[str, Any]) -> str | None:
    for art in ARTS:
        if values[f"art_{art.lower()}"] < 0:
            return f"{art}'s XP can't be negative."
    return None


def art_bonuses(virtues_flaws: Sequence[VirtueFlawInstance]) -> dict[str, int]:
    """Each Art's fixed bonus (Puissant), by the Art's name."""
    return {art: scores.art_bonus(virtues_flaws, art)[0] for art in ARTS}


def art_score(xp: int | None, bonus: int) -> tuple[str, int] | None:
    """An Art's score as a list shows it ("10 (13)" with a `bonus`) and the
    total xp its next score needs, or None while `xp` isn't a number."""
    if xp is None or xp < 0:
        return None
    progress = xp_rules.progress(xp, xp_rules.ART_FACTOR)
    return st.adjusted_score(progress.score, bonus), progress.next_total


def arts_live(
    virtues_flaws: Sequence[VirtueFlawInstance], note: str = ""
) -> Callable[[dict[str, Any]], str]:
    """Each Art's score (with the owner's Puissant) and the total xp its
    next score needs, kept up to date as the xp is typed; `note` after
    them (e.g. how much xp the Creation Worksheet gave the Arts)."""
    bonus = art_bonuses(virtues_flaws)

    def score(art: Art, xp: int | None) -> str:
        found = art_score(xp, bonus[art])
        if found is None:
            return f"{ART_ABBREVIATIONS[art]} ?"
        shown, next_total = found
        return f"{ART_ABBREVIATIONS[art]} {shown} (next at {next_total})"

    def live(values: dict[str, Any]) -> str:
        lines = [
            "  ".join(score(art, values.get(f"art_{art.lower()}")) for art in arts)
            for arts in (TECHNIQUES, FORMS)
        ]
        if note:
            lines.append(f"[$text-warning]{escape(note)}[/]")
        return "\n".join(lines)

    return live


def arts_form(character: Character) -> Form:
    def apply(values: dict[str, Any]) -> None:
        character.arts = {
            art.lower(): ArtScore(xp=values[f"art_{art.lower()}"]) for art in ARTS
        }

    return Form(
        "Edit Arts",
        lambda: arts_fields(character.arts),
        apply,
        validate=arts_problem,
        live=arts_live(
            character.virtues_flaws, creation.worksheet_note(character, ARTS)
        ),
    )


# -- Research Goals --

#: What reaching a research goal grants (Breakthrough.grant_kind).
GRANT_KINDS = [
    ("An Ability (the points become its xp)", "Ability"),
    ("A Virtue", "Virtue"),
    ("A new Range, Duration or Target", "Parameter"),
]


def research_goal_options(character: Character) -> list[tuple[str, str]]:
    """Select options for a season's research goal: the magus's goals not
    yet reached, each with its kind and where it stands."""
    return [
        (f"{escape(goal.name)} ({goal.kind}): {research.stage(goal).value}", goal.name)
        for goal in character.breakthroughs
        if not goal.reached
    ]


def research_goal_fields(existing: Breakthrough | None) -> list[DialogField]:
    """A magus's Arcane Discovery goal: what it is, the kind of
    Breakthrough sought (Minor, Major, Hermetic; its target follows, and
    the storyguide may type a secret one), and what reaching it grants."""
    virtues = sorted(
        (d for d in catalog.load_virtue_flaw_catalog() if d.type == "Virtue"),
        key=lambda d: d.name,
    )
    grant_kind = existing.grant_kind if existing else ""

    def grant(kind: str) -> str:
        return existing.grant if existing and grant_kind == kind else ""

    def kind_target(values: dict[str, Any]) -> dict[str, Any]:
        kind = values.get("kind") or ""
        known = integrations.BY_NAME.get(values.get("known") or "")
        if known is not None and known.kind == kind:
            return {"target": known.target}
        return {"target": experiment.typical_target(kind)}

    known = (
        []
        if existing
        else [
            DialogField(
                "known",
                "Integration",
                "select",
                None,
                options=[(escape(i.label), i.name) for i in integrations.INTEGRATIONS],
                allow_blank=True,
                placeholder="(a goal of your own)",
                hint="A breakthrough the books name; it fills in the rest.",
                fills=_integration_fill,
            )
        ]
    )
    return [
        *known,
        DialogField(
            "name",
            "Goal",
            "text",
            existing.name if existing else "",
            required=True,
            placeholder="e.g. Penetrating the Aegis",
        ),
        DialogField(
            "description",
            "What it is",
            "area",
            existing.description if existing else "",
        ),
        DialogField(
            "kind",
            "Breakthrough",
            "select",
            existing.kind if existing else "Minor",
            options=[
                (f"{kind} ({points} points)", kind)
                for kind, points in experiment.KINDS.items()
            ],
            required=True,
            fills=kind_target,
        ),
        DialogField(
            "target",
            "Target",
            "int",
            existing.target if existing else experiment.KINDS["Minor"],
            hint="The storyguide may set a secret target.",
        ),
        DialogField(
            "hidden_target",
            "Keep the target secret",
            "check",
            existing.hidden_target if existing else False,
            hint="The sheet then shows the points gained, not how many are "
            "needed (DE recommends the player not know).",
        ),
        DialogField(
            "points", "Points so far", "int", existing.points if existing else 0
        ),
        DialogField(
            "grant_kind",
            "Reaching it grants",
            "select",
            grant_kind or None,
            options=GRANT_KINDS,
            allow_blank=True,
            placeholder="(the troupe decides)",
        ),
        DialogField(
            "grant_ability",
            "Ability",
            "text",
            grant("Ability"),
            show_if=lambda values: values.get("grant_kind") == "Ability",
        ),
        DialogField(
            "grant_virtue",
            "Virtue",
            "select",
            grant("Virtue") or None,
            options=[(escape(d.name), d.id) for d in virtues],
            allow_blank=True,
            show_if=lambda values: values.get("grant_kind") == "Virtue",
        ),
        DialogField(
            "grant_parameter",
            "Parameter",
            "text",
            grant("Parameter"),
            placeholder="e.g. Range: Horizon (as Sight)",
            hint="Range, Duration or Target, its name, and the standard one it "
            "costs as (+n for more); one the app knows needs only its name.",
            show_if=lambda values: values.get("grant_kind") == "Parameter",
        ),
    ]


def _integration_fill(values: dict[str, Any]) -> dict[str, Any]:
    """What a named integration breakthrough fills in."""
    known = integrations.BY_NAME.get(values.get("known") or "")
    if known is None:
        return {}
    filled: dict[str, Any] = {
        "name": known.name,
        "description": f"{known.gives} ({known.book})",
        "kind": known.kind,
        "target": known.target,
        "grant_kind": known.grant_kind or None,
    }
    if known.grant_kind:
        filled[f"grant_{known.grant_kind.lower()}"] = known.grant
    return filled


def research_goal_from(
    existing: Breakthrough | None, values: dict[str, Any]
) -> Breakthrough:
    """The goal the form describes (a copy of `existing`, keeping what the
    form doesn't show); a goal whose target rose above its points is no
    longer reached."""
    kind = values.get("grant_kind") or ""
    made = replace(existing) if existing else Breakthrough(name="")
    made.name = values["name"]
    made.description = values.get("description") or ""
    made.kind = values["kind"]
    made.target = values["target"]
    made.points = values.get("points") or 0
    made.hidden_target = bool(values.get("hidden_target"))
    made.grant_kind = kind
    made.grant = (values.get(f"grant_{kind.lower()}") or "") if kind else ""
    made.reached = made.reached and made.points >= made.target
    return made


def research_goal_problem(values: dict[str, Any]) -> str | None:
    if (values.get("target") or 0) < 1:
        return "The target is at least 1 point."
    if (values.get("points") or 0) < 0:
        return "The points gained can't be negative."
    return None


def research_goal_ops(character: Character) -> SectionOps:
    """Add, Edit and Delete for the magus's Research Goals."""
    goals = character.breakthroughs

    def form(index: int | None) -> Form:
        existing = goals[index] if index is not None else None

        def apply(values: dict[str, Any]) -> None:
            goal = research_goal_from(existing, values)
            if index is None:
                goals.append(goal)
            else:
                goals[index] = goal

        return Form(
            add_title("Research Goal") if index is None else "Edit Research Goal",
            lambda: research_goal_fields(existing),
            apply,
            validate=research_goal_problem,
            save_label="Add" if index is None else "Save",
        )

    return SectionOps(
        add=lambda: form(None),
        edit=form,
        remove=lambda index: delete(goals, index, goals[index].name),
        rows=names(goals),
    )


# -- Personal Gear --

#: The anchor of the inventory's Add and of the menu it asks.
INVENTORY_ADD = "inventory_add"

#: The kinds of item a character carries, as Add's first question offers
#: them.
INVENTORY_KINDS: list[tuple[str, PossessionKind]] = [
    ("Weapon", "weapon"),
    ("Armor", "armor"),
    ("Item", "item"),
]


def inventory_ops(
    character: Character,
    books: sourcebooks.ContentBooks = sourcebooks.ContentBooks.ALL,
    *,
    bruises: bool = False,
) -> SectionOps:
    """Add (which kind first: the section is one combined list, unlike
    the covenant's per-kind sections), Edit and Delete for Personal
    Gear; a weapon is chosen from the `books` in play
    (sourcebooks.content_books) and, with Lords of Men's
    Bruises option on (`bruises`), may be marked blunted."""
    inventory = character.inventory

    def form(kind: PossessionKind, index: int | None) -> Form:
        existing = inventory[index] if index is not None else None
        entry = pos.PossessionEntry(kind, existing) if existing is not None else None
        title = (
            f"Add {a_or_an(pos.KIND_SINGULAR[kind])}"
            if existing is None
            else f"Edit {escape(existing.name or 'this item')}"
        )

        def apply(values: dict[str, Any]) -> None:
            if existing is not None:
                for key, value in values.items():
                    setattr(existing, key, value)
                return
            inventory.append(
                Possession(
                    id=storage.generate_unique_id(
                        values.get("name") or kind, [item.id for item in inventory]
                    ),
                    kind=kind,
                    **values,
                )
            )

        return possession_forms.possession_form(
            title, kind, entry, apply, books=books, bruises=bruises
        )

    return SectionOps(
        add=lambda: Choose(
            "Add which kind of item?",
            lambda: [Choice(label, kind) for label, kind in INVENTORY_KINDS],
            lambda kind: form(kind, None),
            kind=PickerKind.MENU,
            anchor=INVENTORY_ADD,
        ),
        edit=lambda index: form(inventory[index].kind, index),
        remove=lambda index: delete(
            inventory, index, inventory[index].name or "this item"
        ),
        rows=lambda: [
            pos.row_label(pos.PossessionEntry(item.kind, item)) for item in inventory
        ],
        anchor=INVENTORY_ADD,
    )
