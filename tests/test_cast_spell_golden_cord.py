"""Cast a Spell takes the familiar's Golden Cord off the botch dice, as the
Known Spells line does, never below one (DE pp. 227, 267)."""

from __future__ import annotations

import pytest

from ars_magica_manager.models import Character, Familiar, Saga
from tests.test_cast_spell import _saga
from tests.test_cast_spell_regio import _botch_dice, _cast_and_sheet


def _corded(cord: int) -> tuple[Saga, Character]:
    saga, magus, _grog = _saga()
    keep = saga.covenants[0]
    keep.aura, keep.aura_realm = 3, "Faerie"
    saga.familiars = [
        Familiar(id="f", name="Cat", character_id=magus.id, golden_cord=cord)
    ]
    return saga, magus


@pytest.mark.parametrize(("cord", "dice"), [(0, 4), (2, 2), (5, 1)])
def test_the_golden_cord_takes_botch_dice_off_a_cast_at_the_table(
    cord: int, dice: int
) -> None:
    saga, magus = _corded(cord)
    assert _cast_and_sheet(saga, magus) == (dice, dice)


def test_mastery_takes_its_die_after_the_cord_stops_at_one() -> None:
    saga, magus = _corded(3)
    magus.spells_known[0].mastery_score = 1
    assert _botch_dice(saga, magus) == 0
