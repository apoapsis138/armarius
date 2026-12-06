"""A hedge caster's botch, and a galdraman's: Wizard's Twilight belongs to
the Order of Hermes alone (DE p. 228; Hedge Magic p. 10), so a hedge
tradition's answer is rolled at once; an infernalist may accept
Vituperation without the roll to avoid it (RoP: The Infernal p. 95), so
they are asked, as a magus is about Twilight."""

from __future__ import annotations

from collections.abc import Callable

from ars_magica_manager import table_rolls
from ars_magica_manager.commands import Form, Then
from ars_magica_manager.entered_dice import EnteringDice
from ars_magica_manager.forms import hedge_cast, warping_response
from ars_magica_manager.models import (
    Ability,
    Character,
    Characteristics,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import realm_warping
from ars_magica_manager.rules.xp import ability_xp


def _grete(*virtues: str) -> tuple[Saga, Character]:
    """Grete, a folk witch with Healing 4."""
    grete = Character(id="g", name="Grete", type="companion")
    grete.traditions = ["trad_folk_witches"]
    grete.virtues_flaws = [VirtueFlawInstance(v) for v in ("vf_the_gift", *virtues)]
    grete.characteristics = Characteristics(stamina=2)
    grete.abilities = [Ability("Healing", xp=ability_xp(4))]
    return Saga(id="s", name="S", current_year=1220, characters=[grete]), grete


def _botched(saga: Saga, grete: Character) -> object:
    """Cast Healing with 3 pawns of vis (more botch dice) on a stress die
    of 0, every botch die a zero."""
    values = {f.key: f.value for f in hedge_cast.fields(saga, grete)}
    # A Light Wound and its Corpus vis (Hedge Magic RE p. 38).
    grete.raw_vis = {"corpus": 3}
    values |= {"casting": "Healing", "level": 6, "vis": 3}
    return hedge_cast.cast(saga, grete, values, EnteringDice((0,) * 12))


def test_a_folk_witch_s_botch_is_not_asked_about() -> None:
    saga, grete = _grete()
    told = _botched(saga, grete)
    assert isinstance(told, list)
    assert grete.aging.warping_points >= 1


def test_an_infernalist_hedge_caster_is_asked_about_vituperation() -> None:
    saga, grete = _grete(realm_warping.FALSE_GIFT)
    then = _botched(saga, grete)
    assert isinstance(then, Then) and isinstance(then.step, Form)
    assert then.step.title == "Vituperation"
    values = {f.key: f.value for f in then.step.fields()}
    said = then.step.apply(values | {"answer": warping_response.ENTER})
    assert "The infernalist accepts Vituperation without the roll." in said


def test_a_hedge_botch_s_warping_is_taken_back_if_its_roll_isn_t_kept() -> None:
    """At a Session, a refused roll takes back the botch's Warping and
    asks nothing (table_rolls.unless_kept), as Cast a Spell's does."""
    saga, grete = _grete(realm_warping.FALSE_GIFT)
    taken: list[Callable[[], None]] = []
    token = table_rolls._taking_back.set(taken)
    try:
        _botched(saga, grete)
    finally:
        table_rolls._taking_back.reset(token)
    assert grete.aging.warping_points >= 1
    for take_back in taken:
        take_back()
    assert grete.aging.warping_points == 0
    assert [e.name for e in grete.diary] == ["Cast: Healing"]
