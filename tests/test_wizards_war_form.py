"""More's War's End (forms/wizards_war.py) at the core: the form for a
Wizard's War on a Tribunal's docket, filled and applied, the case decided
and the Flambeau's House Acclaim earned; its refusal for a row that
isn't a war; and each outcome waiting until the war has got that far."""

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


def _problem(saga: Saga, rhine: Tribunal, outcome: str) -> str | None:
    form = wizards_war.end_form(saga, rhine, 0)
    assert isinstance(form, commands.Form)
    return _answer(form, {"outcome": outcome})[1]


def test_wars_end_waits_for_each_outcome_to_be_possible():
    """DE p. 21; HoH: Societates p. 22: declared on a full moon, the war
    begins at the next and lasts until the third."""
    saga, rhine, war = _saga()
    # Declared the second month of Summer 1223: begins the third month,
    # lasts until the first month of Autumn.
    war.filed_year, war.filed_season, war.month = 1223, "Summer", 2
    saga.current_year, saga.current_season = 1223, "Spring"
    # Before the declaration arrives nothing can end it.
    for outcome in wizards_war.OUTCOMES:
        assert "declaration" in (_problem(saga, rhine, outcome) or "")
    saga.current_season = "Summer"
    # The month to prepare: peace can be made, no one has fought or run out.
    assert _problem(saga, rhine, "peace") is None
    # It begins in the third month of the same season: a slaying fits.
    assert _problem(saga, rhine, "declarer_won") is None
    assert _problem(saga, rhine, "foe_won") is None
    refused = _problem(saga, rhine, "ran_out")
    assert refused and "the first month of Autumn 1223" in refused
    saga.current_season = "Autumn"
    assert _problem(saga, rhine, "ran_out") is None


def test_wars_end_opens_for_a_war_filed_in_the_sagas_own_season():
    saga, rhine, _ = _saga()  # filed Spring 1220, the saga's own season
    assert _problem(saga, rhine, "ran_out") is None


def test_wars_end_still_opens_for_a_war_with_no_month():
    saga, rhine, war = _saga()
    war.month = None
    assert _problem(saga, rhine, "ran_out") is None


def test_wars_end_refuses_a_row_that_is_not_a_war():
    saga, rhine, _ = _saga()
    for index in (1, 5):
        step = wizards_war.end_form(saga, rhine, index)
        assert isinstance(step, commands.Refuse)
        assert step.why == "Choose a Wizard's War on the docket first."
