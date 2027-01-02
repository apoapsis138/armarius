"""Who may wound, heal by hand, kill and bring back which character, and those
Commands over the Remote seat Wire seam (docs/threat-model-remote-seats.md)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any, Literal

import pytest
from conftest import (
    INFO,
    assert_refused_unchanged,
    diary_read,
    new_saga,
    saga_snapshot,
    writer_on,
)
from rules_kit import wound
from seat_kit import (
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    join_and_sign_in,
    recv_json,
    saga_path_fixture,  # noqa: F401
    send_json,
    writer_fixture,  # noqa: F401
)
from seat_permissions_kit import ANA, BENS, OTHER_SG, SEEN, SG, UNSEEN, outcome

from armarius.commands import (
    Actor,
    Command,
    Create,
    Desk,
    Put,
    RecordsRead,
    RecordWound,
    RefusedFor,
    RemoveWound,
    Seat,
    SetDeathProphecyMet,
    SetEpitaph,
    SingleWriter,
    TakeBackDeath,
)
from armarius.records import MOST_DAMAGE, MOST_EPITAPH, Character, TakenEntry
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost
from armarius.remote.limits import Limits
from armarius.seats import Viewer, seat_view
from armarius.store import SagaReader

TODAY = INFO.date
HURT = wound("Heavy")
DEATH: dict[str, Any] = {
    "dead_on": TODAY,
    "death_cause": "injury",
    "death_past_soak": 30,
}
Answer = Literal["applied"] | RefusedFor
ALIVE = Character(id="", name="")
#: What only a Command or the date changes, with a value to try.
CLOSED: dict[str, dict[str, Any]] = {
    "wounds": {"wounds": ()},
    "a death": DEATH,
    "an epitaph": {**DEATH, "epitaph": "Brave."},
    "death_prophecy_met": {"death_prophecy_met": True},
}


def hurt(who: Character) -> Character:
    prophecy = TakenEntry(id="vf_death_prophecy", copy_id="fate")
    held = (*who.virtues_and_flaws, prophecy)
    return replace(who, wounds=(HURT,), virtues_and_flaws=held)


def admit(writer: SingleWriter) -> None:
    for player in ("ana", "ben"):
        writer.admit(player, "player")
    for storyguide in ("sg", "other"):
        writer.admit(storyguide, "storyguide")


@pytest.mark.parametrize(
    ("actor", "who", "acts", "runs"),
    [
        (ANA, "anas", "applied", "not permitted"),
        (SG, "bens", "applied", "applied"),
        (Desk(), "anas", "applied", "applied"),
        (ANA, "bens", "not permitted", "not permitted"),
        (OTHER_SG, "bens", "not permitted", "not permitted"),
        (Desk(), "bens", "not permitted", "not permitted"),
        # Hidden and absent, answered alike.
        (ANA, "unseen", "not permitted", "not permitted"),
        (ANA, "nobody", "not permitted", "not permitted"),
        (Seat("stranger"), "anas", "revoked", "revoked"),
    ],
)
def test_who_may_wound_kill_and_bring_back_which_character(
    tmp_path: Path, actor: Actor, who: str, acts: Answer, runs: Answer
) -> None:
    alive = [hurt(each) for each in (SEEN, BENS, UNSEEN)]
    living = new_saga(tmp_path, *alive)
    dead = new_saga(
        tmp_path,
        *(replace(each, **DEATH) for each in alive),
        info=replace(INFO, name="Dead"),
    )
    asked: dict[str, Any] = {
        "actor": actor,
        "read": RecordsRead({who: 1}),
        "character_id": who,
    }
    tries: list[tuple[Path, Command, Answer]] = [
        (living, RecordWound(**asked, cause="injury", harm="Light"), acts),
        (dead, SetEpitaph(**asked, text="Brave."), acts),
        (living, RemoveWound(**asked, wound_id="w-1"), runs),
        (living, SetDeathProphecyMet(**asked, met=True), runs),
        (dead, TakeBackDeath(**asked), runs),
    ]
    for path, command, expected in tries:
        with SagaReader.open(path) as saga:
            stored = saga.look_up(who)
        if stored is not None and expected == "applied":
            command = replace(command, read=RecordsRead({who: stored.version}))
        with writer_on(path) as writer:
            admit(writer)
            if expected == "applied":
                assert outcome(writer.submit(command).result(10)) == "applied"
            else:
                refused = assert_refused_unchanged(
                    writer, path, command, reason=expected
                )
                absent = replace(
                    command, character_id="absent", read=RecordsRead({"absent": 1})
                )
                if who in ("unseen", "nobody"):
                    assert refused == assert_refused_unchanged(writer, path, absent)
    seat_id = actor.id if isinstance(actor, Seat) else ""
    for path in (living, dead):
        with SagaReader.open(path) as saga:
            told = [entry.actor for entry in saga.diary()]
        applied = [each for each in tries if each[0] == path and each[2] == "applied"]
        assert told == [seat_id] * len(applied)


@pytest.mark.parametrize("dead", [False, True])
@pytest.mark.parametrize("name", list(CLOSED))
@pytest.mark.parametrize("actor", [ANA, SG, Desk()])
def test_no_edit_wounds_heals_or_kills_and_no_new_character_is_hurt(
    tmp_path: Path, name: str, actor: Actor, dead: bool
) -> None:
    kept = hurt(SEEN)
    if dead:
        kept = replace(kept, **DEATH, epitaph="Kind.", death_prophecy_met=True)
    path = new_saga(tmp_path, kept)
    tried = {field: getattr(ALIVE, field) for field in CLOSED[name]}
    if not dead or name == "wounds":
        tried = CLOSED[name]
    # The living have no epitaph.
    if dead and "dead_on" in tried:
        tried["epitaph"] = ""
    edited = replace(kept, name="Tytalus the Elder", **tried)
    changed = {"wounds": (HURT,)} if name == "wounds" else CLOSED[name]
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
            for field in CLOSED[name]:
                assert getattr(stored.record, field) == getattr(was, field)


def test_only_their_storyguide_reads_whether_a_death_prophecy_is_met(
    tmp_path: Path,
) -> None:
    path = new_saga(tmp_path, hurt(BENS))
    with writer_on(path) as writer:
        admit(writer)
        asked = SetDeathProphecyMet(
            actor=SG, read=RecordsRead({"bens": 1}), character_id="bens", met=True
        )
        assert outcome(writer.submit(asked).result(10)) == "applied"
    with SagaReader.open(path) as saga:
        player = seat_view(saga, Viewer("ben", "player"))
        storyguide = seat_view(saga, Viewer("sg", "storyguide"))
        assert diary_read(saga, Viewer("ben", "player")) == ()
        assert len(diary_read(saga, Viewer("sg", "storyguide"))) == 1
    assert "death_prophecy_met" not in player.records[0].fields
    assert storyguide.records[0].fields["death_prophecy_met"] is True


async def test_wound_and_death_commands_over_wire(
    host: RemoteHost,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    sg_ch, sg_pipe, _ = await join_and_sign_in(host, identity.pin, "sg", "storyguide")

    def ana() -> tuple[Character, int]:
        with SagaReader.open(saga_path) as saga:
            stored = saga.get(Character, "ch-ana")
            return stored.record, stored.version

    async def ask(kind: str, role: str = "player", **sent: Any) -> dict[str, Any]:
        channel = ana_ch if role == "player" else sg_ch
        whole = {
            "type": kind,
            "request_id": "r1",
            "as_role": role,
            "character_id": "ch-ana",
            "read": {"ch-ana": ana()[1]},
        }
        await send_json(channel, {**whole, **sent})
        while (answer := await recv_json(channel))["type"] == "view_update":
            pass
        return answer

    by_level = await ask("record_wound", cause="disease", harm="Light")
    assert by_level["status"] == "applied"
    assert (await ask("record_wound", cause="injury", harm=6))["status"] == "applied"
    first, second = ana()[0].wounds
    assert (first.cause, second.level) == ("disease", "Medium")
    before = saga_snapshot(saga_path)
    twice = {"cause": "injury", "harm": 6, "read": {"ch-ana": ana()[1] - 1}}
    assert (await ask("record_wound", **twice))["reason"] == "stale"
    for kind, sent in (
        ("remove_wound", {"wound_id": first.id}),
        ("take_back_death", {}),
        ("set_death_prophecy_met", {"met": True}),
    ):
        assert (await ask(kind, **sent))["reason"] == "not permitted"
    assert saga_snapshot(saga_path) == before
    killed = await ask("record_wound", cause="injury", harm=MOST_DAMAGE)
    assert killed["status"] == "applied"
    assert (await ask("set_epitaph", text="Brave."))["status"] == "applied"
    assert ana()[0].epitaph == "Brave."
    for kind, sent in (
        ("take_back_death", {}),
        ("remove_wound", {"wound_id": first.id}),
        ("set_death_prophecy_met", {"met": False}),
    ):
        assert (await ask(kind, "storyguide", **sent))["status"] == "applied"
    assert ana()[0].dead_on is None
    assert first not in ana()[0].wounds

    monkeypatch.setattr(host, "_limits", Limits(max_message=4096, max_strikes=99))
    before = saga_snapshot(saga_path)
    for kind, bad in (
        ("record_wound", {"cause": "injury", "harm": MOST_DAMAGE + 1}),
        ("record_wound", {"cause": "injury", "harm": -1}),
        ("record_wound", {"cause": "injury", "harm": True}),
        ("record_wound", {"cause": "injury", "harm": "Dead"}),
        ("record_wound", {"cause": "hunger", "harm": "Light"}),
        ("record_wound", {"cause": "injury", "harm": 9, "soak": 0}),
        ("record_wound", {"harm": "Light"}),
        ("remove_wound", {"wound_id": "../w"}),
        ("set_death_prophecy_met", {"met": 1}),
        ("set_epitaph", {"text": "x" * (MOST_EPITAPH + 1)}),
    ):
        assert (await ask(kind, **bad))["code"] == "malformed"
    assert saga_snapshot(saga_path) == before
    ana_pipe.close_peer()
    sg_pipe.close_peer()
