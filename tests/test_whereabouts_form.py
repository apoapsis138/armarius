"""More's Current Location (forms/whereabouts.py) at the core: the form
built for a magus, filled with a place of the saga and then a typed aura,
applied, and the aura his casting counts checked; and its refusal with no
character."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import commands, form_spec
from ars_magica_manager.forms import whereabouts
from ars_magica_manager.models import Character, Covenant, Neighbour, Saga
from ars_magica_manager.rules import realms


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


def _starts(saga: Saga, magus: Character) -> dict[str, Any]:
    """The form's fields' own values, built again."""
    form = whereabouts.where_form(saga, magus)
    assert isinstance(form, commands.Form)
    return {f.key: f.value for f in form.fields()}


def _saga() -> tuple[Saga, Character]:
    home = Covenant(id="c", saga_id="s", name="Rabenstein", aura=5)
    magus = Character(id="m", name="Leandro", type="magus", covenant_id="c")
    grove = Neighbour(
        id="g", name="The Grove", kind="place", realm="Faerie", details={"aura": 3}
    )
    saga = Saga(
        id="s", name="S", covenants=[home], characters=[magus], neighbours=[grove]
    )
    return saga, magus


def test_current_location_moves_him_to_a_place_then_home():
    saga, magus = _saga()
    form = whereabouts.where_form(saga, magus)
    assert isinstance(form, commands.Form)
    values, _ = _answer(form, {})
    assert values == {"where": "home"}  # place and aura hidden while at home
    said = _save(form, {"where": "place"})
    assert magus.away_place_id == "g" and magus.away_aura is None
    assert realms.present_aura(saga, magus) == (3, "Faerie")
    assert "a Faerie aura of 3" in said[0]
    # Built again, the form starts where he is.
    again = _starts(saga, magus)
    assert (again["where"], again["place"]) == ("place", "g")
    said = _save(whereabouts.where_form(saga, magus), {"where": "home"})
    assert not realms.away(magus) and said == ["Leandro is at home: Magic aura 5."]


def test_current_location_takes_a_typed_aura():
    saga, magus = _saga()
    saga.neighbours.clear()
    form = whereabouts.where_form(saga, magus)
    assert isinstance(form, commands.Form)
    options = [key for _, key in form.fields()[0].options]
    assert options == ["home", "typed"]  # no place of the saga to offer
    _save(form, {"where": "typed", "aura": 4, "realm": "Divine"})
    assert (magus.away_aura, magus.away_realm) == (4, "Divine")
    again = _starts(saga, magus)
    assert (again["where"], again["aura"], again["realm"]) == ("typed", 4, "Divine")


def test_current_location_needs_a_character():
    saga, _ = _saga()
    step = whereabouts.where_form(saga, None)
    assert isinstance(step, commands.Refuse) and step.why == "Choose a character first."
