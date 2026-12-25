"""Player Remote-seat sign-in, passcode management, seat-ended, changed-address,
and leave-saga confirmation dialogs."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QLineEdit, QPushButton, QWidget

from ..remote.client import (
    HostKeyMismatchError,
    HostUnreachableError,
    SeatClient,
    SeatClientError,
    SeatEndedError,
    SignedIn,
)
from ..remote.identity import NoKeychainError
from ..remote.invites import MIN_PASSCODE_LENGTH
from ..settings import JoinedSaga, normalize_host_url
from .join import StepWindow, plain_label, run_busy, sign_in_problem
from .style.frame import CLOSE
from .style.pieces import serif, text
from .style.tokens import MEDIUM, NARROW, VALUE
from .themes import Palette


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

        prompt = plain_label(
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

        self.asked = plain_label(
            text("", p["label"], serif(VALUE, italic=True), wrap=True)
        )
        self.asked.hide()
        self.column.addWidget(self.asked)
        self.finish_footer()

        self.save.clicked.connect(self._sign_in)
        self.setMinimumWidth(MEDIUM)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, self.passcode.setFocus)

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
        try:
            run_busy(
                lambda: self.client.request_reset(
                    self.address, self.saga.pin, self.saga.saga_id
                )
            )
        except HostKeyMismatchError, SeatEndedError:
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


class ChangePasscodeWindow(StepWindow):
    """Change Passcode: current passcode, then new one twice. Only the
    scrambled new passcode crosses the wire (ADR 0013)."""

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
            plain_label(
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
        label = plain_label(text(label_words, p["foreground"], serif(VALUE)))
        field = QLineEdit()
        field.setEchoMode(QLineEdit.EchoMode.Password)
        label.setBuddy(field)
        self.column.addWidget(label)
        self.column.addWidget(field)
        return field

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, self.current.setFocus)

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
            plain_label(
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
        prompt = plain_label(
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


class ConfirmLeaveWindow(StepWindow):
    """Confirmation before Leave Saga forgets the Device credential and card."""

    controls = (CLOSE,)

    def __init__(
        self, saga_name: str, p: Palette, parent: QWidget | None = None
    ) -> None:
        super().__init__("Leave Saga", "Leave Saga", p, parent)
        self.column.addWidget(
            plain_label(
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
