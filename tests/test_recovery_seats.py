"""Who may roll for a character's wounds and say who and what helps them heal,
what is told of a medic nobody showed, and those Commands over the Remote seat
Wire seam (docs/threat-model-remote-seats.md)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any, Literal

import pytest
from conftest import (
    INFO,
    Falls,
    assert_refused_unchanged,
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
from seat_permissions_kit import ANA, BEN, BENS, OTHER_SG, SEEN, SG, UNSEEN, outcome

from armarius.calendarium import days_later
from armarius.commands import (
    Actor,
    Advance,
    AdvanceSeason,
    Applied,
    Command,
    Create,
    Desk,
    FatigueRoll,
    LatestRoll,
    Move,
    OverdidIt,
    Put,
    RecordsRead,
    RecoveryRoll,
    RefusedFor,
    RollEvent,
    Seat,
    SetMagicalAid,
    SetMedics,
    SingleWriter,
    SpendConfidence,
    WholeSaga,
)
from armarius.records import (
    MOST_AID,
    MOST_MEDIC_SCORE,
    AbilityXp,
    BoundCheck,
    Character,
    MagicalAid,
    Medic,
    SagaDate,
)
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost
from armarius.remote.limits import Limits
from armarius.rules import EnteredFaces
from armarius.seats import Viewer, seat_view
from armarius.store import SagaReader

TODAY = INFO.date
Answer = Literal["applied"] | RefusedFor
WEEK_ON = days_later(TODAY, 7)
DUE = replace(INFO, date=WEEK_ON)
AID = MagicalAid(name="Balm", bonus=3, first_day=TODAY, last_day=WEEK_ON)
CHIRURGEON = AbilityXp(id="ab_chirurgy", xp=30)
#: What only a Recovery Command or the date changes, with a value to try.
CLOSED: dict[str, Any] = {
    "chirurgeon": Medic(name="Hugo", score=9),
    "physician": Medic(name="Hugo", score=9),
    "magical_aid": AID,
    "incapacitated_penalty": 2,
    "lingering_injury_aggravated": wound("Light", "injury"),
    "last_bound_check": BoundCheck(season="Spring", year=1220, failed=True),
}


def hurt(who: Character, **changed: Any) -> Character:
    return replace(who, wounds=(wound("Light"),), **changed)


def admit(writer: SingleWriter) -> None:
    for player in ("ana", "ben"):
        writer.admit(player, "player")
    for storyguide in ("sg", "other"):
        writer.admit(storyguide, "storyguide")


def saved(path: Path, who: str) -> Character:
    with SagaReader.open(path) as saga:
        return saga.get(Character, who).record


def _date(path: Path) -> SagaDate:
    with SagaReader.open(path) as saga:
        return saga.info().date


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
def test_who_may_roll_for_and_tend_which_character(
    tmp_path: Path, actor: Actor, who: str, expected: Answer
) -> None:
    path = new_saga(tmp_path, *map(hurt, (SEEN, BENS, UNSEEN)), info=DUE)
    dice = Falls(4, 4)
    heard: list[RollEvent] = []
    asked: dict[str, Any] = {"actor": actor, "character_id": who}
    tries: list[Command] = [
        SetMedics(**asked, read=RecordsRead({who: 1}), chirurgeon=None),
        SetMagicalAid(**asked, read=RecordsRead({who: 2}), aid=AID),
        OverdidIt(**asked, read=RecordsRead({who: 3})),
        RecoveryRoll(**asked, read=RecordsRead({who: 4}), wound_id="w-1"),
    ]
    with writer_on(path, dice=dice) as writer:
        admit(writer)
        writer.on_roll(heard.append)
        for command in tries:
            if expected == "applied":
                assert outcome(writer.submit(command).result(10)) == "applied"
                continue
            command = replace(command, read=RecordsRead({who: 1}))
            refused = assert_refused_unchanged(
                writer, path, command, reason=expected, dice=dice
            )
            absent = replace(
                command, character_id="absent", read=RecordsRead({"absent": 1})
            )
            if who in ("unseen", "nobody"):
                assert refused == assert_refused_unchanged(writer, path, absent)
    assert len(heard) == (2 if expected == "applied" else 0)
    seat_id = actor.id if isinstance(actor, Seat) else ""
    with SagaReader.open(path) as saga:
        told = [entry.actor for entry in saga.diary()]
    assert told == [seat_id] * (4 if expected == "applied" else 0)


def test_a_roll_that_is_saved_reads_its_own_character_alone(tmp_path: Path) -> None:
    """Or its Diary line is kept from the character's own storyguide."""
    path = new_saga(tmp_path, *map(hurt, (SEEN, BENS)), info=DUE)
    asked: dict[str, Any] = {
        "actor": ANA,
        "character_id": "anas",
        "read": RecordsRead({"anas": 1, "bens": 1}),
    }
    dice = Falls(4)
    with writer_on(path, dice=dice) as writer:
        admit(writer)
        for command in (
            OverdidIt(**asked),
            RecoveryRoll(**asked, wound_id="w-1"),
            FatigueRoll(**asked),
        ):
            assert_refused_unchanged(writer, path, command, dice=dice)


@pytest.mark.parametrize("who_rolls", ["allowed", "every"])
def test_the_desktop_waits_only_for_dice_it_may_enter(
    tmp_path: Path, who_rolls: Any
) -> None:
    """A roll for another storyguide's character is thrown for them: the desktop
    may not make it, and may not be told that it was due. Each it waits for is
    entered with the date left where it is."""
    path = new_saga(
        tmp_path,
        *map(hurt, (SEEN, BENS, replace(SEEN, id="cyrs"), UNSEEN)),
        info=replace(INFO, who_rolls=who_rolls),
    )
    moves: dict[str, Any] = {
        "actor": Desk(),
        "target": days_later(TODAY, 8),
        "own_dice": who_rolls == "allowed",
    }

    def advance() -> Advance:
        with SagaReader.open(path) as saga:
            return Advance(**moves, read=WholeSaga(saga.change_counter))

    def move() -> Move:
        done = writer.submit(advance()).result(10)
        assert isinstance(done, Applied) and done.move is not None
        return done.move

    with writer_on(path, dice=(dice := Falls(4, 4))) as writer:
        assert (move().stopped, _date(path)) == ("dice due", WEEK_ON)
        for who in ("anas", "cyrs"):
            # Refused before anyone else's roll is thrown.
            said = assert_refused_unchanged(writer, path, advance(), dice=dice).words
            assert said == "A roll already waits for its dice, so the date rests here."
            thrown = RecoveryRoll(
                actor=Desk(),
                read=RecordsRead({who: 1}),
                character_id=who,
                wound_id="w-1",
                entered=EnteredFaces(faces=(4,), mode="stress"),
            )
            assert outcome(writer.submit(thrown).result(10)) == "applied"
            assert _date(path) == WEEK_ON
        assert move().stopped == "target"
    for who in ("anas", "bens", "cyrs", "unseen"):
        assert saved(path, who).wounds[0].bonus == 3


def test_a_hidden_medic_is_refused_as_absent_and_shown_to_nobody_new(
    tmp_path: Path,
) -> None:
    """The bonus they give shows in the roll; who gives it doesn't."""
    medic = replace(UNSEEN, name="Mercere", abilities=(CHIRURGEON,))
    hidden = Medic(character_id="unseen", specialization_fits=("w-1",))
    patient = hurt(SEEN, chirurgeon=hidden)
    path = new_saga(tmp_path, patient, medic, info=DUE)
    heard: list[RollEvent] = []
    with writer_on(path, dice=Falls(4)) as writer:
        admit(writer)
        writer.on_roll(heard.append)

        def tended(**by: Any) -> SetMedics:
            read = RecordsRead({"anas": 1})
            return SetMedics(actor=ANA, read=read, character_id="anas", **by)

        refusals = [
            assert_refused_unchanged(
                writer, path, tended(physician=Medic(character_id=who))
            )
            for who in ("unseen", "nobody")
        ]
        assert refusals[0] == refusals[1]
        # Whoever can't see the medic changes the rest and leaves them be.
        kept = tended(
            chirurgeon=None,
            physician=Medic(name="Hugo", score=2),
            specialization_fits=(),
        )
        assert outcome(writer.submit(kept).result(10)) == "applied"
        assert saved(path, "anas").chirurgeon == hidden

        with SagaReader.open(path) as saga:
            shown = seat_view(saga, Viewer("ana", "player"))
            whole = seat_view(saga, Viewer("sg", "storyguide"))
        sheet = next(each for each in shown.records if each.fields["id"] == "anas")
        assert sheet.fields["chirurgeon"] is None
        assert sheet.fields["physician"] is not None
        theirs = next(each for each in whole.records if each.fields["id"] == "anas")
        assert theirs.fields["chirurgeon"] is not None
        assert "Mercere" not in repr(shown) and "unseen" not in repr(shown)

        asked = RecoveryRoll(
            actor=ANA,
            read=RecordsRead({"anas": 2}),
            character_id="anas",
            wound_id="w-1",
        )
        done = writer.submit(asked).result(10)
    assert isinstance(done, Applied)
    (event,) = heard
    lines = {line.label: line.amount for line in event.shown.lines}
    assert lines["Medic's Chirurgy"] == 3
    told = f"{event.shown!r} {done.event!r}"
    assert "Mercere" not in told and "unseen" not in told


@pytest.mark.parametrize("name", list(CLOSED))
@pytest.mark.parametrize("actor", [ANA, SG, Desk()])
def test_no_edit_changes_what_helps_them_heal(
    tmp_path: Path, name: str, actor: Actor
) -> None:
    dying = replace(SEEN, wounds=(wound("Incapacitating"),))
    path = new_saga(tmp_path, dying)
    edited = replace(dying, name="Tytalus the Elder", **{name: CLOSED[name]})
    new = replace(edited, id="", play_state="In Creation")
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
            assert getattr(stored.record, name) == getattr(SEEN, name)


@pytest.mark.parametrize("season", [False, True])
def test_the_host_throws_all_of_a_seats_move_whatever_it_asks(
    tmp_path: Path, season: bool
) -> None:
    path = new_saga(tmp_path, hurt(SEEN, type="grog"))
    with SagaReader.open(path) as saga:
        read = WholeSaga(saga.change_counter)
    # 9 is stable, and 9 + 3 heals it.
    with writer_on(path, dice=Falls(9, 9)) as writer:
        admit(writer)
        whole: dict[str, Any] = {"actor": SG, "read": read, "own_dice": True}
        onward = Advance(**whole, target=days_later(TODAY, 8))
        asked = AdvanceSeason(**whole) if season else onward
        done = writer.submit(asked).result(10)
    assert isinstance(done, Applied) and done.move is not None
    assert done.move.stopped == "target"
    left = [each.bonus for each in saved(path, "anas").wounds]
    assert left == ([] if season else [3])


@pytest.mark.parametrize(("actor", "runs"), [(SG, True), (OTHER_SG, False)])
def test_a_move_offers_a_roll_to_whoever_moved_only_for_someone_they_run(
    tmp_path: Path, actor: Actor, runs: bool
) -> None:
    """Of another storyguide's, the mover isn't told that a roll was made."""
    path = new_saga(tmp_path, hurt(BENS))
    with SagaReader.open(path) as saga:
        read = WholeSaga(saga.change_counter)
    heard: list[RollEvent] = []
    with writer_on(path, dice=Falls(2)) as writer:
        admit(writer)
        writer.on_roll(heard.append)
        to = days_later(WEEK_ON, 1)
        onward = Advance(actor=actor, read=read, target=to, request_id="m-1")
        done = writer.submit(onward).result(10)
        assert isinstance(done, Applied) and done.move is not None
        assert saved(path, "bens").wounds[0].level == "Medium"
        assert done.move.stopped == ("confidence" if runs else "target")
        assert (len(done.roll_ids), len(done.move.worked), len(heard)) == (
            (1, 1, 1) if runs else (0, 0, 0)
        )
        assert done.move.rolled_for == ("bens" if runs else None)
        # A move whose answer was lost, asked after for each they run.
        lost = LatestRoll(actor=actor, character_id="bens", roll_request_id="m-1")
        found = writer.submit(lost).result(10)
        assert outcome(found) == ("applied" if runs else "not permitted")
        assert not isinstance(found, Applied) or found.roll_ids == done.roll_ids
        if runs:
            with SagaReader.open(path) as saga:
                version = saga.get(Character, "bens").version
            (roll_id,) = done.roll_ids
            spend: dict[str, Any] = {
                "read": RecordsRead({"bens": version}),
                "character_id": "bens",
                "roll_id": roll_id,
                "points": 1,
            }
            refusals: list[tuple[Actor, RefusedFor]] = [
                (Desk(), "not permitted"),
                (OTHER_SG, "not permitted"),
                (BEN, "invalid"),
            ]
            for other, why in refusals:
                theirs = SpendConfidence(actor=other, **spend)
                assert_refused_unchanged(writer, path, theirs, reason=why)
            spent = writer.submit(SpendConfidence(actor=actor, **spend))
            assert outcome(spent.result(10)) == "applied"
            assert saved(path, "bens").wounds[0].level == "Light"


def test_the_next_roll_for_a_wound_settles_the_last_whoever_makes_it(
    tmp_path: Path,
) -> None:
    """Though it left the wounds as they were."""
    path = new_saga(tmp_path, hurt(BENS), info=DUE)

    def asked(actor: Actor) -> dict[str, Any]:
        with SagaReader.open(path) as saga:
            read = RecordsRead({"bens": saga.get(Character, "bens").version})
        return {"actor": actor, "read": read, "character_id": "bens"}

    # 2 worsens it, and 9 does no harm to the Medium Wound it is then.
    with writer_on(path, dice=Falls(2, 9)) as writer:
        admit(writer)
        first = writer.submit(RecoveryRoll(**asked(SG), wound_id="w-1")).result(10)
        assert isinstance(first, Applied)
        then = saved(path, "bens").wounds
        assert outcome(writer.submit(OverdidIt(**asked(BEN))).result(10)) == "applied"
        assert saved(path, "bens").wounds == then
        spend = SpendConfidence(**asked(SG), roll_id=first.roll_ids[0], points=1)
        said = assert_refused_unchanged(writer, path, spend).words
    assert said == "That roll can no longer have Confidence spent on it."


async def test_recovery_commands_over_wire(
    host: RemoteHost,
    identity: ident.HostIdentity,
    saga_path: Path,
    writer: SingleWriter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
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

    with SagaReader.open(saga_path) as saga:
        today = saga.info().date
    one_day = {"year": today.year, "month": today.month, "day": today.day}
    outsider = {"name": "Hugo", "score": 4}
    aid = {"name": "Balm", "bonus": 3, "first_day": one_day, "last_day": one_day}

    taken = await ask("record_wound", cause="injury", harm="Light")
    assert taken["status"] == "applied"
    (light,) = ana()[0].wounds
    fits = {"chirurgeon": outsider, "specialization_fits": [light.id]}
    assert (await ask("set_medics", **fits))["status"] == "applied"
    assert ana()[0].chirurgeon == Medic(
        name="Hugo", score=4, specialization_fits=(light.id,)
    )
    balm = MagicalAid(name="Balm", bonus=3, first_day=today, last_day=today)
    both = {"chirurgeon": None, "aid": aid, "restart_interval": True}
    assert (await ask("set_medics", **both))["status"] == "applied"
    assert (ana()[0].chirurgeon, ana()[0].magical_aid) == (None, balm)
    assert (await ask("set_medics", chirurgeon=outsider))["status"] == "applied"
    assert ana()[0].magical_aid == balm
    assert (await ask("set_medics", aid=None))["status"] == "applied"
    assert ana()[0].chirurgeon and ana()[0].magical_aid is None
    helped = await ask("set_magical_aid", aid=aid, restart_interval=True)
    assert helped["status"] == "applied"
    assert ana()[0].magical_aid == balm
    # No roll is made before its time, nor twice from one reading.
    early = await ask("recovery_roll", wound_id=light.id)
    assert (early["reason"], early["words"]) == (
        "invalid",
        "No Recovery roll waits for that wound.",
    )
    early = await ask("bound_roll")
    assert (early["reason"], early["words"]) == (
        "invalid",
        "No roll to stay well waits for Tytalus.",
    )
    read = {"ch-ana": ana()[1]}
    overdid = await ask("overdid_it", read=read)
    assert (overdid["status"], len(overdid["rolls"])) == ("applied", 1)
    before = saga_snapshot(saga_path)
    assert (await ask("overdid_it", read=read))["reason"] == "stale"

    monkeypatch.setattr(host, "_limits", Limits(max_message=4096, max_strikes=99))
    heard: list[RollEvent] = []
    writer.on_roll(heard.append)
    for kind, bad in (
        ("recovery_roll", {}),
        ("recovery_roll", {"wound_id": "../w"}),
        ("recovery_roll", {"wound_id": light.id, "total": 20}),
        ("bound_roll", {"place_id": "keep"}),
        ("bound_roll", {"entered": [1]}),
        ("overdid_it", {"wound_id": light.id}),
        ("overdid_it", {"entered": [1]}),
        ("set_medics", {"chirurgeon": {**outsider, "score": MOST_MEDIC_SCORE + 1}}),
        ("set_medics", {"chirurgeon": {**outsider, "character_id": "ch-ana"}}),
        ("set_medics", {"physician": {"name": "", "score": 1}}),
        ("set_medics", {"physician": "someone"}),
        ("set_medics", {"specialization_fits": ["../w"]}),
        ("set_medics", {"aid": "someone"}),
        ("set_magical_aid", {}),
        ("set_magical_aid", {"aid": {**aid, "bonus": MOST_AID + 1}}),
        ("set_magical_aid", {"aid": {**aid, "bonus": 0}}),
        ("set_magical_aid", {"aid": {**aid, "last_day": {**one_day, "day": 99}}}),
        ("set_magical_aid", {"aid": {**aid, "last_day": {**one_day, "year": 1}}}),
    ):
        assert (await ask(kind, **bad)).get("code") == "malformed", (kind, bad)
    assert (saga_snapshot(saga_path), heard) == (before, [])
    ana_pipe.close_peer()
