"""A desktop window joined to a host in the same process, over a line that can
be cut or can lose an answer."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

from gui_kit import answers
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog
from seat_kit import PASSCODE, LoopPipe, only_request

from armarius.gui.cards import ClickableCard
from armarius.gui.join_dialogs import PasscodeWindow
from armarius.gui.window import MainWindow
from armarius.remote.client import DeviceVault, SeatClient
from armarius.remote.host import RemoteHost
from armarius.remote.identity import HostIdentity, MemoryStore
from armarius.remote.secure import ChannelClosed, Wire
from armarius.seats import Role
from armarius.settings import JoinedSaga, remember_joined_saga

ADDRESS = "https://saga.example.org"


def opener_for(
    lookup: Callable[[str], RemoteHost | None],
) -> Callable[[str], Awaitable[LoopPipe]]:
    async def open_wire(url: str) -> LoopPipe:
        host = lookup(url)
        if host is None:
            raise ConnectionRefusedError("Host unreachable.")
        client_loop = asyncio.get_running_loop()
        to_client: asyncio.Queue[bytes | None] = asyncio.Queue()
        host_inbox: asyncio.Queue[bytes | None] = asyncio.Queue()
        client_wire = LoopPipe(host_inbox, host.loop, to_client)
        host_wire = LoopPipe(to_client, client_loop, host_inbox)
        host.accept_wire(host_wire, peer="127.0.0.1")
        return client_wire

    return open_wire


def wire_window(
    window: MainWindow,
    vault: DeviceVault,
    opener: Callable[[str], Awaitable[Wire]],
    *,
    clipboard: Callable[[], str] | None = None,
) -> None:
    window.remote.vault = vault
    window.remote.read_clipboard = clipboard if clipboard is not None else (lambda: "")
    window.remote.make_client = lambda cb: SeatClient(
        vault=vault,
        opener=opener,
        callbacks=cb,
        backoff_base=0.02,
        backoff_max=0.05,
    )


def enroll(remote: RemoteHost, identity: HostIdentity, vault: DeviceVault) -> str:
    """Give Ana's computer its seat: the saga's id."""
    with SeatClient(vault=vault, opener=opener_for(lambda _: remote)) as setup:
        polled = setup.redeem(remote.issue_invite("ana", ADDRESS), "Study")
        remote.approve_computer(only_request(remote).computer_id)
        setup.poll_join_status(ADDRESS, identity.pin, polled.saga_id)
        return polled.saga_id


class Line:
    """The way to the host. While it is `down`, nothing opens."""

    def __init__(self, host: RemoteHost) -> None:
        self.down = False
        #: What was sent, counted so that a test can say nothing was.
        self.sent = 0
        self._losing = self._sent_what_is_lost = False
        self._once: Callable[[], bool] = lambda: True
        self._open = opener_for(lambda _: None if self.down else host)
        self._pipe: LoopPipe | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    async def open(self, url: str) -> Wire:
        self._pipe, self._loop = await self._open(url), asyncio.get_running_loop()
        return _Watched(self, self._pipe)

    def cut(self) -> None:
        assert self._pipe is not None and self._loop is not None
        self.down = True
        self._pipe.cut(self._loop)

    def lose_next_answer(self, once: Callable[[], bool] = lambda: True) -> None:
        """Go down at the first message the host sends after the next one it is
        sent, and not before `once` holds: that may be about something else."""
        self._losing, self._once = True, once

    def mend(self) -> None:
        self.down = False

    def on_sent(self) -> None:
        self.sent += 1
        if self._losing:
            self._sent_what_is_lost, self._losing = True, False

    def on_received(self) -> None:
        if self._sent_what_is_lost and self._once():
            self._sent_what_is_lost, self.down = False, True
            raise ChannelClosed("closed")


class _Watched:
    def __init__(self, line: Line, pipe: LoopPipe) -> None:
        self._line, self._pipe = line, pipe

    async def send(self, data: bytes) -> None:
        self._line.on_sent()
        await self._pipe.send(data)

    async def receive(self) -> bytes:
        data = await self._pipe.receive()
        self._line.on_received()
        return data


def sign_in(dialog: QDialog) -> None:
    assert isinstance(dialog, PasscodeWindow)
    dialog.passcode.setText(PASSCODE)
    QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)


def joined(
    window: MainWindow, host: RemoteHost, identity: HostIdentity, role: Role = "player"
) -> Line:
    """Have `window` show the saga `host` has open, from Ana's seat."""
    host.add_player("ana", role, PASSCODE)
    vault, line = DeviceVault(MemoryStore()), Line(host)
    saga_id = enroll(host, identity, vault)
    remember_joined_saga(JoinedSaga(saga_id, "Durenmar", ADDRESS, identity.pin))
    wire_window(window, vault, line.open)
    window.redraw()
    answers(window, sign_in)
    card = window.page().findChildren(ClickableCard)[0]
    QTest.mouseClick(card, Qt.MouseButton.LeftButton)
    return line
