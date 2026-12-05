"""The listener for Remote seats, as a process of its own.

    python -m ars_magica_manager.remote.serve --saga ID [--port N] [--tunnel KIND]

hosting.HOST starts it from a remote.plan.RemotePlan when the Storyguide
hosts for Remote seats. It runs apart from the Storyguide's window so that
the one part of the app that reads strangers' messages can fail, or be
ended, without the window (threat model, section 4). It listens on this
computer only; the Storyguide's tunnel brings players to it.

It shares the saga's Remote seat files with the window (folder.SharedFile):
the window issues, approves and revokes; this process redeems and signs in.
A device the window revokes is cut off here within a second (`watch`), and
before then each message checks the device first.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from collections.abc import Callable

from .. import host_backup, storage
from ..models import Player
from .acting import act_specs
from .aegis_inviting import aegis_specs
from .audit import AuditLog, audit_path
from .changes import SeatChanges
from .devices import DeviceBook, devices_path
from .events import event_specs, poller
from .handing import handout_specs
from .host import RemoteHost
from .identity import KeyStore, NoKeychainError, load_or_create
from .invites import InviteBook, book_path
from .key_files import key_store
from .limits import Limits
from .passcode_change import passcode_specs
from .passcodes import RemotePasscodes, passcodes_path
from .picture_up import picture_specs
from .plan import (
    CLOUDFLARE,
    DEFAULT_PORT,
    LISTEN_ADDRESS,
    SAGA_VARIABLE,
    TUNNELS,
    identity_name,
)
from .proxy_directing import proxy_specs
from .records import SeatSnapshots, picture_from_disk, seat_registry
from .redemption import door_registry
from .scening import scene_specs
from .season_undo import undo_specs
from .showing import show_specs
from .switches import switch_specs

#: How often the listener looks for devices the window has revoked.
WATCH_EVERY = 1.0


class SagaPlayers:
    """The saga's Players as the file holds them now: read again only when
    the file has changed, since a lookup comes with every message."""

    def __init__(self, saga_id: str) -> None:
        self._saga_id = saga_id
        self._stamp = -1
        self._players: dict[str, Player] = {}

    def get(self, player_id: str) -> Player | None:
        """The Player of that id, or None (no such player, or the saga's
        file is gone: nobody signs in to a saga that isn't there)."""
        try:
            stamp = os.stat(storage.saga_path(self._saga_id)).st_mtime_ns
        except OSError:
            return None
        if stamp != self._stamp:
            saga = storage.load_saga(self._saga_id)
            # Players and storyguides alike: the role decides what a seat
            # reads and changes (records.py, saga_delta.py).
            self._players = {p.id: p for p in saga.players}
            self._stamp = stamp
        return self._players.get(player_id)


def build(
    saga_id: str,
    tunnel: str = CLOUDFLARE,
    store: KeyStore | None = None,
    player_of: Callable[[str], Player | None] | None = None,
) -> tuple[RemoteHost, DeviceBook]:
    """The listener for `saga_id` and the devices book it checks. Raises
    NoKeychainError with no keychain (or no safe key folder, with
    ARMARIUS_KEYSTORE=file), OSError or ValueError if the saga
    or one of its Remote seat files can't be read."""
    name = storage.load_saga(saga_id).name
    # Words the saga held outside their sets, reset to open it: the host's
    # own log, as the window tells its storyguide.
    for reset in storage.resets_on_open(saga_id):
        print(reset, file=sys.stderr)
    log = AuditLog(audit_path(name))
    book = InviteBook(book_path(name), log=log)
    devices = DeviceBook(devices_path(name), log=log)
    passcodes = RemotePasscodes(passcodes_path(name))
    identity = load_or_create(store or key_store(), identity_name(saga_id))
    limits = Limits()
    registry = door_registry(
        limits.max_message,
        book,
        devices,
        player_of or SagaPlayers(saga_id).get,
        lambda: identity.pin,
        passcodes,
    )
    snapshots = SeatSnapshots(saga_id, log)
    host = RemoteHost(
        identity,
        registry,
        limits,
        members=seat_registry(
            snapshots,
            picture_from_disk,
            SeatChanges(saga_id, log),
            more=[
                *passcode_specs(saga_id, passcodes, log),
                *undo_specs(saga_id, log),
                *switch_specs(saga_id, log),
                *event_specs(saga_id),
                *show_specs(saga_id),
                *handout_specs(saga_id),
                *scene_specs(saga_id),
                *act_specs(saga_id),
                *aegis_specs(saga_id, log=log),
                *proxy_specs(saga_id, log=log),
                *picture_specs(saga_id, log),
            ],
        ),
        events=poller(saga_id),
        # Only the tunnel, on this computer, can reach the listener, so the
        # address it passes on is the player's own (threat model, section 4).
        trust_forwarded_address=True,
        forwarded_header=TUNNELS[tunnel][1],
    )
    return host, devices


async def watch(
    host: RemoteHost, devices: DeviceBook, every: float = WATCH_EVERY
) -> None:
    """Cut off, at once, every open connection whose device has ended (the
    window revoked it, or the host key was rotated)."""
    while True:
        for device_id in host.connected():
            if not devices.is_live(device_id):
                await host.disconnect(device_id)
        await asyncio.sleep(every)


async def _serve(host: RemoteHost, devices: DeviceBook, port: int) -> None:
    await host.start(port, LISTEN_ADDRESS)
    try:
        await watch(host, devices)
    finally:
        await host.stop()


def _back_up_an_upgrade(saga_id: str) -> None:
    """A headless host (its container sets the backups folder) backs the
    saga up before this version first serves a save an older one made, and
    stops rather than serve an upgrade it couldn't back up."""
    try:
        made = host_backup.before_upgrade(saga_id)
    except host_backup.UpgradeBackupError as error:
        sys.exit(str(error))
    except (OSError, ValueError) as error:
        sys.exit(f"Can't host the saga for Remote seats: {error}")
    if made is not None:
        print(f"Backed the saga up before the upgrade: {made.path}", file=sys.stderr)
        if note := host_backup.missing_note(made.missing):
            print(note, file=sys.stderr)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Host a saga for Remote seats.")
    named = os.environ.get(SAGA_VARIABLE, "").strip()
    parser.add_argument(
        "--saga",
        required=not named,
        default=named or None,
        help=f"the saga's id (else ${SAGA_VARIABLE}, as a container sets it)",
    )
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--tunnel", choices=sorted(TUNNELS), default=CLOUDFLARE)
    args = parser.parse_args(argv)
    if os.environ.get(host_backup.BACKUPS_VARIABLE, "").strip():
        _back_up_an_upgrade(args.saga)
    try:
        host, devices = build(args.saga, args.tunnel)
    except NoKeychainError as error:
        sys.exit(str(error))
    except (OSError, ValueError) as error:
        sys.exit(f"Can't host the saga for Remote seats: {error}")
    try:
        asyncio.run(_serve(host, devices, args.port))
    except OSError as error:
        sys.exit(
            f"Can't listen on port {args.port} ({error.strerror or error}). "
            "Another program may have it: choose another port."
        )
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
