"""Desktop GUI click tests for Join a Saga, Hosted elsewhere cards,
rejoining, forgotten passcode, Change Passcode, Leave Saga, Seat Ended, and
changed host address."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path

import pytest
from gui_kit import (
    app_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    saga,
    sagas_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    window_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    words,
)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QPushButton
from seat_kit import PASSCODE, LoopPipe, new_identity, only_request

from armarius.commands import Applied, Create, Desk, SingleWriter
from armarius.gui import joined as gui_joined
from armarius.gui.cards import ClickableCard
from armarius.gui.join import JoinWindow
from armarius.gui.join_dialogs import (
    ChangedAddressWindow,
    ChangePasscodeWindow,
    ConfirmLeaveWindow,
    PasscodeWindow,
    SeatEndedWindow,
    sign_in_problem,
)
from armarius.gui.notice import Notice
from armarius.gui.window import MainWindow
from armarius.paths import settings_file
from armarius.records import Character, Covenant, SagaInfo
from armarius.remote import identity as ident
from armarius.remote.client import (
    DeviceVault,
    LockedOutError,
    SeatClient,
    StillWaitingError,
    VersionMismatchError,
)
from armarius.remote.host import RemoteHost
from armarius.remote.identity import MemoryStore, NoKeychainError
from armarius.remote.limits import Limits
from armarius.remote.secure import ChannelClosed, SecureChannel, Wire, server_context
from armarius.settings import JoinedSaga, listed_joined_sagas, remember_joined_saga
from armarius.store import SagaStore


def _opener_for(
    lookup: Callable[[str], RemoteHost | None],
) -> Callable[[str], Awaitable[Wire]]:
    async def open_wire(url: str) -> Wire:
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


def _button(root: QDialog | MainWindow, label: str) -> QPushButton:
    QApplication.processEvents()
    found = [
        btn
        for btn in root.findChildren(QPushButton)
        if btn.text().strip() == label and btn.isVisible()
    ]
    assert found, f"No visible button named {label!r}"
    return found[0]


def _wait_until(check: Callable[[], bool], timeout_ms: int = 3000) -> bool:
    for _ in range(timeout_ms // 20):
        QApplication.processEvents()
        if check():
            return True
        QTest.qWait(20)
    return check()


@pytest.fixture
def identity() -> ident.HostIdentity:
    return new_identity()


@pytest.fixture
def hosted(
    tmp_path: Path, identity: ident.HostIdentity
) -> Iterator[tuple[RemoteHost, SingleWriter, Path, ident.HostIdentity]]:
    from conftest import writer_on

    saga_path = saga(tmp_path)
    with writer_on(saga_path) as writer:
        remote = RemoteHost(
            writer=writer,
            saga_path=saga_path,
            identity=identity,
            limits=Limits(max_strikes=12, max_per_address=12),
        )
        remote.add_player("ana", "player", PASSCODE)
        try:
            yield remote, writer, saga_path, identity
        finally:
            remote.stop()


def _wire_window(
    window: MainWindow,
    vault: DeviceVault,
    lookup: Callable[[str], RemoteHost | None],
    *,
    clipboard: Callable[[], str] | None = None,
) -> None:
    window.remote.vault = vault
    window.remote.read_clipboard = clipboard if clipboard is not None else (lambda: "")
    window.remote.make_client = lambda cb: SeatClient(
        vault=vault,
        opener=_opener_for(lookup),
        callbacks=cb,
        backoff_base=0.02,
        backoff_max=0.05,
    )


def test_join_window_reads_clipboard_once_and_discards_non_invites(
    window: MainWindow,
    hosted: tuple[RemoteHost, SingleWriter, Path, ident.HostIdentity],
) -> None:
    remote, _, _, _ = hosted
    invite = remote.issue_invite("ana", "https://saga.example.org")

    # Private non-Invite clipboard text is read once and discarded without filling.
    reads: list[int] = []

    def read_private() -> str:
        reads.append(1)
        return "my-bank-password-do-not-leak"

    dialog = JoinWindow(window.palette_, window, read_clipboard=read_private)
    assert len(reads) == 1
    assert dialog.invite.toPlainText() == ""
    assert not dialog.clipboard_note.isVisible()
    assert "my-bank-password" not in " ".join(words(dialog))
    dialog.reject()

    # Valid v6 Invite on clipboard is read once and auto-filled with note.
    reads.clear()

    def read_invite() -> str:
        reads.append(1)
        return invite

    dialog2 = JoinWindow(window.palette_, window, read_clipboard=read_invite)
    assert len(reads) == 1
    assert dialog2.invite.toPlainText() == invite
    assert dialog2.clipboard_note.text() == "Filled in from your clipboard."
    dialog2.reject()


@pytest.mark.shows("page/shelf | Join a Saga")
@pytest.mark.shows("page/shelf | Join: They match, They don't match")
@pytest.mark.shows("page/shelf | Hosted elsewhere cards")
def test_join_a_saga_full_click_flow_and_hosted_card(
    window: MainWindow,
    hosted: tuple[RemoteHost, SingleWriter, Path, ident.HostIdentity],
) -> None:
    remote, writer, _, _identity = hosted
    invite = remote.issue_invite("ana", "https://saga.example.org")
    vault = DeviceVault(MemoryStore())
    _wire_window(window, vault, lambda _u: remote, clipboard=lambda: invite)
    window.redraw()

    def drive_join(dialog: QDialog) -> int:
        assert isinstance(dialog, JoinWindow)
        dialog.show()
        # Clipboard filled the Invite on page 0 -> Continue to combined page 1.
        assert dialog.invite.toPlainText() == invite
        QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
        assert dialog.steps.currentIndex() == 1
        assert len(dialog.words.text().replace("·", " ").split()) == 6

        # "They don't match" sends nothing and returns to page 0 with warning.
        QTest.mouseClick(dialog.mismatch, Qt.MouseButton.LeftButton)
        assert dialog.steps.currentIndex() == 0
        assert remote.registry.join_requests() == ()
        assert "Nothing was sent" in dialog.error.text()

        # Continue again, edit computer name, click "They match, ask for a seat".
        QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
        dialog.device.setText("Marcus-Laptop")
        QTest.mouseClick(dialog.match, Qt.MouseButton.LeftButton)
        assert dialog.steps.currentIndex() == 2
        assert len(dialog.device_words.text().split("·")) == 3

        # Storyguide approves -> poll advances automatically to passcode page 3.
        remote.approve_computer(only_request(remote).computer_id)
        dialog.timer.setInterval(20)
        assert _wait_until(lambda: dialog.steps.currentIndex() == 3)

        dialog.passcode.setText(PASSCODE)
        QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
        return dialog.result()

    window.ask = drive_join
    QTest.mouseClick(_button(window, "Join a Saga"), Qt.MouseButton.LeftButton)

    assert window.crumb_names() == ["Sagas", "Durenmar"]
    assert window.joined is not None and window.joined.client.signed_in
    assert len(listed_joined_sagas()) == 1

    # Host change updates the open joined saga page live on Qt's thread.
    res = writer.submit(
        Create(
            actor=Desk(),
            record=Covenant(id="", name="Fengheld", known=True),
            words="Founded Fengheld.",
        )
    ).result(timeout=5)
    assert isinstance(res, Applied)
    assert _wait_until(lambda: "Fengheld" in words(window.page()))

    # Back to Sagas page -> Hosted elsewhere card is shown beside local sagas.
    window.back()
    assert window.crumb_names() == ["Sagas"]
    shown = words(window.page())
    assert "Durenmar" in shown
    assert "Hosted elsewhere · join with your passcode" in shown


@pytest.mark.shows("page/shelf | Join: I've forgotten my passcode")
def test_rejoin_and_forgotten_passcode_and_changed_address(
    window: MainWindow,
    hosted: tuple[RemoteHost, SingleWriter, Path, ident.HostIdentity],
) -> None:
    remote, _, _, identity = hosted
    vault = DeviceVault(MemoryStore())
    # Pre-enroll Ana's computer via SeatClient.
    with SeatClient(vault=vault, opener=_opener_for(lambda _u: remote)) as setup_client:
        polled = setup_client.redeem(
            remote.issue_invite("ana", "https://old.example.org"), "Study"
        )
        remote.approve_computer(only_request(remote).computer_id)
        setup_client.poll_join_status(
            "https://old.example.org", identity.pin, polled.saga_id
        )
    remember_joined_saga(
        JoinedSaga(polled.saga_id, "Durenmar", "https://old.example.org", identity.pin)
    )

    # Host only answers at the new address, not the old one.
    def lookup(url: str) -> RemoteHost | None:
        return remote if "new.example.org" in url else None

    _wire_window(window, vault, lookup)
    window.redraw()

    saw_changed_address: list[bool] = []

    def drive_dialogs(dialog: QDialog) -> int:
        dialog.show()
        if isinstance(dialog, PasscodeWindow):
            # First try Sign In on unreachable old address -> triggers ChangedAddressWindow.
            dialog.passcode.setText(PASSCODE)
            QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
            return dialog.result()
        if isinstance(dialog, ChangedAddressWindow):
            saw_changed_address.append(True)
            assert dialog.address_edit.text() == "https://old.example.org"
            dialog.address_edit.setText("https://new.example.org")
            QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
            return dialog.result()
        return QDialog.DialogCode.Rejected

    window.ask = drive_dialogs
    cards = window.page().findChildren(ClickableCard)
    assert [c.accessibleName() for c in cards] == ["Durenmar"]
    QTest.mouseClick(cards[0], Qt.MouseButton.LeftButton)

    assert saw_changed_address == [True]
    assert window.crumb_names() == ["Sagas", "Durenmar"]
    assert listed_joined_sagas()[0].address == "https://new.example.org"

    # Close session, open PasscodeWindow again and test "I've forgotten my passcode".
    window.close()
    window.show()
    window.redraw()
    forgot_note: list[str] = []

    def drive_forgot(dialog: QDialog) -> int:
        assert isinstance(dialog, PasscodeWindow)
        dialog.show()
        QTest.mouseClick(dialog.forgot, Qt.MouseButton.LeftButton)
        assert not dialog.forgot.isVisible()
        forgot_note.append(dialog.asked.text())
        assert remote.registry.pending_resets() == ("ana",)
        # Storyguide sets new passcode, player types it and signs in.
        new_pass = "flambeau-lights-the-beacon"
        remote.set_passcode("ana", new_pass)
        dialog.passcode.setText(new_pass)
        QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
        return dialog.result()

    window.ask = drive_forgot
    QTest.mouseClick(
        window.page().findChildren(ClickableCard)[0], Qt.MouseButton.LeftButton
    )
    assert forgot_note and "storyguide has been asked" in forgot_note[0]
    assert window.crumb_names() == ["Sagas", "Durenmar"]


@pytest.mark.shows("page/shelf | Change Passcode (hosted saga card)")
@pytest.mark.shows("page/shelf | Leave Saga (hosted saga card)")
def test_change_passcode_and_leave_saga_from_hosted_card(
    window: MainWindow,
    hosted: tuple[RemoteHost, SingleWriter, Path, ident.HostIdentity],
) -> None:
    remote, _, _, identity = hosted
    vault = DeviceVault(MemoryStore())
    saga_id = _enroll_for_gui(remote, identity, vault)
    remember_joined_saga(
        JoinedSaga(saga_id, "Durenmar", "https://saga.example.org", identity.pin)
    )
    _wire_window(window, vault, lambda _u: remote)
    window.redraw()

    notices: list[str] = []
    new_pass = "guernicus-holds-the-code"

    def drive_change(dialog: QDialog) -> int:
        dialog.show()
        if isinstance(dialog, ChangePasscodeWindow):
            # Local validation: mismatch refused before sending.
            dialog.current.setText(PASSCODE)
            dialog.new.setText(new_pass)
            dialog.again.setText("different-passcode-here")
            QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
            assert dialog.error.isVisible()
            assert "differ" in dialog.error.text()
            # Matching new passcode succeeds.
            dialog.again.setText(new_pass)
            QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
            return dialog.result()
        if isinstance(dialog, Notice):
            notices.append(" ".join(words(dialog)))
            return QDialog.DialogCode.Accepted
        return QDialog.DialogCode.Rejected

    window.ask = drive_change
    QTest.mouseClick(_button(window, "Change Passcode"), Qt.MouseButton.LeftButton)
    assert notices and "passcode is changed" in notices[0]

    # Verify new passcode works on sign-in, then click Leave Saga.
    with SeatClient(vault=vault, opener=_opener_for(lambda _u: remote)) as verify:
        assert (
            verify.sign_in(
                "https://saga.example.org", identity.pin, saga_id, new_pass
            ).seat_id
            == "ana"
        )

    def drive_leave(dialog: QDialog) -> int:
        assert isinstance(dialog, ConfirmLeaveWindow)
        dialog.show()
        QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
        return dialog.result()

    window.ask = drive_leave
    QTest.mouseClick(_button(window, "Leave Saga"), Qt.MouseButton.LeftButton)
    assert listed_joined_sagas() == []
    assert not vault.has_any(identity.pin, saga_id)


def _assert_single_forget_it_when_revoked_during_rejoin(
    window: MainWindow,
    remote: RemoteHost,
    identity: ident.HostIdentity,
    sign_in_drive: Callable[[QDialog], int],
) -> None:
    vault2 = DeviceVault(MemoryStore())
    sid2 = _enroll_for_gui(remote, identity, vault2)
    remember_joined_saga(
        JoinedSaga(sid2, "Durenmar", "https://saga.example.org", identity.pin)
    )
    live_host: list[RemoteHost | None] = [remote]
    _wire_window(window, vault2, lambda _u: live_host[0])
    window.redraw()
    window.ask = sign_in_drive
    QTest.mouseClick(
        window.page().findChildren(ClickableCard)[0], Qt.MouseButton.LeftButton
    )
    assert window.joined is not None
    live_host[0] = None
    window.back()
    client = window.joined.client
    remote.revoke_seat("ana")
    # No Qt events while waiting: one tells the window, which lets the seat go.
    for _ in range(300):
        if not client.signed_in:
            break
        time.sleep(0.01)
    assert not client.signed_in
    ended_prompts = 0

    def drive_overlap(dialog: QDialog) -> int:
        nonlocal ended_prompts
        dialog.show()
        if isinstance(dialog, PasscodeWindow):
            live_host[0] = remote
            QTest.qWait(80)
            dialog.passcode.setText(PASSCODE)
            QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
            return dialog.result()
        if isinstance(dialog, SeatEndedWindow):
            ended_prompts += 1
            QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
            return dialog.result()
        return QDialog.DialogCode.Rejected

    window.ask = drive_overlap
    QTest.mouseClick(
        window.page().findChildren(ClickableCard)[0], Qt.MouseButton.LeftButton
    )
    QTest.qWait(80)
    assert ended_prompts == 1


def test_revoked_seat_shows_seat_ended_and_forget_it(
    window: MainWindow,
    hosted: tuple[RemoteHost, SingleWriter, Path, ident.HostIdentity],
) -> None:
    remote, _, _, identity = hosted
    vault = DeviceVault(MemoryStore())
    saga_id = _enroll_for_gui(remote, identity, vault)
    remember_joined_saga(
        JoinedSaga(saga_id, "Durenmar", "https://saga.example.org", identity.pin)
    )
    _wire_window(window, vault, lambda _u: remote)
    window.redraw()

    def sign_in_drive(dialog: QDialog) -> int:
        assert isinstance(dialog, PasscodeWindow)
        dialog.show()
        dialog.passcode.setText(PASSCODE)
        QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
        return dialog.result()

    window.ask = sign_in_drive
    QTest.mouseClick(
        window.page().findChildren(ClickableCard)[0], Qt.MouseButton.LeftButton
    )
    assert window.crumb_names() == ["Sagas", "Durenmar"]

    saw_ended: list[bool] = []

    def forget_drive(dialog: QDialog) -> int:
        assert isinstance(dialog, SeatEndedWindow)
        dialog.show()
        saw_ended.append(True)
        QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
        return dialog.result()

    window.ask = forget_drive
    remote.revoke_seat("ana")
    assert _wait_until(lambda: bool(saw_ended))
    assert window.crumb_names() == ["Sagas"]
    assert window.joined is None
    assert listed_joined_sagas() == []
    assert not vault.has_any(identity.pin, saga_id)
    _assert_single_forget_it_when_revoked_during_rejoin(
        window, remote, identity, sign_in_drive
    )


def test_signed_out_on_passcode_change_and_refusal_messages(
    window: MainWindow,
    hosted: tuple[RemoteHost, SingleWriter, Path, ident.HostIdentity],
) -> None:
    assert "older than the host's" in sign_in_problem(
        VersionMismatchError("old", "seat")
    )
    assert "storyguide's Armarius is older" in sign_in_problem(
        VersionMismatchError("old", "host")
    )
    assert "passcode isn't right" in sign_in_problem(
        LockedOutError("Wrong passcode; wait 2 seconds.", 2)
    )
    assert "Too many wrong passcodes" in sign_in_problem(
        LockedOutError("Too many wrong passcodes; wait 8 seconds.", 8)
    )
    assert "amber · bishop · candle" in sign_in_problem(
        StillWaitingError(("amber", "bishop", "candle"))
    )

    remote, _, _, identity = hosted
    vault = DeviceVault(MemoryStore())
    with SeatClient(vault=vault, opener=_opener_for(lambda _u: remote)) as setup:
        polled = setup.redeem(
            remote.issue_invite("ana", "https://saga.example.org"), "Study"
        )
        remote.approve_computer(only_request(remote).computer_id)
        setup.poll_join_status("https://saga.example.org", identity.pin, polled.saga_id)
    remember_joined_saga(
        JoinedSaga(polled.saga_id, "Durenmar", "https://saga.example.org", identity.pin)
    )
    _wire_window(window, vault, lambda _u: remote)
    window.redraw()
    QApplication.processEvents()

    def sign_in_drive(dialog: QDialog) -> int:
        assert isinstance(dialog, PasscodeWindow)
        dialog.show()
        dialog.passcode.setText(PASSCODE)
        QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
        return dialog.result()

    window.ask = sign_in_drive
    QTest.mouseClick(
        window.page().findChildren(ClickableCard)[0], Qt.MouseButton.LeftButton
    )
    assert window.crumb_names() == ["Sagas", "Durenmar"]

    # Passcode changed on host returns directly to PasscodeWindow with explanation.
    new_pass = "tytalus-tests-every-door"
    reprompt_notes: list[str] = []

    def reprompt_drive(dialog: QDialog) -> int:
        assert isinstance(dialog, PasscodeWindow)
        dialog.show()
        reprompt_notes.append(dialog.asked.text())
        dialog.passcode.setText(new_pass)
        QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
        return dialog.result()

    window.ask = reprompt_drive
    remote.set_passcode("ana", new_pass)
    assert _wait_until(lambda: bool(reprompt_notes))
    assert "passcode changed on the host" in reprompt_notes[0]
    assert window.crumb_names() == ["Sagas", "Durenmar"]
    assert window.joined is not None and window.joined.client.signed_in
    assert len(listed_joined_sagas()) == 1


def test_host_text_renders_as_plain_text_never_html(
    window: MainWindow,
    tmp_path: Path,
    identity: ident.HostIdentity,
) -> None:
    from conftest import writer_on

    html_saga = "<b>EVIL</b> Saga"
    html_cov = "<i>EVIL</i> Covenant"
    html_char = "<img src=x>EVIL Magus"
    saga_path = tmp_path / "evil.armarius"
    with (
        SagaStore.create(
            saga_path, SagaInfo(name=html_saga, year=1220, season="Spring")
        ) as store,
        store.write() as tx,
    ):
        tx.put(Covenant(id="cov-evil", name=html_cov, known=True))
        tx.put(Character(id="chr-evil", name=html_char, type="magus", known=True))
    with writer_on(saga_path) as writer:
        remote = RemoteHost(
            writer=writer,
            saga_path=saga_path,
            identity=identity,
            limits=Limits(max_strikes=12, max_per_address=12),
        )
        try:
            remote.add_player("ana", "player", PASSCODE)
            vault = DeviceVault(MemoryStore())
            with SeatClient(vault=vault, opener=_opener_for(lambda _u: remote)) as s:
                polled = s.redeem(
                    remote.issue_invite("ana", "https://saga.example.org"), "Study"
                )
                remote.approve_computer(only_request(remote).computer_id)
                s.poll_join_status(
                    "https://saga.example.org", identity.pin, polled.saga_id
                )
            remember_joined_saga(
                JoinedSaga(
                    polled.saga_id, html_saga, "https://saga.example.org", identity.pin
                )
            )
            _wire_window(window, vault, lambda _u: remote)
            window.redraw()

            def _sign_in(dialog: QDialog) -> int:
                assert isinstance(dialog, PasscodeWindow)
                dialog.show()
                dialog.passcode.setText(PASSCODE)
                QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
                return dialog.result()

            window.ask = _sign_in
            QTest.mouseClick(
                window.page().findChildren(ClickableCard)[0], Qt.MouseButton.LeftButton
            )
            labels = window.page().findChildren(QLabel)
            cov_labels = [lbl for lbl in labels if html_cov in lbl.text()]
            char_labels = [lbl for lbl in labels if html_char in lbl.text()]
            assert cov_labels and char_labels
            assert all(
                lbl.textFormat() == Qt.TextFormat.PlainText
                for lbl in (*cov_labels, *char_labels)
            )
            # Heading uses DropCapName, which HTML-escapes its text and paints literally.
            escaped_saga = [
                lbl for lbl in labels if "b&gt;EVIL&lt;/b&gt;" in lbl.text()
            ]
            assert escaped_saga and all(
                "<b>EVIL</b>" not in lbl.text() for lbl in escaped_saga
            )
            # Dialogs hosting the saga name also render it strictly as PlainText.
            ended_dlg = SeatEndedWindow(html_saga, window.palette_, window)
            dlg_evil = [
                lbl for lbl in ended_dlg.findChildren(QLabel) if html_saga in lbl.text()
            ]
            assert dlg_evil and all(
                lbl.textFormat() == Qt.TextFormat.PlainText for lbl in dlg_evil
            )
            ended_dlg.reject()
        finally:
            remote.stop()


class _NoKeychainStore:
    def get(self, name: str) -> str | None:
        _ = name
        raise NoKeychainError("No keychain.")

    def set(self, name: str, value: str) -> None:
        _ = (name, value)
        raise NoKeychainError("No keychain.")

    def delete(self, name: str) -> None:
        _ = name
        raise NoKeychainError("No keychain.")


def _enroll_for_gui(
    remote: RemoteHost, identity: ident.HostIdentity, vault: DeviceVault
) -> str:
    with SeatClient(vault=vault, opener=_opener_for(lambda _u: remote)) as setup:
        polled = setup.redeem(
            remote.issue_invite("ana", "https://saga.example.org"), "Study"
        )
        remote.approve_computer(only_request(remote).computer_id)
        setup.poll_join_status("https://saga.example.org", identity.pin, polled.saga_id)
        return polled.saga_id


def _drop_first_redeem_opener(
    remote: RemoteHost, identity: ident.HostIdentity
) -> Callable[[str], Awaitable[Wire]]:
    """Forward the first redeem into `remote` then drop the reply before it
    reaches the client, simulating a post-commit network drop."""
    dropped_once = [False]
    real_opener = _opener_for(lambda _u: remote)

    async def _open(url: str) -> Wire:
        if dropped_once[0]:
            return await real_opener(url)
        dropped_once[0] = True
        ctx = server_context(identity)
        loop = asyncio.get_running_loop()
        to_client: asyncio.Queue[bytes | None] = asyncio.Queue()
        to_server: asyncio.Queue[bytes | None] = asyncio.Queue()
        client_wire = LoopPipe(to_server, loop, to_client)
        server_wire = LoopPipe(to_client, loop, to_server)

        async def _commit_and_drop() -> None:
            try:
                ch = await SecureChannel.accept(server_wire, ctx)
                raw = await ch.receive()
                host_wire = await real_opener(url)
                host_ch = await SecureChannel.connect(host_wire, identity.pin)
                await host_ch.send(raw)
                await host_ch.receive()
                await host_ch.close()
            except ChannelClosed, OSError:
                pass
            finally:
                server_wire.close_peer()

        loop.create_task(_commit_and_drop())
        return client_wire

    return _open


def _assert_cancel_wait_and_unsent_with_prior_pending(
    window: MainWindow,
    remote: RemoteHost,
) -> None:
    gui_joined.close_session(window)
    vault_wait = DeviceVault(MemoryStore())
    _wire_window(window, vault_wait, lambda _u: remote)
    wait_invite = remote.issue_invite("ana", "https://saga.example.org")
    saved_words: list[str] = []

    def drive_cancel_wait(dialog: QDialog) -> int:
        assert isinstance(dialog, JoinWindow)
        dialog.show()
        dialog.invite.setPlainText(wait_invite)
        QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
        dialog.device.setText("Waiting")
        QTest.mouseClick(dialog.match, Qt.MouseButton.LeftButton)
        saved_words.append(dialog.device_words.text())
        QTest.mouseClick(dialog.cancel, Qt.MouseButton.LeftButton)
        return dialog.result()

    window.ask = drive_cancel_wait
    QTest.mouseClick(_button(window, "Join a Saga"), Qt.MouseButton.LeftButton)
    seen_in_rejoin: list[str] = []

    def drive_reopen_waiting(dialog: QDialog) -> int:
        assert isinstance(dialog, PasscodeWindow)
        dialog.show()
        dialog.passcode.setText(PASSCODE)
        QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
        seen_in_rejoin.append(dialog.error.text())
        dialog.reject()
        return dialog.result()

    window.redraw()
    window.ask = drive_reopen_waiting
    QTest.mouseClick(
        window.page().findChildren(ClickableCard)[0], Qt.MouseButton.LeftButton
    )
    assert saved_words and saved_words[0] in seen_in_rejoin[0]

    # Unsent Invite while an earlier pending request exists stays on page 1.
    _wire_window(window, vault_wait, lambda _u: None)
    unsent_invite = remote.issue_invite("ana", "https://saga.example.org")
    stayed_on_step1 = [False]

    def drive_unsent_with_prior_pending(dialog: QDialog) -> int:
        assert isinstance(dialog, JoinWindow)
        dialog.show()
        dialog.invite.setPlainText(unsent_invite)
        QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
        dialog.device.setText("Offline")
        QTest.mouseClick(dialog.match, Qt.MouseButton.LeftButton)
        stayed_on_step1[0] = (
            dialog.steps.currentIndex() == 1 and dialog.error.isVisible()
        )
        dialog.reject()
        return dialog.result()

    window.ask = drive_unsent_with_prior_pending
    QTest.mouseClick(_button(window, "Join a Saga"), Qt.MouseButton.LeftButton)
    assert stayed_on_step1[0]


def _assert_rejected_second_and_cancel_wait(
    window: MainWindow,
    remote: RemoteHost,
    identity: ident.HostIdentity,
    vault: DeviceVault,
) -> None:
    _wire_window(window, vault, lambda _u: remote)
    second_invite = remote.issue_invite("ana", "https://saga.example.org")
    rejected_text: list[str] = []

    def drive_rejected_second(dialog: QDialog) -> int:
        assert isinstance(dialog, JoinWindow)
        dialog.show()
        dialog.invite.setPlainText(second_invite)
        QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
        dialog.device.setText("Second")
        QTest.mouseClick(dialog.match, Qt.MouseButton.LeftButton)
        remote.reject_computer(only_request(remote).computer_id)
        dialog.timer.setInterval(20)
        assert _wait_until(lambda: "turned this computer away" in dialog.waiting.text())
        rejected_text.append(dialog.waiting.text())
        dialog.reject()
        return dialog.result()

    window.back()
    window.ask = drive_rejected_second
    QTest.mouseClick(_button(window, "Join a Saga"), Qt.MouseButton.LeftButton)
    assert rejected_text and listed_joined_sagas()[0].name == "Durenmar"
    assert vault.has_active(identity.pin, listed_joined_sagas()[0].saga_id)
    _assert_cancel_wait_and_unsent_with_prior_pending(window, remote)


def test_waiting_cancellation_rejection_and_dropped_redeem_recovery(
    window: MainWindow,
    hosted: tuple[RemoteHost, SingleWriter, Path, ident.HostIdentity],
) -> None:
    remote, _, _, identity = hosted
    vault = DeviceVault(MemoryStore())
    window.remote.vault = vault
    window.remote.read_clipboard = lambda: ""
    window.remote.make_client = lambda cb: SeatClient(
        vault=vault, opener=_drop_first_redeem_opener(remote, identity), callbacks=cb
    )
    invite = remote.issue_invite("ana", "https://saga.example.org")

    def drive_drop_recovery(dialog: QDialog) -> int:
        assert isinstance(dialog, JoinWindow)
        dialog.show()
        dialog.invite.setPlainText(invite)
        QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
        dialog.device.setText("Dropped")
        dialog.timer.setInterval(20)
        QTest.mouseClick(dialog.match, Qt.MouseButton.LeftButton)
        assert dialog.steps.currentIndex() == 2
        assert _wait_until(lambda: len(dialog.device_words.text().split("·")) == 3)
        remote.approve_computer(only_request(remote).computer_id)
        assert _wait_until(lambda: dialog.steps.currentIndex() == 3)
        dialog.passcode.setText(PASSCODE)
        QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
        return dialog.result()

    window.ask = drive_drop_recovery
    window.redraw()
    QTest.mouseClick(_button(window, "Join a Saga"), Qt.MouseButton.LeftButton)
    assert window.crumb_names() == ["Sagas", "Durenmar"]
    assert listed_joined_sagas()[0].name == "Durenmar"

    _assert_rejected_second_and_cancel_wait(window, remote, identity, vault)


def _assert_locked_leave_and_broken_keychain(
    window: MainWindow,
    identity: ident.HostIdentity,
    saga_id: str,
    vault: DeviceVault,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    window.back()
    orig_read = Path.read_text

    def locked_read(self_path: Path, *args: object, **kwargs: object) -> str:
        if self_path == settings_file():
            raise PermissionError("Locked")
        return orig_read(self_path, *args, **kwargs)  # type: ignore[arg-type]

    notices: list[str] = []

    def confirm_leave(dialog: QDialog) -> int:
        dialog.show()
        if isinstance(dialog, ConfirmLeaveWindow):
            QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
            return dialog.result()
        if isinstance(dialog, Notice):
            notices.append(" ".join(words(dialog)))
            return QDialog.DialogCode.Accepted
        return QDialog.DialogCode.Rejected

    window.ask = confirm_leave
    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_text", locked_read)
        QTest.mouseClick(_button(window, "Leave Saga"), Qt.MouseButton.LeftButton)
    assert notices and "Settings Unavailable" in notices[0]
    assert vault.has_active(identity.pin, saga_id) and len(listed_joined_sagas()) == 1

    window.remote.vault = DeviceVault(_NoKeychainStore())
    gui_joined.close_session(window)
    notices.clear()
    window.ask = confirm_leave
    # Locked keychain on Leave Saga keeps card and reports error cleanly.
    QTest.mouseClick(_button(window, "Leave Saga"), Qt.MouseButton.LeftButton)
    assert notices and "Keychain Unavailable" in notices[0]
    assert len(listed_joined_sagas()) == 1
    notices.clear()
    QTest.mouseClick(
        window.page().findChildren(ClickableCard)[0], Qt.MouseButton.LeftButton
    )
    assert notices and "Keychain Unavailable" in notices[0]


def _assert_local_saga_keeps_hosted_session(
    window: MainWindow,
    tmp_path: Path,
    remote: RemoteHost,
    vault: DeviceVault,
) -> None:
    _wire_window(window, vault, lambda _u: remote)
    (local_dir := tmp_path / "local").mkdir()
    local_path = saga(local_dir, SagaInfo(name="Local", year=1220, season="Spring"))

    def sign_in_once(dialog: QDialog) -> int:
        assert isinstance(dialog, PasscodeWindow)
        dialog.show()
        dialog.passcode.setText(PASSCODE)
        QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
        return dialog.result()

    window.ask = sign_in_once
    QTest.mouseClick(
        window.page().findChildren(ClickableCard)[0], Qt.MouseButton.LeftButton
    )
    assert window.joined is not None and window.joined.client.signed_in
    window.open_saga(local_path)
    assert window.joined is not None and window.joined.client.signed_in
    bg_reprompt = [False]

    def bg_passcode(dialog: QDialog) -> int:
        assert isinstance(dialog, PasscodeWindow)
        bg_reprompt[0] = True
        dialog.show()
        dialog.passcode.setText("verditius-forges-the-ring")
        QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
        return dialog.result()

    window.ask = bg_passcode
    remote.set_passcode("ana", "verditius-forges-the-ring")
    assert _wait_until(lambda: bg_reprompt[0])
    assert window.crumb_names() == ["Sagas", "Local"]
    assert window.joined is not None and window.joined.client.signed_in
    window.back()
    prompted = [False]
    window.ask = lambda _d: prompted.append(True) or QDialog.DialogCode.Rejected
    QTest.mouseClick(
        window.page().findChildren(ClickableCard)[0], Qt.MouseButton.LeftButton
    )
    assert len(prompted) == 1 and window.crumb_names() == ["Sagas", "Durenmar"]


def test_edge_cases_in_join_and_shelf_dialogs(
    window: MainWindow,
    tmp_path: Path,
    hosted: tuple[RemoteHost, SingleWriter, Path, ident.HostIdentity],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    remote, writer, saga_path, identity = hosted
    other_host = RemoteHost(
        writer=writer,
        saga_path=saga_path,
        identity=new_identity(),
        limits=Limits(max_strikes=12, max_per_address=12),
    )
    try:
        vault = DeviceVault(MemoryStore())
        saga_id = _enroll_for_gui(remote, identity, vault)
        remember_joined_saga(
            JoinedSaga(saga_id, "Durenmar", "https://saga.example.org", identity.pin)
        )

        # Mistyped new address with wrong host key never marks seat ended on Sign In or Forgot.
        _wire_window(
            window, vault, lambda u: other_host if "wrong.example.org" in u else None
        )
        window.redraw()
        saw_ended = [False]

        def drive_mismatch(dialog: QDialog) -> int:
            dialog.show()
            if isinstance(dialog, PasscodeWindow):
                dialog.passcode.setText(PASSCODE)
                QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
                assert dialog.error.isVisible() and not dialog.seat_ended
                assert dialog.address == "https://saga.example.org"
                QTest.mouseClick(dialog.forgot, Qt.MouseButton.LeftButton)
                assert dialog.error.isVisible() and not dialog.seat_ended
                dialog.reject()
                return dialog.result()
            if isinstance(dialog, ChangedAddressWindow):
                dialog.address_edit.setText("https://wrong.example.org")
                QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
                return dialog.result()
            if isinstance(dialog, SeatEndedWindow):
                saw_ended[0] = True
            return QDialog.DialogCode.Rejected

        window.ask = drive_mismatch
        QTest.mouseClick(
            window.page().findChildren(ClickableCard)[0], Qt.MouseButton.LeftButton
        )
        assert not saw_ended[0] and vault.has_active(identity.pin, saga_id)
        _assert_local_saga_keeps_hosted_session(window, tmp_path, remote, vault)
        _assert_locked_leave_and_broken_keychain(
            window, identity, saga_id, vault, monkeypatch
        )
    finally:
        other_host.stop()
