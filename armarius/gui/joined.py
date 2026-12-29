"""The desktop window's side of joined Remote-seat sagas: Observer bridging
the seat client's background thread onto Qt signals, plus Join a Saga,
rejoining, changing passcode, leaving, and Forget It.

Remote seat transport and keychain modules are imported lazily on first use
so starting Armarius for local play does not load them.
"""

from __future__ import annotations

import contextlib
import threading
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QTimer, Signal, Slot
from PySide6.QtWidgets import QDialog, QScrollArea

from ..saga_list import listed_sagas, unfinished_delete
from ..settings import (
    JoinedSaga,
    forget_joined_saga,
    listed_joined_sagas,
    remember_joined_saga,
)
from .saga_pages import HostedShelfActions, confirm_delete, joined_page, saga_list_page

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
        self.rejoining = False
        self.view_updated.connect(self._on_view)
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
                lambda s: s.view_updated.emit(v, r)
            ),
            on_ended=lambda m: self._deliver(lambda s: s.seat_ended.emit(m)),
            on_signed_out=lambda m: self._deliver(lambda s: s.signed_out.emit(m)),
            on_error=lambda e: self._deliver(lambda s: s.failed.emit(e)),
        )


def shelf_page(window: MainWindow, folder: Path) -> QScrollArea:
    """Draw the Sagas shelf with local and Hosted elsewhere cards."""
    actions = HostedShelfActions(
        join_saga=lambda: join_saga(window),
        rejoin=lambda saga: rejoin_saga(window, saga),
        change_passcode=lambda saga: change_passcode(window, saga),
        leave_saga=lambda saga: leave_saga(window, saga),
    )
    sagas = listed_sagas(folder)
    for saga in sagas:
        if saga.put_back:
            # Once the page is on show.
            told = partial(window.tell, "Saga Not Deleted", unfinished_delete(saga))
            QTimer.singleShot(0, window, told)
    return saga_list_page(
        sagas,
        folder,
        window.palette_,
        window.open_saga,
        window.new_saga,
        window.choose_file,
        lambda saga: confirm_delete(window, saga),
        listed_joined_sagas(),
        actions,
    )


def open_session(
    window: MainWindow,
    session: JoinedSession,
    relay: _SessionRelay | None = None,
    *,
    show: bool = True,
) -> None:
    close_session(window)
    window.joined = session
    if show:
        window.in_joined = True
        window.redraw()
    if relay is not None:
        relay.bind(session)


def close_session(window: MainWindow) -> None:
    window.in_joined = False
    if window.joined is not None:
        session, window.joined = window.joined, None
        session.close()
        session.deleteLater()


def build_page(window: MainWindow) -> tuple[str, QScrollArea]:
    """Draw the active joined session's saga page and update the headpiece."""
    session = window.joined
    assert session is not None
    view = session.view
    window.headpiece.date = view.info.season, view.info.year
    window.headpiece.medallions = view.info.medallions
    page = joined_page(view.info, view.covenants, view.characters, window.palette_)
    return view.info.name, page


def _refresh_if_showing(window: MainWindow, session: JoinedSession) -> None:
    if window.joined is session and window.in_joined:
        window.redraw(keep_place=True)


def _detach_if_current(window: MainWindow, session: JoinedSession) -> tuple[bool, bool]:
    """Close `session` if still current; return `(was_current, was_showing)`."""
    if window.joined is not session or session.rejoining:
        return False, False
    was_showing = window.in_joined
    close_session(window)
    if was_showing:
        window.redraw()
    return True, was_showing


def _handle_ended(window: MainWindow, session: JoinedSession) -> None:
    current, _ = _detach_if_current(window, session)
    if current:
        forget_ended_seat(window, session.saga)


def _handle_signed_out(window: MainWindow, session: JoinedSession) -> None:
    current, was_showing = _detach_if_current(window, session)
    if current:
        rejoin_saga(
            window,
            session.saga,
            note="Your passcode changed on the host. Sign in with the new one.",
            show=was_showing,
        )


def _handle_failed(
    window: MainWindow, session: JoinedSession, error: SeatClientError
) -> None:
    current, _ = _detach_if_current(window, session)
    if not current:
        return
    # start-up: load join wording helper only on Remote seat refusal.
    from .join_dialogs import sign_in_problem

    window.tell("Connection Ended", sign_in_problem(error))


def _is_current(window: MainWindow, saga: JoinedSaga) -> bool:
    current = window.joined
    return (
        current is not None
        and current.saga.pin == saga.pin
        and current.saga.saga_id == saga.saga_id
    )


def _require_saved_seat(window: MainWindow, saga: JoinedSaga) -> bool:
    """Return True if a credential exists, otherwise notify or offer Forget It."""
    # start-up: load keychain error type only on Remote seat use.
    from ..remote.identity import NoKeychainError

    try:
        present = window.remote.device_vault().has_any(saga.pin, saga.saga_id)
    except NoKeychainError as exc:
        window.tell("Keychain Unavailable", str(exc))
        return False
    if not present:
        forget_ended_seat(window, saga)
        return False
    return True


def _forget_card_and_credential(window: MainWindow, saga: JoinedSaga) -> bool:
    # start-up: load keychain error type only when forgetting a seat.
    from ..remote.identity import NoKeychainError

    vault = window.remote.device_vault()
    try:
        vault.ensure_available()
    except NoKeychainError as exc:
        window.tell("Keychain Unavailable", str(exc))
        return False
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
        vault.forget(saga.pin, saga.saga_id)
    except NoKeychainError as exc:
        with contextlib.suppress(OSError):
            remember_joined_saga(saga)
        window.tell("Keychain Unavailable", str(exc))
        return False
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
    if window.ask(dialog) != QDialog.DialogCode.Accepted:
        return
    client, signed_in = dialog.client, dialog.signed_in
    if (
        client is None
        or signed_in is None
        or client.saga_id is None
        or client.pin is None
        or client.address is None
    ):
        return
    saga = JoinedSaga(
        client.saga_id, signed_in.view.info.name, client.address, client.pin
    )
    open_session(window, JoinedSession(saga, client, signed_in, window), relay)
    if dialog.settings_warning is not None:
        window.tell("Settings Not Saved", dialog.settings_warning)


def rejoin_saga(
    window: MainWindow,
    saga: JoinedSaga,
    *,
    note: str | None = None,
    show: bool = True,
) -> None:
    """Open a Hosted elsewhere saga: reuse the active signed-in session, or
    prompt for the passcode (which also allows pasting a changed host address)."""
    # start-up: load Remote seat join UI and client only when requested.
    from .join_dialogs import PasscodeWindow, make_address_prompter

    if (
        _is_current(window, saga)
        and window.joined is not None
        and window.joined.client.signed_in
    ):
        if show:
            window.in_joined = True
            window.redraw()
        return
    if not _require_saved_seat(window, saga):
        return

    relay = _SessionRelay()
    client = window.remote.open_client(relay.callbacks())
    dialog = PasscodeWindow(
        saga,
        client,
        window.palette_,
        window,
        ask_new_address=make_address_prompter(
            saga.display_name, window.palette_, window.ask, window
        ),
        note=note,
    )
    paused = window.joined if _is_current(window, saga) else None
    if paused is not None:
        paused.rejoining = True
    try:
        code = window.ask(dialog)
    finally:
        if paused is not None:
            paused.rejoining = False
    if code == QDialog.DialogCode.Accepted and dialog.signed_in is not None:
        updated = JoinedSaga(
            saga.saga_id,
            dialog.signed_in.view.info.name,
            client.address or dialog.address,
            saga.pin,
        )
        save_failed = False
        try:
            remember_joined_saga(updated)
        except OSError:
            save_failed = True
        open_session(
            window,
            JoinedSession(updated, client, dialog.signed_in, window),
            relay,
            show=show,
        )
        if save_failed:
            window.tell(
                "Settings Not Saved",
                "Signed in, but Armarius couldn't update your Sagas list. "
                "Check that your settings file isn't locked.",
            )
        return
    client.close()
    if (paused is not None and not paused.client.has_derived_key) or (
        dialog.seat_ended and _is_current(window, saga)
    ):
        close_session(window)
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
        _is_current(window, saga) and current is not None and current.client.signed_in
    )
    if not live and not _require_saved_seat(window, saga):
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
        elif dialog.seat_ended and not live:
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
    if _is_current(window, saga):
        close_session(window)
    window.redraw()


def forget_ended_seat(window: MainWindow, saga: JoinedSaga) -> None:
    """Explain that `saga`'s seat has ended and offer Forget It."""
    # start-up: keep dialog imports off the local start path.
    from .join_dialogs import SeatEndedWindow

    prompt = SeatEndedWindow(saga.display_name, window.palette_, window)
    if (
        window.ask(prompt) == QDialog.DialogCode.Accepted
        and _forget_card_and_credential(window, saga)
        and window.saga is None
    ):
        window.redraw()
