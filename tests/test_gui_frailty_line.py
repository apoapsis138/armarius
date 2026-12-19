"""Aging leads with what Decrepitude costs: ☞ at 4, ✘ at 5 and above (DE
p. 392)."""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QLabel
from sagas import _sample_saga_with_covenant
from test_gui_entered_dice_sheet import _allowed, _magus, _sheet, app  # noqa: F401

from ars_magica_manager import players, seat
from ars_magica_manager.models import Player


@pytest.fixture(autouse=True)
def _empty_seat():
    yield
    seat.sign_out()


def _shown(decrepitude: int, *, seated: bool = False) -> str:
    saga = _sample_saga_with_covenant()
    magus_id = _magus(saga)
    magus = saga.character(magus_id)
    assert magus is not None
    magus.aging.decrepitude = decrepitude
    if seated:
        ana = Player(id="ana", name="Ana", role=players.PLAYER)
        saga.players.append(ana)
        magus.background.player_ids = ["ana"]
    window = _allowed(saga)
    if seated:
        window.sit_as(saga.players[-1])
    page = _sheet(window, magus_id)
    page.open_chapter("Description")
    return "\n".join(label.text() for label in page.findChildren(QLabel))


@pytest.mark.usefixtures("app")
def test_decrepitude_4_leads_aging_with_the_crisis_line() -> None:
    shown = _shown(4)
    assert "☞ Decrepitude 4: extremely frail" in shown


@pytest.mark.usefixtures("app")
def test_decrepitude_6_leads_aging_with_the_dying_line() -> None:
    assert "✘ Decrepitude 6: bedridden" in _shown(6)


@pytest.mark.usefixtures("app")
def test_a_seat_player_sees_their_frailty_line() -> None:
    assert "☞ Decrepitude 4: extremely frail" in _shown(4, seated=True)


@pytest.mark.usefixtures("app")
def test_a_hale_magus_has_no_frailty_line() -> None:
    assert "Decrepitude 4:" not in _shown(0)
