"""Who may tire, rest and mark which character, and Fatigue over the Remote
seat Wire seam (docs/threat-model-remote-seats.md)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    Falls,
    assert_refused_unchanged,
    diary_read,
    new_saga,
    saga_snapshot,
    writer_on,
)
from seat_kit import (
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    join_and_sign_in,
    recv_json,
    saga_path_fixture,  # noqa: F401
    send_json,
    writer_fixture,  # noqa: F401
)
from seat_permissions_kit import ANA, BEN, BENS, OTHER_SG, SEEN, SG, UNSEEN, outcome

from armarius.commands import (
    Actor,
    Applied,
    Create,
    Desk,
    FatigueRoll,
    Put,
    RecordsRead,
    Rest,
    RestEveryone,
    RollEvent,
    Seat,
    SetFatigueMarks,
    SingleWriter,
)
from armarius.records import Character, SagaDate
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost
from armarius.remote.limits import Limits
from armarius.seats import Role, Viewer
from armarius.store import SagaReader

#: What only a Fatigue Command or the date changes, with a value to try.
FATIGUE = {
    "short_term_fatigue": 1,
    "long_term_fatigue": 1,
    "not_resting": True,
    "travelling_hard": True,
    "travelling_on_foot": True,
    "baneful_circumstances": True,
    "fatigue_counts_from": SagaDate(year=1219, month=3, day=1),
    "tonights_sleep": "sound",
    "night_terrors_sleeping_until": SagaDate(year=1230, month=3, day=1),
    "reserves_on": True,
    "reserves_used_on": SagaDate(year=1219, month=3, day=1),
}


def tired(tmp_path: Path) -> Path:
    people = (replace(each, short_term_fatigue=2) for each in (SEEN, BENS, UNSEEN))
    return new_saga(tmp_path, *people)


def admit(writer: SingleWriter) -> None:
    roles: dict[Role, tuple[str, ...]] = {
        "player": ("ana", "ben"),
        "storyguide": ("sg", "other"),
    }
    for role, seats in roles.items():
        for seat in seats:
            writer.admit(seat, role)


@pytest.mark.parametrize(
    ("actor", "who", "expected"),
    [
        (ANA, "anas", "applied"),
        (SG, "bens", "applied"),
        (Desk(), "anas", "applied"),
        (ANA, "bens", "not permitted"),
        (OTHER_SG, "bens", "not permitted"),
        (Desk(), "bens", "not permitted"),
        # Hidden and absent, answered alike.
        (ANA, "unseen", "not permitted"),
        (ANA, "nobody", "not permitted"),
        (Seat("stranger"), "anas", "revoked"),
    ],
)
def test_who_may_tire_rest_or_mark_which_character(
    tmp_path: Path, actor: Actor, who: str, expected: str
) -> None:
    path, dice = tired(tmp_path), Falls(2)
    heard: list[RollEvent] = []

    def asked(version: int) -> dict[str, Any]:
        read = RecordsRead({who: version})
        return {"actor": actor, "read": read, "character_id": who}

    marks: dict[str, Any] = {
        "not_resting": True,
        "travelling_hard": True,
        "travelling_on_foot": False,
        "baneful_circumstances": False,
    }
    with writer_on(path, dice=dice) as writer:
        admit(writer)
        writer.on_roll(heard.append)
        if expected != "applied":
            for command in (
                FatigueRoll(**asked(1)),
                Rest(**asked(1), to="all"),
                SetFatigueMarks(**asked(1), **marks),
            ):
                assert_refused_unchanged(
                    writer, path, command, reason=expected, dice=dice
                )
            assert heard == []
            return
        for command in (
            FatigueRoll(**asked(1)),
            Rest(**asked(2), to="all"),
            SetFatigueMarks(**asked(3), **marks),
        ):
            assert outcome(writer.submit(command).result(10)) == "applied"
    seat_id = actor.id if isinstance(actor, Seat) else ""
    with SagaReader.open(path) as saga:
        assert [entry.actor for entry in saga.diary()] == [seat_id] * 3
        assert saga.get(Character, who).record.travelling_hard


def test_only_a_storyguide_rests_everyone_and_hears_of_none_they_cant_read(
    tmp_path: Path,
) -> None:
    path = tired(tmp_path)
    with writer_on(path) as writer:
        admit(writer)
        for actor in (ANA, BEN):
            assert_refused_unchanged(
                writer, path, RestEveryone(actor=actor), reason="not permitted"
            )
        done = writer.submit(RestEveryone(actor=OTHER_SG)).result(10)
        # Alike with nobody tired, so neither answer tells of one kept from them.
        again = writer.submit(RestEveryone(actor=OTHER_SG)).result(10)
    assert isinstance(done, Applied) and isinstance(again, Applied)
    assert done.event is not None and again.event is not None
    with SagaReader.open(path) as saga:
        assert not any(c.record.short_term_fatigue for c in saga.find(Character))
        told = {
            seat: [entry.words for entry in diary_read(saga, Viewer(seat, role))]
            for seat, role in (("ana", "player"), ("other", "storyguide"))
        }
    assert told["ana"] == ["Tytalus rested. They are Fresh."]
    assert sorted(told["other"]) == [
        "Everyone rested.",
        "Everyone rested.",
        "Tytalus rested. They are Fresh.",
    ]


@pytest.mark.parametrize("name", list(FATIGUE))
@pytest.mark.parametrize("actor", [ANA, Desk()])
def test_no_edit_changes_fatigue_and_no_new_character_brings_any(
    tmp_path: Path, name: str, actor: Actor
) -> None:
    kept = replace(SEEN, short_term_fatigue=2, long_term_fatigue=2)
    path = new_saga(tmp_path, kept)
    changed: dict[str, Any] = {name: FATIGUE[name]}
    edited = replace(kept, name="Tytalus the Elder", covenant_id=None, **changed)
    new = Character(id="", name="New", owner="ana", play_state="In Creation", **changed)
    with writer_on(path) as writer:
        admit(writer)
        put = Put(
            actor=actor, read=RecordsRead({"anas": 1}), record=edited, words="Edited."
        )
        create = Create(actor=actor, record=new, words="Created.")
        for asked in (put, create):
            assert outcome(writer.submit(asked).result(10)) in ("applied", "invalid")
    with SagaReader.open(path) as saga:
        for stored in saga.find(Character):
            was = kept if stored.record.id == "anas" else Character(id="", name="")
            assert getattr(stored.record, name) == getattr(was, name)


async def test_fatigue_commands_over_wire(
    host: RemoteHost,
    identity: ident.HostIdentity,
    saga_path: Path,
    writer: SingleWriter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    version = 1

    async def ask(kind: str, **sent: Any) -> dict[str, Any]:
        envelope = {"type": kind, "request_id": "r1", "as_role": "player"}
        named = {"character_id": "ch-ana", "read": {"ch-ana": version}}
        if kind == "rest_everyone":
            named = {}
        await send_json(ana_ch, {**envelope, **named, **sent})
        answer = await recv_json(ana_ch)
        while answer["type"] == "view_update":
            answer = await recv_json(ana_ch)
        return answer

    def ana() -> Character:
        with SagaReader.open(saga_path) as saga:
            return saga.get(Character, "ch-ana").record

    answer = await ask("rest", to={"short_term": 3, "long_term": 1})
    assert answer["status"] == "applied"
    assert (ana().short_term_fatigue, ana().long_term_fatigue) == (3, 1)
    version = 2
    assert (await ask("rest", to="one"))["status"] == "applied"
    version = 3
    marks = {
        "not_resting": True,
        "travelling_hard": False,
        "travelling_on_foot": False,
        "baneful_circumstances": False,
    }
    assert (await ask("set_fatigue_marks", **marks))["status"] == "applied"
    assert ana().not_resting
    version = 4
    rolled = await ask("fatigue_roll", cant_botch=True)
    (made,) = rolled["rolls"]
    assert [(line["label"], line["amount"]) for line in made["lines"]] == [
        ("Stamina", 0),
        ("Fatigue (Tired)", -3),
    ]
    assert ana().short_term_fatigue == 2 + (not made["met"])
    refused = await ask("rest_everyone")
    assert (refused["reason"], refused["words"]) == (
        "not permitted",
        "A player may not make that change.",
    )

    # What it costs, and how many levels a saga keeps, aren't the asker's to say.
    monkeypatch.setattr(host, "_limits", Limits(max_message=4096, max_strikes=99))
    heard: list[RollEvent] = []
    writer.on_roll(heard.append)
    before = saga_snapshot(saga_path)
    for kind, bad in (
        ("rest", {"to": {"short_term": 101, "long_term": 0}}),
        ("rest", {"to": {"short_term": 0, "long_term": -1}}),
        ("rest", {"to": "none"}),
        ("set_fatigue_marks", {"not_resting": True}),
        ("fatigue_roll", {"cost": 0}),
        ("fatigue_roll", {"ease_factor": 0}),
        ("fatigue_roll", {"mode": "simple"}),
    ):
        answer = await ask(kind, **bad)
        assert (answer["type"], answer["code"]) == ("error", "malformed")
    assert (saga_snapshot(saga_path), heard) == (before, [])
    ana_pipe.close_peer()
