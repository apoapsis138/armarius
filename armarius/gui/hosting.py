"""The desktop's Host for Players window: the one place the storyguide hosts
the saga and manages who connects, and the box an Invite is shown in.

At the top, how players join and whether the saga is hosted, with Host and
Stop Hosting and the host's six words, read aloud on the group's call. Under
it Requests (Issue Invite, then Approve or Reject each computer that redeems
one), Seats (Revoke, Rotate Host Key) and Log.

It draws the rows the port hands it, and has `HostSession` do what its buttons
say. It stays open beside the page, without blocking it, and looks for new
requests every few seconds while it is shown.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QGuiApplication, QHideEvent, QShowEvent, QTextOption
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from ..artwork import Concept
from ..host_desk import HostDesk, IssuedInvite
from ..port import FormRequest, Told
from ..port.hosting import (
    HOSTING_TITLE,
    LOG_COLUMNS,
    REQUEST_COLUMNS,
    SEAT_COLUMNS,
    HostingView,
    approve_form,
    host_form,
    invite_words,
    reject_form,
    revoke_form,
    rotate_form,
    stop_form,
)
from ..port.players import Step
from . import pictures
from .cards import edit_button
from .pictures import SERIF
from .style.pieces import own_sheet, serif, text
from .style.tokens import HEADING, HINT, VALUE, S
from .style.window_frame import Window
from .themes import Palette
from .widgets.ledgers import fill_ledger, ledger_choice, ledger_table
from .widgets.rail import RailRows

if TYPE_CHECKING:
    from .hosting_session import HostSession

#: How often the window looks for new requests while it is shown (ms).
REFRESH_EVERY = 2000
#: The narrowest the window may be drawn: the rail and a table beside it.
NARROWEST = 680
#: The log filter's first choice, whose value is no player's.
EVERYONE = "Everyone"


class RailPages(QWidget):
    """Pages beside a slim rail of their names, drawn as a record page's
    chapters are (widgets.codex.Codex): the chosen one in the heading colour with
    a bar at its edge, so it is marked by place as well as colour."""

    WIDTH = 150

    def __init__(self, p: Palette) -> None:
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(S)
        self.rail = QListWidget()
        self.rail.setObjectName("rail")
        self.rail.setIconSize(QSize(18, 18))
        self.rail.setFixedWidth(self.WIDTH)
        self.rail.setFont(serif(VALUE))
        self.rail.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rail.setStyleSheet(
            "QListWidget#rail { background:transparent; border:none; }"
            f" QListWidget#rail::item {{ padding:7px 6px; color:{p['label']};"
            " border:none; }"
            " QListWidget#rail::item:selected { background:transparent;"
            f" color:{p['heading']}; border-left:3px solid {p['heading']}; }}"
            # Switched off (no keychain), every name is in the faint ink
            # of a disabled button, the chosen one's bar too.
            f" QListWidget#rail::item:disabled {{ color:{p['disabled']};"
            f" border-left-color:{p['disabled']}; }}"
        )
        self.rail.setItemDelegate(RailRows(self.rail, p))
        self.pages = QStackedWidget()
        self.rail.currentRowChanged.connect(self.pages.setCurrentIndex)
        row.addWidget(self.rail)
        row.addWidget(self.pages, 1)
        self.p = p

    def add(self, page: QWidget, name: str, concept: Concept) -> None:
        self.pages.addWidget(page)
        QListWidgetItem(pictures.icon(concept, self.p["label"], 18), name, self.rail)
        if self.rail.count() == 1:
            self.rail.setCurrentRow(0)

    def choose(self, index: int) -> None:
        self.rail.setCurrentRow(index)

    def chosen(self) -> int:
        return self.rail.currentRow()

    def rename(self, index: int, name: str) -> None:
        self.rail.item(index).setText(name)


class InviteDialog(Window):
    """An Invite, shown this once: the line to paste into a chat, with a Copy
    button, the host's six words to read out, and the passcode if one was just
    given."""

    def __init__(self, issued: IssuedInvite, p: Palette, parent: QWidget) -> None:
        title = f"Invite for {issued.player}"
        super().__init__(title, p, parent, as_written=True)
        self.issued = issued
        self.add_heading(title)
        send, call, passcode = invite_words(issued)
        self._say(send)
        line_row = QHBoxLayout()
        # Wrapped anywhere, in plain letters: a code is read character by
        # character if it must be typed.
        self.line = QPlainTextEdit(issued.line)
        self.line.setReadOnly(True)
        # The app's style sheet sets every input in its display face, all
        # capitals; the code is set in the body's serif instead.
        self.line.setStyleSheet(
            own_sheet(f"font-family: '{SERIF}'; font-size: {VALUE.size}pt;")
        )
        self.line.setWordWrapMode(QTextOption.WrapMode.WrapAnywhere)
        self.line.setFixedHeight(4 * self.line.fontMetrics().lineSpacing() + 12)
        line_row.addWidget(self.line, 1)
        self.copy = edit_button("Copy", p, self._copy, "export")
        line_row.addWidget(self.copy, 0, Qt.AlignmentFlag.AlignTop)
        self.column.addLayout(line_row)
        self._say(call)
        half = len(issued.host_words) // 2
        lines = issued.host_words[:half], issued.host_words[half:]
        self.column.addWidget(_read_out("\n".join(map(" · ".join, lines)), p))
        if issued.passcode:
            self._say(passcode)
            self.column.addWidget(_read_out(issued.passcode, p))
        self.column.addStretch(1)
        self.add_close_row()
        self.close_button.setText("Done")
        self.setMinimumWidth(NARROWEST)

    def _say(self, words: str) -> None:
        ink = self.p["foreground"]
        self.column.addWidget(text(words, ink, serif(VALUE), wrap=True))

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText(self.issued.line)
        self.copy.setText(" Copied")


def _read_out(words: str, p: Palette) -> QLabel:
    label = text(words, p["heading"], serif(HEADING, bold=True))
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


def _row(*widgets: QWidget) -> QHBoxLayout:
    row = QHBoxLayout()
    for widget in widgets:
        row.addWidget(widget)
    row.addStretch(1)
    return row


class HostingWindow(Window):
    """The Host for Players window (see the module's docstring)."""

    def __init__(self, session: HostSession, p: Palette, parent: QWidget) -> None:
        super().__init__(HOSTING_TITLE, p, parent)
        self.setModal(False)
        self.session = session
        self.shown = HostingView(hosting=False, status="")
        self.add_heading(HOSTING_TITLE)
        self.column.addWidget(
            text(
                "Players join with Remote seats: their own Armarius, over the "
                "internet, through your tunnel.",
                p["label"],
                serif(VALUE, italic=True),
                wrap=True,
            )
        )
        status_row = QHBoxLayout()
        self.status = text("", p["foreground"], serif(VALUE), wrap=True)
        status_row.addWidget(self.status, 1)
        self.start = self._asks("Host", host_form, "players")
        self.stop = self._asks("Stop Hosting", stop_form, "players")
        status_row.addWidget(self.start, 0, Qt.AlignmentFlag.AlignTop)
        status_row.addWidget(self.stop, 0, Qt.AlignmentFlag.AlignTop)
        self.column.addLayout(status_row)
        self.column.addWidget(self._panel(), 1)
        self.add_close_row()
        self.setMinimumWidth(NARROWEST)
        self.resize(820, 680)
        self.timer = QTimer(self)
        self.timer.setInterval(REFRESH_EVERY)
        self.timer.timeout.connect(session.refresh)
        self.refresh()

    # Building

    def _asks(
        self,
        label: str,
        form: Callable[[HostDesk], FormRequest[Step] | Told],
        icon: Concept,
    ) -> QPushButton:
        """A button that asks a form of the desk."""

        def ask() -> None:
            self.session.run(partial(form, self.session.desk), self)

        return edit_button(label, self.p, ask, icon)

    def _asks_of(
        self,
        label: str,
        form: Callable[[HostDesk, str], FormRequest[Step] | Told],
        table: QTableWidget,
        icon: Concept,
    ) -> QPushButton:
        """A button that asks a form about the row chosen in `table`."""

        def about(desk: HostDesk) -> FormRequest[Step] | Told:
            return form(desk, chosen)

        def ask() -> None:
            nonlocal chosen
            chosen = ledger_choice(table)
            self.session.run(partial(about, self.session.desk), self)

        chosen = ""
        return edit_button(label, self.p, ask, icon)

    def _panel(self) -> QWidget:
        p = self.p
        panel = QWidget()
        column = QVBoxLayout(panel)
        column.setContentsMargins(0, S, 0, 0)
        column.setSpacing(S)
        lead = "Your host's six words, to read aloud on the call when a player "
        lead += "first connects:"
        italic = serif(VALUE, italic=True)
        column.addWidget(text(lead, p["label"], italic, wrap=True))
        self.words = _read_out("", p)
        column.addWidget(self.words)
        self.pin = text("", p["dim"], serif(HINT), wrap=True)
        self.pin.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        column.addWidget(self.pin)
        self.tabs = RailPages(p)
        self.tabs.add(self._requests_tab(), "Requests", "new")
        self.tabs.add(self._seats_tab(), "Seats", "character")
        self.tabs.add(self._log_tab(), "Log", "history")
        column.addWidget(self.tabs, 1)
        return panel

    def _requests_tab(self) -> QWidget:
        p = self.p
        tab = QWidget()
        column = QVBoxLayout(tab)
        self.requests = ledger_table(REQUEST_COLUMNS, p)
        self.requests.setAccessibleName("Requests")
        self.issue = edit_button("Issue Invite", p, self._issue, "players")
        self.approve = self._asks_of("Approve", approve_form, self.requests, "edit")
        self.new_passcode = edit_button(
            "Set New Passcode", p, self._set_new_passcode, "edit"
        )
        self.reject_button = self._asks_of(
            "Reject", reject_form, self.requests, "delete"
        )
        column.addLayout(
            _row(self.issue, self.approve, self.new_passcode, self.reject_button)
        )
        self.requests.itemSelectionChanged.connect(self._request_chosen)
        column.addWidget(self.requests, 1)
        self.no_requests = text(
            "No one is waiting. When a player redeems an Invite, their device "
            "shows here: ask them to read you its three words, then Approve. "
            "A player who has forgotten their passcode asks here too: check "
            "it's really them, then Set New Passcode.",
            p["dim"],
            serif(VALUE, italic=True),
            wrap=True,
        )
        column.addWidget(self.no_requests)
        return tab

    def _seats_tab(self) -> QWidget:
        tab = QWidget()
        column = QVBoxLayout(tab)
        self.seats = ledger_table(SEAT_COLUMNS, self.p)
        self.seats.setAccessibleName("Seats")
        self.revoke = self._asks_of("Revoke", revoke_form, self.seats, "delete")
        self.rotate = self._asks("Rotate Host Key", rotate_form, "update")
        column.addLayout(_row(self.revoke, self.rotate))
        self.seats.itemSelectionChanged.connect(self._seat_chosen)
        column.addWidget(self.seats, 1)
        return tab

    def _log_tab(self) -> QWidget:
        p = self.p
        tab = QWidget()
        column = QVBoxLayout(tab)
        self.log_filter = QComboBox()
        self.log_filter.setAccessibleName("Show")
        self.log_filter.addItem(EVERYONE, "")
        self.log_filter.currentIndexChanged.connect(self._fill_log)
        show = text("Show", p["label"], serif(VALUE, italic=True))
        column.addLayout(_row(show, self.log_filter))
        self.log = ledger_table(LOG_COLUMNS, p)
        self.log.setAccessibleName("Log")
        column.addWidget(self.log, 1)
        return tab

    # Showing

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.timer.start()

    def hideEvent(self, event: QHideEvent) -> None:
        self.timer.stop()
        super().hideEvent(event)

    def refresh(self) -> None:
        """Draw the status and every list again as they now are."""
        view = self.shown = self.session.view()
        self.status.setText(view.status)
        self.start.setVisible(not view.hosting)
        self.stop.setVisible(view.hosting)
        self.words.setText(" · ".join(view.words))
        self.pin.setText(view.problem or f"Fingerprint: {view.fingerprint}")
        self.tabs.setEnabled(not view.problem)
        waiting = len(view.requests)
        self.requests.setVisible(bool(waiting))
        self.no_requests.setVisible(not waiting)
        fill_ledger(self.requests, [(each.key, each.cells) for each in view.requests])
        self._request_chosen()
        said = f" ({waiting} waiting)" if waiting else ""
        self.setWindowTitle(HOSTING_TITLE + said)
        self.tabs.rename(0, f"Requests ({waiting})" if waiting else "Requests")
        fill_ledger(self.seats, [(each.key, each.cells) for each in view.seats])
        self._seat_chosen()
        self._fill_filter()
        self._fill_log()

    def _request_chosen(self) -> None:
        """Approve acts on a computer's request, Set New Passcode on a
        player's ask for one, Reject on either."""
        key = ledger_choice(self.requests)
        chosen = next((each for each in self.shown.requests if each.key == key), None)
        resetting = chosen is not None and chosen.for_passcode
        self.approve.setEnabled(chosen is not None and not resetting)
        self.new_passcode.setEnabled(resetting)
        self.reject_button.setEnabled(chosen is not None)

    def _seat_chosen(self) -> None:
        """Revoke acts on a live seat only."""
        key = ledger_choice(self.seats)
        self.revoke.setEnabled(any(s.key == key and s.live for s in self.shown.seats))

    def _fill_filter(self) -> None:
        """Offer each player in the filter, keeping the one chosen."""
        box = self.log_filter
        wanted = [("", EVERYONE), *self.shown.players]
        if wanted == [(box.itemData(i), box.itemText(i)) for i in range(box.count())]:
            return
        chosen = box.currentData()
        box.blockSignals(True)
        box.clear()
        for player_id, name in wanted:
            box.addItem(name, player_id)
        box.setCurrentIndex(max(box.findData(chosen), 0))
        box.blockSignals(False)

    def _fill_log(self) -> None:
        player_id = self.log_filter.currentData()
        rows = [
            (each.key, each.cells)
            for each in self.shown.log
            if player_id in ("", each.player_id)
        ]
        fill_ledger(self.log, rows)

    # Acting

    def _issue(self) -> None:
        self.session.invite(over=self)

    def _set_new_passcode(self) -> None:
        key = ledger_choice(self.requests)
        for each in self.shown.requests:
            if each.key == key:
                self.session.edit_player(each.player_id, over=self)
                return
