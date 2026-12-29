"""Thread-safe seat persistence and admission coordination for `SingleWriter`.

Pattern: Collaborator / synchronized Facade. Serializes `SeatRepository`
access under the writer's `_lock` so seat mutations never overlap an open
Command transaction. Active admissions change only under `(_lock, _seats_lock)`
taken in that order; revoking or syncing seats drops remote held rolls under
the same lock while leaving host desk rolls intact.
"""

from __future__ import annotations

import itertools
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from ..records import NOT_PLAYER_IDS, Role
from ..store import (
    MissingRecord,
    SavedDevice,
    SavedInvite,
    SavedJoinRequest,
    SavedPasscodeRequest,
    SavedPlayer,
    SavedSeatsState,
    SeatRepository,
    StoreError,
)


@dataclass(frozen=True, slots=True)
class DeviceRevocation:
    """Result of revoking one computer through the single writer."""

    player_id: str
    admission: int
    cleared_reset: bool


@dataclass(frozen=True, slots=True)
class Admission:
    """An active seat admission: its current role and monotonic generation."""

    role: Role
    number: int


class SeatWriter:
    """Coordinates saved-seat persistence and active writer admissions."""

    def __init__(
        self,
        *,
        lock: threading.Lock,
        repo: Callable[[], SeatRepository],
        drop_rolls: Callable[[str | None], None],
    ) -> None:
        self._lock = lock
        self._repo = repo
        self._drop_rolls = drop_rolls
        #: Changed under both `_lock` and `_seats_lock`; read under either.
        self._seats: dict[str, Admission] = {}
        self._seats_lock = threading.Lock()
        self._admissions = itertools.count(1)

    def admission_for(self, seat_id: str) -> Admission | None:
        """The seat's active admission, or None when not admitted."""
        with self._seats_lock:
            return self._seats.get(seat_id)

    def admit(self, seat: str, role: Role) -> int:
        """Let `seat` ask for changes as `role` from now on; returns its
        monotonic admission number. ValueError for a seat named as the host
        or the troupe is, or left empty."""
        _check_seat_name(seat)
        with self._lock, self._seats_lock:
            now = self._seats.get(seat)
            number = next(self._admissions) if now is None else now.number
            self._seats[seat] = Admission(role, number)
            return number

    def revoke(self, seat: str) -> None:
        """Refuse every Command from `seat` not yet applied, queued ones
        included, persist the revocation if `seat` has saved rows, and drop
        its rolls. Always revokes in memory even if persisting fails.
        ValueError for a seat named as the host or the troupe is, or left empty."""
        _check_seat_name(seat)
        with self._lock, self._seats_lock:
            try:
                self._repo().revoke_seat(seat)
            finally:
                self._seats.pop(seat, None)
                self._drop_rolls(seat)

    def sync_admissions(self, live_seats: Iterable[tuple[str, Role]]) -> dict[str, int]:
        """Replace active admissions with `live_seats`, revoking any seat not
        listed and returning the fresh admission number for each listed seat."""
        entries = list(live_seats)
        for seat, _ in entries:
            _check_seat_name(seat)
        with self._lock, self._seats_lock:
            self._seats.clear()
            self._drop_rolls(None)
            admitted: dict[str, int] = {}
            for seat, role in entries:
                number = next(self._admissions)
                self._seats[seat] = Admission(role, number)
                admitted[seat] = number
            return admitted

    def _with_repo[T](self, operation: Callable[[SeatRepository], T]) -> T:
        with self._lock:
            return operation(self._repo())

    def load(self) -> SavedSeatsState:
        """Read all saved Remote-seat tables from the saga file."""
        return self._with_repo(lambda repo: repo.load())

    def create_player(
        self,
        name: str,
        role: Role,
        passcode_salt: str | None = None,
        passcode_digest: str | None = None,
    ) -> SavedPlayer:
        """Create and persist a Player with a fresh writer-minted id."""
        return self._with_repo(
            lambda repo: repo.create_player(name, role, passcode_salt, passcode_digest)
        )

    def add_player(self, player: SavedPlayer) -> SavedPlayer:
        """Persist a Player with an explicit id, refusing live or retired ids."""
        return self._with_repo(lambda repo: repo.add_player(player))

    def rename_player(self, player_id: str, name: str) -> None:
        """Update a saved Player's display name."""
        self._with_repo(lambda repo: repo.rename_player(player_id, name))

    def set_role(self, player_id: str, role: Role) -> int | None:
        """Persist a Player's role (refusing storyguide demotion while records
        name them as storyguide) and update their writer admission if active."""
        with self._lock, self._seats_lock:
            self._repo().set_role(player_id, role)
            now = self._seats.get(player_id)
            if now is None:
                return None
            self._seats[player_id] = Admission(role, now.number)
            return now.number

    def remove_player(self, player_id: str) -> None:
        """Remove a Player, retire their id so it is never reused, and revoke
        any active admission. Refused while records reference them."""
        with self._lock, self._seats_lock:
            self._repo().remove_player(player_id)
            self._seats.pop(player_id, None)
            self._drop_rolls(player_id)

    def set_passcode(
        self,
        player_id: str,
        salt: str,
        digest: str,
        *,
        answers: SavedPasscodeRequest | None = None,
    ) -> None:
        """Persist a Player's new passcode hash and clear any reset request,
        refusing if it `answers` one no longer there."""
        self._with_repo(
            lambda repo: repo.set_passcode(player_id, salt, digest, answers=answers)
        )

    def change_passcode(
        self,
        player_id: str,
        *,
        computer_id: str,
        host_pin: str,
        expected_digest: str,
        salt: str,
        digest: str,
    ) -> None:
        """Persist a Player's self-changed passcode only if `computer_id` is
        still a live device under `host_pin` and their stored digest still
        matches `expected_digest`."""
        self._with_repo(
            lambda repo: repo.change_passcode(
                player_id,
                computer_id=computer_id,
                host_pin=host_pin,
                expected_digest=expected_digest,
                salt=salt,
                digest=digest,
            )
        )

    def save_invite(self, invite: SavedInvite, *, now: float) -> None:
        """Persist an unused Invite by its code hash."""
        self._with_repo(lambda repo: repo.save_invite(invite, now=now))

    def redeem_invite(
        self, code_hash: str, request: SavedJoinRequest, *, now: float
    ) -> None:
        """Consume an unused Invite and store its waiting join request."""
        self._with_repo(lambda repo: repo.redeem_invite(code_hash, request, now=now))

    def approve_device(
        self, computer_id: str, *, host_pin: str, now: float
    ) -> SavedDevice:
        """Promote a waiting join request to an approved saved device."""
        return self._with_repo(
            lambda repo: repo.approve_device(computer_id, host_pin=host_pin, now=now)
        )

    def reject_device(self, computer_id: str, *, host_pin: str, now: float) -> str:
        """Mark a waiting join request rejected and return its Player id."""
        return self._with_repo(
            lambda repo: repo.reject_device(computer_id, host_pin=host_pin, now=now)
        )

    def record_sign_in(
        self, computer_id: str, player_id: str, *, host_pin: str, seen_at: float
    ) -> None:
        """Update `last_seen` on an approved device and clear any reset request
        for `host_pin` created at or before `seen_at`."""
        self._with_repo(
            lambda repo: repo.record_sign_in(
                computer_id, player_id, host_pin=host_pin, seen_at=seen_at
            )
        )

    def save_passcode_request(self, request: SavedPasscodeRequest) -> None:
        """Persist a forgotten-passcode request."""
        self._with_repo(lambda repo: repo.save_passcode_request(request))

    def clear_passcode_request(self, request: SavedPasscodeRequest) -> None:
        """Clear that forgotten-passcode request, refusing if it is gone."""
        self._with_repo(lambda repo: repo.clear_passcode_request(request))

    def revoke_device(
        self, computer_id: str, *, player_id: str, host_pin: str
    ) -> DeviceRevocation:
        """Mark one device revoked, revoke the seat at the writer (dropping
        held rolls and refusing commands queued under the old admission), and
        re-admit the seat with a fresh admission if another live device for
        the same Player remains. Fails closed in memory if disk persistence
        fails (except when `computer_id` was not an active seat)."""
        with self._lock, self._seats_lock:
            repo = self._repo()
            try:
                revoked = repo.revoke_device(computer_id, host_pin=host_pin)
            except MissingRecord:
                raise
            except StoreError:
                self._seats.pop(player_id, None)
                self._drop_rolls(player_id)
                raise
            self._seats.pop(revoked.player_id, None)
            self._drop_rolls(revoked.player_id)
            if not revoked.has_remaining:
                return DeviceRevocation(revoked.player_id, 0, revoked.cleared_reset)
            number = next(self._admissions)
            self._seats[revoked.player_id] = Admission(revoked.role, number)
            return DeviceRevocation(revoked.player_id, number, revoked.cleared_reset)

    def rotate_host_pin(self, old_pin: str) -> None:
        """Revoke every saved device bound to `old_pin`, clear its Invites and
        requests, and revoke every active admission at the writer in one step."""
        with self._lock, self._seats_lock:
            repo = self._repo()
            try:
                repo.rotate_host_pin(old_pin)
            finally:
                self._seats.clear()
                self._drop_rolls(None)


def _check_seat_name(seat: str) -> None:
    if seat in NOT_PLAYER_IDS or not seat.strip():
        raise ValueError(f"A seat can't be called {seat!r}.")
