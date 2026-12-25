"""The desktop window's side of joined Remote-seat sagas: Observer bridging
the seat client's background thread onto Qt signals, plus Join a Saga,
rejoining, changing passcode, leaving, and Forget It.

Remote seat transport and keychain modules are imported lazily on first use
so starting Armarius for local play does not load them.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QDialog, QScrollArea

from ..settings import (
    JoinedSaga,
    forget_joined_saga,
    remember_joined_saga,
    update_joined_address,
)
from .saga_pages import HostedShelfActions, saga_page

if TYPE_CHECKING:
    from ..remote.client import (
        ClientCallbacks,
        DeviceVault,
        RemoteView,
        SeatClient,
        SeatClientError,
        SignedIn,
    )
    from ..seats import Role
    from .window import MainWindow


@dataclass
class RemoteHooks:
    """Injectable seams for the desktop's Remote seat client (tests replace
    these to talk to an in-memory host and vault)."""

    make_client: Callable[[ClientCallbacks | None], SeatClient] | None = None
    vault: DeviceVault | None = None
    read_clipboard: Callable[[], str] | None = None

    def open_client(self, callbacks: ClientCallbacks | None = None) -> SeatClient:
        if self.make_client is not None:
            return self.make_client(callbacks)
        # start-up: load Remote seat transport only on first Remote seat use.
        from ..remote.client import SeatClient

        return SeatClient(vault=self.device_vault(), callbacks=callbacks)

    def device_vault(self) -> DeviceVault:
        if self.vault is not None:
            return self.vault
        # start-up: load keychain adapter only on first Remote seat use.
        from ..remote.client import DeviceVault

        return DeviceVault()


class JoinedSession(QObject):
    """Observer bridging a signed-in `SeatClient` thread onto Qt signals on
    the main window's thread."""

    view_updated = Signal(object, str)
    connection_lost = Signal()
    reconnected = Signal(object, str)
    seat_ended = Signal(str)
    signed_out = Signal(str)
    failed = Signal(object)

    def __init__(
        self,
        saga: JoinedSaga,
        client: SeatClient,
        initial: SignedIn,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.saga = saga
        self.client = client
        self.view: RemoteView = initial.view
        self.role: Role = initial.role
        self.seat_id = initial.seat_id
        self.lost = False

    def handle_view(self, view: RemoteView, role: Role) -> None:
        self.view = view
        self.role = role
        self.view_updated.emit(view, role)

    def handle_lost(self) -> None:
        self.lost = True
        self.connection_lost.emit()

    def handle_reconnected(self, view: RemoteView, role: Role) -> None:
        self.lost = False
        self.view = view
        self.role = role
        self.reconnected.emit(view, role)

    def handle_ended(self, message: str) -> None:
        self.seat_ended.emit(message)

    def handle_signed_out(self, message: str) -> None:
        self.signed_out.emit(message)

    def handle_error(self, error: SeatClientError) -> None:
        self.failed.emit(error)

    def close(self) -> None:
        self.client.close()


class _SessionRelay:
    """Routes client background callbacks to the `JoinedSession` once bound."""

    def __init__(self) -> None:
        self._session: JoinedSession | None = None

    def bind(self, session: JoinedSession) -> None:
        self._session = session

    def callbacks(self) -> ClientCallbacks:
        # start-up: load Remote seat client only when joining or rejoining.
        from ..remote.client import ClientCallbacks

        return ClientCallbacks(
            on_view=lambda v, r: (
                self._session.handle_view(v, r) if self._session is not None else None
            ),
            on_connection_lost=lambda: (
                self._session.handle_lost() if self._session is not None else None
            ),
            on_reconnected=lambda v, r: (
                self._session.handle_reconnected(v, r)
                if self._session is not None
                else None
            ),
            on_ended=lambda m: (
                self._session.handle_ended(m) if self._session is not None else None
            ),
            on_signed_out=lambda m: (
                self._session.handle_signed_out(m)
                if self._session is not None
                else None
            ),
            on_error=lambda e: (
                self._session.handle_error(e) if self._session is not None else None
            ),
        )


def shelf_actions(window: MainWindow) -> HostedShelfActions:
    """The callbacks for Join a Saga and Hosted elsewhere cards on `window`."""
    return HostedShelfActions(
        join_saga=lambda: join_saga(window),
        rejoin=lambda saga: rejoin_saga(window, saga),
        change_passcode=lambda saga: change_passcode(window, saga),
        leave_saga=lambda saga: leave_saga(window, saga),
    )


def open_session(window: MainWindow, session: JoinedSession) -> None:
    """Attach a signed-in `JoinedSession` to `window` and show its saga page."""
    close_session(window)
    window.joined = session
    window.in_joined = True

    def _on_refresh(_view: object, _role: str) -> None:
        _refresh_if_showing(window, session)

    def _on_ended(_message: str) -> None:
        _handle_ended(window, session)

    def _on_signed_out(_message: str) -> None:
        _handle_signed_out(window, session)

    def _on_failed(err: object) -> None:
        # start-up: check error type only when a Remote seat fails.
        from ..remote.client import SeatClientError

        if isinstance(err, SeatClientError):
            _handle_failed(window, session, err)

    session.view_updated.connect(_on_refresh)
    session.reconnected.connect(_on_refresh)
    session.seat_ended.connect(_on_ended)
    session.signed_out.connect(_on_signed_out)
    session.failed.connect(_on_failed)
    window.redraw()


def close_session(window: MainWindow) -> None:
    """Close any active joined session on `window` and drop its derived key."""
    window.in_joined = False
    if window.joined is not None:
        session = window.joined
        window.joined = None
        session.close()
        session.deleteLater()


def build_page(window: MainWindow) -> QScrollArea:
    """Draw the active joined session's saga page and set the trail/headpiece."""
    session = window.joined
    assert session is not None
    view = session.view
    window.set_joined_chrome(view.info)
    return saga_page(
        view.info,
        view.covenants,
        view.characters,
        window.palette_,
        lambda _character_id: None,
    )


def _refresh_if_showing(window: MainWindow, session: JoinedSession) -> None:
    if window.joined is session and window.in_joined:
        window.redraw(keep_place=True)


def _handle_ended(window: MainWindow, session: JoinedSession) -> None:
    if window.joined is not session:
        return
    saga = session.saga
    close_session(window)
    window.redraw()
    forget_ended_seat(window, saga)


def _handle_signed_out(window: MainWindow, session: JoinedSession) -> None:
    if window.joined is not session:
        return
    close_session(window)
    window.redraw()
    window.tell(
        "Sign In Again",
        "Your passcode changed on the host. Open the saga from Sagas "
        "to sign in with the new one.",
    )


def _handle_failed(
    window: MainWindow, session: JoinedSession, error: SeatClientError
) -> None:
    if window.joined is not session:
        return
    # start-up: load join wording helper only on Remote seat refusal.
    from .join import sign_in_problem

    close_session(window)
    window.redraw()
    window.tell("Connection Ended", sign_in_problem(error))


def join_saga(window: MainWindow) -> None:
    """Open Join a Saga; on sign-in, remember the saga and open it."""
    # start-up: load Remote seat join UI and client only when requested.
    from .join import JoinWindow

    relay = _SessionRelay()
    bridge = relay.callbacks()
    dialog = JoinWindow(
        window.palette_,
        window,
        make_client=lambda: window.remote.open_client(bridge),
        read_clipboard=window.remote.read_clipboard,
    )
    if (
        window.ask(dialog) == QDialog.DialogCode.Accepted
        and dialog.client is not None
        and dialog.signed_in is not None
        and dialog.client.saga_id is not None
        and dialog.client.pin is not None
        and dialog.client.address is not None
    ):
        saga = JoinedSaga(
            saga_id=dialog.client.saga_id,
            name=dialog.signed_in.view.info.name,
            address=dialog.client.address,
            pin=dialog.client.pin,
        )
        session = JoinedSession(saga, dialog.client, dialog.signed_in, window)
        relay.bind(session)
        open_session(window, session)


def _ask_changed_address(
    window: MainWindow, saga: JoinedSaga
) -> Callable[[str], str | None]:
    # start-up: load join dialogs lazily.
    from .join_dialogs import ChangedAddressWindow

    def _ask(current: str) -> str | None:
        prompt = ChangedAddressWindow(
            saga.display_name, current, window.palette_, window
        )
        if window.ask(prompt) == QDialog.DialogCode.Accepted:
            return prompt.chosen_address
        return None

    return _ask


def rejoin_saga(window: MainWindow, saga: JoinedSaga) -> None:
    """Open a Hosted elsewhere saga: reuse the active session if still signed
    in to it, otherwise prompt for the passcode."""
    # start-up: load Remote seat join UI and client only when requested.
    from .join_dialogs import PasscodeWindow

    current = window.joined
    if (
        current is not None
        and current.saga.pin == saga.pin
        and current.saga.saga_id == saga.saga_id
        and current.client.signed_in
    ):
        window.in_joined = True
        window.redraw()
        return

    if not window.remote.device_vault().has_any(saga.pin, saga.saga_id):
        forget_ended_seat(window, saga)
        return

    relay = _SessionRelay()
    client = window.remote.open_client(relay.callbacks())
    dialog = PasscodeWindow(
        saga,
        client,
        window.palette_,
        window,
        ask_new_address=_ask_changed_address(window, saga),
    )
    if (
        window.ask(dialog) == QDialog.DialogCode.Accepted
        and dialog.signed_in is not None
    ):
        updated_address = dialog.address
        if updated_address != saga.address:
            try:
                update_joined_address(saga.saga_id, saga.pin, updated_address)
            except OSError:
                pass
        updated_saga = JoinedSaga(
            saga_id=saga.saga_id,
            name=dialog.signed_in.view.info.name,
            address=updated_address,
            pin=saga.pin,
        )
        try:
            remember_joined_saga(updated_saga)
        except OSError:
            pass
        session = JoinedSession(updated_saga, client, dialog.signed_in, window)
        relay.bind(session)
        open_session(window, session)
    else:
        client.close()
        if dialog.seat_ended:
            forget_ended_seat(window, saga)


def change_passcode(window: MainWindow, saga: JoinedSaga) -> None:
    """Change Passcode from a Hosted elsewhere card: uses the live session if
    signed in to `saga` (updating its in-memory reconnect key), otherwise
    connects briefly on its own client."""
    # start-up: load Remote seat join UI and client only when requested.
    from .join_dialogs import ChangePasscodeWindow

    current = window.joined
    live = (
        current is not None
        and current.saga.pin == saga.pin
        and current.saga.saga_id == saga.saga_id
        and current.client.signed_in
    )
    if not live and not window.remote.device_vault().has_any(saga.pin, saga.saga_id):
        forget_ended_seat(window, saga)
        return

    temp_client: SeatClient | None = None

    def _apply(old: str, new: str) -> None:
        nonlocal temp_client
        if live and current is not None:
            current.client.change_passcode(old, new)
            return
        if temp_client is None:
            temp_client = window.remote.open_client(None)
        temp_client.change_passcode_with_sign_in(
            saga.address, saga.pin, saga.saga_id, old, new
        )

    dialog = ChangePasscodeWindow(saga.display_name, _apply, window.palette_, window)
    try:
        if window.ask(dialog) == QDialog.DialogCode.Accepted:
            window.tell(
                "Change Passcode",
                "Your passcode is changed. Use the new one from now on, on "
                "every computer you join this saga from.",
            )
        elif dialog.seat_ended:
            forget_ended_seat(window, saga)
    finally:
        if temp_client is not None:
            temp_client.close()


def leave_saga(window: MainWindow, saga: JoinedSaga) -> None:
    """Leave Saga: confirm, close any active session for it, remove the OS
    keychain credential and forget the Sagas page card."""
    # start-up: load join dialogs lazily.
    from .join_dialogs import ConfirmLeaveWindow

    confirm = ConfirmLeaveWindow(saga.display_name, window.palette_, window)
    if window.ask(confirm) != QDialog.DialogCode.Accepted:
        return
    if (
        window.joined is not None
        and window.joined.saga.pin == saga.pin
        and window.joined.saga.saga_id == saga.saga_id
    ):
        close_session(window)
    window.remote.device_vault().forget(saga.pin, saga.saga_id)
    try:
        forget_joined_saga(saga.saga_id, saga.pin)
    except OSError:
        pass
    window.redraw()


def forget_ended_seat(window: MainWindow, saga: JoinedSaga) -> None:
    """Explain that `saga`'s seat has ended and offer Forget It."""
    # start-up: load join dialogs lazily.
    from .join_dialogs import SeatEndedWindow

    prompt = SeatEndedWindow(saga.display_name, window.palette_, window)
    if window.ask(prompt) == QDialog.DialogCode.Accepted:
        window.remote.device_vault().forget(saga.pin, saga.saga_id)
        try:
            forget_joined_saga(saga.saga_id, saga.pin)
        except OSError:
            pass
        window.redraw()
