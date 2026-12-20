"""Refinements and the Mystery of the Anima (Houses of Hermes: Mystery Cults
pp. 32-33; Definitive Edition p. 335)."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

import pytest

from ars_magica_manager.commands import Confirm, Form
from ars_magica_manager.forms import heartbeast as hb_forms
from ars_magica_manager.models import (
    IN_HEARTBEAST,
    INNER_HEARTBEAST,
    Ability,
    Character,
    Characteristics,
    CreatureAttack,
    HeartbeastAnimal,
    InnerHeartbeast,
    InnerModifier,
    Saga,
    SeasonPlan,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import bjornaer as bj
from ars_magica_manager.rules import derived
from ars_magica_manager.rules.season_work import initiation as init_work
from ars_magica_manager.rules.xp import ability_xp


def _wolf() -> HeartbeastAnimal:
    return HeartbeastAnimal(
        species="Wolf",
        characteristics=Characteristics(
            intelligence=-4,
            perception=0,
            presence=-2,
            communication=0,
            strength=-1,
            stamina=3,
            dexterity=2,
            quickness=2,
        ),
        size=-1,
        soak=4,
        attacks=[CreatureAttack("Teeth", 2, 11, 9, 0)],
        abilities=[
            Ability("Brawl", xp=ability_xp(5), specialty="teeth"),
            Ability("Athletics", xp=ability_xp(5)),
        ],
        virtues_flaws=[
            VirtueFlawInstance("vf_thick_fur_thick_scales"),
            VirtueFlawInstance("vf_pursuit_predator"),
        ],
    )


def _ulf(mystery: str = bj.ANIMA, **inner_kwargs: Any) -> Character:
    magus = Character(id="u", name="Ulf of Bjornaer", type="magus")
    magus.characteristics = Characteristics(intelligence=2)
    magus.virtues_flaws = [
        VirtueFlawInstance(bj.HEARTBEAST),
        *([] if not mystery else [VirtueFlawInstance(mystery)]),
    ]
    magus.abilities = [
        Ability(bj.ABILITY, xp=ability_xp(4), specialty="changing into a wolf")
    ]
    magus.heartbeast = _wolf()
    if inner_kwargs:
        magus.inner_heartbeast = InnerHeartbeast(**inner_kwargs)
    return magus


def test_refinements_apply_size_characteristics_virtues_qualities_and_powers() -> None:
    # HoH:MC p. 33: Changing Size does not affect Strength or Quickness;
    # Characteristic increases adjust derived totals; Virtues, Qualities and
    # Powers apply only in inner heartbeast form.
    magus = _ulf(
        bj.EPITOME,
        epitome_characteristic="perception",
        refinements=[
            InnerModifier("size", amount=1),
            InnerModifier("characteristic", characteristic="stamina", amount=1),
            InnerModifier("characteristic", characteristic="strength", amount=1),
            InnerModifier("virtue", vf_id="vf_keen_vision"),
            InnerModifier("virtue", vf_id="vf_tough"),
            InnerModifier("quality", vf_id="vf_tough_hide"),
            InnerModifier("power", text="Speak as a man"),
        ],
    )

    outer = bj.heartbeast_figures(magus)
    inner = bj.inner_figures(magus)
    assert outer is not None and inner is not None
    assert outer.size == -1
    assert outer.characteristics.stamina == 3
    assert outer.characteristics.strength == -1
    assert outer.soak == 4

    # Inner form: Size -1 + 1 = 0, Quickness unchanged (+2), Strength -1 + 1 = 0,
    # Stamina 3 + 1 = 4, Epitome Perception 0 + 3 = +3,
    # Soak 4 + 1 (Sta) + 3 (Tough) + 2 (Tough Hide) = 10.
    assert inner.size == 0
    assert inner.characteristics.perception == 3
    assert inner.characteristics.stamina == 4
    assert inner.characteristics.strength == 0
    assert inner.characteristics.quickness == 2
    assert inner.soak == 10
    assert inner.attacks[0].damage == 1
    assert inner.attacks[0].init == 2
    assert inner.powers == ["Speak as a man"]

    # Played in inner form: derived size, soak and Virtues reflect Refinements.
    magus.shape = INNER_HEARTBEAST
    played = bj.as_played(magus)
    assert derived.size(magus).total == 0
    assert derived.soak(magus).total == 10
    vf_ids = {v.vf_id for v in played.virtues_flaws}
    assert {"vf_keen_vision", "vf_tough", "vf_tough_hide"} <= vf_ids

    magus.shape = IN_HEARTBEAST
    assert derived.size(magus).total == -1
    assert derived.soak(magus).total == 4
    outer_vf_ids = {v.vf_id for v in bj.as_played(magus).virtues_flaws}
    assert "vf_keen_vision" not in outer_vf_ids


def test_refinement_on_intelligence_or_disallowed_kind_is_refused() -> None:
    # HoH:MC p. 33: any Characteristic other than Intelligence; +1 per entry.
    with pytest.raises(ValueError):
        InnerModifier("characteristic", characteristic="intelligence", amount=1)  # pyright: ignore[reportArgumentType]
    with pytest.raises(ValueError):
        InnerHeartbeast(refinements=[InnerModifier("soak", amount=15)])
    with pytest.raises(ValueError):
        InnerHeartbeast(refinements=[InnerModifier("touch_damage", amount=10)])
    with pytest.raises(ValueError):
        InnerHeartbeast(
            refinements=[InnerModifier("constant_spell", text="Cloak of Mist")]
        )
    with pytest.raises(ValueError):
        InnerHeartbeast(refinements=[InnerModifier("size", amount=2)])
    with pytest.raises(ValueError):
        InnerHeartbeast(
            refinements=[
                InnerModifier("characteristic", characteristic="stamina", amount=-1)
            ]
        )

    form = hb_forms.refinement_form(_ulf(bj.ANIMA))
    assert form.validate is not None
    assert form.validate({"kind": "size", "amount": 2}) is not None
    assert (
        form.validate(
            {"kind": "characteristic", "characteristic": "stamina", "amount": -1}
        )
        is not None
    )
    assert (
        form.validate(
            {"kind": "characteristic", "characteristic": "intelligence", "amount": 1}
        )
        is not None
    )
    assert form.validate({"kind": "size", "amount": 1}) is None


def test_refinement_ignored_when_inner_mystery_is_lost_and_old_save_loads() -> None:
    magus = _ulf(
        "",
        refinements=[
            InnerModifier("size", amount=1),
            InnerModifier("characteristic", characteristic="stamina", amount=1),
        ],
    )
    magus.shape = INNER_HEARTBEAST

    # Without an Inner Mystery, inner_figures and as_played read the outer form,
    # while the stored refinements stay on the record.
    figures = bj.inner_figures(magus)
    assert figures is not None
    assert figures.size == -1
    assert figures.characteristics.stamina == 3
    assert derived.size(magus).total == -1
    assert magus.inner_heartbeast is not None
    assert len(magus.inner_heartbeast.refinements) == 2

    # Round-trip and older save (missing new keys) both load cleanly.
    restored = InnerHeartbeast.from_dict(asdict(magus.inner_heartbeast))
    assert restored == magus.inner_heartbeast
    old = InnerHeartbeast.from_dict({"epitome_characteristic": "stamina"})
    assert old.refinements == []
    assert old.anima_element == ""
    assert old.anima_modifiers == []


def test_initiation_ease_factor_counts_recorded_refinements() -> None:
    # HoH:MC pp. 32-33: Changing Size is 18 + 3 per previous Size increase;
    # Increasing a Characteristic is 18 + 3 per previous increase to THIS
    # Characteristic; vis is 1 pawn per 3 points of the Ease Factor.
    magus = _ulf(
        bj.ANIMA,
        refinements=[
            InnerModifier("size", amount=1),
            InnerModifier("size", amount=1),
            InnerModifier("characteristic", characteristic="stamina", amount=1),
            InnerModifier("characteristic", characteristic="strength", amount=1),
            InnerModifier("quality", vf_id="vf_tough_hide"),
        ],
    )
    saga = Saga(id="s", name="S", characters=[magus])

    size_script = f"{bj.CULT_TRADITION}/Refinement: Changing Size"
    size_plan = SeasonPlan(
        character_id=magus.id,
        year=1220,
        season="Spring",
        activity="undergo_initiation",
        hedge_script=size_script,
    )
    # 2 earlier Size refinements -> 18 + 6 = 24
    assert init_work.initiation_target(saga, magus, size_plan) == 24
    size_notes = bj.initiation_notes(magus, "", size_script)
    assert any("8 pawns of Muto vis" in n for n in size_notes)
    assert not any("by hand" in n or "other modifier" in n for n in size_notes)

    char_script = f"{bj.CULT_TRADITION}/Refinement: Increasing a Characteristic"
    sta_plan = SeasonPlan(
        character_id=magus.id,
        year=1220,
        season="Spring",
        activity="undergo_initiation",
        hedge_script=char_script,
        refinement_characteristic="stamina",
    )
    # 1 earlier Stamina refinement (Strength does not count) -> 18 + 3 = 21
    assert init_work.initiation_target(saga, magus, sta_plan) == 21
    sta_notes = bj.initiation_notes(magus, "", char_script, characteristic="stamina")
    assert any("7 pawns of Creo vis" in n for n in sta_notes)

    dex_plan = SeasonPlan(
        character_id=magus.id,
        year=1220,
        season="Spring",
        activity="undergo_initiation",
        hedge_script=char_script,
        refinement_characteristic="dexterity",
    )
    # 0 earlier Dexterity refinements -> 18
    assert init_work.initiation_target(saga, magus, dex_plan) == 18

    qual_script = f"{bj.CULT_TRADITION}/Refinement: Acquiring a Quality"
    qual_plan = SeasonPlan(
        character_id=magus.id,
        year=1220,
        season="Spring",
        activity="undergo_initiation",
        hedge_script=qual_script,
    )
    # Quality has no step -> stays 15
    assert init_work.initiation_target(saga, magus, qual_plan) == 15


def test_anima_stone_and_refinements_apply_in_order() -> None:
    # HoH:MC p. 32: Stone gives +2 Size (Strength unaffected), +15 Soak,
    # -5 Quickness, affected by Terram.
    magus = _ulf(
        bj.ANIMA,
        anima_element="stone",
        refinements=[
            InnerModifier("size", amount=1),
            InnerModifier("characteristic", characteristic="stamina", amount=1),
            InnerModifier("virtue", vf_id="vf_keen_vision"),
        ],
    )

    assert bj.anima_element_name(magus) == "Stone"
    assert bj.anima_affecting_form(magus) == "Terram"
    inner = bj.inner_figures(magus)
    assert inner is not None
    # Wolf Size -1 + Stone +2 + Refinement +1 = +2; Strength unchanged (-1)
    assert inner.size == 2
    assert inner.characteristics.strength == -1
    assert inner.characteristics.stamina == 4
    assert inner.characteristics.quickness == -3
    # Wolf Soak 4 + Stone +15 + Stamina +1 = 20
    assert inner.soak == 20
    # Teeth: Init 2 - 5 = -3, Atk 11, Def 9 - 5 = 4, Dam 0
    teeth = inner.attacks[0]
    assert (teeth.init, teeth.attack, teeth.defense, teeth.damage) == (-3, 11, 4, 0)

    magus.shape = INNER_HEARTBEAST
    assert derived.size(magus).total == 2
    assert derived.soak(magus).total == 20


def test_anima_stone_on_a_noble_specimen_leaves_strength_unaffected() -> None:
    magus = _ulf(bj.ANIMA, anima_element="stone")
    assert magus.heartbeast is not None
    magus.heartbeast.species = "Raven"
    magus.heartbeast.size = bj.heartbeast_size(-5, noble=True)  # -4
    magus.heartbeast.characteristics = Characteristics(
        intelligence=-4, strength=-5, stamina=0, dexterity=2, quickness=4
    )
    magus.heartbeast.soak = 0

    inner = bj.inner_figures(magus)
    assert inner is not None
    assert inner.size == -2
    assert inner.characteristics.strength == -5
    assert inner.characteristics.quickness == -1
    assert inner.soak == 15


def test_anima_fire_air_and_water_samples() -> None:
    # Fire (HoH:MC p. 32): +10 damage on touch, affected by Ignem.
    fire = _ulf(bj.ANIMA, anima_element="fire")
    assert bj.anima_element_name(fire) == "Fire"
    assert bj.anima_affecting_form(fire) == "Ignem"
    inner_fire = bj.inner_figures(fire)
    assert inner_fire is not None
    assert inner_fire.touch_damage == 10
    assert inner_fire.attacks[0].damage == 10
    fire.shape = INNER_HEARTBEAST
    played_fire = bj.as_played(fire)
    # Wolf Teeth damage (0 with Str -1 -> +1 weapon modifier, DE p. 440) + 10 touch.
    assert played_fire.inventory[0].weapon_damage == 11

    fire_pane = hb_forms.inner_view(fire)
    assert fire_pane is not None
    assert {f.label: f.value for f in fire_pane.notes}[
        "Anima"
    ] == "Fire (+10 damage on touch)"

    # Air (HoH:MC p. 32; DE p. 335): constant Cloak of Mist, affected by Auram.
    air = _ulf(bj.ANIMA, anima_element="air")
    assert bj.anima_element_name(air) == "Air"
    assert bj.anima_affecting_form(air) == "Auram"
    inner_air = bj.inner_figures(air)
    assert inner_air is not None
    assert inner_air.constant_spells == ["Cloak of Mist"]
    air_pane = hb_forms.inner_view(air)
    assert air_pane is not None
    assert {f.label: f.value for f in air_pane.notes}["Anima"] == (
        "Air (constant spell: Cloak of Mist)"
    )

    # Water (HoH:MC p. 32; DE p. 335): constant Transform to Water, affected by Aquam.
    water = _ulf(bj.ANIMA, anima_element="water")
    assert bj.anima_element_name(water) == "Water"
    assert bj.anima_affecting_form(water) == "Aquam"
    inner_water = bj.inner_figures(water)
    assert inner_water is not None
    assert inner_water.constant_spells == ["Transform to Water"]


def test_homebrew_anima_element_limited_to_sample_kinds_and_allows_empty() -> None:
    smoke = _ulf(
        bj.ANIMA,
        anima_element="Smoke",
        anima_base="air",
        anima_form="Auram",
        anima_modifiers=[
            InnerModifier("constant_spell", text="Cloak of Mist"),
            InnerModifier("characteristic", characteristic="stamina", amount=1),
        ],
    )
    assert bj.anima_element_name(smoke) == "Smoke"
    assert bj.anima_affecting_form(smoke) == "Auram"
    inner_smoke = bj.inner_figures(smoke)
    assert inner_smoke is not None
    assert inner_smoke.constant_spells == ["Cloak of Mist"]
    assert inner_smoke.characteristics.stamina == 4
    assert inner_smoke.soak == 5

    shadow = _ulf(
        bj.ANIMA,
        anima_element="Shadow",
        anima_base="air",
        anima_form="Imaginem",
        anima_modifiers=[],
    )
    assert bj.anima_element_name(shadow) == "Shadow"
    assert bj.anima_affecting_form(shadow) == "Imaginem"
    inner_shadow = bj.inner_figures(shadow)
    assert inner_shadow is not None
    assert inner_shadow.size == -1
    assert inner_shadow.soak == 4
    assert inner_shadow.constant_spells == []

    for bad in (
        InnerModifier("quality", vf_id="vf_tough_hide"),
        InnerModifier("virtue", vf_id="vf_keen_vision"),
        InnerModifier("power", text="Speak as a man"),
    ):
        with pytest.raises(ValueError):
            InnerHeartbeast(
                anima_element="Shadow",
                anima_base="air",
                anima_form="Imaginem",
                anima_modifiers=[bad],
            )


def test_anima_views_banner_card_and_side_pane() -> None:
    magus = _ulf(
        bj.ANIMA,
        anima_element="stone",
        refinements=[
            InnerModifier("size", amount=1),
            InnerModifier("characteristic", characteristic="stamina", amount=1),
            InnerModifier("virtue", vf_id="vf_keen_vision"),
        ],
    )
    magus.shape = INNER_HEARTBEAST

    band = hb_forms.band_words(magus)
    assert band is not None
    assert band[0] == "In Inner Wolf Shape"
    assert "Stone: affected by Terram" in band[1]

    outer_view = hb_forms.view(magus)
    assert outer_view is not None
    assert "Mystery of the Anima" in outer_view.inner_line
    assert "Stone (Terram)" in outer_view.inner_line
    assert "Size +2" in outer_view.inner_line

    pane = hb_forms.inner_view(magus)
    assert pane is not None
    assert "Anima: Stone" in pane.owner
    assert "affected by Terram" in pane.owner
    labels = [f.label for f in pane.notes]
    assert labels.index("Anima") < labels.index("Wolf's Abilities")
    assert labels.index("Form that affects you") < labels.index("Wolf's Abilities")
    assert labels.index("Refinements") < labels.index("Wolf's Abilities")
    by_label = {f.label: f.value for f in pane.notes}
    assert by_label["Anima"] == "Stone"
    assert by_label["Form that affects you"] == "Terram"
    assert "Size +1" in by_label["Refinements"]
    assert "Stamina +1" in by_label["Refinements"]
    assert "Keen Vision" in by_label["Refinements"]


def test_anima_form_and_refinements_section_ops() -> None:
    magus = _ulf(bj.ANIMA)
    saga = Saga(id="s", name="S", characters=[magus])

    form = hb_forms.inner_form(saga, magus)
    assert isinstance(form, Form)
    assert form.title == "Mystery of the Anima"
    form.apply({"element": "stone"})
    assert magus.inner_heartbeast is not None
    assert magus.inner_heartbeast.anima_element == "stone"
    assert bj.anima_affecting_form(magus) == "Terram"

    form2 = hb_forms.inner_form(saga, magus)
    assert isinstance(form2, Form)
    assert form2.validate is not None
    assert form2.validate({"element": "custom", "name": "   "}) is not None
    form2.apply(
        {
            "element": "custom",
            "name": "Smoke",
            "base": "air",
            "form": "Auram",
            "modifiers": [
                InnerModifier("constant_spell", text="Cloak of Mist"),
                InnerModifier("characteristic", characteristic="stamina", amount=1),
            ],
        }
    )
    assert magus.inner_heartbeast.anima_element == "Smoke"
    assert magus.inner_heartbeast.anima_base == "air"
    assert magus.inner_heartbeast.anima_form == "Auram"
    assert len(magus.inner_heartbeast.anima_modifiers) == 2

    ops = hb_forms.refinements_ops(magus)
    assert ops.add is not None and ops.edit is not None and ops.remove is not None
    add_cmd = ops.add()
    assert isinstance(add_cmd, Form)
    add_cmd.apply({"kind": "characteristic", "characteristic": "stamina", "amount": 1})
    assert len(magus.inner_heartbeast.refinements) == 1
    assert magus.inner_heartbeast.refinements[0] == InnerModifier(
        "characteristic", characteristic="stamina", amount=1
    )

    edit_cmd = ops.edit(0)
    assert isinstance(edit_cmd, Form)
    edit_cmd.apply({"kind": "minor_power", "text": "Speak as a man"})
    assert magus.inner_heartbeast.refinements[0] == InnerModifier(
        "power", text="Speak as a man", major=False
    )

    del_cmd = ops.remove(0)
    assert isinstance(del_cmd, Confirm)
    del_cmd.apply()
    assert magus.inner_heartbeast.refinements == []


def test_size_virtue_refinement_and_sample_element_ignores_stale_modifiers() -> None:
    magus = _ulf(
        bj.EPITOME,
        refinements=[InnerModifier("virtue", vf_id="vf_large")],
    )
    magus.shape = INNER_HEARTBEAST
    inner = bj.inner_figures(magus)
    assert inner is not None
    assert inner.size == 0
    assert derived.size(magus).total == 0

    stone_with_stale = _ulf(
        bj.ANIMA,
        anima_element="stone",
        anima_modifiers=[InnerModifier("soak", amount=99)],
    )
    assert bj.anima_modifiers(stone_with_stale) == list(
        bj.ANIMA_ELEMENT_SPECS["stone"].modifiers
    )

    char_script = f"{bj.CULT_TRADITION}/Refinement: Increasing a Characteristic"
    blank_notes = bj.initiation_notes(magus, "", char_script)
    assert any("Refined Characteristic" in n for n in blank_notes)


def test_heartbeast_help_keeps_fighting_subsection_beside_refinements() -> None:
    from ars_magica_manager import help_text

    book = help_text.book()
    hb = book.topic("section-heartbeast")
    refs = book.topic("section-heartbeast-refinements")
    assert hb is not None and "Fighting in the shape" in hb.text
    assert refs is not None and "Refinements" in refs.title
