"""The Command seam (ADR 0048): a Command goes to the single writer, and the
saga, its Diary and the change events are read back as anyone would."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from armarius.commands import (
    PERMISSIONS,
    Actor,
    Applied,
    Change,
    ChangeEvent,
    Command,
    Desk,
    Put,
    RecordsRead,
    Refused,
    Result,
    Seat,
    SingleWriter,
)
from armarius.records import Character, Covenant, Record, SagaInfo, Secret
from armarius.rules.dice import SeededDice
from armarius.seats import Role, Viewer
from armarius.store import DiaryEntry, SagaReader, SagaReads, SagaStore

INFO = SagaInfo(name="Durenmar", year=1220, season="Spring")


@pytest.fixture
def path(tmp_path: Path) -> Path:
    saga = tmp_path / "Durenmar.armarius"
    SagaStore.create(saga, INFO).close()
    return saga


@pytest.fixture
def writer(path: Path) -> Iterator[SingleWriter]:
    def anyone(_: Viewer, __: Command, ___: SagaReads) -> bool:
        return True

    ours = (Waiting, FoundTwo, Nothing, Remove)
    rules = {**PERMISSIONS, **dict.fromkeys(ours, anyone)}
    single = SingleWriter(path, dice=SeededDice(1220), permissions=rules)
    yield single
    single.close()


def read(path: Path) -> SagaReader:
    return SagaReader.open(path)


def test_a_desk_command_lands_with_its_diary_entry_and_event(
    path: Path, writer: SingleWriter
):
    events: list[ChangeEvent] = []
    writer.on_change(events.append)

    result = writer.submit(
        Put(
            actor=Desk(),
            read=RecordsRead({"cov-1": 0}),
            record=Covenant(id="cov-1", name="Durenmar"),
            words="Durenmar was founded.",
        )
    ).result(timeout=10)

    event = ChangeEvent(change_counter=1, records=frozenset({"cov-1"}), saga=False)
    assert result == Applied(event)
    assert events == [event]
    with read(path) as saga:
        assert saga.get(Covenant, "cov-1").version == 1
        assert saga.change_counter == 1
        assert saga.diary() == [
            DiaryEntry(
                change_counter=1,
                year=1220,
                season="Spring",
                actor="",
                words="Durenmar was founded.",
                about=frozenset({"cov-1"}),
            )
        ]


def put(
    actor: Actor, read: dict[str, int], record: Record, words: str = "Changed."
) -> Put:
    return Put(actor=actor, read=RecordsRead(read), record=record, words=words)


def found(writer: SingleWriter, *names: str) -> None:
    for number, name in enumerate(names, 1):
        record = Covenant(id=f"cov-{number}", name=name)
        result = writer.submit(put(Desk(), {record.id: 0}, record)).result(10)
        assert isinstance(result, Applied)


def test_a_change_to_another_record_never_refuses_a_command(
    path: Path, writer: SingleWriter
):
    found(writer, "Durenmar", "Crintera")
    with read(path) as saga:
        dialog_read = {"cov-1": saga.get(Covenant, "cov-1").version}

    writer.submit(
        put(Desk(), {"cov-2": 2}, Covenant(id="cov-2", name="Crintera Nova"))
    ).result(10)
    result = writer.submit(
        put(Desk(), dialog_read, Covenant(id="cov-1", name="Durenmar Vetus"))
    ).result(10)

    assert isinstance(result, Applied)
    with read(path) as saga:
        assert saga.get(Covenant, "cov-1").record.name == "Durenmar Vetus"
        assert saga.versions(["cov-1", "cov-2"]) == {"cov-1": 4, "cov-2": 3}
        assert saga.change_counter == 4


def test_a_command_whose_read_record_changed_is_refused_and_writes_nothing(
    path: Path, writer: SingleWriter
):
    found(writer, "Durenmar")
    dialog_read = {"cov-1": 1}
    writer.admit("ana", "storyguide")
    writer.submit(
        put(Seat("ana"), dialog_read, Covenant(id="cov-1", name="Durenmar Nova"))
    ).result(10)

    result = writer.submit(
        put(Desk(), dialog_read, Covenant(id="cov-1", name="Durenmar Vetus"))
    ).result(10)

    assert result == Refused("stale", "Changed since it was read: cov-1.")
    with read(path) as saga:
        assert saga.get(Covenant, "cov-1").record.name == "Durenmar Nova"
        assert saga.change_counter == 2
        assert [entry.change_counter for entry in saga.diary()] == [1, 2]


def test_a_record_created_meanwhile_refuses_a_command_that_read_it_absent(
    path: Path, writer: SingleWriter
):
    found(writer, "Durenmar")

    result = writer.submit(
        put(Desk(), {"cov-1": 0}, Covenant(id="cov-1", name="Another Durenmar"))
    ).result(10)

    assert result == Refused("stale", "Changed since it was read: cov-1.")


def test_a_revoked_seats_queued_command_never_applies(path: Path, writer: SingleWriter):
    writer.admit("ana", "storyguide")
    entered, release = threading.Event(), threading.Event()

    def hold(_: ChangeEvent) -> None:
        entered.set()
        release.wait(10)

    writer.on_change(hold)
    first = writer.submit(
        put(Desk(), {"cov-1": 0}, Covenant(id="cov-1", name="Durenmar"))
    )
    queued = writer.submit(
        put(Seat("ana"), {"cov-2": 0}, Covenant(id="cov-2", name="Crintera"))
    )
    assert entered.wait(10)
    writer.revoke("ana")
    release.set()

    assert isinstance(first.result(10), Applied)
    assert queued.result(10) == Refused("revoked", "That seat has been closed.")
    with read(path) as saga:
        assert saga.versions(["cov-1", "cov-2"]) == {"cov-1": 1}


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
    covenant = Covenant(id="cov-1", name="Durenmar")

    by_player = writer.submit(put(Seat("ana"), {"cov-1": 0}, covenant)).result(10)
    by_storyguide = writer.submit(
        put(Seat("sg"), {"cov-1": 0}, covenant, "Durenmar was founded.")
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
        "character 'ch-1' not saved: it links to something that isn't in the saga.",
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
            record = Covenant(id=f"cov-{number}-{turn}", name=f"Covenant {turn}")
            results.append(writer.submit(put(actor, {record.id: 0}, record)).result(10))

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
        put(Desk(), {"cov-1": 0}, Covenant(id="cov-1", name="Durenmar"), "   ")
    ).result(10)

    assert result == Refused("invalid", "A Diary entry needs words.")
    with read(path) as saga:
        assert (saga.change_counter, saga.diary()) == (0, [])


def test_a_command_that_refuses_itself_writes_nothing(path: Path, writer: SingleWriter):
    unread = Put(
        actor=Desk(),
        read=RecordsRead({"cov-2": 0}),
        record=Covenant(id="cov-1", name="Durenmar"),
        words="Durenmar was founded.",
    )

    result = writer.submit(unread).result(10)

    assert result == Refused("invalid", "'cov-1' wasn't read before it was changed.")
    with read(path) as saga:
        assert (saga.change_counter, saga.versions(["cov-1"])) == (0, {})


def test_one_changed_record_among_several_read_refuses_the_command(
    path: Path, writer: SingleWriter
):
    found(writer, "Durenmar", "Crintera")
    dialog_read = {"cov-1": 1, "cov-2": 2}
    writer.submit(
        put(Desk(), {"cov-2": 2}, Covenant(id="cov-2", name="Crintera Nova"))
    ).result(10)

    result = writer.submit(
        put(Desk(), dialog_read, Covenant(id="cov-1", name="Durenmar Vetus"))
    ).result(10)

    assert result == Refused("stale", "Changed since it was read: cov-2.")


@dataclass(frozen=True, slots=True, kw_only=True)
class Remove(Command):
    record_id: str

    def apply(self, change: Change) -> str:
        change.write.delete(Covenant, self.record_id)
        return f"{self.record_id} was removed."


def test_a_record_removed_since_it_was_read_refuses_the_command(
    path: Path, writer: SingleWriter
):
    found(writer, "Durenmar")
    writer.submit(Remove(actor=Desk(), read=RecordsRead({}), record_id="cov-1")).result(
        10
    )

    result = writer.submit(
        put(Desk(), {"cov-1": 1}, Covenant(id="cov-1", name="Durenmar Vetus"))
    ).result(10)

    assert result == Refused("stale", "Changed since it was read: cov-1.")


def test_a_record_removed_and_made_again_refuses_a_command_that_read_the_old_one(
    path: Path, writer: SingleWriter
):
    found(writer, "Durenmar")
    writer.submit(Remove(actor=Desk(), read=RecordsRead({}), record_id="cov-1")).result(
        10
    )
    found(writer, "Durenmar Nova")

    result = writer.submit(
        put(Desk(), {"cov-1": 1}, Covenant(id="cov-1", name="Durenmar Vetus"))
    ).result(10)

    assert result == Refused("stale", "Changed since it was read: cov-1.")


def holding(writer: SingleWriter) -> tuple[threading.Event, threading.Event]:
    """Hold the writer in its first change listener until `release` is set."""
    entered, release = threading.Event(), threading.Event()

    def hold(_: ChangeEvent) -> None:
        entered.set()
        release.wait(10)

    writer.on_change(hold)
    return entered, release


def test_a_seat_revoked_and_admitted_again_never_applies_what_it_queued_before(
    path: Path, writer: SingleWriter
):
    writer.admit("ana", "storyguide")
    entered, release = holding(writer)
    writer.submit(put(Desk(), {"cov-1": 0}, Covenant(id="cov-1", name="Durenmar")))
    queued = writer.submit(
        put(Seat("ana"), {"cov-2": 0}, Covenant(id="cov-2", name="Crintera"))
    )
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
    first = writer.submit(
        put(Desk(), {"cov-1": 0}, Covenant(id="cov-1", name="Durenmar"))
    )
    queued = writer.submit(
        put(Desk(), {"cov-2": 0}, Covenant(id="cov-2", name="Crintera"))
    )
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
        writer.submit(put(Desk(), {"cov-3": 0}, Covenant(id="cov-3", name="Fengheld")))


def test_a_seat_submits_without_waiting_for_the_open_transaction(
    path: Path, writer: SingleWriter
):
    writer.admit("ana", "storyguide")
    entered, release = threading.Event(), threading.Event()
    applying = writer.submit(
        Waiting(actor=Desk(), read=RecordsRead({}), entered=entered, release=release)
    )
    assert entered.wait(10)

    queued = writer.submit(
        put(Seat("ana"), {"cov-2": 0}, Covenant(id="cov-2", name="Crintera"))
    )
    with read(path) as saga:
        committed_while_submitting = saga.change_counter
    release.set()

    assert committed_while_submitting == 0
    assert isinstance(applying.result(10), Applied)
    assert isinstance(queued.result(10), Applied)


@pytest.mark.parametrize(
    ("again", "expected"),
    [
        ("storyguide", "applied"),
        ("player", "not permitted"),
    ],
)
def test_admitting_a_seat_again_changes_its_role_without_revoking_it(
    path: Path, writer: SingleWriter, again: Role, expected: str
):
    writer.admit("ana", "storyguide")
    entered, release = holding(writer)
    writer.submit(put(Desk(), {"cov-1": 0}, Covenant(id="cov-1", name="Durenmar")))
    queued = writer.submit(
        put(Seat("ana"), {"cov-2": 0}, Covenant(id="cov-2", name="Crintera"))
    )
    assert entered.wait(10)
    writer.admit("ana", again)
    release.set()

    result = queued.result(10)
    outcome = "applied" if isinstance(result, Applied) else result.reason
    assert outcome == expected


def test_what_a_player_queued_isnt_applied_as_a_storyguides_change(
    path: Path, writer: SingleWriter
):
    """They saw no Secret to send back, so it must not be cleared."""
    secret = Secret(id="s-1", title="Lineage", text="Merinita's.")
    magus = Character(id="ch-1", name="Tytalus", owner="ana", secrets=(secret,))
    writer.submit(put(Desk(), {"ch-1": 0}, magus)).result(10)
    writer.admit("ana", "player")
    entered, release = holding(writer)
    writer.submit(put(Desk(), {"cov-1": 0}, Covenant(id="cov-1", name="Durenmar")))
    queued = writer.submit(
        put(Seat("ana"), {"ch-1": 1}, replace(magus, name="Changed", secrets=()))
    )
    assert entered.wait(10)
    writer.admit("ana", "storyguide")
    release.set()

    assert isinstance(queued.result(10), Applied)
    with read(path) as saga:
        kept = saga.get(Character, "ch-1").record
        assert (kept.name, kept.secrets) == ("Changed", (secret,))
