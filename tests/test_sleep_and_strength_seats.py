"""Who may roll for whose sleep, draw on whose Reserves of Strength and say whose
Lingering Injury is aggravated, and those Commands over the Remote seat Wire
seam (docs/threat-model-remote-seats.md)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any, Literal

import pytest
from conftest import (
    Falls,
    assert_refused_unchanged,
    new_saga,
    saga_snapshot,
    writer_on,
)
from rules_kit import MUNDANE
from seat_kit import (
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    join_and_sign_in,
    recv_json,
    saga_path_fixture,  # noqa: F401
    send_json,
    writer_fixture,  # noqa: F401
)
from seat_permissions_kit import (
    ANA,
    BEN,
    BENS,
    OPEN,
    OTHER_SG,
    SEEN,
    SG,
    UNSEEN,
    outcome,
)

from armarius.commands import (
    Actor,
    AggravateLingeringInjury,
    Applied,
    Command,
    Desk,
    DrawOnReserves,
    Put,
    RecordsRead,
    RefusedFor,
    RollAbility,
    RollEvent,
    RollTonightsSleep,
    Seat,
    SingleWriter,
    StopDrawingOnReserves,
)
from armarius.records import Character, TakenEntry
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost
from armarius.remote.limits import Limits
from armarius.seats import Viewer, seat_view
from armarius.store import SagaReader

Answer = Literal["applied"] | RefusedFor
HELD = tuple(
    TakenEntry(id=each, copy_id=each)
    for each in ("vf_night_terrors", "vf_reserves_of_strength", "vf_lingering_injury")
)


def troubled(who: Character) -> Character:
    return replace(who, virtues_and_flaws=HELD)


def admit(writer: SingleWriter) -> None:
    for player in ("ana", "ben"):
        writer.admit(player, "player")
    for storyguide in ("sg", "other"):
        writer.admit(storyguide, "storyguide")


@pytest.mark.parametrize(
    ("actor", "who", "acts", "says_events"),
    [
        # What recent events take from a roll is the storyguide's to say.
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
def test_who_may_sleep_draw_on_reserves_and_aggravate_for_which_character(
    tmp_path: Path, actor: Actor, who: str, acts: Answer, says_events: Answer
) -> None:
    path = new_saga(tmp_path, *map(troubled, (SEEN, BENS, UNSEEN)))
    dice = Falls(9, 9, 9)
    heard: list[RollEvent] = []
    asked: dict[str, Any] = {
        "actor": actor,
        "character_id": who,
        "read": RecordsRead({who: 1}),
    }
    tries: list[tuple[Command, Answer]] = [
        (RollTonightsSleep(**asked, events=-1), says_events),
        (DrawOnReserves(**asked), acts),
        (StopDrawingOnReserves(**asked), acts),
        (AggravateLingeringInjury(**asked), acts),
    ]
    with writer_on(path, dice=dice) as writer:
        admit(writer)
        writer.on_roll(heard.append)
        for command, expected in tries:
            with SagaReader.open(path) as saga:
                stored = saga.look_up(who)
            if stored is not None:
                command = replace(command, read=RecordsRead({who: stored.version}))
            if expected == "applied":
                assert outcome(writer.submit(command).result(10)) == "applied"
                continue
            refused = assert_refused_unchanged(
                writer, path, command, reason=expected, dice=dice
            )
            absent = replace(
                command, character_id="absent", read=RecordsRead({"absent": 1})
            )
            if who in ("unseen", "nobody"):
                assert refused == assert_refused_unchanged(writer, path, absent)
    applied = [expected for _, expected in tries].count("applied")
    assert len(heard) == (applied and applied - 1)
    seat_id = actor.id if isinstance(actor, Seat) else ""
    with SagaReader.open(path) as saga:
        assert [entry.actor for entry in saga.diary()] == [seat_id] * applied


def test_an_injury_a_botch_aggravates_is_told_as_the_roll_is(tmp_path: Path) -> None:
    """To whoever reads the character, and nobody else is told of either."""
    path = new_saga(tmp_path, troubled(BENS), troubled(UNSEEN), OPEN)
    with writer_on(path, dice=Falls(0, 0, 0, 0, 0, 0)) as writer:
        admit(writer)
        roll = RollAbility(
            actor=BEN,
            read=RecordsRead({"bens": 1}),
            character_id="bens",
            place=MUNDANE,
            mode="stress",
            ability_id="ab_athletics",
            characteristic="stamina",
            claimed_circumstances=("physical_activity",),
        )
        # One they can't read is refused, and one they can keeps the line from
        # nobody.
        both = replace(roll, read=RecordsRead({"bens": 1, "unseen": 1}))
        assert_refused_unchanged(writer, path, both, reason="stale")
        known = replace(roll, read=RecordsRead({"bens": 1, "open": 1}))
        assert isinstance(writer.submit(known).result(10), Applied)
    with SagaReader.open(path) as saga:
        assert saga.get(Character, "bens").record.lingering_injury_aggravated
        told = {
            viewer.id: [entry.words for entry in seat_view(saga, viewer).diary]
            for viewer in (
                Viewer("ben", "player"),
                Viewer("sg", "storyguide"),
                Viewer("ana", "player"),
            )
        }
    assert all("aggravated" in told[each][0] for each in ("ben", "sg"))
    assert told["ana"] == []


async def test_sleep_reserves_and_injury_commands_over_wire(
    host: RemoteHost,
    identity: ident.HostIdentity,
    saga_path: Path,
    writer: SingleWriter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with SagaReader.open(saga_path) as saga:
        ann = saga.get(Character, "ch-ana")
    put = Put(
        actor=Desk(),
        read=RecordsRead({"ch-ana": ann.version}),
        record=replace(
            ann.record,
            virtues_and_flaws=(
                *ann.record.virtues_and_flaws,
                *(TakenEntry(id=each.id) for each in HELD),
            ),
        ),
        words="Troubled.",
    )
    assert isinstance(writer.submit(put).result(5), Applied)
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")

    def ana() -> tuple[Character, int]:
        with SagaReader.open(saga_path) as saga:
            stored = saga.get(Character, "ch-ana")
            return stored.record, stored.version

    async def ask(kind: str, **sent: Any) -> dict[str, Any]:
        whole = {
            "type": kind,
            "request_id": "r1",
            "as_role": "player",
            "character_id": "ch-ana",
            "read": {"ch-ana": ana()[1]},
        }
        await send_json(ana_ch, {**whole, **sent})
        while (answer := await recv_json(ana_ch))["type"] == "view_update":
            pass
        return answer

    kept: list[tuple[str, int, Callable[[Character], bool]]] = [
        ("draw_on_reserves", 0, lambda ann: ann.reserves_on),
        ("stop_drawing_on_reserves", 2, lambda ann: not ann.reserves_on),
        ("aggravate_lingering_injury", 0, lambda ann: bool(_injury(ann))),
    ]
    for kind, rolls, holds in kept:
        answer = await ask(kind)
        assert (answer["status"], len(answer.get("rolls") or ())) == ("applied", rolls)
        assert holds(ana()[0])
    before = saga_snapshot(saga_path)
    events = await ask("roll_tonights_sleep", events=-2)
    assert (events["reason"], saga_snapshot(saga_path)) == ("not permitted", before)
    read = {"ch-ana": ana()[1]}
    slept = await ask("roll_tonights_sleep", read=read)
    assert (slept["status"], len(slept["rolls"])) == ("applied", 1)
    assert ana()[0].tonights_sleep == ("sound" if slept["rolls"][0]["met"] else "bad")
    before = saga_snapshot(saga_path)
    assert (await ask("roll_tonights_sleep", read=read))["reason"] == "stale"
    assert saga_snapshot(saga_path) == before

    monkeypatch.setattr(host, "_limits", Limits(max_message=4096, max_strikes=99))
    heard: list[RollEvent] = []
    writer.on_roll(heard.append)
    for kind, bad in (
        ("roll_tonights_sleep", {"events": -4}),
        ("roll_tonights_sleep", {"events": 1}),
        ("roll_tonights_sleep", {"ease_factor": 1}),
        ("roll_tonights_sleep", {"entered": [9]}),
        ("draw_on_reserves", {"amount": 30}),
        ("stop_drawing_on_reserves", {"throws": 0}),
        ("stop_drawing_on_reserves", {"entered": [9, 9]}),
        ("aggravate_lingering_injury", {"amount": 0}),
    ):
        assert (await ask(kind, **bad)).get("code") == "malformed", (kind, bad)
    assert (saga_snapshot(saga_path), heard) == (before, [])
    ana_pipe.close_peer()


def _injury(character: Character) -> object:
    return character.lingering_injury_aggravated
