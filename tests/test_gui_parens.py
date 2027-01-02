"""An apprentice's seasons before play, planned with their parens by clicks."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    button_of,
    click_rail,
    click_row,
    listed_in,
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
from test_creation_parens import ARTS, PETRA, PLACES, SEVERINUS

from armarius.gui.form_window import FormWindow
from armarius.gui.step_seasons import SeasonsTree
from armarius.gui.window import MainWindow
from armarius.gui.worksheet import WorksheetPage
from armarius.records import ArtXp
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


def test_arts_are_opened_spells_taught_and_raw_vis_studied_by_clicks(
    window: MainWindow, sagas: Path
) -> None:
    skilled = tuple(ArtXp(art=art, xp=120) for art in ARTS)
    magi = (replace(SEVERINUS, arts=skilled), replace(PETRA, arts=skilled))
    records = tuple(replace(each, storyguide_id=DESKTOP.id) for each in magi)
    window.open_saga(saga(sagas, records=(*records, *PLACES)))
    window.open_character("petra")
    window.open_worksheet("petra")
    page = window.page()
    assert isinstance(page, WorksheetPage)
    click_rail(page.codex, "Apprenticeship")

    def plan(season: str, drive: Callable[[FormWindow[Any, Any]], None]) -> None:
        def driven(box: QDialog) -> None:
            form = cast("FormWindow[Any, Any]", box)
            drive(form)
            press(form, "Save")

        answers(window, driven)
        click_row(_step(window), season)
        press_on(_step(window), "Edit")

    def opens(box: FormWindow[Any, Any]) -> None:
        picks_in_a_list(window, box, "Activity", "Opening the Arts")
        pick(box, "Teacher", "severinus")
        assert "0 in all fifteen Arts" in box.says.text()

    def learns(box: FormWindow[Any, Any]) -> None:
        picks_in_a_list(window, box, "Activity", "Learning spells from a teacher")
        pick(box, "Teacher", "severinus")

        def ticks(chooser: QDialog) -> None:
            chooser.show()
            for name in ("Palm of Flame", "Pilum of Fire"):
                listed_in(chooser)[name].setCheckState(Qt.CheckState.Checked)
            press(cast("FormWindow[Any, Any]", chooser), "Choose")

        box.ask = ticks
        rows(box)["Spells"].click()
        assert "CrIg: 25 of 35 from Severinus" in box.says.text()

    def studies(box: FormWindow[Any, Any]) -> None:
        picks_in_a_list(window, box, "Activity", "Studying raw vis")
        picks_in_a_list(window, box, "Art", "Ignem")
        pick(box, "Place", "durenmar")
        typed(box, "Stress die", "7")
        assert "Expected gain: 12 experience." in box.says.text()

    def helps(box: FormWindow[Any, Any]) -> None:
        picks_in_a_list(window, box, "Activity", "Lab help")
        assert rows(box)["Experience in"]

    click_row(_step(window), "1215 \u261e")
    tree = _step(window).findChild(SeasonsTree)
    assert tree is not None
    QTest.keyClick(tree, Qt.Key.Key_Right)
    plan("Spring", opens)
    plan("Summer", learns)
    plan("Autumn", studies)
    plan("Winter", helps)
    shown = words(_step(window))
    for said in ("Opening the Arts: Severinus", "25 levels", "Durenmar", "12"):
        assert any(said in each for each in shown), said
