"""Optional rules and rounding."""

import pytest

from ars_magica_manager import storage
from ars_magica_manager.models import Saga
from ars_magica_manager.rules import options, rounding


def test_every_option_starts_off():
    saga = Saga(id="s", name="S")
    assert all(not options.is_on(saga, o.key) for o in options.OPTIONS)
    assert options.summary(saga).startswith("none")


def test_an_unknown_option_is_a_mistake():
    with pytest.raises(KeyError):
        options.is_on(Saga(id="s", name="S"), "no_such_rule")


def test_turning_an_option_on_is_saved(tmp_path, monkeypatch):
    saga = Saga(id="s", name="S", rule_options={"simple_dice_only": True})
    storage.save_saga(saga)
    loaded = storage.load_saga("s")
    assert options.is_on(loaded, "simple_dice_only")
    assert options.summary(loaded) == "Simple dice only"


def test_a_removed_option_is_dropped():
    assert options.normalized({"simple_dice_only": True, "gone": True}) == {
        "simple_dice_only": True
    }


@pytest.mark.parametrize(
    ("value", "down", "up", "toward_zero", "nearest"),
    [
        (2.5, 2, 3, 2, 3),
        (-2.5, -3, -2, -2, -3),
        (-37.5, -38, -37, -37, -38),  # Covenants' Base Loyalty example
        (55.5, 55, 56, 55, 56),  # Affinity with Perdo: 37 xp x1.5 -> 56
        (4.0, 4, 4, 4, 4),
    ],
)
def test_rounding(value, down, up, toward_zero, nearest):
    assert rounding.round_down(value) == down
    assert rounding.round_up(value) == up
    assert rounding.round_toward_zero(value) == toward_zero
    assert rounding.round_nearest(value) == nearest
