"""Saved Remote seats across host restarts, revocations, exports and Undo Advance
(docs/threat-model-remote-seats.md)."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from conftest import holding, new_saga, writer_on
from seat_kit import (
    PASSCODE,
    Computer,
    connect,
    join,
    new_identity,
    only_request,
    recv_answer,
    recv_json,
    recv_result,
    send_json,
)

from armarius.commands import (
    AdvanceSeason,
    Applied,
    Create,
    Desk,
    Put,
    RecordsRead,
    Refused,
    Seat,
    SingleWriter,
    UndoAdvance,
    WholeSaga,
)
from armarius.records import Character, Covenant
from armarius.remote import InviteError, Passcode, RemoteHost, decode_invite
from armarius.remote.identity import HostIdentity
from armarius.remote.limits import Limits
from armarius.seats import HOST, TROUPE
from armarius.store import LinkError, SagaReader, SeatAuthReader, UnreadableSaga

LIMITS = Limits(max_strikes=12, max_per_address=8)
ADDRESS = "wss://example.invalid"
HOUR = 3600.0
NEW_PASSCODE = "merinita-walks-the-woods"


class _WallClock:
    def __init__(self, start: float = 1_700_000_000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now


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
    identity_a, identity_b, identity_c = new_identity(), new_identity(), new_identity()

    with open_host(saga_path, identity_a) as (_, host):
        ana = host.create_player("Ana", "player", PASSCODE)
        assert ana.id.startswith("player-")
        ch, pipe = await connect(host, identity_a.pin)
        computer = await join(host, identity_a.pin, ana.id, ch)
        # Lockouts are in memory only and clear on host restart.
        assert (await computer.sign_in(ch, "wrong-passcode-entirely"))[
            "code"
        ] == "locked"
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
                "fields": {
                    "name": "Tytalus",
                    "owner": ana.id,
                    "play_state": "In Creation",
                },
                "words": "Joined after restart.",
                "as_role": "player",
            },
        )
        assert (await recv_result(ch, "after-restart"))["status"] == "applied"
        pipe.close_peer()

    # Moved to key B: key A's rows stay intact (even if B rotates its own key).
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
        host.rotate_host_key(identity_c)

    # Moved back to key A: restored; rotating key A ends key A's seats across restart.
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


async def test_saved_invites_and_requests_survive_restart_within_wall_clock_ttls(
    tmp_path: Path,
) -> None:
    """Unused Invites (24h), waiting/rejected join requests (1h) and passcode
    requests survive host restart within their wall-clock TTLs and lapse once
    expired while the host is closed."""
    saga_path = new_saga(tmp_path)
    identity = new_identity()
    wall = _WallClock()

    with open_host(saga_path, identity, wall_clock=wall) as (_, host):
        ana = host.create_player("Ana", "player", PASSCODE)
        unused_invite = host.issue_invite(ana.id, ADDRESS)
        expiring_invite = host.issue_invite(ana.id, ADDRESS)
        ch, pipe = await connect(host, identity.pin)
        approved_pc = await join(host, identity.pin, ana.id, ch)
        assert (await approved_pc.request_reset(ch))["type"] == "reset_requested"
        waiting_pc = Computer(identity.pin)
        assert (
            await waiting_pc.redeem(ch, host.issue_invite(ana.id, ADDRESS), "Laptop")
        )["status"] == "waiting"
        waiting_id = only_request(host).computer_id
        rejected_pc = Computer(identity.pin)
        assert (
            await rejected_pc.redeem(ch, host.issue_invite(ana.id, ADDRESS), "Tablet")
        )["status"] == "waiting"
        host.reject_computer(
            next(
                r.computer_id
                for r in host.registry.join_requests()
                if r.computer == "Tablet"
            )
        )
        pipe.close_peer()

    # Reopen 30 minutes later: all still valid, reset request still pending.
    wall.now += 0.5 * HOUR
    with open_host(saga_path, identity, wall_clock=wall) as (_, host):
        assert host.registry.pending_resets() == (ana.id,)
        ch, pipe = await connect(host, identity.pin)
        assert (await waiting_pc.status(ch))["status"] == "waiting"
        assert (await rejected_pc.status(ch))["status"] == "rejected"
        # Approve waiting computer after restart; signing in clears the reset request.
        host.approve_computer(waiting_id)
        assert (await waiting_pc.sign_in(ch))["type"] == "welcome"
        assert host.registry.pending_resets() == ()
        pipe.close_peer()
        ch2, pipe2 = await connect(host, identity.pin)
        fresh_pc = Computer(identity.pin)
        assert (await fresh_pc.redeem(ch2, unused_invite, "Desktop"))[
            "status"
        ] == "waiting"
        pipe2.close_peer()

    # Advance past 1h (join requests lapse while 24h Invite still holds).
    wall.now += 1.0 * HOUR
    with open_host(saga_path, identity, wall_clock=wall) as (_, host):
        assert host.registry.pending_resets() == ()
        assert host.registry.join_requests() == ()
        ch, pipe = await connect(host, identity.pin)
        assert (await fresh_pc.status(ch))["status"] == "lapsed"
        assert (await rejected_pc.status(ch))["status"] == "lapsed"
        still_good = host.issue_invite(ana.id, ADDRESS)
        assert (await Computer(identity.pin).redeem(ch, expiring_invite, "InTime"))[
            "status"
        ] == "waiting"
        pipe.close_peer()

    # Advance past 24h (remaining Invite lapses).
    wall.now += 24 * HOUR
    with open_host(saga_path, identity, wall_clock=wall) as (_, host):
        ch, pipe = await connect(host, identity.pin)
        late = await Computer(identity.pin).redeem(ch, still_good, "Late")
        assert late["code"] == "invalid_invite"
        pipe.close_peer()


async def test_saved_invites_and_credentials_store_only_hashes(
    tmp_path: Path,
) -> None:
    """Raw Invite codes, Device credentials and plaintext passcodes never
    appear in the saga file, and a Player without a passcode cannot be invited."""
    saga_path = new_saga(tmp_path)
    identity = new_identity()

    with open_host(saga_path, identity) as (_, host):
        table_only = host.create_player("Ben", "player")
        with pytest.raises(InviteError, match="Set a passcode"):
            host.issue_invite(table_only.id, ADDRESS)
        with pytest.raises(InviteError):
            host.add_player("host", "storyguide", PASSCODE)

        ana = host.create_player("Ana", "player", PASSCODE)
        unused = host.issue_invite(ana.id, ADDRESS)
        raw_code = decode_invite(unused).code
        ch, pipe = await connect(host, identity.pin)
        computer = await join(host, identity.pin, ana.id, ch)
        assert (await computer.sign_in(ch))["type"] == "welcome"
        pipe.close_peer()

    raw_bytes = saga_path.read_bytes()
    for secret in (PASSCODE, raw_code, computer.credential):
        assert secret.encode("utf-8") not in raw_bytes

    with SeatAuthReader.open(saga_path) as auth:
        saved = auth.saved_seats()
        assert len(saved.invites) == 1
        assert len(saved.devices) == 1
        assert saved.devices[0].last_seen is not None


async def _sign_in_two(
    host: RemoteHost, pin: str, seat_id: str
) -> tuple[Any, Any, Computer, Any, Any, Computer]:
    ch_a, pipe_a = await connect(host, pin)
    comp_a = await join(host, pin, seat_id, ch_a)
    ch_b, pipe_b = await connect(host, pin)
    comp_b = await join(host, pin, seat_id, ch_b)
    assert (await comp_a.sign_in(ch_a))["type"] == "welcome"
    assert (await comp_b.sign_in(ch_b))["type"] == "welcome"
    return ch_a, pipe_a, comp_a, ch_b, pipe_b, comp_b


async def _send_create_covenant(
    ch: Any, request_id: str, name: str, words: str = "Founded."
) -> None:
    await send_json(
        ch,
        {
            "type": "create",
            "request_id": request_id,
            "kind": "covenant",
            "fields": {"name": name},
            "words": words,
            "as_role": "storyguide",
        },
    )


def _watch_queued(
    writer: SingleWriter,
    seat_id: str,
    target: int,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[threading.Event, Callable[..., Any]]:
    queued_count = 0
    ready = threading.Event()
    real_submit = writer.submit

    def spy_submit(cmd: Any, **kwargs: Any) -> Any:
        nonlocal queued_count
        fut = real_submit(cmd, **kwargs)
        if getattr(cmd.actor, "id", None) == seat_id:
            queued_count += 1
            if queued_count >= target:
                ready.set()
        return fut

    monkeypatch.setattr(writer, "submit", spy_submit)
    return ready, real_submit


async def test_revoking_one_computer_blocks_its_queued_commands_while_other_continues(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Revoking one computer of a multi-computer Player refuses Commands
    already queued from either computer under the old admission, closes the
    revoked session, clears any reset request it sent, and refreshes remaining
    computers' admission for fresh Commands."""
    saga_path = new_saga(tmp_path)
    identity = new_identity()

    with open_host(saga_path, identity) as (writer, host):
        sg = host.create_player("SG", "storyguide", PASSCODE)
        ch_a, pipe_a, comp_a, ch_b, pipe_b, comp_b = await _sign_in_two(
            host, identity.pin, sg.id
        )
        with SeatAuthReader.open(saga_path) as auth:
            id_a, id_b = [d.id for d in auth.saved_seats().devices]
        reset_ch, reset_pipe = await connect(host, identity.pin)
        assert (await comp_a.request_reset(reset_ch))["type"] == "reset_requested"
        reset_pipe.close_peer()

        entered, release = holding(writer)
        both_queued, real_submit = _watch_queued(writer, sg.id, 2, monkeypatch)
        blocker = real_submit(
            Create(actor=Desk(), record=Covenant(id="", name="Hold"), words="Hold.")
        )
        assert entered.wait(5)
        await _send_create_covenant(ch_a, "from-revoked", "Blocked", "No.")
        await _send_create_covenant(
            ch_b, "from-sibling-queued", "BlockedSibling", "No."
        )
        assert both_queued.wait(5)
        host.revoke_computer(id_a)
        release.set()
        assert isinstance(blocker.result(5), Applied)
        monkeypatch.undo()
        assert host.registry.pending_resets() == ()

        while (ended := await recv_json(ch_a))["type"] != "error":
            assert ended["type"] in ("command_result", "view_update")
        assert ended["code"] == "revoked"
        sibling_refused = await recv_result(ch_b, "from-sibling-queued")
        assert (sibling_refused["status"], sibling_refused["reason"]) == (
            "refused",
            "revoked",
        )

        await _send_create_covenant(ch_b, "from-remaining", "Durenmar")
        assert (await recv_result(ch_b, "from-remaining"))["status"] == "applied"
        pipe_a.close_peer()
        pipe_b.close_peer()

    with open_host(saga_path, identity) as (_, host):
        ch_a, pipe_a = await connect(host, identity.pin)
        assert (await comp_a.hello(ch_a))["code"] == "unauthenticated"
        ch_b, pipe_b = await connect(host, identity.pin)
        assert (await comp_b.sign_in(ch_b))["type"] == "welcome"
        host.revoke_computer(id_b)
        assert (await recv_json(ch_b))["code"] == "revoked"
        pipe_a.close_peer()
        pipe_b.close_peer()

    with SagaReader.open(saga_path) as saga:
        names = [s.record.name for s in saga.find(Covenant)]
        assert "Durenmar" in names
        assert "Blocked" not in names and "BlockedSibling" not in names


async def test_player_deletion_and_storyguide_demotion_refusals_and_never_reused_ids(
    tmp_path: Path,
) -> None:
    """Removing a Player or demoting a storyguide while records name them is
    refused, removed Player ids are never reused, and removing a Player mid
    sign-in returns the uniform sign-in refusal."""
    saga_path = new_saga(tmp_path)
    identity = new_identity()

    with open_host(saga_path, identity) as (writer, host):
        sg = host.create_player("SG", "storyguide", PASSCODE)
        ana = host.create_player("Ana", "player", PASSCODE)
        sg_ch, sg_pipe = await connect(host, identity.pin)
        await join(host, identity.pin, sg.id, sg_ch)
        sg_pipe.close_peer()
        ch, pipe = await connect(host, identity.pin)
        comp = await join(host, identity.pin, ana.id, ch)
        assert (await comp.hello(ch))["type"] == "challenge"

        cov_res = writer.submit(
            Create(
                actor=Seat(sg.id),
                record=Covenant(id="", name="Durenmar", storyguide_id=sg.id),
                words="Founded.",
            )
        ).result(5)
        assert isinstance(cov_res, Applied) and cov_res.created_id
        ch_res = writer.submit(
            Create(
                actor=Desk(),
                record=Character(id="", name="Tytalus", owner=ana.id),
                words="Created.",
            )
        ).result(5)
        assert isinstance(ch_res, Applied) and ch_res.created_id

        with pytest.raises(LinkError, match="assigned"):
            host.set_role(sg.id, "player")
        with pytest.raises(LinkError, match="name them"):
            host.remove_player(sg.id)
        with pytest.raises(LinkError, match="name them"):
            host.remove_player(ana.id)

        # Clearing the last reference permits demotion and removal.
        writer.submit(
            Put(
                actor=Seat(sg.id),
                read=RecordsRead({cov_res.created_id: 1}),
                record=Covenant(id=cov_res.created_id, name="Durenmar"),
                words="Unassigned.",
            )
        ).result(5)
        writer.submit(
            Put(
                actor=Desk(),
                read=RecordsRead({ch_res.created_id: 2}),
                record=Character(id=ch_res.created_id, name="Tytalus"),
                words="Unowned.",
            )
        ).result(5)
        pooled = Create(
            actor=Seat(ana.id),
            record=Character(
                id="", name="Hugo", owner=TROUPE, play_state="In Creation"
            ),
            words="Pooled.",
        )
        grog = writer.submit(pooled).result(5)
        assert isinstance(grog, Applied) and grog.created_id
        host.set_role(sg.id, "player")
        host.remove_player(ana.id)
        with SagaReader.open(saga_path) as saga:
            assert saga.get(Character, grog.created_id).record.owner == TROUPE

        # Completing an in-flight sign-in after Player removal gets uniform refusal.
        await send_json(ch, {"type": "prove", "proof": "0" * 64})
        refused = await recv_json(ch)
        assert (refused["code"], refused["message"]) == (
            "unauthenticated",
            "Sign-in refused.",
        )
        pipe.close_peer()

        # Handing a Desk-run record to a demoted storyguide or removed Player is invalid.
        desk_cov = writer.submit(
            Create(
                actor=Desk(),
                record=Covenant(id="", name="HostCov", storyguide_id=HOST),
                words="Host-run.",
            )
        ).result(5)
        assert isinstance(desk_cov, Applied) and desk_cov.created_id
        with SagaReader.open(saga_path) as saga:
            cov_ver = saga.get(Covenant, desk_cov.created_id).version
        for bad_cmd in (
            Put(
                actor=Desk(),
                read=RecordsRead({desk_cov.created_id: cov_ver}),
                record=Covenant(
                    id=desk_cov.created_id, name="HostCov", storyguide_id=sg.id
                ),
                words="Demoted.",
            ),
            Put(
                actor=Desk(),
                read=RecordsRead({desk_cov.created_id: cov_ver}),
                record=Covenant(
                    id=desk_cov.created_id, name="HostCov", storyguide_id=ana.id
                ),
                words="Removed.",
            ),
            Create(
                actor=Desk(),
                record=Character(id="", name="Bad3", owner=ana.id),
                words="Removed owner.",
            ),
        ):
            res = writer.submit(bad_cmd).result(5)
            assert isinstance(res, Refused) and res.reason == "invalid"

    # Retirement and role change survive full host close-and-reopen.
    with open_host(saga_path, identity) as (_, host):
        with SagaReader.open(saga_path) as saga:
            before_ids = [p.id for p in saga.players()]
            assert {p.id: p.role for p in saga.players()}[sg.id] == "player"
        with pytest.raises(InviteError, match="cannot be reused"):
            host.add_player(ana.id, "player", PASSCODE)
        with SagaReader.open(saga_path) as saga:
            assert [p.id for p in saga.players()] == before_ids
        assert host.create_player("Ana Again", "player").id != ana.id


async def test_season_undo_leaves_saved_seats_and_revocations_untouched(
    tmp_path: Path,
) -> None:
    """Seat writes never bump `change_counter` or trigger Undo confirmation /
    `LEFT_TO_HOST`, and Undo Advance leaves seat tables untouched while refusing
    to restore a snapshot that names a removed or demoted Player."""
    saga_path = new_saga(tmp_path, Covenant(id="cov-1", name="Durenmar"))
    identity = new_identity()

    with open_host(saga_path, identity) as (writer, host):
        sg = host.create_player("SG", "storyguide", PASSCODE)
        ch_sg, pipe_sg = await connect(host, identity.pin)
        comp_sg = await join(host, identity.pin, sg.id, ch_sg)
        assert (await comp_sg.sign_in(ch_sg))["type"] == "welcome"
        with SagaReader.open(saga_path) as saga:
            before_counter = saga.change_counter

        adv = writer.submit(
            AdvanceSeason(actor=Desk(), read=WholeSaga(before_counter))
        ).result(5)
        assert isinstance(adv, Applied) and adv.event is not None
        after_adv = adv.event.change_counter

        ana = host.create_player("Ana", "player", PASSCODE)
        ch_a, pipe_a = await connect(host, identity.pin)
        comp_a = await join(host, identity.pin, ana.id, ch_a)
        assert (await comp_a.sign_in(ch_a))["type"] == "welcome"
        host.set_passcode(ana.id, NEW_PASSCODE)
        host.revoke_seat(ana.id)
        with SagaReader.open(saga_path) as saga:
            assert saga.change_counter == after_adv

        await send_json(
            ch_sg,
            {
                "type": "undo_advance",
                "request_id": "u1",
                "confirm_at": None,
                "as_role": "storyguide",
            },
        )
        assert (await recv_result(ch_sg, "u1"))["status"] == "applied"
        pipe_sg.close_peer()
        pipe_a.close_peer()

    with open_host(saga_path, identity) as (writer, host):
        ch_a, pipe_a = await connect(host, identity.pin)
        assert (await comp_a.hello(ch_a))["code"] == "unauthenticated"
        ch_sg, pipe_sg = await connect(host, identity.pin)
        assert (await comp_sg.sign_in(ch_sg))["type"] == "welcome"
        pipe_a.close_peer()
        pipe_sg.close_peer()

        # Snapshot naming a Player later demoted or removed refuses Undo.
        extra = host.create_player("Extra", "storyguide", PASSCODE)
        ex_ch, ex_pipe = await connect(host, identity.pin)
        await join(host, identity.pin, extra.id, ex_ch)
        ex_pipe.close_peer()
        with SagaReader.open(saga_path) as saga:
            ver = saga.get(Covenant, "cov-1").version
        assign = writer.submit(
            Put(
                actor=Seat(extra.id),
                read=RecordsRead({"cov-1": ver}),
                record=Covenant(id="cov-1", name="Durenmar", storyguide_id=extra.id),
                words="Assigned.",
            )
        ).result(5)
        assert isinstance(assign, Applied) and assign.event is not None
        assert isinstance(
            writer.submit(
                AdvanceSeason(actor=Desk(), read=WholeSaga(assign.event.change_counter))
            ).result(5),
            Applied,
        )
        assert isinstance(
            writer.submit(
                Put(
                    actor=Seat(extra.id),
                    read=RecordsRead({"cov-1": assign.event.change_counter}),
                    record=Covenant(id="cov-1", name="Durenmar"),
                    words="Cleared.",
                )
            ).result(5),
            Applied,
        )
        host.set_role(extra.id, "player")
        for action in (lambda: None, lambda: host.remove_player(extra.id)):
            action()
            res = writer.submit(UndoAdvance(actor=Desk())).result(5)
            assert isinstance(res, Refused) and res.reason == "invalid"


async def test_passcode_change_persists_across_restart_and_damaged_seat_fails_cleanly(
    tmp_path: Path,
) -> None:
    """A player's self-service passcode change signs out their other computers,
    keeps their own connection alive, and persists across restart; a damaged
    seat row fails host start cleanly without leaking threads."""
    saga_path = new_saga(tmp_path)
    identity = new_identity()

    with open_host(saga_path, identity) as (_, host):
        ana = host.create_player("Ana", "player", PASSCODE)
        ch_a, pipe_a, comp_a, ch_b, pipe_b, comp_b = await _sign_in_two(
            host, identity.pin, ana.id
        )
        changed = await comp_a.change_passcode(ch_a, Passcode.of(NEW_PASSCODE))
        assert changed == {"type": "passcode_changed", "request_id": "change"}
        assert (await recv_json(ch_b))["code"] == "signed_out"
        await send_json(ch_a, {"type": "get_view", "request_id": "still-in"})
        assert (await recv_json(ch_a))["type"] == "view"
        pipe_a.close_peer()
        pipe_b.close_peer()

    with open_host(saga_path, identity) as (_, host):
        ch, pipe = await connect(host, identity.pin)
        assert (await comp_b.sign_in(ch, PASSCODE))["code"] == "locked"
        pipe.close_peer()

    with open_host(saga_path, identity) as (_, host):
        ch, pipe = await connect(host, identity.pin)
        assert (await comp_b.sign_in(ch, NEW_PASSCODE))["type"] == "welcome"
        pipe.close_peer()

    raw = sqlite3.connect(saga_path)
    raw.execute("UPDATE device SET words = '[\"only-one\"]'")
    raw.commit()
    raw.close()
    before_threads = threading.active_count()
    with (
        writer_on(saga_path) as writer,
        pytest.raises(UnreadableSaga, match="damaged"),
    ):
        RemoteHost(writer=writer, saga_path=saga_path, identity=identity)
    assert threading.active_count() <= before_threads


async def test_seat_persist_model_rules_replay_across_host_restart(
    tmp_path: Path,
) -> None:
    """Replay every invariant of the saved-seats model over a real host
    close-and-reopen: only approved computers sign in, old passcodes stay out,
    other live computers keep going on approve/revoke, remaining computers can
    act, and revoking the last computer bars all further writes."""
    saga_path = new_saga(tmp_path)
    identity = new_identity()

    with open_host(saga_path, identity) as (_, host):
        sg = host.create_player("SG", "storyguide", PASSCODE)
        ch_a, pipe_a = await connect(host, identity.pin)
        comp_a = await join(host, identity.pin, sg.id, ch_a)
        assert (await comp_a.sign_in(ch_a))["type"] == "welcome"

        # Waiting computer cannot sign in (OnlyApprovedSeatsSignedIn).
        ch_b, pipe_b = await connect(host, identity.pin)
        comp_b = Computer(identity.pin)
        assert (await comp_b.redeem(ch_b, host.issue_invite(sg.id, ADDRESS), "B"))[
            "status"
        ] == "waiting"
        assert (await comp_b.hello(ch_b))["code"] == "unauthenticated"

        # Approving B leaves A signed in (OthersGoOn).
        id_b = only_request(host).computer_id
        host.approve_computer(id_b)
        assert (await comp_b.sign_in(ch_b))["type"] == "welcome"
        await send_json(ch_a, {"type": "get_view", "request_id": "a-still-up"})
        assert (await recv_json(ch_a))["type"] == "view"

        # Revoking B leaves A signed in and able to act (OthersGoOn, SignedSeatCanAct).
        host.revoke_computer(id_b)
        assert (await recv_json(ch_b))["code"] == "revoked"
        await send_json(
            ch_a,
            {
                "type": "create",
                "request_id": "a-acts",
                "kind": "covenant",
                "fields": {"name": "Durenmar"},
                "words": "Founded.",
                "as_role": "storyguide",
            },
        )
        assert (await recv_result(ch_a, "a-acts"))["status"] == "applied"

        # Storyguide sets new passcode: old passcode stays out across restart.
        host.set_passcode(sg.id, NEW_PASSCODE)
        assert (await recv_answer(ch_a))["code"] == "signed_out"
        pipe_a.close_peer()
        pipe_b.close_peer()

    # Restart keeps A re-admitted with the new passcode; B stays revoked.
    with open_host(saga_path, identity) as (writer, host):
        ch_b, pipe_b = await connect(host, identity.pin)
        assert (await comp_b.hello(ch_b))["code"] == "unauthenticated"
        pipe_b.close_peer()

        ch_a, pipe_a = await connect(host, identity.pin)
        assert (await comp_a.sign_in(ch_a, PASSCODE))["code"] == "locked"
        pipe_a.close_peer()

    with open_host(saga_path, identity) as (writer, host):
        ch_a, pipe_a = await connect(host, identity.pin)
        assert (await comp_a.sign_in(ch_a, NEW_PASSCODE))["type"] == "welcome"
        await send_json(
            ch_a,
            {
                "type": "create",
                "request_id": "after-reopen",
                "kind": "covenant",
                "fields": {"name": "Crintera"},
                "words": "After reopen.",
                "as_role": "storyguide",
            },
        )
        assert (await recv_result(ch_a, "after-reopen"))["status"] == "applied"

        # Revoking the last live computer removes writer admission (RevokedCannotAct).
        with SeatAuthReader.open(saga_path) as auth:
            id_a = next(d.id for d in auth.saved_seats().devices if not d.revoked)
        host.revoke_computer(id_a)
        assert (await recv_answer(ch_a))["code"] == "revoked"
        pipe_a.close_peer()
        refused = writer.submit(
            Create(actor=Seat(sg.id), record=Covenant(id="", name="Ghost"), words="No.")
        ).result(5)
        assert isinstance(refused, Refused) and refused.reason == "revoked"


async def test_revoked_computer_cannot_persist_passcode_change_on_disk(
    tmp_path: Path,
) -> None:
    """Revoking computer A before its self-service passcode change commits
    keeps the old passcode on disk so computer B still works before and after
    restart."""
    saga_path = new_saga(tmp_path)
    identity = new_identity()

    with open_host(saga_path, identity) as (writer, host):
        ana = host.create_player("Ana", "player", PASSCODE)
        ch_a, pipe_a, _comp_a, ch_b, pipe_b, comp_b = await _sign_in_two(
            host, identity.pin, ana.id
        )
        with SeatAuthReader.open(saga_path) as auth:
            id_a = auth.saved_seats().devices[0].id
            old_digest = auth.saved_players()[0].passcode_digest
        assert old_digest is not None

        # Start change on A, revoke A before A submits its proof.
        await send_json(ch_a, {"type": "start_passcode_change", "request_id": "s1"})
        chal = await recv_json(ch_a)
        assert chal["type"] == "challenge"
        host.revoke_computer(id_a)
        assert (await recv_json(ch_a))["code"] == "revoked"

        # Even direct disk persistence refuses a revoked device id.
        new_pc = Passcode.of(NEW_PASSCODE)
        with pytest.raises(Exception, match="Passcode change refused"):
            writer.seats.change_passcode(
                ana.id,
                computer_id=id_a,
                host_pin=identity.pin,
                expected_digest=old_digest,
                salt=new_pc.salt,
                digest=new_pc.digest,
            )
        pipe_a.close_peer()
        pipe_b.close_peer()

    with open_host(saga_path, identity) as (_, host):
        ch_b, pipe_b = await connect(host, identity.pin)
        assert (await comp_b.sign_in(ch_b, PASSCODE))["type"] == "welcome"
        pipe_b.close_peer()


async def test_failed_revoke_fails_closed_and_retries_after_storage_recovers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A storage error during revoke_computer, revoke_seat or rotate_host_key
    fails closed in memory, allows retrying revoke_computer once storage
    recovers, and a closed writer refuses revoke."""
    saga_path = new_saga(tmp_path)
    identity_a, identity_b = new_identity(), new_identity()

    with open_host(saga_path, identity_a) as (writer, host):
        ana = host.create_player("Ana", "player", PASSCODE)
        ch_a, pipe_a, comp_a, ch_b, pipe_b, comp_b = await _sign_in_two(
            host, identity_a.pin, ana.id
        )
        with SeatAuthReader.open(saga_path) as auth:
            id_a = auth.saved_seats().devices[0].id

        from armarius.store import SeatRepository

        real_revoke_device = SeatRepository.revoke_device
        failed_once = False

        def fail_once(self: Any, *args: Any, **kwargs: Any) -> Any:
            nonlocal failed_once
            if not failed_once:
                failed_once = True
                raise UnreadableSaga("disk full")
            return real_revoke_device(self, *args, **kwargs)

        monkeypatch.setattr(SeatRepository, "revoke_device", fail_once)
        with pytest.raises(UnreadableSaga, match="disk full"):
            host.revoke_computer(id_a)
        assert (await recv_json(ch_a))["code"] == "revoked"
        pipe_a.close_peer()

        # Retrying after storage recovers persists revocation and keeps B alive.
        host.revoke_computer(id_a)
        ch_retry, pipe_retry = await connect(host, identity_a.pin)
        assert (await comp_a.hello(ch_retry))["code"] == "unauthenticated"
        pipe_retry.close_peer()

        # Failed revoke_seat and rotate_host_key also fail closed in memory.
        def always_fail(self: Any, *args: Any, **kwargs: Any) -> Any:
            raise UnreadableSaga("disk full")

        monkeypatch.setattr(SeatRepository, "revoke_seat", always_fail)
        with pytest.raises(UnreadableSaga, match="disk full"):
            host.revoke_seat(ana.id)
        assert (await recv_json(ch_b))["code"] == "revoked"
        pipe_b.close_peer()

        monkeypatch.setattr(SeatRepository, "rotate_host_pin", always_fail)
        with pytest.raises(UnreadableSaga, match="disk full"):
            host.rotate_host_key(identity_b)
        assert host.registry.pin == identity_b.pin
        monkeypatch.undo()

    # After restart, id_a stayed revoked on disk while id_b (whose revoke_seat failed) is intact.
    with open_host(saga_path, identity_a) as (writer, host):
        ch_a, pipe_a = await connect(host, identity_a.pin)
        assert (await comp_a.hello(ch_a))["code"] == "unauthenticated"
        ch_b, pipe_b = await connect(host, identity_a.pin)
        assert (await comp_b.sign_in(ch_b))["type"] == "welcome"
        pipe_a.close_peer()
        pipe_b.close_peer()
        host.stop()
        writer.close()
        with pytest.raises(RuntimeError, match="closed"):
            writer.revoke(ana.id)


async def test_approval_and_rejection_survive_intervening_join_status_sweep(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If a join_status poll sweeps a waiting request after SQLite commits
    approval or rejection, commit_approve and commit_reject still complete so
    memory and disk never disagree."""
    saga_path = new_saga(tmp_path)
    identity = new_identity()
    wall = _WallClock()

    with open_host(saga_path, identity, wall_clock=wall) as (writer, host):
        ana = host.create_player("Ana", "player", PASSCODE)
        ch, pipe = await connect(host, identity.pin)
        pc_ok = Computer(identity.pin)
        assert (await pc_ok.redeem(ch, host.issue_invite(ana.id, ADDRESS), "Laptop"))[
            "status"
        ] == "waiting"
        id_ok = only_request(host).computer_id

        real_approve = writer.seats.approve_device

        def approve_then_sweep(*args: Any, **kwargs: Any) -> Any:
            device = real_approve(*args, **kwargs)
            wall.now += 2.0 * HOUR
            host.registry.join_status(pc_ok.saga_id, pc_ok.credential)
            return device

        monkeypatch.setattr(writer.seats, "approve_device", approve_then_sweep)
        host.approve_computer(id_ok)
        monkeypatch.undo()
        assert (await pc_ok.sign_in(ch))["type"] == "welcome"
        pipe.close_peer()

        ch2, pipe2 = await connect(host, identity.pin)
        pc_no = Computer(identity.pin)
        assert (await pc_no.redeem(ch2, host.issue_invite(ana.id, ADDRESS), "Tablet"))[
            "status"
        ] == "waiting"
        id_no = only_request(host).computer_id
        real_reject = writer.seats.reject_device

        def reject_then_sweep(*args: Any, **kwargs: Any) -> Any:
            seat_id = real_reject(*args, **kwargs)
            wall.now += 2.0 * HOUR
            host.registry.join_status(pc_no.saga_id, pc_no.credential)
            return seat_id

        monkeypatch.setattr(writer.seats, "reject_device", reject_then_sweep)
        host.reject_computer(id_no)
        monkeypatch.undo()
        pipe2.close_peer()


async def test_host_key_isolates_passcode_requests_and_refused_redeem_keeps_invite(
    tmp_path: Path,
) -> None:
    """Passcode requests under one host key survive reset requests and sign-ins
    under another host key, and a refused redeem (e.g. a revoked computer's
    credential) leaves the saved Invite unspent."""
    saga_path = new_saga(tmp_path)
    identity_a, identity_b = new_identity(), new_identity()

    with open_host(saga_path, identity_a) as (_, host):
        ana = host.create_player("Ana", "player", PASSCODE)
        ch_a, pipe_a = await connect(host, identity_a.pin)
        comp_a = await join(host, identity_a.pin, ana.id, ch_a)
        assert (await comp_a.request_reset(ch_a))["type"] == "reset_requested"
        comp_revoked = await join(host, identity_a.pin, ana.id, ch_a)
        with SeatAuthReader.open(saga_path) as auth:
            revoked_id = auth.saved_seats().devices[1].id
        host.revoke_computer(revoked_id)
        unused_invite = host.issue_invite(ana.id, ADDRESS)
        # Reusing a revoked credential fails on disk and leaves the Invite unspent.
        bad = await comp_revoked.redeem(ch_a, unused_invite, "Reused")
        assert bad["code"] == "invalid_invite"
        pipe_a.close_peer()

    with open_host(saga_path, identity_b) as (_, host):
        assert host.registry.pending_resets() == ()
        ch_b, pipe_b = await connect(host, identity_b.pin)
        comp_b = await join(host, identity_b.pin, ana.id, ch_b)
        assert (await comp_b.request_reset(ch_b))["type"] == "reset_requested"
        assert (await comp_b.sign_in(ch_b))["type"] == "welcome"
        pipe_b.close_peer()

    with open_host(saga_path, identity_a) as (_, host):
        assert host.registry.pending_resets() == (ana.id,)
        ch_a, pipe_a = await connect(host, identity_a.pin)
        fresh = Computer(identity_a.pin)
        assert (await fresh.redeem(ch_a, unused_invite, "FreshPC"))[
            "status"
        ] == "waiting"
        pipe_a.close_peer()
