"""A Tribunal's forms (forms/tribunal.py) at the core: the Grand
Tribunal's customs filling when it meets, a covenant's proxies, a case's
Wizard's War and spell-trace fields, deleting a past case, a ruling, a
treasury entry and a Diary entry, each through its Command."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import commands, form_spec
from ars_magica_manager.forms import tribunal as tribunal_forms
from ars_magica_manager.models import (
    CASE_DECIDED,
    Case,
    Covenant,
    Ruling,
    Saga,
    Tribunal,
)
from ars_magica_manager.rules import hermetic_law
from ars_magica_manager.tribunal_packages import grand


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


def _saga() -> tuple[Saga, Tribunal]:
    tribunal = Tribunal(id="t", name="Rhine", package="core")
    saga = Saga(
        id="s",
        name="S",
        current_year=1220,
        current_season="Spring",
        tribunals=[tribunal],
        covenants=[Covenant(id="c", saga_id="s", name="Fengheld", tribunal_id="t")],
    )
    return saga, tribunal


def test_choosing_the_grand_tribunals_customs_fills_when_and_where_it_meets():
    saga, _ = _saga()
    fields = {f.key: f for f in tribunal_forms.tribunal_fields(saga, None)}
    fills = fields["package"].fills
    assert fills is not None
    filled = fills({"package": grand.KEY})
    assert (filled["meets_every"], filled["meeting_place"]) == (33, "Durenmar")
    assert filled["next_year"] >= saga.current_year
    assert fills({"package": "core"}) == {}


def test_a_covenants_proxies_are_held_or_cleared_and_never_fewer_than_none():
    saga, tribunal = _saga()
    ops = tribunal_forms.roster_ops(saga, tribunal)
    assert ops.edit is not None
    form = ops.edit(0)
    assert isinstance(form, commands.Form) and form.title == "Proxies held by Fengheld"
    _, problem = _answer(form, {"proxies": "-1"})
    assert problem == "A covenant can't hold fewer than no proxies."
    _save(form, {"proxies": "3"})
    assert tribunal.proxies == {"c": 3}
    _save(ops.edit(0), {"proxies": "0"})
    assert tribunal.proxies == {}
    assert isinstance(ops.edit(1), commands.Refuse)  # the unnamed covenants


def test_a_war_asks_its_moon_and_service_and_a_charge_its_trace():
    saga, tribunal = _saga()
    ops = tribunal_forms.case_ops(saga, tribunal)
    assert ops.add is not None
    war = {"title": "Ulric v. Tancred", "kind": hermetic_law.WAR}
    values, problem = _answer(ops.add(), war | {"brought_by": "Ulric"})
    assert {"month", "served", "contested"} <= values.keys()
    assert "trace_level" not in values and "victim" not in values
    assert problem is not None and problem.startswith("A Wizard's War names")
    _save(ops.add(), war | {"brought_by": "Ulric", "against": "Tancred", "month": "2"})
    [declared] = tribunal.cases
    assert (declared.month, declared.served, declared.trace_level) == (
        2,
        "redcap",
        None,
    )
    charge = {"title": "Fengheld v. Arnhaven", "kind": hermetic_law.CHARGE}
    values, _ = _answer(ops.add(), charge)
    assert "month" not in values and "trace_duration" not in values
    values, problem = _answer(ops.add(), charge | {"trace_level": "0"})
    assert problem == "A spell's level is 1 or more."
    values, _ = _answer(ops.add(), charge | {"trace_level": "15"})
    assert {"trace_duration", "trace_ritual", "trace_months"} <= values.keys()


def test_deleting_a_past_case_loosens_the_rulings_that_cite_it():
    saga, tribunal = _saga()
    case = Case("Fengheld v. Arnhaven", status=CASE_DECIDED)
    tribunal.cases = [case]
    tribunal.rulings = [Ruling("Gild membership", case_id=case.id)]
    ops = tribunal_forms.past_case_ops(saga, tribunal)
    assert ops.remove is not None
    confirm = ops.remove(0)
    assert isinstance(confirm, commands.Confirm)
    assert confirm.question == "Delete the case Fengheld v. Arnhaven?"
    confirm.apply()
    assert tribunal.cases == [] and tribunal.rulings[0].case_id == ""


def test_a_ruling_is_added_and_edited_against_a_case():
    saga, tribunal = _saga()
    case = Case("Fengheld v. Arnhaven")
    tribunal.cases = [case]
    ops = tribunal_forms.code_ops(saga, tribunal)
    assert ops.add is not None and ops.edit is not None
    add = ops.add()
    assert isinstance(add, commands.Form)
    starts = {f.key: f.value for f in add.fields()}
    assert starts["year"] == 1220
    _save(
        add, {"title": "Gild membership", "says": "Gilds are open.", "case_id": case.id}
    )
    [ruling] = tribunal.rulings
    assert (ruling.title, ruling.year, ruling.case_id) == (
        "Gild membership",
        1220,
        case.id,
    )
    _save(ops.edit(0), {"case_id": None, "year": "1219"})
    assert (ruling.year, ruling.case_id) == (1219, "")


def test_a_treasury_entry_must_be_for_something():
    _, tribunal = _saga()
    ops = tribunal_forms.treasury_ops(tribunal)
    assert ops.add is not None
    menu = ops.add()
    assert isinstance(menu, commands.Choose)
    assert "fine" in [c.value for c in menu.choices()]
    form = menu.apply("fine")
    _, problem = _answer(form, {"who": "Arnhaven", "amount": "0"})
    assert problem == "Say how much: an amount can't be nothing."
    _save(form, {"who": "Arnhaven", "amount": "5", "art": "Vim"})
    [fine] = tribunal.treasury
    assert (fine.kind, fine.who, fine.amount, fine.art) == (
        "fine",
        "Arnhaven",
        5.0,
        "Vim",
    )


def test_a_diary_entry_is_added_dated_now_and_edited():
    saga, tribunal = _saga()
    ops = tribunal_forms.diary_ops(saga, tribunal)
    assert ops.add is not None and ops.edit is not None
    add = ops.add()
    assert isinstance(add, commands.Form)
    starts = {f.key: f.value for f in add.fields()}
    assert (starts["year"], starts["season"]) == (1220, "Spring")
    _save(add, {"title": "The Tribunal of 1220", "margin": "23 votes"})
    [entry] = tribunal.diary
    assert (entry.year, entry.season, entry.margin) == (1220, "Spring", "23 votes")
    _save(ops.edit(0), {"season": None, "details": "A quiet meeting."})
    assert (entry.season, entry.details) == ("", "A quiet meeting.")
    assert ops.rows() == ["The Tribunal of 1220"]
