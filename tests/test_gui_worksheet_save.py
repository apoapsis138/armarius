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
    click_row,
    menu_of,
    pick_in_menu,
    picks_in_a_list,
    press,
    press_on,
    saga,
    sagas_fixture,  # noqa: F401
    typed,
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtCore import QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QContextMenuEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QMenu,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from armarius.commands import (
    Applied,
    Command,
    Desk,
    FinishCreation,
    Put,
    RecordsRead,
    SetCreationXp,
    XpSpend,
)
from armarius.gui.form_window import FormWindow
from armarius.gui.notice import Notice
from armarius.gui.step_abilities import AbilitiesTable
from armarius.gui.step_seasons import SeasonsTree
from armarius.gui.widgets import scroll_area_of
from armarius.gui.widgets.switches import StateSwitch
from armarius.gui.window import MainWindow
from armarius.gui.worksheet import WorksheetPage
from armarius.records import (
    AbilityXp,
    Character,
    CreationSpend,
    PersonalityTrait,
    TakenEntry,
)
from armarius.seats import DESKTOP, Viewer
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
    _, nova = _ten_abilities_nova()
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

    # Tab carries focus through every xp box in table order (xp -> specialty ->
    # next xp) without manually calling setFocus() after the first box.
    order = list(_table(window).boxes)
    assert len(order) >= 10
    _table(window).boxes[order[0]].setFocus()
    for index, key in enumerate(order[:10], start=1):
        focused = QApplication.focusWidget()
        assert focused in (
            _table(window).boxes[key],
            _table(window).boxes[key].lineEdit(),
        )
        _table(window).boxes[key].selectAll()
        QTest.keyClicks(focused, str(5 + index))
        QTest.keyClick(focused, Qt.Key.Key_Tab)
        QApplication.processEvents()
        spec_focus = QApplication.focusWidget()
        assert spec_focus is _table(window).specialties[key]
        QTest.keyClick(spec_focus, Qt.Key.Key_Tab)
        QApplication.processEvents()
    saved_xp = {
        f"{a.id} {a.detail}".rstrip().lower(): a.xp for a in _saved(path).abilities
    }
    for index, key in enumerate(order[:10], start=1):
        base = 75 if key.startswith("ab_living_language") else 0
        assert saved_xp[key] == base + 5 + index

    # Spaces-only Specialty clears back to saved text on leave without saving.
    _check_spaces_clear_and_zero_tab_keeps_focus(window)

    spin = _table(window).boxes["ab_swim"]
    spin.setFocus()
    QTest.keyClick(spin, Qt.Key.Key_Up)
    assert spin.value() == 6
    QTest.keyClick(spin, Qt.Key.Key_Tab)
    QApplication.processEvents()
    assert {a.id: a.xp for a in _saved(path).abilities}["ab_swim"] == 6

    spin = _table(window).boxes["ab_swim"]
    spin.setFocus()
    spin.selectAll()
    QTest.keyClick(spin, Qt.Key.Key_Backspace)
    assert spin.lineEdit().text() == ""
    QTest.keyClick(spin, Qt.Key.Key_Escape)
    assert spin.value() == 6 and spin.lineEdit().text() == "6"

    spin.selectAll()
    QTest.keyClick(spin, Qt.Key.Key_Backspace)
    QTest.keyClick(spin, Qt.Key.Key_Tab)
    QApplication.processEvents()
    assert "ab_swim" not in {a.id for a in _saved(path).abilities}


def _check_spaces_clear_and_zero_tab_keeps_focus(window: MainWindow) -> None:
    spec = _table(window).specialties["ab_brawl"]
    spec.setFocus()
    QTest.keyClicks(spec, "  ")
    QTest.keyClick(spec, Qt.Key.Key_Tab)
    QApplication.processEvents()
    assert _table(window).specialties["ab_brawl"].text() == ""
    assert not _table(window).editing.specialties

    brawl = _table(window).boxes["ab_brawl"]
    brawl.setFocus()
    brawl.selectAll()
    QTest.keyClicks(brawl, "0")
    QTest.keyClick(brawl, Qt.Key.Key_Tab)
    QApplication.processEvents()
    assert "ab_brawl" not in _table(window).boxes
    focused = QApplication.focusWidget()
    assert focused in (
        _table(window).boxes["ab_charm"],
        _table(window).boxes["ab_charm"].lineEdit(),
    )
    # Typing immediately replaces Charm's selected value (9) instead of prepending.
    QTest.keyClicks(focused, "7")
    assert _table(window).boxes["ab_charm"].value() == 7
    QTest.keyClick(focused, Qt.Key.Key_Escape)
    assert _table(window).boxes["ab_charm"].value() == 9


def test_zeroing_before_shut_row_skips_to_next_open_and_in_play_explains(
    window: MainWindow, sagas: Path
):
    """Clearing Guile to 0 on Early Childhood skips the shut Native Language
    row and lands on Swim with its value selected; another seat moving the
    character to In Play while a box is dirty explains why the edit was lost."""
    childhood = "stage_childhood"
    nova = replace(
        NOVA,
        abilities=(
            AbilityXp(id="ab_living_language", detail="German", xp=75),
            AbilityXp(id="ab_awareness", xp=10),
            AbilityXp(id="ab_guile", xp=5),
            AbilityXp(id="ab_swim", xp=5),
        ),
        creation_ledger=(
            CreationSpend(
                budget="stage_native_language",
                target="ab_living_language",
                detail="German",
                amount=75,
            ),
            CreationSpend(budget=childhood, target="ab_awareness", amount=10),
            CreationSpend(budget=childhood, target="ab_guile", amount=5),
            CreationSpend(budget=childhood, target="ab_swim", amount=5),
        ),
    )
    path = _sheet_of(window, sagas, nova)
    window.activateWindow()
    QApplication.processEvents()
    window.open_worksheet("ch-nova")
    click_rail(_worksheet(window).codex, "Early Childhood")
    QApplication.processEvents()

    guile = _table(window).boxes["ab_guile"]
    guile.setFocus()
    guile.selectAll()
    QTest.keyClicks(guile, "0")
    QTest.keyClick(guile, Qt.Key.Key_Tab)
    QApplication.processEvents()
    assert "ab_guile" not in _table(window).boxes
    focused = QApplication.focusWidget()
    assert focused in (
        _table(window).boxes["ab_swim"],
        _table(window).boxes["ab_swim"].lineEdit(),
    )
    QTest.keyClicks(focused, "9")
    assert _table(window).boxes["ab_swim"].value() == 9

    # Another seat moves Nova to In Play while Swim is still dirty: explains why.
    refusals: list[str] = []
    answers(window, lambda box: refusals.append(box.windowTitle()))
    with SagaReader.open(path) as reader:
        version = reader.get(Character, "ch-nova").version
    _elsewhere(
        window,
        FinishCreation(
            actor=Desk(), read=RecordsRead({"ch-nova": version}), character_id="ch-nova"
        ),
    )
    QApplication.processEvents()
    QApplication.processEvents()
    assert refusals == ["These Changes Weren't Saved"]
    assert _saved(path).play_state == "In Play"


def test_player_view_stays_off_while_an_edit_is_refused(
    window: MainWindow, sagas: Path
):
    """The refusal is the storyguide's to read, so it never opens over a page
    drawn for the players."""
    path = _sheet_of(window, sagas)
    window.open_worksheet("ch-nova")
    click_rail(_worksheet(window).codex, "Later Life")
    _type_xp(window, "ab_awareness", "30")
    with SagaReader.open(path) as reader:
        version = reader.get(Character, "ch-nova").version
    _elsewhere(
        window,
        FinishCreation(
            actor=Desk(), read=RecordsRead({"ch-nova": version}), character_id="ch-nova"
        ),
    )
    viewers: list[Viewer] = []
    titles = answers(window, lambda _: viewers.append(window.viewer))
    [eye] = [
        each
        for each in window.findChildren(QPushButton)
        if each.accessibleName() == "Player view"
    ]
    eye.click()
    assert not eye.isChecked()
    QApplication.processEvents()
    assert titles == ["These Changes Weren't Saved"] and viewers == [DESKTOP]
    eye.click()
    assert eye.isChecked() and window.crumb_names() == ["Sagas", "Durenmar"]


def test_real_refusal_notice_and_row_menu_with_dirty_box_do_not_crash_or_vanish(
    window: MainWindow, sagas: Path
):
    """A real modal refusal Notice after Enter does not crash when the queued
    redraw fires, and right-clicking another row while a box is dirty keeps the
    menu open while saving the dirty box."""
    _, nova = _ten_abilities_nova()
    path = _sheet_of(window, sagas, nova)
    window.open_worksheet("ch-nova")
    click_rail(_worksheet(window).codex, "Later Life")

    # Right-click Guile's xp box while Awareness has an unsaved edit: menu stays
    # open across event ticks while Awareness commits cleanly.
    _type_xp(window, "ab_awareness", "30")
    guile_edit = _table(window).boxes["ab_guile"].lineEdit()
    center = guile_edit.rect().center()
    QTest.mousePress(guile_edit, Qt.MouseButton.RightButton, pos=center)
    QTest.mouseRelease(guile_edit, Qt.MouseButton.RightButton, pos=center)
    QApplication.sendEvent(
        guile_edit,
        QContextMenuEvent(
            QContextMenuEvent.Reason.Mouse, center, guile_edit.mapToGlobal(center)
        ),
    )
    QTest.qWait(150)
    menu = QApplication.activePopupWidget()
    assert isinstance(menu, QMenu) and menu.isVisible()
    assert _awareness(path) == 30
    menu.close()
    QApplication.processEvents()

    # Stale conflict on Enter with the real modal Notice (not stubbed):
    # Notice opens and closes cleanly with no deleted-widget crash.
    _type_xp(window, "ab_swim", "12")
    with SagaReader.open(path) as reader:
        version = reader.get(Character, "ch-nova").version
    _elsewhere(
        window,
        SetCreationXp(
            actor=Desk(),
            read=RecordsRead({"ch-nova": version}),
            character_id="ch-nova",
            budget=LATER,
            spends=(XpSpend(target="ab_swim", amount=15),),
        ),
    )
    seen_notices: list[str] = []

    def dismiss_real_notice() -> None:
        for top in QApplication.topLevelWidgets():
            if isinstance(top, Notice) and top.isVisible():
                seen_notices.append(top.windowTitle())
                top.accept()

    timer = QTimer()
    timer.setInterval(10)
    timer.timeout.connect(dismiss_real_notice)
    timer.start()
    try:
        QTest.keyClick(_table(window).boxes["ab_swim"], Qt.Key.Key_Return)
        QTest.qWait(120)
    finally:
        timer.stop()
    assert seen_notices == ["These Changes Weren't Saved"]
    assert _table(window).boxes["ab_swim"].value() == 15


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
    area = scroll_area_of(window.page())
    assert area is not None and area.verticalScrollBar().maximum()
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
    area = scroll_area_of(window.page())
    assert area is not None and area.verticalScrollBar().value() == 40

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
    page = scroll_area_of(window.page())
    assert page is not None and page.verticalScrollBar().maximum()
    page.verticalScrollBar().setValue(0)
    box = _table(window).boxes["ab_awareness"]
    _wheel(box)
    assert page.verticalScrollBar().value() > 0
    assert box.value() == 5 and not box.hasFocus()


def _years(window: MainWindow) -> SeasonsTree:
    tree = _step(window).findChild(SeasonsTree)
    assert tree is not None
    return tree


def _open_years(window: MainWindow) -> list[str]:
    tree = _years(window)
    top = [tree.model().index(row, 0) for row in range(tree.model().rowCount())]
    return [year.data() for year in top if tree.isExpanded(year)]


def _flip(window: MainWindow) -> None:
    (switch,) = _step(window).findChildren(StateSwitch)
    assert switch.isEnabled()
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton)
    QApplication.processEvents()


def test_a_step_is_switched_to_seasons_and_each_is_edited_and_dropped(
    window: MainWindow, sagas: Path
):
    """Later Life is then planned a season at a time (DE p. 55)."""
    path = _sheet_of(window, sagas)
    window.open_worksheet("ch-nova")
    click_rail(_worksheet(window).codex, "Later Life")
    assert _table(window)
    replaces = answers(window, lambda box: press(_form(box), "Replace"))
    _flip(window)
    assert replaces == ["Plan season by season?"]
    assert _saved(path).seasons_start_age == 5
    step = _step(window)
    assert not step.findChildren(AbilitiesTable)
    assert "Age 5 in Spring 1205 to Spring 1220: 60 seasons." in words(step)
    assert _open_years(window) == []

    click_row(step, "1205")
    QTest.keyClick(_years(window), Qt.Key.Key_Right)
    assert _open_years(window) == ["1205"]
    assert menu_of(step, "Spring") == ["Edit…"]

    def trains(box: QDialog) -> None:
        form = _form(box)
        picks_in_a_list(window, box, "Activity", "Trained")
        typed(form, "Teacher's name", "Old Wat")
        picks_in_a_list(window, box, "Ability", "Brawl")
        press(form, "Save")

    edits = answers(window, trains)
    click_row(step, "Spring")
    press_on(step, "Edit")
    assert edits == ["Plan Season"]
    assert _open_years(window) == ["1205"]
    step = _step(window)
    assert "Trained: Old Wat (typed)" in words(step)
    assert menu_of(step, "Spring") == ["Edit…", "Drop"]
    drops = answers(window, lambda box: press(_form(box), "Drop"))
    pick_in_menu(step, "Spring", "Drop")
    assert drops == ["Drop Spring 1205?"]
    assert "Trained: Old Wat (typed)" not in words(_step(window))

    _flip(window)
    assert _saved(path).seasons_start_age is None and _table(window)


def _form(box: QDialog) -> FormWindow:
    assert isinstance(box, FormWindow)
    return box
