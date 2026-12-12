"""Cast a Spell takes the familiar's Golden Cord off the botch dice, as the
Known Spells line does, never below one (DE pp. 227, 267)."""

from __future__ import annotations

import pytest

from ars_magica_manager.models import Familiar
from tests.test_cast_spell import _saga
from tests.test_cast_spell_regio import _cast_and_sheet


@pytest.mark.parametrize(("cord", "dice"), [(0, 4), (2, 2), (5, 1)])
def test_the_golden_cord_takes_botch_dice_off_a_cast_at_the_table(
    cord: int, dice: int
) -> None:
    saga, magus, _grog = _saga()
    keep = saga.covenants[0]
    keep.aura, keep.aura_realm = 3, "Faerie"
    saga.familiars = [
        Familiar(id="f", name="Cat", character_id=magus.id, golden_cord=cord)
    ]
    assert _cast_and_sheet(saga, magus) == (dice, dice)
