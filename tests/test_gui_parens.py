"""An apprentice's seasons before play, planned with their parens by clicks."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    button_of,
    click_rail,
    click_row,
    pick,
    picks_in_a_list,
    press,
    press_on,
    rows,
    saga,
    sagas_fixture,  # noqa: F401
    typed,
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QWidget
from test_creation_parens import PETRA, SEVERINUS

from armarius.gui.form_window import FormWindow
from armarius.gui.step_seasons import SeasonsTree
from armarius.gui.window import MainWindow
from armarius.gui.worksheet import WorksheetPage
from armarius.seats import DESKTOP


def _step(window: MainWindow) -> QWidget:
    page = window.page()
    assert isinstance(page, WorksheetPage)
    step = page.codex.pages.currentWidget()
    assert step is not None
    return step


def test_a_lesson_from_a_finished_master_is_planned_and_his_scores_lowered(
    window: MainWindow, sagas: Path
) -> None:
    """Lowering them keeps the lesson that is being planned, and says at once what
    it would give."""
    finished = replace(SEVERINUS, play_state="In Play", seasons_start_age=None)
    magi = (finished, PETRA)
    path = saga(
        sagas, records=tuple(replace(e, storyguide_id=DESKTOP.id) for e in magi)
    )
    window.open_saga(path)
    window.open_character("petra")
    window.open_worksheet("petra")
    page = window.page()
    assert isinstance(page, WorksheetPage)
    click_rail(page.codex, "Apprenticeship")
    click_row(_step(window), "1215 \u261e")
    tree = _step(window).findChild(SeasonsTree)
    assert tree is not None
    QTest.keyClick(tree, Qt.Key.Key_Right)

    def lowers(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert list(rows(box)) == ["Magic Theory", "Teaching", "Communication"]
        typed(box, "Communication", "-2")
        press(box, "Save")

    def teaches(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        picks_in_a_list(window, box, "Activity", "Taught")
        pick(box, "Teacher", "severinus")
        picks_in_a_list(window, box, "Ability", "Magic Theory")
        assert "Expected gain: 10 experience." in box.says.text()
        press(box, "Severinus's scores in 1215\u2026")
        assert "Expected gain: 8 experience." in box.says.text()
        press(box, "Save")

    asked = answers(window, teaches, lowers)
    click_row(_step(window), "Spring")
    press_on(_step(window), "Edit")
    assert asked == ["Plan Season", "Severinus as a teacher in 1215"]
    assert "Taught: Severinus" in words(_step(window))
    assert button_of(_step(window), "Choose Parens").isEnabled()
