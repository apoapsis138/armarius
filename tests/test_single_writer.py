"""The Command seam (ADR 0048): a Command goes to the single writer, and the
saga, its Diary and the change events are read back as anyone would."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path

import pytest
from conftest import INFO, assert_refused_unchanged, holding, writer_on
from rules_kit import Tens

from armarius.commands import (
    PERMISSIONS,
    Actor,
    Applied,
    Change,
    ChangeEvent,
    Command,
    Create,
    Desk,
    LatestRoll,
    Put,
    RecordsRead,
    Refused,
    Result,
    RollAbility,
    RollEvent,
    Seat,
    SeatWriter,
    SingleWriter,
    SpendConfidence,
)
from armarius.records import HOST, Character, Covenant, Record
from armarius.rules import ActingAura
from armarius.rules.dice import DieSource, SeededDice
from armarius.seats import Role, Viewer
from armarius.store import DiaryEntry, SagaReader, SagaReads, SagaStore


@pytest.fixture
def dice() -> DieSource:
    return SeededDice(1220)


@pytest.fixture
def writer(path: Path, dice: DieSource) -> Iterator[SingleWriter]:
    def anyone(_: Viewer, __: Command, ___: SagaReads) -> bool:
        return True

    ours = (Waiting, FoundTwo, Nothing, Remove, MakeAgain, SaysItWritesNothing)
    rules = {**PERMISSIONS, **dict.fromkeys(ours, anyone)}
    with writer_on(path, dice=dice, permissions=rules) as single:
        yield single


def read(path: Path) -> SagaReader:
    return SagaReader.open(path)


def test_a_desk_command_lands_with_its_diary_entry_and_event(
    path: Path, writer: SingleWriter
):
    events: list[ChangeEvent] = []
    writer.on_change(events.append)

    result = writer.submit(
        Create(
            actor=Desk(),
            record=Covenant(id="", name="Durenmar"),
            words="Durenmar was founded.",
        )
    ).result(timeout=10)

    assert isinstance(result, Applied)
    assert result.created_id is not None
    cov_id = result.created_id
    with read(path) as saga:
        ground = str(saga.get(Covenant, cov_id).record.place_id)
    made = frozenset({cov_id, ground})
    event = ChangeEvent(change_counter=1, records=made, saga=False)
    assert result == Applied(event, created_id=cov_id)
    assert events == [event]
    with read(path) as saga:
        assert saga.get(Covenant, cov_id).version == 1
        assert saga.change_counter == 1
        assert saga.diary() == [
            DiaryEntry(
                change_counter=1,
                date=INFO.date,
                actor="",
                words="Durenmar was founded.",
                about=frozenset({cov_id}),
                kind="change by storyguide",
            )
        ]


def put(
    actor: Actor, read: dict[str, int], record: Record, words: str = "Changed."
) -> Put:
    return Put(actor=actor, read=RecordsRead(read), record=record, words=words)


def create(actor: Actor, record: Record, words: str = "Created.") -> Create:
    return Create(actor=actor, record=record, words=words)


def found(writer: SingleWriter, *names: str) -> list[str]:
    ids: list[str] = []
    for name in names:
        result = writer.submit(create(Desk(), Covenant(id="", name=name))).result(10)
        assert isinstance(result, Applied)
        assert result.created_id is not None
        ids.append(result.created_id)
    return ids


def test_a_change_to_another_record_never_refuses_a_command(
    path: Path, writer: SingleWriter
):
    cov1, cov2 = found(writer, "Durenmar", "Crintera")
    with read(path) as saga:
        dialog_read = {cov1: saga.get(Covenant, cov1).version}

    writer.submit(
        put(Desk(), {cov2: 2}, Covenant(id=cov2, name="Crintera Nova"))
    ).result(10)
    result = writer.submit(
        put(Desk(), dialog_read, Covenant(id=cov1, name="Durenmar Vetus"))
    ).result(10)

    assert isinstance(result, Applied)
    with read(path) as saga:
        assert saga.get(Covenant, cov1).record.name == "Durenmar Vetus"
        assert saga.versions([cov1, cov2]) == {cov1: 4, cov2: 3}
        assert saga.change_counter == 4


def test_a_command_whose_read_record_changed_is_refused_and_writes_nothing(
    path: Path, writer: SingleWriter
):
    (cov1,) = found(writer, "Durenmar")
    dialog_read = {cov1: 1}
    writer.admit("ana", "storyguide")
    writer.submit(
        put(Seat("ana"), dialog_read, Covenant(id=cov1, name="Durenmar Nova"))
    ).result(10)

    result = writer.submit(
        put(Desk(), dialog_read, Covenant(id=cov1, name="Durenmar Vetus"))
    ).result(10)

    assert result == Refused("stale", f"Changed since it was read: {cov1}.")
    with read(path) as saga:
        assert saga.get(Covenant, cov1).record.name == "Durenmar Nova"
        assert saga.change_counter == 2
        assert [entry.change_counter for entry in saga.diary()] == [1, 2]


def test_a_record_created_meanwhile_refuses_a_command_that_read_it_absent(
    path: Path, writer: SingleWriter
):
    (cov1,) = found(writer, "Durenmar")

    result = writer.submit(
        put(Desk(), {cov1: 0}, Covenant(id=cov1, name="Another Durenmar"))
    ).result(10)

    assert result == Refused("stale", f"Changed since it was read: {cov1}.")


def test_a_revoked_seats_queued_command_never_applies(path: Path, writer: SingleWriter):
    writer.admit("ana", "storyguide")
    entered, release = threading.Event(), threading.Event()

    def hold(_: ChangeEvent) -> None:
        entered.set()
        release.wait(10)

    writer.on_change(hold)
    first = writer.submit(create(Desk(), Covenant(id="", name="Durenmar")))
    queued = writer.submit(create(Seat("ana"), Covenant(id="", name="Crintera")))
    assert entered.wait(10)
    writer.revoke("ana")
    release.set()

    first_result = first.result(10)
    assert isinstance(first_result, Applied)
    assert first_result.created_id is not None
    assert queued.result(10) == Refused("revoked", "That seat has been closed.")
    with read(path) as saga:
        assert saga.versions([first_result.created_id]) == {first_result.created_id: 1}
        assert len(saga.find(Covenant)) == 1


@dataclass(frozen=True, slots=True, kw_only=True)
class Waiting(Command):
    """A seat's change that waits, inside its transaction, to be let go."""

    entered: threading.Event
    release: threading.Event

    def apply(self, change: Change) -> str:
        change.write.put(Covenant(id="cov-1", name="Durenmar"))
        self.entered.set()
        self.release.wait(10)
        return "Durenmar was founded."


def test_revoking_waits_for_the_open_transaction(path: Path, writer: SingleWriter):
    writer.admit("ana", "player")
    entered, release = threading.Event(), threading.Event()
    applying = writer.submit(
        Waiting(
            actor=Seat("ana"),
            read=RecordsRead({}),
            entered=entered,
            release=release,
        )
    )
    assert entered.wait(10)
    seen_after_revoking: list[int] = []
    revoking_now = threading.Event()

    def revoke() -> None:
        revoking_now.set()
        writer.revoke("ana")
        with read(path) as saga:
            seen_after_revoking.append(saga.change_counter)

    revoking = threading.Thread(target=revoke)
    revoking.start()
    assert revoking_now.wait(10)
    revoking.join(0.2)
    release.set()
    revoking.join(10)

    assert seen_after_revoking == [1]
    assert isinstance(applying.result(10), Applied)
    later = writer.submit(
        Waiting(
            actor=Seat("ana"), read=RecordsRead({}), entered=entered, release=release
        )
    )
    assert later.result(10) == Refused("revoked", "That seat has been closed.")


def test_a_seat_asks_only_for_what_its_role_permits(path: Path, writer: SingleWriter):
    writer.admit("ana", "player")
    writer.admit("sg", "storyguide")
    covenant = Covenant(id="", name="Durenmar")

    by_player = writer.submit(create(Seat("ana"), covenant)).result(10)
    by_storyguide = writer.submit(
        create(Seat("sg"), covenant, "Durenmar was founded.")
    ).result(10)

    assert by_player == Refused("not permitted", "A player may not make that change.")
    assert isinstance(by_storyguide, Applied)
    with read(path) as saga:
        assert [(e.actor, e.words) for e in saga.diary()] == [
            ("sg", "Durenmar was founded.")
        ]


@dataclass(frozen=True, slots=True, kw_only=True)
class FoundTwo(Command):
    """A covenant and a character in one change; the character may link to
    nothing."""

    second: Character

    def apply(self, change: Change) -> str:
        change.write.put(Covenant(id="cov-1", name="Durenmar"))
        change.write.put(self.second)
        return "Two founded."


def test_a_command_that_fails_its_checks_writes_nothing(
    path: Path, writer: SingleWriter
):
    events: list[ChangeEvent] = []
    writer.on_change(events.append)
    orphan = Character(id="ch-1", name="Tytalus", covenant_id="cov-9")

    result = writer.submit(
        FoundTwo(actor=Desk(), read=RecordsRead({}), second=orphan)
    ).result(10)

    assert result == Refused(
        "invalid",
        "character not saved: it links to something that isn't in the saga.",
    )
    assert events == []
    with read(path) as saga:
        assert saga.versions(["cov-1", "ch-1"]) == {}
        assert (saga.change_counter, saga.diary()) == (0, [])


@dataclass(frozen=True, slots=True, kw_only=True)
class Nothing(Command):
    def apply(self, change: Change) -> str:
        return "Nothing happened."


def test_a_command_that_changes_nothing_leaves_no_trace(
    path: Path, writer: SingleWriter
):
    events: list[ChangeEvent] = []
    writer.on_change(events.append)

    result = writer.submit(Nothing(actor=Desk(), read=RecordsRead({}))).result(10)

    assert (result, events) == (Applied(None), [])
    with read(path) as saga:
        assert (saga.change_counter, saga.diary()) == (0, [])


@dataclass(frozen=True, slots=True, kw_only=True)
class SaysItWritesNothing(Command):
    writes = False

    def apply(self, change: Change) -> str:
        change.write.put(Character(id="ch-9", name="Tytalus"))
        return "Added."


def test_a_command_that_says_it_writes_nothing_cant(path: Path, writer: SingleWriter):
    assert_refused_unchanged(
        writer, path, SaysItWritesNothing(actor=Desk(), read=RecordsRead({}))
    )


@pytest.mark.parametrize("dice", [Tens()])
def test_a_roll_is_made_while_something_else_has_the_file_to_write(
    path: Path, writer: SingleWriter, dice: Tens
):
    """And it is judged as any Command is: a stale one throws no die."""
    seat = Seat("seat-1")
    ana = Character(id="", name="Ana", owner="seat-1")
    kept = writer.submit(create(Desk(), ana)).result(10)
    assert isinstance(kept, Applied) and kept.created_id and kept.event
    who = kept.created_id
    writer.admit("seat-1", "player")
    asked = RollAbility(
        actor=seat,
        read=RecordsRead({who: kept.event.change_counter}),
        character_id=who,
        ability_id="ab_awareness",
        characteristic="perception",
        place=ActingAura(realm="mundane", rating=0),
        mode="simple",
        request_id="req-1",
    )
    heard: list[RollEvent] = []
    writer.on_roll(heard.append)
    other = sqlite3.connect(path, autocommit=True)
    other.execute("BEGIN IMMEDIATE")
    try:
        made = writer.submit(asked).result(10)
        assert isinstance(made, Applied) and made.event is None
        assert [roll.id for roll in heard] == list(made.roll_ids)
        again = LatestRoll(actor=seat, character_id=who, roll_request_id="req-1")
        read_back = writer.submit(again).result(10)
        assert isinstance(read_back, Applied) and read_back.roll_ids == made.roll_ids
        stale = replace(asked, read=RecordsRead({who: 0}))
        assert_refused_unchanged(writer, path, stale, reason="stale", dice=dice)
        assert (len(heard), dice.thrown) == (1, 1)
    finally:
        other.execute("ROLLBACK")
        other.close()


def test_the_desk_and_seats_submitting_at_once_all_land_in_order(
    path: Path, writer: SingleWriter
):
    for seat in ("ana", "ben", "cai"):
        writer.admit(seat, "storyguide")
    actors: list[Actor] = [Desk(), Seat("ana"), Seat("ben"), Seat("cai")]
    start = threading.Barrier(len(actors))
    results: list[Result] = []

    def edit(actor: Actor, number: int) -> None:
        start.wait(10)
        for turn in range(5):
            record = Covenant(id="", name=f"Covenant {number}-{turn}")
            results.append(writer.submit(create(actor, record)).result(10))

    threads = [
        threading.Thread(target=edit, args=(actor, number))
        for number, actor in enumerate(actors)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)

    assert len(results) == 20
    assert all(isinstance(result, Applied) for result in results)
    with read(path) as saga:
        assert saga.change_counter == 20
        assert [e.change_counter for e in saga.diary()] == list(range(1, 21))
        assert sorted(e.actor for e in saga.diary()) == sorted(
            ["", "ana", "ben", "cai"] * 5
        )


def test_a_change_with_no_words_is_refused_and_writes_nothing(
    path: Path, writer: SingleWriter
):
    result = writer.submit(
        create(Desk(), Covenant(id="", name="Durenmar"), "   ")
    ).result(10)

    assert result == Refused("invalid", "A Diary entry needs words.")
    with read(path) as saga:
        assert (saga.change_counter, saga.diary()) == (0, [])


def test_a_command_that_refuses_itself_writes_nothing(path: Path, writer: SingleWriter):
    (cov1,) = found(writer, "Durenmar")
    unread = Put(
        actor=Desk(),
        read=RecordsRead({"cov-2": 0}),
        record=Covenant(id=cov1, name="Durenmar Nova"),
        words="Durenmar was renamed.",
    )

    result = writer.submit(unread).result(10)

    assert result == Refused("invalid", f"{cov1!r} wasn't read before it was changed.")
    with read(path) as saga:
        assert (saga.change_counter, saga.get(Covenant, cov1).record.name) == (
            1,
            "Durenmar",
        )


def test_one_changed_record_among_several_read_refuses_the_command(
    path: Path, writer: SingleWriter
):
    cov1, cov2 = found(writer, "Durenmar", "Crintera")
    dialog_read = {cov1: 1, cov2: 2}
    writer.submit(
        put(Desk(), {cov2: 2}, Covenant(id=cov2, name="Crintera Nova"))
    ).result(10)

    result = writer.submit(
        put(Desk(), dialog_read, Covenant(id=cov1, name="Durenmar Vetus"))
    ).result(10)

    assert result == Refused("stale", f"Changed since it was read: {cov2}.")


@dataclass(frozen=True, slots=True, kw_only=True)
class Remove(Command):
    record_id: str

    def apply(self, change: Change) -> str:
        change.write.delete(Covenant, self.record_id)
        return f"{self.record_id} was removed."


def test_a_record_removed_since_it_was_read_refuses_the_command(
    path: Path, writer: SingleWriter
):
    (cov1,) = found(writer, "Durenmar")
    writer.submit(Remove(actor=Desk(), read=RecordsRead({}), record_id=cov1)).result(10)

    result = writer.submit(
        put(Desk(), {cov1: 1}, Covenant(id=cov1, name="Durenmar Vetus"))
    ).result(10)

    assert result == Refused("not permitted", "A storyguide may not make that change.")


def test_a_record_removed_and_made_again_refuses_a_command_that_read_the_old_one(
    path: Path, writer: SingleWriter
):
    (cov1,) = found(writer, "Durenmar")
    writer.submit(Remove(actor=Desk(), read=RecordsRead({}), record_id=cov1)).result(10)
    writer.close()
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(Covenant(id=cov1, name="Durenmar Nova"))
    reopened = SingleWriter(path, dice=SeededDice(1220))
    try:
        result = reopened.submit(
            put(Desk(), {cov1: 1}, Covenant(id=cov1, name="Durenmar Vetus"))
        ).result(10)
    finally:
        reopened.close()

    assert result == Refused("stale", f"Changed since it was read: {cov1}.")


@dataclass(frozen=True, slots=True, kw_only=True)
class MakeAgain(Command):
    character: Character

    def apply(self, change: Change) -> str:
        change.write.delete(Character, self.character.id)
        change.write.put(self.character)
        return f"{self.character.name} was made again."


def test_a_character_made_again_has_no_roll_to_spend_confidence_on(
    path: Path, writer: SingleWriter
):
    made = writer.submit(create(Desk(), Character(id="", name="Milo"))).result(10)
    assert isinstance(made, Applied) and made.created_id and made.event
    who = made.created_id
    looking = RollAbility(
        actor=Desk(),
        read=RecordsRead({who: made.event.change_counter}),
        character_id=who,
        place=ActingAura(realm="mundane", rating=0),
        mode="simple",
        ability_id="ab_awareness",
        characteristic="perception",
        specialty=False,
    )
    rolled = writer.submit(looking).result(10)
    assert isinstance(rolled, Applied)
    again = MakeAgain(
        actor=Desk(), read=RecordsRead({}), character=Character(id=who, name="Mila")
    )
    remade = writer.submit(again).result(10)
    assert isinstance(remade, Applied) and remade.event

    spending = SpendConfidence(
        actor=Desk(),
        read=RecordsRead({who: remade.event.change_counter}),
        character_id=who,
        roll_id=rolled.roll_ids[0],
        points=1,
    )
    assert writer.submit(spending).result(10) == Refused(
        "invalid", "That roll can no longer have Confidence spent on it."
    )


def test_a_seat_revoked_and_admitted_again_never_applies_what_it_queued_before(
    path: Path, writer: SingleWriter
):
    writer.admit("ana", "storyguide")
    entered, release = holding(writer)
    writer.submit(create(Desk(), Covenant(id="", name="Durenmar")))
    queued = writer.submit(create(Seat("ana"), Covenant(id="", name="Crintera")))
    assert entered.wait(10)
    writer.revoke("ana")
    writer.admit("ana", "storyguide")
    release.set()

    assert queued.result(10) == Refused("revoked", "That seat has been closed.")


def test_a_listener_added_during_a_change_hears_only_later_ones(
    path: Path, writer: SingleWriter
):
    heard: list[int] = []

    def add_another(_: ChangeEvent) -> None:
        writer.on_change(lambda event: heard.append(event.change_counter))

    writer.on_change(add_another)
    found(writer, "Durenmar")

    assert heard == []


def test_closing_finishes_queued_commands_and_refuses_later_ones(path: Path):
    writer = SingleWriter(path, dice=SeededDice(1220))
    entered, release = holding(writer)
    first = writer.submit(create(Desk(), Covenant(id="", name="Durenmar")))
    queued = writer.submit(create(Desk(), Covenant(id="", name="Crintera")))
    assert entered.wait(10)
    done_when_closed: list[bool] = []

    def close() -> None:
        writer.close()
        done_when_closed.append(queued.done())

    closers = [threading.Thread(target=close) for _ in range(2)]
    for closer in closers:
        closer.start()
    for closer in closers:
        closer.join(0.2)
    release.set()
    for closer in closers:
        closer.join(10)

    assert done_when_closed == [True, True]
    assert isinstance(first.result(10), Applied)
    assert isinstance(queued.result(10), Applied)
    with pytest.raises(RuntimeError, match="closed"):
        writer.submit(create(Desk(), Covenant(id="", name="Fengheld")))


def test_a_seat_submits_without_waiting_for_the_open_transaction(
    path: Path, writer: SingleWriter
):
    writer.admit("ana", "storyguide")
    entered, release = threading.Event(), threading.Event()
    applying = writer.submit(
        Waiting(actor=Desk(), read=RecordsRead({}), entered=entered, release=release)
    )
    assert entered.wait(10)

    queued = writer.submit(create(Seat("ana"), Covenant(id="", name="Crintera")))
    with read(path) as saga:
        committed_while_submitting = saga.change_counter
    release.set()

    assert committed_while_submitting == 0
    assert isinstance(applying.result(10), Applied)
    assert isinstance(queued.result(10), Applied)


@pytest.mark.parametrize(
    ("then", "again", "expected"),
    [
        ("storyguide", "storyguide", "applied"),
        ("storyguide", "player", "stale"),
        ("player", "player", "applied"),
        ("player", "storyguide", "stale"),
    ],
)
def test_what_a_seat_queued_in_one_role_isnt_applied_in_another(
    path: Path, writer: SingleWriter, then: Role, again: Role, expected: str
):
    """Neither role sees all the other does, so either could clear what it
    was never shown."""
    created = writer.submit(
        create(Desk(), Character(id="", name="Tytalus", owner="ana"))
    ).result(10)
    assert isinstance(created, Applied) and created.created_id is not None
    ch_id = created.created_id
    magus = Character(id=ch_id, name="Tytalus", owner="ana")
    writer.admit("ana", then)
    entered, release = holding(writer)
    writer.submit(create(Desk(), Covenant(id="", name="Durenmar")))
    queued = writer.submit(put(Seat("ana"), {ch_id: 1}, replace(magus, name="Changed")))
    assert entered.wait(10)
    writer.admit("ana", again)
    release.set()

    result = queued.result(10)
    outcome = "applied" if isinstance(result, Applied) else result.reason
    assert outcome == expected
    with read(path) as saga:
        name = saga.get(Character, ch_id).record.name
        assert name == ("Changed" if expected == "applied" else "Tytalus")

    # Direct expected_admission / expected_role checks at submit time.
    wrong_adm = writer.submit(
        create(Seat("ana"), Character(id="", name="WrongAdm", owner="ana")),
        expected_admission=999,
    ).result(10)
    assert isinstance(wrong_adm, Refused) and wrong_adm.reason == "revoked"
    other_role: Role = "player" if again == "storyguide" else "storyguide"
    wrong_role = writer.submit(
        create(Seat("ana"), Character(id="", name="WrongRole", owner="ana")),
        expected_role=other_role,
    ).result(10)
    assert isinstance(wrong_role, Refused) and wrong_role.reason == "stale"


def test_seat_writer_collaborator_serializes_persistence_and_admissions(
    path: Path, writer: SingleWriter
):
    """Persisted role changes serialize with open Command transactions, and
    stale queued Commands leave the saga unchanged."""
    assert isinstance(writer.seats, SeatWriter)
    sg = writer.seats.create_player("Ana", "storyguide")
    admission = writer.seats.admit(sg.id, "storyguide")
    assert writer.seats.load().players == (sg,)

    with pytest.raises(ValueError, match="seat"):
        writer.seats.sync_admissions([(HOST, "storyguide")])
    with pytest.raises(ValueError, match="seat"):
        writer.revoke(HOST)

    # Acquiring the transaction lock waits for the open transaction to finish.
    tx_entered, tx_release = threading.Event(), threading.Event()
    in_tx = writer.submit(
        Waiting(
            actor=Desk(), read=RecordsRead({}), entered=tx_entered, release=tx_release
        )
    )
    assert tx_entered.wait(10)

    changed_admission: list[int | None] = []
    role_done = threading.Event()

    def demote() -> None:
        changed_admission.append(writer.seats.set_role(sg.id, "player"))
        role_done.set()

    worker = threading.Thread(target=demote)
    worker.start()
    assert not role_done.wait(0.05)
    tx_release.set()
    worker.join(10)
    assert isinstance(in_tx.result(10), Applied)
    assert changed_admission == [admission]

    # A Command queued before a persisted role change is refused as stale.
    writer.seats.set_role(sg.id, "storyguide")
    paused, resume = holding(writer)
    writer.submit(create(Desk(), Covenant(id="", name="Durenmar")))
    queued = writer.submit(
        create(Seat(sg.id), Covenant(id="", name="Crintera")),
        expected_admission=admission,
        expected_role="storyguide",
    )
    assert paused.wait(10)
    assert writer.seats.set_role(sg.id, "player") == admission

    def wait_queued() -> Result:
        resume.set()
        return queued.result(10)

    assert_refused_unchanged(
        writer, path, wait_queued, reason="stale", match="role has changed"
    )

    writer.close()
    with pytest.raises(RuntimeError, match="closed"):
        writer.seats.load()


def test_seat_wide_resets_drop_remote_rolls_and_keep_desk_rolls(
    path: Path, writer: SingleWriter
):
    """Syncing admissions and rotating the host pin drop remote seats' held
    rolls while keeping the host desk's own held rolls spendable."""
    sg = writer.seats.create_player("Ana", "storyguide")
    writer.seats.admit(sg.id, "storyguide")
    made = writer.submit(
        create(Desk(), Character(id="", name="Aldric", confidence_gained=3))
    ).result(10)
    assert isinstance(made, Applied) and made.created_id is not None
    ch_id = made.created_id
    with read(path) as saga:
        ch_ver = saga.get(Character, ch_id).version

    def roll_as(actor: Actor) -> str:
        res = writer.submit(
            RollAbility(
                actor=actor,
                read=RecordsRead({ch_id: ch_ver}),
                character_id=ch_id,
                ability_id="ab_awareness",
                characteristic="perception",
                mode="simple",
                place=ActingAura(realm="mundane", rating=0),
            )
        ).result(10)
        assert isinstance(res, Applied) and res.roll_ids
        return res.roll_ids[0]

    desk_roll = roll_as(Desk())
    seat_roll = roll_as(Seat(sg.id))
    writer.seats.sync_admissions([(sg.id, "storyguide")])
    assert_refused_unchanged(
        writer,
        path,
        SpendConfidence(
            actor=Seat(sg.id),
            read=RecordsRead({ch_id: ch_ver}),
            character_id=ch_id,
            roll_id=seat_roll,
            points=1,
        ),
        reason="invalid",
    )

    seat_roll_2 = roll_as(Seat(sg.id))
    writer.seats.rotate_host_pin("0" * 64)
    writer.seats.admit(sg.id, "storyguide")
    assert_refused_unchanged(
        writer,
        path,
        SpendConfidence(
            actor=Seat(sg.id),
            read=RecordsRead({ch_id: ch_ver}),
            character_id=ch_id,
            roll_id=seat_roll_2,
            points=1,
        ),
        reason="invalid",
    )
    spent = writer.submit(
        SpendConfidence(
            actor=Desk(),
            read=RecordsRead({ch_id: ch_ver}),
            character_id=ch_id,
            roll_id=desk_roll,
            points=1,
        )
    ).result(10)
    assert isinstance(spent, Applied)
