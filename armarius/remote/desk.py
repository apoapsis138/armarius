"""The storyguide's desk for a hosted saga: `host_desk.HostDesk` answered with
the in-process `RemoteHost` and the saga's saved seats.

Pattern: Facade. One `RemoteHost` makes every change, whether or not it is
listening for players, so each is checked, saved and logged the same way. What
is shown is read back from the saga through the single writer.
"""

from __future__ import annotations

import errno
import hashlib
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from pathlib import Path

from ..commands import NeedsConfirmation, Put, Refused, SingleWriter
from ..host_desk import (
    Computer,
    DeskRefusal,
    HostedPlayer,
    HostPlan,
    IssuedInvite,
    LogLine,
    Seats,
    Waiting,
    keep_plan,
    last_plan,
)
from ..paths import data_dir
from ..records import Role
from ..store import StoreError
from .audit_log import AuditLog
from .host import RemoteHost, ResetAsk
from .identity import (
    HostIdentity,
    KeychainStore,
    KeyStore,
    NoKeychainError,
    fresh,
    keep,
    load_or_create,
)
from .invites import pin_words, suggest_passcode
from .picture_up import FreshCopy
from .registry import INVITE_TTL_SECONDS, JOIN_TTL_SECONDS


def log_file(saga_id: str) -> Path:
    """Where a hosted saga's audit log is kept. A saga from elsewhere may have
    any id, so its file isn't named by it."""
    name = hashlib.sha256(saga_id.encode()).hexdigest()[:32]
    return data_dir() / "hosting" / f"{name}.jsonl"


@contextmanager
def _in_words() -> Generator[None]:
    """Say why a change wasn't made as a `DeskRefusal`."""
    try:
        yield
    except (StoreError, ValueError, NoKeychainError) as error:
        raise DeskRefusal(str(error)) from error
    except OSError as error:
        words = error.strerror or str(error) or "This computer took too long to answer."
        raise DeskRefusal(words) from error


def _ask(asked: Waiting) -> ResetAsk:
    return ResetAsk(asked.id, asked.asked)


class SeatsDesk:
    """Used from one thread, the desktop's. `close` it before the writer."""

    def __init__(
        self,
        writer: SingleWriter,
        saga_path: Path,
        saga_id: str,
        *,
        fresh_copy: FreshCopy,
        keys: KeyStore | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._fresh_copy = fresh_copy
        self._writer, self._saga_path, self._saga_id = writer, saga_path, saga_id
        self._keys = KeychainStore() if keys is None else keys
        self._clock = clock
        self._log = AuditLog(log_file(saga_id))
        self._identity: HostIdentity | None = None
        self._plan: HostPlan | None = None
        #: The host that makes the changes; None until there is one to make.
        self.host: RemoteHost | None = None
        #: Whether it has a key of its own only for now, for want of a keychain.
        self._keyless = False

    @property
    def hosting(self) -> bool:
        return self._plan is not None

    @property
    def plan(self) -> HostPlan:
        return self._plan or last_plan(self._saga_id)

    def close(self) -> None:
        self._plan = None
        if self.host is not None:
            host, self.host = self.host, None
            host.stop()

    # What is shown

    def key(self) -> tuple[tuple[str, ...], str]:
        with _in_words():
            pin = self._own_key().pin
        return tuple(pin_words(pin).split()), pin

    def seats(self) -> Seats:
        with _in_words():
            saved = self._writer.seats.load()
            try:
                pin = self._own_key().pin
            except NoKeychainError:
                pin = None
        now = self._clock()
        names = {each.id: each.name for each in saved.devices}
        joining = [
            Waiting(
                id=each.id,
                player_id=each.player_id,
                computer=each.name,
                words=each.words,
                asked=each.expires_at - JOIN_TTL_SECONDS,
            )
            for each in saved.join_requests
            if each.host_pin == pin
            and each.state == "waiting"
            and now < each.expires_at
        ]
        forgotten = [
            Waiting(
                id=each.computer_id,
                player_id=each.player_id,
                computer=names.get(each.computer_id, ""),
                asked=each.requested_at,
                for_passcode=True,
            )
            for each in saved.passcode_requests
            if each.host_pin == pin
        ]
        return Seats(
            players=tuple(
                HostedPlayer(
                    id=each.id,
                    name=each.name,
                    role=each.role,
                    has_passcode=each.passcode_digest is not None,
                )
                for each in saved.players
            ),
            waiting=(*joining, *forgotten),
            computers=tuple(
                Computer(
                    id=each.id,
                    player_id=each.player_id,
                    name=each.name,
                    words=each.words,
                    last_seen=each.last_seen,
                    # With no key to go by, any may yet sign in again.
                    revoked=each.revoked or pin not in (None, each.host_pin),
                )
                for each in saved.devices
            ),
        )

    def log(self) -> tuple[LogLine, ...]:
        with _in_words():
            return self._log.lines()

    # Hosting

    def start(self, plan: HostPlan) -> None:
        if plan.problem:
            raise DeskRefusal(plan.problem)
        with _in_words():
            self._own_key()
            keep_plan(self._saga_id, plan)
            self.close()
            host = self._host()
            try:
                host.start_websocket(port=plan.port, address_header=plan.address_header)
                self._plan = plan
            except OSError as error:
                if error.errno not in (errno.EADDRINUSE, errno.EACCES):
                    raise
                raise DeskRefusal(
                    f"Port {plan.port} is in use: another program (or a host left "
                    "running) has it. Choose another port."
                ) from error
            finally:
                if not self.hosting:
                    self.close()

    def stop(self) -> None:
        self.close()

    def rotate_key(self) -> None:
        with _in_words():
            self._own_key()
            new = fresh()

            def kept() -> None:
                keep(self._keys, self._key_name, new)
                self._identity = new

            self._host().rotate_host_key(new, kept)

    # Players and their computers

    def suggest_passcode(self) -> str:
        return suggest_passcode()

    def add_player(self, name: str, role: Role, passcode: str) -> str:
        with _in_words():
            return self._host().create_player(name, role, passcode).id

    def put(self, command: Put) -> None:
        result = self._writer.submit(command).result()
        if isinstance(result, (Refused, NeedsConfirmation)):
            raise DeskRefusal(result.words)

    def rename_player(self, player_id: str, name: str) -> None:
        with _in_words():
            self._host().rename_player(player_id, name)

    def set_role(self, player_id: str, role: Role) -> None:
        with _in_words():
            self._host().set_role(player_id, role)

    def set_passcode(
        self, player_id: str, passcode: str, asked: Waiting | None = None
    ) -> None:
        with _in_words():
            self._host().set_passcode(player_id, passcode, asked and _ask(asked))

    def remove_player(self, player_id: str) -> None:
        with _in_words():
            self._host().remove_player(player_id)

    def issue_invite(self, player_id: str) -> IssuedInvite:
        if self._plan is None:
            raise DeskRefusal(
                "An Invite needs hosting to be on, since it carries your address."
            )
        player = self.seats().player(player_id)
        with _in_words():
            line = self._host().issue_invite(player_id, self._plan.address)
        return IssuedInvite(
            player=player.name if player else "",
            line=line,
            host_words=self.key()[0],
            expires=self._clock() + INVITE_TTL_SECONDS,
        )

    def approve(self, computer_id: str) -> None:
        with _in_words():
            self._host().approve_computer(computer_id)

    def reject(self, computer_id: str) -> None:
        with _in_words():
            self._host().reject_computer(computer_id)

    def turn_down_passcode(self, asked: Waiting) -> None:
        with _in_words():
            self._host().reject_passcode_request(asked.player_id, _ask(asked))

    def revoke(self, computer_id: str) -> None:
        with _in_words():
            self._host().revoke_computer(computer_id)

    # The host

    @property
    def _key_name(self) -> str:
        return f"host-key:{self._saga_id}"

    def _own_key(self) -> HostIdentity:
        """The saga's host key, made on first use; NoKeychainError if this
        computer can't keep one, or can't read the one it kept."""
        if self._identity is None:
            try:
                self._identity = load_or_create(self._keys, self._key_name)
            except ValueError as error:
                raise NoKeychainError(
                    f"{error} Delete it from this computer's keychain, and the host "
                    "gets a new one."
                ) from error
        return self._identity

    def _host(self) -> RemoteHost:
        """The host that makes the changes. With no keychain it has a key for
        now alone, which lets no one in, so that Players can still be kept."""
        try:
            identity, keyless = self._own_key(), False
        except NoKeychainError:
            identity, keyless = fresh(), True
        if self.host is not None and self._keyless and not keyless:
            self.close()
        if self.host is None:
            self._keyless = keyless
            self.host = RemoteHost(
                writer=self._writer,
                saga_path=self._saga_path,
                identity=identity,
                audit_path=self._log.path,
                wall_clock=self._clock,
                fresh_copy=self._fresh_copy,
            )
        return self.host
