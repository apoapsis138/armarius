"""The Apprenticeship step on the desktop: typing in the Arts grid, the Spells
table and its menus, and adding several spells at once."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from conftest import saga_snapshot, taken_as
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    button_of,
    click_rail,
    click_row,
    listed_in,
    pick,
    press,
    press_on,
    rows,
    saga,
    sagas_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QMenu,
    QPushButton,
    QSpinBox,
    QTableView,
    QWidget,
)
from sources_kit import pack, with_sources
from test_port_apprenticeship import (
    BALL,
    LIGHTNING,
    MARCUS,
    PALM,
    PILUM,
    SPELLS,
)

from armarius.gui.form_window import FormWindow
from armarius.gui.listed_field import ListedField
from armarius.gui.points_strip import PointsBar
from armarius.gui.step_abilities import AbilitiesTable
from armarius.gui.window import MainWindow
from armarius.gui.worksheet import WorksheetPage
from armarius.port import Fact
from armarius.records import AbilityXp, Character, CreationSpend, TakenEntry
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


SPELL_ROWS = f"spells:{SPELLS}"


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
    pilum = CreationSpend(budget=SPELLS, buys="spells", target=PILUM, amount=20)
    knows = replace(
        MARCUS,
        spells=(*MARCUS.spells, TakenEntry(id=PILUM)),
        creation_ledger=(*MARCUS.creation_ledger, pilum),
    )
    path = _open(window, sagas, knows)
    assert _bars(window) == ["129 xp left", "60 levels left"]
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

    # Lowered Arts mark Pilum of Fire, which was within its limit, and leave it
    # known.
    _type(window, "ignem", "0")
    QTest.keyClick(_table(window).boxes["ignem"], Qt.Key.Key_Return)
    QApplication.processEvents()
    _type(window, "creo", "0")
    QTest.keyClick(_table(window).boxes["creo"], Qt.Key.Key_Return)
    QApplication.processEvents()
    assert _arts(path) == {}
    assert _wrong(window) == {
        "Ball of Abysmal Flame": "✘ level 35, limit 8",
        "Pilum of Fire": "✘ level 20, limit 8",
    }
    assert {each.id for each in _saved(path).spells} == {BALL, PALM, PILUM}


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

    # An Ability with no xp is let go of on another step, and every table here
    # can still be chosen in.
    page = window.page()
    assert isinstance(page, WorksheetPage)
    _table(window).hold_added(("ab_swim", ""))
    click_rail(page.codex, "Later Life")
    click_rail(page.codex, "Apprenticeship")
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    for name in ("Ignem", "Palm of Flame"):
        click_row(_step(window), name)
        assert page.picks.chosen is not None


@pytest.mark.shows(
    "tab/worksheet/Apprenticeship | Inspector: spell description and parameters"
)
def test_a_spell_is_deleted_from_its_heading_its_menu_or_the_keyboard(
    window: MainWindow, sagas: Path
) -> None:
    path = _open(window, sagas)
    edit = button_of(_step(window), "Edit…", SPELL_ROWS)
    delete = button_of(_step(window), "Delete", SPELL_ROWS)
    assert not edit.isEnabled() and not delete.isEnabled()
    view = _view(window, "Spells")
    click_row(_step(window), "Palm of Flame")
    assert delete.isEnabled() and not edit.isEnabled()
    inspected = " ".join(words(window.page()))
    for said in ("Your limit", "Intelligence", "A flame leaps up in your palm"):
        assert said in inspected
    for said in ("Touch", "Concentration", "Individual"):
        assert said in inspected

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

    before = saga_snapshot(path)
    asked = answers(window, cancel)
    delete.click()
    assert asked == ["Delete Palm of Flame?"]
    assert saga_snapshot(path) == before

    def agree(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        press(box, "Delete")

    answers(window, agree)
    view.setFocus()
    QTest.keyClick(view, Qt.Key.Key_Delete)
    QApplication.processEvents()
    assert _saved(path).spells == (TakenEntry(id=BALL),)
    assert _bars(window)[1] == "85 levels left"


_RITUAL_SPELL = {
    "id": "practice:aegis_old_well",
    "kind": "spell",
    "name": "Aegis of the Old Well",
    "technique": "rego",
    "form": "vim",
    "level": 5,
    "range": "Touch",
    "duration": "Year",
    "target": "Boundary",
    "ritual": True,
    "text": "Wards the covenant well.",
    "book": "Practice Pack",
    "verified": False,
}


def _open_with_ritual(window: MainWindow, sagas: Path) -> Path:
    path = saga(sagas, records=(MARCUS,))
    with_sources(path, sagas, ("PP", "Practice Pack", pack(sagas, _RITUAL_SPELL)))
    window.open_saga(path)
    window.open_worksheet(MARCUS.id)
    page = window.page()
    assert isinstance(page, WorksheetPage)
    click_rail(page.codex, "Apprenticeship")
    QApplication.processEvents()
    return path


@pytest.mark.shows("tab/worksheet/Apprenticeship | Add a spell…")
def test_several_spells_are_ticked_and_added_together(
    window: MainWindow, sagas: Path
) -> None:
    path = _open_with_ritual(window, sagas)

    def drive(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        field = box.findChild(ListedField)
        assert field is not None
        bar = field.bar
        assert not bar.findChildren(QSpinBox)
        assert not any(name.startswith("✘") for name in listed_in(box))
        assert not box.confirm.isEnabled()
        shown, among = bar.count.text().split(" of ")
        assert shown == among and int(among) < len(field.listing.entries)
        bar.search.setText("pilum")
        assert set(listed_in(box)) == {"Pilum of Fire"}
        bar.search.clear()
        chips = {b.text(): b for b in bar.findChildren(QPushButton)}
        chips["Ritual"].click()
        assert set(listed_in(box)) == {"Aegis of the Old Well"}
        chips["Formulaic"].click()
        assert "Aegis of the Old Well" not in listed_in(box)
        bar.clear_filters()
        boxes = {each.accessibleName(): each for each in bar.findChildren(QComboBox)}
        for name, value in (("Technique", "Creo"), ("Form", "Ignem")):
            boxes[name].setCurrentText(value)
            facets = {entry.cells[0]: entry.facets for entry in field.listing.entries}
            found = listed_in(box)
            assert len(found) > 1
            assert all(Fact(label=name, value=value) in facets[n] for n in found)
        found["Pilum of Fire"].setCheckState(Qt.CheckState.Checked)
        bar.clear_filters()
        assert "Pilum of Fire" in box.says.text() and "60 levels left" in (
            box.says.text()
        )

        bar.show_all.click()
        whole = len(field.listing.entries)
        assert bar.count.text() == f"{whole} of {whole}" and not field.listing.headed
        name = "✘ The Incantation of Lightning"
        lightning = listed_in(box)[name]
        assert lightning.text() == f"{name}  CrAu 35  DE"
        lightning.setCheckState(Qt.CheckState.Checked)
        # Hidden again, it is still ticked.
        bar.show_all.click()
        assert name not in listed_in(box)
        assert "The Incantation of Lightning" in box.says.text()
        press(box, "Add 2" if agrees else "Cancel")

    before = saga_snapshot(path)
    agrees = False
    asked = answers(window, drive, drive)
    press_on(_step(window), "Add Spells…")
    assert asked == ["Add Spells"] and saga_snapshot(path) == before
    agrees = True
    press_on(_step(window), "Add Spells…")
    assert {each.id for each in _saved(path).spells} == {BALL, PALM, PILUM, LIGHTNING}
    assert set(_wrong(window)) == {
        "Ball of Abysmal Flame",
        "The Incantation of Lightning",
    }
    assert _bars(window)[1] == "25 levels left"


def test_a_worksheet_spell_is_marked_within_the_focus(
    window: MainWindow, sagas: Path
) -> None:
    focus = taken_as("vf_major_magical_focus", "fire", copy_id="focus")
    held = (*MARCUS.virtues_and_flaws, focus)
    path = _open(window, sagas, replace(MARCUS, virtues_and_flaws=held))
    name = "Ball of Abysmal Flame"
    assert _wrong(window) == {name: "✘ level 35, limit 26"}
    click_row(_step(window), name)

    def tick(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        field = rows(box)["Within my Focus"]
        assert isinstance(field, QCheckBox) and not field.isChecked()
        field.click()
        press(box, "Save")

    asked = answers(window, tick)
    press_on(_step(window), "Edit…", SPELL_ROWS)
    assert asked == [f"Edit {name}"]
    model = _view(window, "Spells").model()
    assert model.index(0, 3).data() == "35 †" and model.columnCount() == 4
    assert any(
        said.startswith("† Within Magical Focus") for said in words(_step(window))
    )
    assert _saved(path).spells[1] == TakenEntry(id=BALL, within_focus=True)


@pytest.mark.shows("tab/worksheet/Apprenticeship | Choose Parens")
def test_a_parens_is_chosen_and_stays_shown_while_xp_is_typed(
    window: MainWindow, sagas: Path
) -> None:
    severinus = Character(
        id="ch-severinus", name="Severinus", type="magus", house="house_bonisagus"
    )
    path = saga(sagas, records=(MARCUS, severinus))
    window.open_saga(path)
    window.open_worksheet(MARCUS.id)
    page = window.page()
    assert isinstance(page, WorksheetPage)
    click_rail(page.codex, "Apprenticeship")

    def parens() -> list[str]:
        said = words(_step(window))
        at = said.index("Parens")
        return said[at : at + 2]

    def choose(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert list(rows(box)) == ["Parens", "Parens's name"]
        pick(box, "Parens", severinus.id)
        QApplication.processEvents()
        assert list(rows(box)) == ["Parens"]
        press(box, "Save")

    assert parens() == ["Parens", "—"]
    asked = answers(window, choose)
    press_on(_step(window), "Choose Parens")
    assert asked == ["Choose Parens"]
    assert _saved(path).parens_id == severinus.id
    assert parens() == ["Parens", "Severinus ex Bonisagus"]
    _type(window, "creo", "66")
    assert parens() == ["Parens", "Severinus ex Bonisagus"]
