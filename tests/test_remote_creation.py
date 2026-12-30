"""Making a character from a player's seat, over the wire: buying, checking and
finishing, experience, starting spells, Houses, kinds, Virtues and Flaws."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import bare, saga_snapshot, taken_as
from seat_kit import (
    edit_ana,
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    join_and_sign_in,
    place_ana,
    recv_answer,
    recv_json,
    recv_result,
    saga_path_fixture,  # noqa: F401
    send_json,
    writer_fixture,  # noqa: F401
)

from armarius.commands import (
    Applied,
    Desk,
    FinishCreation,
    Put,
    RecordsRead,
    SingleWriter,
    SwitchRule,
)
from armarius.records import Character, TakenEntry
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost
from armarius.remote.limits import Limits
from armarius.remote.secure import SecureChannel
from armarius.seats import Role, Viewer, seat_view
from armarius.store import SagaReader, Stored

IGNEM = {"blank": "art", "value": "ignem"}
CANDLES = {"blank": "focus", "value": "candles"}
#: A ready-made group of Ability Block, and an Ability only a named one asks for.
LOGIC = {"blank": "abilities", "value": "logic"}
IN_THE_GROUP = {"blank": "abilities in it", "value": "ab_guile"}


def _everything(saga_path: Path) -> object:
    with SagaReader.open(saga_path) as saga:
        return saga.change_counter, saga.get(Character, "ch-ana"), saga.diary()


async def test_a_players_new_character_must_say_it_is_in_creation_over_wire(
    host: RemoteHost, identity: ident.HostIdentity, saga_path: Path
) -> None:
    """One that says nothing of it isn't taken as In Play, every character's
    default."""
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    before = saga_snapshot(saga_path)
    for state, expected in (
        ({}, "refused"),
        ({"play_state": "In Play", "type": "grog"}, "refused"),
        ({"play_state": "In Creation", "type": "grog"}, "applied"),
    ):
        assert saga_snapshot(saga_path) == before
        await send_json(
            ana_ch,
            {
                "type": "create",
                "request_id": "made",
                "kind": "character",
                "fields": {"name": "Trianoma", "owner": "ana", **state},
                "words": "Joined.",
                "as_role": "player",
            },
        )
        answer = await recv_result(ana_ch, "made")
        assert answer["status"] == expected
        assert expected == "applied" or (
            answer["reason"] == "invalid" and "'play_state'" in answer["words"]
        )
    ana_pipe.close_peer()


async def test_buying_checking_and_finishing_creation_over_wire(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    switched = writer.submit(SwitchRule(actor=Desk(), key="strict_creation", on=True))
    assert isinstance(switched.result(5), Applied)
    edit_ana(
        writer,
        saga_path,
        play_state="In Creation",
        virtues_and_flaws=(TakenEntry(id="vf_from_elsewhere"),),
    )
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")

    def message(kind: str, request_id: str, **changed: Any) -> dict[str, Any]:
        with SagaReader.open(saga_path) as saga:
            version = saga.get(Character, "ch-ana").version
        return {
            "type": kind,
            "request_id": request_id,
            "character_id": "ch-ana",
            "read": {"ch-ana": version},
            "as_role": "player",
            **changed,
        }

    async def question(request_id: str, **changed: Any) -> dict[str, Any]:
        await send_json(ana_ch, message("creation_checklist", request_id, **changed))
        while (got := await recv_json(ana_ch)).get("request_id") != request_id:
            assert got["type"] == "view_update"
        return got

    async def command(kind: str, request_id: str, **changed: Any) -> dict[str, Any]:
        await send_json(ana_ch, message(kind, request_id, **changed))
        return await recv_result(ana_ch, request_id)

    def buying(name: str, score: object) -> dict[str, Any]:
        return {"scores": {name: score}}

    asked = await question("q1")
    assert asked["type"] == "creation_checks"
    check, traits, known = (
        next(check for check in asked["checks"] if check["step"] == step)
        for step in ("Characteristics", "Personality Traits", "Reputations")
    )
    assert (traits["mark"], traits["page"], traits["budget"]) == ("✔", 28, None)
    assert (known["mark"], known["page"]) == ("☞", 52)
    assert (check["mark"], check["page"], check["verified"]) == ("○", 48, True)
    assert check["budget"]["total"] == 7

    await command("buy_characteristics", "b1", **buying("stamina", 3))
    over = await command("buy_characteristics", "b2", **buying("presence", 2))
    check = over["checks"][0]
    assert (over["status"], check["mark"]) == ("applied", "✘")
    assert check["words"] == "2 points too many spent."
    # The strict saga holds them back, and says why.
    held_back = await command("finish_creation", "f1")
    assert (held_back["status"], held_back["reason"]) == ("refused", "invalid")
    assert held_back["checks"] == (await question("q3"))["checks"]
    assert [(line["label"], line["amount"]) for line in check["budget"]["lines"]] == [
        ("Points to spend", 7),
        ("Presence +2", -3),
        ("Stamina +3", -6),
    ]
    # A saved id the catalog lacks could be anything, so it isn't sent.
    assert "vf_from_elsewhere" not in json.dumps([asked, over])

    # A score with no price is refused in words that don't give it back.
    before = _everything(saga_path)
    unpriced = await command("buy_characteristics", "b3", **buying("presence", 987))
    assert unpriced["reason"] == "invalid" and "987" not in unpriced["words"]
    # One Ana can't read, and one that isn't there, alike.
    for other in ("cov-hidden", "nobody"):
        elsewhere = {"character_id": other, "read": {other: 1}}
        refused = await question("q2", **elsewhere)
        assert (refused["type"], refused["reason"], refused["words"]) == (
            "creation_checks_refused",
            "not permitted",
            "A player may not make that change.",
        )

    monkeypatch.setattr(host, "_limits", Limits(max_message=4096, max_strikes=99))
    for kind, bad in (
        ("buy_characteristics", buying("size", 1)),
        ("buy_characteristics", buying("stamina", "1")),
        ("buy_characteristics", buying("stamina", True)),
        ("buy_characteristics", {"scores": {}}),
        ("finish_creation", {"steps": []}),
        ("creation_checklist", {"checks": []}),
    ):
        await send_json(ana_ch, message(kind, "bad", **bad))
        while (got := await recv_json(ana_ch))["type"] == "view_update":
            pass
        assert (got["type"], got["code"]) == ("error", "malformed")
    assert _everything(saga_path) == before

    await command("buy_characteristics", "b4", **buying("presence", 1))
    finished = await command("finish_creation", "f2")
    # What the catalog lacks can't be priced, which is only advice.
    assert finished["status"] == "applied"
    assert "".join(check["mark"] for check in finished["checks"]) == ("☞☞✔☞✔✔✔○○☞☞☞✔☞")
    # In Play there is nothing to check, and the role is judged before that.
    for role, reason in (("player", "invalid"), ("storyguide", "stale")):
        refused = await question(f"q-{role}", as_role=role)
        assert (refused["type"], refused["reason"]) == (
            "creation_checks_refused",
            reason,
        )
    ana_pipe.close_peer()


def _diary(saga_path: Path) -> list[Any]:
    with SagaReader.open(saga_path) as saga:
        return saga.diary()


async def _send_of_ana(
    channel: SecureChannel,
    saga_path: Path,
    message: dict[str, Any],
    version: int | None = None,
) -> int:
    """Ask for a change to Ana's character as their player, who read it at
    `version`, or as it is now. Returns the version it is at now."""
    with SagaReader.open(saga_path) as saga:
        now = saga.get(Character, "ch-ana").version
    read = {"ch-ana": version or now}
    of_ana = {"request_id": "x", "character_id": "ch-ana", "as_role": "player"}
    await send_json(channel, {**of_ana, "read": read, **message})
    return now


async def test_creation_experience_is_spent_and_taken_back_over_wire(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    edit_ana(writer, saga_path, play_state="In Creation", year_of_birth=1100)
    diary_before, (ana_ch, ana_pipe, _) = (
        _diary(saga_path),
        await join_and_sign_in(host, identity.pin, "ana"),
    )
    spend = {
        "type": "spend_creation_xp",
        "budget": "stage_childhood",
        "target": "ab_swim",
        "amount": 60,
        "note": "The river",
        "specialty": "rivers",
    }
    refund = {"type": "refund_creation_xp", "line": 0}

    def ledger() -> list[str]:
        with SagaReader.open(saga_path) as saga:
            now = saga.get(Character, "ch-ana").record
        return [line.note for line in now.creation_ledger]

    async def send(message: dict[str, Any], version: int | None = None) -> int:
        return await _send_of_ana(ana_ch, saga_path, message, version)

    await send(spend)
    spent = await recv_result(ana_ch, "x")
    checks = {check["step"]: check for check in spent["checks"]}
    childhood, highest = checks["Early Childhood"], checks["Highest Ability"]
    assert (childhood["mark"], childhood["budget"]["total"]) == ("✘", -15)
    assert (highest["mark"], highest["limit"]["total"]) == ("✔", 9)
    assert "vf_from_elsewhere" not in json.dumps(spent)
    await send({**spend, "note": "The sea"})
    assert (await recv_result(ana_ch, "x"))["status"] == "applied"
    assert ledger() == ["The river", "The sea"]
    with SagaReader.open(saga_path) as saga:
        ana = saga.get(Character, "ch-ana").record
    assert [a.specialty for a in ana.abilities if a.id == "ab_swim"] == ["rivers"]

    # Sent twice from one view, a refund takes back one line and no more.
    version = await send(refund)
    assert (await recv_result(ana_ch, "x"))["status"] == "applied"
    before = _everything(saga_path)
    await send(refund, version)
    assert (await recv_result(ana_ch, "x"))["reason"] == "stale"
    assert ledger() == ["The sea"] and _everything(saga_path) == before
    await send(refund)
    assert (await recv_result(ana_ch, "x"))["status"] == "applied"
    await send(refund)
    assert (await recv_result(ana_ch, "x"))["reason"] == "invalid"
    await send({**spend, "target": "ab_elsewhere"})
    unknown = await recv_result(ana_ch, "x")
    assert unknown["reason"] == "invalid" and "elsewhere" not in unknown["words"]

    river = {"target": "ab_swim", "amount": 25, "specialty": "rivers"}
    table = {
        "type": "set_creation_xp",
        "budget": "stage_childhood",
        "spends": [river, {"target": "ab_guile", "amount": 20}],
    }
    await send(table)
    saved = await recv_result(ana_ch, "x")
    assert (0, "Early Childhood") in {
        (check["budget"] and check["budget"]["total"], check["step"])
        for check in saved["checks"]
    }
    before = _everything(saga_path)
    await send({**table, "spends": [river, {**river, "target": "ab_elsewhere"}]})
    unknown = await recv_result(ana_ch, "x")
    assert unknown["reason"] == "invalid" and "elsewhere" not in unknown["words"]

    monkeypatch.setattr(host, "_limits", Limits(max_message=99_999, max_strikes=99))
    for bad in (
        *(
            {**table, "spends": spends}
            for spends in (
                [],
                [river] * 201,
                [{**river, "amount": -1}],
                [{**river, "amount": 10_001}],
                [{**river, "specialty": "x" * 201}],
                [{**river, "granted_xp": 5}],
            )
        ),
        {**spend, "amount": 0},
        {**spend, "amount": -5},
        {**spend, "amount": 10_001},
        {**spend, "amount": True},
        {**spend, "budget": "Not Plain!"},
        {**spend, "note": "x" * 201},
        {**spend, "specialty": "x" * 201},
        {**spend, "grants": []},
        {**spend, "writes_diary": False},
        {**table, "writes_diary": False},
        {
            "type": "buy_characteristics",
            "scores": {"stamina": 1},
            "writes_diary": False,
        },
        {**refund, "line": -1},
        {**refund, "amount": 60},
    ):
        await send(bad)
        while (got := await recv_json(ana_ch))["type"] == "view_update":
            pass
        assert (got["type"], got["code"]) == ("error", "malformed")
    assert _everything(saga_path) == before and _diary(saga_path) == diary_before
    ana_pipe.close_peer()


async def test_a_starting_spell_is_taken_over_wire(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    edit_ana(writer, saga_path, play_state="In Creation", spells=())
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    take = {
        "type": "take_starting_spell",
        "budget": "stage_starting_spells",
        "spell": "spell_pilum_of_fire",
    }

    async def ask(message: dict[str, Any]) -> dict[str, Any]:
        await _send_of_ana(ana_ch, saga_path, message)
        return await recv_result(ana_ch, "x")

    assert (await ask(take))["reason"] == "invalid"  # Ana's isn't a magus yet.
    edit_ana(writer, saga_path, type="magus")
    unknown = await ask({**take, "spell": "spell_elsewhere"})
    assert unknown["reason"] == "invalid" and "elsewhere" not in unknown["words"]
    taken = await ask({**take, "within_focus": True})
    with SagaReader.open(saga_path) as saga:
        assert saga.get(Character, "ch-ana").record.spells[0].within_focus
    checks = {check["step"]: check for check in taken["checks"]}
    assert checks["Starting Spells"]["budget"]["total"] == 100
    pilum = checks["Pilum of Fire"]
    assert (taken["status"], pilum["mark"], pilum["page"]) == ("applied", "✘", 44)
    assert pilum["limit"]["total"] < 20 and pilum["limit"]["lines"]
    assert "vf_from_elsewhere" not in json.dumps(taken)

    # Its level is the catalog's, so no message says one.
    monkeypatch.setattr(host, "_limits", Limits(max_message=4096, max_strikes=99))
    for bad in ({**take, "spell": "Not Plain!"}, {**take, "level": 5}):
        await _send_of_ana(ana_ch, saga_path, bad)
        while (got := await recv_json(ana_ch))["type"] == "view_update":
            pass
        assert (got["type"], got["code"]) == ("error", "malformed")
    ana_pipe.close_peer()


async def test_a_year_after_apprenticeship_is_spent_over_wire(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    edit_ana(
        writer,
        saga_path,
        play_state="In Creation",
        type="magus",
        spells=(),
        year_of_birth=1100,
        apprenticed_at=10,
    )
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    year = {"budget": "stage_after_apprenticeship", "age": 26}
    work = {**year, "type": "declare_lab_seasons", "seasons": 1}
    take = {**year, "type": "take_starting_spell", "spell": "spell_pilum_of_fire"}
    spend = {**year, "type": "spend_creation_xp", "target": "creo", "amount": 1}
    table = {
        **year,
        "type": "set_creation_xp",
        "spends": [{"target": "creo", "amount": 3}, {"target": "ab_swim", "amount": 5}],
    }
    for message, left in ((work, 20), (take, 0), (spend, -1), (table, -8)):
        await _send_of_ana(ana_ch, saga_path, message)
        done = await recv_result(ana_ch, "x")
        checks = {check["step"]: check for check in done["checks"]}
        in_year = checks["After Apprenticeship: age 26"]
        assert (done["status"], in_year["budget"]["total"]) == ("applied", left)
    assert checks["After Apprenticeship: vis"]["limit"]["lines"]
    assert "vf_from_elsewhere" not in json.dumps(done)

    monkeypatch.setattr(host, "_limits", Limits(max_message=4096, max_strikes=99))
    before = saga_snapshot(saga_path)
    # Several spells at once come only from a form's answers, however well said.
    for bad in (
        {**work, "seasons": 5},
        {**work, "seasons": -1},
        {**work, "seasons": True},
        {**work, "age": -1},
        {**work, "age": 1001},
        {**work, "points": 30},
        {**spend, "age": -1},
        {**take, "age": 1001},
        {**table, "age": -1},
        {**table, "age": 1001},
        {**year, "type": "take_starting_spells", "spells": ["spell_palm_of_flame"]},
    ):
        await _send_of_ana(ana_ch, saga_path, bad)
        while (got := await recv_json(ana_ch))["type"] == "view_update":
            pass
        assert (got["type"], got["code"]) == ("error", "malformed")
    assert saga_snapshot(saga_path) == before
    ana_pipe.close_peer()


async def test_choosing_a_house_over_wire(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    edit_ana(writer, saga_path, play_state="In Creation")
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    pick = {"choice": "virtue", "id": "vf_puissant_art", "choices": [IGNEM]}

    def stored() -> Stored[Character]:
        with SagaReader.open(saga_path) as saga:
            return saga.get(Character, "ch-ana")

    async def choose(house: str | None, *picks: object, **more: object) -> None:
        message = {
            "type": "choose_house",
            "request_id": "h",
            "character_id": "ch-ana",
            "read": {"ch-ana": stored().version},
            "as_role": "player",
            "house": house,
            "picks": list(picks),
            **more,
        }
        await send_json(ana_ch, message)

    for house in ("house_flambeau", "house_elsewhere"):
        await choose(house)
        refused = await recv_result(ana_ch, "h")
        assert (refused["status"], refused["reason"]) == ("refused", "invalid")
        assert "elsewhere" not in refused["words"]
    now = stored()
    magus = Put(
        actor=Desk(),
        read=RecordsRead({"ch-ana": now.version}),
        record=replace(now.record, type="magus"),
        words="Set.",
    )
    assert isinstance(writer.submit(magus).result(5), Applied)
    for house, picks, pending in (
        ("house_flambeau", (pick,), []),
        ("house_merinita", (), [(1, 46)]),
    ):
        await choose(house, *picks)
        joined = await recv_result(ana_ch, "h")
        (check,) = joined["checks"]
        assert (check["step"], check["mark"], check["page"]) == ("House", "✔", 46)
        assert [(line["amount"], line["page"]) for line in check["pending"]] == pending
        assert "vf_from_elsewhere" not in json.dumps(joined)

    # A House of Origin is only for who holds what gives one (DE p. 84).
    guest = TakenEntry(id="vf_guest_of_house_criamon")
    held = (*stored().record.virtues_and_flaws, guest)
    for origin in ("house_merinita", "house_criamon", "house_elsewhere"):
        before = stored()
        await choose("house_criamon", origin=origin)
        refused = await recv_result(ana_ch, "h")
        assert (refused["status"], refused["reason"]) == ("refused", "invalid")
        assert origin not in refused["words"] and stored() == before
        edit_ana(writer, saga_path, house="house_criamon", virtues_and_flaws=held)
    await choose("house_criamon", origin="house_merinita")
    assert (await recv_result(ana_ch, "h"))["status"] == "applied"
    saved = stored().record
    (guest,) = (e for e in saved.virtues_and_flaws if e.id == guest.id)
    assert saved.house == "house_criamon"
    assert [chosen.value for chosen in guest.choices] == ["house_merinita"]

    monkeypatch.setattr(host, "_limits", Limits(max_message=4096, max_strikes=99))
    for bad in (
        choose("Not Plain!"),
        choose("house_criamon", origin="Not Plain!"),
        choose("house_flambeau", {**NOT_OFFERED, "grant": None}),
        choose(
            "house_flambeau", {**NOT_OFFERED, "choices": [{**IGNEM, "value": " a"}]}
        ),
        choose("house_flambeau", *[NOT_OFFERED] * 21),
        choose(None, opens=["house_flambeau"]),
    ):
        await bad
        while (got := await recv_json(ana_ch))["type"] == "view_update":
            pass
        assert (got["type"], got["code"]) == ("error", "malformed")
    ana_pipe.close_peer()


async def test_choosing_a_mythic_companion_kind_over_wire(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    edit_ana(writer, saga_path, play_state="In Creation")
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    pick = {"choice": "free_virtue", "id": "vf_demonic_might"}

    async def choose(kind: str | None, *picks: object, **more: object) -> None:
        with SagaReader.open(saga_path) as saga:
            version = saga.get(Character, "ch-ana").version
        message = {
            "type": "choose_mythic_kind",
            "request_id": "k",
            "character_id": "ch-ana",
            "read": {"ch-ana": version},
            "as_role": "player",
            "kind": kind,
            "picks": list(picks),
            **more,
        }
        await send_json(ana_ch, message)

    def saved() -> object:
        with SagaReader.open(saga_path) as saga:
            ana = saga.get(Character, "ch-ana")
            return saga.change_counter, saga.diary(), ana

    before = saved()
    for kind in ("kind_devil_child", "kind_elsewhere"):
        await choose(kind)
        refused = await recv_result(ana_ch, "k")
        assert saved() == before
        assert (refused["status"], refused["reason"]) == ("refused", "invalid")
        assert "elsewhere" not in refused["words"]
    edit_ana(writer, saga_path, type="Mythic Companion")
    # None of the options, so it is saved and marked, and of the realm asked for.
    sight = {"choice": "free_virtue", "id": "vf_second_sight", "realm": "faerie"}
    await choose("kind_devil_child", sight)
    (check,) = (await recv_result(ana_ch, "k"))["checks"]
    assert check["mark"] == "✘"
    with SagaReader.open(saga_path) as saga:
        taken = saga.get(Character, "ch-ana").record.virtues_and_flaws
    assert [t.realm for t in taken if t.id == "vf_second_sight"] == ["faerie"]
    # What it gives in turn may have its realm said, by its id alone.
    blood = {
        "choice": "free_virtue",
        "id": "vf_strong_faerie_blood",
        "choices": [{"blank": "heritage", "value": "dwarf_blood"}],
    }
    second = {"id": "vf_second_sight", "realm": "divine"}
    await choose("kind_devil_child", {**blood, "gives": [second]})
    assert (await recv_result(ana_ch, "k"))["status"] == "applied"
    with SagaReader.open(saga_path) as saga:
        taken = saga.get(Character, "ch-ana").record.virtues_and_flaws
    assert [t.realm for t in taken if t.id == "vf_second_sight"] == ["divine"]
    before = saved()
    for given in ([second, second], [{**second, "id": "vf_hex"}]):
        await choose("kind_devil_child", {**blood, "gives": given})
        assert (await recv_result(ana_ch, "k"))["status"] == "refused"
        assert saved() == before
    await choose("kind_devil_child", pick)
    (check,) = (await recv_result(ana_ch, "k"))["checks"]
    assert (check["mark"], check["page"]) == ("✔", 56)
    before = saved()

    monkeypatch.setattr(host, "_limits", Limits(max_message=4096, max_strikes=99))
    for bad in (
        choose("Not Plain!"),
        choose("kind_devil_child", {**NOT_OFFERED, "grant": None}),
        choose("kind_devil_child", {**blood, "gives": [second] * 21}),
        choose("kind_devil_child", {**blood, "gives": [{"id": "vf_second_sight"}]}),
        choose("kind_devil_child", {**blood, "gives": [{**second, "gives": []}]}),
        choose("kind_devil_child", *[NOT_OFFERED] * 21),
        choose(None, opens=["kind_devil_child"]),
    ):
        await bad
        while (got := await recv_json(ana_ch))["type"] == "view_update":
            pass
        assert (got["type"], got["code"]) == ("error", "malformed")
    assert saved() == before
    ana_pipe.close_peer()


def block(name: str, *abilities: str) -> dict[str, object]:
    """Ability Block of a group the player names, with these in it."""
    answers = [("abilities", "named"), ("name of the group", name)]
    answers += [("abilities in it", each) for each in abilities]
    choices = [{"blank": blank, "value": value} for blank, value in answers]
    return {"id": "vf_ability_block", "choices": choices}


#: One that gives a Prohibition outright, and the realm that is said to be of.
SERVANT: dict[str, Any] = {
    "id": "vf_servant_of_the_land",
    "choices": [{"blank": "land", "value": "Rhine"}],
}
OF_FAERIE = {"choice": "", "id": "vf_prohibition", "realm": "faerie"}
NOT_OFFERED = {"choice": "not_offered", "id": "vf_tough"}


async def test_taking_and_dropping_over_wire(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    edit_ana(writer, saga_path, play_state="In Creation", virtues_and_flaws=())
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    sg_ch, sg_pipe, _ = await join_and_sign_in(host, identity.pin, "sg", "storyguide")

    def stored() -> Stored[Character]:
        with SagaReader.open(saga_path) as saga:
            return saga.get(Character, "ch-ana")

    async def ask(verb: str, role: Role = "player", **more: object) -> dict[str, Any]:
        take = verb == "take"
        message = {
            "type": "change_virtues_and_flaws" if take else "drop_virtue_or_flaw",
            "request_id": "v",
            "character_id": "ch-ana",
            "read": {"ch-ana": stored().version},
            "as_role": role,
            **({"takes": [more]} if take else more),
        }
        channel = ana_ch if role == "player" else sg_ch
        await send_json(channel, message)
        while (got := await recv_json(channel))["type"] == "view_update":
            pass
        return got

    focus = {"id": "vf_minor_magical_focus", "choices": [CANDLES]}
    assert (await ask("take", **focus))["status"] == "applied"
    (taken,) = stored().record.virtues_and_flaws
    assert taken.copy_id and bare([taken]) == (
        taken_as("vf_minor_magical_focus", "candles"),
    )
    sight = {"id": "vf_second_sight", "realm": "faerie"}
    for asked in (sight, {**SERVANT, "picks": [OF_FAERIE]}):
        assert (await ask("take", **asked))["status"] == "applied"
        (_, own, *given) = stored().record.virtues_and_flaws
        assert own.id == asked["id"] and (given or [own])[-1].realm == "faerie"
        assert (await ask("drop", copy_id=own.copy_id))["status"] == "applied"

    def kept() -> tuple[object, ...]:
        with SagaReader.open(saga_path) as saga:
            return saga.change_counter, saga.diary(), saga.get(Character, "ch-ana")

    before = kept()
    for refused in (
        await ask("drop", copy_id="not_held"),
        await ask("take", id="vf_redcap", picks=[NOT_OFFERED]),
        await ask("take", id="vf_tough", realm="magic"),
        await ask("take", **SERVANT, picks=[{**OF_FAERIE, "id": sight["id"]}]),
        await ask("take", **SERVANT, picks=[OF_FAERIE, OF_FAERIE]),
        await ask("take", id=focus["id"], choices=[CANDLES, {**CANDLES, "value": "b"}]),
        await ask("take", **block("Street skills")),
        await ask("take", **block("Street skills", "ab_guile", "ab_guile")),
        await ask("take", **block("Street skills", "ab_guile", "vf_tough")),
        await ask("take", **block("Street skills", "ab_no_such")),
        await ask("take", id="vf_ability_block", choices=[LOGIC, IN_THE_GROUP]),
    ):
        assert (refused["status"], refused["reason"]) == ("refused", "invalid")
        assert "_" not in refused["words"]
    assert kept() == before
    assert (await ask("drop", copy_id=taken.copy_id))["status"] == "applied"
    assert stored().record.virtues_and_flaws == ()

    edit_ana(writer, saga_path, stamina=1)
    finishing = FinishCreation(
        actor=Desk(),
        read=RecordsRead({"ch-ana": stored().version}),
        character_id="ch-ana",
    )
    assert isinstance(writer.submit(finishing).result(5), Applied)
    refused = await ask("take", id="vf_tough")
    assert (refused["status"], refused["reason"]) == ("refused", "not permitted")
    assert stored().record.virtues_and_flaws == ()
    assert (await ask("take", "storyguide", id="vf_tough"))["status"] == "applied"
    (taken,) = stored().record.virtues_and_flaws
    assert taken.grant and taken.grant.gained == "gained In Play"

    # Who is of House Criamon already can't become its guest In Play.
    place_ana(writer, saga_path, type="magus", house="house_criamon")
    before = kept()
    refused = await ask("take", "storyguide", id="vf_guest_of_house_criamon")
    assert (refused.get("reason"), refused.get("words")) == (
        "invalid",
        "They are already a member of House Criamon.",
    )

    monkeypatch.setattr(host, "_limits", Limits(max_message=4096, max_strikes=99))
    for more in (
        {"id": "Not Plain!"},
        {"detail": "candles"},
        *(
            {"choices": [{**CANDLES, **odd}]}
            for odd in (
                *({"value": value} for value in (" a", "", "a" * 201, 1)),
                *({"blank": blank} for blank in ("", "Focus", "fo-cus")),
                {"detail": " a"},
                {"grant": None},
            )
        ),
        {"choices": [CANDLES] * 51},
        block("a" * 201, "ab_guile"),
        block("Street skills", "Not Plain!" * 21),
        {"grant": None},
        {"gained": "in Twilight"},
        {"copy_id": "made_up"},
        {"by_copy": "made_up"},
        {"giver": "vf_redcap"},
        *({"realm": realm} for realm in ("mundane", "Magic", "", 1)),
        {"picks": [{**NOT_OFFERED, "id": "Not Plain!"}]},
        {"picks": [{**NOT_OFFERED, "grant": None}]},
        {"picks": [{**NOT_OFFERED, "realm": "mundane"}]},
        {"picks": [NOT_OFFERED] * 21},
        # One that answers no choice is there to say a realm.
        {**SERVANT, "picks": [{"choice": "", "id": "vf_prohibition"}]},
    ):
        got = await ask("take", **{"id": "vf_tough", **more})
        assert (got["type"], got["code"]) == ("error", "malformed")
    # A drop names the copy, so an entry's id is no part of it.
    for more in ({}, {"copy_id": ""}, {"copy_id": "held", "id": "vf_tough"}):
        got = await ask("drop", **more)
        assert (got["type"], got["code"]) == ("error", "malformed")
    assert kept() == before
    ana_pipe.close_peer()
    sg_pipe.close_peer()


async def test_abandoned_at_wire_validation_and_in_play_closure(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Over the wire, malformed abandoned_at values are refused at the decoder,
    impossible ages (< apprenticed_at or > current age) are refused with nothing
    written, and abandoned_at is closed to a player's plain edit In Play."""
    edit_ana(
        writer,
        saga_path,
        play_state="In Creation",
        type="companion",
        year_of_birth=1198,
        apprenticed_at=10,
        virtues_and_flaws=(
            TakenEntry(id="vf_the_gift"),
            TakenEntry(id="vf_abandoned_apprentice"),
        ),
    )
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    monkeypatch.setattr(host, "_limits", Limits(max_message=4096, max_strikes=99))

    async def put_fields(req_id: str, **changed: Any) -> dict[str, Any]:
        with SagaReader.open(saga_path) as saga:
            stored = saga.get(Character, "ch-ana")
            view = seat_view(saga, Viewer("ana", "player"))
        seen = next(r.fields for r in view.records if r.fields["id"] == "ch-ana")
        base = {k: v for k, v in seen.items() if k != "id"}
        await send_json(
            ana_ch,
            {
                "type": "put",
                "request_id": req_id,
                "kind": "character",
                "id": "ch-ana",
                "fields": {**base, **changed},
                "read": {"ch-ana": stored.version},
                "words": "Updated.",
                "as_role": "player",
            },
        )
        return await recv_answer(ana_ch)

    before = saga_snapshot(saga_path)
    for idx, bad_val in enumerate((-1, True, 17.5, "17")):
        got = await put_fields(f"mal-{idx}", abandoned_at=bad_val)
        assert (got["type"], got["code"]) == ("error", "malformed")
    assert saga_snapshot(saga_path) == before

    for idx, bad_fields in enumerate(
        (
            {"abandoned_at": 9},  # before apprenticed_at (10)
            {"abandoned_at": 23},  # past age (22)
        )
    ):
        got = await put_fields(f"inv-{idx}", **bad_fields)
        assert (got["status"], got["reason"]) == ("refused", "invalid")
    assert saga_snapshot(saga_path) == before

    ok = await put_fields("ok-1", abandoned_at=17)
    assert ok["status"] == "applied"
    with SagaReader.open(saga_path) as saga:
        assert saga.get(Character, "ch-ana").record.abandoned_at == 17

    # Move In Play; player can no longer edit abandoned_at.
    with SagaReader.open(saga_path) as saga:
        version = saga.get(Character, "ch-ana").version
    fin = FinishCreation(
        actor=Desk(), read=RecordsRead({"ch-ana": version}), character_id="ch-ana"
    )
    assert isinstance(writer.submit(fin).result(5), Applied)
    before = saga_snapshot(saga_path)
    closed = await put_fields("closed-1", abandoned_at=18)
    assert (closed["status"], closed["reason"]) == ("refused", "invalid")
    assert "'abandoned_at'" in closed["words"]
    assert saga_snapshot(saga_path) == before
    ana_pipe.close_peer()


async def test_magical_tradition_is_chosen_over_wire(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Over the wire, a player chooses House Ex Miscellanea + Beast Masters,
    switches to Tempestaria with an 'or similar' swap, leaves with
    clear_tradition, is refused In Play while storyguide changes membership
    only, and switch_tradition has no wire message."""
    edit_ana(writer, saga_path, play_state="In Creation", type="magus")
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    sg_ch, sg_pipe, _ = await join_and_sign_in(
        host, identity.pin, "sg", role="storyguide"
    )
    monkeypatch.setattr(host, "_limits", Limits(max_message=99_999, max_strikes=99))

    async def send_as(
        ch: SecureChannel, role: str, message: dict[str, Any]
    ) -> dict[str, Any]:
        with SagaReader.open(saga_path) as saga:
            ver = saga.get(Character, "ch-ana").version
        await send_json(
            ch,
            {
                "request_id": "t",
                "character_id": "ch-ana",
                "read": {"ch-ana": ver},
                "as_role": role,
                **message,
            },
        )
        return await recv_answer(ch)

    joined = await send_as(
        ana_ch,
        "player",
        {
            "type": "choose_house",
            "house": "house_ex_miscellanea",
            "tradition_id": "tradition_beast_masters",
            "tradition_picks": [
                {
                    "choice": "focus",
                    "id": "vf_minor_magical_focus",
                    "choices": [{"blank": "focus", "value": "wolves"}],
                }
            ],
        },
    )
    assert joined["status"] == "applied"
    assert any(c["step"] == "Tradition" for c in joined["checks"])

    swapped = await send_as(
        ana_ch,
        "player",
        {
            "type": "choose_tradition",
            "tradition_id": "tradition_tempestaria",
            "house_picks": [{"choice": "major_virtue", "id": "vf_shapeshifter"}],
        },
    )
    assert swapped["status"] == "applied"
    with SagaReader.open(saga_path) as saga:
        ana = saga.get(Character, "ch-ana").record
    assert ana.tradition_id == "tradition_tempestaria"
    assert any(t.id == "vf_shapeshifter" for t in ana.virtues_and_flaws)

    cleared = await send_as(
        ana_ch,
        "player",
        {
            "type": "choose_house",
            "house": "house_ex_miscellanea",
            "clear_tradition": True,
        },
    )
    assert cleared["status"] == "applied"
    quick = await send_as(
        ana_ch,
        "player",
        {"type": "choose_tradition", "tradition_name": "Witches of the Fen"},
    )
    assert quick["status"] == "applied"

    # Rejoin Beast Masters so the In Play test verifies listed entries survive.
    rejoined = await send_as(
        ana_ch,
        "player",
        {
            "type": "choose_tradition",
            "tradition_id": "tradition_beast_masters",
            "picks": [
                {
                    "choice": "focus",
                    "id": "vf_minor_magical_focus",
                    "choices": [{"blank": "focus", "value": "wolves"}],
                }
            ],
        },
    )
    assert rejoined["status"] == "applied"

    before = saga_snapshot(saga_path)
    await send_json(
        sg_ch,
        {
            "type": "switch_tradition",
            "request_id": "bad",
            "tradition_id": "tradition_beast_masters",
            "offered": False,
            "as_role": "storyguide",
        },
    )
    mal = await recv_answer(sg_ch)
    assert (mal["type"], mal["code"]) == ("error", "malformed")
    assert saga_snapshot(saga_path) == before

    # Move In Play so player choice is refused while storyguide changes only membership.
    with SagaReader.open(saga_path) as saga:
        ver = saga.get(Character, "ch-ana").version
    assert isinstance(
        writer.submit(
            FinishCreation(
                actor=Desk(), read=RecordsRead({"ch-ana": ver}), character_id="ch-ana"
            )
        ).result(5),
        Applied,
    )
    with SagaReader.open(saga_path) as saga:
        in_play_ana = saga.get(Character, "ch-ana").record
    kept_vf_ids = sorted(t.id for t in in_play_ana.virtues_and_flaws)
    kept_abilities = [(a.id, a.xp) for a in in_play_ana.abilities]

    before = saga_snapshot(saga_path)
    denied = await send_as(
        ana_ch,
        "player",
        {"type": "choose_tradition", "tradition_id": "tradition_nemthengacha"},
    )
    assert (denied["status"], denied["reason"]) == ("refused", "not permitted")
    assert saga_snapshot(saga_path) == before

    sg_ok = await send_as(
        sg_ch,
        "storyguide",
        {"type": "choose_tradition", "tradition_id": "tradition_nemthengacha"},
    )
    assert sg_ok["status"] == "applied"
    with SagaReader.open(saga_path) as saga:
        ana = saga.get(Character, "ch-ana").record
    assert ana.tradition_id == "tradition_nemthengacha"
    assert sorted(t.id for t in ana.virtues_and_flaws) == kept_vf_ids
    assert [(a.id, a.xp) for a in ana.abilities] == kept_abilities
    ana_pipe.close_peer()
    sg_pipe.close_peer()
