"""The Year's Purchases (forms/covenant.py) at the core: a purchase added,
refused at no cost, edited and deleted through its section's ops."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import commands, form_spec
from ars_magica_manager.forms import covenant as covenant_forms
from ars_magica_manager.models import Covenant, Saga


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


def _saga() -> tuple[Saga, Covenant]:
    covenant = Covenant(id="c", saga_id="s", name="Rabenstein")
    saga = Saga(id="s", name="S", covenants=[covenant], current_season="Summer")
    return saga, covenant


def test_a_purchase_is_added_edited_and_deleted():
    saga, covenant = _saga()
    ops = covenant_forms.purchase_ops(saga, covenant)
    assert ops.add and ops.edit and ops.remove
    form = ops.add()
    assert isinstance(form, commands.Form) and form.title == "Add a Purchase"
    starts = {f.key: f.value for f in form.fields()}
    assert starts["season"] == "Summer" and starts["pounds"] is None
    _save(form, {"name": "A new roof", "pounds": "12.5", "note": "the hall"})
    [bought] = covenant.economics.purchases
    assert (bought.name, bought.pounds, bought.season) == ("A new roof", 12.5, "Summer")
    assert bought.id.startswith("purchase_")
    assert ops.rows() == ["A new roof"]
    edit = ops.edit(0)
    assert edit.title == "Edit A new roof"
    _save(edit, {"pounds": "20", "note": ""})
    assert (bought.pounds, bought.note) == (20.0, "")
    confirm = ops.remove(0)
    assert isinstance(confirm, commands.Confirm)
    confirm.apply()
    assert covenant.economics.purchases == []


def test_a_purchase_must_cost_something():
    saga, covenant = _saga()
    form = covenant_forms.purchase_form(saga, covenant, None)
    _, problem = _answer(form, {"name": "Gift", "pounds": "0"})
    assert problem == "A purchase costs something."
    assert covenant.economics.purchases == []
