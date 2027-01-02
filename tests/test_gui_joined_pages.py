"""A joined saga's pages in the desktop window, drawn and changed through its
host, and what a lost connection leaves (docs/threat-model-remote-seats.md,
"The player's side")."""

from __future__ import annotations

import threading
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import replace
from html import unescape
from pathlib import Path

import pytest
from conftest import KeepAsIs, writer_on
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    buttons_of,
    listed_in,
    open_chapter,
    pick,
    press,
    press_on,
    sagas_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    typed,
    wait_until,
    window_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    words,
)
from joined_kit import Line, joined
from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QSpinBox,
    QTableView,
    QWidget,
)
from seat_kit import (
    INFO,
    PASSCODE,
    edit_ana,
    host_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    identity_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    saga_path_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    writer_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
)
from sources_kit import answer
from test_gui_shell import crumb
from test_port_apprenticeship import MARCUS

from armarius.commands import AdvanceSeason, Applied, Desk, SingleWriter, WholeSaga
from armarius.gui import seat_pictures
from armarius.gui.cards import ClickableCard
from armarius.gui.form_window import FormWindow
from armarius.gui.join_dialogs import ChangePasscodeWindow, PasscodeWindow
from armarius.gui.note import NoteStrip
from armarius.gui.seat_form import FORM_LOST, HostAnswer, SeatForm
from armarius.gui.waiting import Deliver, later, waited
from armarius.gui.widgets import codex_of
from armarius.gui.window import MainWindow
from armarius.port import OUT_OF_DATE
from armarius.records import Character, SagaDate, Secret
from armarius.remote import page_asks
from armarius.remote.client import (
    HostSilentError,
    HostUnreachableError,
    UnreadableReply,
)
from armarius.remote.host import RemoteHost
from armarius.remote.identity import HostIdentity
from armarius.remote.page_asks import (
    Answering,
    AskForm,
    Asking,
    CloseForm,
    LostRoll,
    OpenedForm,
    OpenForm,
    SubmitForm,
    TurnedDown,
)
from armarius.seats import DESKTOP
from armarius.store import SagaReader, SagaStore, Stored

LOST = "Connection lost; trying again…"
ON_SHEET = ["Sagas", "Durenmar", "Tytalus"]
WROTE = "Born by the Rhine."


@pytest.fixture(name="line")
def line_fixture(
    window: MainWindow, host: RemoteHost, writer: SingleWriter, identity: HostIdentity
) -> Line:
    """The line of a window on the sheet of Ana's own character."""
    assert isinstance(answer(writer, KeepAsIs(record=MARCUS)), Applied)
    line = joined(window, host, identity)
    window.open_character("ch-ana")
    assert window.crumb_names() == ON_SHEET
    return line


def _saved(path: Path, who: str = "ch-ana") -> Stored[Character]:
    with SagaReader.open(path) as saga:
        return saga.get(Character, who)


def _type_notes(box: QDialog) -> FormWindow:
    """Type in the box, until the host has said the answers will do."""
    assert isinstance(box, FormWindow), words(box)
    field = box.findChild(QPlainTextEdit)
    assert field is not None
    field.setPlainText(WROTE)
    assert not box.confirm.isEnabled()
    assert wait_until(box.confirm.isEnabled)
    return box


def _write_notes(box: QDialog) -> None:
    press(_type_notes(box), "Save")


def _says(within: QWidget, text: str) -> bool:
    return any(text in unescape(each) for each in words(within))


def _asked_of(window: MainWindow) -> list[Asking]:
    """What is asked of the host from here on."""
    assert window.joined is not None
    client, asked = window.joined.client, list[Asking]()
    send = client.ask_page

    def noted(asking: Asking, request_id: str) -> Future[Answering]:
        asked.append(asking)
        return send(asking, request_id)

    client.ask_page = noted
    return asked


def _edit_notes(window: MainWindow) -> None:
    press_on(window.page(), "Edit", "notes")


def _note(window: MainWindow) -> str:
    note = window.findChild(NoteStrip)
    return note.text() if note is not None and note.isVisible() else ""


def _reconnect(window: MainWindow, line: Line) -> None:
    held = window.page()
    line.mend()
    assert wait_until(lambda: not _note(window) and window.page() is not held)


def test_a_player_reads_and_changes_their_character_through_the_host(
    window: MainWindow, line: Line, writer: SingleWriter, saga_path: Path
) -> None:
    assert _says(window.page(), "Ana's note.")
    # What only the saga's own computer can do is left out.
    open_chapter(window, "Manage")
    assert not {"Print…", "Delete…"} & buttons_of(window.page()).keys()
    open_chapter(window, "Description")

    asked = answers(window, _write_notes)
    _edit_notes(window)
    assert asked == ["Private notes of Tytalus"]
    assert _saved(saga_path).record.private_notes == WROTE
    assert wait_until(lambda: _says(window.page(), WROTE))

    # A change by someone else is drawn; one made under an open form refuses it.
    edit_ana(writer, saga_path, private_notes="The storyguide's.")
    assert wait_until(lambda: _says(window.page(), "The storyguide's."))

    def too_late(box: QDialog) -> None:
        edit_ana(writer, saga_path, private_notes="Another's.")
        _write_notes(box)
        said.extend(words(box))

    said: list[str] = []
    answers(window, too_late)
    _edit_notes(window)
    assert any("changed" in each for each in said), said
    assert _saved(saga_path).record.private_notes == "Another's."
    assert line.sent


def test_an_answer_already_here_is_told_no_sooner_than_any_other(
    window: MainWindow, line: Line, saga_path: Path
) -> None:
    assert line.sent and window.joined is not None
    client = window.joined.client
    send = client.ask_page

    def at_once(asking: Asking, request_id: str) -> Future[Answering]:
        future = send(asking, request_id)
        future.exception(5)
        return future

    client.ask_page = at_once
    # Save is greyed out as they type, though the host has said already.
    answers(window, _write_notes)
    _edit_notes(window)
    assert _saved(saga_path).record.private_notes == WROTE


JANUARY = SagaDate(year=1221, month=1, day=10, night=True)


@pytest.mark.parametrize("saga_path", [replace(INFO, date=JANUARY)], indirect=True)
def test_a_seat_reads_the_saga_date_as_its_season(
    window: MainWindow, line: Line, writer: SingleWriter, saga_path: Path
) -> None:
    """A Winter keeps the year it began in, at a seat as at the host."""
    assert line.sent and window.joined is not None
    assert window.joined.view.info.date == JANUARY
    assert window.headpiece.date == ("Winter", 1220)
    secret = Secret(id="s-1", title="Plot", text="Out.", revealed=JANUARY)
    # No season waits for a grog to have a plan.
    edit_ana(writer, saga_path, secrets=(secret,), type="grog")

    def told() -> bool:
        codex = codex_of(window.page())
        return codex is not None and "Known" in codex.chapters()

    assert wait_until(told)
    open_chapter(window, "Known")
    assert _says(window.page(), "Revealed Winter 1220")

    with SagaReader.open(saga_path) as saga:
        read = WholeSaga(saga.change_counter)
    assert isinstance(answer(writer, AdvanceSeason(actor=Desk(), read=read)), Applied)
    assert wait_until(lambda: window.headpiece.date == ("Spring", 1221))
    assert _says(window.page(), "Spring 1221")
    # What is past keeps the season it fell in.
    assert _says(window.page(), "Revealed Winter 1220")
    window.open_character("")
    assert _says(window.page(), "Spring 1221")


def test_a_player_keeps_their_diary_through_the_host(
    window: MainWindow, line: Line
) -> None:
    def listed() -> list[str]:
        return [
            str(table.model().index(row, 2).data())
            for table in window.page().findChildren(QTableView)
            if table.accessibleName().startswith("Diary")
            for row in range(table.model().rowCount())
        ]

    def writes(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Entry", "Swore an oath")
        assert wait_until(box.confirm.isEnabled)
        press(box, "Add")

    open_chapter(window, "Diary")
    assert wait_until(lambda: "Add" in buttons_of(window.page(), "Diary"))
    answers(window, writes)
    press_on(window.page(), "Add", "Diary")
    assert wait_until(lambda: listed() == ["Swore an oath"])
    line.cut()
    assert wait_until(lambda: _note(window) == LOST)
    assert listed() == ["Swore an oath"]
    (search,) = [
        each
        for each in window.page().findChildren(QLineEdit)
        if each.accessibleName() == "Search Diary"
    ]
    QTest.keyClicks(search, "lamp")
    unread = "The Diary can't be read while the host is out of reach."
    assert wait_until(lambda: unread in words(window.page()))
    _reconnect(window, line)
    assert wait_until(
        lambda: "No entry matches the search and filters." in words(window.page())
    )


def test_a_row_of_a_worksheets_table_is_saved_through_the_host(
    window: MainWindow, line: Line, saga_path: Path
) -> None:
    window.open_worksheet(MARCUS.id)
    open_chapter(window, "Apprenticeship")

    def creo() -> QSpinBox:
        boxes = window.page().findChildren(QSpinBox)
        return next(b for b in boxes if b.accessibleName().startswith("Creo:"))

    def typed(xp: str) -> None:
        read = words(window.page())
        creo().setFocus()
        creo().selectAll()
        QTest.keyClicks(creo(), xp)
        # The host says what it would come to before it is saved.
        assert wait_until(lambda: words(window.page()) != read)

    def saved() -> int:
        arts = _saved(saga_path, MARCUS.id).record.arts
        return next(art.xp for art in arts if art.art == "creo")

    typed("46")
    before = window.page()
    QTest.keyClick(creo(), Qt.Key.Key_Return)
    assert wait_until(lambda: window.page() is not before)
    assert saved() == creo().value() == 46
    # A row whose answer is lost was saved once, and says it may have been.
    asked = answers(window, lambda box: told.extend(words(box)))
    told: list[str] = []
    typed("47")
    line.lose_next_answer()
    QTest.keyClick(creo(), Qt.Key.Key_Return)
    assert wait_until(lambda: bool(told))
    assert asked == ["Connection Lost"] and "may or may not" in told[-1]
    _reconnect(window, line)
    assert saved() == 47


def test_while_the_line_is_down_the_page_stays_and_nothing_is_sent(
    window: MainWindow, line: Line, saga_path: Path
) -> None:
    before, version = words(window.page()), _saved(saga_path).version
    line.cut()
    assert wait_until(lambda: _note(window) == LOST)
    slip = window.findChild(NoteStrip)
    assert slip is not None
    room = slip.size() - slip.fontMetrics().boundingRect(LOST).size()
    assert room.width() > 30 and room.height() > 10  # the slip's own margins
    assert window.crumb_names() == ON_SHEET
    window.redraw()
    assert words(window.page()) == before
    # Another page can't be had, so the one held stays.
    window.open_worksheet(MARCUS.id)
    assert window.crumb_names() == ON_SHEET

    sent = line.sent
    told: list[str] = []
    asked = answers(window, lambda box: told.extend(words(box)))
    _edit_notes(window)
    assert asked == ["Connection Lost"]
    assert told[-1] == "The connection is lost, so nothing was sent."
    assert line.sent == sent

    _reconnect(window, line)
    assert _saved(saga_path).version == version
    answers(window, _write_notes)
    _edit_notes(window)
    assert _saved(saga_path).record.private_notes == WROTE


@pytest.mark.parametrize("then", ["typed on", "saved", "saved once connected"])
def test_a_form_the_line_dropped_under_says_it_is_over(
    window: MainWindow, line: Line, saga_path: Path, then: str
) -> None:
    def dropped(box: QDialog) -> None:
        form = _type_notes(box)
        field = box.findChild(QPlainTextEdit)
        assert field is not None
        line.cut()
        assert wait_until(lambda: _note(window) == LOST)
        if then == "saved once connected":
            _reconnect(window, line)
        asking.clear()
        if then == "typed on":
            field.setPlainText(WROTE + " More.")
            assert wait_until(form.error.isVisible)
        else:
            press(form, "Save")
        assert form.error.text() == FORM_LOST
        assert form.isVisible() and not form.confirm.isEnabled()
        assert field.toPlainText().startswith(WROTE)

    version, asking = _saved(saga_path).version, _asked_of(window)
    asked = answers(window, dropped)
    _edit_notes(window)
    assert asked == ["Private notes of Tytalus"]
    # Closed, it asks nothing of a host that has let it go.
    assert not [a for a in asking if isinstance(a, AskForm | SubmitForm | CloseForm)]
    assert _saved(saga_path).version == version


def test_only_a_lost_connection_ends_a_form_and_not_a_slow_host() -> None:
    answers_: list[HostAnswer] = [
        HostSilentError("Slow."),
        HostUnreachableError("Cut."),
    ]
    asked: list[Asking] = []

    def send(asking: Asking, deliver: Deliver[HostAnswer], _: str) -> None:
        asked.append(asking)
        deliver(answers_.pop(0))

    form = SeatForm("one", send)
    said: list[str] = []
    for _ in range(3):
        form.ask(
            AskForm(form_id="one", given={}), lambda _: said.append(form.why_over())
        )
    assert said == ["", FORM_LOST, FORM_LOST]
    assert len(asked) == 2

    # One asked about over the next connection, before the loss was told here.
    def refused(_asking: Asking, deliver: Deliver[HostAnswer], _: str) -> None:
        late.lost = True
        deliver(TurnedDown(reason="stale", words=OUT_OF_DATE))

    late, told = SeatForm("two", refused), list[HostAnswer]()
    late.ask(SubmitForm(form_id="two", given={}), told.append)
    assert isinstance(told[0], HostUnreachableError) and not told[0].after_send


def test_what_may_have_applied_is_said_and_never_sent_again(
    window: MainWindow, line: Line, saga_path: Path
) -> None:
    def drop(box: QDialog) -> None:
        typed = _type_notes(box)
        line.lose_next_answer()
        press(typed, "Save")

    told: list[str] = []
    asked = answers(window, drop, lambda box: told.extend(words(box)))
    _edit_notes(window)
    assert wait_until(lambda: len(asked) == 2)
    assert asked == ["Private notes of Tytalus", "Connection Lost"]
    assert "It may or may not have applied; nothing will be sent again." in told[-1]
    applied = _saved(saga_path)
    assert applied.record.private_notes == WROTE
    _reconnect(window, line)
    assert wait_until(lambda: _says(window.page(), WROTE))
    assert _saved(saga_path) == applied


def test_confidence_is_spent_on_a_roll_whose_answer_was_lost(
    window: MainWindow, line: Line
) -> None:
    def roll(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        line.lose_next_answer()
        press(box, "Roll")

    def spend(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        came_back.extend(words(box))
        press(box, "Spend Confidence")

    came_back: list[str] = []
    spent: list[str] = []
    asked = answers(
        window,
        roll,
        lambda _: line.mend(),
        spend,
        lambda box: spent.extend(words(box)),
    )
    press_on(window.page(), "Roll", "personality_traits")
    assert wait_until(lambda: len(asked) == 4), asked
    assert asked[1:] == ["Connection Lost", "Your Roll Came Back", "Spend Confidence"]
    fell = "Personality Trait: Brave: stress die 5 + 3 = 8 vs 6: succeeds by 2"
    assert any(fell in each for each in came_back)
    assert any("Confidence" in each for each in spent)
    # It is offered once.
    line.cut()
    assert wait_until(lambda: _note(window) == LOST)
    _reconnect(window, line)
    assert len(asked) == 4


def test_a_lost_roll_waits_for_its_saga_to_be_shown_and_its_host_to_answer(
    window: MainWindow, line: Line
) -> None:
    def roll(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        line.lose_next_answer()
        press(box, "Roll")

    def lose(*then: Callable[[QDialog], None]) -> list[str]:
        asked = answers(window, roll, lambda _: None, *then)
        press_on(window.page(), "Roll", "personality_traits")
        assert wait_until(lambda: len(asked) == 2), asked
        assert asked[1] == "Connection Lost"
        return asked

    asked = lose(lambda _: None)
    # Back in touch while the Sagas list is on show, it is told of on return.
    crumb(window, "Sagas").click()
    assert window.crumb_names() == ["Sagas"] and window.joined is not None
    client = window.joined.client
    line.mend()
    assert wait_until(lambda: client.signed_in) and len(asked) == 2
    QTest.mouseClick(
        window.page().findChildren(ClickableCard)[0], Qt.MouseButton.LeftButton
    )
    assert wait_until(lambda: len(asked) == 3), asked
    assert asked[-1] == "Your Roll Came Back"

    # A host that turns the question down is asked it again, and nothing is said.
    window.open_character("ch-ana")
    asked, send = lose(lambda _: None), client.ask_page

    def turned_down(asking: Asking, request_id: str) -> Future[Answering]:
        if not isinstance(asking, LostRoll):
            return send(asking, request_id)
        client.ask_page = send
        said = Future[Answering]()
        said.set_result(TurnedDown(reason="not permitted", words="Your role changed."))
        return said

    client.ask_page = turned_down
    line.mend()
    assert wait_until(lambda: client.ask_page is send)
    assert not wait_until(lambda: len(asked) > 2, 200), asked
    line.cut()
    assert wait_until(lambda: _note(window) == LOST)
    line.mend()
    assert wait_until(lambda: len(asked) == 3), asked
    assert asked[-1] == "Your Roll Came Back"


def test_what_a_tick_asks_is_closed_at_the_host_when_it_is_left(
    window: MainWindow, line: Line, writer: SingleWriter
) -> None:
    def tick(box: QDialog) -> None:
        listed_in(box)["Ability Block"].setCheckState(Qt.CheckState.Checked)
        assert wait_until(lambda: len(asked) == 2)

    def leave(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        press(box, "Cancel")

    def too_late(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        pick(box, "Abilities", "martial")
        assert wait_until(lambda: _says(box, "It covers Bows"))
        checked = sum(isinstance(each, AskForm) for each in asking)
        bens = KeepAsIs(record=replace(MARCUS, owner="ben"))
        assert isinstance(answer(writer, bens), Applied)
        press(box, "Tick it")
        assert _says(box, OUT_OF_DATE) and not box.confirm.isEnabled()
        # Nothing is asked of it again, which would hide why.
        assert sum(isinstance(each, AskForm) for each in asking) == checked

    def dropped(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        listed_in(box)["Arthritis"].setCheckState(Qt.CheckState.Checked)
        assert wait_until(box.confirm.isEnabled)
        line.cut()
        assert wait_until(lambda: _note(window) == LOST)
        listed_in(box)["Ability Block"].setCheckState(Qt.CheckState.Checked)
        assert wait_until(lambda: box.error.text() == FORM_LOST)
        assert not listed_in(box)["Ability Block"].checkState().value
        assert not box.confirm.isEnabled()

    asking = _asked_of(window)
    window.open_worksheet(MARCUS.id)
    open_chapter(window, "Virtues and Flaws")
    asked = answers(window, dropped)
    press_on(window.page(), "Add Flaws…")
    _reconnect(window, line)
    for second, left in ((leave, 2), (too_late, 1)):
        window.open_worksheet(MARCUS.id)
        open_chapter(window, "Virtues and Flaws")
        asking.clear()
        asked = answers(window, tick, second)
        press_on(window.page(), "Add Flaws…")
        closed = {each.form_id for each in asking if isinstance(each, CloseForm)}
        assert len(closed) == left, asking
    assert line.sent


def test_nothing_is_said_of_a_next_question_the_host_has_let_go(
    window: MainWindow, line: Line
) -> None:
    assert window.joined is not None and line.sent
    client = window.joined.client
    send, opened = client.ask_page, list[str]()

    def followed(asking: Asking, request_id: str) -> Future[Answering]:
        made = send(asking, request_id)
        if not isinstance(asking, OpenForm):
            return made
        opened.append(asking.handle)
        answer = made.result(5)
        said = Future[Answering]()
        said.set_result(
            replace(answer, left="let-go") if isinstance(answer, OpenedForm) else answer
        )
        return said

    client.ask_page = followed
    asked = answers(window, lambda box: box.reject())
    _edit_notes(window)
    assert wait_until(lambda: opened[-1:] == ["let-go"])
    assert not wait_until(lambda: len(asked) > 1, 200), asked


def test_no_box_opens_while_an_answer_is_waited_for(window: MainWindow) -> None:
    asked = answers(window, lambda _: None)
    done: list[str] = []
    gone, kept = QObject(), QObject()

    def start(deliver: Deliver[int]) -> None:
        window.changes.table_actions("ch-ana").on_refused("It was changed.")
        later(gone, lambda: done.append("gone"))
        later(kept, lambda: done.append("kept"))
        QTimer.singleShot(20, gone, gone.deleteLater)
        QTimer.singleShot(50, window, lambda: deliver(len(asked)))

    assert waited(start) == 0
    assert wait_until(lambda: bool(asked and done))
    # What was to be done for one that went meanwhile isn't.
    assert done == ["kept"]


def test_a_host_that_gives_a_seat_its_own_id_opens_nothing_of_this_computers(
    window: MainWindow, line: Line
) -> None:
    session = window.joined
    assert session is not None and line.sent
    session.seat_id, session.role = DESKTOP.id, DESKTOP.role
    assert session.source.viewer == DESKTOP
    window.back()
    codex = codex_of(window.page())
    assert codex is not None and "Saga Management" not in codex.chapters()


def test_a_page_a_seat_may_no_longer_have_gives_the_one_before_it(
    window: MainWindow,
    line: Line,
    host: RemoteHost,
    writer: SingleWriter,
    saga_path: Path,
) -> None:
    # Another's character is still read, without what only its player may read.
    edit_ana(writer, saga_path, owner="ben", known=False)
    assert wait_until(lambda: not _says(window.page(), "Ana's note."))
    assert window.crumb_names() == ON_SHEET
    edit_ana(writer, saga_path, owner="")
    assert wait_until(lambda: window.crumb_names() == ["Sagas", "Durenmar"])
    assert not any("Tytalus" in each for each in words(window.page()))

    # Hidden while the line was down, a page held goes as soon as it is back.
    window.open_character(MARCUS.id)
    line.cut()
    assert wait_until(lambda: _note(window) == LOST)
    with SagaReader.open(saga_path) as saga:
        marcus = saga.get(Character, MARCUS.id).record
    gone = KeepAsIs(record=replace(marcus, owner="", known=False))
    assert isinstance(answer(writer, gone), Applied)
    assert window.crumb_names() == ["Sagas", "Durenmar", "Marcus"]
    line.mend()
    assert wait_until(lambda: window.crumb_names() == ["Sagas", "Durenmar"])

    # A seat ended meanwhile is told of, and its page goes.
    line.cut()
    assert wait_until(lambda: _note(window) == LOST)
    asked = answers(window, lambda _: None)
    host.revoke_seat("ana")
    line.mend()
    assert wait_until(lambda: bool(asked))
    assert window.crumb_names() == ["Sagas"] and window.joined is None


@pytest.mark.parametrize("how", ["ended", "ended, not yet heard", "failed"])
def test_an_end_met_while_signing_in_again_is_told_of_once_cancelled(
    window: MainWindow, line: Line, host: RemoteHost, how: str
) -> None:
    session = window.joined
    assert session is not None
    client = session.client
    crumb(window, "Sagas").click()
    line.cut()
    assert wait_until(lambda: not client.signed_in)

    # Set on the client's own thread, before the window's thread is told.
    heard = threading.Event()
    session.seat_ended.connect(heard.set, Qt.ConnectionType.DirectConnection)

    def cancel(box: QDialog) -> None:
        if how == "failed":
            session.failed.emit(UnreadableReply("Nonsense."))
        else:
            host.revoke_seat("ana")
            line.mend()
        if how == "ended":
            assert wait_until(lambda: not client.has_derived_key)
            assert not wait_until(lambda: len(asked) > 1, 200), asked
        elif how == "ended, not yet heard":
            # Cancelled before Qt has handed on what the client says.
            assert heard.wait(5)
        box.reject()

    asked = answers(window, cancel, lambda _: None)
    QTest.mouseClick(
        window.page().findChildren(ClickableCard)[0], Qt.MouseButton.LeftButton
    )
    told = "Connection Ended" if how == "failed" else "Seat Ended"
    assert wait_until(lambda: len(asked) == 2), asked
    assert asked == ["Rejoin Durenmar", told] and window.joined is None


@pytest.mark.parametrize("line_down", [False, True])
def test_a_passcode_reset_closes_change_passcode_before_asking_for_the_new_one(
    window: MainWindow, line: Line, host: RemoteHost, line_down: bool
) -> None:
    assert window.joined is not None
    client = window.joined.client
    crumb(window, "Sagas").click()
    if line_down:
        line.cut()
        assert wait_until(lambda: not client.signed_in)
    boxes: list[QDialog] = []

    def change(box: QDialog) -> None:
        assert isinstance(box, ChangePasscodeWindow)
        boxes.append(box)
        host.set_passcode("ana", "tytalus-tests-every-door")
        if line_down:
            line.mend()
        else:
            box.current.setText(PASSCODE)
            box.new.setText("grey-owl-over-the-mill")
            box.again.setText("grey-owl-over-the-mill")
            QTest.mouseClick(box.save, Qt.MouseButton.LeftButton)
        assert wait_until(lambda: len(asked) == 2), asked

    def sign_in_again(box: QDialog) -> None:
        assert isinstance(box, PasscodeWindow) and not boxes[0].isVisible()

    asked = answers(window, change, sign_in_again)
    press_on(window.page(), "Change Passcode")
    assert len(asked) == 2 and line.sent


def test_pictures_past_the_most_kept_are_let_go(
    window: MainWindow,
    tmp_path: Path,
    identity: HostIdentity,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "Pictures.armarius"
    names: list[str] = []
    with SagaStore.create(path, INFO) as saga, saga.write() as tx:
        for at in range(3):
            picture = b"\x89PNG\r\n\x1a\n" + bytes([at]) * 92
            names.append(tx.keep_picture("portraits", picture))
            tx.put(
                Character(
                    id=f"ch-{at}", name=f"ch-{at}", owner="ana", portrait=names[at]
                )
            )
    monkeypatch.setattr(seat_pictures, "MOST_PICTURES", 250)
    with writer_on(path) as writer:
        host = RemoteHost(writer=writer, saga_path=path, identity=identity)
        try:
            joined(window, host, identity)
            assert window.joined is not None
            source = window.joined.source
            kept = [name for name in names if source.picture(name) is not None]
            assert len(kept) == 2
            assert {"ch-0", "ch-1", "ch-2"} <= set(words(window.page()))
        finally:
            host.stop()


def test_what_a_host_says_is_only_words_and_nonsense_ends_the_connection(
    window: MainWindow,
    line: Line,
    writer: SingleWriter,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    drawn = '<img src="//evil.example.org/x">'

    def only_words(within: QWidget) -> None:
        labels = [each for each in within.findChildren(QLabel) if "evil" in each.text()]
        assert labels
        for each in labels:
            as_written = each.textFormat() == Qt.TextFormat.PlainText
            assert as_written or "<img" not in each.text(), each.text()

    edit_ana(writer, saga_path, name=drawn, concept=drawn, private_notes=drawn)
    assert wait_until(lambda: _says(window.page(), drawn))
    only_words(window.page())
    answers(window, only_words)
    _edit_notes(window)

    # An answer that is no page isn't drawn, and nothing more is asked.
    asked = answers(window, lambda _: None)
    monkeypatch.setattr(page_asks, "write_answer", lambda *_: ({"": "Page"}, {}))
    window.open_worksheet(MARCUS.id)
    assert wait_until(lambda: bool(asked))
    assert asked == ["Connection Ended"] and window.crumb_names() == ["Sagas"]
    assert window.joined is None and line.sent
