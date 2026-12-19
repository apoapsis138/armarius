"""Constant supernatural effects warp a character each year (DE pp.
390-391), and a Warping laboratory's Personality Traits add up to its
Warping (DE p. 289)."""

import random
from typing import Any

from ars_magica_manager import catalog, seasons
from ars_magica_manager import laboratories as labs
from ars_magica_manager.forms import constant_effect as constant_forms
from ars_magica_manager.models import (
    Character,
    ConstantEffect,
    Covenant,
    Laboratory,
    Saga,
    ScoredTrait,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import warping


def test_each_constant_effect_warps_a_point_a_year():
    assert warping.constant_points(ConstantEffect("Ward")) == 1
    assert warping.constant_points(ConstantEffect("Ring", powerful=True)) == 5
    made_for = ConstantEffect("Ring", powerful=True, designed_for=True)
    assert warping.constant_points(made_for) == 1
    assert warping.first_point(ConstantEffect("Ring", powerful=True)) == 1
    assert warping.first_point(made_for) == 0


def _saga() -> Saga:
    covenant = Covenant(id="cov", saga_id="s", name="Keep")
    grog = Character(id="g", name="Hob", type="grog", covenant_id="cov")
    return Saga(id="s", name="S", covenants=[covenant], characters=[grog])


def _grog() -> tuple[Saga, Character]:
    saga = _saga()
    return saga, saga.characters[0]


def _ops(saga: Saga, character: Character) -> Any:
    """The Constant Effects section's Add, Edit and Delete (each there)."""
    return constant_forms.ops(saga, character)


def test_the_years_end_adds_their_warping():
    saga, grog = _grog()
    grog.constant_effects = [
        ConstantEffect("Ring of Flight", realm="Faerie", powerful=True),
        ConstantEffect("Ward"),
    ]
    saga.current_season = "Winter"
    seasons.year_end_aging(saga, random.Random(0))
    assert warping.total_points(grog) == 6
    assert any("Ring of Flight 5" in entry.details + entry.name for entry in grog.diary)


def test_adding_a_powerful_effect_gives_its_first_point():
    """The sixth magnitude starts at level 26 (DE pp. 301, 390)."""
    saga, grog = _grog()
    form = _ops(saga, grog).add()
    powerful = next(field for field in form.fields() if field.key == "powerful")
    assert "level 26 and up" in powerful.hint
    form.apply({"name": "Ring", "realm": "Magic", "powerful": True})
    assert [e.name for e in grog.constant_effects] == ["Ring"]
    assert warping.total_points(grog) == 1
    form = _ops(saga, grog).add()
    form.apply({"name": "Ward", "realm": "Magic", "powerful": False})
    assert warping.total_points(grog) == 1


def test_the_section_shows_each_effect_and_the_years_warping():
    _, grog = _grog()
    assert constant_forms.total_line(grog) == ""
    assert constant_forms.info(grog, None) == constant_forms.EMPTY
    grog.constant_effects = [
        ConstantEffect("Ring", realm="Faerie", powerful=True, description="Silver"),
        ConstantEffect("Ward", designed_for=True),
    ]
    assert constant_forms.title(grog) == "Constant Effects (2)"
    assert constant_forms.table(grog).rows == [
        [
            "Ring",
            "Faerie",
            "powerful, not made for them",
            "5 Warping a year (1, and 1 a season)",
        ],
        ["Ward", "Magic", "low power, theirs or made for them", "1 Warping a year"],
    ]
    assert constant_forms.total_line(grog) == (
        "6 Warping Points a year from constant effects, added each Winter."
    )
    assert constant_forms.info(grog, 0) == (
        "[b]Ring[/]  [dim]Faerie[/]\n"
        "Powerful, not made for them: 5 Warping a year (1, and 1 a season) "
        "(DE p. 391).\nSilver"
    )
    assert constant_forms.info(grog, 5) == constant_forms.EMPTY


def test_editing_an_effect_gives_no_first_point_and_delete_asks_first():
    saga, grog = _grog()
    old = ConstantEffect("Ring", powerful=True, description="Silver")
    grog.constant_effects = [old]
    form = _ops(saga, grog).edit(0)
    assert (form.title, form.save_label) == ("Edit a Constant Effect", "Save")
    values = {f.key: f.value for f in form.fields()} | {
        "designed_for": True,
        "description": "",
    }
    live = form.live(values)
    assert "Powerful, theirs or made for them: 1 Warping a year" in live
    assert "And 1 Warping Point now" not in live
    form.apply(values)
    [edited] = grog.constant_effects
    assert edited.id == old.id and edited.designed_for
    assert edited.description == ""
    assert warping.total_points(grog) == 0
    # A new powerful effect says the point it gives as it begins.
    adding = _ops(saga, grog).add()
    assert "And 1 Warping Point now" in adding.live({"name": "Cloak", "powerful": True})
    confirm = _ops(saga, grog).remove(0)
    assert confirm.question == "Delete Ring?"
    confirm.apply()
    assert grog.constant_effects == []


def test_a_warping_labs_traits_should_add_up_to_its_warping():
    by_id = catalog.load_lab_virtue_flaw_catalog_by_id()
    saga = _saga()
    lab = Laboratory(
        id="lab",
        covenant_id="cov",
        name="Tower",
        virtues_flaws=[VirtueFlawInstance("labvf_shrouded")],  # Warping +1
    )
    assert "should add up to +1 (+0 now" in labs.traits_warning(lab, by_id, saga)
    lab.personality_traits = [ScoredTrait("Secretive", 1)]
    assert labs.traits_warning(lab, by_id, saga) == ""
    assert (
        labs.traits_warning(
            Laboratory(id="x", covenant_id="cov", name="X"), by_id, saga
        )
        == ""
    )
