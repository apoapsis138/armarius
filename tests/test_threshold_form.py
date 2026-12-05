"""More's Cross the Threshold (forms/threshold.py) at the core: the form
built for a Faerie place, its live line, filled and applied, the attempt
written in the place's Diary; and its refusal for a place with no Faerie
aura."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import commands, form_spec, place_events
from ars_magica_manager.forms import threshold
from ars_magica_manager.models import Character, Neighbour, Saga
from ars_magica_manager.rules import faerie_threshold as ft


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


def _saga() -> tuple[Saga, Neighbour]:
    """Goat Hill, Faerie aura 5 (RoP: Faerie p. 21's strength 24), and
    Branoic to lead the crossing."""
    hill = Neighbour(
        id="h", name="Goat Hill", kind="place", realm="Faerie", details={"aura": 5}
    )
    branoic = Character(id="b", name="Branoic", type="companion")
    saga = Saga(
        id="s",
        name="S",
        neighbours=[hill],
        characters=[branoic],
        books_in_play=["RoP:F"],
    )
    return saga, hill


def test_crossing_says_its_points_live_and_writes_the_attempt():
    saga, hill = _saga()
    form = threshold.threshold_form(saga, hill)
    assert isinstance(form, commands.Form) and form.save_label == "Try"
    values, _ = _answer(form, {})
    assert values["level"] == "0" and values["focal"] is None
    assert form.live is not None
    assert (
        form.live(values) == "0 Threshold points against a strength of 24: not enough."
    )
    wedding = next(k for k in ft.LIFE_CHANGES if "religious" in k)
    confluence = next(k for k in ft.BORDERS if k.startswith("Minor"))
    typed = {"focal": "b", "life_change": wedding, "border": confluence}
    values, _ = _answer(form, typed)
    assert form.live(values).endswith("against a strength of 24: the Threshold comes.")
    said = _save(form, typed)
    assert "the Threshold comes" in said[0]
    (entry,) = place_events.diary(hill)
    assert entry.get("text", "").startswith("Cross the Threshold: 24 Threshold points")


def test_crossing_that_falls_short_waits_for_the_next_moonrise():
    saga, hill = _saga()
    said = _save(threshold.threshold_form(saga, hill), {"lost": True})
    assert "the Threshold doesn't come" in said[0]
    assert "next moonrise" in place_events.diary(hill)[-1].get("text", "")


def test_crossing_needs_a_faerie_place():
    saga, hill = _saga()
    hill.realm = "Magic"
    for place in (hill, None):
        step = threshold.threshold_form(saga, place)
        assert isinstance(step, commands.Refuse)
        assert step.why == "Choose a place with a Faerie aura first."
