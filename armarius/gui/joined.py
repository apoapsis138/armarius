"""The desktop window's side of joined Remote-seat sagas: Observer bridging
the seat client's background thread onto Qt signals, plus Join a Saga,
rejoining, changing passcode, leaving, and Forget It.

Remote seat transport and keychain modules are imported lazily on first use
so starting Armarius for local play does not load them.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Signal, Slot
from PySide6.QtWidgets import QDialog, QScrollArea

from ..saga_list import listed_sagas
from ..settings import (
    JoinedSaga,
    forget_joined_saga,
    listed_joined_sagas,
    remember_joined_saga,
)
from .saga_pages import HostedShelfActions, saga_list_page, saga_page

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
    """Observer bridging a signed-in `SeatClient` thread onto Qt slots on
    the main window's thread (`AutoConnection` queues cross-thread signals)."""

    view_updated = Signal(object, str)
    reconnected = Signal(object, str)
    seat_ended = Signal(str)
    signed_out = Signal(str)
    failed = Signal(object)

    def __init__(
        self,
        saga: JoinedSaga,
        client: SeatClient,
        initial: SignedIn,
        window: MainWindow,
    ) -> None:
        super().__init__(window)
        self._window = window
        self.saga = saga
        self.client = client
        self.view: RemoteView = initial.view
        self.role: Role = initial.role
        self.seat_id = initial.seat_id
        self.view_updated.connect(self._on_view)
        self.reconnected.connect(self._on_view)
        self.seat_ended.connect(self._on_ended)
        self.signed_out.connect(self._on_signed_out)
        self.failed.connect(self._on_failed)

    @Slot(object, str)
    def _on_view(self, view: object, role: str) -> None:
        self.view = view  # type: ignore[assignment]
        self.role = role  # type: ignore[assignment]
        _refresh_if_showing(self._window, self)

    @Slot(str)
    def _on_ended(self, _message: str) -> None:
        _handle_ended(self._window, self)

    @Slot(str)
    def _on_signed_out(self, _message: str) -> None:
        _handle_signed_out(self._window, self)

    @Slot(object)
    def _on_failed(self, err: object) -> None:
        # start-up: check error type only when a Remote seat fails.
        from ..remote.client import SeatClientError

        if isinstance(err, SeatClientError):
            _handle_failed(self._window, self, err)

    def close(self) -> None:
        self.client.close()


class _SessionRelay:
    """Buffers client background callbacks until `open_session` attaches the
    `JoinedSession`, then flushes queued events in order so no post-Welcome
    revoke, sign-out or view update is lost."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._session: JoinedSession | None = None
        self._queued: list[Callable[[JoinedSession], None]] = []

    def _deliver(self, action: Callable[[JoinedSession], None]) -> None:
        with self._lock:
            session = self._session
            if session is None:
                self._queued.append(action)
                return
        action(session)

    def bind(self, session: JoinedSession) -> None:
        with self._lock:
            self._session = session
            pending, self._queued = self._queued, []
        for action in pending:
            action(session)

    def callbacks(self) -> ClientCallbacks:
        # start-up: load Remote seat client only when joining or rejoining.
        from ..remote.client import ClientCallbacks

        return ClientCallbacks(
            on_view=lambda v, r: self._deliver(lambda s: s.view_updated.emit(v, r)),
            on_reconnected=lambda v, r: self._deliver(
                lambda s: s.reconnected.emit(v, r)
            ),
            on_ended=lambda m: self._deliver(lambda s: s.seat_ended.emit(m)),
            on_signed_out=lambda m: self._deliver(lambda s: s.signed_out.emit(m)),
            on_error=lambda e: self._deliver(lambda s: s.failed.emit(e)),
        )


def shelf_page(window: MainWindow, folder: Path) -> QScrollArea:
    """Draw the Sagas shelf with local sagas, Hosted elsewhere cards, and
    Join a Saga wired to `window`."""
    actions = HostedShelfActions(
        join_saga=lambda: join_saga(window),
        rejoin=lambda saga: rejoin_saga(window, saga),
        change_passcode=lambda saga: change_passcode(window, saga),
        leave_saga=lambda saga: leave_saga(window, saga),
    )
    return saga_list_page(
        listed_sagas(folder),
        folder,
        window.palette_,
        window.open_saga,
        window.choose_file,
        listed_joined_sagas(),
        actions,
    )


def open_session(
    window: MainWindow,
    session: JoinedSession,
    relay: _SessionRelay | None = None,
) -> None:
    """Attach a signed-in `JoinedSession` to `window`, show its saga page,
    and flush any buffered client events."""
    close_session(window)
    window.joined = session
    window.in_joined = True
    window.redraw()
    if relay is not None:
        relay.bind(session)


def close_session(window: MainWindow) -> None:
    """Close any active joined session on `window` and drop its derived key."""
    window.in_joined = False
    if window.joined is not None:
        session = window.joined
        window.joined = None
        session.close()
        session.deleteLater()


def build_page(window: MainWindow) -> tuple[str, QScrollArea]:
    """Draw the active joined session's saga page and update the headpiece."""
    session = window.joined
    assert session is not None
    view = session.view
    window.headpiece.saga = view.info
    return view.info.name, saga_page(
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
    saga = session.saga
    close_session(window)
    window.redraw()
    rejoin_saga(
        window,
        saga,
        note="Your passcode changed on the host. Sign in with the new one.",
    )


def _handle_failed(
    window: MainWindow, session: JoinedSession, error: SeatClientError
) -> None:
    if window.joined is not session:
        return
    # start-up: load join wording helper only on Remote seat refusal.
    from .join_dialogs import sign_in_problem

    close_session(window)
    window.redraw()
    window.tell("Connection Ended", sign_in_problem(error))


def _has_saved_seat(window: MainWindow, saga: JoinedSaga) -> bool | None:
    """Return whether a credential exists, or None after reporting a keychain
    error to the user."""
    # start-up: load keychain error type only on Remote seat use.
    from ..remote.identity import NoKeychainError

    try:
        return window.remote.device_vault().has_any(saga.pin, saga.saga_id)
    except NoKeychainError as exc:
        window.tell("Keychain Unavailable", str(exc))
        return None


def _forget_card_and_credential(window: MainWindow, saga: JoinedSaga) -> bool:
    """Remove `saga` from `app_settings.json` before deleting its keychain
    credential so a locked settings file never strands an unauthenticated card."""
    # start-up: load keychain error type only when forgetting a seat.
    from ..remote.identity import NoKeychainError

    try:
        forget_joined_saga(saga.saga_id, saga.pin)
    except OSError:
        window.tell(
            "Settings Unavailable",
            "Armarius couldn't update your Sagas list. Your seat was kept; "
            "check that your settings file isn't locked and try again.",
        )
        return False
    try:
        window.remote.device_vault().forget(saga.pin, saga.saga_id)
    except NoKeychainError as exc:
        window.tell("Keychain Unavailable", str(exc))
    return True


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
        open_session(window, session, relay)
        if dialog.settings_warning is not None:
            window.tell("Settings Not Saved", dialog.settings_warning)


def _ask_changed_address(
    window: MainWindow, saga: JoinedSaga
) -> Callable[[str], str | None]:
    # start-up: keep dialog imports off the local start path.
    from .join_dialogs import ChangedAddressWindow

    def _ask(current: str) -> str | None:
        prompt = ChangedAddressWindow(
            saga.display_name, current, window.palette_, window
        )
        if window.ask(prompt) == QDialog.DialogCode.Accepted:
            return prompt.chosen_address
        return None

    return _ask


def rejoin_saga(
    window: MainWindow, saga: JoinedSaga, *, note: str | None = None
) -> None:
    """Open a Hosted elsewhere saga: reuse the active session while it holds
    its derived key (including while reconnecting), otherwise prompt for the
    passcode."""
    # start-up: load Remote seat join UI and client only when requested.
    from .join_dialogs import PasscodeWindow

    current = window.joined
    if (
        current is not None
        and current.saga.pin == saga.pin
        and current.saga.saga_id == saga.saga_id
        and current.client.has_derived_key
    ):
        window.in_joined = True
        window.redraw()
        return

    present = _has_saved_seat(window, saga)
    if present is None:
        return
    if not present:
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
        note=note,
    )
    if (
        window.ask(dialog) == QDialog.DialogCode.Accepted
        and dialog.signed_in is not None
    ):
        updated_saga = JoinedSaga(
            saga_id=saga.saga_id,
            name=dialog.signed_in.view.info.name,
            address=dialog.address,
            pin=saga.pin,
        )
        save_failed = False
        try:
            remember_joined_saga(updated_saga)
        except OSError:
            save_failed = True
        session = JoinedSession(updated_saga, client, dialog.signed_in, window)
        open_session(window, session, relay)
        if save_failed:
            window.tell(
                "Settings Not Saved",
                "Signed in, but Armarius couldn't update your Sagas list. "
                "Check that your settings file isn't locked.",
            )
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
    if not live:
        present = _has_saved_seat(window, saga)
        if present is None:
            return
        if not present:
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
    """Leave Saga: confirm, remove the Sagas page card, close any active
    session for it, and forget the OS keychain credential."""
    # start-up: keep dialog imports off the local start path.
    from .join_dialogs import ConfirmLeaveWindow

    confirm = ConfirmLeaveWindow(saga.display_name, window.palette_, window)
    if window.ask(confirm) != QDialog.DialogCode.Accepted:
        return
    if not _forget_card_and_credential(window, saga):
        return
    if (
        window.joined is not None
        and window.joined.saga.pin == saga.pin
        and window.joined.saga.saga_id == saga.saga_id
    ):
        close_session(window)
    window.redraw()


def forget_ended_seat(window: MainWindow, saga: JoinedSaga) -> None:
    """Explain that `saga`'s seat has ended and offer Forget It."""
    # start-up: keep dialog imports off the local start path.
    from .join_dialogs import SeatEndedWindow

    prompt = SeatEndedWindow(saga.display_name, window.palette_, window)
    if window.ask(
        prompt
    ) == QDialog.DialogCode.Accepted and _forget_card_and_credential(window, saga):
        window.redraw()
