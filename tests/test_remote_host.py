"""In-process Remote seat host at the Wire seam (ADR 0048,
docs/threat-model-remote-seats.md): TLS 1.3, fresh v6 Invites, Command
submission, seat view, and filtered event push."""

from __future__ import annotations

import asyncio
import base64
import json
import threading
from concurrent.futures import Future
from pathlib import Path
from typing import Any, cast

import aiohttp
import pytest
from conftest import INFO, writer_on
from seat_kit import (
    BRAVE,
    HEARD,
    LOOK,
    PASSCODE,
    edit_ana,
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    join,
    recv_answer,
    saga_path_fixture,  # noqa: F401
    seat_player,
    writer_fixture,  # noqa: F401
)
from seat_kit import connect as _connect
from seat_kit import join_and_sign_in as _join_and_sign_in
from seat_kit import recv_json as _recv_json
from seat_kit import recv_result as _recv_result
from seat_kit import send_json as _send_json

from armarius.commands import (
    Applied,
    ChangeEvent,
    Create,
    Desk,
    Put,
    RecordsRead,
    RollEvent,
    SingleWriter,
)
from armarius.records import Character, Covenant, Secret
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost, client_peer_key
from armarius.remote.invites import MIN_PASSCODE_LENGTH, pin_words
from armarius.remote.limits import Limits, RateLimiter
from armarius.remote.protocol import (
    PROTOCOL_VERSION,
)
from armarius.remote.secure import (
    CallableWire,
    ChannelClosed,
    ChannelError,
    SecureChannel,
)
from armarius.store import SagaReader, SagaStore

#: What a player says of a character they make.
NEW = {"owner": "ana", "play_state": "In Creation"}


async def test_threat_model_refusals_before_and_after_sign_in(
    host: RemoteHost,
    writer: SingleWriter,
    saga_path: Path,
    identity: ident.HostIdentity,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert len(pin_words(identity.pin).split()) == 6
    assert len(PASSCODE) >= MIN_PASSCODE_LENGTH

    # 1. Unauthenticated read and command, 5.x Invite, malformed, oversized.
    channel, pipe = await _connect(host, identity.pin)
    await _send_json(channel, {"type": "get_view", "request_id": "req-1"})
    assert (await _recv_json(channel))["code"] == "unauthenticated"
    await _send_json(
        channel,
        {
            "type": "create",
            "request_id": "req-2",
            "kind": "covenant",
            "fields": {"name": "Unauth"},
            "words": "No.",
            "as_role": "storyguide",
        },
    )
    assert (await _recv_json(channel))["code"] == "unauthenticated"

    for legacy in ("armarius://5.3/invite/abc", '{"v": 5, "code": "old"}', "old-token"):
        await _send_json(
            channel,
            {
                "type": "redeem_invite",
                "protocol": PROTOCOL_VERSION,
                "invite": legacy,
                "credential_hash": "11" * 32,
                "computer": "Study",
            },
        )
        reply = await _recv_json(channel)
        assert reply["type"] == "error"
        assert reply["code"] == "invalid_invite"
        assert "5.x" in reply["message"]

    await channel.send(b"{not valid json")
    assert (await _recv_json(channel))["code"] == "malformed"

    await channel.send(b"x" * 4097)
    assert (await _recv_json(channel))["code"] == "oversized"
    pipe.close_peer()

    # 2. Signed-in seat: stale version refusal, and revoked queued Command refusal.
    seat_ch, seat_pipe, welcome = await _join_and_sign_in(
        host, identity.pin, "ana", role="player"
    )
    assert welcome["seat_id"] == "ana"

    await _send_json(
        seat_ch,
        {
            "type": "put",
            "request_id": "req-stale",
            "kind": "character",
            "id": "ch-ana",
            "fields": {"name": "Tytalus Nova", "owner": "ana"},
            "read": {"ch-ana": 99},
            "words": "Renamed.",
            "as_role": "player",
        },
    )
    stale = await _recv_json(seat_ch)
    assert (stale["type"], stale["status"], stale["reason"]) == (
        "command_result",
        "refused",
        "stale",
    )

    # Revoked seat's queued Command never applies: hold the writer on a desk
    # Command, wait until the seat's Command is queued, revoke, release, and
    # verify the persisted saga contains only the desk's change.
    entered, release, queued_at_writer = (
        threading.Event(),
        threading.Event(),
        threading.Event(),
    )
    real_submit = writer.submit

    def spy_submit(cmd: Any, **kwargs: Any) -> Any:
        fut = real_submit(cmd, **kwargs)
        if getattr(cmd.actor, "id", None) == "ana":
            queued_at_writer.set()
        return fut

    monkeypatch.setattr(writer, "submit", spy_submit)

    def hold(_: ChangeEvent) -> None:
        entered.set()
        release.wait(5)

    writer.on_change(hold)
    blocker = real_submit(
        Create(actor=Desk(), record=Covenant(id="", name="Crintera"), words="Founded.")
    )
    assert entered.wait(5)
    await _send_json(
        seat_ch,
        {
            "type": "create",
            "request_id": "req-revoked",
            "kind": "character",
            "fields": {"name": "Blocked Magus", **NEW},
            "words": "Joined.",
            "as_role": "player",
        },
    )
    assert queued_at_writer.wait(5)
    host.revoke_seat("ana")
    release.set()
    assert isinstance(blocker.result(5), Applied)
    writer.off_change(hold)
    monkeypatch.undo()
    assert isinstance(
        writer.submit(
            Create(actor=Desk(), record=Covenant(id="", name="Drain"), words="Drain.")
        ).result(5),
        Applied,
    )
    with SagaReader.open(saga_path) as saga:
        assert "Blocked Magus" not in [s.record.name for s in saga.find(Character)]
        assert (saga.change_counter, len(saga.diary())) == (3, 3)
    seat_pipe.close_peer()


async def test_seat_create_put_cast_switch_and_season_commands_over_wire(
    host: RemoteHost, identity: ident.HostIdentity
) -> None:
    ana_ch, ana_pipe, _ = await _join_and_sign_in(
        host, identity.pin, "ana", role="player"
    )
    sg_ch, sg_pipe, _ = await _join_and_sign_in(
        host, identity.pin, "sg", role="storyguide"
    )

    await _send_json(
        ana_ch,
        {
            "type": "create",
            "request_id": "c1",
            "kind": "character",
            "fields": {"name": "Trianoma", **NEW},
            "words": "Joined.",
            "as_role": "player",
        },
    )
    created = await _recv_result(ana_ch, "c1")
    assert created["status"] == "applied"
    new_id = created["created_id"]
    assert isinstance(new_id, str) and new_id.startswith("character-")

    await _send_json(
        ana_ch,
        {
            "type": "put",
            "request_id": "p1",
            "kind": "character",
            "id": new_id,
            "fields": {"name": "Trianoma the Wise", **NEW},
            "read": {new_id: created["change_counter"]},
            "words": "Renamed.",
            "as_role": "player",
        },
    )
    put_res = await _recv_result(ana_ch, "p1")
    assert put_res["status"] == "applied"
    while True:
        try:
            await asyncio.wait_for(sg_ch.receive(), timeout=0.05)
        except TimeoutError:
            break

    await _send_json(
        ana_ch,
        {
            "type": "cast_spell",
            "request_id": "cast1",
            "character_id": "ch-ana",
            "spell_id": "spell_pilum_of_fire",
            "read": {"ch-ana": 1},
            "realm": "mundane",
            "aura": 0,
            "mode": "simple",
            "botch_adjustment": 0,
            "cant_botch": False,
            "within_focus": False,
            "as_role": "player",
        },
    )
    cast_msg = await _recv_result(ana_ch, "cast1")
    assert cast_msg["status"] == "applied"
    assert len(cast_msg["rolls"]) == 1
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(sg_ch.receive(), timeout=0.15)

    await _send_json(
        sg_ch,
        {
            "type": "switch_rule",
            "request_id": "sw1",
            "key": "magical_focus",
            "on": False,
            "as_role": "storyguide",
        },
    )
    sw_msg = await _recv_result(sg_ch, "sw1")
    assert sw_msg["status"] == "applied"

    await _send_json(
        sg_ch,
        {
            "type": "advance_season",
            "request_id": "adv1",
            "change_counter": sw_msg["change_counter"],
            "own_dice": True,
            "as_role": "storyguide",
        },
    )
    adv_msg = await _recv_result(sg_ch, "adv1")
    assert adv_msg["status"] == "applied"
    summer = {"year": 1220, "month": 6, "day": 1, "night": False}
    (worked,) = adv_msg["move"].pop("worked")
    assert worked["words"].startswith("Tytalus spent Spring 1220 in Exposure")
    assert adv_msg["move"] == {
        "reached": summer,
        "stopped": "target",
        "why": "Summer 1220 has begun.",
        "rolled_for": None,
    }
    counter = adv_msg["change_counter"]
    later, april = {**summer, "day": 9, "night": True}, {**summer, "month": 4}
    for kind, aimed, reached in (
        ("advance", {"target": later}, later),
        ("set_date", {"target": april}, april),
        ("run_downtime", {"season": "Summer", "year": 1220}, summer),
    ):
        asked = {
            "type": kind,
            "request_id": kind,
            "change_counter": counter,
            **aimed,
        }
        await _send_json(ana_ch, {**asked, "as_role": "player"})
        refused = await _recv_result(ana_ch, kind)
        assert (refused["status"], refused["reason"]) == ("refused", "not permitted")
        own = {} if kind == "set_date" else {"own_dice": True}
        await _send_json(sg_ch, {**asked, **own, "as_role": "storyguide"})
        moved = await _recv_result(sg_ch, kind)
        assert (moved["status"], moved["move"]["reached"]) == ("applied", reached)
        counter = moved["change_counter"]

    await _send_json(
        sg_ch,
        {"type": "undo_advance", "request_id": "undo1", "as_role": "storyguide"},
    )
    assert (await _recv_result(sg_ch, "undo1"))["status"] == "applied"

    ana_pipe.close_peer()
    sg_pipe.close_peer()


#: A magus whose voting sigil a companion is said to hold.
SIGIL_LENT = {
    "kind": "character",
    "fields": {"name": "A magus", "type": "magus", "sigil_holder_id": "ch-ana"},
    "read": {"ch-ana": 2},
    "words": "Set.",
    "as_role": "storyguide",
}


#: Said of a character still In Creation, which no edit can do.
PUT_IN_PLAY = {
    "type": "put",
    "id": "ch-ana",
    "fields": {"name": "Ana", "play_state": "In Play"},
}


#: A move of the date, asked for before the saga last changed.
DOWNTIME = {"change_counter": 0, "season": "Winter", "year": 1220}
ON_A_DAY = {"change_counter": 0, "target": {"year": 1220, "month": 4, "day": 1}}


#: A creation spend from a budget there isn't.
SPEND_NONE = {
    "type": "spend_creation_xp",
    "budget": "stage_none",
    "target": "ab_swim",
    "amount": 5,
}


#: A table saved for a budget there isn't.
SET_NONE = {
    "type": "set_creation_xp",
    "budget": "stage_none",
    "spends": [{"target": "ab_swim", "amount": 5}],
}


#: Lab seasons in a year of no budget.
WORK_NONE = {
    "type": "declare_lab_seasons",
    "budget": "stage_none",
    "age": 26,
    "seasons": 1,
}


#: A spell there isn't, from no budget.
LEARN_NONE = {
    "type": "take_starting_spell",
    "budget": "stage_none",
    "spell": "spell_none",
}


#: A Condition nobody has.
DAZED = {"condition_id": "none"}


#: A Calendar entry no player may learn the id of.
A_CLOSED_DAY = {
    "type": "add_calendar_entry",
    "name": "Midsummer",
    "recurrence": {"recurs": "yearly", "month": 6, "day": 24},
    "day_kind": "evil_day",
}


#: The roll that a request `r1` made for Ana's character.
ROLL_AGAIN = {
    "type": "get_latest_roll",
    "character_id": "ch-ana",
    "roll_request_id": "r1",
    "as_role": "storyguide",
}


async def test_a_seat_whose_role_changed_or_ended_isnt_told_what_it_asked_before(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A roll's lines, why Confidence or a sigil's holder is refused and how a
    creation stands say what is on a character its new role may not read."""
    edit_ana(writer, saga_path, play_state="In Creation")
    sg_ch, sg_pipe, computer, _ = await seat_player(
        host, identity.pin, "sg2", "storyguide"
    )

    async def quiet() -> None:
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(sg_ch.receive(), timeout=0.15)

    # Made, refused and asked about, each answered just as the role changes.
    look, sg = {**LOOK, "read": {"ch-ana": 2}}, {"as_role": "storyguide"}
    asked, question = {**look, **sg}, {"type": "base_botch_dice", "roll": look, **sg}
    of_ana = {name: asked[name] for name in ("character_id", "read", "as_role")}
    spend = {"type": "spend_confidence", "roll_id": "none", "points": 1}
    award = {"type": "award_confidence", "points": 1, "difficult_task": 1, "bonus": 1}
    for method, message in (
        ("submit", asked),
        ("submit", {**asked, "specialty": True}),
        ("submit", {**of_ana, **spend}),
        ("submit", ROLL_AGAIN),
        ("submit", {**of_ana, **award}),
        ("submit", {**of_ana, "type": "raise_confidence_score", "note": " "}),
        ("submit", {**of_ana, "type": "add_condition", "name": "Blinded"}),
        ("submit", {**of_ana, **DAZED, "type": "edit_condition", "name": "Dazed"}),
        ("submit", {**of_ana, **DAZED, "type": "delete_condition"}),
        ("submit", {**sg, "type": "switch_rule", "key": "magical_focus", "on": True}),
        ("submit", {**sg, "type": "advance_season", "change_counter": 0}),
        ("submit", {**sg, **DOWNTIME, "type": "run_downtime"}),
        ("submit", {**sg, **ON_A_DAY, "type": "advance"}),
        ("submit", {**sg, **ON_A_DAY, "type": "set_date"}),
        ("submit", {**sg, "type": "undo_advance"}),
        ("base_botch_dice", question),
        *(
            asking
            for roll in ({**each, "read": look["read"]} for each in (BRAVE, HEARD))
            for asking in (
                ("submit", {**roll, **sg}),
                ("base_botch_dice", {**question, "roll": roll}),
            )
        ),
        ("creation_checklist", {**of_ana, "type": "creation_checklist"}),
        ("submit", {**of_ana, "scores": {"stamina": 0}, "type": "buy_characteristics"}),
        ("submit", {**of_ana, "type": "choose_house", "house": None, "picks": []}),
        ("submit", {**of_ana, "type": "choose_mythic_kind", "kind": None}),
        ("submit", {**of_ana, **SPEND_NONE}),
        ("submit", {**of_ana, **SET_NONE}),
        ("submit", {**of_ana, **LEARN_NONE}),
        ("submit", {**of_ana, **WORK_NONE}),
        ("submit", {**of_ana, "line": 0, "type": "refund_creation_xp"}),
        ("submit", {**of_ana, "type": "change_virtues_and_flaws"}),
        (
            "submit",
            {
                **of_ana,
                "type": "rename_ability",
                "target": "ab_a",
                "detail": "",
                "to": "b",
            },
        ),
        ("submit", {**of_ana, "type": "drop_virtue_or_flaw", "copy_id": "none"}),
        ("submit", {**SIGIL_LENT, "type": "create"}),
        ("submit", {**SIGIL_LENT, **PUT_IN_PLAY}),
        ("submit", {**of_ana, "type": "finish_creation"}),
        ("submit", {**of_ana, "type": "finish_creation"}),
        ("submit", {**sg, **A_CLOSED_DAY}),
    ):
        with monkeypatch.context() as patched:
            answer = getattr(writer, method)

            def demoted(*args: Any, answer: Any = answer, **kwargs: Any) -> Any:
                answered = answer(*args, **kwargs)
                if isinstance(answered, Future):
                    cast("Future[Any]", answered).result(5)
                host.set_role("sg2", "player")
                return answered

            patched.setattr(writer, method, demoted)
            await _send_json(sg_ch, {**message, "request_id": "r1"})
            # Finishing changes the character, which is pushed before the role is.
            while "role" not in (pushed := await _recv_json(sg_ch)):
                assert pushed["type"] == "view_update"
            assert (pushed["type"], pushed["role"]) == ("view_update", "player")
            await quiet()
        host.set_role("sg2", "storyguide")
        assert (await _recv_json(sg_ch))["role"] == "storyguide"

    # Closed to questions before the writer's open transaction is waited for.
    revoke, still_open = writer.revoke, list[bool]()

    def waits(seat_id: str) -> None:
        still_open.append(
            host.registry.join_status(computer.saga_id, computer.credential).state
            == "approved"
        )
        revoke(seat_id)

    monkeypatch.setattr(writer, "revoke", waits)
    audit, closed = tmp_path / "audit.jsonl", threading.Event()
    monkeypatch.setattr(host, "_audit_path", audit)

    def end(_: RollEvent) -> None:
        host.revoke_seat("sg2")
        closed.wait(5)

    writer.on_roll(end)
    # The character finished is one version on.
    await _send_json(sg_ch, {**asked, "read": {"ch-ana": 3}, "request_id": "r2"})
    assert (await _recv_json(sg_ch))["code"] == "revoked"
    with pytest.raises(ChannelClosed):
        await sg_ch.receive()
    assert still_open == [False]
    closed.set()
    # The roll was made, so it is in the audit log though nobody was told.
    writer.close()
    events = [json.loads(line) for line in audit.read_text("utf-8").splitlines()]
    assert [e["outcome"] for e in events if e["event"] == "roll_ability"] == ["applied"]
    sg_pipe.close_peer()


async def test_pushed_change_events_reach_only_seats_that_can_read_them(
    host: RemoteHost, writer: SingleWriter, identity: ident.HostIdentity
) -> None:
    ana_ch, ana_pipe, _ = await _join_and_sign_in(
        host, identity.pin, "ana", role="player"
    )
    sg_ch, sg_pipe, _ = await _join_and_sign_in(
        host, identity.pin, "sg", role="storyguide"
    )

    await _send_json(
        sg_ch,
        {
            "type": "put",
            "request_id": "hid1",
            "kind": "covenant",
            "id": "cov-hidden",
            "fields": {
                "name": "Secret Covenant II",
                "known": False,
                "storyguide_id": "sg",
            },
            "read": {"cov-hidden": 1},
            "words": "Hidden edit.",
            "as_role": "storyguide",
        },
    )
    seen_sg = [await _recv_json(sg_ch), await _recv_json(sg_ch)]
    sg_push = next(m for m in seen_sg if m["type"] == "view_update")
    assert any(
        r["fields"]["name"] == "Secret Covenant II" for r in sg_push["view"]["records"]
    )

    # Ana receives no push for a hidden record they cannot read.
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(ana_ch.receive(), timeout=0.2)

    # Host edits Ana's character: Ana receives the update, still without hidden secrets.
    res2 = writer.submit(
        Put(
            actor=Desk(),
            read=RecordsRead({"ch-ana": 1}),
            record=Character(
                id="ch-ana",
                name="Tytalus Updated",
                owner="ana",
                covenant_id="cov-1",
                secrets=(Secret(id="s-1", title="Plot", text="Hidden."),),
                private_notes="Ana's note.",
            ),
            words="Renamed.",
        )
    ).result(5)
    assert isinstance(res2, Applied)

    ana_push = await _recv_json(ana_ch)
    assert ana_push["type"] == "view_update"
    raw_text = json.dumps(ana_push)
    assert "Tytalus Updated" in raw_text
    assert "Secret Covenant" not in raw_text
    assert "Hidden." not in raw_text

    ana_pipe.close_peer()
    sg_pipe.close_peer()


async def test_role_change_pushes_new_view_and_another_computer_ends_nothing(
    host: RemoteHost,
    saga_path: Path,
    identity: ident.HostIdentity,
) -> None:
    ana_ch, ana_pipe, _ = await _join_and_sign_in(
        host, identity.pin, "ana", role="player"
    )

    # set_role pushes the storyguide view first; an in-flight Put built
    # from the player view (as_role="player") is still refused as stale and
    # never wipes ch-ana's hidden secrets.
    host.set_role("ana", "storyguide")
    update = await _recv_json(ana_ch)
    assert update["type"] == "view_update"
    assert update["role"] == "storyguide"
    assert "Hidden." in json.dumps(update["view"])

    await _send_json(
        ana_ch,
        {
            "type": "put",
            "request_id": "race-role",
            "kind": "character",
            "id": "ch-ana",
            "fields": {"name": "Tytalus Race", "owner": "ana", "covenant_id": "cov-1"},
            "read": {"ch-ana": 1},
            "words": "Stale player edit.",
            "as_role": "player",
        },
    )
    race_res = await _recv_result(ana_ch, "race-role")
    assert race_res["status"] == "refused"
    assert race_res["reason"] == "stale"
    with SagaReader.open(saga_path) as saga:
        assert len(saga.get(Character, "ch-ana").record.secrets) == 1
        assert saga.get(Character, "ch-ana").record.name == "Tytalus"

    _ = await _recv_json(ana_ch)

    # Letting in another computer of Ana's ends nothing at the first.
    new_ch, new_pipe = await _connect(host, identity.pin)
    second = await join(host, identity.pin, "ana", new_ch)
    assert (await second.sign_in(new_ch))["role"] == "storyguide"
    await _send_json(ana_ch, {"type": "get_view", "request_id": "still"})
    assert (await _recv_json(ana_ch))["type"] == "view"

    ana_pipe.close_peer()
    new_pipe.close_peer()


async def test_picture_serving_and_read_only_saga_never_leak_secrets_or_paths(
    tmp_path: Path, identity: ident.HostIdentity
) -> None:
    path = tmp_path / "SecretSaga.armarius"
    large_png = b"\x89PNG\r\n\x1a\n" + b"\x42" * 80_000
    with SagaStore.create(path, INFO) as saga, saga.write() as tx:
        shown = tx.keep_picture("portraits", large_png)
        hidden = tx.keep_picture("portraits", b"\x89PNG\r\n\x1a\nhidden")
        tx.put(Character(id="ch-ana", name="Tytalus", owner="ana", portrait=shown))
        tx.put(Character(id="ch-spy", name="Spy", known=False, portrait=hidden))
        tx.write_diary("", "Started.")

    audit_path = tmp_path / "audit.jsonl"
    with writer_on(path) as writer:
        remote = RemoteHost(
            writer=writer, saga_path=path, identity=identity, audit_path=audit_path
        )
        try:
            ch, pipe, ana, _ = await seat_player(
                remote, identity.pin, "ana", role="player"
            )
            await _send_json(
                ch, {"type": "get_picture", "request_id": "pic1", "name": shown}
            )
            pic = await _recv_json(ch)
            assert pic["type"] == "picture"
            assert base64.b64decode(pic["data_b64"]) == large_png

            await _send_json(
                ch, {"type": "get_picture", "request_id": "pic2", "name": hidden}
            )
            hidden_reply = await _recv_json(ch)
            await _send_json(
                ch,
                {
                    "type": "get_picture",
                    "request_id": "pic3",
                    "name": "0" * 64 + ".png",
                },
            )
            missing_reply = await _recv_json(ch)
            assert hidden_reply["type"] == missing_reply["type"] == "picture_error"
            assert hidden_reply["message"] == missing_reply["message"]

            audit_text = audit_path.read_text(encoding="utf-8")
            assert (
                '"event":"sign_in"' in audit_text
                and PASSCODE not in audit_text
                and "SecretSaga" not in audit_text
            )
            pipe.close_peer()
        finally:
            remote.stop()

    path.chmod(0o444)
    try:
        with writer_on(path) as ro_writer:
            ro_remote = RemoteHost(writer=ro_writer, saga_path=path, identity=identity)
            try:
                ro_ch, ro_pipe = await _connect(ro_remote, identity.pin)
                assert (await ana.sign_in(ro_ch))["type"] == "welcome"
                await _send_json(
                    ro_ch,
                    {
                        "type": "create",
                        "request_id": "ro1",
                        "kind": "character",
                        "fields": {"name": "Blocked", **NEW},
                        "words": "Should fail.",
                        "as_role": "player",
                    },
                )
                ro_res = await _recv_result(ro_ch, "ro1")
                assert (ro_res["status"], ro_res["reason"]) == ("refused", "invalid")
                assert (
                    "SecretSaga" not in ro_res["words"]
                    and "readonly" not in ro_res["words"].lower()
                )
                ro_pipe.close_peer()
            finally:
                ro_remote.stop()
    finally:
        path.chmod(0o666)


async def test_abuse_limits_peer_key_and_loopback_websocket_over_wire(
    writer: SingleWriter, saga_path: Path, identity: ident.HostIdentity
) -> None:
    assert client_peer_key("127.0.0.1", "10.0.0.1, 203.0.113.7") == "203.0.113.7"
    assert (
        client_peer_key("127.0.0.1", "2001:db8:abcd:1234::5678")
        == "2001:db8:abcd:1234::/64"
    )
    # The header is the other computer's own words, and the key is logged.
    assert client_peer_key("198.51.100.4", "1.2.3.4, x\x1b[2Jy") == "198.51.100.4"

    remote = RemoteHost(
        writer=writer,
        saga_path=saga_path,
        identity=identity,
        limits=Limits(
            max_strikes=2,
            max_message=4096,
            max_connections=3,
            max_per_address=2,
            max_creates_per_window=1,
        ),
        max_in_flight=1,
    )
    try:
        with pytest.raises(ValueError, match="loopback"):
            remote.start_websocket(host="0.0.0.0")

        # Exercise max_in_flight cap on a signed-in seat while the writer is held.
        seat_ch, seat_pipe, _ = await _join_and_sign_in(
            remote, identity.pin, "ana", role="player"
        )
        entered, release = threading.Event(), threading.Event()

        def hold(_: ChangeEvent) -> None:
            entered.set()
            release.wait(5)

        writer.on_change(hold)
        blocker = writer.submit(
            Create(actor=Desk(), record=Covenant(id="", name="Hold"), words="Hold.")
        )
        assert entered.wait(5)
        await _send_json(
            seat_ch,
            {
                "type": "create",
                "request_id": "inflight-1",
                "kind": "character",
                "fields": {"name": "One", **NEW},
                "words": "One.",
                "as_role": "player",
            },
        )
        await _send_json(
            seat_ch,
            {
                "type": "create",
                "request_id": "inflight-2",
                "kind": "character",
                "fields": {"name": "Two", **NEW},
                "words": "Two.",
                "as_role": "player",
            },
        )
        rate_err = await _recv_json(seat_ch)
        assert (rate_err["type"], rate_err["code"], rate_err["request_id"]) == (
            "error",
            "rate_limited",
            "inflight-2",
        )
        release.set()
        writer.off_change(hold)
        assert isinstance(blocker.result(5), Applied)
        assert (await _recv_result(seat_ch, "inflight-1"))["status"] == "applied"

        # Second create in the same window hits max_creates_per_window.
        await _send_json(
            seat_ch,
            {
                "type": "create",
                "request_id": "cap-2",
                "kind": "character",
                "fields": {"name": "OverCap", **NEW},
                "words": "Over cap.",
                "as_role": "player",
            },
        )
        cap_err = await recv_answer(seat_ch)
        assert (cap_err["type"], cap_err["code"], cap_err["request_id"]) == (
            "error",
            "rate_limited",
            "cap-2",
        )
        seat_pipe.close_peer()

        # Real WebSocket listener on 127.0.0.1 carrying pinned TLS 1.3 over Wire.
        port = remote.start_websocket(host="127.0.0.1", port=0)
        async with (
            aiohttp.ClientSession() as client,
            client.ws_connect(f"http://127.0.0.1:{port}/ws") as ws,
        ):

            async def _recv() -> bytes:
                msg = await ws.receive()
                if msg.type is aiohttp.WSMsgType.BINARY:
                    return bytes(msg.data)
                raise ChannelClosed("closed")

            wire = CallableWire(send=ws.send_bytes, receive=_recv)
            channel = await SecureChannel.connect(wire, identity.pin)
            assert channel.version() == "TLSv1.3"
            await channel.send(b"{bad1")
            assert (await _recv_json(channel))["code"] == "malformed"
            await channel.send(b"{bad2")
            assert (await _recv_json(channel))["code"] == "malformed"
            with pytest.raises(ChannelError):
                await asyncio.wait_for(channel.receive(), timeout=2)
    finally:
        remote.stop()


async def test_connection_gate_message_rate_limit_and_open_saga_close(
    saga_path: Path, identity: ident.HostIdentity
) -> None:
    from armarius.gui.open_saga import OpenSaga

    open_saga = OpenSaga(saga_path)
    remote = RemoteHost(
        writer=open_saga.writer,
        saga_path=saga_path,
        identity=identity,
        limits=Limits(
            max_connections=3,
            max_per_address=1,
            messages_per_window=2,
            max_strikes=10,
        ),
    )
    open_saga.on_close(remote.stop)
    try:
        ch1, pipe1 = await _connect(remote, identity.pin, peer="203.0.113.9")
        # Second connection from the same address is dropped by ConnectionGate.
        with pytest.raises((ChannelError, TimeoutError)):
            await asyncio.wait_for(
                _connect(remote, identity.pin, peer="203.0.113.9"), timeout=1.0
            )

        # Third message in the same window hits messages_per_window.
        await _send_json(ch1, {"type": "get_view", "request_id": "m1"})
        assert (await _recv_json(ch1))["code"] == "unauthenticated"
        await _send_json(ch1, {"type": "get_view", "request_id": "m2"})
        assert (await _recv_json(ch1))["code"] == "unauthenticated"
        await _send_json(ch1, {"type": "get_view", "request_id": "m3"})
        rate_msg = await _recv_json(ch1)
        assert rate_msg["code"] == "rate_limited"
        assert "Too many messages" in rate_msg["message"]
        pipe1.close_peer()
    finally:
        open_saga.close()

    assert not remote._thread.is_alive()


async def test_a_storyguides_seat_says_who_was_away_only_so_often_in_a_while(
    host: RemoteHost,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(host, "_create_limiter", RateLimiter(1, 60))
    channel, _, _ = await _join_and_sign_in(host, identity.pin, "sg", role="storyguide")
    who = [{"character_id": "ch-ana", "instead_of": 0}]
    asked = {"type": "days_away", "request_id": "r", "as_role": "storyguide"}
    asked |= {"season": "Spring", "year": 1220, "days": 40, "who": who}
    await _send_json(channel, asked)
    assert (await recv_answer(channel))["status"] == "applied"
    await _send_json(channel, asked)
    assert (await recv_answer(channel))["code"] == "rate_limited"
    with SagaReader.open(saga_path) as saga:
        (plan,) = saga.season_plans(character_id="ch-ana")
    assert plan.record.days_away == 40


async def test_a_seat_makes_only_so_many_plans_in_a_while(
    host: RemoteHost,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(host, "_create_limiter", RateLimiter(1, 60))
    channel, _, _ = await _join_and_sign_in(host, identity.pin, "ana")
    with SagaReader.open(saga_path) as saga:
        read = dict(saga.versions(["ch-ana"]))
        year = saga.info().date.year + 1

    async def planned(season: str, **said: Any) -> dict[str, Any]:
        subjects = [{"ability_id": "ab_awareness"}]
        asked = {"type": "plan_season", "request_id": "r", "as_role": "player"}
        asked |= {"character_id": "ch-ana", "read": read, "year": year}
        asked |= {"season": season}
        asked |= {"activity": {"name": "exposure", "subjects": subjects}}
        await _send_json(channel, asked | said)
        return await recv_answer(channel)

    assert (await planned("Spring"))["status"] == "applied"
    assert (await planned("Summer"))["code"] == "rate_limited"
    ruled = {"type": "plan_season_ruled", "days_away": 1, "work_excused": False}
    assert (await planned("Summer", **ruled))["code"] == "rate_limited"
    with SagaReader.open(saga_path) as saga:
        made = [
            stored.record
            for stored in saga.season_plans()
            if stored.record.year == year
        ]
    assert [each.season for each in made] == ["Spring"]
