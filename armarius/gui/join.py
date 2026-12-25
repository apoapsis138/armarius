"""Joining a hosted saga from the desktop (first-time join wizard) and shared
helpers for player Remote-seat dialogs.

Pattern: plain window steps (`QStackedWidget` pages, not the State pattern):

0. Paste (or clipboard-filled) v6 Invite line (`armarius6:…`).
1. Combined six host words (compared by voice before anything is sent) and
   this computer's name.
2. Three host-picked verification words, polling every few seconds until the
   storyguide approves.
3. Passcode sign-in (derived key kept in memory only).
"""

from __future__ import annotations

import socket
from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication, QShowEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..remote.client import (
    HostKeyMismatchError,
    HostUnreachableError,
    InviteRefusedError,
    LockedOutError,
    OtherSagaError,
    RefusalError,
    SeatClient,
    SeatClientError,
    SeatEndedError,
    SignedIn,
    SignedOutError,
    StillWaitingError,
    UnreadableReply,
    VersionMismatchError,
)
from ..remote.identity import NoKeychainError
from ..remote.invites import (
    INVITE_PREFIX,
    InviteError,
    InviteToken,
    decode_invite,
    pin_words,
)
from ..settings import (
    JoinedSaga,
    forget_joined_saga,
    normalize_host_url,
    remember_joined_saga,
)
from .style.pieces import serif, text
from .style.tokens import HEADING, MEDIUM, VALUE, WIDE, S
from .style.window_frame import Window
from .themes import Palette

#: How often the waiting step polls the host for approval (ms).
ASK_EVERY = 2000


def plain_label(label: QLabel) -> QLabel:
    """Display `label` strictly as plain text, never parsed as HTML."""
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label


def format_six_words(pin: str) -> str:
    """Format the six host fingerprint words across two lines of three."""
    words = pin_words(pin).split()
    return f"{' · '.join(words[:3])}\n{' · '.join(words[3:6])}"


def format_three_words(words: tuple[str, ...]) -> str:
    """Format the three host-picked verification words for reading aloud."""
    return " · ".join(words)


def _read_system_clipboard() -> str:
    return QGuiApplication.clipboard().text()


def sign_in_problem(error: Exception) -> str:
    """Plain-language refusal message for any seat client error."""
    if isinstance(error, LockedOutError):
        return f"Too many wrong passcodes: try again in {error.wait_seconds} seconds."
    if isinstance(error, VersionMismatchError):
        if error.older == "seat":
            return (
                "This copy of Armarius is older than the host's. "
                "Update Armarius to join this saga."
            )
        return (
            "The storyguide's Armarius is older than yours. "
            "Ask your storyguide to update Armarius."
        )
    if isinstance(error, OtherSagaError):
        return (
            "Another saga is hosted at that address. "
            "Check with your storyguide that they opened the right saga."
        )
    if isinstance(error, HostKeyMismatchError):
        return (
            "The host at that address has a different key. "
            "Check the address your storyguide sent you, or ask for a new invite."
        )
    if isinstance(error, StillWaitingError):
        return str(error)
    if isinstance(error, SeatEndedError):
        return (
            "Your seat for this saga has ended. Ask your storyguide for a new invite."
        )
    if isinstance(error, SignedOutError):
        return "Your passcode changed on the host. Sign in with the new one."
    if isinstance(error, NoKeychainError | UnreadableReply | InviteRefusedError):
        return str(error)
    if isinstance(error, HostUnreachableError):
        return (
            "The host can't be reached. Check the storyguide is hosting, and try again."
        )
    if isinstance(error, RefusalError):
        return error.message
    return str(error)


def run_busy[T](work: Callable[[], T]) -> T:
    """Run one short network step with the wait cursor visible."""
    QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        return work()
    finally:
        QGuiApplication.restoreOverrideCursor()


class StepWindow(Window):
    """Shared skeleton for player Remote-seat dialogs: heading, body, plain-text
    error line, and Cancel + primary action footer."""

    def __init__(
        self,
        title: str,
        action: str,
        p: Palette,
        parent: QWidget | None,
        *,
        as_written: bool = False,
    ) -> None:
        super().__init__(title, p, parent, as_written=as_written)
        self.add_heading(title)
        self.error = plain_label(
            text("", p["text-error"], serif(VALUE, italic=True), wrap=True)
        )
        self.error.hide()
        self.cancel = QPushButton("Cancel")
        self.cancel.clicked.connect(self.reject)
        self.save = QPushButton(action)
        self.save.setDefault(True)

    def finish_footer(self) -> None:
        self.column.addWidget(self.error)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.cancel)
        row.addWidget(self.save)
        self.column.addLayout(row)

    def refuse(self, words: str) -> None:
        self.error.setText(words)
        self.error.show()


class JoinWindow(StepWindow):
    """First-time join flow: Invite -> six words + computer name -> waiting
    three words -> passcode sign-in. Accepted means `signed_in` is set and
    `client` holds the active signed-in session."""

    def __init__(
        self,
        p: Palette,
        parent: QWidget | None = None,
        *,
        make_client: Callable[[], SeatClient] = SeatClient,
        read_clipboard: Callable[[], str] | None = None,
        poll_interval_ms: int = ASK_EVERY,
    ) -> None:
        super().__init__("Join a Saga", "Continue", p, parent)
        self._make_client = make_client
        self.client: SeatClient | None = None
        self.signed_in: SignedIn | None = None
        self._invite: InviteToken | None = None
        self._raw_invite = ""

        self.steps = QStackedWidget()
        self.column.addWidget(self.steps, 1)
        self._build_paste_page(read_clipboard)
        self._build_combined_page()
        self._build_waiting_page()
        self._build_passcode_page()
        self.finish_footer()

        self.timer = QTimer(self)
        self.timer.setInterval(poll_interval_ms)
        self.timer.timeout.connect(self._poll)
        self.save.clicked.connect(self._next)
        self.setMinimumWidth(MEDIUM)
        self.resize(WIDE - 80, 440)

    def _page(self, *widgets: QWidget) -> QWidget:
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(S)
        for widget in widgets:
            column.addWidget(widget)
        column.addStretch(1)
        self.steps.addWidget(page)
        return page

    def _say(self, words: str) -> QLabel:
        return plain_label(text(words, self.p["foreground"], serif(VALUE), wrap=True))

    def _build_paste_page(self, read_clipboard: Callable[[], str] | None) -> None:
        self.invite = QPlainTextEdit()
        self.invite.setPlaceholderText(f"{INVITE_PREFIX}…")
        self.invite.setFixedHeight(96)
        self.clipboard_note = plain_label(
            text("", self.p["label"], serif(VALUE, italic=True), wrap=True)
        )
        self.clipboard_note.hide()

        # Read clipboard once on open; keep only if it parses as a fresh v6 Invite.
        reader = (
            read_clipboard if read_clipboard is not None else _read_system_clipboard
        )
        candidate = reader().strip()
        if candidate:
            try:
                decode_invite(candidate)
            except InviteError:
                candidate = ""
        if candidate:
            self.invite.setPlainText(candidate)
            self.clipboard_note.setText("Filled in from your clipboard.")
            self.clipboard_note.show()

        self._page(
            self._say(
                f"Paste the invite line your storyguide sent you. It begins with "
                f"{INVITE_PREFIX} and works once, on this computer."
            ),
            self.invite,
            self.clipboard_note,
        )

    def _build_combined_page(self) -> None:
        self.words = plain_label(text("", self.p["heading"], serif(HEADING, bold=True)))
        self.words.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.device_label = self._say(
            "This computer's name, so your storyguide knows which one is asking."
        )
        self.device = QLineEdit(socket.gethostname()[:60])
        self.device.setMaxLength(60)
        self.device_label.setBuddy(self.device)
        self.match = QPushButton("They match, ask for a seat")
        self.match.clicked.connect(self._ask_for_seat)
        self.mismatch = QPushButton("They don't match")
        self.mismatch.clicked.connect(self._words_differ)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.match)
        row.addWidget(self.mismatch)
        row.addStretch(1)
        buttons = QWidget()
        buttons.setLayout(row)
        self._page(
            self._say(
                "Do these match the six words your storyguide reads out on your call?"
            ),
            self.words,
            self.device_label,
            self.device,
            buttons,
        )

    def _build_waiting_page(self) -> None:
        self.device_words = plain_label(
            text("", self.p["heading"], serif(HEADING, bold=True))
        )
        self.device_words.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.waiting = plain_label(
            text("", self.p["label"], serif(VALUE, italic=True), wrap=True)
        )
        self._page(
            self._say(
                "Read these three words to your storyguide. When they match "
                "what their screen shows, they will let you in."
            ),
            self.device_words,
            self.waiting,
        )

    def _build_passcode_page(self) -> None:
        prompt = self._say(
            "You're in. Now your passcode, the one your storyguide gave you."
        )
        self.passcode = QLineEdit()
        self.passcode.setEchoMode(QLineEdit.EchoMode.Password)
        prompt.setBuddy(self.passcode)
        self._page(prompt, self.passcode)

    def _focus_field(self) -> None:
        field = {0: self.invite, 1: self.device, 3: self.passcode}.get(
            self.steps.currentIndex()
        )
        if field is not None:
            field.setFocus()
            if isinstance(field, QLineEdit):
                field.selectAll()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, self._focus_field)

    def _step(self, index: int, button: str | None) -> None:
        self.steps.setCurrentIndex(index)
        self.error.hide()
        self.save.setVisible(button is not None)
        if button is not None:
            self.save.setText(button)
        self._focus_field()

    def _next(self) -> None:
        if self.steps.currentIndex() == 0:
            self._read_invite()
        elif self.steps.currentIndex() == 3:
            self._sign_in()

    def _read_invite(self) -> None:
        raw = self.invite.toPlainText().strip()
        try:
            parsed = decode_invite(raw)
            normalize_host_url(parsed.address)
        except (InviteError, ValueError) as exc:
            self.refuse(str(exc))
            return
        self._invite = parsed
        self._raw_invite = raw
        self.words.setText(format_six_words(parsed.pin))
        self._step(1, None)

    def _words_differ(self) -> None:
        self._invite = None
        self._raw_invite = ""
        self._step(0, "Continue")
        self.refuse(
            "Then don't go on: the invite may have been changed on its way to "
            "you. Nothing was sent. Ask your storyguide for a new one, by a "
            "different way if you can."
        )

    def _ensure_client(self) -> SeatClient:
        if self.client is None:
            self.client = self._make_client()
        return self.client

    def _ask_for_seat(self) -> None:
        invite = self._invite
        name = " ".join(self.device.text().split())
        if invite is None or not name:
            self.refuse("Give this computer a name.")
            return
        client = self._ensure_client()
        try:
            result = run_busy(lambda: client.redeem(self._raw_invite, name))
        except (SeatClientError, NoKeychainError) as exc:
            self.refuse(sign_in_problem(exc))
            return
        try:
            remember_joined_saga(
                JoinedSaga(invite.saga_id, "", invite.address, invite.pin)
            )
        except OSError:
            pass  # keychain holds the pending seat; sign-in retries saving settings
        self.device_words.setText(format_three_words(result.words))
        self.waiting.setText("Waiting for your storyguide…")
        self._step(2, None)
        self.timer.start()

    def _poll(self) -> None:
        invite = self._invite
        if invite is None or self.client is None:
            return
        try:
            result = self.client.poll_join_status(
                invite.address, invite.pin, invite.saga_id
            )
        except HostUnreachableError:
            self.waiting.setText("Lost the host for a moment; still waiting…")
            return
        except (SeatClientError, NoKeychainError) as exc:
            self.timer.stop()
            self.refuse(sign_in_problem(exc))
            return
        if result.status == "approved":
            self.timer.stop()
            self._step(3, "Sign In")
        elif result.status == "rejected":
            self.timer.stop()
            self._forget_waiting_entry(invite)
            self.waiting.setText("Your storyguide turned this computer away.")
        elif result.status == "lapsed":
            self.timer.stop()
            self._forget_waiting_entry(invite)
            self.waiting.setText(
                "The request lapsed. Ask your storyguide for a new invite."
            )

    def _forget_waiting_entry(self, invite: InviteToken) -> None:
        try:
            forget_joined_saga(invite.saga_id, invite.pin)
        except OSError:
            pass

    def _sign_in(self) -> None:
        invite = self._invite
        if invite is None or self.client is None:
            return
        client = self.client
        try:
            signed = run_busy(
                lambda: client.sign_in(
                    invite.address,
                    invite.pin,
                    invite.saga_id,
                    self.passcode.text(),
                )
            )
        except (SeatClientError, NoKeychainError) as exc:
            self.refuse(sign_in_problem(exc))
            return
        self.signed_in = signed
        try:
            remember_joined_saga(
                JoinedSaga(
                    invite.saga_id, signed.view.info.name, invite.address, invite.pin
                )
            )
        except OSError:
            pass
        self.accept()

    def reject(self) -> None:
        self.timer.stop()
        if self.client is not None:
            self.client.close()
            self.client = None
        super().reject()
