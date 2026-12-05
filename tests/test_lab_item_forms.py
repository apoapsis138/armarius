"""A laboratory's Magic Items list without a front-end: adding what an
effect gives the lab (points by its level, or a Virtue it duplicates),
editing how the item is installed, and removing it."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import commands, form_spec
from ars_magica_manager.forms import lab_item as item_forms
from ars_magica_manager.forms.virtue import lab_needs_input
from ars_magica_manager.models import (
    FEATURE_VIRTUE_POINTS,
    ITEM_SIZE_PARAM,
    VERY_LARGE,
    EnchantedDevice,
    InstilledEffect,
    LabCharacteristicGrant,
    Laboratory,
    LabSpecialtyGrant,
    Saga,
)
from ars_magica_manager.rules import lab_items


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


def _refusal(form: Any, typed: dict[str, Any]) -> str | None:
    return _answer(form, typed)[1]


def _saga(level: int = 20) -> tuple[Saga, Laboratory]:
    lab = Laboratory(id="lab", covenant_id=None, name="Crucible")
    device = EnchantedDevice(
        id="lectern",
        name="Rowan Lectern",
        holder_kind="laboratory",
        holder_id="lab",
        effects=[InstilledEffect(id="e1", name="Steady Page", level=level)],
    )
    return Saga(id="s", name="S", laboratories=[lab], enchanted_devices=[device]), lab


def _ops(saga: Saga, lab: Laboratory) -> Any:
    """The lab's Magic Items' Add, Edit and Delete (each there)."""
    return item_forms.item_ops(saga, lab)


EFFECT = item_forms.effect_value("lectern", "e1")


def test_an_effects_level_buys_specialization_and_characteristic_points():
    saga, lab = _saga(level=30)
    first = _ops(saga, lab).add()
    assert first.title == "Add a Magic Item"
    assert first.save_label == "Next"
    second = _save(first, {"effect": EFFECT, "gives": item_forms.POINTS})
    assert second.title == "Add a Magic Item"
    assert lab.item_benefits == []  # nothing until the last step is saved
    assert _refusal(second, {}) == (
        "Choose at least one Specialization or Characteristic."
    )
    assert _refusal(second, {"specialization0": "Texts"}) == (
        "Give Texts 1 point or more."
    )
    assert (
        _refusal(
            second,
            {
                "specialization0": "Texts",
                "specialization_points0": 1,
                "specialization1": "Texts",
                "specialization_points1": 1,
            },
        )
        == "Name each Specialization or Characteristic once."
    )
    assert _refusal(
        second, {"specialization0": "Texts", "specialization_points0": 4}
    ) == (
        "These points need a level 40 effect (10 levels a Specialization point, "
        "20 a Characteristic point); this one is level 30."
    )
    _save(
        second,
        {
            "specialization0": "Texts",
            "specialization_points0": 1,
            "characteristic0": "health",
            "characteristic_points0": 1,
        },
    )
    [benefit] = lab.item_benefits
    assert (benefit.device_id, benefit.effect_id, benefit.name) == (
        "lectern",
        "e1",
        "Rowan Lectern",
    )
    assert benefit.specializations == [LabSpecialtyGrant("Texts", 1)]
    assert benefit.characteristics == [LabCharacteristicGrant("health", 1)]
    host = lab_items.item_virtue(lab, "lectern")
    assert host is not None and host.id == benefit.virtue_id
    assert host.vf_id == lab_items.MAGIC_ITEM
    assert _ops(saga, lab).rows() == ["Rowan Lectern: Steady Page"]


def _points(saga: Saga, lab: Laboratory, installed: str = item_forms.ITEM) -> None:
    second = _save(
        _ops(saga, lab).add(),
        {"effect": EFFECT, "installed": installed, "gives": item_forms.POINTS},
    )
    _save(second, {"specialization0": "Texts", "specialization_points0": 1})


def test_editing_an_item_keeps_how_it_is_installed_until_changed():
    saga, lab = _saga()
    _points(saga, lab, item_forms.LARGE)
    [benefit] = lab.item_benefits
    host = lab_items.item_virtue(lab, "lectern")
    assert host is not None and host.params[ITEM_SIZE_PARAM] == VERY_LARGE
    first = _ops(saga, lab).edit(0)
    assert first.title == "Edit a Magic Item"
    values, _problem = _answer(first, {})
    assert (values["installed"], values["gives"]) == (
        item_forms.LARGE,
        item_forms.POINTS,
    )
    second = _save(first, {"installed": item_forms.ENCHANTMENT})
    assert second.save_label == "Save"
    # The points the item gives already are the form's.
    assert _answer(second, {})[0]["specialization0"] == "Texts"
    _save(second, {})
    assert lab.item_benefits == [benefit]
    assert host.vf_id == lab_items.ENCHANTMENT
    assert ITEM_SIZE_PARAM not in host.params


def _virtue_choice(choose: commands.Choose, needs_input: bool) -> Any:
    return next(
        c.value for c in choose.choices() if lab_needs_input(c.value) == needs_input
    )


def test_an_effect_may_grant_a_laboratory_virtue_it_duplicates():
    saga, lab = _saga()
    choose = _save(_ops(saga, lab).add(), {"effect": EFFECT})
    assert isinstance(choose, commands.Choose)
    assert choose.title == "Add a Magic Item: the Virtue or Flaw it duplicates"
    offered = [c.value.id for c in choose.choices()]
    assert offered
    assert not set(offered) & set(FEATURE_VIRTUE_POINTS)
    assert lab_items.MAGIC_ITEM not in offered
    entry = _virtue_choice(choose, needs_input=False)
    assert choose.apply(entry) is None
    [benefit] = lab.item_benefits
    granted = next(vf for vf in lab.virtues_flaws if vf.id == benefit.granted_id)
    assert granted.vf_id == entry.id
    # The lab has it now, and the picker says so.
    again = _save(_ops(saga, lab).edit(0), {})
    row = next(c for c in again.choices() if c.value.id == entry.id)
    assert "(the lab has it already)" in row.label


def test_a_virtue_that_names_something_asks_for_it_first():
    saga, lab = _saga()
    choose = _save(_ops(saga, lab).add(), {"effect": EFFECT})
    entry = _virtue_choice(choose, needs_input=True)
    form = choose.apply(entry)
    assert isinstance(form, commands.Form)
    assert lab.item_benefits == []
    [named] = form.fields()
    assert named.options
    _label, chosen = named.options[0]
    form.apply({named.key: chosen})
    [benefit] = lab.item_benefits
    granted = next(vf for vf in lab.virtues_flaws if vf.id == benefit.granted_id)
    assert granted.vf_id == entry.id
    assert granted.params == {named.key: chosen}


def test_changing_a_granted_virtue_to_points_takes_the_virtue_away():
    saga, lab = _saga()
    choose = _save(_ops(saga, lab).add(), {"effect": EFFECT})
    choose.apply(_virtue_choice(choose, needs_input=False))
    [benefit] = lab.item_benefits
    granted = benefit.granted_id
    second = _save(_ops(saga, lab).edit(0), {"gives": item_forms.POINTS})
    # The form starts blank: the item gave a Virtue, not points.
    assert _answer(second, {})[0]["specialization0"] is None
    _save(second, {"specialization0": "Texts", "specialization_points0": 1})
    assert benefit.granted_id is None
    assert all(vf.id != granted for vf in lab.virtues_flaws)


def test_adding_an_item_is_refused_with_no_device_kept_in_the_lab():
    lab = Laboratory(id="lab", covenant_id=None, name="Crucible")
    refused = _ops(Saga(id="s", name="S", laboratories=[lab]), lab).add()
    assert isinstance(refused, commands.Refuse)
    assert refused.why.startswith("No enchanted device with an effect is kept")


def test_removing_an_item_keeps_the_device():
    saga, lab = _saga()
    _points(saga, lab)
    confirm = _ops(saga, lab).remove(0)
    assert isinstance(confirm, commands.Confirm)
    assert confirm.question == (
        "Remove what Rowan Lectern gives the laboratory? The device itself stays."
    )
    confirm.apply()
    assert lab.item_benefits == []
    assert lab_items.item_virtue(lab, "lectern") is None
    assert [d.id for d in saga.enchanted_devices] == ["lectern"]


def test_removing_an_item_that_grants_a_virtue_says_so():
    saga, lab = _saga()
    choose = _save(_ops(saga, lab).add(), {"effect": EFFECT})
    choose.apply(_virtue_choice(choose, needs_input=False))
    question = _ops(saga, lab).remove(0).question
    assert "gives the laboratory and the Virtue it grants?" in question
