"""The desktop's Host for Players window (gui/hosting.py): one place to host
the saga for Remote seats, issue Invites, approve requests and revoke
seats."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering
from PySide6.QtCore import QPoint, QRect
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableView,
    QWidget,
)

from ars_magica_manager import (
    hosting,
    players,
    settings,
    storage,
    viewing,
    virtual_tabletop,
)
from ars_magica_manager.commands import (
    Choice,
    Choose,
    Picked,
    PickerKind,
    PickerMemory,
)
from ars_magica_manager.forms.remote_seats import SeatsDesk
from ars_magica_manager.gui import pictures, sounds
from ars_magica_manager.gui.forms import (
    ChooseDialog,
    ConfirmDialog,
    FieldsDialog,
    NoticeDialog,
)
from ars_magica_manager.gui.hosting import HostingWindow, InviteDialog, RailPages
from ars_magica_manager.gui.pages import SagaPage
from ars_magica_manager.gui.players_section import players_section
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Saga
from ars_magica_manager.remote.client import new_device_secret
from ars_magica_manager.remote.identity import MemoryStore
from ars_magica_manager.remote.invites import decode_invite
from ars_magica_manager.remote.plan import RemotePlan
from ars_magica_manager.style import palettes as pal

LONG = "a passcode long enough"


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application  # pyright: ignore[reportReturnType]


@pytest.fixture(autouse=True)
def fresh_host(monkeypatch: pytest.MonkeyPatch) -> hosting.Host:
    fresh = hosting.Host()
    monkeypatch.setattr(hosting, "HOST", fresh)
    return fresh


def _desk() -> SeatsDesk:
    saga = Saga(id="host_saga", name="Host Saga")
    desk = SeatsDesk(saga, MemoryStore())
    for name, passcode in (("Anna", LONG), ("Bruno", "short")):
        player = players.add(saga, {"name": name, "passcode": passcode})
        desk.passcodes().note(player, passcode)
    RemotePlan(saga.id, saga.name, "https://saga.example.com").remember()
    return desk


class Answers:
    """Answers each window the Host for Players window opens: saves a form
    as it stands, says yes to a question, and keeps what it was shown."""

    def __init__(self) -> None:
        self.shown: list[QDialog] = []

    def __call__(self, dialog: QDialog) -> int:
        self.shown.append(dialog)
        if isinstance(dialog, FieldsDialog):
            dialog.try_save()
            return dialog.result()
        return QDialog.DialogCode.Accepted

    def last(self, kind: type[QDialog]) -> QDialog:
        return next(d for d in reversed(self.shown) if isinstance(d, kind))


def _window(desk: SeatsDesk, answers: Answers) -> HostingWindow:
    window = HostingWindow(desk, PALETTES[0], ask=answers)
    window.show()
    return window


@pytest.mark.usefixtures("app")
def test_the_window_hands_the_memory_it_is_given_to_its_pickers() -> None:
    kept: PickerMemory = {}
    opened: list[QDialog] = []

    def ask(dialog: QDialog) -> int:
        opened.append(dialog)
        return 0  # backed out of

    window = HostingWindow(_desk(), PALETTES[0], ask=ask, memory=kept)
    window.run(
        Choose(
            "Pick a player",
            lambda: [Choice("Anna", "anna")],
            Picked,
            kind=PickerKind.RECORD,
            picker="test_hosting_player",
        )
    )
    (dialog,) = opened
    assert isinstance(dialog, ChooseDialog)
    assert dialog.memory is kept
    dialog.close()
    window.close()


@pytest.mark.usefixtures("app")
def test_saga_management_has_one_host_for_players_row_that_opens_the_window() -> None:
    desk = _desk()
    storage.save_saga(desk.saga)
    main = MainWindow(saga_ids=[desk.saga.id])
    main.show()
    main.open_saga(desk.saga.id)
    page = main.page()
    assert isinstance(page, SagaPage)
    page.codex.open_chapter("Saga Management")
    rows = [
        b
        for b in page.findChildren(QPushButton)
        if b.text().strip() in ("Host for Players", "Stop Hosting")
    ]
    assert [b.text().strip() for b in rows] == ["Host for Players"]
    rows[0].click()
    assert main._hosting is not None and main._hosting.isVisible()


@pytest.mark.usefixtures("app")
def test_the_players_are_in_saga_management_and_invite_from_there() -> None:
    from PySide6.QtWidgets import QTableView

    from ars_magica_manager.gui.saga_content import CHAPTERS

    main, page = _players_chapter("Saga Management")
    answers = Answers()
    main.ask = answers  # type: ignore[assignment]
    assert "Players" not in [name for name, _ in CHAPTERS]  # not Saga Content's
    tables = [
        t
        for t in page.findChildren(QTableView)
        if t.model() is not None
        and t.model().headerData(3, t.horizontalHeader().orientation()) == "Remote seat"
    ]
    assert len(tables) == 1
    tables[0].selectRow(0)  # Anna, ready
    QApplication.processEvents()
    [invite] = [
        b for b in page.findChildren(QPushButton) if b.text().strip() == "Issue Invite"
    ]
    invite.click()
    assert main._hosting is not None and main._hosting.isVisible()
    assert answers.last(InviteDialog).issued.player == "Anna"  # type: ignore[attr-defined]


def _handouts_buttons(page: QWidget) -> list[QPushButton]:
    return [
        b
        for b in page.findChildren(QPushButton)
        if b.text().strip() == "Handouts" and b.isVisibleTo(page)
    ]


def _players_chapter(chapter: str) -> tuple[MainWindow, SagaPage]:
    desk = _desk()
    storage.save_saga(desk.saga)
    main = MainWindow(saga_ids=[desk.saga.id])
    main.show()
    main.open_saga(desk.saga.id)
    page = main.page()
    assert isinstance(page, SagaPage)
    page.codex.open_chapter(chapter)
    return main, page


@pytest.mark.usefixtures("app")
def test_with_the_tabletop_on_handouts_opens_the_chosen_players() -> None:
    virtual_tabletop.set_on(True)
    main, page = _players_chapter("Chronicle")
    [table] = _player_tables(page)
    [handouts] = _handouts_buttons(page)
    assert not handouts.isEnabled()  # two players, neither chosen yet
    assert handouts.toolTip() == "Choose a row first."
    table.selectRow(1)  # Bruno
    QApplication.processEvents()
    assert handouts.isEnabled()
    answering(main)
    handouts.click()
    assert main.told == [  # type: ignore[attr-defined]
        ("Bruno's Handouts", "Nothing has been shown or Shared with them yet.")
    ]


@pytest.mark.usefixtures("app")
def test_with_the_tabletop_off_players_has_no_handouts_button() -> None:
    _main, page = _players_chapter("Saga Management")
    assert len(_player_tables(page)) == 1
    assert _handouts_buttons(page) == []


@pytest.mark.usefixtures("app")
def test_on_a_remote_seat_there_is_no_handouts_button() -> None:
    """A storyguide joined from a Remote seat has no Players at all (ADR
    0014), and the section, drawn there anyway, offers no Handouts."""
    virtual_tabletop.set_on(True)
    saga = _desk().saga

    def drawn(inspect: Callable[[str, str, str], None]) -> QWidget:
        return players_section(saga, PALETTES[0], print, inspect, print)

    with viewing.reading_as(viewing.Viewer(viewing.STORYGUIDE, hosts=False), saga):
        page = SagaPage(saga, PALETTES[0], print, players=drawn)
        page.codex.open_chapter("Chronicle")
        assert _player_tables(page) == []
        assert _handouts_buttons(page) == []
        alone = drawn(print)
        alone.show()
        assert _handouts_buttons(alone) == []


def _player_tables(page: SagaPage) -> list[QTableView]:
    return [
        t
        for t in page.findChildren(QTableView)
        if t.model() is not None
        and t.model().headerData(3, t.horizontalHeader().orientation()) == "Remote seat"
        and t.isVisibleTo(page)
    ]


def _hosting_rows(page: SagaPage) -> list[QPushButton]:
    return [
        b
        for b in page.findChildren(QPushButton)
        if b.text().strip() in ("Host for Players", "Stop Hosting")
        and b.isVisibleTo(page)
    ]


@pytest.mark.usefixtures("app")
def test_with_the_preview_on_players_and_hosting_are_in_the_chronicle_chapter() -> None:
    virtual_tabletop.set_on(True)
    desk = _desk()
    storage.save_saga(desk.saga)
    main = MainWindow(saga_ids=[desk.saga.id])
    main.show()
    main.open_saga(desk.saga.id)
    page = main.page()
    assert isinstance(page, SagaPage)
    page.codex.open_chapter("Saga Management")
    assert _player_tables(page) == [] and _hosting_rows(page) == []
    page.codex.open_chapter("Chronicle")
    assert len(_player_tables(page)) == 1
    [host] = _hosting_rows(page)
    host.click()
    assert main._hosting is not None and main._hosting.isVisible()


@pytest.mark.usefixtures("app")
def test_the_window_follows_the_theme() -> None:
    """Opened again after the theme changed, it is drawn in the new one."""
    desk = _desk()
    storage.save_saga(desk.saga)
    main = MainWindow(saga_ids=[desk.saga.id])
    main.show()
    main.open_saga(desk.saga.id)
    main.open_hosting()
    first = main._hosting
    assert first is not None and first.p == main.palette_
    main.choose_theme(PALETTES[0].name, dark=True)
    assert main._hosting is not first  # drawn again, as it was open
    assert main._hosting is not None and main._hosting.p == main.palette_


@pytest.mark.usefixtures("app")
def test_the_window_shows_the_six_words_and_waits_for_requests() -> None:
    desk = _desk()
    window = _window(desk, Answers())
    assert window.remote.isVisible()
    assert len(window.words.text().split()) == 6
    assert window.tabs.currentIndex() == 0  # Requests first
    assert window.no_requests.isVisible() and not window.requests.isVisible()
    assert window.start.isVisible() and not window.stop.isVisible()


@pytest.mark.usefixtures("app")
def test_the_window_offers_remote_seats_only_even_with_an_old_browser_host_saved() -> (
    None
):
    """A settings file from when the app also hosted for browsers still
    names that host: it loads as no host chosen, and the window opens on
    Remote seats, the one way players join."""
    settings.update_settings(
        hosting={"address": "100.64.1.2", "port": 8000, "ssh_port": 2222}
    )
    opened: list[QDialog] = []

    def back_out(dialog: QDialog) -> int:
        opened.append(dialog)
        return 0

    window = HostingWindow(_desk(), PALETTES[0], ask=back_out)
    window.show()
    assert not hosting.HOST.running and hosting.HOST.plan is None
    assert window.remote.isVisible()
    assert window.status.text() == "Not hosted."
    shown = " ".join(
        label.text() for label in window.findChildren(QLabel) if label.isVisible()
    ) + " ".join(b.text() for b in window.findChildren(QPushButton))
    assert "Remote seats" in shown
    for gone in ("Browser", "browser", "terminal", "SSH"):
        assert gone not in shown
    window.start.click()
    assert [d.windowTitle() for d in opened] == ["Host for Remote Seats"]
    window.close()


@pytest.mark.usefixtures("app")
def test_issuing_an_invite_shows_the_line_once_with_the_words() -> None:
    desk = _desk()
    answers = Answers()
    window = _window(desk, answers)
    window.issue.click()
    shown = answers.last(InviteDialog)
    assert isinstance(shown, InviteDialog)
    assert (
        decode_invite(shown.line.toPlainText()).url == "wss://saga.example.com/remote"
    )
    assert answers.last(FieldsDialog).windowTitle() == "Issue Invite"
    shown.copy.click()
    assert QApplication.clipboard().text() == shown.issued.line


class _Heard:
    """A sound player that writes down what it was asked to play."""

    def __init__(self) -> None:
        self.cues: list[str] = []

    def play(self, path: Path) -> None:
        self.cues.append(path.stem)


@pytest.mark.usefixtures("app")
def test_an_invite_still_sounds_the_seal(monkeypatch: pytest.MonkeyPatch) -> None:
    heard = _Heard()
    monkeypatch.setattr(sounds, "_player", heard)
    window = _window(_desk(), Answers())
    window.issue.click()
    assert heard.cues == ["seal"]
    window.close()


@pytest.mark.usefixtures("app")
def test_a_request_is_approved_after_the_words_are_asked_about() -> None:
    desk = _desk()
    anna = players.find(desk.saga, "Anna")
    assert anna is not None
    book = desk.invites()
    book.redeem(book.issue(anna.id), "Anna's laptop", new_device_secret())
    answers = Answers()
    window = _window(desk, answers)
    assert window.requests.rowCount() == 1 and "1 waiting" in window.windowTitle()
    window.approve_button.click()
    question = answers.last(ConfirmDialog)
    assert isinstance(question, ConfirmDialog)
    assert "Approve only if Anna read you these words" in question.question
    assert window.requests.rowCount() == 0
    assert isinstance(answers.shown[-1], NoticeDialog)


@pytest.mark.usefixtures("app")
def test_a_seat_is_revoked_from_the_seats_tab() -> None:
    desk = _desk()
    anna = players.find(desk.saga, "Anna")
    assert anna is not None
    book = desk.invites()
    request = book.redeem(book.issue(anna.id), "Anna's laptop", new_device_secret())
    desk.devices().enrol(book.approve(request.id))
    answers = Answers()
    window = _window(desk, answers)
    assert window.seats.rowCount() == 1 and window.revoke.isEnabled()
    window.revoke.click()
    assert not desk.seats()[0].live
    assert not window.revoke.isEnabled()
    assert window.log.rowCount() >= 4  # issued, redeemed, approved, enrolled, revoked


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("width", [820, 680])
def test_the_window_fits_at_its_size_and_at_its_narrowest(width: int) -> None:
    desk = _desk()
    window = _window(desk, Answers())
    window.resize(width, 680)
    QApplication.processEvents()
    assert window.width() == width
    buttons = (
        window.issue,
        window.approve_button,
        window.new_passcode,
        window.reject_button,
    )
    for button in buttons:
        assert button.geometry().right() <= window.tabs.pages.width()


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("theme", [0, 1])
def test_a_switched_off_rail_writes_its_page_names_faint(theme: int) -> None:
    """With no keychain the rail of pages is switched off: its names, the
    chosen one's and its bar too, are drawn in the faint disabled ink, not
    the label's."""
    p = PALETTES[theme]
    rail = RailPages(p)
    for name in ("Requests", "Devices"):
        rail.addTab(QWidget(), name, "new")
    page = QFrame()
    page.setStyleSheet(f"QFrame {{ background:{p['background']}; }}")
    QHBoxLayout(page).addWidget(rail)
    page.resize(400, 200)
    page.show()
    QApplication.processEvents()

    def strongest() -> float:
        QApplication.processEvents()
        at = rail.rail.mapTo(page, QPoint(0, 0))
        image = page.grab(QRect(at, rail.rail.size())).toImage()
        # The bar at the left edge and the names after the icons: an icon
        # fades as a disabled button's does (pictures.faded).
        icon = range(4, 12 + rail.rail.iconSize().width())
        return max(
            pal.contrast(image.pixelColor(x, y).name(), p["background"])
            for x in range(image.width())
            if x not in icon
            for y in range(image.height())
        )

    try:
        assert strongest() >= pal.READABLE
        rail.setEnabled(False)
        faint = strongest()
        assert faint <= pal.FAINT + 0.2, f"{faint:.2f}"
    finally:
        page.close()


@pytest.mark.usefixtures("app")
def test_a_switched_off_rail_lays_no_gold_wash_on_its_chosen_page() -> None:
    """Switched off, the chosen page is marked by its faint bar alone: the
    gold wash that says "chosen" goes, as the names' ink does."""
    p = PALETTES[0]
    rail = RailPages(p)
    for name in ("Requests", "Devices"):
        rail.addTab(QWidget(), name, "new")
    page = QFrame()
    page.setStyleSheet(f"QFrame {{ background:{p['background']}; }}")
    QHBoxLayout(page).addWidget(rail)
    page.resize(400, 200)
    page.show()

    def just_past_the_bar() -> str:
        QApplication.processEvents()
        row = rail.rail.visualItemRect(rail.rail.item(0))
        at = rail.rail.viewport().mapTo(page, QPoint(row.left() + 3, row.center().y()))
        return page.grab(QRect(at, at)).toImage().pixelColor(0, 0).name().upper()

    try:
        assert just_past_the_bar() != p["background"].upper()
        rail.setEnabled(False)
        assert just_past_the_bar() == p["background"].upper()
    finally:
        page.close()
