"""The Apprenticeship step on the desktop: typing in the Arts grid, the Spells
table and its menus, and adding several spells at once."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    button_of,
    click_rail,
    click_row,
    listed_in,
    press,
    press_on,
    saga,
    sagas_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QMenu, QTableView, QWidget
from test_port_apprenticeship import BALL, LIGHTNING, MARCUS, PALM, PILUM

from armarius.gui.form_window import FormWindow
from armarius.gui.listed_field import ListedField
from armarius.gui.points_strip import PointsBar
from armarius.gui.step_abilities import AbilitiesTable
from armarius.gui.window import MainWindow
from armarius.gui.worksheet import WorksheetPage
from armarius.records import AbilityXp, Character, TakenEntry
from armarius.store import SagaReader


def _open(window: MainWindow, sagas: Path, who: Character = MARCUS) -> Path:
    path = saga(sagas, records=(who,))
    window.open_saga(path)
    window.open_worksheet(who.id)
    page = window.page()
    assert isinstance(page, WorksheetPage)
    click_rail(page.codex, "Apprenticeship")
    QApplication.processEvents()
    return path


def _step(window: MainWindow) -> QWidget:
    page = window.page()
    assert isinstance(page, WorksheetPage)
    step = page.codex.pages.currentWidget()
    assert step is not None
    return step


def _table(window: MainWindow) -> AbilitiesTable:
    table = _step(window).findChild(AbilitiesTable)
    assert table is not None
    return table


def _view(window: MainWindow, name: str) -> QTableView:
    views = _step(window).findChildren(QTableView)
    (view,) = (each for each in views if each.accessibleName() == name)
    return view


def _score(window: MainWindow, art: str) -> str:
    """The figure beside an Art's box in the grid."""
    model = _view(window, "Arts").model()
    (cell,) = (
        model.index(row, column + 2)
        for row in range(model.rowCount())
        for column in range(0, model.columnCount(), 3)
        if model.index(row, column).data() == art
    )
    return str(cell.data())


def _wrong(window: MainWindow) -> dict[str, str]:
    """What is wrong with each spell, by its name."""
    model = _view(window, "Spells").model()
    said = {
        str(model.index(row, 0).data()): model.index(row, 4).data()
        for row in range(model.rowCount())
    }
    return {name: words for name, words in said.items() if words}


def _type(window: MainWindow, key: str, xp: str) -> None:
    box = _table(window).boxes[key]
    box.setFocus()
    box.selectAll()
    QTest.keyClicks(box, xp)


def _saved(path: Path) -> Character:
    with SagaReader.open(path) as reader:
        return reader.get(Character, MARCUS.id).record


def _arts(path: Path) -> dict[str, int]:
    return {each.art: each.xp for each in _saved(path).arts}


def _bars(window: MainWindow) -> list[str]:
    return [bar.said for bar in _step(window).findChildren(PointsBar)]


@pytest.mark.shows("tab/worksheet/Apprenticeship | Arts grid (xp boxes and scores)")
@pytest.mark.shows(
    "tab/worksheet/Apprenticeship | Spells table with over-the-limit marks"
)
@pytest.mark.shows("tab/worksheet/Apprenticeship | Change its xp")
@pytest.mark.shows("tab/worksheet/Apprenticeship | Take it back")
@pytest.mark.shows("tab/worksheet/Apprenticeship | Inspector: Form descriptions")
def test_an_art_shows_its_score_as_typed_and_saves_when_left(
    window: MainWindow, sagas: Path
) -> None:
    path = _open(window, sagas)
    assert _bars(window) == ["129 xp left", "80 levels left"]
    assert (_score(window, "Creo"), _score(window, "Ignem")) == ("9", "9")
    _type(window, "creo", "66")
    assert _score(window, "Creo") == "9 → 11" and _arts(path)["creo"] == 45
    assert _bars(window)[0] == "108 xp left"
    QTest.keyClick(_table(window).boxes["creo"], Qt.Key.Key_Escape)
    assert _score(window, "Creo") == "9"

    click_row(_step(window), "Ignem")
    inspected = " ".join(words(window.page()))
    assert "Fire" in inspected or "fire" in inspected

    # Tab goes down the column, saving what was typed, and a raised Art lifts
    # the limit of a spell of it.
    _type(window, "creo", "66")
    before = [_view(window, "Arts").columnWidth(column) for column in range(9)]
    QTest.keyClick(_table(window).boxes["creo"], Qt.Key.Key_Tab)
    QApplication.processEvents()
    assert _arts(path) == {"creo": 66, "ignem": 36}
    assert _score(window, "Creo") == "11"
    after = [_view(window, "Arts").columnWidth(column) for column in range(9)]
    assert after == before
    boxes = _table(window).boxes
    assert QApplication.focusWidget() in (
        boxes["intellego"],
        boxes["intellego"].lineEdit(),
    )
    assert _wrong(window) == {"Ball of Abysmal Flame": "✘ level 35, limit 28"}

    # An Art of 0 marks one that was within its limit, and leaves it known.
    _type(window, "ignem", "0")
    QTest.keyClick(_table(window).boxes["ignem"], Qt.Key.Key_Return)
    QApplication.processEvents()
    _type(window, "creo", "0")
    QTest.keyClick(_table(window).boxes["creo"], Qt.Key.Key_Return)
    QApplication.processEvents()
    assert _arts(path) == {}
    assert _wrong(window)["Ball of Abysmal Flame"] == "✘ level 35, limit 8"
    assert {each.id for each in _saved(path).spells} == {BALL, PALM}


@pytest.mark.shows(
    "tab/worksheet/Apprenticeship | Abilities table (xp boxes, scores, Specialty)"
)
@pytest.mark.shows("tab/worksheet/Apprenticeship | Add an Ability…")
def test_an_apprentices_elemental_forms_rise_together_beside_their_abilities(
    window: MainWindow, sagas: Path
) -> None:
    """One table's edit and the other's count against the same points, and
    both are saved."""
    hild = replace(
        MARCUS,
        type="companion",
        year_of_birth=1202,
        virtues_and_flaws=tuple(
            TakenEntry(id=each)
            for each in ("vf_the_gift", "vf_apprentice", "vf_elemental_magic")
        ),
    )
    path = _open(window, sagas, hild)
    said = " ".join(words(_step(window)))
    assert "Years served" in said and "experience so far" not in said
    was = _score(window, "Aquam")
    _type(window, "ignem", "60")
    assert _score(window, "Aquam").startswith(f"{was} → ")
    asked = answers(window, lambda box: None)
    press_on(_step(window), "Add an Ability…")
    assert asked == ["Add an Ability"]
    _type(window, "ab_magic_theory", "50")
    QApplication.processEvents()
    assert _arts(path)["ignem"] == 60
    QTest.keyClick(_table(window).boxes["ab_magic_theory"], Qt.Key.Key_Return)
    QApplication.processEvents()
    assert _saved(path).abilities == (AbilityXp(id="ab_magic_theory", xp=50),)


@pytest.mark.shows(
    "tab/worksheet/Apprenticeship | Inspector: spell description and parameters"
)
def test_a_spell_is_deleted_from_its_heading_its_menu_or_the_keyboard(
    window: MainWindow, sagas: Path
) -> None:
    path = _open(window, sagas)
    edit = button_of(_step(window), "Edit…", "spells")
    delete = button_of(_step(window), "Delete", "spells")
    assert not edit.isEnabled() and not delete.isEnabled()
    view = _view(window, "Spells")
    click_row(_step(window), "Palm of Flame")
    assert delete.isEnabled() and not edit.isEnabled()
    inspected = " ".join(words(window.page()))
    assert "Your limit" in inspected and "Intelligence" in inspected

    spot = view.visualRect(view.model().index(1, 0)).center()
    view.customContextMenuRequested.emit(QPoint(spot))
    menu = QApplication.activePopupWidget()
    assert isinstance(menu, QMenu)
    assert [act.text() for act in menu.actions()] == ["Delete", "", "Add Spells…"]
    menu.close()

    def cancel(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert "gets its 5 levels back" in box.says.text()
        press(box, "Cancel")

    asked = answers(window, cancel)
    delete.click()
    assert asked == ["Delete Palm of Flame?"]
    assert len(_saved(path).spells) == 2

    def agree(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        press(box, "Delete")

    answers(window, agree)
    view.setFocus()
    QTest.keyClick(view, Qt.Key.Key_Delete)
    QApplication.processEvents()
    assert _saved(path).spells == (TakenEntry(id=BALL),)
    assert _bars(window)[1] == "85 levels left"


@pytest.mark.shows("tab/worksheet/Apprenticeship | Add a spell…")
def test_several_spells_are_ticked_and_added_together(
    window: MainWindow, sagas: Path
) -> None:
    path = _open(window, sagas)

    def drive(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        field = box.findChild(ListedField)
        assert field is not None
        bar = field.bar
        assert not any(name.startswith("✘") for name in listed_in(box))
        shown, among = bar.count.text().split(" of ")
        assert shown == among and int(among) < len(field.listing.entries)
        listed_in(box)["Pilum of Fire"].setCheckState(Qt.CheckState.Checked)
        assert "Pilum of Fire" in box.says.text() and "60 levels left" in (
            box.says.text()
        )

        bar.show_all.click()
        whole = len(field.listing.entries)
        assert bar.count.text() == f"{whole} of {whole}"
        name = "✘ The Incantation of Lightning"
        lightning = listed_in(box)[name]
        assert lightning.text() == f"{name}  [limit 17, CrAu 35]"
        lightning.setCheckState(Qt.CheckState.Checked)
        # Hidden again, it is still ticked.
        bar.show_all.click()
        assert name not in listed_in(box)
        assert "The Incantation of Lightning" in box.says.text()
        press(box, "Add 2")

    asked = answers(window, drive)
    press_on(_step(window), "Add Spells…")
    assert asked == ["Add Spells"]
    assert {each.id for each in _saved(path).spells} == {BALL, PALM, PILUM, LIGHTNING}
    assert set(_wrong(window)) == {
        "Ball of Abysmal Flame",
        "The Incantation of Lightning",
    }
    assert _bars(window)[1] == "25 levels left"
