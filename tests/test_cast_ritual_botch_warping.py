"""A botched Ritual warps: a point a zero on its roller (DE pp. 228, 390),
the Casting Tablet's table and the botch's as one event (p. 263), every
Wizard's Vigil member's on the Ritual's botch (p. 369), and a botched
Vigil's on its own caster; Twilight at two, or one for a Twilight Prone
magus (p. 148), asked Resist or Enter as for any spell botch."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import warping_response
from ars_magica_manager.commands import Form, Then
from ars_magica_manager.forms import cast_ritual
from ars_magica_manager.models import VirtueFlawInstance
from ars_magica_manager.rules import warping
from tests.test_cast_ritual import _Dice, _saga, _values
from tests.test_cast_ritual_tablet import _saga as _tablet_saga
from tests.test_cast_ritual_tablet import _values as _tablet_values
from tests.test_cast_ritual_vigil import _tablet_saga as _vigil_tablet_saga
from tests.test_cast_ritual_vigil import _tablet_values as _vigil_tablet_values


def test_a_ritual_botched_alone_warps_its_roller_a_point_a_zero():
    saga, magus = _saga()
    told = cast_ritual.cast(saga, _values(saga, magus), _Dice(0, 0, 5, 5, 5, 5, 5, 5))
    assert isinstance(told, list)
    assert "Terrena gains 1 Warping Point from the botch." in told[0]
    assert magus.aging.warping_points == 1
    [warped] = [e for e in magus.diary if e.name == "Warping +1"]
    assert "Terrena gains 1 Warping Point from the botch." in warped.details
    [entry] = [e for e in magus.diary if e.name.startswith("Cast a Ritual")]
    assert "gains 1 Warping Point from the botch" in entry.details


def _asked(result: Any) -> tuple[Form, str]:
    assert isinstance(result, Then) and isinstance(result.step, Form)
    assert result.step.title == warping_response.ROLL
    return result.step, " ".join(result.told)


def test_two_zeros_ask_resist_or_enter_twilight():
    saga, magus = _saga()
    result = cast_ritual.cast(saga, _values(saga, magus), _Dice(0, 0, 0, *[5] * 5))
    form, told = _asked(result)
    assert "Terrena gains 2 Warping Points from the botch." in told
    assert magus.aging.warping_points == 2
    assert any(e.name.startswith("Cast a Ritual") for e in magus.diary)
    said = form.apply({f.key: f.value for f in form.fields()})
    assert said
    assert form.help_id == cast_ritual.HELP_ID


def test_one_zero_is_enough_for_a_twilight_prone_magus():
    saga, magus = _saga()
    magus.virtues_flaws = [VirtueFlawInstance("vf_twilight_prone")]
    result = cast_ritual.cast(saga, _values(saga, magus), _Dice(0, 0, *[5] * 6))
    _asked(result)  # DE p. 148


def test_a_ritual_that_does_not_botch_gains_no_warping():
    saga, magus = _saga()
    told = cast_ritual.cast(saga, _values(saga, magus), _Dice(9, 0))
    assert isinstance(told, list) and "Warping" not in told[0]
    assert magus.aging.warping_points == 0


def test_a_tablet_botch_takes_the_table_s_and_the_botch_s_as_one_event():
    saga, magus = _tablet_saga()
    # The Stone Tower (level 50) botched with one zero: its 0 is far short,
    # magnitude 10 from the table, and a point for the zero (DE p. 263).
    result = cast_ritual.cast(
        saga, _tablet_values(saga, magus, tablet="lab_tower"), _Dice(0, 0, *[5] * 10)
    )
    _, told = _asked(result)
    assert (
        "Terrena gains 11 Warping Points: 10 from the Casting Tablet's table "
        "and 1 from the botch."
    ) in told
    assert warping.total_points(magus) == 11
    assert len([e for e in magus.diary if e.activity == "Aging"]) == 1


def test_a_tablet_leader_s_botch_on_a_vigil_s_dice_warps_its_caster_once():
    saga, magus = _vigil_tablet_saga()
    values = _vigil_tablet_values(saga, magus, calm=False)
    result = cast_ritual.cast(saga, values, _Dice(9, 0, 0, 9, 9))
    told = " ".join(result.told if isinstance(result, Then) else result)
    assert "Bero gains 1 Warping Point from the botch." in told
    assert "from the botched Wizard's Vigil" not in told
    for member in saga.characters:
        assert member.aging.warping_points == 1
