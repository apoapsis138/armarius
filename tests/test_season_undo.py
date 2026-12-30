"""Undo Advance at the Command seam: game-state-only Memento snapshot,
warn-and-confirm with change-counter re-check, LEFT_TO_HOST isolation for
Remote seat storyguides, monotonic versions/change counter, Diary and
seat-revocation preservation, and corrupt/missing snapshot handling."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path

import pytest
from conftest import assert_refused_unchanged, new_saga, writer_on

from armarius.commands import (
    LEFT_TO_HOST,
    PERMISSIONS,
    Actor,
    AdvanceSeason,
    Applied,
    Change,
    ChangeEvent,
    Command,
    Create,
    Delete,
    Desk,
    NeedsConfirmation,
    Put,
    RecordsRead,
    Refusal,
    Refused,
    Result,
    Rule,
    SagaCommand,
    Seat,
    SetCreationXp,
    SingleWriter,
    SpendCreationXp,
    UndoAdvance,
    WholeSaga,
    XpSpend,
)
from armarius.commands.dates import SeasonStep, SeasonWork, Working
from armarius.records import Character, Covenant, Place, Record, SagaDate, SagaInfo
from armarius.rules.dice import SeededDice
from armarius.store import InvalidRecord, SagaReader, SagaStore, snapshot

#: Partway through its season, so an undo is seen to give back the very night.
AUTUMN = SagaDate(year=1220, month=10, day=31, night=True)
WINTER = SagaDate(year=1220, month=12, day=1)
SPRING = SagaDate(year=1221, month=3, day=1)


@pytest.fixture
def autumn(tmp_path: Path) -> Path:
    path = new_saga(tmp_path, info=SagaInfo(name="Durenmar", date=AUTUMN))
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(Covenant(id="cov-1", name="Durenmar"))
        tx.put(Character(id="ch-9", name="Tremere"))
        tx.put(
            Character(
                id="ch-1",
                name="Bonisagus",
                covenant_id="cov-1",
                sigil_holder_id="ch-9",  # Read back after the one who names it.
                owner="ana",
                concept="founder",
                known=True,
            )
        )
        tx.keep_overflow("ch-1", "ArM5", "legacy.note", "kept")
        tx.write_diary("", "Saga began.")
    return path


@pytest.fixture
def writer(autumn: Path) -> Iterator[SingleWriter]:
    with writer_on(autumn, permissions=_TEST_PERMISSIONS) as single:
        yield single


def advance(
    writer: SingleWriter,
    path: Path,
    actor: Actor | None = None,
    steps: tuple[SeasonStep, ...] = (),
) -> Result:
    with SagaReader.open(path) as saga:
        counter = saga.change_counter
    asked = AdvanceSeason(actor=actor or Desk(), read=WholeSaga(counter), steps=steps)
    return writer.submit(asked).result(10)


def put(
    writer: SingleWriter,
    actor: Actor,
    record: Record,
    version: int,
    words: str = "Edited.",
) -> Result:
    return writer.submit(
        Put(
            actor=actor,
            read=RecordsRead({record.id: version}),
            record=record,
            words=words,
        )
    ).result(10)


@dataclass(frozen=True, slots=True, kw_only=True)
class PlayerEdit(Command):
    record: Character | Covenant

    def apply(self, change: Change) -> str:
        change.write.put(self.record)
        return f"{self.record.name} updated."


@dataclass(frozen=True, slots=True, kw_only=True)
class MoveDate(Command):
    info: SagaInfo

    def apply(self, change: Change) -> str:
        change.write.set_info(self.info)
        return f"Moved date to {self.info.date}."


@dataclass(frozen=True, slots=True, kw_only=True)
class DiskFull(Command):
    def apply(self, change: Change) -> str:
        raise OSError("disk full")


_TEST_PERMISSIONS: dict[type[SagaCommand], Rule] = {
    **PERMISSIONS,
    PlayerEdit: lambda _viewer, _cmd, _saga: True,
    MoveDate: lambda viewer, _cmd, _saga: viewer.role == "storyguide",
    DiskFull: lambda viewer, _cmd, _saga: viewer.role == "storyguide",
}


def mutate_bonisagus(working: Working) -> SeasonWork:
    stored = working.saga.get(Character, "ch-1")
    working.put(replace(stored.record, concept="advanced"))
    return SeasonWork("Bonisagus studied.", frozenset({"ch-1"}))


def test_clean_undo_restores_game_state_keeps_diary_and_bumps_versions(
    autumn: Path, writer: SingleWriter
):
    with SagaReader.open(autumn) as saga:
        before_counter = saga.change_counter
        before_versions = saga.versions(["cov-1", "ch-1"])

    advanced = advance(writer, autumn, steps=(mutate_bonisagus,))
    assert isinstance(advanced, Applied)
    with SagaReader.open(autumn) as saga:
        assert saga.info().date == WINTER
        assert saga.get(Character, "ch-1").record.concept == "advanced"
        after_advance_counter = saga.change_counter
        after_advance_diary = saga.diary()
    # One written before copies of a Virtue or Flaw had ids.
    kept = snapshot.snapshot_path(autumn)
    document = json.loads(kept.read_text("utf-8"))
    for fields in document["records"]["character"]:
        fields["virtues_and_flaws"] = [{"id": "vf_tough"}]
    kept.write_text(json.dumps(document), "utf-8")

    undone = writer.submit(UndoAdvance(actor=Desk())).result(10)

    assert isinstance(undone, Applied)
    assert undone.event is not None
    assert undone.event.saga is True
    assert undone.event.change_counter > after_advance_counter
    with SagaReader.open(autumn) as saga:
        assert saga.info().date == AUTUMN
        assert saga.get(Character, "ch-1").record.concept == "founder"
        assert saga.get(Character, "ch-1").record.sigil_holder_id == "ch-9"
        (tough,) = saga.get(Character, "ch-1").record.virtues_and_flaws
        assert tough.copy_id
        assert saga.get(Covenant, "cov-1").record.name == "Durenmar"
        assert [(o.book, o.path, o.value) for o in saga.overflow("ch-1")] == [
            ("ArM5", "legacy.note", "kept")
        ]
        assert saga.change_counter == after_advance_counter + 1 > before_counter
        for record_id in ("cov-1", "ch-1"):
            assert saga.versions([record_id])[record_id] > before_versions[record_id]
            assert saga.versions([record_id])[record_id] == saga.change_counter
        diary = saga.diary()
        assert diary[:-1] == after_advance_diary
        assert diary[-1].change_counter == saga.change_counter
        assert "the night of 31 October 1220" in diary[-1].words

    again = writer.submit(UndoAdvance(actor=Desk())).result(10)
    assert isinstance(again, Refused)
    assert again.reason == "invalid"


def test_undo_warns_with_changed_records_and_restores_once_confirmed(
    autumn: Path, writer: SingleWriter
):
    assert isinstance(advance(writer, autumn), Applied)
    assert isinstance(
        put(writer, Desk(), Covenant(id="cov-1", name="Durenmar Nova"), 1), Applied
    )
    created = writer.submit(
        Create(actor=Desk(), record=Covenant(id="", name="Crintera"), words="Added.")
    ).result(10)
    assert isinstance(created, Applied) and created.created_id is not None
    cov2 = created.created_id
    assert isinstance(
        writer.submit(
            Delete(actor=Desk(), read=RecordsRead({"ch-1": 1}), character_id="ch-1")
        ).result(10),
        Applied,
    )
    with SagaReader.open(autumn) as saga:
        counter_after_edits = saga.change_counter
        diary_before_undo = saga.diary()

    warning = writer.submit(UndoAdvance(actor=Desk())).result(10)

    assert isinstance(warning, NeedsConfirmation)
    assert warning.change_counter == counter_after_edits
    assert warning.changed_records == tuple(sorted(("ch-1", "cov-1", cov2)))
    with SagaReader.open(autumn) as saga:
        assert saga.info().date == WINTER
        assert saga.get(Covenant, "cov-1").record.name == "Durenmar Nova"
        assert saga.change_counter == counter_after_edits

    confirmed = writer.submit(
        UndoAdvance(actor=Desk(), confirm_at=warning.change_counter)
    ).result(10)

    assert isinstance(confirmed, Applied)
    with SagaReader.open(autumn) as saga:
        assert saga.info().date == AUTUMN
        assert saga.get(Covenant, "cov-1").record.name == "Durenmar"
        assert saga.get(Character, "ch-1").record.name == "Bonisagus"
        assert saga.versions([cov2]) == {}
        assert saga.diary()[:-1] == diary_before_undo


def test_new_edit_while_warning_is_open_is_relisted_never_discarded_unseen(
    autumn: Path, writer: SingleWriter
):
    assert isinstance(advance(writer, autumn), Applied)
    assert isinstance(
        put(writer, Desk(), Covenant(id="cov-1", name="First edit"), 1), Applied
    )
    first_warning = writer.submit(UndoAdvance(actor=Desk())).result(10)
    assert isinstance(first_warning, NeedsConfirmation)
    assert first_warning.changed_records == ("cov-1",)

    late = writer.submit(
        Create(actor=Desk(), record=Covenant(id="", name="Late edit"), words="Late.")
    ).result(10)
    assert isinstance(late, Applied) and late.created_id is not None
    cov2 = late.created_id

    relisted = writer.submit(
        UndoAdvance(actor=Desk(), confirm_at=first_warning.change_counter)
    ).result(10)

    assert isinstance(relisted, NeedsConfirmation)
    assert relisted.change_counter > first_warning.change_counter
    assert relisted.changed_records == tuple(sorted(("cov-1", cov2)))
    with SagaReader.open(autumn) as saga:
        assert saga.info().date == WINTER
        assert saga.get(Covenant, cov2).record.name == "Late edit"

    confirmed = writer.submit(
        UndoAdvance(actor=Desk(), confirm_at=relisted.change_counter)
    ).result(10)
    assert isinstance(confirmed, Applied)
    with SagaReader.open(autumn) as saga:
        assert saga.info().date == AUTUMN
        assert saga.versions([cov2]) == {}


def test_undo_refused_once_saga_date_moved_past_advanced_season(
    autumn: Path, writer: SingleWriter
):
    assert isinstance(advance(writer, autumn), Applied)
    moved = writer.submit(
        MoveDate(
            actor=Desk(),
            read=RecordsRead({}),
            info=SagaInfo(name="Durenmar", date=SPRING),
        )
    ).result(10)
    assert isinstance(moved, Applied)

    result = writer.submit(UndoAdvance(actor=Desk())).result(10)

    assert isinstance(result, Refused)
    assert result.reason == "invalid"
    assert "moved on" in result.words
    with SagaReader.open(autumn) as saga:
        assert saga.info().date == SPRING


def test_stale_commands_from_before_or_after_advance_are_refused_after_undo(
    autumn: Path, writer: SingleWriter
):
    with SagaReader.open(autumn) as saga:
        pre_advance_version = saga.get(Covenant, "cov-1").version
    assert isinstance(advance(writer, autumn), Applied)
    assert isinstance(
        put(
            writer,
            Desk(),
            Covenant(id="cov-1", name="After advance"),
            pre_advance_version,
        ),
        Applied,
    )
    with SagaReader.open(autumn) as saga:
        post_advance_version = saga.get(Covenant, "cov-1").version
        counter = saga.change_counter

    undone = writer.submit(UndoAdvance(actor=Desk(), confirm_at=counter)).result(10)
    assert isinstance(undone, Applied)

    stale_pre = put(
        writer, Desk(), Covenant(id="cov-1", name="Stale pre"), pre_advance_version
    )
    stale_post = put(
        writer, Desk(), Covenant(id="cov-1", name="Stale post"), post_advance_version
    )

    assert stale_pre == Refused("stale", "Changed since it was read: cov-1.")
    assert stale_post == Refused("stale", "Changed since it was read: cov-1.")


def test_seat_revocations_made_after_advance_stay_revoked_after_undo(
    autumn: Path, writer: SingleWriter
):
    writer.admit("sg1", "storyguide")
    assert isinstance(advance(writer, autumn), Applied)
    writer.revoke("sg1")

    undone = writer.submit(UndoAdvance(actor=Desk())).result(10)
    assert isinstance(undone, Applied)

    with SagaReader.open(autumn) as saga:
        current_version = saga.get(Covenant, "cov-1").version
    by_revoked = put(
        writer, Seat("sg1"), Covenant(id="cov-1", name="Ghost"), current_version
    )
    assert by_revoked == Refused("revoked", "That seat has been closed.")


@pytest.mark.parametrize(
    "corrupt",
    [
        None,
        "{not json",
        '{"format": "armarius-season-undo", "format_version": 99}',
        (
            '{"format": "armarius-season-undo", "format_version": 1, '
            '"saga_id": "abc", "captured_at_change_counter": 1, '
            '"advance_change_counter": 2, "advanced_to_year": 1220, '
            '"advanced_to_season": "Winter", '
            '"info": {"name": "Durenmar", "year": 1220, "season": "Autumn"}, '
            '"records": {"dragon": []}, "overflow": [], "pictures": []}'
        ),
    ],
)
def test_missing_or_corrupt_snapshot_is_refused_without_touching_saga(
    autumn: Path, writer: SingleWriter, corrupt: str | None
):
    assert isinstance(advance(writer, autumn), Applied)
    snap = snapshot.snapshot_path(autumn)
    if corrupt is None:
        snap.unlink()
    else:
        snap.write_text(corrupt, encoding="utf-8")
    with SagaReader.open(autumn) as saga:
        before_counter = saga.change_counter
        before_diary = saga.diary()

    result = writer.submit(UndoAdvance(actor=Desk())).result(10)

    assert isinstance(result, Refused)
    assert result.reason == "invalid"
    with SagaReader.open(autumn) as saga:
        assert saga.change_counter == before_counter
        assert saga.diary() == before_diary


@pytest.mark.parametrize(
    ("field", "one", "same"),
    [
        ("abilities", {"id": "ab_dead_language", "xp": 5}, "detail"),
        ("personality_traits", {"score": 2}, "name"),
        (
            "reputations",
            {"type": "table_reputation_local", "bad": False, "xp": 5},
            "content",
        ),
    ],
)
def test_a_snapshot_holding_one_thing_twice_in_another_case_is_refused(
    autumn: Path, writer: SingleWriter, field: str, one: dict[str, object], same: str
):
    assert isinstance(advance(writer, autumn), Applied)
    kept = snapshot.snapshot_path(autumn)
    document = json.loads(kept.read_text("utf-8"))
    (held,) = (c for c in document["records"]["character"] if c["id"] == "ch-1")
    held[field] = [{**one, same: "Latin"}, {**one, same: "LATIN"}]
    kept.write_text(json.dumps(document), "utf-8")

    with pytest.raises(InvalidRecord, match="must not contain duplicate"):
        snapshot.load_snapshot(autumn)
    assert_refused_unchanged(
        writer, autumn, UndoAdvance(actor=Desk()), reason="invalid"
    )


def test_a_snapshot_dated_by_season_still_undoes(autumn: Path, writer: SingleWriter):
    assert isinstance(advance(writer, autumn), Applied)
    kept = snapshot.snapshot_path(autumn)

    def dated_by(info: tuple[int, str], advanced_to: tuple[int, str]) -> None:
        document = json.loads(kept.read_text("utf-8"))
        for held in (document["info"], document):
            for name in ("date", "advanced_to", "year", "season"):
                held.pop(name, None)
        document["info"] |= zip(("year", "season"), info, strict=True)
        names = ("advanced_to_year", "advanced_to_season")
        document |= zip(names, advanced_to, strict=True)
        kept.write_text(json.dumps({**document, "format_version": 1}), "utf-8")

    # Both years are before the calendar's first, so both move to it.
    dated_by((-1, "Winter"), (0, "Spring"))
    with pytest.raises(InvalidRecord, match="isn't from before"):
        snapshot.load_snapshot(autumn)

    dated_by((1220, "Autumn"), (1220, "Winter"))
    assert isinstance(writer.submit(UndoAdvance(actor=Desk())).result(10), Applied)
    with SagaReader.open(autumn) as saga:
        assert saga.info().date == SagaDate(year=1220, month=9, day=1)


def test_a_snapshot_with_typed_armor_and_encumbrance_still_undoes(
    autumn: Path, writer: SingleWriter
):
    with SagaReader.open(autumn) as saga:
        before = saga.get(Character, "ch-1").record
    assert isinstance(advance(writer, autumn), Applied)
    kept = snapshot.snapshot_path(autumn)
    document = json.loads(kept.read_text("utf-8"))
    for each in document["records"]["character"]:
        each |= {"armor_protection": 9, "encumbrance": 3}
    # A piece with no id could never be given or told from another.
    document["records"]["character"][0]["gear"] = [{"id": "", "name": "Rope"}]
    kept.write_text(json.dumps({**document, "format_version": 2}), "utf-8")
    with pytest.raises(InvalidRecord, match="a piece of gear has no id"):
        snapshot.load_snapshot(autumn)

    document["records"]["character"][0]["gear"] = []
    kept.write_text(json.dumps({**document, "format_version": 2}), "utf-8")
    assert isinstance(writer.submit(UndoAdvance(actor=Desk())).result(10), Applied)
    with SagaReader.open(autumn) as saga:
        assert saga.get(Character, "ch-1").record == before


def test_a_snapshot_whose_covenant_stood_on_no_place_still_undoes(
    autumn: Path, writer: SingleWriter
):
    assert isinstance(advance(writer, autumn), Applied)
    kept = snapshot.snapshot_path(autumn)
    document = json.loads(kept.read_text("utf-8"))
    del document["records"]["place"]
    (covenant,) = document["records"]["covenant"]
    del covenant["place_id"]
    kept.write_text(json.dumps({**document, "format_version": 3}), "utf-8")

    assert isinstance(writer.submit(UndoAdvance(actor=Desk())).result(10), Applied)
    with SagaReader.open(autumn) as saga:
        (place,) = [each.record for each in saga.find(Place)]
        home = Covenant(id="cov-1", name="Durenmar", place_id=place.id)
        assert saga.get(Covenant, "cov-1").record == home
        assert place == Place(id=place.id, name="Durenmar")


def test_failed_season_advance_leaves_previous_snapshot_untouched(
    autumn: Path, writer: SingleWriter
):
    assert isinstance(advance(writer, autumn), Applied)
    prior_bytes = snapshot.snapshot_path(autumn).read_bytes()

    def failing_step(_: Working) -> SeasonWork:
        raise Refusal("Step refused.")

    failed = advance(writer, autumn, steps=(failing_step,))

    assert failed == Refused("invalid", "Step refused.")
    assert snapshot.snapshot_path(autumn).read_bytes() == prior_bytes
    assert not list(autumn.parent.glob("*.part"))


def test_seat_storyguide_undo_returns_left_to_host_when_another_storyguide_edited(
    autumn: Path, writer: SingleWriter
):
    writer.admit("sg1", "storyguide")
    writer.admit("sg2", "storyguide")
    assert isinstance(advance(writer, autumn, actor=Seat("sg1")), Applied)

    assert isinstance(
        put(writer, Desk(), Covenant(id="cov-1", name="Host secret"), 1), Applied
    )
    by_sg1 = writer.submit(UndoAdvance(actor=Seat("sg1"))).result(10)
    assert isinstance(by_sg1, Refused)
    assert by_sg1.reason == LEFT_TO_HOST
    assert "cov-1" not in by_sg1.words

    with SagaReader.open(autumn) as saga:
        counter = saga.change_counter
    forced = writer.submit(UndoAdvance(actor=Seat("sg1"), confirm_at=counter)).result(
        10
    )
    assert isinstance(forced, Refused)
    assert forced.reason == LEFT_TO_HOST

    host_warn = writer.submit(UndoAdvance(actor=Desk())).result(10)
    assert isinstance(host_warn, NeedsConfirmation)
    assert isinstance(
        writer.submit(
            UndoAdvance(actor=Desk(), confirm_at=host_warn.change_counter)
        ).result(10),
        Applied,
    )

    assert isinstance(advance(writer, autumn, actor=Seat("sg1")), Applied)
    with SagaReader.open(autumn) as saga:
        cov_ver = saga.get(Covenant, "cov-1").version
    assert isinstance(
        put(writer, Seat("sg2"), Covenant(id="cov-1", name="SG2 secret"), cov_ver),
        Applied,
    )
    writer.revoke("sg2")

    after_revoke = writer.submit(UndoAdvance(actor=Seat("sg1"))).result(10)
    assert isinstance(after_revoke, Refused)
    assert after_revoke.reason == LEFT_TO_HOST


def test_seat_storyguide_undo_warns_and_confirms_for_own_or_player_edits(
    autumn: Path, writer: SingleWriter
):
    writer.admit("sg1", "storyguide")
    writer.admit("ana", "player")
    assert isinstance(advance(writer, autumn, actor=Seat("sg1")), Applied)

    assert writer.submit(UndoAdvance(actor=Seat("ana"))).result(10) == Refused(
        "not permitted", "A player may not make that change."
    )

    with SagaReader.open(autumn) as saga:
        ch_ver = saga.get(Character, "ch-1").version
        cov_ver = saga.get(Covenant, "cov-1").version
    assert isinstance(
        writer.submit(
            PlayerEdit(
                actor=Seat("ana"),
                read=RecordsRead({"ch-1": ch_ver}),
                record=Character(
                    id="ch-1",
                    name="Bonisagus",
                    covenant_id="cov-1",
                    owner="ana",
                    concept="player edit",
                    known=True,
                ),
            )
        ).result(10),
        Applied,
    )
    assert isinstance(
        put(writer, Seat("sg1"), Covenant(id="cov-1", name="SG1 edit"), cov_ver),
        Applied,
    )

    warning = writer.submit(UndoAdvance(actor=Seat("sg1"))).result(10)
    assert isinstance(warning, NeedsConfirmation)
    assert warning.changed_records == ("ch-1", "cov-1")

    confirmed = writer.submit(
        UndoAdvance(actor=Seat("sg1"), confirm_at=warning.change_counter)
    ).result(10)
    assert isinstance(confirmed, Applied)
    with SagaReader.open(autumn) as saga:
        assert saga.info().date == AUTUMN
        assert saga.get(Character, "ch-1").record.concept == "founder"
        assert saga.get(Covenant, "cov-1").record.name == "Durenmar"


def test_seat_storyguide_is_never_told_of_a_changed_record_they_cant_read(
    autumn: Path, writer: SingleWriter
):
    writer.admit("sg1", "storyguide")
    writer.admit("ana", "player")
    hidden = Covenant(id="cov-2", name="Hidden", storyguide_id="sg2", known=False)

    def put_covenant(actor: Actor, record: Covenant) -> Result:
        asked = PlayerEdit(actor=actor, read=RecordsRead({}), record=record)
        return writer.submit(asked).result(10)

    def left_to_host(unnamed: str) -> None:
        by_sg1 = writer.submit(UndoAdvance(actor=Seat("sg1"))).result(10)
        assert isinstance(by_sg1, Refused)
        assert by_sg1.reason == LEFT_TO_HOST
        assert unnamed not in by_sg1.words

    assert isinstance(put_covenant(Desk(), hidden), Applied)
    assert isinstance(advance(writer, autumn, actor=Seat("sg1")), Applied)
    edited = replace(hidden, name="Edited as a player")
    assert isinstance(put_covenant(Seat("ana"), edited), Applied)
    left_to_host("cov-2")

    assert isinstance(
        writer.submit(UndoAdvance(actor=Desk(), confirm_at=4)).result(10), Applied
    )
    assert isinstance(advance(writer, autumn, actor=Seat("sg1")), Applied)
    with SagaReader.open(autumn) as saga:
        read = RecordsRead(saga.versions(["ch-1"]))
    removal = Delete(actor=Seat("sg1"), read=read, character_id="ch-1")
    assert isinstance(writer.submit(removal).result(10), Applied)
    left_to_host("ch-1")


def test_undo_and_left_to_host_persist_across_writer_restart(autumn: Path):
    with writer_on(autumn) as first:
        first.admit("sg1", "storyguide")
        first.admit("sg2", "storyguide")
        assert isinstance(advance(first, autumn, actor=Seat("sg1")), Applied)
        assert isinstance(
            put(first, Seat("sg2"), Covenant(id="cov-1", name="SG2 edit"), 1), Applied
        )

    with writer_on(autumn) as reopened:
        reopened.admit("sg1", "storyguide")
        by_sg1 = reopened.submit(UndoAdvance(actor=Seat("sg1"))).result(10)
        assert isinstance(by_sg1, Refused)
        assert by_sg1.reason == LEFT_TO_HOST

        warning = reopened.submit(UndoAdvance(actor=Desk())).result(10)
        assert isinstance(warning, NeedsConfirmation)
        assert isinstance(
            reopened.submit(
                UndoAdvance(actor=Desk(), confirm_at=warning.change_counter)
            ).result(10),
            Applied,
        )

    with SagaReader.open(autumn) as saga:
        assert saga.info().date == AUTUMN
        assert saga.get(Covenant, "cov-1").record.name == "Durenmar"


def test_snapshot_publish_failure_still_applies_advance_even_if_cleanup_fails(
    autumn: Path, writer: SingleWriter, monkeypatch: pytest.MonkeyPatch
):
    assert isinstance(advance(writer, autumn), Applied)
    events: list[int] = []
    writer.on_change(lambda event: events.append(event.change_counter))

    def fail_replace(_src: object, _dst: object) -> None:
        raise PermissionError("held open")

    real_unlink = Path.unlink

    def fail_part_unlink(self: Path, missing_ok: bool = False) -> None:
        if self.name.endswith(".part"):
            raise PermissionError("locked part")
        real_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr("os.replace", fail_replace)
    monkeypatch.setattr(Path, "unlink", fail_part_unlink)

    second = advance(writer, autumn)

    assert isinstance(second, Applied)
    assert second.event is not None
    assert events == [second.event.change_counter]
    assert not snapshot.snapshot_path(autumn).exists()


def test_failed_commit_leaves_previous_season_undoable(
    autumn: Path, writer: SingleWriter, monkeypatch: pytest.MonkeyPatch
):
    assert isinstance(advance(writer, autumn), Applied)
    prior_bytes = snapshot.snapshot_path(autumn).read_bytes()
    real_write = SagaStore.write

    @contextmanager
    def failing_commit(self: SagaStore):
        with real_write(self) as tx:
            yield tx
            raise RuntimeError("commit failed")

    monkeypatch.setattr(SagaStore, "write", failing_commit)

    with pytest.raises(RuntimeError, match="commit failed"):
        advance(writer, autumn)

    monkeypatch.undo()
    assert not list(autumn.parent.glob("*.part"))
    assert snapshot.snapshot_path(autumn).read_bytes() == prior_bytes
    assert isinstance(writer.submit(UndoAdvance(actor=Desk())).result(10), Applied)
    with SagaReader.open(autumn) as saga:
        assert saga.info().date == AUTUMN


def test_command_oserror_is_not_blamed_on_snapshot(autumn: Path, writer: SingleWriter):
    with pytest.raises(OSError, match="disk full"):
        writer.submit(DiskFull(actor=Desk(), read=RecordsRead({}))).result(10)


def test_undo_refused_for_snapshot_from_another_saga(tmp_path: Path):
    first_dir = tmp_path / "first"
    second_dir = tmp_path / "second"
    first_dir.mkdir()
    second_dir.mkdir()
    info = SagaInfo(name="Durenmar", date=AUTUMN)
    first_path = new_saga(first_dir, info=info)
    second_path = new_saga(second_dir, info=info)

    with (
        writer_on(first_path, dice=SeededDice(1)) as first_writer,
        writer_on(second_path, dice=SeededDice(2)) as second_writer,
    ):
        assert isinstance(advance(first_writer, first_path), Applied)
        assert isinstance(advance(second_writer, second_path), Applied)

        snapshot.snapshot_path(second_path).write_bytes(
            snapshot.snapshot_path(first_path).read_bytes()
        )

        result = second_writer.submit(UndoAdvance(actor=Desk())).result(10)

        assert isinstance(result, Refused)
        assert result.reason == "invalid"
        with SagaReader.open(second_path) as saga:
            assert saga.info().date == WINTER


def test_undo_refused_when_snapshot_counter_is_ahead_of_saga(
    autumn: Path, writer: SingleWriter
):
    assert isinstance(advance(writer, autumn), Applied)
    snap = snapshot.snapshot_path(autumn)
    text = snap.read_text(encoding="utf-8").replace(
        '"advance_change_counter": 2', '"advance_change_counter": 99'
    )
    snap.write_text(text, encoding="utf-8")

    result = writer.submit(UndoAdvance(actor=Desk())).result(10)

    assert isinstance(result, Refused)
    assert result.reason == "invalid"
    with SagaReader.open(autumn) as saga:
        assert saga.info().date == WINTER


def test_undo_warns_when_saga_info_changed_without_record_edits(
    autumn: Path, writer: SingleWriter
):
    assert isinstance(advance(writer, autumn), Applied)
    renamed = writer.submit(
        MoveDate(
            actor=Desk(),
            read=RecordsRead({}),
            info=SagaInfo(name="Durenmar II", date=WINTER),
        )
    ).result(10)
    assert isinstance(renamed, Applied)

    warning = writer.submit(UndoAdvance(actor=Desk())).result(10)

    assert isinstance(warning, NeedsConfirmation)
    assert warning.changed_records == ()
    assert warning.saga_changed is True


def test_empty_seat_id_is_refused(writer: SingleWriter):
    with pytest.raises(ValueError, match="seat"):
        writer.admit("", "storyguide")
    with pytest.raises(ValueError, match="seat"):
        writer.admit("   ", "storyguide")
    assert writer.submit(UndoAdvance(actor=Seat(""))).result(10) == Refused(
        "revoked", "That seat has been closed."
    )


def test_stale_confirmation_from_earlier_season_never_undoes_newer_season(
    autumn: Path, writer: SingleWriter
):
    assert isinstance(advance(writer, autumn), Applied)
    assert isinstance(
        put(writer, Desk(), Covenant(id="cov-1", name="Winter edit"), 1), Applied
    )
    winter_warning = writer.submit(UndoAdvance(actor=Desk())).result(10)
    assert isinstance(winter_warning, NeedsConfirmation)

    assert isinstance(advance(writer, autumn), Applied)

    stale_confirm = writer.submit(
        UndoAdvance(actor=Desk(), confirm_at=winter_warning.change_counter)
    ).result(10)

    assert isinstance(stale_confirm, Refused)
    assert stale_confirm.reason == "stale"
    with SagaReader.open(autumn) as saga:
        assert saga.info().date == SPRING


def test_warning_excludes_changes_made_during_the_advance_itself(
    autumn: Path, writer: SingleWriter
):
    assert isinstance(advance(writer, autumn, steps=(mutate_bonisagus,)), Applied)
    assert isinstance(
        put(writer, Desk(), Covenant(id="cov-1", name="Renamed after advance"), 1),
        Applied,
    )

    warning = writer.submit(UndoAdvance(actor=Desk())).result(10)

    assert isinstance(warning, NeedsConfirmation)
    assert warning.changed_records == ("cov-1",)


def _set_xp(
    writer: SingleWriter,
    path: Path,
    actor: Actor,
    character_id: str,
    amount: int,
) -> Result:
    with SagaReader.open(path) as saga:
        ver = saga.get(Character, character_id).version
    return writer.submit(
        SetCreationXp(
            actor=actor,
            read=RecordsRead({character_id: ver}),
            character_id=character_id,
            budget="stage_childhood",
            spends=(XpSpend(target="ab_awareness", amount=amount),),
        )
    ).result(10)


def test_non_diary_storyguide_creation_spend_triggers_left_to_host_across_restart(
    autumn: Path,
):
    """A host or second storyguide's non-Diary creation-xp edit after a season
    advance leaves UndoAdvance LEFT_TO_HOST for another storyguide seat even
    after a writer restart, while the same seat's own non-Diary edit asks only
    for confirmation and Undo clears the tracking table cleanly."""
    with SagaStore.open(autumn) as store, store.write() as tx:
        tx.put(
            Character(
                id="ch-make",
                name="Jocosa",
                play_state="In Creation",
                owner="ana",
                known=True,
            )
        )

    # 1. Host desk non-Diary creation spend -> LEFT_TO_HOST for sg1 after restart.
    with writer_on(autumn, permissions=_TEST_PERMISSIONS) as w1:
        w1.admit("sg1", "storyguide")
        assert isinstance(advance(w1, autumn, actor=Seat("sg1")), Applied)
        with SagaReader.open(autumn) as saga:
            advance_counter = saga.change_counter
            diary_after_advance = saga.diary()
        # Refused spend writes nothing and leaves no storyguide_change row.
        with SagaReader.open(autumn) as saga:
            ver = saga.get(Character, "ch-make").version
        assert_refused_unchanged(
            w1,
            autumn,
            lambda: w1.submit(
                SpendCreationXp(
                    actor=Desk(),
                    read=RecordsRead({"ch-make": ver}),
                    character_id="ch-make",
                    budget="stage_childhood",
                    target="ab_elsewhere",
                    amount=5,
                )
            ).result(10),
            reason="invalid",
        )
        # No-op SetCreationXp (0 when already 0) changes nothing.
        noop = _set_xp(w1, autumn, Desk(), "ch-make", 0)
        assert isinstance(noop, Applied) and noop.event is None
        with SagaReader.open(autumn) as saga:
            assert not saga.other_storyguide_changed_since(advance_counter, "sg1")

        # Real host spend: writes no Diary entry, but persists storyguide_change.
        applied = _set_xp(w1, autumn, Desk(), "ch-make", 10)
        assert isinstance(applied, Applied) and applied.event is not None
        with SagaReader.open(autumn) as saga:
            assert saga.diary() == diary_after_advance

    with writer_on(autumn, permissions=_TEST_PERMISSIONS) as w2:
        w2.admit("sg1", "storyguide")
        assert_refused_unchanged(
            w2,
            autumn,
            lambda: w2.submit(UndoAdvance(actor=Seat("sg1"))).result(10),
            reason=LEFT_TO_HOST,
            match="leave this undo to the host",
        )
        # Host can still confirm and undo, which clears storyguide_change.
        warn = w2.submit(UndoAdvance(actor=Desk())).result(10)
        assert isinstance(warn, NeedsConfirmation)
        assert warn.changed_records == ("ch-make",)
        undone = w2.submit(
            UndoAdvance(actor=Desk(), confirm_at=warn.change_counter)
        ).result(10)
        assert isinstance(undone, Applied)

    # 2. sg1's own non-Diary spend -> NeedsConfirmation (not LEFT_TO_HOST);
    #    sg2's non-Diary spend -> LEFT_TO_HOST for sg1 across restart;
    #    host Undo clears sg2's storyguide_change row cleanly.
    with writer_on(autumn, permissions=_TEST_PERMISSIONS) as w3:
        w3.admit("sg1", "storyguide")
        w3.admit("sg2", "storyguide")
        assert isinstance(advance(w3, autumn, actor=Seat("sg1")), Applied)
        with SagaReader.open(autumn) as saga:
            second_advance = saga.change_counter
        assert isinstance(_set_xp(w3, autumn, Seat("sg1"), "ch-make", 15), Applied)
        own_warn = w3.submit(UndoAdvance(actor=Seat("sg1"))).result(10)
        assert isinstance(own_warn, NeedsConfirmation)
        assert own_warn.changed_records == ("ch-make",)
        assert isinstance(_set_xp(w3, autumn, Seat("sg2"), "ch-make", 20), Applied)

    with writer_on(autumn, permissions=_TEST_PERMISSIONS) as w4:
        w4.admit("sg1", "storyguide")
        assert_refused_unchanged(
            w4,
            autumn,
            lambda: w4.submit(UndoAdvance(actor=Seat("sg1"))).result(10),
            reason=LEFT_TO_HOST,
        )
        host_warn = w4.submit(UndoAdvance(actor=Desk())).result(10)
        assert isinstance(host_warn, NeedsConfirmation)
        assert isinstance(
            w4.submit(
                UndoAdvance(actor=Desk(), confirm_at=host_warn.change_counter)
            ).result(10),
            Applied,
        )
        # Excluding the host's own Undo Diary entry (`actor == ""`), no
        # storyguide_change row for sg2 remains after Undo.
        with SagaReader.open(autumn) as saga:
            assert not saga.other_storyguide_changed_since(second_advance, "")


def test_non_diary_player_creation_spend_still_requires_undo_confirmation(
    autumn: Path,
):
    """A player's post-advance creation-xp edit writes no Diary entry, still
    emits a ChangeEvent, asks sg1 for confirmation (not LEFT_TO_HOST), and
    restores cleanly when sg1 confirms Undo."""
    with SagaStore.open(autumn) as store, store.write() as tx:
        tx.put(
            Character(
                id="ch-make",
                name="Jocosa",
                play_state="In Creation",
                owner="ana",
                known=True,
            )
        )

    with writer_on(autumn, permissions=_TEST_PERMISSIONS) as w:
        events: list[ChangeEvent] = []
        w.on_change(events.append)
        w.admit("sg1", "storyguide")
        w.admit("ana", "player")
        assert isinstance(advance(w, autumn, actor=Seat("sg1")), Applied)
        with SagaReader.open(autumn) as saga:
            diary_after_advance = saga.diary()

        events.clear()
        applied = _set_xp(w, autumn, Seat("ana"), "ch-make", 15)
        assert isinstance(applied, Applied) and applied.event is not None
        assert len(events) == 1 and "ch-make" in events[0].records
        with SagaReader.open(autumn) as saga:
            assert saga.diary() == diary_after_advance

        warn = w.submit(UndoAdvance(actor=Seat("sg1"))).result(10)
        assert isinstance(warn, NeedsConfirmation)
        assert warn.changed_records == ("ch-make",)

        undone = w.submit(
            UndoAdvance(actor=Seat("sg1"), confirm_at=warn.change_counter)
        ).result(10)
        assert isinstance(undone, Applied)
        with SagaReader.open(autumn) as saga:
            assert saga.get(Character, "ch-make").record.abilities == ()
