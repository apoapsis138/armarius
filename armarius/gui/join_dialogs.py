"""Player Remote-seat sign-in, passcode management, seat-ended, changed-address,
and leave-saga confirmation dialogs."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication, QShowEvent
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QWidget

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
from ..remote.invites import MIN_PASSCODE_LENGTH
from ..settings import JoinedSaga, normalize_host_url
from .cards import as_written as plain_text
from .style.frame import CLOSE
from .style.pieces import serif, text
from .style.tokens import MEDIUM, NARROW, VALUE
from .style.window_frame import Window
from .themes import Palette


def format_three_words(words: tuple[str, ...]) -> str:
    return " · ".join(words)


def sign_in_problem(error: Exception) -> str:
    """Plain-language refusal message for any seat client error."""
    if isinstance(error, LockedOutError):
        if error.message.lower().startswith("wrong passcode"):
            return (
                f"That passcode isn't right. Wait {error.wait_seconds} "
                "seconds before trying again."
            )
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
        if error.words:
            return f"{error}\n\n{format_three_words(error.words)}"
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
        self.error = plain_text(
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


class PasscodeWindow(StepWindow):
    """Signing in again to a Hosted elsewhere saga, with forgotten-passcode
    request and changed-address handling."""

    def __init__(
        self,
        saga: JoinedSaga,
        client: SeatClient,
        p: Palette,
        parent: QWidget | None = None,
        *,
        ask_new_address: Callable[[str], str | None] | None = None,
        note: str | None = None,
    ) -> None:
        super().__init__(
            f"Rejoin {saga.display_name}", "Sign In", p, parent, as_written=True
        )
        self.saga = saga
        self.address = saga.address
        self.client = client
        self.signed_in: SignedIn | None = None
        self.seat_ended = False
        self._ask_new_address = ask_new_address

        prompt = plain_text(
            text(
                "Your passcode for this saga.", p["foreground"], serif(VALUE), wrap=True
            )
        )
        self.passcode = QLineEdit()
        self.passcode.setEchoMode(QLineEdit.EchoMode.Password)
        prompt.setBuddy(self.passcode)
        self.column.addWidget(prompt)
        self.column.addWidget(self.passcode)

        self.forgot = QPushButton("I've forgotten my passcode")
        self.forgot.setCursor(Qt.CursorShape.PointingHandCursor)
        self.forgot.clicked.connect(self._ask_reset)
        self.column.addWidget(self.forgot, 0, Qt.AlignmentFlag.AlignLeft)

        self.asked = plain_text(
            text(note or "", p["label"], serif(VALUE, italic=True), wrap=True)
        )
        if not note:
            self.asked.hide()
        self.column.addWidget(self.asked)
        self.finish_footer()

        self.save.clicked.connect(self._sign_in)
        self.setMinimumWidth(MEDIUM)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, self, self.passcode.setFocus)

    def _sign_in(self) -> None:
        while True:
            address_changed = self.address != self.saga.address
            try:
                signed = run_busy(
                    lambda: self.client.sign_in(
                        self.address,
                        self.saga.pin,
                        self.saga.saga_id,
                        self.passcode.text(),
                    )
                )
            except HostUnreachableError as exc:
                if self._ask_new_address is not None:
                    updated = self._ask_new_address(self.address)
                    if updated is not None:
                        self.address = updated
                        continue
                self.refuse(sign_in_problem(exc))
                return
            except HostKeyMismatchError as exc:
                if not address_changed:
                    self.seat_ended = True
                    self.reject()
                    return
                self.address = self.saga.address
                self.refuse(sign_in_problem(exc))
                return
            except SeatEndedError:
                self.seat_ended = True
                self.reject()
                return
            except (SeatClientError, NoKeychainError) as exc:
                self.refuse(sign_in_problem(exc))
                return
            self.signed_in = signed
            self.accept()
            return

    def _ask_reset(self) -> None:
        while True:
            address_changed = self.address != self.saga.address
            try:
                run_busy(
                    lambda: self.client.request_reset(
                        self.address, self.saga.pin, self.saga.saga_id
                    )
                )
            except HostUnreachableError as exc:
                if self._ask_new_address is not None:
                    updated = self._ask_new_address(self.address)
                    if updated is not None:
                        self.address = updated
                        continue
                self.refuse(sign_in_problem(exc))
                return
            except HostKeyMismatchError as exc:
                if not address_changed:
                    self.seat_ended = True
                    self.reject()
                    return
                self.address = self.saga.address
                self.refuse(sign_in_problem(exc))
                return
            except SeatEndedError:
                self.seat_ended = True
                self.reject()
                return
            except (SeatClientError, NoKeychainError) as exc:
                self.refuse(sign_in_problem(exc))
                return
            self.error.hide()
            self.forgot.hide()
            self.asked.setText(
                "Your storyguide has been asked. They'll check it's really you, "
                "then give you a new passcode: type it here when they do."
            )
            self.asked.show()
            self.adjustSize()
            return


class ChangePasscodeWindow(StepWindow):
    """Change Passcode: current passcode, then new one twice. Proves the old
    passcode against a one-use nonce and sends only the new scrypt salt and
    digest (ADR 0013)."""

    def __init__(
        self,
        saga_name: str,
        apply_change: Callable[[str, str], None],
        p: Palette,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            f"Change Passcode for {saga_name}", "Change", p, parent, as_written=True
        )
        self._apply_change = apply_change
        self.seat_ended = False
        self.current = self._password_field(p, "Your passcode now")
        self.new = self._password_field(p, "The new passcode")
        self.column.addWidget(
            plain_text(
                text(
                    f"At least {MIN_PASSCODE_LENGTH} characters: a few words you'll "
                    'remember, such as "grey owl over the mill".',
                    p["label"],
                    serif(VALUE, italic=True),
                    wrap=True,
                )
            )
        )
        self.again = self._password_field(p, "The new one again")
        self.finish_footer()
        self.save.clicked.connect(self._change)
        self.setMinimumWidth(MEDIUM)

    def _password_field(self, p: Palette, label_words: str) -> QLineEdit:
        label = plain_text(text(label_words, p["foreground"], serif(VALUE)))
        field = QLineEdit()
        field.setEchoMode(QLineEdit.EchoMode.Password)
        label.setBuddy(field)
        self.column.addWidget(label)
        self.column.addWidget(field)
        return field

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, self, self.current.setFocus)

    def problem(self) -> str | None:
        if not self.current.text():
            return "Type your passcode now first."
        if len(self.new.text()) < MIN_PASSCODE_LENGTH:
            return f"Passcode must be at least {MIN_PASSCODE_LENGTH} characters."
        if self.new.text() != self.again.text():
            return "The two new passcodes differ: type them again."
        if self.new.text() == self.current.text():
            return "That's the passcode you have now."
        return None

    def _change(self) -> None:
        issue = self.problem()
        if issue is not None:
            self.refuse(issue)
            return
        try:
            run_busy(lambda: self._apply_change(self.current.text(), self.new.text()))
        except SeatEndedError, HostKeyMismatchError:
            self.seat_ended = True
            self.reject()
            return
        except (SeatClientError, NoKeychainError) as exc:
            self.refuse(sign_in_problem(exc))
            return
        self.accept()


class SeatEndedWindow(StepWindow):
    """Shown when a seat was revoked or the host key rotated; offers Forget It."""

    controls = (CLOSE,)

    def __init__(
        self, saga_name: str, p: Palette, parent: QWidget | None = None
    ) -> None:
        super().__init__("Seat Ended", "Forget It", p, parent)
        self.column.addWidget(
            plain_text(
                text(
                    f"Your seat for {saga_name} has ended: the storyguide revoked it, "
                    "or the host's key changed. Ask your storyguide for a new invite."
                    "\n\nForget this saga here?",
                    p["foreground"],
                    serif(VALUE),
                    wrap=True,
                )
            ),
            1,
        )
        self.save.setDefault(False)
        self.cancel.setDefault(True)
        self.save.clicked.connect(self.accept)
        self.finish_footer()
        self.setMinimumWidth(NARROW)


class ChangedAddressWindow(StepWindow):
    """Shown when a saved host address is unreachable; lets the player paste a
    new address and keep their seat."""

    def __init__(
        self,
        saga_name: str,
        current_address: str,
        p: Palette,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__("Can't Reach the Host", "Try Again", p, parent)
        prompt = plain_text(
            text(
                f"The host of {saga_name} can't be reached at this address. "
                "Check the storyguide is hosting. If their address has changed, "
                "paste the new one; your seat stays.",
                p["foreground"],
                serif(VALUE),
                wrap=True,
            )
        )
        self.address_edit = QLineEdit(current_address)
        prompt.setBuddy(self.address_edit)
        self.column.addWidget(prompt)
        self.column.addWidget(self.address_edit)
        self.save.clicked.connect(self._try_again)
        self.finish_footer()
        self.setMinimumWidth(MEDIUM)

    @property
    def chosen_address(self) -> str:
        return self.address_edit.text().strip()

    def _try_again(self) -> None:
        try:
            normalize_host_url(self.chosen_address)
        except ValueError as exc:
            self.refuse(str(exc))
            return
        self.accept()


def make_address_prompter(
    saga_name: str,
    p: Palette,
    ask: Callable[[ChangedAddressWindow], int],
    parent: QWidget | None,
) -> Callable[[str], str | None]:
    """Prompt for a replacement host address when the saved one is unreachable."""

    def _ask(current: str) -> str | None:
        prompt = ChangedAddressWindow(saga_name, current, p, parent)
        if ask(prompt) == int(ChangedAddressWindow.DialogCode.Accepted):
            return prompt.chosen_address
        return None

    return _ask


class ConfirmLeaveWindow(StepWindow):
    """Confirmation before Leave Saga forgets the Device credential and card."""

    controls = (CLOSE,)

    def __init__(
        self, saga_name: str, p: Palette, parent: QWidget | None = None
    ) -> None:
        super().__init__("Leave Saga", "Leave Saga", p, parent)
        self.column.addWidget(
            plain_text(
                text(
                    f"Leave {saga_name}?\n\nThis computer's seat is forgotten: to join "
                    "again you'll need a new invite from your storyguide.",
                    p["foreground"],
                    serif(VALUE),
                    wrap=True,
                )
            ),
            1,
        )
        self.save.setDefault(False)
        self.cancel.setDefault(True)
        self.save.clicked.connect(self.accept)
        self.finish_footer()
        self.setMinimumWidth(NARROW)
