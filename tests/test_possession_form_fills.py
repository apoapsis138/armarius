"""A covenant's possession form at the core: a book weapon or armor
Material chosen fills in its figures (and armor's Type refills them), the
weapon saved; and a vis source's form asks the Place it is gathered at,
before its Location note."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import commands, form_spec
from ars_magica_manager.forms import possession as possession_forms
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


def _covenant() -> tuple[Saga, Covenant]:
    covenant = Covenant(id="c", saga_id="s", name="Fengheld")
    return Saga(id="s", name="S", covenants=[covenant]), covenant


def _fields(form: commands.Form) -> dict[str, form_spec.DialogField]:
    return {f.key: f for f in form.fields()}


def _held(form: commands.Form) -> dict[str, Any]:
    """The form's boxes as they open, unparsed."""
    return {f.key: f.value for f in form.fields()}


def test_a_book_weapon_fills_its_figures_and_is_saved():
    saga, covenant = _covenant()
    form = possession_forms.covenant_possession_form(saga, covenant, "weapon", None)
    book = _fields(form)["gear_id"]
    assert book.fills is not None
    assert ("Long Sword (Single Weapon)", "weapon_long_sword") in book.options
    # What the boxes hold as the choice is made: the name is still blank.
    held = _held(form) | {"gear_id": "weapon_long_sword"}
    filled = book.fills(held)
    assert (filled["name"], filled["weapon_attack"], filled["load"]) == (
        "Long Sword",
        4,
        1,
    )
    values, problem = _answer(form, {"gear_id": "weapon_long_sword", **filled})
    assert problem is None
    form.apply(values)
    (sword,) = covenant.possessions
    assert (sword.kind, sword.name, sword.gear_id) == (
        "weapon",
        "Long Sword",
        "weapon_long_sword",
    )


def test_an_armor_material_fills_partial_or_full_figures():
    saga, covenant = _covenant()
    form = possession_forms.covenant_possession_form(saga, covenant, "armor", None)
    fields = _fields(form)
    book, kind = fields["gear_id"], fields["gear_type"]
    assert book.fills is not None and kind.fills is not None
    held = _held(form) | {"gear_id": "armor_chain_mail"}
    partial = book.fills(held | {"gear_type": "Partial armor"})
    full = book.fills(held | {"gear_type": "Full armor"})
    assert (partial["armor_protection"], full["armor_protection"]) == (6, 9)
    # Choosing the Type afterwards refills the same figures.
    assert kind.fills(held | {"gear_type": "Full armor"}) == full


def test_a_vis_source_asks_where_it_is_gathered_before_its_location():
    saga, covenant = _covenant()
    form = possession_forms.covenant_possession_form(saga, covenant, "vis_source", None)
    keys = [f.key for f in form.fields()]
    assert "where" in keys and "location" in keys
    assert keys.index("where") == keys.index("location") - 1
