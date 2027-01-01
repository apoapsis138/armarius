"""A joined saga while its seat is signed in: what the seat's client tells of
from its own thread, brought onto Qt's, and what each of those does to the
window. Loaded once a saga is joined."""

from __future__ import annotations

import threading
from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING, cast

from PySide6.QtCore import QObject, Signal, Slot

from ..remote.client import (
    ClientCallbacks,
    HostUnreachableError,
    RemoteView,
    SeatClient,
    SeatClientError,
    SignedIn,
)
from ..seats import Role
from ..settings import JoinedSaga
from . import joined
from .note import NoteStrip
from .season_turn import SeasonWatch
from .seat_source import SeatSource
from .waiting import later, when_free

if TYPE_CHECKING:
    from .window import MainWindow

LOST = "Connection lost; trying again…"
SENDING = "Sending the picture to the host…"


class JoinedSession(QObject):
    """Observer bridging a signed-in `SeatClient` thread onto Qt slots on
    the main window's thread (`AutoConnection` queues cross-thread signals)."""

    view_updated = Signal(object, str)
    connection_lost = Signal()
    reconnected = Signal(object, str)
    seat_ended = Signal(str)
    signed_out = Signal(str)
    failed = Signal(object)
    #: The host has ended this sign-in, told before anything is opened about it.
    over = Signal()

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
        #: What an end met while signing in again comes to, if that is cancelled.
        self.held_end: Callable[[], None] | None = None
        #: What its pages are read from and its changes sent to.
        self.source = SeatSource(self, window)
        self.seasons = SeasonWatch(self.view.info, self)
        self.seasons.turned.connect(window.changes.season_show.play)
        #: The host is out of reach, and is being tried again.
        self._lost = False
        self._sending = False
        self.note = NoteStrip(window.body)
        self.view_updated.connect(self._on_view)
        self.connection_lost.connect(self._on_lost)
        self.reconnected.connect(self._on_reconnected)
        self.seat_ended.connect(self._on_ended)
        self.signed_out.connect(self._on_signed_out)
        self.failed.connect(self._on_failed)

    @Slot(object, str)
    def _on_view(self, view: object, role: str) -> None:
        if isinstance(view, RemoteView):
            self.view, self.role = view, cast("Role", role)
            self.source.refresh()
            when_free(self._see_season)

    def _see_season(self) -> None:
        # Kept for later, it may come after the seat has been left.
        if self._window.joined is self:
            self.seasons.see(self.view.info)

    @Slot()
    def _on_lost(self) -> None:
        self._lost = True
        self.source.lose_forms()
        self.say_note()

    @Slot(object, str)
    def _on_reconnected(self, view: object, role: str) -> None:
        self._lost = False
        self.say_note()
        self._on_view(view, role)
        self.source.recover()

    @Slot(str)
    def _on_ended(self, _message: str) -> None:
        self.over.emit()
        when_free(self._end)

    @Slot(str)
    def _on_signed_out(self, _message: str) -> None:
        self.over.emit()
        when_free(self._sign_in_again)

    @Slot(object)
    def _on_failed(self, err: object) -> None:
        if isinstance(err, SeatClientError):
            self.over.emit()
            when_free(partial(self._fail, err))

    def say_sending(self, sending: bool) -> None:
        """Whether a picture is on its way to the host."""
        self._sending = sending
        self.say_note()

    def say_note(self) -> None:
        """Show over its page that the host is out of reach, or is being sent a
        picture, or that neither is so."""
        words = LOST if self._lost else SENDING if self._sending else ""
        self.note.say(words if self._window.in_joined else "", self._window.palette_)

    def not_drawn(self) -> None:
        """Go back to the Sagas list, as the host gave no page to show.
        Whatever ended the seat is told of by itself."""
        window, failed = self._window, self.source.failed
        window.close_saga()
        window.in_joined = False
        if isinstance(failed, HostUnreachableError):
            later(window, partial(_tell_ended, window, failed))

    def close(self) -> None:
        self.note.hide()
        self.note.deleteLater()
        self.source.close()
        self.client.close()

    def _detach_if_current(self) -> tuple[bool, bool]:
        """Close this if still current, with any step open over its page;
        return `(was_current, was_showing)`."""
        window = self._window
        if window.joined is not self:
            return False, False
        was_showing = window.in_joined
        joined.close_session(window)
        if was_showing:
            window.close_saga()
            window.steps.cancel()
            window.redraw()
        return True, was_showing

    def _end(self) -> None:
        if self.rejoining:
            self.held_end = self._end
            return
        current, _ = self._detach_if_current()
        if current:
            joined.forget_ended_seat(self._window, self.saga)

    def _sign_in_again(self) -> None:
        if self.rejoining:
            self.held_end = partial(joined.close_session, self._window)
            return
        current, was_showing = self._detach_if_current()
        if current:
            joined.rejoin_saga(
                self._window,
                self.saga,
                note="Your passcode changed on the host. Sign in with the new one.",
                show=was_showing,
            )

    def _fail(self, error: SeatClientError) -> None:
        if self.rejoining:
            self.held_end = partial(self._fail, error)
            return
        current, _ = self._detach_if_current()
        if current:
            _tell_ended(self._window, error)


def _tell_ended(window: MainWindow, error: SeatClientError) -> None:
    # start-up: load join wording helper only on Remote seat refusal.
    from .join_dialogs import sign_in_problem

    window.tell("Connection Ended", sign_in_problem(error))


class SessionRelay:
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
        return ClientCallbacks(
            on_view=lambda v, r: self._deliver(lambda s: s.view_updated.emit(v, r)),
            on_connection_lost=lambda: self._deliver(
                lambda s: s.connection_lost.emit()
            ),
            on_reconnected=lambda v, r: self._deliver(
                lambda s: s.reconnected.emit(v, r)
            ),
            on_ended=lambda m: self._deliver(lambda s: s.seat_ended.emit(m)),
            on_signed_out=lambda m: self._deliver(lambda s: s.signed_out.emit(m)),
            on_error=lambda e: self._deliver(lambda s: s.failed.emit(e)),
        )
