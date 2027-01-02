"""The tables of lessons and of teachers on Plan Season, by mouse, menu and
keyboard (DE pp. 377-378)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    buttons_of,
    click_row,
    menu_of,
    open_chapter,
    pick,
    pick_in_menu,
    picks_in_a_list,
    press,
    press_on,
    saga,
    sagas_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
    words,
)
from lesson_kit import (
    AWARENESS,
    HALL,
    HOME,
    LIBRARY,
    MARCUS,
    OTTO,
    person,
    scores,
    teaching,
    trained,
    training,
)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QLabel,
    QMenu,
    QTableView,
    QWidget,
)
from season_kit import SPRING, plans

from armarius.gui.form_fields import Rows
from armarius.gui.form_window import FormWindow
from armarius.gui.widgets import codex_of
from armarius.gui.window import MainWindow
from armarius.records import Activity, SeasonPlan

#: Who can teach Marcus, and gives nothing yet.
IDA = person("ida", "Ida", abilities=scores(awareness=4))


def _plan(who: str, activity: Activity, teacher_id: str | None = None) -> SeasonPlan:
    return SeasonPlan(
        id=f"plan-{who}",
        character_id=who,
        year=SPRING.year,
        season=SPRING.season,
        activity=activity,
        place_id="library",
        teacher_id=teacher_id,
    )


GIVEN = _plan("otto", teaching())


@pytest.fixture(name="path")
def path_fixture(window: MainWindow, sagas: Path) -> Path:
    path = saga(sagas, records=(HALL, LIBRARY, HOME, MARCUS, OTTO, IDA, GIVEN))
    window.open_saga(path)
    return path


def _shown(window: MainWindow) -> QWidget:
    codex = codex_of(window.page())
    assert codex is not None
    shown = codex.pages.currentWidget()
    assert shown is not None
    return shown


def _ask(
    window: MainWindow, label: str, does: Callable[[FormWindow], None], who: str
) -> None:
    def asked(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        does(box)

    window.open_character(who)
    open_chapter(window, "Planning")
    answers(window, asked)
    press_on(_shown(window), label, "this_season")


def _table(box: FormWindow, title: str) -> QTableView:
    views = box.findChildren(QTableView)
    (found,) = [each for each in views if each.accessibleName() == title]
    return found


def _chosen(view: QTableView) -> list[str]:
    return [str(each.data()) for each in view.selectionModel().selectedRows()]


@pytest.mark.shows("dialog/plan-season | Lessons you can join")
@pytest.mark.shows("dialog/plan-season | Could teach you")
def test_a_lesson_or_a_teacher_is_picked_from_its_row(window: MainWindow, path: Path):
    def joins(box: FormWindow) -> None:
        picks_in_a_list(window, box, "Activity", "Taught")
        lessons, could = (
            _table(box, each) for each in ("Lessons you can join", "Could teach you")
        )
        assert _chosen(lessons) == _chosen(could) == []
        click_row(box, "Otto")
        assert (_chosen(lessons), _chosen(could)) == (["Otto"], [])
        (plan,) = buttons_of(box, "could_teach")["Plan"]
        QTest.mouseClick(plan, Qt.MouseButton.LeftButton)
        assert (_chosen(lessons), _chosen(could)) == ([], ["Ida"])
        assert menu_of(box, "Ida") == ["Plan"]
        assert menu_of(box, "Otto") == ["Join"]
        pick_in_menu(box, "Otto", "Join")
        assert (_chosen(lessons), _chosen(could)) == (["Otto"], [])
        assert _table(box, "Lessons you can join") is lessons
        assert "+10 xp" in words(box)
        press(box, "Save")

    _ask(window, "Plan", joins, "marcus")
    assert [each.teacher_id for each in plans(path)] == ["otto"]

    def keeps(box: FormWindow) -> None:
        assert _chosen(_table(box, "Lessons you can join")) == ["Otto"]
        press(box, "Cancel")

    _ask(window, "Edit", keeps, "marcus")


def test_the_keyboard_picks_from_both_tables(window: MainWindow, path: Path):
    def plans_both(box: FormWindow) -> None:
        picks_in_a_list(window, box, "Activity", "Taught")
        lessons, could = (
            _table(box, each) for each in ("Lessons you can join", "Could teach you")
        )
        lessons.setFocus(Qt.FocusReason.TabFocusReason)
        assert _chosen(lessons) == []
        # The first key picks the row it is at, and doesn't save the form too.
        QTest.keyClick(lessons, Qt.Key.Key_Return)
        assert _chosen(lessons) == ["Otto"]
        assert box.isVisible() and box.focusWidget() is lessons
        QTest.keyClick(lessons, Qt.Key.Key_Tab)
        assert box.focusWidget() is could
        QTest.keyClick(could, Qt.Key.Key_Menu)
        menu = QApplication.activePopupWidget()
        assert isinstance(menu, QMenu)
        assert [each.text() for each in menu.actions()] == ["Plan"]
        QTest.keyClick(menu, Qt.Key.Key_Down)
        QTest.keyClick(menu, Qt.Key.Key_Return)
        assert (_chosen(lessons), _chosen(could)) == ([], ["Ida"])
        press(box, "Save and Reveal")

    _ask(window, "Plan", plans_both, "marcus")
    assert [each.teacher_id for each in plans(path)] == ["ida"]
    assert [each.activity and each.activity.name for each in plans(path, "ida")] == [
        "teaching"
    ]


def test_a_full_lesson_cant_be_picked(window: MainWindow, sagas: Path):
    full = (
        _plan("otto", training(AWARENESS)),
        _plan("ida", trained(AWARENESS), "otto"),
    )
    student = replace(IDA, abilities=scores())
    path = saga(sagas, records=(HALL, LIBRARY, HOME, MARCUS, OTTO, student, *full))
    window.open_saga(path)

    def leaves(box: FormWindow) -> None:
        picks_in_a_list(window, box, "Activity", "Trained")
        lessons = _table(box, "Lessons you can join")
        assert "0 ✘ full" in words(box)
        click_row(box, "Otto")
        assert _chosen(lessons) == [] and menu_of(box, "Otto") == []
        assert lessons.focusPolicy() == Qt.FocusPolicy.NoFocus
        press(box, "Save")
        assert box.isVisible()
        press(box, "Cancel")

    _ask(window, "Plan", leaves, "marcus")
    assert plans(path) == []


def test_a_class_is_planned_with_a_student(window: MainWindow, path: Path):
    def teaches(box: FormWindow) -> None:
        picks_in_a_list(window, box, "Activity", "Teaching")
        picks_in_a_list(window, box, "Teach", "Awareness")
        pick(box, "Student you also run", "marcus")
        said = words(box)
        for each in ("Awareness now", "1 of 1", "Teaching (your Exposure)"):
            assert each in said, each
        # Marcus's player doesn't know of Ida.
        press(box, "Save and Reveal")

    _ask(window, "Plan", teaches, "ida")
    assert [each.teacher_id for each in plans(path)] == ["ida"]


def test_a_warning_stays_in_view_over_save_while_the_form_scrolls(
    window: MainWindow, sagas: Path
):
    hidden = replace(MARCUS, name="Tytalus", owner="")
    window.open_saga(
        saga(sagas, records=(HALL, LIBRARY, HOME, hidden, OTTO, IDA, GIVEN))
    )

    def warned(box: FormWindow) -> None:
        picks_in_a_list(window, box, "Activity", "Taught")
        click_row(box, "Otto")
        (warning,) = (
            each
            for each in box.findChildren(QLabel)
            if each.isVisible() and "☞" in each.text()
        )
        assert "anyone who joins this lesson will know Tytalus" in warning.text()
        (rows,) = [x for x in box.findChildren(Rows) if x.isVisible()]
        assert rows.verticalScrollBar().maximum() > 0
        assert warning.visibleRegion().boundingRect() == warning.rect()
        press(box, "Cancel")

    _ask(window, "Plan", warned, "marcus")
