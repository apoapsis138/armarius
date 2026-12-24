"""Saved Remote seats across host restarts, revocations, exports and Season Undo
(docs/threat-model-remote-seats.md)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from conftest import new_saga, writer_on
from seat_kit import (
    PASSCODE,
    Computer,
    connect,
    join,
    new_identity,
    recv_result,
    send_json,
)

from armarius.commands import SingleWriter
from armarius.records import Character, Covenant
from armarius.remote import RemoteHost
from armarius.remote.identity import HostIdentity
from armarius.remote.limits import Limits
from armarius.store import SagaReader

LIMITS = Limits(max_strikes=12, max_per_address=8)


@contextmanager
def open_host(
    saga_path: Path,
    identity: HostIdentity,
    *,
    wall_clock: Callable[[], float] | None = None,
) -> Iterator[tuple[SingleWriter, RemoteHost]]:
    """Open a fresh SingleWriter and RemoteHost over `saga_path` and close both."""
    with writer_on(saga_path) as writer:
        kwargs = {"wall_clock": wall_clock} if wall_clock is not None else {}
        host = RemoteHost(
            writer=writer,
            saga_path=saga_path,
            identity=identity,
            limits=LIMITS,
            **kwargs,
        )
        try:
            yield writer, host
        finally:
            host.stop()


async def test_host_restart_re_admits_live_computers_and_isolates_mismatched_key(
    tmp_path: Path,
) -> None:
    """A live computer survives a full host and writer close-and-reopen and
    acts without a fresh Invite. Moving the saga to another host key refuses
    sign-in while keeping the rows intact so moving it back restores them."""
    saga_path = new_saga(tmp_path, Covenant(id="cov-1", name="Durenmar"))
    identity_a, identity_b = new_identity(), new_identity()

    with open_host(saga_path, identity_a) as (_, host):
        ana = host.create_player("Ana", "player", PASSCODE)
        assert ana.id.startswith("player-")
        ch, pipe = await connect(host, identity_a.pin)
        computer = await join(host, identity_a.pin, ana.id, ch)
        assert (await computer.sign_in(ch))["type"] == "welcome"
        pipe.close_peer()

    with open_host(saga_path, identity_a) as (_, host):
        ch, pipe = await connect(host, identity_a.pin)
        welcome = await computer.sign_in(ch)
        assert (welcome["type"], welcome["seat_id"]) == ("welcome", ana.id)
        await send_json(
            ch,
            {
                "type": "create",
                "request_id": "after-restart",
                "kind": "character",
                "fields": {"name": "Tytalus", "owner": ana.id},
                "words": "Joined after restart.",
                "as_role": "player",
            },
        )
        assert (await recv_result(ch, "after-restart"))["status"] == "applied"
        pipe.close_peer()

    # Moved to a computer with a different host key: rows stay intact, none signs in.
    with open_host(saga_path, identity_b) as (_, host):
        ch, pipe = await connect(host, identity_b.pin)
        other_key = Computer(
            identity_b.pin,
            credential=computer.credential,
            seat_id=ana.id,
            saga_id=computer.saga_id,
        )
        assert (await other_key.hello(ch))["code"] == "unauthenticated"
        pipe.close_peer()

    # Moved back to the original host key: restored; rotating key ends seats across restart.
    with open_host(saga_path, identity_a) as (_, host):
        ch, pipe = await connect(host, identity_a.pin)
        assert (await computer.sign_in(ch))["type"] == "welcome"
        pipe.close_peer()
        host.rotate_host_key(identity_b)

    with open_host(saga_path, identity_a) as (_, host):
        ch, pipe = await connect(host, identity_a.pin)
        assert (await computer.hello(ch))["code"] == "unauthenticated"
        pipe.close_peer()

    with SagaReader.open(saga_path) as saga:
        assert [s.record.name for s in saga.find(Character)] == ["Tytalus"]
