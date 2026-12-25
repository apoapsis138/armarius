"""Saved Remote seats across host restarts, revocations, exports and Season Undo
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
    UndoSeason,
    WholeSaga,
)
from armarius.records import Character, Covenant
from armarius.remote import InviteError, Passcode, RemoteHost, decode_invite
from armarius.remote.identity import HostIdentity
from armarius.remote.limits import Limits
from armarius.store import LinkError, SagaReader, UnreadableSaga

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
                "fields": {"name": "Tytalus", "owner": ana.id},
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

    # Advance past 1h (join requests lapse) and 24h (remaining Invite lapses).
    wall.now += 24 * HOUR
    with open_host(saga_path, identity, wall_clock=wall) as (_, host):
        assert host.registry.pending_resets() == ()
        assert host.registry.join_requests() == ()
        ch, pipe = await connect(host, identity.pin)
        assert (await fresh_pc.status(ch))["status"] == "lapsed"
        assert (await rejected_pc.status(ch))["status"] == "lapsed"
        late = await Computer(identity.pin).redeem(ch, expiring_invite, "Late")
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

    with SagaReader.open(saga_path) as saga:
        saved = saga.saved_seats()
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


async def test_revoking_one_computer_blocks_its_queued_commands_while_other_continues(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Revoking one computer of a multi-computer Player refuses its queued
    Commands, closes its session, clears any reset request it sent, and
    refreshes remaining computers' admission in one transaction."""
    saga_path = new_saga(tmp_path)
    identity = new_identity()

    with open_host(saga_path, identity) as (writer, host):
        sg = host.create_player("SG", "storyguide", PASSCODE)
        ch_a, pipe_a, comp_a, ch_b, pipe_b, comp_b = await _sign_in_two(
            host, identity.pin, sg.id
        )
        with SagaReader.open(saga_path) as saga:
            id_a, id_b = [d.id for d in saga.saved_seats().devices]
        reset_ch, reset_pipe = await connect(host, identity.pin)
        assert (await comp_a.request_reset(reset_ch))["type"] == "reset_requested"
        reset_pipe.close_peer()

        entered, release = holding(writer)
        queued = threading.Event()
        real_submit = writer.submit

        def spy_submit(cmd: Any, **kwargs: Any) -> Any:
            fut = real_submit(cmd, **kwargs)
            if getattr(cmd.actor, "id", None) == sg.id:
                queued.set()
            return fut

        monkeypatch.setattr(writer, "submit", spy_submit)
        blocker = real_submit(
            Create(actor=Desk(), record=Covenant(id="", name="Hold"), words="Hold.")
        )
        assert entered.wait(5)
        await send_json(
            ch_a,
            {
                "type": "create",
                "request_id": "from-revoked",
                "kind": "covenant",
                "fields": {"name": "Blocked"},
                "words": "Should not land.",
                "as_role": "storyguide",
            },
        )
        assert queued.wait(5)
        host.revoke_computer(id_a)
        release.set()
        assert isinstance(blocker.result(5), Applied)
        monkeypatch.undo()
        assert host.registry.pending_resets() == ()

        while (ended := await recv_json(ch_a))["type"] != "error":
            assert ended["type"] in ("command_result", "view_update")
        assert ended["code"] == "revoked"

        await send_json(
            ch_b,
            {
                "type": "create",
                "request_id": "from-remaining",
                "kind": "covenant",
                "fields": {"name": "Durenmar"},
                "words": "Founded by remaining computer.",
                "as_role": "storyguide",
            },
        )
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
        assert "Durenmar" in names and "Blocked" not in names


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

        # Seed records referencing sg (storyguide_id) and ana (owner).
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

        # Reassign both records; now demotion and removal succeed.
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
        host.set_role(sg.id, "player")
        host.remove_player(ana.id)

        # Completing an in-flight sign-in after Player removal gets uniform refusal.
        await send_json(ch, {"type": "prove", "proof": "0" * 64})
        refused = await recv_json(ch)
        assert (refused["code"], refused["message"]) == (
            "unauthenticated",
            "Sign-in refused.",
        )
        pipe.close_peer()

        # Retired id cannot be reused, and records cannot be reassigned to removed/demoted ids.
        with pytest.raises(InviteError, match="cannot be reused"):
            host.add_player(ana.id, "player", PASSCODE)
        assert host.create_player("Ana Again", "player").id != ana.id
        for bad_actor, bad_record in (
            (Desk(), Covenant(id="", name="Bad2", storyguide_id=ana.id)),
            (Desk(), Character(id="", name="Bad3", owner=ana.id)),
            (Seat(sg.id), Covenant(id="", name="Bad", storyguide_id=sg.id)),
        ):
            res = writer.submit(
                Create(actor=bad_actor, record=bad_record, words="No.")
            ).result(5)
            assert isinstance(res, Refused)


async def test_season_undo_leaves_saved_seats_and_revocations_untouched(
    tmp_path: Path,
) -> None:
    """Seat writes never bump `change_counter` or trigger Undo confirmation /
    `LEFT_TO_HOST`, and Season Undo leaves seat tables untouched while refusing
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
                "type": "undo_season",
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

        # Snapshot naming a Player later removed refuses Undo instead of orphaning it.
        extra = host.create_player("Extra", "storyguide", PASSCODE)
        ex_ch, ex_pipe = await connect(host, identity.pin)
        await join(host, identity.pin, extra.id, ex_ch)
        ex_pipe.close_peer()
        with SagaReader.open(saga_path) as saga:
            ver = saga.get(Covenant, "cov-1").version
        assert isinstance(
            writer.submit(
                Put(
                    actor=Seat(extra.id),
                    read=RecordsRead({"cov-1": ver}),
                    record=Covenant(
                        id="cov-1", name="Durenmar", storyguide_id=extra.id
                    ),
                    words="Assigned.",
                )
            ).result(5),
            Applied,
        )
        with SagaReader.open(saga_path) as saga:
            ctr = saga.change_counter
        assert isinstance(
            writer.submit(AdvanceSeason(actor=Desk(), read=WholeSaga(ctr))).result(5),
            Applied,
        )
        with SagaReader.open(saga_path) as saga:
            ver2 = saga.get(Covenant, "cov-1").version
        assert isinstance(
            writer.submit(
                Put(
                    actor=Seat(extra.id),
                    read=RecordsRead({"cov-1": ver2}),
                    record=Covenant(id="cov-1", name="Durenmar"),
                    words="Cleared.",
                )
            ).result(5),
            Applied,
        )
        host.remove_player(extra.id)
        res = writer.submit(UndoSeason(actor=Desk())).result(5)
        assert isinstance(res, Refused) and res.reason == "invalid"


async def test_passcode_change_persists_across_restart_and_damaged_seat_fails_cleanly(
    tmp_path: Path,
) -> None:
    """A player's self-service passcode change persists across host restart and
    keeps their own connection alive; a damaged seat row fails host start
    cleanly without leaking threads."""
    saga_path = new_saga(tmp_path)
    identity = new_identity()

    with open_host(saga_path, identity) as (_, host):
        ana = host.create_player("Ana", "player", PASSCODE)
        ch, pipe = await connect(host, identity.pin)
        comp = await join(host, identity.pin, ana.id, ch)
        assert (await comp.sign_in(ch))["type"] == "welcome"
        changed = await comp.change_passcode(ch, Passcode.of(NEW_PASSCODE))
        assert changed == {"type": "passcode_changed", "request_id": "change"}
        await send_json(ch, {"type": "get_view", "request_id": "still-in"})
        assert (await recv_json(ch))["type"] == "view"
        pipe.close_peer()

    with open_host(saga_path, identity) as (_, host):
        ch, pipe = await connect(host, identity.pin)
        assert (await comp.sign_in(ch, PASSCODE))["code"] == "locked"
        pipe.close_peer()

    with open_host(saga_path, identity) as (_, host):
        ch, pipe = await connect(host, identity.pin)
        assert (await comp.sign_in(ch, NEW_PASSCODE))["type"] == "welcome"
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
        assert (await recv_json(ch_a))["code"] == "signed_out"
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
        with SagaReader.open(saga_path) as saga:
            id_a = next(d.id for d in saga.saved_seats().devices if not d.revoked)
        host.revoke_computer(id_a)
        assert (await recv_json(ch_a))["code"] == "revoked"
        pipe_a.close_peer()
        refused = writer.submit(
            Create(actor=Seat(sg.id), record=Covenant(id="", name="Ghost"), words="No.")
        ).result(5)
        assert isinstance(refused, Refused) and refused.reason == "revoked"
