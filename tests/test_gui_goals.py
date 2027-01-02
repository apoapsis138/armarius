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
    QWidget,
)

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
