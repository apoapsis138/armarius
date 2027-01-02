"""The Calendarium and the season panel on the desktop, offscreen: each control is
pressed or typed in, and what it saved is read back."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future
from html import unescape
from pathlib import Path
from typing import cast

import pytest
import shiboken6
from conftest import new_saga, saga_snapshot
from gui_kit import (
    WAIT,
    answers,
    app_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    button_of,
    buttons_of,
    click_row,
    menu_of,
    open_chapter,
    pick,
    pick_in_menu,
    press,
    press_on,
    rows,
    sagas_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    slow_saves,
    typed,
    wait_until,
    window_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    words,
)
from joined_kit import joined
from PySide6.QtCore import QEventLoop, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QLineEdit,
    QMenu,
    QPushButton,
    QWidget,
)
from seat_kit import (
    host_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    identity_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    writer_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
)
from test_port_calendarium import BELL, COUNCIL, GUNNAR, INFO, MARKET

from armarius.commands import Applied, Create, Desk
from armarius.gui import source, waiting
from armarius.gui.cautions import ASK_NO_MORE, CautionsPart
from armarius.gui.date_field import SmallMonthPanel
from armarius.gui.form_window import FormWindow
from armarius.gui.month_page import MonthPage
from armarius.gui.season_panel import SeasonPanel
from armarius.gui.settings_window import SettingsWindow
from armarius.gui.until_list import UntilList
from armarius.gui.widgets import codex_of
from armarius.gui.window import MainWindow
from armarius.port.move_forms import NO_SUCH_DAY
from armarius.records import (
    CalendarEntry,
    Character,
    Covenant,
    Recurrence,
    SagaDate,
)
from armarius.remote.host import RemoteHost
from armarius.remote.identity import HostIdentity
from armarius.seats import Role
from armarius.store import SagaReader

KEPT = (COUNCIL, BELL, MARKET, GUNNAR)
TO_THE_COUNCIL = "Advance to 18 June 1220?"


@pytest.fixture(name="saga_path")
def saga_path_fixture(tmp_path: Path) -> Path:
    """The saga a host has open."""
    return new_saga(tmp_path, *KEPT, info=INFO)


@pytest.fixture(name="path")
def path_fixture(window: MainWindow, sagas: Path) -> Path:
    """A saga open on its Calendarium, on the morning of 10 June 1220."""
    path = new_saga(sagas, *KEPT, info=INFO)
    window.open_saga(path)
    open_chapter(window, "Calendarium")
    return path


def date(path: Path) -> SagaDate:
    with SagaReader.open(path) as reader:
        return reader.info().date


def june(day: int, *, night: bool = False) -> SagaDate:
    return SagaDate(year=1220, month=6, day=day, night=night)


def shown[Part: QWidget](window: MainWindow, kind: type[Part]) -> Part:
    found = window.page().findChild(kind)
    assert found is not None
    return found


def inspector(window: MainWindow) -> QWidget:
    codex = codex_of(window.page())
    assert codex is not None
    return codex.inspector


def form_of(box: QDialog) -> FormWindow:
    assert isinstance(box, FormWindow)
    return cast(FormWindow, box)


def called(within: QWidget, name: str) -> QPushButton:
    """The button a screen reader calls that."""
    every = within.findChildren(QPushButton)
    (button,) = [each for each in every if each.accessibleName() == name]
    return button


def told(window: MainWindow) -> str:
    return unescape("\n".join(words(inspector(window))))


def presses(button: str, *, tick: bool = False) -> Callable[[QDialog], None]:
    """Press that button of a box, its tick ticked first if `tick`."""

    def drive(shown_box: QDialog) -> None:
        box = form_of(shown_box)
        if tick:
            (asks_no_more,) = box.findChildren(QCheckBox)
            assert asks_no_more.text() == ASK_NO_MORE
            asks_no_more.click()
        press(box, button)

    return drive


@pytest.mark.shows("tab/saga/Seasons | undo_season (More action)")
def test_the_date_moves_to_the_day_chosen_and_back(
    window: MainWindow, path: Path
) -> None:
    click_row(window.page(), "18")
    said = told(window)
    for line in (
        "18 June 1220",
        "Thursday, in Summer",
        "Council at Fengheld",
        "Only the storyguide sees it.",
        "13 June, The drowned bell tolls",
    ):
        assert line in said
    before = saga_snapshot(path)
    titles = answers(window, presses("Cancel"), presses("Advance"))
    press_on(inspector(window), "Advance Here")
    assert saga_snapshot(path) == before
    press_on(inspector(window), "Advance Here")
    assert titles == [TO_THE_COUNCIL, TO_THE_COUNCIL]
    assert date(path) == june(18)
    said = told(window)
    assert "Advanced to 18 June" in said and "Eight days, from 10 June" in said
    # Nothing was changed since, so it is taken back unasked.
    press_on(inspector(window), "Undo Advance")
    assert date(path) == june(10)
    assert "Advanced to" not in told(window)
    assert "Undo Advance" not in buttons_of(window.page())


@pytest.mark.shows("page/saga | Advance Season on the season panel")
def test_the_season_panel_brings_the_night_and_ends_the_season(
    window: MainWindow, path: Path
) -> None:
    answers(window)  # it asks nothing
    strip = shown(window, SeasonPanel).strip
    (turn,) = strip.findChildren(QPushButton)
    assert (strip.date.text(), turn.accessibleName()) == ("Wed 10 June", "Nightfall")
    turn.click()
    assert date(path) == june(10, night=True)
    (turn,) = shown(window, SeasonPanel).strip.findChildren(QPushButton)
    assert turn.accessibleName() == "Next Morning"
    card = shown(window, SeasonPanel).card
    card.setFocus()
    QTest.keyClick(card, Qt.Key.Key_Return)
    assert date(path) == SagaDate(year=1220, month=9, day=1)
    assert shown(window, SeasonPanel).strip.date.text() == "Tue 1 September"


def test_a_question_is_turned_off_by_its_own_tick_and_reset_in_settings(
    window: MainWindow, path: Path
) -> None:
    yes = presses("Advance")
    titles = answers(
        window, presses("Cancel", tick=True), presses("Advance", tick=True), yes
    )
    click_row(window.page(), "13")
    for _ in range(2):
        # Cancelled, the tick turned nothing off.
        press_on(inspector(window), "Advance Here")
    assert titles == ["Advance to 13 June 1220?"] * 2
    click_row(window.page(), "18")
    press_on(inspector(window), "Advance Here")
    assert len(titles) == 2 and date(path) == june(18)

    assert window.saga is not None
    later = Create(actor=Desk(), record=Character(id="", name="Brigit"), words="Made.")
    assert isinstance(window.saga.writer.submit(later).result(WAIT), Applied)
    window.redraw(keep_place=True)

    def undo(box: QDialog) -> None:
        titles.append(box.windowTitle())
        assert box.findChildren(QCheckBox) == []
        press(form_of(box), "Undo Advance")

    answers(window, undo)
    press_on(window.page(), "Undo Advance", "Calendarium")
    assert titles[2:] == ["Undo the last move of the date?"]
    assert date(path) == june(13)

    window.open_settings()
    (settings,) = window.findChildren(SettingsWindow)
    (part,) = settings.findChildren(CautionsPart)
    assert part.isVisible()
    assert 'You turned off 1 "Are you sure?" question.' in part.says.text()
    press_on(part, "Reset Cautions")
    assert not part.isVisible()
    titles = answers(window, presses("Advance", tick=True))
    click_row(window.page(), "18")
    press_on(inspector(window), "Advance Here")
    assert titles == [TO_THE_COUNCIL]
    # Settings, open beside the page all along, says so at once.
    assert part.isVisible()
    settings.close()
    # The one tick is for Advance Until too.
    shown(window, MonthPage).until.click()
    listed = shown(window, UntilList)
    QTest.keyClicks(listed.field, "end")
    QTest.keyClick(listed.field, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert titles == [TO_THE_COUNCIL]
    assert date(path) == SagaDate(year=1220, month=8, day=31, night=True)


def test_a_days_menu_and_its_keys_offer_what_may_be_done_on_it(
    window: MainWindow, path: Path
) -> None:
    page = window.page()
    assert menu_of(page, "5") == ["Add Entry"]
    assert menu_of(page, "13") == [
        *("Advance Here", "Hide", "Edit", "Delete"),
        *("---", "Add Entry"),
    ]
    both = menu_of(page, "18")
    assert [each for each in both if each in (COUNCIL.name, MARKET.name)] == [
        COUNCIL.name,
        MARKET.name,
    ]
    assert both.count("Reveal") == 2

    titles = answers(window, presses("Delete"))
    squares = shown(window, MonthPage).squares
    squares.setFocus()
    # Two entries fall on the 18th, so Delete can't tell which is meant.
    QTest.keyClick(squares, Qt.Key.Key_Delete)
    assert titles == []
    for key in (Qt.Key.Key_Up, Qt.Key.Key_Right, Qt.Key.Key_Right):
        QTest.keyClick(squares, key)
    assert "13 June 1220" in told(window)
    QTest.keyClick(squares, Qt.Key.Key_Delete)
    assert titles == ["Delete The drowned bell tolls?"]
    with SagaReader.open(path) as reader:
        left = {each.record.name for each in reader.find(CalendarEntry)}
    assert left == {COUNCIL.name, MARKET.name}


@pytest.mark.parametrize("by", ["Return", "a click"])
def test_a_slow_save_leaves_advance_until_alone_until_its_day_is_taken(
    window: MainWindow, path: Path, monkeypatch: pytest.MonkeyPatch, by: str
) -> None:
    """Deleted while its own key or click is being handled, it crashes."""
    answers(window, presses("Advance"))
    slow_saves(monkeypatch)
    shown(window, MonthPage).until.click()
    listed = shown(window, UntilList)
    told: list[str] = []
    listed.destroyed.connect(lambda: told.append("gone"))
    QTest.keyClicks(listed.field, "end")
    if by == "Return":
        listed.field.returnPressed.connect(lambda: told.append("taken"))
        QTest.keyClick(listed.field, Qt.Key.Key_Return)
    else:
        listed.rows.itemClicked.connect(lambda: told.append("taken"))
        at = listed.rows.visualItemRect(listed.rows.item(0)).center()
        QTest.mouseClick(listed.rows.viewport(), Qt.MouseButton.LeftButton, pos=at)
    QApplication.processEvents()
    assert told == ["taken", "gone"]
    assert date(path) == SagaDate(year=1220, month=8, day=31, night=True)


def test_the_page_is_not_drawn_again_while_a_change_is_waited_for(
    window: MainWindow, path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What was clicked on it may still be handling the click."""
    answers(window, presses("Advance"))
    slow_saves(monkeypatch)
    page, still = window.page(), list[bool]()
    settled = source.settled

    def watched[Out](future: Future[Out]) -> Out:
        made = settled(future)
        still.append(window.page() is page)
        return made

    monkeypatch.setattr(source, "settled", watched)
    click_row(page, "18")
    press_on(inspector(window), "Advance Here")
    assert still == [True]
    assert wait_until(lambda: window.page() is not page)
    assert date(path) == june(18)


@pytest.mark.parametrize("on_page", [True, False])
def test_the_keyboard_keeps_its_place_when_the_page_is_drawn_under_a_box(
    window: MainWindow, path: Path, on_page: bool
) -> None:
    def held() -> QWidget:
        return shown(window, MonthPage).until if on_page else window.settings

    held().setFocus()
    box = QDialog(window)
    field = QLineEdit(box)
    box.show()
    box.activateWindow()
    assert wait_until(lambda: QApplication.focusWidget() is field)
    window.redraw_in_place()
    QApplication.processEvents()
    assert QApplication.focusWidget() is field
    assert window.focusWidget() is held()
    box.close()


def test_a_window_gone_before_its_page_is_drawn_again_is_left_alone(
    app: QApplication, sagas: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    waits = [QEventLoop()]
    monkeypatch.setattr(waiting, "_waits", waits)
    window = MainWindow()
    window.open_saga(new_saga(sagas, *KEPT, info=INFO))
    window.changes.on_saga_changed()
    window.close()
    shiboken6.delete(window)
    waits.clear()
    told: list[str] = []
    waiting.when_free(lambda: told.append("what was kept after it"))
    QApplication.processEvents()
    assert told == ["what was kept after it"]


def test_advance_until_finds_a_day_by_typing(window: MainWindow, path: Path) -> None:
    titles = answers(window, presses("Advance"))
    shown(window, MonthPage).until.click()
    listed = shown(window, UntilList)
    first = listed.rows.item(0)
    assert first is not None and first.text() == "Nightfall"
    QTest.keyClicks(listed.field, "no such day")
    assert listed.none.isVisible() and not listed.rows.isVisible()
    listed.field.clear()
    QTest.keyClicks(listed.field, "ford")
    assert [listed.rows.item(n).text() for n in range(listed.rows.count())] == [
        MARKET.name
    ]
    QTest.keyClick(listed.field, Qt.Key.Key_Down)
    QTest.keyClick(listed.field, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert titles == [TO_THE_COUNCIL]
    assert date(path) == june(18)


def test_an_entry_is_edited_revealed_and_hidden_from_the_inspector(
    window: MainWindow, sagas: Path
) -> None:
    home = Covenant(id="cov", name="Durenmar")
    path = new_saga(sagas, COUNCIL, home, info=INFO)
    window.open_saga(path)
    open_chapter(window, "Calendarium")

    def entry() -> CalendarEntry:
        with SagaReader.open(path) as reader:
            return reader.get(CalendarEntry, COUNCIL.id).record

    def edit(shown_box: QDialog) -> None:
        box = form_of(shown_box)
        pick(box, "Recurs", "monthly_weekday")
        assert {"Which", "Weekday"} <= rows(box).keys()
        assert "Date" not in rows(box)
        typed(box, "First year", "1219")
        typed(box, "Last year", "1230")
        press(box, "Save")

    def reveal(shown_box: QDialog) -> None:
        box = form_of(shown_box)
        tick = rows(box)["Durenmar"]
        assert isinstance(tick, QCheckBox) and not tick.isChecked()
        tick.click()
        press(box, "Reveal")

    titles = answers(window, edit, reveal)
    click_row(window.page(), "18")
    press_on(inspector(window), "Edit")
    assert entry().recurrence == Recurrence(
        recurs="monthly_weekday",
        which=3,
        weekday="thursday",
        first_year=1219,
        last_year=1230,
    )
    assert "every month, third Thursday" in told(window)
    for key, held in (
        (Qt.Key.Key_Menu, Qt.KeyboardModifier.NoModifier),
        (Qt.Key.Key_F10, Qt.KeyboardModifier.ShiftModifier),
    ):
        # From one of its buttons, as the Tab key comes to those alone.
        QTest.keyClick(button_of(inspector(window), "Edit"), key, held)
        menu = QApplication.activePopupWidget()
        assert isinstance(menu, QMenu)
        offered = [each.text() for each in menu.actions() if each.text()]
        menu.close()
        assert offered == ["Reveal", "Edit", "Delete", "Add Entry"]
    press_on(inspector(window), "Reveal")
    assert entry().known
    with SagaReader.open(path) as reader:
        assert any("Durenmar was told of" in line.words for line in reader.diary())
    press_on(inspector(window), "Hide")
    assert not entry().known
    assert titles == ["Edit Calendar Entry", "Reveal the Calendar Entry"]


def test_a_later_move_takes_the_words_of_the_last_one_away(
    window: MainWindow, path: Path
) -> None:
    def set_date(shown_box: QDialog) -> None:
        box = form_of(shown_box)
        (line,) = box.findChildren(QLineEdit)
        line.selectAll()
        QTest.keyClicks(line, "20 June 1220")
        press(box, "Set Date")

    answers(window, presses("Advance"), set_date)
    click_row(window.page(), "18")
    press_on(inspector(window), "Advance Here")
    assert "Advanced to 18 June" in told(window)
    press_on(window.page(), "Set Date")
    assert date(path) == june(20)
    assert "Advanced to" not in told(window)


def test_an_entry_is_added_on_a_day_picked_from_the_small_month(
    window: MainWindow, path: Path
) -> None:
    def add(shown_box: QDialog) -> None:
        box = form_of(shown_box)
        line = next(
            each
            for each in box.findChildren(QLineEdit)
            if each.accessibleName() == "Date"
        )
        assert line.text() == "5 June 1220"
        typed(box, "Name", "Fair at the ford")
        called(box, "Choose a Day").click()
        small = box.findChild(SmallMonthPanel)
        assert small is not None and small.title.text() == "June 1220"
        called(small, "Next Month").click()
        assert small.title.text() == "July 1220"
        click_row(small, "24")
        assert line.text() == "24 July 1220"
        press(box, "Add")

    titles = answers(window, add)
    pick_in_menu(window.page(), "5", "Add Entry")
    assert titles == ["Add Calendar Entry"]
    with SagaReader.open(path) as reader:
        (fair,) = [
            each.record
            for each in reader.find(CalendarEntry)
            if each.record.name == "Fair at the ford"
        ]
    when = fair.recurrence
    assert (when.recurs, when.year, when.month, when.day) == ("once", 1220, 7, 24)
    assert not fair.known


@pytest.mark.shows("dialog/set-season")
@pytest.mark.shows("dialog/set-season | set_date (More action)")
@pytest.mark.shows("tab/saga/Seasons | set_date (More action)")
def test_set_date_takes_a_typed_day_and_works_nothing_out(
    window: MainWindow, path: Path
) -> None:
    def set_date(shown_box: QDialog) -> None:
        box = form_of(shown_box)
        (line,) = box.findChildren(QLineEdit)
        assert "It is already the morning of 10 June 1220." in words(box)
        line.selectAll()
        QTest.keyClicks(line, "31 June 1221")
        press(box, "Set Date")
        assert box.isVisible() and NO_SUCH_DAY in words(box)
        line.selectAll()
        QTest.keyClicks(line, "29 February 1224")
        assert "no Recovery rolls" in " ".join(words(box))
        press(box, "Set Date")

    answers(window, set_date)
    press_on(window.page(), "Set Date")
    assert date(path) == SagaDate(year=1224, month=2, day=29)
    page = shown(window, MonthPage)
    assert page.month.title == "February 1224"
    assert "Advanced to" not in told(window)
    with SagaReader.open(path) as reader:
        (hurt,) = reader.get(Character, GUNNAR.id).record.wounds
    assert hurt.level == "Light"


def test_the_month_turns_and_keeps_the_keyboard_on_its_button(
    window: MainWindow, path: Path
) -> None:
    before = saga_snapshot(path)
    for _ in range(2):
        later = called(shown(window, MonthPage), "Next Month")
        later.setFocus()
        QTest.keyClick(later, Qt.Key.Key_Space)
    page = shown(window, MonthPage)
    assert page.month.title == "August 1220"
    focused = window.focusWidget()
    assert focused is not None and focused.accessibleName() == "Next Month"
    click_row(page, "31")
    assert "31 August 1220" in told(window)
    assert saga_snapshot(path) == before


@pytest.mark.parametrize("role", ["player", "storyguide"])
def test_a_joined_seat_reads_the_calendarium_through_the_host(
    window: MainWindow,
    host: RemoteHost,
    identity: HostIdentity,
    saga_path: Path,
    role: Role,
) -> None:
    joined(window, host, identity, role)
    open_chapter(window, "Calendarium")
    page = shown(window, MonthPage)
    called(page, "Next Month").click()
    assert wait_until(lambda: shown(window, MonthPage).month.title == "July 1220")
    if role == "player":
        called(shown(window, MonthPage), "Previous Month").click()
    else:
        # A move turns back to the month the date is in.
        called(shown(window, SeasonPanel), "Nightfall").click()
    assert wait_until(lambda: shown(window, MonthPage).month.title == "June 1220")
    page = shown(window, MonthPage)
    said = [name for square in page.squares.squares for name, _ in square.names]
    if role == "player":
        assert said == [BELL.name]
        assert set(buttons_of(window.page(), "Calendarium")) <= {""}
        assert shown(window, SeasonPanel).strip.findChildren(QPushButton) == []
        click_row(page, "13")
        assert BELL.name in told(window)
        assert menu_of(page, "13") == []
        assert buttons_of(inspector(window)).keys() <= {""}
        return
    assert COUNCIL.name in said
    click_row(page, "18")
    answers(window, _when_ready("Advance"))
    button_of(inspector(window), "Advance Here").click()
    assert wait_until(lambda: date(saga_path) == june(18))
    assert wait_until(lambda: "Advanced to 18 June" in told(window))
    button_of(inspector(window), "Undo Advance").click()
    assert wait_until(lambda: date(saga_path) == june(10, night=True))


def _when_ready(button: str) -> Callable[[QDialog], None]:
    """Press it once the host has said the box's answers will do."""

    def drive(shown_box: QDialog) -> None:
        box = form_of(shown_box)
        assert wait_until(box.confirm.isEnabled)
        press(box, button)

    return drive
