"""Magic saves as the worker it replaces (Covenants pp. 66-67; DE p. 195):
each covenant device's "work it does" chooses the limit its pound a
magnitude falls under, and Rituals keep a line of their own."""

from __future__ import annotations

import pytest

from ars_magica_manager import economics as eco
from ars_magica_manager import shapes
from ars_magica_manager.forms import covenant as covenant_forms
from ars_magica_manager.models import (
    DEVICE_WORK_KINDS,
    Covenant,
    DeviceWork,
    Economics,
    EnchantedDevice,
    Inhabitant,
    InstilledEffect,
    Saga,
)


def _covenant(turb: int = 100) -> tuple[Saga, Covenant]:
    """`turb` points of inhabitants: at 100, Provisions 50 (a craft's cap
    10, the laborers' half 25) and Consumables 20 (a craft's cap 4)."""
    covenant = Covenant(id="cov1", saga_id="s", name="Dammerstein")
    covenant.inhabitants = [Inhabitant(id="t", kind="turb", name="Turb", quantity=turb)]
    saga = Saga(
        id="s", name="Saga", current_year=1220, covenants=[covenant], characters=[]
    )
    return saga, covenant


def _device(saga: Saga, device_id: str, level: int, holder: str = "cov1") -> None:
    saga.enchanted_devices.append(
        EnchantedDevice(
            device_id,
            device_id.title(),
            holder_kind="covenant",
            holder_id=holder,
            effects=[InstilledEffect("e-" + device_id, "Effect", level=level)],
        )
    )


def _baker(skill: int) -> Inhabitant:
    return Inhabitant(
        id="baker",
        kind="craftsperson",
        name="Gerlind",
        field_of_work="Provisions",
        skill_value=skill,
        rare=True,
        responsibility="Baker",
    )


def _magic(saga: Saga, covenant: Covenant) -> eco.Row:
    return next(r for r in eco.summarize(saga, covenant).savings if r.key == "magic")


def test_a_craft_device_shares_its_craft_s_cap_with_the_craftspeople():
    saga, covenant = _covenant()
    covenant.inhabitants.append(_baker(6))  # a rare baker saves 6
    _device(saga, "oven", 30)  # 6 magnitudes, 6 pounds
    covenant.economics.device_work = {
        "oven": DeviceWork("craft", field_of_work="Provisions", craft="baker")
    }
    # 102 points: Provisions 51, the craft's cap 10 (20%, rounded down);
    # the baker's 6 leave the oven 4 (Covenants pp. 66-67, "per craft").
    row = _magic(saga, covenant)
    assert row.savings == 4
    assert "Oven, 6 magnitude(s)" in row.basis
    assert "over the Baker craft's cap" in row.basis


def test_a_craft_device_alone_in_its_craft_saves_up_to_the_cap():
    saga, covenant = _covenant()
    _device(saga, "oven", 60)  # 12 magnitudes
    _device(saga, "mill", 20)  # 4 magnitudes
    covenant.economics.device_work = {
        "oven": DeviceWork("craft", field_of_work="Provisions"),
        # A craft the covenant no longer has: still that craft's cap.
        "mill": DeviceWork("craft", field_of_work="Provisions", craft="miller"),
    }
    # Each craft saves at most 20% of Provisions 50: the oven 10 of its
    # 12, the mill its 4.
    assert _magic(saga, covenant).savings == 14


def test_a_direct_saving_stops_at_the_category_s_cost():
    saga, covenant = _covenant(turb=10)  # Consumables 2
    _device(saga, "hearth", 20)  # 4 magnitudes
    covenant.economics.device_work = {
        "hearth": DeviceWork("direct", saves="Consumables")
    }
    row = _magic(saga, covenant)
    assert row.savings == 2
    assert "over the Consumables cost" in row.basis


def test_each_device_s_line_names_its_work_s_limit():
    saga, covenant = _covenant()
    _device(saga, "plough", 20)
    covenant.economics.device_work = {"plough": DeviceWork("labor")}
    assert (
        "Plough, 4 magnitude(s), within half the Provisions with the laborers"
        in _magic(saga, covenant).basis
    )


def test_a_cut_by_what_the_row_has_left_names_the_row():
    saga, covenant = _covenant()  # Provisions 50, the laborers' half 25
    _device(saga, "plough", 125)  # 25 magnitudes, the whole half
    _device(saga, "granary", 150)  # 30 magnitudes, the cost 50 leaves 25
    covenant.economics.device_work = {
        "plough": DeviceWork("labor"),
        "granary": DeviceWork("direct", saves="Provisions"),
    }
    row = _magic(saga, covenant)
    assert row.savings == 50
    assert "over what is left of the Provisions cost" in row.basis
    assert "over the Provisions cost" not in row.basis


def test_a_craft_device_s_room_follows_the_halved_craftspeople(
    monkeypatch: pytest.MonkeyPatch,
):
    # At a Prevailing Loyalty of -6 the baker saves half, so the cap the
    # baker no longer fills is the oven's.
    monkeypatch.setattr(eco.inh, "prevailing_loyalty", lambda _s, _c: -6)
    saga, covenant = _covenant()
    covenant.inhabitants.append(_baker(10))  # worth 10, the cap 10
    _device(saga, "oven", 30)  # 6 magnitudes
    covenant.economics.device_work = {
        "oven": DeviceWork("craft", field_of_work="Provisions", craft="baker")
    }
    assert _magic(saga, covenant).savings == 5


def test_a_work_word_outside_the_set_is_reset_on_load():
    saga, covenant = _covenant()
    _device(saga, "oven", 30)
    covenant.economics.device_work = {
        "oven": DeviceWork("Craft")  # pyright: ignore[reportArgumentType]
    }
    shapes.check_built(saga, strict=False)
    assert covenant.economics.device_work["oven"].kind in DEVICE_WORK_KINDS
    eco.summarize(saga, covenant)  # opens the treasury


def test_laborers_work_shares_the_laborers_half_of_the_provisions():
    saga, covenant = _covenant(turb=10)  # Provisions 5, the half 2.5
    _device(saga, "plough", 20)  # 4 magnitudes
    _device(saga, "hearth", 10)  # 2 magnitudes, a different limit
    covenant.economics.device_work = {
        "plough": DeviceWork("labor"),
        "hearth": DeviceWork("direct", saves="Consumables"),
    }
    row = _magic(saga, covenant)
    # 2.5 for the plough and the hearth's 2, rounded away from zero.
    assert row.savings == 5
    assert "over half the Provisions with the laborers" in row.basis


def test_rituals_save_on_their_own_line_outside_the_laborers_limit():
    saga, covenant = _covenant(turb=10)  # the laborers' half is 2.5
    covenant.economics.ritual_magnitudes = 4
    row = _magic(saga, covenant)
    assert row.savings == 20
    assert "Ritual spells, 4 magnitude(s) 20" in row.basis
    assert "over half" not in row.basis


def test_a_device_doing_no_work_or_given_away_saves_nothing():
    saga, covenant = _covenant()
    _device(saga, "wand", 20)
    _device(saga, "plough", 20, holder="elsewhere")
    covenant.economics.device_work = {"plough": DeviceWork("labor")}
    assert _magic(saga, covenant).savings == 0


def test_an_older_save_s_ticked_devices_do_laborers_work():
    loaded = Economics.from_dict({"saving_devices": ["plough", "oven"]})
    assert loaded.device_work == {
        "plough": DeviceWork("labor"),
        "oven": DeviceWork("labor"),
    }
    assert Economics.from_dict({}).device_work == {}
    # Its treasury is as it was: the ticked devices within the laborers'
    # half of the Provisions, 2.5 of the plough's 4 here.
    saga, covenant = _covenant(turb=10)
    _device(saga, "plough", 20)
    covenant.economics = Economics.from_dict({"saving_devices": ["plough"]})
    assert _magic(saga, covenant).savings == 3


def test_craft_by_craft_shows_a_device_beside_its_craftspeople():
    saga, covenant = _covenant()
    covenant.inhabitants.append(_baker(6))
    _device(saga, "oven", 30)
    covenant.economics.device_work = {
        "oven": DeviceWork("craft", field_of_work="Provisions", craft="baker")
    }
    line = next(c for c in eco.summarize(saga, covenant).crafts if "Gerlind" in c.name)
    assert "Oven (device), 6 magnitude(s)" in line.name
    assert (line.worth, line.cap, line.saves) == (12, 10, 10)


def test_the_magic_row_s_form_chooses_each_device_s_work():
    saga, covenant = _covenant()
    covenant.inhabitants.append(_baker(6))
    _device(saga, "oven", 30)
    _device(saga, "wand", 20)
    covenant.economics.device_work = {
        "oven": DeviceWork("craft", field_of_work="Provisions", craft="baker"),
        "gone": DeviceWork("labor"),
    }
    row = _magic(saga, covenant)
    fields = {
        f.key: f
        for f in covenant_forms.economics_row_fields(covenant, "savings", row, saga)
    }
    work = fields["work__oven"]
    assert work.value == "craft" and fields["work__wand"].value == "none"
    assert [label for label, _ in work.options] == [
        "None",
        "Laborers' work",
        "A craft's work",
        "Saves a category directly",
    ]
    craft = fields["craft__oven"]
    assert craft.value == "Provisions|baker"
    assert ("Baker: Provisions, 20% per craft", "Provisions|baker") in craft.options
    assert ("Its own Consumables craft: 20%", "Consumables|") in craft.options
    assert craft.show_if is not None and not craft.show_if({"work__oven": "labor"})
    assert fields["direct__oven"].show_if is not None
    assert fields["direct__oven"].show_if({"work__oven": "direct"})

    values = {k: f.value for k, f in fields.items() if f.kind != "info"}
    assert ("Consumables", "Consumables") in fields["direct__oven"].options
    values.update(
        {"work__oven": "direct", "direct__oven": "Consumables", "work__wand": "labor"}
    )
    eco.apply_row_edit(covenant.economics, "magic", values)
    assert covenant.economics.device_work == {
        # A device not on the form (given away) keeps its work.
        "gone": DeviceWork("labor"),
        "oven": DeviceWork("direct", saves="Consumables"),
        "wand": DeviceWork("labor"),
    }
    values.update({"work__oven": "none"})
    eco.apply_row_edit(covenant.economics, "magic", values)
    assert "oven" not in covenant.economics.device_work


def test_a_craft_the_form_does_not_offer_opens_on_the_first_craft():
    saga, covenant = _covenant()
    _device(saga, "oven", 30)
    covenant.economics.device_work = {"oven": DeviceWork("craft")}  # no field
    fields = {
        f.key: f
        for f in covenant_forms.economics_row_fields(
            covenant, "savings", _magic(saga, covenant), saga
        )
    }
    craft = fields["craft__oven"]
    assert craft.value == craft.options[0][1]
