"""An Enchanted Devices list without a front-end: Add, Edit and Delete of
a device and its effects, the component and Shape & Material lists inside
the device form, Instill an Effect and Use a Charge."""

from __future__ import annotations

from typing import Any

import pytest
from support import strip_markup

from ars_magica_manager import commands, form_spec
from ars_magica_manager.forms import device as device_forms
from ars_magica_manager.models import (
    CHARGED,
    INVESTED,
    LESSER,
    Character,
    Covenant,
    DeviceComponent,
    EnchantedDevice,
    InstilledEffect,
    Saga,
    ShapeMaterialBonus,
)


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


def _live(form: Any, typed: dict[str, Any]) -> str:
    values, _problem = _answer(form, typed)
    return strip_markup(form.live(values))


def _field(form: Any, key: str) -> form_spec.DialogField:
    return next(f for f in form.fields() if f.key == key)


def _saga(*devices: EnchantedDevice) -> Saga:
    return Saga(
        id="s",
        name="S",
        covenants=[Covenant(id="cov1", saga_id="s", name="Keep")],
        characters=[Character(id="mag1", name="Leandro", type="magus")],
        enchanted_devices=list(devices),
    )


def _device(**kwargs: Any) -> EnchantedDevice:
    return EnchantedDevice(
        id=kwargs.pop("id", "d1"),
        name=kwargs.pop("name", "Wand"),
        holder_kind="character",
        holder_id="mag1",
        **kwargs,
    )


def _ops(saga: Saga) -> Any:
    """The holder's device list's Add, Edit and Delete (each there)."""
    return device_forms.device_ops(saga, "character", "mag1")


def test_a_device_is_added_with_a_component_and_a_bonus_from_its_lists():
    saga = _saga()
    form = _ops(saga).add()
    assert form.title == "Add an Enchanted Device"
    components = _field(form, "components").items
    assert components is not None
    step = components.entry(None)
    assert step.title == "Add a component"
    assert step.save_label == "Add"
    assert _live(step, {"material": "silver", "size": "small"}) == (
        "Capacity: 12 pawns"
    )
    staff = _save(step, {"description": "oak staff", "material": "wood"})
    assert staff == commands.Picked(DeviceComponent("oak staff", "wood", "small"))
    assert components.entry(staff.value).title == "Edit a component"

    bonuses = _field(form, "bonuses").items
    assert bonuses is not None
    step = bonuses.entry(None)
    assert step.title == "Add a Shape & Material bonus"
    chosen = ShapeMaterialBonus(4, "project bolt or other missile", "Wand/Staff")
    catalog = _field(step, "catalog")
    assert catalog.fills is not None
    assert catalog.fills({"catalog": None}) == {}
    filled = catalog.fills({"catalog": chosen})
    assert filled == {
        "bonus": 4,
        "applies_to": "project bolt or other missile",
        "shape": "Wand/Staff",
    }
    wand = _save(step, filled)
    assert wand == commands.Picked(chosen)
    assert bonuses.entry(chosen).title == "Edit a Shape & Material bonus"

    typed = {
        "name": "Staff of Flames",
        "type": INVESTED,
        "holder": "character:mag1",
        "components": [staff.value],
        "bonuses": [chosen],
    }
    assert _live(form, typed) == "Capacity: 4 pawns (wood x small = 2 x 2)"
    _save(form, typed)
    [device] = saga.enchanted_devices
    assert (device.name, device.id, device.holder_id) == (
        "Staff of Flames",
        "staff_of_flames",
        "mag1",
    )
    assert (device.components, device.bonuses) == ([staff.value], [chosen])
    assert _ops(saga).rows() == ["Staff of Flames"]


def test_a_talismans_attunement_keeps_the_season_and_year_it_was_gained():
    saga = _saga(_device(type=INVESTED, talisman=True))
    form = _ops(saga).edit(0)
    attunements = _field(form, "attunements").items
    assert attunements is not None
    step = attunements.entry(None)
    assert step.title == "Add an attunement"
    picked = _save(step, {"bonus": 3, "applies_to": "Ignem", "shape": "Ruby"})
    gained = picked.value
    assert (gained.season, gained.year) == (saga.current_season, saga.current_year)
    _save(form, {"attunements": [gained]})
    assert saga.enchanted_devices[0].attunements == [gained]


def test_a_charged_items_live_line_counts_its_charges():
    device = _device(type=CHARGED, effects=[InstilledEffect(id="e1", level=10)])
    form = _ops(_saga(device)).edit(0)
    assert _live(form, {}) == (
        "Charges: worked out once it has a Lab Total and its effect"
    )
    assert _live(form, {"lab_total": 25}) == "Charges: at most 3 from its Lab Total"


def test_an_invested_devices_live_line_counts_the_pawns_its_effects_use():
    device = _device(
        type=INVESTED,
        capacity_override=10,
        effects=[InstilledEffect(id="e1", name="Pilum", level=10)],
    )
    live = _live(_ops(_saga(device)).edit(0), {})
    assert live.startswith("Capacity: 10")
    assert "; its effects use 1" in live


def test_the_device_form_refuses_figures_out_of_range():
    device = _device(
        type=INVESTED, effects=[InstilledEffect(id="a"), InstilledEffect(id="b")]
    )
    form = _ops(_saga(device)).edit(0)
    _values, problem = _answer(form, {"type": LESSER})
    assert problem == (
        "A Lesser Enchantment has exactly one effect: remove the others before "
        "changing its type."
    )
    _values, problem = _answer(form, {"capacity_override": -1})
    assert problem == "Capacity can't be negative."
    charged = _ops(_saga(_device(type=CHARGED))).edit(0)
    _values, problem = _answer(charged, {"objects": 0})
    assert problem == "Objects must be at least 1."
    _values, problem = _answer(charged, {"charges_made": 2, "charges_left": 3})
    assert problem == "Charges left can't be more than charges made."
    _values, problem = _answer(charged, {"charges_made": 3, "charges_left": 3})
    assert problem is None


def test_editing_a_device_puts_the_edited_copy_in_its_place():
    device = _device(
        type=INVESTED,
        maker_name="Old Tomas",
        effects=[InstilledEffect(id="e1", name="Pilum")],
    )
    saga = _saga(device)
    form = _ops(saga).edit(0)
    assert form.title == "Edit an Enchanted Device"
    # An Edit that clears the maker's name.
    _save(form, {"name": "Rod", "maker_name": ""})
    [edited] = saga.enchanted_devices
    assert edited is not device
    assert (edited.name, edited.maker_name) == ("Rod", "")
    assert edited.effects == device.effects


def test_an_effect_is_edited_through_its_own_row():
    effect = InstilledEffect(id="e1", name="Pilum", level=20)
    device = _device(type=INVESTED, pawns_opened=1, effects=[effect])
    saga = _saga(device)
    ops = _ops(saga)
    assert ops.rows() == ["Wand", "Pilum"]
    form = ops.edit(1)
    assert form.title == "Edit an Effect of Wand"
    live = _live(form, {"penetration": 10})
    assert live.startswith("Modified level: 25 = 20 + 5 (Pen 10)")
    assert live.endswith("More than the 1 pawns opened.")
    _values, problem = _answer(form, {"penetration": 3})
    assert problem == (
        "Penetration must be a whole even number (+1 level per 2 points)."
    )
    _values, problem = _answer(form, {"vis_override": -1})
    assert problem == "Vis can't be negative."
    _values, problem = _answer(form, {"requisites": "Rego Magic"})
    assert problem == "Requisites must be Arts (e.g. Rego, Corpus), not Magic."
    _save(form, {"name": "Pilum of Fire"})
    [edited] = device.effects
    assert edited is not effect
    assert (edited.id, edited.name) == ("e1", "Pilum of Fire")


def test_an_effects_old_requisites_note_doesnt_block_an_edit():
    # Saved before requisites had to be Arts: kept as typed until changed.
    effect = InstilledEffect(id="e1", name="Pilum", requisites="Rego (motion)")
    device = _device(type=INVESTED, pawns_opened=1, effects=[effect])
    form = _ops(_saga(device)).edit(1)
    _save(form, {"name": "Pilum of Fire"})
    assert device.effects[0].requisites == "Rego (motion)"
    _values, problem = _answer(form, {"requisites": "Rego (for the motion)"})
    assert problem is not None


def _live_while_typing(form: Any, typed: dict[str, Any]) -> str:
    fields = form.fields()
    raw = {f.key: f.value for f in fields} | typed
    values = form_spec.current_values(fields, lambda f: raw[f.key])
    return strip_markup(form.live(values))


@pytest.mark.parametrize(
    ("typed", "start"),
    [
        ({"level": "", "penetration": "10"}, "Modified level: 5 = 0 + 5 (Pen 10)"),
        ({"level": "-", "penetration": "10"}, "Modified level: 5 = 0 + 5 (Pen 10)"),
        ({"level": "20", "penetration": ""}, "Modified level: 20;"),
    ],
)
def test_an_effects_live_line_reads_a_blank_number_as_0_while_typing(
    typed: dict[str, Any], start: str
) -> None:
    effect = InstilledEffect(id="e1", name="Pilum", level=20)
    device = _device(type=INVESTED, pawns_opened=1, effects=[effect])
    form = _ops(_saga(device)).edit(1)
    assert _live_while_typing(form, typed).startswith(start)


def test_a_charged_items_effect_shows_no_vis_or_pawns():
    effect = InstilledEffect(id="e1", name="Pilum", level=10)
    form = _ops(_saga(_device(type=CHARGED, effects=[effect]))).edit(1)
    assert _live(form, {}) == "Modified level: 10"


def test_delete_asks_about_the_device_and_its_effects_or_one_effect():
    pilum = InstilledEffect(id="e1", name="Pilum")
    ward = InstilledEffect(id="e2", name="Ward", linked_trigger=True, linked_to="e1")
    device = _device(type=INVESTED, effects=[pilum, ward])
    saga = _saga(device)
    ops = _ops(saga)
    confirm = ops.remove(0)
    assert isinstance(confirm, commands.Confirm)
    assert confirm.question == "Delete Wand and its 2 effects?"
    confirm = ops.remove(1)
    assert confirm.question == "Delete Pilum from Wand?"
    confirm.apply()
    assert device.effects == [ward]
    assert ward.linked_to == ""  # what it triggered is unlinked
    ops.remove(0).apply()
    assert saga.enchanted_devices == []
    assert ops.rows() == []


def test_delete_names_a_device_with_one_effect_or_none():
    assert (
        device_forms.remove_question(_device(effects=[InstilledEffect(id="e")]), None)
        == "Delete Wand and its 1 effect?"
    )
    assert device_forms.remove_question(_device(), None) == "Delete Wand?"


def test_instill_adds_an_effect_unless_the_device_has_its_one():
    invested = _device(id="d1", name="Wand", type=INVESTED)
    lesser = _device(
        id="d2", name="Ring", type=LESSER, effects=[InstilledEffect(id="e1")]
    )
    saga = _saga(invested, lesser)
    form = device_forms.instill(saga, "character", "mag1", 0)
    assert isinstance(form, commands.Form)
    assert form.title == "Instill an Effect in Wand"
    _save(form, {"name": "Pilum", "level": 10})
    [effect] = invested.effects
    assert (effect.name, effect.level) == ("Pilum", 10)
    assert effect.id
    refused = device_forms.instill(saga, "character", "mag1", 2)
    assert isinstance(refused, commands.Refuse)
    assert refused.why == "Ring is a Lesser Enchantment and already has its effect."


def test_use_a_charge_takes_one_off_after_asking():
    potion = _device(
        type=CHARGED, charges_made=2, charges_left=2, effects=[InstilledEffect(id="e")]
    )
    saga = _saga(potion)

    def use(row: int) -> Any:
        return device_forms.use_charge(saga, "character", "mag1", row)

    confirm = use(0)
    assert isinstance(confirm, commands.Confirm)
    assert confirm.question == "Use a charge of Wand? It has 2 left."
    assert confirm.apply() == commands.notes("Wand: 1 charge left.")
    assert potion.charges_left == 1
    use(0).apply()
    refused = use(0)
    assert isinstance(refused, commands.Refuse)
    assert refused.why == "Wand has no charges left."
    # Its effect's row, or a device that isn't charged, has none to use.
    assert use(1).why == "Only a Charged Item has charges to use."
