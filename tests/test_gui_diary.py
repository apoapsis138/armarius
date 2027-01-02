"""The Diary chapter of a Character sheet, by its controls: what it lists, what
narrows it, and entries typed, edited, Removed and Put Back there."""

from __future__ import annotations

from collections.abc import Callable
from html import unescape
from pathlib import Path
from typing import Any

import pytest
from conftest import damage_saga, keep_line
from gui_kit import (
    FLAMMA,
    answers,
    app_fixture,  # noqa: F401
    buttons_of,
    click_row,
    menu_of,
    open_chapter,
    pick,
    pick_in_menu,
    press,
    press_on,
    saga,
    sagas_fixture,  # noqa: F401
    tables,
    typed,
    wait_until,
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QLineEdit,
    QMenu,
)

from armarius.diary_lines import Brief, TypedText
from armarius.gui import motion
from armarius.gui.diary_list import DiaryList
from armarius.gui.form_window import FormWindow
from armarius.gui.widgets import codex_of
from armarius.gui.widgets.rows import ENDS_APART
from armarius.gui.window import MainWindow
from armarius.port.diary import DiaryAsk
from armarius.records import SagaDate
from armarius.store import SagaStore

WHO = FLAMMA.id
TODAY = SagaDate(year=1220, month=3, day=1)
LAMP = "The Lamp of Bonisagus"
READ = Brief(did=f"Read {LAMP}", unnamed="Read a book", gained="15 xp", titles=(LAMP,))
IN_FULL = f"Flamma spent Winter 1219 reading {LAMP}."
type Opens = Callable[[Callable[[SagaStore], None]], Path]


@pytest.fixture(name="opened")
def opened_fixture(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
) -> Opens:
    """Opens the Diary of Flamma once `write` has written in it."""
    monkeypatch.setenv(motion.ENV_VAR, "off")

    def opens(write: Callable[[SagaStore], None]) -> Path:
        path = saga(sagas, records=(FLAMMA,))
        with SagaStore.open(path) as store:
            write(store)
        window.open_saga(path)
        window.open_character(WHO)
        open_chapter(window, "Diary")
        return path

    return opens


def _a_few(store: SagaStore) -> None:
    winter, june = (
        SagaDate(year=1220, month=2, day=28),
        SagaDate(year=1219, month=6, day=1),
    )
    with store.write() as tx:
        about = {WHO}
        study = {"kind": "season", "activity": "Study"}
        keep_line(tx, winter, "", IN_FULL, about, brief=READ, **study)
        keep_line(tx, june, "", "Went to Durenmar.", about, kind="day")
        keep_line(tx, TODAY, "", "Planned Spring.", about, kind="plan")
        keep_line(tx, TODAY, "", "Was hurt.", about, kind="wound", undone=True)


def _diary(window: MainWindow) -> DiaryList:
    (found,) = window.page().findChildren(DiaryList)
    return found


def _listed(window: MainWindow, column: int = 2) -> list[str]:
    found = tables(_diary(window))
    if not found:
        return []
    model = found[0].model()
    return [str(model.index(row, column).data()) for row in range(model.rowCount())]


def _told(window: MainWindow) -> str:
    codex = codex_of(window.page())
    assert codex is not None
    return unescape(" ".join(words(codex.inspector)))


def _choose(window: MainWindow, which: str, value: str) -> None:
    (box,) = [
        x for x in _diary(window).findChildren(QComboBox) if x.accessibleName() == which
    ]
    box.setCurrentIndex(box.findData(value))
    QApplication.processEvents()


def _show_all(window: MainWindow) -> None:
    box = _diary(window).findChild(QCheckBox)
    assert box is not None
    box.click()


@pytest.mark.shows("tab/character/Diary | Diary: filter bar")
def test_the_diary_is_narrowed_by_each_control(window: MainWindow, opened: Opens):
    opened(_a_few)
    read = f"Read {LAMP}: 15 xp"
    assert _listed(window) == [read, "Went to Durenmar."]
    assert "2 of 2" in words(_diary(window))

    search = _diary(window).findChild(QLineEdit)
    assert search is not None
    search.setFocus()
    QTest.keyClicks(search, "durenmar")
    assert _listed(window) == ["Went to Durenmar."]
    assert "1 of 2" in words(_diary(window)) and search.hasFocus()
    QTest.keyClicks(search, "x")
    assert "No entry matches the search and filters." in words(_diary(window))
    search.clear()

    _choose(window, "Activity", "Study")
    assert _listed(window) == [read]
    press_on(_diary(window), "Clear filters")
    _choose(window, "Year", "1219")
    press_on(_diary(window), "Summer")
    assert _listed(window) == ["Went to Durenmar."]
    # Kept for the page drawn next, and for the next time it is opened.
    window.redraw_in_place()
    assert _listed(window) == ["Went to Durenmar."]
    press_on(_diary(window), "Clear filters")

    _show_all(window)
    assert _listed(window, 3) == ["Undone", "", "", ""]
    (table,) = tables(_diary(window))
    model = table.model()
    font = Qt.ItemDataRole.FontRole
    italic = [
        [model.index(row, column).data(font).italic() for column in range(4)]
        for row in (0, 1)
    ]
    assert italic == [[True] * 4, [False] * 4]
    assert "4 of 4" in words(_diary(window))


@pytest.mark.shows("tab/character/Diary")
def test_the_inspector_tells_an_entry_in_full(window: MainWindow, opened: Opens):
    opened(_a_few)
    click_row(_diary(window), f"Read {LAMP}: 15 xp")
    told = _told(window)
    assert "Friday, 28 February 1220, in Winter" in told
    assert "Activity:" not in told and "Study" in told
    assert f'<span style="font-style:italic">{LAMP}</span>.' in told, told
    assert "Written by Armarius" in told
    codex = codex_of(window.page())
    assert codex and not {"Edit", "Remove"} & buttons_of(codex.inspector).keys()
    # It stays chosen while it is listed, and gives way when it no longer is.
    _choose(window, "Activity", "Study")
    assert "Written by Armarius" in _told(window)
    _choose(window, "Activity", "")
    search = _diary(window).findChild(QLineEdit)
    assert search is not None
    QTest.keyClicks(search, "went")
    assert "Went to Durenmar." in _told(window)
    _show_all(window)
    search.clear()
    click_row(_diary(window), "Was hurt.")
    assert "Undone" in _told(window) and "when the season was taken back." in _told(
        window
    )


@pytest.mark.shows("tab/character/Diary | Diary > Diary")
@pytest.mark.shows("tab/character/Diary | Inspector: a player's own diary entries")
def test_an_entry_is_typed_edited_removed_and_put_back(
    window: MainWindow, opened: Opens
):
    opened(lambda _: None)
    assert any(
        each.startswith("Nothing in the Diary yet.") for each in words(_diary(window))
    )
    search = _diary(window).findChild(QLineEdit)
    assert search is not None and not search.isVisible()

    def types(said: str) -> Callable[[QDialog], None]:
        def fill(box: QDialog) -> None:
            assert isinstance(box, FormWindow)
            typed(box, "Entry", said)
            pick(box, "Activity", "Adventure")
            press(box, "Add" if "Add" in buttons_of(box) else "Save")

        return fill

    def leaves(box: QDialog) -> None:
        typed(box, "Entry", "Never mind")
        press(box, "Cancel")

    answers(window, leaves)
    press_on(_diary(window), "Add")
    assert not _listed(window)
    titles = answers(window, types("Swore an oath"), types("Swore it twice"))
    press_on(_diary(window), "Add")
    assert wait_until(lambda: _listed(window) == ["Swore an oath"])
    row = "Swore an oath"
    assert menu_of(_diary(window), row) == ["Edit", "Remove", "---", "Add"]
    click_row(_diary(window), row)
    assert "Written by you" in _told(window)
    press_on(window.page(), "Edit", "Inspector")
    assert wait_until(lambda: _listed(window) == ["Swore it twice"])
    assert "Written by you · Edited" in _told(window)
    assert titles == ["Add a Diary Entry: Flamma", "Edit a Diary Entry: Flamma"]

    answers(window)
    press_on(window.page(), "Remove", "Inspector")
    assert wait_until(lambda: not _listed(window))
    assert "Written by" not in _told(window)
    _show_all(window)
    assert _listed(window, 3) == ["Removed"]
    pick_in_menu(_diary(window), "Swore it twice", "Put Back")
    assert wait_until(lambda: _listed(window, 3) == [""])


def test_a_row_is_reached_and_its_menu_opened_by_keyboard(
    window: MainWindow, opened: Opens
):
    def write(store: SagaStore) -> None:
        _a_few(store)
        later = SagaDate(year=1220, month=3, day=18)
        typed_ = TypedText(date=later, words="Will meet Gunnar")
        with store.write() as tx:
            tx.type_entry("", WHO, typed_, as_player=False)

    opened(write)
    (table,) = tables(_diary(window))
    assert table.model().index(0, 2).data(ENDS_APART) == "(Ahead of today)"
    table.setFocus(Qt.FocusReason.TabFocusReason)
    table.selectRow(1)
    QTest.keyClick(table, Qt.Key.Key_Up)
    assert "the saga is at 1 March 1220." in _told(window)
    QTest.keyClick(table, Qt.Key.Key_F10, Qt.KeyboardModifier.ShiftModifier)
    menu = QApplication.activePopupWidget()
    assert isinstance(menu, QMenu)
    assert [each.text() for each in menu.actions()] == ["Edit", "Remove", "", "Add"]
    answers(window)
    QTest.keyClick(menu, Qt.Key.Key_Down)
    QTest.keyClick(menu, Qt.Key.Key_Down)
    QTest.keyClick(menu, Qt.Key.Key_Return)
    assert wait_until(lambda: len(_listed(window)) == 2)


def test_older_entries_come_under_those_listed(window: MainWindow, opened: Opens):
    opened(_many)
    newest = [f"Entry {number}" for number in range(250, 0, -1)]
    assert _listed(window) == newest[:100]
    click_row(_diary(window), "Entry 250")
    press_on(_diary(window), "Older Entries")
    assert _listed(window) == newest[:200]
    assert "Entry 250" in _told(window)
    # A page drawn again after a change lists as many as it did.
    window.redraw_in_place()
    assert _listed(window) == newest[:200]
    press_on(_diary(window), "Older Entries")
    assert _listed(window) == newest
    assert _diary(window).older.isHidden()


def _from_afar(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> list[Callable[[bool], None]]:
    """Has each page of the Diary come only once asked to here: as read then, or not
    at all if told False."""
    source = window.changes.source
    assert source is not None
    at_once, waiting = type(source).diary, list[Callable[[bool], None]]()

    def diary(source: Any, ask: DiaryAsk, deliver: Any) -> None:
        def come(found: bool) -> None:
            if found:
                at_once(source, ask, deliver)
            else:
                deliver(None)

        waiting.append(come)

    monkeypatch.setattr(type(source), "diary", diary)
    return waiting


def _many(store: SagaStore) -> None:
    with store.write() as tx:
        for number in range(1, 251):
            study = {"activity": "Study"} if number % 2 else {}
            keep_line(tx, TODAY, "", f"Entry {number}", {WHO}, kind="day", **study)


def test_a_page_still_to_come_is_never_mixed_with_what_it_answers(
    window: MainWindow, opened: Opens, monkeypatch: pytest.MonkeyPatch
):
    opened(_many)
    waiting = _from_afar(window, monkeypatch)
    odd = [f"Entry {number}" for number in range(249, 0, -2)]
    _choose(window, "Activity", "Study")
    press_on(_diary(window), "Older Entries")
    for come in waiting:
        come(True)
    assert _listed(window) == odd[:100] and "125 of 250" in words(_diary(window))
    waiting.clear()
    # Drawn again while it waits, and then the host is lost: none of it is odd.
    _choose(window, "Activity", "")
    window.redraw_in_place()
    for come in waiting:
        come(False)
    assert not _listed(window)
    assert "The Diary can't be read from the host now." in words(_diary(window))


def test_pages_that_no_longer_meet_are_read_again(
    window: MainWindow, opened: Opens, monkeypatch: pytest.MonkeyPatch
):
    path = opened(_many)
    waiting = _from_afar(window, monkeypatch)
    press_on(_diary(window), "Older Entries")
    damage_saga(path, "DELETE FROM diary WHERE words IN ('Entry 1', 'Entry 2')")
    while waiting:
        waiting.pop(0)(True)
    assert _listed(window) == [f"Entry {number}" for number in range(250, 50, -1)]


def test_what_is_chosen_stays_so_as_others_come_or_go(
    window: MainWindow, opened: Opens
):
    def write(store: SagaStore) -> None:
        with store.write() as tx:
            keep_line(tx, TODAY, "", "Was hurt.", {WHO}, kind="wound")
        with store.write() as tx:
            keep_line(tx, TODAY, "", "Was hurt.", {WHO}, kind="wound")
            for number in range(99):
                keep_line(tx, TODAY, "", f"Entry {number}", {WHO}, kind="day")

    opened(write)
    (table,) = tables(_diary(window))
    table.selectRow(99)
    press_on(_diary(window), "Older Entries")
    (table,) = tables(_diary(window))
    assert table.model().rowCount() == 101 and table.currentIndex().row() == 99


def test_a_filter_stays_chosen_once_nothing_has_it(window: MainWindow, opened: Opens):
    path = opened(_a_few)
    _choose(window, "Activity", "Study")
    damage_saga(path, "UPDATE diary SET undone = 1 WHERE activity = 'Study'")
    for _ in range(2):
        window.redraw_in_place()
        assert _listed(window) == []
        assert "No entry matches the search and filters." in words(_diary(window))


@pytest.mark.parametrize("on_show", [True, False])
def test_a_damaged_entry_closes_the_saga_and_says_why(
    window: MainWindow, opened: Opens, on_show: bool
):
    path = opened(_a_few)
    if not on_show:
        open_chapter(window, "Description")
        window.redraw_in_place()
    damage_saga(path, "UPDATE diary SET activity = 'Brewing'")
    said: list[str] = []
    window.tell = lambda title, _words: said.append(title)
    if on_show:
        window.redraw_in_place()
    else:
        open_chapter(window, "Diary")
    assert wait_until(lambda: bool(said))
    assert said == ["This Saga Can't Be Opened"] and window.saga is None
