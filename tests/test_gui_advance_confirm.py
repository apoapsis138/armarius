"""Advance Time on the desktop, opened from the season card: it lists who
the season moves by name under their headings, Enter leaves it, and Show
beside a storyguide character opens their page without advancing.
Answered without showing the dialogs (gui_steps.answering)."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, press_enter
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from test_advance_list import _saga

from ars_magica_manager import storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.forms import FieldsDialog
from ars_magica_manager.gui.window import CHARACTER, MainWindow, Place


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _words(dialog: FieldsDialog) -> list[str]:
    return [label.text() for label in dialog.findChildren(QLabel)]


def test_advance_time_lists_who_the_season_moves(app):
    saga = _saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    assert window.season_panel is not None
    asked = answering(window, press_enter)
    window.season_panel.click()
    (dialog,) = asked
    assert isinstance(dialog, FieldsDialog)
    assert dialog.windowTitle() == "Advance Time"
    words = " ".join(_words(dialog))
    for heading in ("To look at first (2)", "Planned (1)"):
        assert heading in words
    for name in ("Horst", "Corvinus", "Murion", "Tandaline"):
        assert name in words
    assert "Günther" not in words
    # Enter is Cancel's: the date stays.
    assert storage.load_saga(saga.id).current_season == "Spring"
    window.close()


def test_through_a_later_season_plays_each_one(app):
    saga = _saga()
    saga.characters = []
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    assert window.season_panel is not None
    asked = answering(window, {"through": "3"}, True)
    window.season_panel.click()
    assert asked[0].windowTitle() == "Advance Time"
    kept = storage.load_saga(saga.id)
    assert (kept.current_season, kept.current_year) == ("Winter", 1220)
    window.close()


def test_cancelling_mid_way_says_where_advancing_stopped(app: QApplication) -> None:
    # Corvinus is unplanned, so each season asks; the second is cancelled.
    saga = _saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    assert window.season_panel is not None
    answering(window, {"through": "3"}, {}, None)
    window.season_panel.click()
    kept = storage.load_saga(saga.id)
    assert (kept.current_season, kept.current_year) == ("Summer", 1220)
    assert getattr(window, "told") == [  # noqa: B009 (set by answering)
        (
            "Advance Season",
            "It is now Summer 1220. Advancing stopped there: the seasons"
            " before it are kept.",
        )
    ]
    window.close()


def test_show_opens_a_storyguide_character_without_advancing(app):
    saga = _saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    assert window.season_panel is not None

    def show(dialog: FieldsDialog) -> int:
        (link,) = [
            b
            for b in dialog.findChildren(QPushButton)
            if b.accessibleName() == "Show Tandaline"
        ]
        link.click()
        return dialog.result()

    answering(window, show)
    window.season_panel.click()
    assert window.trail[-1] == Place(CHARACTER, "ta")
    assert storage.load_saga(saga.id).current_season == "Spring"
    window.close()
