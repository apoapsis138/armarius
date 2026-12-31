"""Rolls, base botch dice, Confidence and claimed circumstances over the
Remote seat Wire seam (docs/threat-model-remote-seats.md)."""

from __future__ import annotations

import asyncio
import json
import threading
from pathlib import Path
from typing import Any

import pytest
from conftest import made_up_pack, saga_snapshot, write_content_pack, writer_on
from seat_kit import (
    BRAVE,
    HEARD,
    LOOK,
    connect,
    edit_ana,
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    join_and_sign_in,
    place_ana,
    recv_answer,
    recv_json,
    saga_path_fixture,  # noqa: F401
    seat_player,
    send_json,
    writer_fixture,  # noqa: F401
)

from armarius.catalog import (
    load_definitive_edition,
    read_pack,
    source_entries,
)
from armarius.commands import (
    AddEmptySource,
    AddPlace,
    AddSource,
    Applied,
    ChooseHouse,
    Create,
    Desk,
    RecordsRead,
    RevealPlace,
    RollEvent,
    SingleWriter,
    SwitchRule,
)
from armarius.records import (
    Aura,
    Character,
    Chosen,
    Covenant,
    Grant,
    Place,
    TakenEntry,
)
from armarius.remote import identity as ident
from armarius.remote.client import decode_server_message, parse_remote_view
from armarius.remote.host import RemoteHost
from armarius.remote.limits import Limits
from armarius.remote.protocol import BotchDiceMsg, ChecklistMsg, CommandAppliedMsg
from armarius.remote.secure import SecureChannel
from armarius.seats import FIELDS, Field, Role
from armarius.store import SagaReader
from armarius.store.boundary import adapter


async def test_ability_roll_and_its_base_botch_dice_over_wire(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    audit = tmp_path / "audit.jsonl"
    monkeypatch.setattr(host, "_audit_path", audit)
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")

    async def ask(message: dict[str, Any]) -> dict[str, Any]:
        await send_json(ana_ch, message)
        return await recv_json(ana_ch)

    def question(request_id: str, **changed: Any) -> dict[str, Any]:
        return {
            "type": "base_botch_dice",
            "request_id": request_id,
            "roll": {**LOOK, **changed},
            "as_role": "player",
        }

    base = await ask(question("q1"))
    assert (base["type"], base["request_id"]) == ("botch_dice", "q1")
    assert base["can_botch"] is True
    lines = [(line["label"], line["amount"], line["page"]) for line in base["lines"]]
    assert lines == [("Base botch die", 1, 7), ("No Awareness", 3, 157)]

    rolled = await ask(
        {**LOOK, "request_id": "r1", "as_role": "player", "cant_botch": True}
    )
    assert (rolled["request_id"], rolled["status"]) == ("r1", "applied")
    (made,) = rolled["rolls"]
    assert made["botch_dice"] == base["lines"]
    assert (made["cant_botch"], made["botches"]) == (True, 0)
    assert [line["page"] for line in made["lines"]] == [158, 161]
    assert (
        made["ease_factor"]["label"],
        made["ease_factor"]["amount"],
        made["ease_factor"]["page"],
    ) == ("Ease Factor (Average)", 9, 8)
    assert made["margin"] == made["total"] - 9
    assert made["met"] == (made["margin"] >= 0)
    # A saved id the catalog lacks could be anything, so it isn't sent.
    assert "vf_from_elsewhere" not in json.dumps([base, rolled])

    # A character Ana can't roll for, and one that isn't there, alike.
    for character_id in ("cov-hidden", "nobody"):
        refused = await ask(
            question("q2", character_id=character_id, read={character_id: 1})
        )
        assert (refused["type"], refused["reason"], refused["words"]) == (
            "botch_dice_refused",
            "not permitted",
            "A player may not make that change.",
        )
    stale = await ask({**question("q3"), "as_role": "storyguide"})
    assert (stale["type"], stale["reason"]) == ("botch_dice_refused", "stale")
    assert (await recv_json(ana_ch))["type"] == "view_update"

    # With stress dice switched off (DE p. 524) the answer says what was thrown.
    assert made["stress_switched_off"] is False
    switch = SwitchRule(actor=Desk(), key="stress_dice", on=False)
    assert isinstance(
        await asyncio.to_thread(writer.submit(switch).result, 10), Applied
    )
    assert (await recv_json(ana_ch))["type"] == "view_update"
    assert (await ask(question("q5")))["can_botch"] is False
    rolled = await ask({**LOOK, "request_id": "r5", "as_role": "player"})
    (made,) = rolled["rolls"]
    assert (made["mode"], made["stress_switched_off"]) == ("simple", True)

    # Refused before the writer or the reader is asked anything.
    monkeypatch.setattr(host, "_limits", Limits(max_message=4096, max_strikes=99))
    for bad in (
        {"botch_adjustment": 101},
        {"botch_adjustment": -101},
        {"ease_factor": 1001},
        {"ease_factor": -1001},
        {"cant_botch": "no"},
        {"characteristic": "encumbrance"},
        {"realm": "mundane"},
        {"total": 30},
    ):
        roll = {**LOOK, **bad, "request_id": "r4", "as_role": "player"}
        for message in (question("q4", **bad), roll):
            malformed = await ask(message)
            assert (malformed["type"], malformed["code"]) == ("error", "malformed")

    events = [json.loads(line) for line in audit.read_text("utf-8").splitlines()]
    assert [e["outcome"] for e in events if e["event"] == "roll_ability"] == [
        "applied"
    ] * 2
    ana_pipe.close_peer()


async def test_personality_and_reputation_rolls_over_wire(
    host: RemoteHost,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")

    async def ask(roll: dict[str, Any], **changed: Any) -> list[dict[str, Any]]:
        answers: list[dict[str, Any]] = []
        chosen = {**roll, **changed}
        envelope = {"request_id": "r1", "as_role": "player"}
        for message in (
            {**chosen, **envelope},
            {"type": "base_botch_dice", "roll": chosen, **envelope},
        ):
            await send_json(ana_ch, message)
            answers.append(await recv_json(ana_ch))
        return answers

    rolled, base = await ask(HEARD, cant_botch=True)
    (made,) = rolled["rolls"]
    assert [
        (line["label"], line["amount"], line["page"]) for line in made["lines"]
    ] == [("Reputation: Dragons", 3, 28)]
    assert (made["ease_factor"]["label"], made["ease_factor"]["page"]) == (
        "Ease Factor (Same town)",
        29,
    )
    assert (made["mode"], made["met"], made["margin"]) == (
        "stress",
        made["total"] >= 6,
        made["total"] - 6,
    )
    assert made["botch_dice"] == base["lines"]
    assert [line["label"] for line in base["lines"]] == ["Base botch die"]

    for answer in await ask(HEARD, step=3):
        assert (answer["reason"], answer["words"]) == (
            "invalid",
            "A Local Reputation has no distance at Ease Factor 3.",
        )
    dared, _ = await ask(BRAVE)
    (made,) = dared["rolls"]
    assert [(line["label"], line["amount"]) for line in made["lines"]] == [
        ("Personality Trait: Brave", 3)
    ]
    assert (made["ease_factor"]["amount"], made["ease_factor"]["page"]) == (6, 28)
    for answer in await ask(BRAVE, ease_factor=7):
        assert answer["words"] == "A Personality roll has no Ease Factor 7."
    monkeypatch.setattr(host, "_limits", Limits(max_message=4096, max_strikes=99))
    # Its die and its place aren't the asker's to choose.
    for bad in (
        {"step": 1001},
        {"content": ""},
        {"given_by": {"id": "vf_x", "detail": "untold"}},
        {"reputation_type": "Not Plain"},
        {"mode": "simple"},
        {"aura": 0},
        {"botch_adjustment": 101},
    ):
        for answer in await ask(HEARD, **bad):
            assert (answer["type"], answer["code"]) == ("error", "malformed")
    for bad in ({"ease_factor": 1001}, {"trait": ""}, {"mode": "simple"}, {"aura": 0}):
        for answer in await ask(BRAVE, **bad):
            assert (answer["type"], answer["code"]) == ("error", "malformed")
    # A Trait past 6 either way never reaches the writer, and one of 6 does.
    kept = {
        "type": "put",
        "request_id": "p1",
        "kind": "character",
        "id": "ch-ana",
        "read": {"ch-ana": 1},
        "words": "Changed.",
        "as_role": "player",
    }

    def saved() -> tuple[object, ...]:
        with SagaReader.open(saga_path) as saga:
            return saga.change_counter, saga.get(Character, "ch-ana"), saga.diary()

    with SagaReader.open(saga_path) as saga:
        ana = saga.get(Character, "ch-ana").record
    before = saved()
    fields = adapter(Character).dump_python(ana, mode="json", exclude={"id"})
    (known,) = fields["reputations"]
    unsaid = {name: value for name, value in known.items() if name != "bad"}
    latin = {"id": "ab_dead_language", "detail": "Latin", "xp": 5}
    for changed, told in (
        # Nor does one thing held twice in another case.
        ({"abilities": [latin, {**latin, "detail": "LATIN"}]}, "malformed"),
        (
            {"personality_traits": [{"name": n, "score": 1} for n in ("Coy", "COY")]},
            "malformed",
        ),
        (
            {"reputations": [known, {**known, "content": known["content"].swapcase()}]},
            "malformed",
        ),
        ({"personality_traits": [{"name": "Brave", "score": 7}]}, "malformed"),
        ({"personality_traits": [{"name": "Brave", "score": -7}]}, "malformed"),
        ({"reputations": [unsaid]}, "malformed"),
        ({"reputations": [{**known, "bad": "no"}]}, "malformed"),
        ({"personality_traits": [{"name": "Brave", "score": 6}]}, "applied"),
    ):
        await send_json(ana_ch, {**kept, "fields": {**fields, **changed}})
        while (answer := await recv_json(ana_ch))["type"] == "view_update":
            pass
        assert answer.get("code", answer.get("status")) == told
        assert (saved() == before) == (told == "malformed")
    ana_pipe.close_peer()


async def test_confidence_is_spent_and_awarded_over_wire(
    host: RemoteHost, writer: SingleWriter, identity: ident.HostIdentity
) -> None:
    """DE p. 29: a point adds 3 to a roll already made. The answer is the roll
    again, and goes to nobody else."""
    heard: list[RollEvent] = []
    writer.on_roll(heard.append)
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    sg_ch, sg_pipe, _ = await join_and_sign_in(host, identity.pin, "sg", "storyguide")

    async def ask(
        channel: SecureChannel, version: int, message: dict[str, Any], role: Role
    ) -> dict[str, Any]:
        whole = {
            "character_id": "ch-ana",
            "read": {"ch-ana": version},
            "request_id": f"r-{message['type']}",
            "as_role": role,
            **message,
        }
        await send_json(channel, whole)
        while (answer := await recv_json(channel))["type"] == "view_update":
            pass
        return answer

    look = {**LOOK, "cant_botch": True}
    (rolled,) = (await ask(ana_ch, 1, look, "player"))["rolls"]
    spend = {"type": "spend_confidence", "roll_id": rolled["id"], "points": 1}
    award = {"type": "award_confidence", "points": 2, "difficult_task": 1, "bonus": 1}
    raised = {"type": "raise_confidence_score", "note": "A Gauntlet passed."}

    spent = await ask(ana_ch, 1, spend, "player")
    (amended,) = spent["rolls"]
    assert (rolled["confidence_points"], amended["confidence_points"]) == (0, 1)
    assert amended["id"] == rolled["id"] == heard[-1].id
    assert amended["total"] == rolled["total"] + 3
    assert amended["margin"] == rolled["margin"] + 3
    assert [(line["amount"], line["page"]) for line in amended["lines"][-1:]] == [
        (3, 29)
    ]
    version = spent["change_counter"]
    # Another seat hears that its view changed, and nothing of the roll.
    pushed = await recv_json(sg_ch)
    assert pushed["type"] == "view_update"
    assert rolled["id"] not in json.dumps(pushed)
    assert "spent on" not in json.dumps(pushed)
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(sg_ch.receive(), timeout=0.15)
    for message in (award, raised):
        refused = await ask(ana_ch, version, message, "player")
        assert refused["reason"] == "not permitted"
        given = await ask(sg_ch, version, message, "storyguide")
        assert (given["status"], given.get("rolls")) == ("applied", None)
        version = given["change_counter"]

    bad = (
        {**spend, "points": 0},
        {**spend, "points": 1001},
        {**spend, "roll_id": "../roll"},
        {**spend, "actor": "sg"},
        {**award, "points": 0},
        {**award, "points": 1001},
        {**award, "difficult_task": 2},
        {**award, "bonus": 2},
        {**raised, "note": ""},
        {**raised, "note": "x" * 501},
    )
    for message in bad:
        assert (await ask(ana_ch, version, message, "player"))["code"] == "malformed"
    ana_pipe.close_peer()
    sg_pipe.close_peer()


async def test_a_roll_whose_answer_was_lost_is_read_back_over_wire(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
) -> None:
    heard: list[RollEvent] = []
    rolled = threading.Event()

    def hear(made: RollEvent) -> None:
        heard.append(made)
        rolled.set()

    writer.on_roll(hear)
    lost, lost_pipe, ana, _ = await seat_player(host, identity.pin, "ana")
    sg_ch, sg_pipe, _ = await join_and_sign_in(host, identity.pin, "sg", "storyguide")
    await send_json(lost, {**LOOK, "request_id": "r-1", "as_role": "player"})
    assert await asyncio.to_thread(rolled.wait, 5)
    lost_pipe.close_peer()

    async def back(
        channel: SecureChannel, role: Role = "player", **other: Any
    ) -> dict[str, Any]:
        asked = {
            "type": "get_latest_roll",
            "request_id": "again",
            "character_id": "ch-ana",
            "roll_request_id": "r-1",
            "as_role": role,
            **other,
        }
        await send_json(channel, asked)
        while (answer := await recv_json(channel))["type"] == "view_update":
            pass
        return answer

    ana_ch, ana_pipe = await connect(host, identity.pin)
    assert (await ana.sign_in(ana_ch))["type"] == "welcome"
    found = await back(ana_ch)
    assert (found["request_id"], found["status"]) == ("again", "applied")
    (roll,) = found["rolls"]
    assert (roll["id"], roll["total"]) == (heard[0].id, heard[0].roll.total)
    assert len(heard) == 1

    absent = "There is no such roll to read again."
    for refused in (
        await back(ana_ch, roll_request_id="r-2"),
        await back(sg_ch, "storyguide"),
    ):
        assert (refused["status"], refused["words"]) == ("refused", absent)
        assert refused.get("rolls") is None
    assert (await back(ana_ch, "storyguide"))["reason"] == "stale"
    assert (await recv_json(ana_ch))["type"] == "view_update"
    for bad in ({"roll_request_id": "../r"}, {"roll_request_id": ""}, {"actor": "sg"}):
        assert (await back(ana_ch, **bad))["code"] == "malformed"
    # Its asker has to be able to act for the character still.
    edit_ana(writer, saga_path, owner="ben")
    assert (await back(ana_ch))["reason"] == "not permitted"
    for pipe in (ana_pipe, sg_pipe):
        pipe.close_peer()


async def test_bare_characteristic_roll_and_older_ability_message_over_wire(
    host: RemoteHost,
    identity: ident.HostIdentity,
) -> None:
    """Omitting `ability_id` rolls a bare Characteristic over wire with no
    untrained botch dice, refuses `detail` or `specialty=True` in both
    `roll_ability` and `base_botch_dice`, rejects empty `ability_id` or an
    Ability roll omitting `specialty`, and rolls that Ability when `ability_id`
    and `specialty` are given."""
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")

    async def ask(message: dict[str, Any]) -> dict[str, Any]:
        await send_json(ana_ch, message)
        return await recv_json(ana_ch)

    bare: dict[str, Any] = {
        "type": "roll_ability",
        "character_id": "ch-ana",
        "read": {"ch-ana": 1},
        "realm": "mundane",
        "aura": 0,
        "mode": "stress",
        "characteristic": "perception",
        "ease_factor": 9,
    }
    base = await ask(
        {
            "type": "base_botch_dice",
            "request_id": "bq1",
            "roll": bare,
            "as_role": "player",
        }
    )
    assert (base["type"], base["can_botch"]) == ("botch_dice", True)
    assert [(line["source_id"], line["amount"]) for line in base["lines"]] == [
        ("base", 1)
    ]

    rolled = await ask(
        {**bare, "request_id": "br1", "as_role": "player", "cant_botch": True}
    )
    assert (rolled["request_id"], rolled["status"]) == ("br1", "applied")
    (made,) = rolled["rolls"]
    assert [line["source_id"] for line in made["lines"]] == ["perception"]
    assert made["botch_dice"] == base["lines"]
    assert made["margin"] == made["total"] - 9
    assert made["met"] == (made["margin"] >= 0)

    # Refusals on bare Characteristic roll in both roll_ability and base_botch_dice.
    for extra, words in (
        ({"detail": "Normandy"}, "A Characteristic roll takes no Ability detail."),
        ({"specialty": True}, "A Characteristic roll takes no specialty."),
    ):
        bad_roll = await ask(
            {**bare, **extra, "request_id": "br2", "as_role": "player"}
        )
        assert (bad_roll["status"], bad_roll["reason"], bad_roll["words"]) == (
            "refused",
            "invalid",
            words,
        )
        bad_q = await ask(
            {
                "type": "base_botch_dice",
                "request_id": "bq2",
                "roll": {**bare, **extra},
                "as_role": "player",
            }
        )
        assert (bad_q["type"], bad_q["reason"], bad_q["words"]) == (
            "botch_dice_refused",
            "invalid",
            words,
        )

    # Empty string ability_id and an Ability roll omitting specialty are malformed.
    for bad_msg in (
        {**bare, "ability_id": "", "request_id": "br3", "as_role": "player"},
        {
            **bare,
            "ability_id": "ab_awareness",
            "request_id": "br4",
            "as_role": "player",
        },
    ):
        malformed = await ask(bad_msg)
        assert (malformed["type"], malformed["code"]) == ("error", "malformed")

    # A message naming `ability_id` and `specialty` rolls that Ability.
    older = await ask(
        {**LOOK, "request_id": "old1", "as_role": "player", "cant_botch": True}
    )
    assert (older["request_id"], older["status"]) == ("old1", "applied")
    assert [line["page"] for line in older["rolls"][0]["lines"]] == [158, 161]
    ana_pipe.close_peer()


async def test_claimed_circumstances_over_wire(
    saga_path: Path,
    identity: ident.HostIdentity,
    tmp_path: Path,
) -> None:
    """A claim changes every message that rolls or asks about a roll; one
    nothing declares is refused without naming it, and a bad list is malformed.
    A message without the field rolls with none (`LOOK` has none)."""
    pack = tmp_path / "pack"
    sight = {"kind": "circumstance", "circumstance": "sight"}
    ability = {"total": "ability", "when": sight}
    entry = {
        "id": "vf_from_elsewhere",
        "kind": "virtue",
        "name": "Eagle Eyes",
        "size": "minor",
        "category": "general",
        "page": 8,
        "modifiers": [
            {**ability, "amount": 3},
            {**ability, "amount": 1, "affects": "botch_dice"},
            {"total": "formulaic_casting", "amount": 3, "when": sight},
            {"total": "personality", "amount": 3, "when": sight},
        ],
    }
    catalog = made_up_pack(pack, entry, base=load_definitive_edition())
    cast: dict[str, Any] = {
        "type": "cast_spell",
        "character_id": "ch-ana",
        "read": {"ch-ana": 1},
        "realm": "mundane",
        "aura": 0,
        "mode": "simple",
        "spell_id": "spell_pilum_of_fire",
    }
    with writer_on(saga_path, catalog=catalog) as writer:
        host = RemoteHost(
            writer=writer,
            saga_path=saga_path,
            identity=identity,
            limits=Limits(max_message=4096, max_strikes=99),
        )
        try:
            ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")

            async def ask(roll: dict[str, Any], *claimed: Any) -> list[dict[str, Any]]:
                chosen = {**roll, "claimed_circumstances": claimed} if claimed else roll
                envelope = {"request_id": "r1", "as_role": "player"}
                answers: list[dict[str, Any]] = []
                for message in (
                    {**chosen, **envelope},
                    {"type": "base_botch_dice", "roll": chosen, **envelope},
                ):
                    await send_json(ana_ch, message)
                    answers.append(await recv_json(ana_ch))
                return answers

            def added(lines: list[dict[str, Any]]) -> list[tuple[str, int, int]]:
                return [
                    (line["label"], line["amount"], line["page"])
                    for line in lines
                    if line["book"] == "House Rules"
                ]

            for roll, more_botch_dice in (
                (LOOK, [("Eagle Eyes", 1, 8)]),
                (cast, []),
                (BRAVE, []),
            ):
                rolled, base = await ask(roll, "sight")
                (made,) = rolled["rolls"]
                assert made["claimed_circumstances"] == ["sight"]
                assert added(made["lines"]) == [("Eagle Eyes", 3, 8)]
                assert added(base["lines"]) == more_botch_dice
                rolled, base = await ask(roll)
                (made,) = rolled["rolls"]
                assert made["claimed_circumstances"] == []
                assert added([*made["lines"], *base["lines"]]) == []

            for roll in (LOOK, cast, BRAVE, HEARD):
                for answer in await ask(roll, "moonlight"):
                    assert (answer["reason"], answer["words"]) == (
                        "invalid",
                        "A circumstance claimed on this roll changes nothing on it.",
                    )
                for bad in (
                    ["sight", "sight"],
                    ["Not Plain!"],
                    [1],
                    [f"c{n}" for n in range(51)],
                ):
                    for answer in await ask(roll, *bad):
                        assert (answer["type"], answer["code"]) == (
                            "error",
                            "malformed",
                        )
                        assert "Not Plain!" not in answer["message"]
            ana_pipe.close_peer()
        finally:
            host.stop()


async def test_a_roll_at_a_place_over_wire(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
) -> None:
    """The host works out the aura. A player isn't told which realm's a hidden
    one is, nor that a Place they can't read is there."""
    auras = (
        Aura(realm="magic", rating=3),
        Aura(realm="faerie", rating=5, known=False),
    )
    added = AddPlace(actor=Desk(), name="MOUND", auras=auras)
    assert isinstance(writer.submit(added).result(5), Applied)
    with SagaReader.open(saga_path) as saga:
        (mound,) = [each for each in saga.find(Place) if each.record.name == "MOUND"]
    place_id = mound.record.id
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")

    async def ask(place_id: str) -> list[dict[str, Any]]:
        roll = {
            "type": "cast_spell",
            "character_id": "ch-ana",
            "read": {"ch-ana": 1},
            "place_id": place_id,
            "mode": "stress",
            "spell_id": "spell_pilum_of_fire",
        }
        envelope = {"request_id": "r1", "as_role": "player"}
        answers: list[dict[str, Any]] = []
        for message in (
            {**roll, **envelope},
            {"type": "base_botch_dice", "roll": roll, **envelope},
        ):
            await send_json(ana_ch, message)
            answers.append(await recv_answer(ana_ch))
        return answers

    def of_the_aura(lines: list[dict[str, Any]]) -> list[tuple[str, int, int]]:
        return [
            (line["label"], line["amount"], line["page"])
            for line in lines
            if "aura" in line["label"].lower()
        ]

    assert await ask(place_id) == await ask("absent")
    for answer in await ask(place_id):
        assert answer["words"] == "There is no such Place to make the roll at."
    reveal = RevealPlace(
        actor=Desk(), read=RecordsRead({place_id: mound.version}), place_id=place_id
    )
    assert isinstance(writer.submit(reveal).result(5), Applied)
    rolled, base = await ask(place_id)
    (made,) = rolled["rolls"]
    assert of_the_aura(made["lines"]) == [("Aura", 2, 411)]
    assert of_the_aura(base["lines"]) == [("Aura", 5, 411)]
    assert "faerie" not in json.dumps((rolled, base)).lower()
    ana_pipe.close_peer()


async def test_whom_a_roll_is_with_over_wire(
    host: RemoteHost, writer: SingleWriter, identity: ident.HostIdentity
) -> None:
    """A kind of being or a character, in the roll and in its base botch dice.
    One the seat can't read is refused as one that isn't there, and anything
    else is malformed."""
    unseen = Character(id="", name="Unseen", known=False)
    created = writer.submit(Create(actor=Desk(), record=unseen, words="Added.")).result(
        5
    )
    assert isinstance(created, Applied) and created.created_id
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")

    async def ask(**changed: Any) -> tuple[dict[str, Any], dict[str, Any]]:
        roll = {**LOOK, **changed}
        whole = {**roll, "request_id": "r1", "as_role": "player"}
        question = {
            "type": "base_botch_dice",
            "request_id": "q1",
            "roll": roll,
            "as_role": "player",
        }
        answers: list[dict[str, Any]] = []
        for message in (whole, question):
            await send_json(ana_ch, message)
            answers.append(await recv_json(ana_ch))
        return answers[0], answers[1]

    def gift(answer: dict[str, Any]) -> list[tuple[str, int, int]]:
        (made,) = answer["rolls"]
        lines = [
            (each["label"], each["amount"], each["page"]) for each in made["lines"]
        ]
        return [line for line in lines if line[0].startswith("Gift")]

    made, base = await ask(with_whom="mundane_humans")
    assert (gift(made), base["type"]) == ([("Gift", -3, 204)], "botch_dice")
    for nobody in ({}, {"with_whom": None}):
        assert gift((await ask(**nobody))[0]) == []

    refused = [
        await ask(with_whom={"character_id": each})
        for each in (created.created_id, "nobody", "cov-hidden")
    ]
    words = {(each["reason"], each["words"]) for pair in refused for each in pair}
    assert words == {("invalid", "There is no such character to make the roll with.")}
    own = await ask(with_whom={"character_id": "ch-ana"})
    assert {each["words"] for each in own} == {
        "A character can't make a roll with themselves."
    }
    for bad in ("ghosts", {"character_id": "../x"}, {"character_id": "x", "as": "y"}):
        for answer in await ask(with_whom=bad):
            assert (answer["type"], answer["code"]) == ("error", "malformed")
    ana_pipe.close_peer()


async def test_a_roll_with_a_character_over_wire_leaves_out_what_its_asker_cant_read(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ana's seat isn't sent Ben's faerie blood, nor that they share a hidden
    covenant. The host's own roll has both."""
    hidden = Field("storyguide")
    monkeypatch.setitem(FIELDS[Character].fields, "virtues_and_flaws", hidden)
    offensive = TakenEntry(
        id="vf_offensive_to_beings", choices=(Chosen(blank="beings", value="faeries"),)
    )

    def added(record: Character | Covenant) -> str:
        create = Create(actor=Desk(), record=record, words="Added.")
        created = writer.submit(create).result(5)
        assert isinstance(created, Applied) and created.created_id
        return created.created_id

    home = added(Covenant(id="", name="Kept from Ana", known=False))
    edit_ana(
        writer,
        saga_path,
        covenant_id=home,
        virtues_and_flaws=(TakenEntry(id="vf_the_gift"), offensive),
    )
    blood = (TakenEntry(id="vf_faerie_blood"),)
    ben = added(
        Character(
            id="", name="Ben", known=True, covenant_id=home, virtues_and_flaws=blood
        )
    )
    heard: list[RollEvent] = []
    writer.on_roll(heard.append)
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    with SagaReader.open(saga_path) as saga:
        version = saga.get(Character, "ch-ana").version
    asked = {
        **LOOK,
        "read": {"ch-ana": version},
        "with_whom": {"character_id": ben},
    }
    await send_json(ana_ch, {**asked, "request_id": "r1", "as_role": "player"})
    answer = await recv_json(ana_ch)
    (made,) = answer["rolls"]
    whole = heard[0].roll
    assert [(line.label, line.amount) for line in whole.lines][-2:] == [
        ("Gift, used to them", 0),
        ("Offensive to Faeries", -3),
    ]
    sent = [(line["label"], line["amount"]) for line in made["lines"]]
    assert sent[-1] == ("Gift, doesn't affect them", 0)
    assert len(sent) == len(whole.lines) - 1
    assert whole.outcome
    assert (made["total"], made["margin"]) == (
        whole.total + 3,
        whole.outcome.margin + 3,
    )
    for told in ("Faeries", "used to them"):
        assert told not in json.dumps(answer)
    ana_pipe.close_peer()


async def _assert_bad_grant_pages_refused(
    host: RemoteHost, identity: ident.HostIdentity, saga_path: Path
) -> None:
    sg_ch, sg_pipe, _ = await join_and_sign_in(
        host, identity.pin, "sg", role="storyguide"
    )
    try:
        before = saga_snapshot(saga_path)
        with SagaReader.open(saga_path) as saga:
            stored = saga.get(Character, "ch-ana")
        fields = adapter(Character).dump_python(
            stored.record, mode="json", exclude={"id"}
        )
        for bad_page in (0, True, "46"):
            bad_vf = [
                {
                    "id": "vf_large",
                    "grant": {
                        "gained": "In Play",
                        "reason": "Story",
                        "book": "House Rules",
                        "page": bad_page,
                    },
                }
            ]
            for message in (
                {
                    "type": "put",
                    "request_id": "bad-grant-put",
                    "kind": "character",
                    "id": "ch-ana",
                    "read": {"ch-ana": stored.version},
                    "fields": {**fields, "virtues_and_flaws": bad_vf},
                    "words": "Bad grant page.",
                    "as_role": "storyguide",
                },
                {
                    "type": "create",
                    "request_id": "bad-grant-create",
                    "kind": "character",
                    "fields": {"name": "Should Not Exist", "virtues_and_flaws": bad_vf},
                    "words": "Bad grant page.",
                    "as_role": "storyguide",
                },
            ):
                await send_json(sg_ch, message)
                refused = await recv_json(sg_ch)
                assert (refused["type"], refused["code"]) == ("error", "malformed")
        assert saga_snapshot(saga_path) == before
    finally:
        sg_pipe.close_peer()


async def _assert_unpaged_roll_and_checks_over_wire(
    ana_ch: SecureChannel, version: int
) -> None:
    look = {**LOOK, "read": {"ch-ana": version}}
    await send_json(
        ana_ch,
        {
            "type": "base_botch_dice",
            "request_id": "q1",
            "roll": look,
            "as_role": "player",
        },
    )
    botch_raw = await ana_ch.receive()
    botch_dict = json.loads(botch_raw)
    botch_msg = decode_server_message(botch_raw)
    assert isinstance(botch_msg, BotchDiceMsg)
    keen_botch = next(
        line for line in botch_dict["lines"] if line["label"] == "Keen Table Eye"
    )
    base_botch = next(
        line for line in botch_dict["lines"] if line["label"] == "Base botch die"
    )
    assert "page" not in keen_botch and base_botch["page"] == 7
    assert keen_botch["cited"] == "HR" and base_botch["cited"] == "DE p. 7"
    assert b"Secret Rules" not in botch_raw and b'"SR"' not in botch_raw
    assert (
        next(line.page for line in botch_msg.lines if line.label == "Keen Table Eye")
        is None
    )

    await send_json(
        ana_ch,
        {**look, "request_id": "r1", "as_role": "player", "cant_botch": True},
    )
    roll_raw = await ana_ch.receive()
    roll_dict = json.loads(roll_raw)
    roll_msg = decode_server_message(roll_raw)
    assert isinstance(roll_msg, CommandAppliedMsg) and roll_msg.rolls
    keen_line = next(
        line
        for line in roll_dict["rolls"][0]["lines"]
        if line["label"] == "Keen Table Eye"
    )
    assert "page" not in keen_line and keen_line["cited"] == "HR"
    assert b"Secret Rules" not in roll_raw and b'"SR"' not in roll_raw
    assert any(
        line.label == "Keen Table Eye" and line.page is None and line.cited == "HR"
        for line in roll_msg.rolls[0].lines
    )
    assert any(
        line.page == 158 and line.cited == "DE p. 158"
        for line in roll_msg.rolls[0].lines
    )

    await send_json(
        ana_ch,
        {
            "type": "creation_checklist",
            "request_id": "c1",
            "character_id": "ch-ana",
            "read": {"ch-ana": version},
            "as_role": "player",
        },
    )
    checks_raw = await ana_ch.receive()
    checks_dict = json.loads(checks_raw)
    checks_msg = decode_server_message(checks_raw)
    assert isinstance(checks_msg, ChecklistMsg)
    house_dict = next(c for c in checks_dict["checks"] if c["step"] == "House")
    char_dict = next(c for c in checks_dict["checks"] if c["step"] == "Characteristics")
    assert "page" not in house_dict and "page" not in house_dict["pending"][0]
    assert house_dict["cited"] == "HR" and house_dict["pending"][0]["cited"] == "HR"
    assert char_dict["page"] == 48 and char_dict["cited"] == "DE p. 48"
    house_msg = next(c for c in checks_msg.checks if c.step == "House")
    assert house_msg.page is None and house_msg.pending[0].page is None
    assert house_msg.cited == "HR" and house_msg.pending[0].cited == "HR"
    assert b"Secret Rules" not in checks_raw and b'"SR"' not in checks_raw


async def test_unpaged_and_paged_entries_round_trip_over_remote_wire(
    saga_path: Path,
    identity: ident.HostIdentity,
    tmp_path: Path,
) -> None:
    """Paged shipped entries and unpaged pack entries round-trip across host
    and player views (`LineMsg`, `CheckMsg`, `SeatView`), omitting `page` when
    None while keeping hidden records excluded and refusing bad `Grant.page`."""
    pack_dir = write_content_pack(
        tmp_path / "unpaged_wire",
        {
            "entries.json": [
                {
                    "id": "hr:vf_keen",
                    "kind": "virtue",
                    "name": "Keen Table Eye",
                    "size": "minor",
                    "category": "general",
                    "book": "House Rules",
                    "verified": False,
                    "modifiers": [
                        {"total": "ability", "amount": 3},
                        {"total": "ability", "amount": 1, "affects": "botch_dice"},
                    ],
                },
                {
                    "id": "hr:house_custom",
                    "kind": "house",
                    "name": "Custom",
                    "book": "House Rules",
                    "verified": False,
                    "grants": {"entries": [{"id": "vf_tough"}]},
                    "warping": {"points": 1, "condition": "Always."},
                },
            ]
        },
        name="hr",
    )
    pack_entries = source_entries(read_pack(pack_dir))
    paged_grant = Grant(
        reason="Story",
        book="Ars Magica Fifth Edition: Definitive Edition",
        page=46,
        gained="In Play",
    )
    with writer_on(saga_path, catalog=load_definitive_edition()) as writer:
        assert isinstance(
            writer.submit(
                AddSource(
                    actor=Desk(),
                    prefix="hr",
                    abbreviation="HR",
                    title="House Rules",
                    entries=pack_entries,
                )
            ).result(5),
            Applied,
        )
        assert isinstance(
            writer.submit(
                AddEmptySource(actor=Desk(), abbreviation="SR", title="Secret Rules")
            ).result(5),
            Applied,
        )
        place_ana(
            writer,
            saga_path,
            type="magus",
            play_state="In Creation",
            virtues_and_flaws=(
                TakenEntry(id="hr:vf_keen"),
                TakenEntry(id="vf_large", grant=paged_grant),
            ),
        )
        with SagaReader.open(saga_path) as saga:
            ver = saga.get(Character, "ch-ana").version
        assert isinstance(
            writer.submit(
                ChooseHouse(
                    actor=Desk(),
                    read=RecordsRead({"ch-ana": ver}),
                    character_id="ch-ana",
                    house="hr:house_custom",
                )
            ).result(5),
            Applied,
        )
        host = RemoteHost(
            writer=writer,
            saga_path=saga_path,
            identity=identity,
            limits=Limits(max_message=4096, max_strikes=99),
        )
        try:
            ana_ch, ana_pipe, welcome = await join_and_sign_in(
                host, identity.pin, "ana"
            )
            remote_view = parse_remote_view(welcome["view"])
            assert "cov-hidden" not in {c.id for c in remote_view.records_of(Covenant)}
            ana_rec = next(
                c for c in remote_view.records_of(Character) if c.id == "ch-ana"
            )
            grants_by_id = {t.id: t.grant for t in ana_rec.virtues_and_flaws}
            assert (
                grants_by_id["vf_tough"] is not None
                and grants_by_id["vf_tough"].page is None
            )
            assert (
                grants_by_id["vf_large"] is not None
                and grants_by_id["vf_large"].page == 46
            )

            with SagaReader.open(saga_path) as saga:
                version = saga.get(Character, "ch-ana").version
            await _assert_unpaged_roll_and_checks_over_wire(ana_ch, version)
            await _assert_bad_grant_pages_refused(host, identity, saga_path)
            ana_pipe.close_peer()
        finally:
            host.stop()
