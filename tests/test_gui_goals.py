"""A character's Goals on the Description chapter, drawn offscreen: written at the
desk or the player's seat, and read by another player once they are shared."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import cast

import pytest
from gui_kit import (
    FLAMMA,
    answers,
    app_fixture,  # noqa: F401
    button_of,
    buttons_of,
    click_row,
    menu_of,
    open_chapter,
    pick,
    pick_in_menu,
    picks_in_a_list,
    press,
    press_on,
    row_menu,
    rows,
    saga,
    sagas_fixture,  # noqa: F401
    tables,
    typed,
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QMenu,
    QPushButton,
    QTableView,
    QWidget,
)
from season_kit import plans
from test_study_path import AIM, MADE, SUMMA, TRACT, a_path

from armarius.gui.form_window import FormWindow
from armarius.gui.widgets import codex_of
from armarius.gui.window import MainWindow
from armarius.records import ArtXp, Character, Goal, PlanSubject, TakenEntry
from armarius.seats import Viewer
from armarius.store import SagaReader

CREO = PlanSubject(art="creo")
GOALS = "goals"
COLUMNS = ["Met", "Goal", "Aim", "Read by"]
TRAINED = (TakenEntry(id="vf_the_gift"), TakenEntry(id="vf_hermetic_magus"))
GIFTED = replace(FLAMMA, virtues_and_flaws=TRAINED)
SISTER = Goal(id="g-1", words="Find my sister")
MASTER = Goal(
    id="g-2",
    words="Master Creo",
    shared=True,
    subject=CREO,
    target_score=1,
    target_year=1230,
)


def _shown(window: MainWindow) -> QWidget:
    codex = codex_of(window.page())
    assert codex is not None
    shown = codex.pages.currentWidget()
    assert shown is not None
    return shown


def _listed(window: MainWindow) -> list[list[str]]:
    for view in tables(_shown(window)):
        model, across = view.model(), Qt.Orientation.Horizontal
        columns = range(model.columnCount())
        if [model.headerData(at, across) for at in columns] == COLUMNS:
            return [
                [str(model.index(row, at).data() or "") for at in columns]
                for row in range(model.rowCount())
            ]
    return []


def _goals(path: Path) -> tuple[Goal, ...]:
    with SagaReader.open(path) as read:
        return read.get(Character, FLAMMA.id).record.goals


@pytest.mark.shows("tab/character/Description | Goals: the list, Add, Edit and Remove")
def test_goals_are_added_edited_and_removed_from_the_description_chapter(
    window: MainWindow, sagas: Path
):
    path = saga(sagas, records=(GIFTED,))
    window.open_saga(path)
    window.open_character(FLAMMA.id)
    open_chapter(window, "Description")
    assert "Goals (0)" in words(_shown(window))
    assert not button_of(_shown(window), "Edit", GOALS).isEnabled()

    def add(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Goal", "Learn to read the stars")
        assert not cast(QCheckBox, rows(box)["Share with the troupe"]).isChecked()
        picks_in_a_list(window, box, "Art or Ability", "Creo")
        press(box, "Save")
        assert box.isVisible()
        assert any("both an Art or Ability and a score" in s for s in words(box))
        typed(box, "Score to reach", "99")
        typed(box, "By the end of", "1230")
        press(box, "Save")

    asked = answers(window, add)
    press_on(_shown(window), "Add Goal", GOALS)
    assert asked == ["Add Goal"]
    assert _listed(window) == [
        ["", "Learn to read the stars", "Creo 99 by 1230", "Private"]
    ]

    def edit(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        subject = rows(box)["Art or Ability"]
        assert isinstance(subject, QPushButton) and subject.text().startswith("Creo")
        typed(box, "Goal", "Find my sister")
        picks_in_a_list(window, box, "Art or Ability", "(none)")
        typed(box, "Score to reach", " ")
        cast(QCheckBox, rows(box)["Share with the troupe"]).click()
        press(box, "Save")

    asked = answers(window, edit)
    click_row(_shown(window), "Learn to read the stars")
    press_on(_shown(window), "Edit", GOALS)
    assert asked == ["Edit Goal"]
    assert _listed(window) == [["", "Find my sister", "By 1230", "The troupe"]]

    assert menu_of(_shown(window), "Find my sister") == [
        "Edit",
        "Remove",
        "Plan",
        "---",
        "Add Goal",
    ]
    answers(window, lambda box: box.reject())
    press_on(_shown(window), "Remove", GOALS)
    assert len(_goals(path)) == 1
    answers(window, lambda box: press(cast(FormWindow, box), "Remove"))
    click_row(_shown(window), "Find my sister")
    press_on(_shown(window), "Remove", GOALS)
    assert _goals(path) == () and "Goals (0)" in words(_shown(window))


#: Words that are not to be read as markup.
LITERAL = "Keep [b]this[/] whole"


def test_the_delete_key_asks_before_it_removes_a_goal(window: MainWindow, sagas: Path):
    path = saga(
        sagas, records=(replace(FLAMMA, goals=(replace(SISTER, words=LITERAL),)),)
    )
    window.open_saga(path)
    window.open_character(FLAMMA.id)
    open_chapter(window, "Description")
    click_row(_shown(window), LITERAL)
    menu = row_menu(_shown(window), LITERAL)
    assert menu is not None
    menu.close()
    table = menu.parentWidget()
    assert table is not None
    table.setFocus()
    QTest.keyClick(table, Qt.Key.Key_F10, Qt.KeyboardModifier.ShiftModifier)
    by_key = QApplication.activePopupWidget()
    assert isinstance(by_key, QMenu)
    assert [each.text() for each in by_key.actions()][:2] == ["Edit", "Remove"]
    by_key.close()
    said: list[str] = []

    def removes(box: QDialog) -> None:
        said.extend(words(box))
        press(cast(FormWindow, box), "Remove")

    asked = answers(window, removes)
    QTest.keyClick(table, Qt.Key.Key_Delete)
    assert asked == ["Are you sure?"]
    assert any(LITERAL in each for each in said)
    QApplication.processEvents()
    assert _goals(path) == () and "Goals (0)" in words(_shown(window))


@pytest.fixture(name="planned")
def planned_fixture(window: MainWindow, sagas: Path) -> Path:
    """Marcus's sheet, with something to learn Creo from."""
    goals = (replace(AIM, target_year=1230), SISTER)
    path = a_path(sagas, SUMMA, TRACT, raw_vis=(MADE,), goals=goals)
    window.open_saga(path)
    window.open_character("marcus")
    open_chapter(window, "Description")
    return path


def _seasons(box: QDialog) -> tuple[QTableView, list[list[str]]]:
    (view,) = tables(box)
    assert isinstance(view, QTableView)
    model, across = view.model(), range(view.model().columnCount() - 1)
    lines = range(model.rowCount())
    return view, [[str(model.index(at, x).data()) for x in across] for at in lines]


@pytest.mark.shows("page/character | plan_goal (More action)")
@pytest.mark.shows("dialog/study-path")
def test_a_goal_is_planned_toward_and_its_seasons_changed_before_they_are_saved(
    window: MainWindow, planned: Path
):
    def change(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert "The seasons after it are worked out again." in words(box)
        pick(box, "Source", "reading tract")
        press(box, "Change")

    def path(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        said = words(box)
        aim = "Creo, from 10 (55 xp) to 15 (120 xp) by the end of 1230."
        short = "✘ Not reachable by then: these 6 seasons reach 14 (114 xp)."
        title = said.index("Seasons to Plan (6)")
        assert said.index(aim) < said.index(short) < title
        assert [line[1] for line in _seasons(box)[1]][:5] == [
            *["Reading: On Creo"] * 4,
            "Reading: Seeds of Making",
        ]
        buttons_of(box)["Change"][1].click()
        assert _seasons(box)[1][1] == [
            "Summer 1220",
            "Reading: Seeds of Making",
            "Tractatus",
            "+9 xp",
            "11 (75 xp)",
        ]
        # It teaches once, so the book goes on where it stood.
        assert "Seeds" not in str(_seasons(box)[1][2:])
        press(box, "Save Plans")

    asked = answers(window, path, change)
    click_row(_shown(window), AIM.words)
    press_on(_shown(window), "Plan", GOALS)
    assert asked == ["Study Path", "Change Summer 1220"]
    saved = plans(planned)
    assert [each.book_id for each in saved][:3] == ["summa", "tract", "summa"]


def test_the_keyboard_changes_a_season_and_cancelling_plans_nothing(
    window: MainWindow, planned: Path
):
    def cancel(box: QDialog) -> None:
        QTest.keyClick(box, Qt.Key.Key_Escape)

    def path(box: QDialog) -> None:
        view, before = _seasons(box)
        view.setFocus()
        # Coming to a row opens nothing.
        for key in (Qt.Key.Key_Down, Qt.Key.Key_Down, Qt.Key.Key_Return):
            QTest.keyClick(view, key)
        assert view.currentIndex().row() == 1
        assert menu_of(box, "Winter 1220") == ["Change"]
        QTest.keyClick(view, Qt.Key.Key_Home, Qt.KeyboardModifier.ControlModifier)
        QTest.keyClick(view, Qt.Key.Key_Space)
        view, after = _seasons(box)
        assert after != before
        # The table is drawn again, with the keyboard where it was.
        assert box.focusWidget() is view and view.currentIndex().row() == 0
        QTest.keyClick(box, Qt.Key.Key_Escape)

    def change(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        pick(box, "Source", "reading tract")
        QTest.keyClick(box, Qt.Key.Key_Return)

    asked = answers(window, path, cancel, change)
    pick_in_menu(_shown(window), AIM.words, "Plan")
    assert asked == ["Study Path", "Change Summer 1220", "Change Spring 1220"]
    assert plans(planned) == []


@pytest.mark.usefixtures("planned")
def test_a_goal_that_cant_be_planned_toward_says_why(window: MainWindow):
    why = "Plan needs a Goal with an Art or Ability and a score."
    plan = button_of(_shown(window), "Plan", GOALS)
    assert not plan.isEnabled() and why not in words(_shown(window))
    click_row(_shown(window), SISTER.words)
    assert not plan.isEnabled() and plan.toolTip() == why
    assert why in words(_shown(window))
    click_row(_shown(window), AIM.words)
    assert plan.isEnabled() and why not in words(_shown(window))


def test_another_player_sees_the_goals_shared_and_nothing_to_change_them_with(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    creo = ArtXp(art="creo", xp=10)
    who = replace(FLAMMA, owner="ana", known=True, arts=(creo,), goals=(SISTER, MASTER))
    alone = replace(who, id="ch-alone", name="Alone", goals=(SISTER,))
    window.open_saga(saga(sagas, records=(who, alone)))
    shared = ["✔ Met", "Master Creo", "Creo 1 by 1230", "The troupe"]
    for seat, listed in (
        ("ana", [["", "Find my sister", "", "Private"], shared]),
        ("ben", [shared]),
    ):
        monkeypatch.setattr(window, "viewer", Viewer(seat, "player"))
        window.open_character(who.id)
        open_chapter(window, "Description")
        assert _listed(window) == listed
        assert f"Goals ({len(listed)})" in words(_shown(window))
        assert set(buttons_of(_shown(window), GOALS)) == (
            {"Add Goal", "Edit", "Remove", "Plan"} if seat == "ana" else set()
        )
        window.open_character(alone.id)
        open_chapter(window, "Description")
        said = [each for each in words(_shown(window)) if each.startswith("Goals")]
        assert said == (["Goals (1)"] if seat == "ana" else [])
