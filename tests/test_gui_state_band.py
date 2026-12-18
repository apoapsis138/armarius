"""The state band over a character's Characteristics: kept at one height on
every sheet that offers a Virtue's state or a Bjornaer's shape, filled while
one is held and empty otherwise, so nothing on the sheet moves."""

from __future__ import annotations

import pytest
from gui_steps import answering, open_chapter, section_buttons
from PySide6.QtWidgets import QAbstractButton, QApplication

from ars_magica_manager import seat, storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.state_banner import HEIGHT, StateBanner, word_scale
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Character, Saga, VirtueFlawInstance
from ars_magica_manager.rules import virtue_states as states


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _open(*vf_ids: str, entered: tuple[str, ...] = ()) -> MainWindow:
    conall = Character(id="c", name="Conall", type="companion")
    conall.virtues_flaws = [VirtueFlawInstance(vf_id=v) for v in vf_ids]
    for vf_id in entered:
        states.enter(conall, vf_id)
    saga = Saga(id="band", name="S", characters=[conall])
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.show_character(conall.id)
    open_chapter(window.page(), "Description")
    return window


def _page(window: MainWindow) -> CharacterSheet:
    page = window.page()
    assert isinstance(page, CharacterSheet)
    return page


def _band(window: MainWindow) -> StateBanner:
    [band] = _page(window).header.findChildren(StateBanner)
    return band


def _band_buttons(window: MainWindow) -> dict[str, QAbstractButton]:
    return {b.text().strip(): b for b in _band(window).findChildren(QAbstractButton)}


def _saved() -> list[str]:
    return [c.name for c in storage.load_saga("band").characters[0].conditions]


def test_entering_from_health_fills_the_band_and_leaving_empties_it(
    app: object,
) -> None:
    window = _open("vf_r_astradh")
    assert _band(window).accessibleName() == ""
    assert _band(window).height() == HEIGHT
    tall = _page(window).header.cards_widget().sizeHint().height()
    health = section_buttons(_page(window), "Health")
    assert "Enter or Leave a State" not in health

    health["Enter Ríastradh"].click()

    assert _saved() == ["Ríastradh"]
    band = _band(window)
    assert band.accessibleName() == "Ríastradh, Fatigue level penalty ignored"
    assert _page(window).header.cards_widget().sizeHint().height() == tall
    assert "Enter Ríastradh" not in section_buttons(_page(window), "Health")

    _band_buttons(window)["Leave"].click()

    assert _saved() == []
    assert _band(window).accessibleName() == ""
    assert "Enter Ríastradh" in section_buttons(_page(window), "Health")


def test_two_states_share_the_band_each_with_its_own_leave(app: object) -> None:
    window = _open(
        "vf_dream_magic",
        "vf_living_ghost",
        entered=("vf_dream_magic", "vf_living_ghost"),
    )
    assert _band(window).height() == HEIGHT
    buttons = _band_buttons(window)
    assert set(buttons) == {"Leave Dream Magic", "Leave Living Ghost"}

    buttons["Leave Living Ghost"].click()

    assert _saved() == ["Dream Magic"]
    assert set(_band_buttons(window)) == {"Leave"}


def test_two_unheld_states_are_entered_by_choosing_one(app: object) -> None:
    window = _open("vf_dream_magic", "vf_living_ghost")
    answering(window, {"state": "vf_living_ghost"})

    section_buttons(_page(window), "Health")["Enter a State"].click()

    assert _saved() == ["Living Ghost"]
    assert "Enter Dream Magic" in section_buttons(_page(window), "Health")


def test_a_character_with_no_state_has_no_band(app: object) -> None:
    window = _open("vf_tough")
    assert _page(window).header.findChildren(StateBanner) == []


def test_a_seat_that_may_not_change_the_sheet_sees_the_band_without_buttons(
    app: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(seat, "read_only", lambda _part="": True)
    window = _open("vf_r_astradh", entered=("vf_r_astradh",))
    band = _band(window)
    assert band.accessibleName() == "Ríastradh, Fatigue level penalty ignored"
    buttons = _band_buttons(window)
    assert set(buttons) == {"Leave"}
    assert all(b.isHidden() for b in buttons.values())


def test_an_unheld_state_s_enter_is_hidden_from_a_seat_that_may_not_change(
    app: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(seat, "read_only", lambda _part="": True)
    window = _open("vf_r_astradh")
    shown = [
        b
        for b in _page(window).findChildren(QAbstractButton)
        if b.text().strip() == "Enter Ríastradh" and not b.isHidden()
    ]
    assert shown == []


@pytest.mark.parametrize(
    ("room", "needed", "scale"),
    [(200.0, 100.0, 1.0), (50.0, 100.0, 0.5), (0.0, 100.0, 0.0), (-30.0, 100.0, 0.0)],
)
def test_the_band_s_words_shrink_to_their_room_and_never_turn_over(
    room: float, needed: float, scale: float
) -> None:
    assert word_scale(room, needed) == scale
