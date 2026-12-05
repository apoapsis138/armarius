"""Five forms at the core: a Personality Trait gaining experience says the
score its XP buys; a trait roll says whether a familiar's Silver Cord
adds; Gain or Lose in Play names the Virtue or Flaw chosen and saves it;
a Virtue or Flaw chooser refuses a repeat and hands back the one picked;
and a lab Illusion offers the lab's own Virtues."""

from __future__ import annotations

import random
from typing import Any

from ars_magica_manager import catalog, commands, form_spec
from ars_magica_manager.forms import trait as trait_forms
from ars_magica_manager.forms import trait_roll, vf_change
from ars_magica_manager.forms import virtue as virtue_forms
from ars_magica_manager.models import (
    Character,
    Familiar,
    Laboratory,
    Saga,
    ScoredTrait,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import vf_change as vc

BY_ID = catalog.load_virtue_flaw_catalog_by_id()


def _answer(form: Any, typed: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    """The values `form` saves with `typed` over its fields' own, shown
    fields only, and its validation's refusal (or None)."""
    assert isinstance(form, commands.Form)
    fields = form.fields()
    raw = {f.key: f.value for f in fields} | typed
    shown = [f for f in fields if f.kind != "info" and form_spec.shown(f, raw)]
    values = form_spec.result(shown, lambda f: raw[f.key])
    problem = form.validate(values) if form.validate else None
    return values, problem


def _save(form: Any, typed: dict[str, Any]) -> Any:
    values, problem = _answer(form, typed)
    assert problem is None, problem
    return form.apply(values)


# -- a Personality Trait's experience --


def test_a_trait_gaining_experience_says_the_score_its_xp_buys():
    traits = [ScoredTrait("Brave", 2)]
    ops = trait_forms.trait_ops(traits, "section-personality-traits")
    assert ops.edit is not None
    form = ops.edit(0)
    assert isinstance(form, commands.Form) and form.live is not None
    values, _ = _answer(form, {"gains_xp": True, "xp": 30})
    assert form.live(values) == "Score 3 · Score 4 at 50 xp"
    values, _ = _answer(form, {})
    assert form.live(values) == ""  # not gaining experience: nothing to say
    _save(form, {"gains_xp": True, "xp": 30})
    assert (traits[0].score, traits[0].gains_xp) == (3, True)


def test_a_reputation_has_no_experience_line():
    ops = trait_forms.trait_ops([], "section-reputations")
    assert ops.add is not None
    form = ops.add()
    assert isinstance(form, commands.Form) and form.live is None


# -- a trait roll's Silver Cord --


def _magus() -> Character:
    magus = Character(id="m", name="Ulric", type="magus")
    magus.personality_traits = [ScoredTrait("Brave", 2)]
    return magus


def test_a_trait_roll_says_the_silver_cord_it_adds():
    magus = _magus()
    corax = Familiar(id="f", character_id="m", name="Corax", silver_cord=3)
    saga = Saga(id="s", name="S", characters=[magus], familiars=[corax])
    form = trait_roll.roll_form(saga, magus, random.Random(1))
    assert form.live is not None
    assert form.live({}) == "[$label]Silver Cord[/] +3 to this roll (DE p. 267)"


def test_without_a_bound_familiar_there_is_no_cord_to_add():
    magus = _magus()
    saga = Saga(id="s", name="S", characters=[magus])
    form = trait_roll.roll_form(saga, magus, random.Random(1))
    assert form.live is not None
    assert form.live({}) == "[dim]No bound familiar's Silver Cord to add.[/]"


# -- Gain or Lose in Play --


def _tomas(*vf: VirtueFlawInstance) -> tuple[Saga, Character]:
    tomas = Character(id="c", name="Tomas", type="companion")
    tomas.virtues_flaws = list(vf)
    return Saga(id="s", name="S", characters=[tomas]), tomas


def test_gain_or_lose_in_play_needs_a_character():
    saga, _ = _tomas()
    step = vf_change.change_form(saga, None)
    assert isinstance(step, commands.Refuse)
    assert step.why == "Choose a character first."


def test_a_flaw_gained_is_named_asked_for_and_saved():
    saga, tomas = _tomas()
    form = vf_change.change_form(saga, tomas)
    assert isinstance(form, commands.Form) and form.live is not None
    pickers = {f.key: f for f in form.fields() if f.kind == "picker"}
    flaw, virtue = pickers["flaw"], pickers["virtue"]
    assert flaw.display is not None and virtue.display is not None
    assert flaw.display(VirtueFlawInstance("vf_lame")) == "Lame (Minor Flaw)"
    named = VirtueFlawInstance("vf_puissant_ability", {"ability": "Brawl"})
    assert virtue.display(named) == "Puissant Brawl (Minor Virtue)"
    values, problem = _answer(form, {})
    assert problem == "Choose the Flaw gained."
    assert form.live(values) == f"{vf_change.BULLET} Choose the Flaw gained."
    _save(form, {"change": vc.GAIN_FLAW, "flaw": VirtueFlawInstance("vf_lame")})
    assert [vf.vf_id for vf in tomas.virtues_flaws] == ["vf_lame"]
    assert tomas.diary[-1].name == "Gain a Flaw: Lame"


# -- choosing a Virtue or Flaw for a field --


def test_the_chooser_refuses_a_repeat_and_hands_back_the_one_picked():
    held = VirtueFlawInstance("vf_puissant_ability", {"ability": "Athletics"})
    saga, tomas = _tomas(held, VirtueFlawInstance("vf_tough"))
    chooser = virtue_forms.choose_virtue_flaw(saga, tomas, "Virtue", in_play=True)
    tough = chooser.apply(BY_ID["vf_tough"])
    assert isinstance(tough, commands.Refuse)
    assert tough.why == "Tough may only be taken once."
    form = chooser.apply(BY_ID["vf_puissant_ability"])
    assert isinstance(form, commands.Form) and form.validate is not None
    assert "Already taken: Puissant Athletics" in (
        form.validate({"ability": "Athletics"}) or ""
    )
    assert form.validate({"ability": "Brawl"}) is None
    picked = form.apply({"ability": "Brawl"})
    assert picked == commands.Picked(
        VirtueFlawInstance("vf_puissant_ability", {"ability": "brawl"})
    )
    assert len(tomas.virtues_flaws) == 2  # nothing taken


def test_a_virtue_without_a_choice_is_handed_back_at_once():
    saga, tomas = _tomas()
    chooser = virtue_forms.choose_virtue_flaw(saga, tomas, "Virtue", in_play=True)
    assert chooser.apply(BY_ID["vf_tough"]) == commands.Picked(
        VirtueFlawInstance("vf_tough", {})
    )
    assert tomas.virtues_flaws == []


# -- a lab's Illusion --


def test_an_illusion_offers_the_labs_own_virtues_by_name():
    lab = Laboratory(id="lab", covenant_id="cov", name="Tower")
    lab.virtues_flaws = [
        VirtueFlawInstance("labvf_spotless"),
        VirtueFlawInstance("labvf_lesser_illusion"),
    ]
    assert virtue_forms.illusion_options(lab) == [("Spotless", "Spotless")]
    assert virtue_forms.illusion_options(None) == []
