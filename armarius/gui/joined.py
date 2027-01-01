"""The desktop window's side of joined Remote-seat sagas: Join a Saga,
rejoining, changing passcode, leaving, and Forget It.

Remote seat transport and keychain modules are imported lazily on first use
so starting Armarius for local play does not load them.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtWidgets import QDialog, QScrollArea

from ..settings import (
    JoinedSaga,
    forget_joined_saga,
    listed_joined_sagas,
    remember_joined_saga,
)
from . import saga_pages

if TYPE_CHECKING:
    from ..remote.client import ClientCallbacks, DeviceVault, SeatClient
    from .joined_session import JoinedSession, SessionRelay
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


def shelf_page(window: MainWindow, folder: Path) -> QScrollArea:
    """Draw the Sagas shelf with local and Hosted elsewhere cards."""
    actions = saga_pages.HostedShelfActions(
        join_saga=lambda: join_saga(window),
        rejoin=lambda saga: rejoin_saga(window, saga),
        change_passcode=lambda saga: change_passcode(window, saga),
        leave_saga=lambda saga: leave_saga(window, saga),
    )
    return saga_pages.saga_list_page(
        saga_pages.sagas_on_shelf(window, folder),
        folder,
        window.palette_,
        window.open_saga,
        window.new_saga,
        window.choose_file,
        lambda saga: saga_pages.confirm_delete(window, saga),
        listed_joined_sagas(),
        actions,
    )


def open_session(
    window: MainWindow,
    session: JoinedSession,
    relay: SessionRelay | None = None,
    *,
    show: bool = True,
) -> None:
    close_session(window)
    window.close_saga()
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
    from .joined_session import JoinedSession, SessionRelay

    relay = SessionRelay()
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
    from .joined_session import JoinedSession, SessionRelay

    if (
        _is_current(window, saga)
        and window.joined is not None
        and window.joined.client.signed_in
    ):
        if show:
            window.in_joined = True
            window.redraw()
            window.joined.source.recover()
        return
    if not _require_saved_seat(window, saga):
        return

    relay = SessionRelay()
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
    if paused is not None and paused.ended is not None and not dialog.seat_ended:
        paused.ended()
        return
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
    if live and current is not None:
        current.over.connect(dialog.reject)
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
