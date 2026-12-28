"""Creation Worksheet save-as-you-go focus, concurrency, and flush tests."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from gui_kit import (
    WAIT,
    answers,
    app_fixture,  # noqa: F401
    click_rail,
    press,
    press_on,
    saga,
    sagas_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
)
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from armarius.commands import Applied, Command, Desk, Put, RecordsRead
from armarius.gui.form_window import FormWindow
from armarius.gui.step_abilities import AbilitiesTable
from armarius.gui.window import MainWindow
from armarius.gui.worksheet import WorksheetPage
from armarius.records import (
    AbilityXp,
    Character,
    CreationSpend,
    PersonalityTrait,
    TakenEntry,
)
from armarius.store import SagaReader

LATER = "stage_later_life"
NOVA = Character(
    id="ch-nova",
    name="Nova",
    type="companion",
    play_state="In Creation",
    year_of_birth=1200,
    intelligence=1,
    abilities=(
        AbilityXp(id="ab_living_language", detail="German", xp=75),
        AbilityXp(id="ab_awareness", xp=15),
    ),
    virtues_and_flaws=(TakenEntry(id="vf_tough"),),
    personality_traits=(PersonalityTrait(name="Brave", score=3),),
    creation_ledger=(
        CreationSpend(
            budget="stage_native_language",
            target="ab_living_language",
            detail="German",
            amount=75,
        ),
        CreationSpend(budget="stage_childhood", target="ab_awareness", amount=10),
        CreationSpend(budget=LATER, target="ab_awareness", amount=5),
    ),
)


def _sheet_of(window: MainWindow, sagas: Path, nova: Character = NOVA) -> Path:
    path = saga(sagas, records=(nova,))
    window.open_saga(path)
    window.open_character("ch-nova")
    return path


def _saved(path: Path) -> Character:
    with SagaReader.open(path) as reader:
        return reader.get(Character, "ch-nova").record


def _worksheet(window: MainWindow) -> WorksheetPage:
    page = window.page()
    assert isinstance(page, WorksheetPage)
    return page


def _step(window: MainWindow) -> QWidget:
    step = _worksheet(window).codex.pages.currentWidget()
    assert step is not None
    return step


def _table(window: MainWindow) -> AbilitiesTable:
    table = _step(window).findChild(AbilitiesTable)
    assert table is not None
    return table


def _type_xp(window: MainWindow, row: str, xp: str) -> None:
    box = _table(window).boxes[row]
    box.setFocus()
    box.selectAll()
    QTest.keyClicks(box, xp)


def _elsewhere(window: MainWindow, command: Command) -> None:
    assert window.saga is not None
    assert isinstance(window.saga.writer.submit(command).result(WAIT), Applied)


def _awareness(path: Path) -> int:
    return {each.id: each.xp for each in _saved(path).abilities}["ab_awareness"]


def _moved(window: MainWindow, *drives: Callable[[QDialog], Any]) -> list[str]:
    titles = answers(window, *drives)
    click_rail(_worksheet(window).codex, "Finishing Touches")
    press_on(_step(window), "Move to In Play")
    return titles


def _move_anyway(box: QDialog) -> None:
    assert isinstance(box, FormWindow)
    said = box.says.text()
    assert "Later Life:" in said and "leaves them unspent" in said
    press(box, "Move Anyway")


def _ten_abilities_nova() -> tuple[tuple[str, ...], Character]:
    ten = (
        "ab_athletics",
        "ab_awareness",
        "ab_brawl",
        "ab_charm",
        "ab_folk_ken",
        "ab_guile",
        "ab_hunt",
        "ab_ride",
        "ab_stealth",
        "ab_swim",
    )
    nova = replace(
        NOVA,
        abilities=(NOVA.abilities[0], *(AbilityXp(id=ab, xp=5) for ab in ten)),
        creation_ledger=(
            NOVA.creation_ledger[0],
            *(CreationSpend(budget=LATER, target=ab, amount=5) for ab in ten),
        ),
    )
    return ten, nova


def test_tabbing_arrows_and_blank_boxes_save_as_you_go(window: MainWindow, sagas: Path):
    """Leaving unchanged sends nothing; tabbing through ten boxes, adjusting
    with arrows, and clearing a box to blank all save cleanly."""
    ten, nova = _ten_abilities_nova()
    path = _sheet_of(window, sagas, nova)
    window.open_worksheet("ch-nova")
    click_rail(_worksheet(window).codex, "Later Life")

    with SagaReader.open(path) as reader:
        before_counter = reader.change_counter
    box = _table(window).boxes["ab_athletics"]
    box.setFocus()
    QTest.keyClick(box, Qt.Key.Key_Tab)
    QApplication.processEvents()
    with SagaReader.open(path) as reader:
        assert reader.change_counter == before_counter

    for index, ab in enumerate(ten, start=1):
        spin = _table(window).boxes[ab]
        spin.setFocus()
        spin.selectAll()
        QTest.keyClicks(spin, str(5 + index))
        QTest.keyClick(spin, Qt.Key.Key_Tab)
        QApplication.processEvents()
    saved_xp = {a.id: a.xp for a in _saved(path).abilities}
    for index, ab in enumerate(ten, start=1):
        assert saved_xp[ab] == 5 + index

    spin = _table(window).boxes["ab_swim"]
    spin.setFocus()
    QTest.keyClick(spin, Qt.Key.Key_Up)
    assert spin.value() == 16
    QTest.keyClick(spin, Qt.Key.Key_Tab)
    QApplication.processEvents()
    assert {a.id: a.xp for a in _saved(path).abilities}["ab_swim"] == 16

    spin = _table(window).boxes["ab_swim"]
    spin.setFocus()
    spin.selectAll()
    QTest.keyClick(spin, Qt.Key.Key_Backspace)
    assert spin.lineEdit().text() == ""
    QTest.keyClick(spin, Qt.Key.Key_Escape)
    assert spin.value() == 16 and spin.lineEdit().text() == "16"

    spin.selectAll()
    QTest.keyClick(spin, Qt.Key.Key_Backspace)
    QTest.keyClick(spin, Qt.Key.Key_Tab)
    QApplication.processEvents()
    assert "ab_swim" not in {a.id for a in _saved(path).abilities}


def test_redraw_while_typing_help_click_play_and_close_preserve_edits(
    window: MainWindow, sagas: Path
):
    """Another seat's redraw keeps focus, selection, scroll and half-typed
    text; Help, mid-click button press, Move to In Play, and closing the
    window all flush dirty edits cleanly."""
    _, nova = _ten_abilities_nova()
    path = _sheet_of(window, sagas, nova)
    window.open_worksheet("ch-nova")
    click_rail(_worksheet(window).codex, "Later Life")

    window.resize(1100, 560)
    QApplication.processEvents()
    area = _step(window)
    assert isinstance(area, QScrollArea) and area.verticalScrollBar().maximum()
    area.verticalScrollBar().setValue(40)
    typing = _table(window).boxes["ab_awareness"]
    typing.setFocus()
    typing.selectAll()
    QTest.keyClicks(typing, "25")
    typing.lineEdit().setSelection(0, 1)
    with SagaReader.open(path) as reader:
        version = reader.get(Character, "ch-nova").version
    _elsewhere(
        window,
        Put(
            actor=Desk(),
            read=RecordsRead({"ch-nova": version}),
            record=replace(_saved(path), name="Nova Redrawn"),
            words="Renamed.",
        ),
    )
    QApplication.processEvents()
    again = _table(window).boxes["ab_awareness"]
    assert again.value() == 25 and again.hasFocus()
    assert (again.lineEdit().cursorPosition(), again.lineEdit().selectedText()) == (
        1,
        "2",
    )
    assert isinstance(_step(window), QScrollArea)
    assert _step(window).verticalScrollBar().value() == 40

    window.help.open()
    QApplication.processEvents()
    assert _awareness(path) == 25
    window.help.close()
    QApplication.processEvents()

    window.resize(1100, 900)
    QApplication.processEvents()
    _type_xp(window, "ab_awareness", "30")
    asked = answers(window, lambda box: box.reject())
    add_btn = next(
        b
        for b in _step(window).findChildren(QPushButton)
        if b.text() == "Add an Ability…"
    )
    QTest.mousePress(add_btn, Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    QTest.mouseRelease(add_btn, Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    assert asked == ["Add an Ability"] and _awareness(path) == 30

    _type_xp(window, "ab_awareness", "20")
    titles = _moved(window, _move_anyway)
    assert titles == ["Move Nova Redrawn to In Play?"]
    assert _saved(path).play_state == "In Play" and _awareness(path) == 20

    answers(window, lambda box: press(box, "Yes"))
    press_on(window.page(), "In Play")
    click_rail(_worksheet(window).codex, "Later Life")
    _type_xp(window, "ab_awareness", "35")
    window.close()
    assert _awareness(path) == 35


def _wheel(widget: QWidget) -> None:
    """Turn the wheel one notch down over `widget`, as the mouse does."""
    window = widget.window()
    place = widget.mapTo(window, widget.rect().center())
    QTest.wheelEvent(window.windowHandle(), QPointF(place), QPoint(0, -120))
    QApplication.processEvents()


def _caret_stays(window: MainWindow) -> None:
    """Drawn again while a number is typed, the caret and what is selected stay
    as they were."""
    _type_xp(window, "ab_awareness", "15")
    for start, length, caret, selected in (
        (1, 0, 1, ""),
        (0, 1, 1, "1"),
        (2, -1, 1, "5"),
    ):
        typing = _table(window).boxes["ab_awareness"]
        typing.setFocus()
        typing.lineEdit().setSelection(start, length)
        window.redraw_in_place()
        again = _table(window).boxes["ab_awareness"]
        assert again is not typing and again.hasFocus()
        line = again.lineEdit()
        assert (line.cursorPosition(), line.selectedText()) == (caret, selected)
    QTest.keyClick(_table(window).boxes["ab_awareness"], Qt.Key.Key_Escape)


def test_the_wheel_over_a_box_scrolls_the_page_and_changes_nothing(
    window: MainWindow, sagas: Path
):
    _sheet_of(window, sagas)
    window.open_worksheet("ch-nova")
    click_rail(_worksheet(window).codex, "Later Life")
    _caret_stays(window)
    area, inside = QScrollArea(), QWidget()
    column = QVBoxLayout(inside)
    number, choice, written = QSpinBox(), QComboBox(), QComboBox()
    written.setEditable(True)
    for each in (choice, written):
        each.addItems(["Creo", "Intellego", "Muto"])
    number.setValue(5)
    for each in (number, choice, written):
        column.addWidget(each)
    column.addStretch(1)
    inside.setFixedHeight(2000)
    area.setWidget(inside)
    area.resize(300, 300)
    area.show()
    area.setFocus()
    for box in (number, choice, written):
        area.verticalScrollBar().setValue(0)
        _wheel(box)
        assert area.verticalScrollBar().value() > 0, box
        assert not box.hasFocus()
    assert (number.value(), choice.currentIndex(), written.currentIndex()) == (5, 0, 0)
    area.activateWindow()
    for box in (number, choice):
        box.setFocus()
        assert box.hasFocus()
        area.verticalScrollBar().setValue(0)
        _wheel(box)
        assert area.verticalScrollBar().value() > 0, box
    assert (number.value(), choice.currentIndex()) == (5, 0)
    QTest.keyClick(number, Qt.Key.Key_Up)
    QTest.keyClick(choice, Qt.Key.Key_Down)
    assert (number.value(), choice.currentIndex()) == (6, 1)
    area.close()

    window.resize(1100, 560)
    QApplication.processEvents()
    page = _step(window)
    assert isinstance(page, QScrollArea) and page.verticalScrollBar().maximum()
    page.verticalScrollBar().setValue(0)
    box = _table(window).boxes["ab_awareness"]
    _wheel(box)
    assert page.verticalScrollBar().value() > 0
    assert box.value() == 5 and not box.hasFocus()
