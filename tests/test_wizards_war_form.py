"""More's War's End (forms/wizards_war.py) at the core: the form for a
Wizard's War on a Tribunal's docket, filled and applied, the case decided
and the Flambeau's House Acclaim earned; and its refusal for a row that
isn't a war."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import commands, form_spec
from ars_magica_manager.forms import wizards_war
from ars_magica_manager.models import Case, Character, Saga, ScoredTrait, Tribunal
from ars_magica_manager.rules import acclaim as ac
from ars_magica_manager.rules import hermetic_law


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


def _saga() -> tuple[Saga, Tribunal, Case]:
    """Ignatius of Flambeau's war on Tytus, a Liar of 3, on the Rhine's
    docket beside a charge that isn't a war."""
    ignatius = Character(id="f", name="Ignatius", type="magus")
    ignatius.hermetic.house = ac.FLAMBEAU
    tytus = Character(id="t", name="Tytus", type="magus")
    tytus.reputations = [ScoredTrait("Liar", 3), ScoredTrait("Wise", 1)]
    war = Case(
        "Ignatius on Tytus",
        kind=hermetic_law.WAR,
        brought_by="Ignatius",
        against="Tytus",
        filed_year=1220,
        filed_season="Spring",
        month=1,
    )
    charge = Case("A charge of scrying", brought_by="Tytus", against="Ignatius")
    rhine = Tribunal(id="rh", name="Rhine", cases=[war, charge])
    saga = Saga(id="s", name="S", characters=[ignatius, tytus], tribunals=[rhine])
    return saga, rhine, war


def test_wars_end_asks_the_flambeaus_acclaim_and_records_the_win():
    saga, rhine, war = _saga()
    assert wizards_war.is_war(rhine, 0) and not wizards_war.is_war(rhine, 1)
    form = wizards_war.end_form(saga, rhine, 0)
    assert isinstance(form, commands.Form)
    assert form.title == "War's End: Ignatius on Tytus"
    fields = {f.key: f for f in form.fields()}
    # Only the Flambeau keeps House Acclaim, so only they are asked about it.
    assert "declarer_brave" in fields and "foe_brave" not in fields
    assert fields["declarer_foe_reputation"].value == 3  # Tytus's highest
    said = _save(
        form,
        {"outcome": "declarer_won", "account": "Fire at dawn", "declarer_brave": 2},
    )
    assert war.status == "decided"
    assert war.outcome == "The declarer slew their foe: Fire at dawn"
    held = ac.acclaim_of(saga.characters[0])
    assert held is not None and (held.score, held.deeds) == (1, 3)
    assert any("won the war" in line for line in said)
    assert rhine.diary[-1].title == "War's End: Ignatius on Tytus"
    assert saga.characters[1].diary[-1].details.splitlines()[-2] == "Fire at dawn"


def test_wars_end_refuses_a_row_that_is_not_a_war():
    saga, rhine, _ = _saga()
    for index in (1, 5):
        step = wizards_war.end_form(saga, rhine, index)
        assert isinstance(step, commands.Refuse)
        assert step.why == "Choose a Wizard's War on the docket first."
