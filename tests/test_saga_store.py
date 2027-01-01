"""The saga store's Repository seam: records go in and come back through
`SagaStore`, whatever tables hold them."""

from __future__ import annotations

import json
import secrets
import sqlite3
import subprocess
import sys
import threading
from dataclasses import dataclass, fields
from pathlib import Path

import pytest

from armarius.records import (
    HOST,
    TROUPE,
    CalendarEntry,
    Character,
    Covenant,
    Place,
    Record,
    Recurrence,
    SagaDate,
    SagaInfo,
    owner_of,
)
from armarius.store import (
    InvalidRecord,
    LinkError,
    MissingRecord,
    NotASaga,
    Overflow,
    SagaPlayer,
    SagaReader,
    SagaStore,
    SavedInvite,
    SavedJoinRequest,
    SeatAuthReader,
    Stored,
    StoreError,
    UnreadableSaga,
    player_reference_problem,
)
from armarius.store import kinds as store_kinds

INFO = SagaInfo(name="Durenmar", date=SagaDate(year=1220, month=3, day=1))
PLAN = "season_plan"  # It names nobody: its character's storyguide is its own.
LEAP_NIGHT = SagaDate(year=1224, month=2, day=29, night=True)


@pytest.fixture
def saga(tmp_path: Path):
    store = SagaStore.create(tmp_path / "Durenmar.armarius", INFO)
    yield store
    store.close()


def test_a_written_record_reads_back_with_its_version(saga: SagaStore):
    covenant = Covenant(id="cov-1", name="Durenmar")
    character = Character(id="ch-1", name="Bonisagus", covenant_id="cov-1")
    with saga.write() as tx:
        tx.put(covenant)
        tx.put(character)

    stored = saga.get(Character, "ch-1")
    assert stored.record == character
    assert stored.version == 1
    assert saga.get(Covenant, "cov-1").record == covenant

    with saga.write() as tx:
        tx.put(
            Character(
                id="ch-1",
                name="Bonisagus",
                concept="Founder'; DROP TABLE character; --",
            )
        )

    updated = saga.get(Character, "ch-1")
    assert updated.version == 2
    assert updated.record.concept == "Founder'; DROP TABLE character; --"
    assert saga.get(Covenant, "cov-1").version == 1
    assert saga.change_counter == 2


def test_a_character_saved_with_no_type_or_year_of_birth_is_a_companion(
    saga: SagaStore, tmp_path: Path
):
    with saga.write() as tx:
        tx.put(
            Character(
                id="ch-1",
                name="Bonisagus",
                type="magus",
                year_of_birth=690,
                play_state="In Creation",
                stamina=2,
            )
        )
    made = saga.get(Character, "ch-1").record
    assert (made.type, made.play_state) == ("magus", "In Creation")
    raw = sqlite3.connect(tmp_path / "Durenmar.armarius")
    with raw:
        raw.execute(
            "UPDATE character SET body = "
            "json_remove(body, '$.type', '$.year_of_birth', '$.play_state')"
        )
    raw.close()

    older = saga.get(Character, "ch-1")
    assert (older.record.type, older.record.year_of_birth) == ("companion", None)
    assert (older.record.play_state, older.record.stamina) == ("In Play", 2)
    assert (older.record.name, older.version) == ("Bonisagus", 1)


def test_a_record_put_twice_in_one_write_moves_on_one_version(saga: SagaStore):
    with saga.write() as tx:
        tx.put(Covenant(id="cov-1", name="Durenmar"))
        tx.put(Covenant(id="cov-1", name="Durenmar Vetus"))

    stored = saga.get(Covenant, "cov-1")
    assert (stored.record.name, stored.version, saga.change_counter) == (
        "Durenmar Vetus",
        1,
        1,
    )


def test_a_kept_record_put_twice_in_one_write_moves_on_one_version(
    saga: SagaStore,
):
    with saga.write() as tx:
        tx.put(Covenant(id="cov-1", name="Durenmar"))
    with saga.write() as tx:
        tx.put(Covenant(id="cov-1", name="Durenmar Vetus"))
        tx.put(Covenant(id="cov-1", name="Durenmar Nova"))

    assert saga.versions(["cov-1", "gone"]) == {"cov-1": 2}


def test_a_record_reread_is_built_again_only_once_it_changes(saga: SagaStore):
    with saga.write() as tx:
        tx.put(Covenant(id="cov-1", name="Durenmar"))
    with saga.rereading(), saga.write() as tx:
        assert saga.get(Covenant, "cov-1").record is saga.find(Covenant)[0].record
        tx.put(changed := Covenant(id="cov-1", name="Durenmar Nova"))
        assert saga.get(Covenant, "cov-1").record == changed


@pytest.mark.parametrize(
    ("method", "error"),
    [
        ("put", LinkError),
        ("put_all", LinkError),
        ("create", LinkError),
        ("delete", LinkError),
        ("set_info", InvalidRecord),
        ("keep_picture", InvalidRecord),
        ("keep_missing_picture", InvalidRecord),
        ("keep_overflow", LinkError),
        ("write_diary", InvalidRecord),
        ("keep_diary", InvalidRecord),
        ("restore_game_state", LinkError),
    ],
)
def test_a_refused_write_leaves_no_trace(
    saga: SagaStore, method: str, error: type[StoreError]
):
    with saga.write() as tx:
        tx.put(Covenant(id="cov-1", name="Durenmar"))
        tx.put(Character(id="ch-1", name="Bonisagus", covenant_id="cov-1"))
        tx.write_diary("", "Founded.")
    before = (
        saga.change_counter,
        saga.info(),
        saga.find(Covenant),
        saga.find(Character),
        saga.diary(),
        saga.kept_overflow(),
        saga.kept_pictures(),
    )

    with saga.write() as tx, pytest.raises(error):
        match method:
            case "put":
                tx.put(Character(id="ch-1", name="Bonisagus", covenant_id="nowhere"))
            case "put_all":
                new = Character(id="ch-2", name="Bonisagus")
                lost = Character(id="ch-3", name="Tremere", sigil_holder_id="nowhere")
                tx.put_all((), found_in="import")
                tx.put_all((new, lost), found_in="import")
            case "create":
                tx.create(Character(id="", name="Orphan", covenant_id="nowhere"))
            case "delete":
                tx.delete(Covenant, "cov-1")
            case "set_info":
                tx.set_info(
                    SagaInfo(name="Durenmar", date="Bad")  # pyright: ignore[reportArgumentType]
                )
            case "keep_picture":
                tx.keep_picture("portraits", b"not a picture")
            case "keep_missing_picture":
                tx.keep_missing_picture("portraits", "not-a-hash.png")
            case "keep_overflow":
                tx.keep_overflow("nowhere", "Covenants", "boons", 1)
            case "write_diary":
                tx.write_diary("", "   ")
            case "keep_diary":
                tx.keep_diary(INFO.date, "", "   ")
            case "restore_game_state":
                tx.restore_game_state(
                    INFO,
                    (Character(id="ch-1", name="Bonisagus", covenant_id="nowhere"),),
                    (),
                    (),
                    (),
                )

    after = (
        saga.change_counter,
        saga.info(),
        saga.find(Covenant),
        saga.find(Character),
        saga.diary(),
        saga.kept_overflow(),
        saga.kept_pictures(),
    )
    assert after == before
    assert not saga.path.with_name("Durenmar.pictures").exists()


def test_a_write_that_has_ended_takes_no_more_changes(saga: SagaStore):
    with saga.write() as tx:
        pass

    with pytest.raises(StoreError, match="has ended"):
        tx.put(Covenant(id="cov-1", name="Durenmar"))
    with pytest.raises(StoreError, match="has ended"):
        tx.put_all((), found_in="import")
    with pytest.raises(StoreError, match="has ended"):
        tx.keep_picture("portraits", b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
    assert saga.find(Covenant) == []
    assert not saga.path.with_name("Durenmar.pictures").exists()


def test_a_record_with_an_empty_id_is_refused(saga: SagaStore):
    with pytest.raises(InvalidRecord, match="id"), saga.write() as tx:
        tx.put(Covenant(id="", name="Durenmar"))


def test_a_value_of_the_wrong_type_is_refused_and_nothing_lands(saga: SagaStore):
    with pytest.raises(InvalidRecord, match="name"), saga.write() as tx:
        tx.put(Covenant(id="cov-1", name="Durenmar"))
        tx.put(Character(id="ch-1", name=7))  # pyright: ignore[reportArgumentType]

    assert saga.find(Covenant) == []
    assert saga.change_counter == 0


def test_a_link_to_a_missing_record_is_refused(saga: SagaStore):
    with pytest.raises(LinkError), saga.write() as tx:
        tx.put(Character(id="ch-1", name="Bonisagus", covenant_id="nowhere"))

    assert saga.find(Character) == []


def test_a_record_still_linked_to_cannot_be_removed(
    saga: SagaStore, monkeypatch: pytest.MonkeyPatch
):
    with saga.write() as tx:
        tx.put(Covenant(id="cov-1", name="Durenmar"))
        tx.put(Character(id="ch-1", name="Bonisagus", covenant_id="cov-1"))

    with pytest.raises(LinkError), saga.write() as tx:
        tx.delete(Covenant, "cov-1")

    with saga.write() as tx:
        tx.delete(Character, "ch-1")
        tx.delete(Covenant, "cov-1")
    assert saga.versions(["ch-1", "cov-1"]) == {}
    with pytest.raises(MissingRecord):
        saga.get(Covenant, "cov-1")

    # Writer-made ids never reuse a previously deleted record's id.
    with saga.write() as tx:
        first_id = tx.create(Covenant(id="", name="Ephemeral"))
        tx.write_diary("", "Founded.", about=frozenset({first_id}))
    with saga.write() as tx:
        tx.delete(Covenant, first_id)
    reused_hex = first_id.split("-", 1)[1]
    tokens = iter([reused_hex, "ffffffffffff"])
    monkeypatch.setattr(
        "armarius.store.repository.secrets.token_hex", lambda _: next(tokens)
    )
    with saga.write() as tx:
        second_id = tx.create(Covenant(id="", name="Fresh"))
    assert second_id != first_id
    assert second_id == "covenant-ffffffffffff"


def test_one_id_never_names_two_kinds(saga: SagaStore):
    with saga.write() as tx:
        tx.put(Covenant(id="x", name="Durenmar"))

    with pytest.raises(InvalidRecord, match="already names"), saga.write() as tx:
        tx.put(Character(id="x", name="Bonisagus"))


@pytest.mark.parametrize(
    "body",
    [
        '{"name": 3}',
        "[1, 2]",
        '{"id": "cov-2", "name": "Durenmar"}',
        "{broken",
        "{}",
        '{"name": "Durenmar"}, {}',
        '{"name": "Durenmar", "walls": 3}',
        "",
    ],
)
def test_a_damaged_row_is_refused_on_read(saga: SagaStore, tmp_path: Path, body: str):
    with saga.write() as tx:
        tx.put(Covenant(id="cov-1", name="Durenmar"))
    raw = sqlite3.connect(tmp_path / "Durenmar.armarius")
    with raw:
        # As a damaged file could hold it.
        raw.execute("PRAGMA ignore_check_constraints = ON")
        raw.execute("UPDATE covenant SET body = ?", (body,))
    raw.close()

    with pytest.raises(InvalidRecord, match=r"covenant 'cov-1' in the saga is damaged"):
        saga.get(Covenant, "cov-1")


@pytest.mark.parametrize(
    ("damage", "reason"),
    [
        ("DROP TABLE covenant", r"Durenmar\.armarius can't be read"),
        ("DELETE FROM saga", r"Durenmar\.armarius can't be read"),
        (
            "ALTER TABLE covenant DROP COLUMN body; ALTER TABLE covenant ADD body ANY",
            "covenant 'cov-1' in the saga is damaged",
        ),
        (
            "PRAGMA foreign_keys = OFF; UPDATE record SET kind = 'dragon' WHERE id = 'cov-1'",
            "unknown record kind 'dragon'",
        ),
        (
            "INSERT INTO diary (change_counter, year, month, day, night, actor, "
            "words, about) VALUES (2, 1220, 3, 1, 0, '', 'Bad.', '7')",
            "Diary entry .* is damaged",
        ),
        (
            "INSERT INTO diary (change_counter, year, month, day, night, actor, "
            "words, about) VALUES (2, 1220, 3, 1, 0, '', 'Bad.', '[[1]]')",
            "Diary entry .* is damaged",
        ),
    ],
)
def test_a_damaged_saga_is_refused_in_words(
    saga: SagaStore, tmp_path: Path, damage: str, reason: str
):
    with saga.write() as tx:
        tx.put(Covenant(id="cov-1", name="Durenmar"))
    saga.close()
    path = tmp_path / "Durenmar.armarius"
    raw = sqlite3.connect(path)
    raw.executescript(damage)
    raw.close()

    with SagaReader.open(path) as reader:
        with pytest.raises(StoreError, match=reason), reader.snapshot():
            reader.info()
            reader.look_up("cov-1")
            reader.find(Covenant)
            reader.diary()
        # Nor does a read outside a snapshot let SQLite's own error out.
        with pytest.raises(StoreError, match=reason):
            _ = (reader.saga_id, reader.change_counter)
            reader.look_up("cov-1")
            reader.find(Covenant)
            reader.diary()

    # Its tables aren't those of the version it says it is.
    raw = sqlite3.connect(path)
    raw.execute("PRAGMA user_version = 1")
    raw.close()
    with pytest.raises(StoreError, match=r"Durenmar\.armarius can't be read"):
        SagaStore.open(path)
    path.unlink()  # nothing still holds it


def test_the_saga_info_is_kept(saga: SagaStore, tmp_path: Path):
    with saga.write() as tx:
        tx.set_info(SagaInfo(name="Durenmar", date=LEAP_NIGHT))
    saga.close()

    with SagaStore.open(tmp_path / "Durenmar.armarius") as reopened:
        assert reopened.info() == SagaInfo(name="Durenmar", date=LEAP_NIGHT)
        assert reopened.change_counter == 1


def test_unplaced_supplement_data_is_kept_by_book_until_its_record_goes(
    saga: SagaStore,
):
    with saga.write() as tx:
        tx.put(Character(id="ch-1", name="Bonisagus"))
        tx.keep_overflow("ch-1", "Houses of Hermes: True Lineages", "mysteries", [1, 2])
        tx.keep_overflow(None, "Covenants", "boons.extra", {"name": "Aegis"})
        tx.keep_overflow("ch-1", "Houses of Hermes: True Lineages", "mysteries", [3])

    assert saga.overflow("ch-1") == [
        Overflow("ch-1", "Houses of Hermes: True Lineages", "mysteries", [3])
    ]
    assert saga.overflow(None) == [
        Overflow(None, "Covenants", "boons.extra", {"name": "Aegis"})
    ]
    with saga.write() as tx:
        tx.delete(Character, "ch-1")
    assert saga.overflow("ch-1") == []


@pytest.mark.parametrize(
    ("book", "path", "value"),
    [
        ("Covenants", "boons", float("nan")),
        ("", "boons", 1),
        ("Covenants", "", 1),
        ("Covenants", "boons", object()),
    ],
)
def test_overflow_a_saga_cannot_keep_is_refused(
    saga: SagaStore, book: str, path: str, value: object
):
    with pytest.raises(InvalidRecord), saga.write() as tx:
        tx.keep_overflow(None, book, path, value)


def test_a_reader_sees_the_last_commit_while_the_writer_works(
    saga: SagaStore, tmp_path: Path
):
    with saga.write() as tx:
        tx.put(Covenant(id="cov-1", name="Durenmar"))

    with SagaReader.open(tmp_path / "Durenmar.armarius") as reader:
        with saga.write() as tx:
            tx.put(Covenant(id="cov-1", name="Durenmar Vetus"))
            assert reader.get(Covenant, "cov-1").record.name == "Durenmar"
        assert reader.get(Covenant, "cov-1") == Stored(
            Covenant(id="cov-1", name="Durenmar Vetus"), 2
        )


def test_a_snapshot_reads_one_commit_whatever_the_writer_commits(
    saga: SagaStore, tmp_path: Path
):
    with saga.write() as tx:
        tx.put(Covenant(id="cov-1", name="Durenmar"))

    with SagaReader.open(tmp_path / "Durenmar.armarius") as reader:
        with reader.snapshot():
            assert reader.change_counter == 1
            with saga.write() as tx:
                tx.put(Covenant(id="cov-2", name="Crintera"))
            assert len(reader.find(Covenant)) == 1
        assert len(reader.find(Covenant)) == 2


def test_a_diary_entry_needs_words_and_a_change_to_record(saga: SagaStore):
    with pytest.raises(StoreError, match="Nothing has changed"), saga.write() as tx:
        tx.write_diary("", "Nothing happened.")
    with pytest.raises(InvalidRecord, match="needs words"), saga.write() as tx:
        tx.put(Covenant(id="cov-1", name="Durenmar"))
        tx.write_diary("", "  ")

    assert (saga.change_counter, saga.diary()) == (0, [])


def test_a_read_only_saga_refuses_writes_with_store_error(
    saga: SagaStore, tmp_path: Path
):
    saga.close()
    path = tmp_path / "Durenmar.armarius"
    path.chmod(0o444)
    try:
        with (
            SagaStore.open(path) as readonly,
            pytest.raises(StoreError, match=r"Durenmar\.armarius"),
            readonly.write() as tx,
        ):
            tx.put(Covenant(id="cov-1", name="Durenmar"))
    finally:
        path.chmod(0o666)


def test_a_record_removed_and_made_again_never_reads_at_an_old_version(
    saga: SagaStore,
):
    with saga.write() as tx:
        tx.put(Covenant(id="cov-1", name="Durenmar"))
    with saga.write() as tx:
        tx.delete(Covenant, "cov-1")
    with saga.write() as tx:
        tx.put(Covenant(id="cov-1", name="Durenmar Nova"))

    assert saga.versions(["cov-1"]) == {"cov-1": 3}


def test_a_saga_has_one_writer_at_a_time(saga: SagaStore):
    with pytest.raises(StoreError, match="already open for writing"):
        SagaStore.open(saga.path)
    saga.close()

    SagaStore.open(saga.path).close()


def test_closing_a_saga_twice_never_frees_another_writers_claim(saga: SagaStore):
    saga.close()
    second = SagaStore.open(saga.path)
    saga.close()

    with pytest.raises(StoreError, match="already open for writing"):
        SagaStore.open(saga.path)
    second.close()


def test_a_close_that_fails_keeps_the_saga_claimed(saga: SagaStore):
    failed: list[BaseException] = []

    def close_elsewhere() -> None:
        try:
            saga.close()
        except sqlite3.ProgrammingError as error:
            failed.append(error)

    elsewhere = threading.Thread(target=close_elsewhere)
    elsewhere.start()
    elsewhere.join(10)

    assert len(failed) == 1
    with pytest.raises(StoreError, match="already open for writing"):
        SagaStore.open(saga.path)
    assert saga.change_counter == 0


def test_a_saga_opened_by_a_relative_path_frees_only_its_own_claim(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    name = Path("Durenmar.armarius")
    for folder in ("a", "b"):
        (tmp_path / folder).mkdir()
    monkeypatch.chdir(tmp_path / "a")
    first = SagaStore.create(name, INFO)
    monkeypatch.chdir(tmp_path / "b")
    second = SagaStore.create(name, INFO)

    first.close()

    with pytest.raises(StoreError, match="already open for writing"):
        SagaStore.open(tmp_path / "b" / name)
    second.close()
    SagaStore.open(tmp_path / "a" / name).close()


#: Another Armarius: it opens the saga it is given for writing, says so, and
#: once told to, crashes, with nothing of its own run to let the saga go.
ANOTHER_ARMARIUS = """
import os, sys
from pathlib import Path
from armarius.store import SagaStore
saga = SagaStore.open(Path(sys.argv[1]))
print("open", flush=True)
sys.stdin.readline()
os._exit(1)
"""


def test_a_saga_open_in_another_process_is_refused_until_that_process_ends(
    saga: SagaStore,
):
    saga.close()
    with subprocess.Popen(
        [sys.executable, "-c", ANOTHER_ARMARIUS, str(saga.path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as other:
        assert other.stdout is not None
        assert other.stdout.readline() == "open\n"
        for _ in range(2):  # a refusal must not take or free the lock
            with pytest.raises(StoreError, match="already open for writing"):
                SagaStore.open(saga.path)
        with SagaReader.open(saga.path) as reader:
            assert reader.change_counter == 0
        other.communicate("crash\n", timeout=30)
    assert other.returncode == 1

    assert saga.path.with_name("Durenmar.armarius.lock").exists()
    SagaStore.open(saga.path).close()


def test_a_saga_that_cant_be_locked_isnt_opened(saga: SagaStore):
    saga.close()
    lock = saga.path.with_name("Durenmar.armarius.lock")
    lock.unlink()
    lock.mkdir()

    with pytest.raises(UnreadableSaga, match=r"Durenmar\.armarius can't be locked"):
        SagaStore.open(saga.path)

    lock.rmdir()
    SagaStore.open(saga.path).close()


def test_a_file_that_isnt_a_saga_to_open_or_is_in_a_new_ones_place_gets_no_lock(
    tmp_path: Path,
):
    for folder in (tmp_path, tmp_path / "gone"):
        with pytest.raises(NotASaga, match="no saga"):
            SagaStore.open(folder / "Durenmar.armarius")
    notes = tmp_path / "Notes.armarius"
    notes.write_text("Not a saga.")
    with pytest.raises(NotASaga, match="isn't an Armarius saga"):
        SagaStore.open(notes)
    with pytest.raises(FileExistsError):
        SagaStore.create(notes, INFO)

    assert list(tmp_path.iterdir()) == [notes]


def _sample_record_for_kind(
    kind: store_kinds.Kind[Record],
    record_id: str,
    *,
    storyguide_id: str = "",
    owner: str = "",
) -> Record:
    if kind.record is Covenant:
        return Covenant(id=record_id, name="Durenmar", storyguide_id=storyguide_id)
    if kind.record is Character:
        return Character(
            id=record_id, name="Tytalus", storyguide_id=storyguide_id, owner=owner
        )
    if kind.record is CalendarEntry:
        return CalendarEntry(
            id=record_id,
            name="Midsummer",
            recurrence=Recurrence(recurs="yearly", month=6, day=24),
            day_kind="neither",
            storyguide_id=storyguide_id,
        )
    if kind.record is Place:
        return Place(id=record_id, name="Tower", storyguide_id=storyguide_id)
    raise AssertionError(f"Add a sample record for kind {kind.name!r}")


def _assert_mint_skips_id(
    saga: SagaStore,
    monkeypatch: pytest.MonkeyPatch,
    record: Record,
    taken_hex: str,
    fresh_hex: str,
) -> None:
    seats = saga.seats()
    with saga.write() as tx:
        tx.put(record)
    tokens = iter((taken_hex, fresh_hex))
    monkeypatch.setattr(secrets, "token_hex", lambda _n=12, it=tokens: next(it))
    minted = seats.create_player(f"Minted-{record.id}", "player")
    monkeypatch.undo()
    assert minted.id == f"player-{fresh_hex}"
    seats.remove_player(minted.id)


def test_seat_repository_checks_every_registered_kind_in_kinds(
    saga: SagaStore, monkeypatch: pytest.MonkeyPatch
):
    """Every registered record kind in `KINDS` that carries `storyguide_id` or
    `owner` blocks storyguide demotion, Player removal, and id reuse while
    leaving saved Players untouched on refusal."""
    seats = saga.seats()
    assert store_kinds.KINDS

    for index, kind in enumerate(k for k in store_kinds.KINDS if k.name != PLAN):
        field_names = {f.name for f in fields(kind.record)}

        if "storyguide_id" in field_names:
            sg = seats.create_player(f"SG-{kind.name}", "storyguide")
            rec_id = f"{kind.name}-sg-{index}"
            with saga.write() as tx:
                tx.put(_sample_record_for_kind(kind, rec_id, storyguide_id=sg.id))

            with pytest.raises(LinkError, match="assigned"):
                seats.set_role(sg.id, "player")
            assert {p.id: p.role for p in seats.load().players}[sg.id] == "storyguide"
            with pytest.raises(LinkError, match="name them"):
                seats.remove_player(sg.id)
            assert sg.id in {p.id for p in seats.load().players}

            taken_hex, fresh_hex = f"{index + 1:024x}", f"{index + 101:024x}"
            ghost_rec = _sample_record_for_kind(
                kind,
                f"{kind.name}-ghost-sg-{index}",
                storyguide_id=f"player-{taken_hex}",
            )
            _assert_mint_skips_id(saga, monkeypatch, ghost_rec, taken_hex, fresh_hex)

            with saga.write() as tx:
                tx.put(_sample_record_for_kind(kind, rec_id))
                tx.put(_sample_record_for_kind(kind, ghost_rec.id))
            seats.set_role(sg.id, "player")
            seats.remove_player(sg.id)

        if "owner" in field_names:
            owner = seats.create_player(f"Owner-{kind.name}", "player")
            owned_id = f"{kind.name}-owned-{index}"
            with saga.write() as tx:
                tx.put(_sample_record_for_kind(kind, owned_id, owner=owner.id))
            with pytest.raises(LinkError, match="name them"):
                seats.remove_player(owner.id)
            assert owner.id in {p.id for p in seats.load().players}

            owner_hex, fresh_owner_hex = f"{index + 201:024x}", f"{index + 301:024x}"
            ghost_owned = _sample_record_for_kind(
                kind, f"{kind.name}-ghost-owner-{index}", owner=f"player-{owner_hex}"
            )
            _assert_mint_skips_id(
                saga, monkeypatch, ghost_owned, owner_hex, fresh_owner_hex
            )

            with saga.write() as tx:
                tx.put(_sample_record_for_kind(kind, owned_id, owner=TROUPE))
            seats.remove_player(owner.id)


def test_seat_repository_checks_dynamically_registered_kind(
    saga: SagaStore, monkeypatch: pytest.MonkeyPatch
):
    """Registering a new `Kind` in `KINDS` with `storyguide_id` as a column
    and `owner` in JSON `body` protects it in `SeatRepository`, `owner_of`
    and `player_reference_problem` without altering saved Players on refusal."""

    @dataclass(frozen=True, slots=True, kw_only=True)
    class Familiar(Record):
        id: str
        name: str
        known: bool = False
        storyguide_id: str = ""
        owner: str = ""

    familiar_kind: store_kinds.Kind[Record] = store_kinds.Kind(
        "familiar", Familiar, ("storyguide_id",)
    )
    monkeypatch.setattr(store_kinds, "KINDS", (*store_kinds.KINDS, familiar_kind))

    raw = sqlite3.connect(saga.path)
    raw.execute(
        "CREATE TABLE familiar ("
        "id TEXT PRIMARY KEY, "
        "storyguide_id TEXT NOT NULL, "
        "body TEXT NOT NULL CHECK (json_valid(body))"
        ") STRICT"
    )
    seats = saga.seats()
    sg = seats.create_player("SG", "storyguide")
    owner = seats.create_player("Owner", "player")
    ghost_sg = "player-" + ("aa" * 12)
    ghost_owner = "player-" + ("bb" * 12)
    raw.execute(
        "INSERT INTO familiar (id, storyguide_id, body) VALUES (?, ?, ?)",
        ("fam-1", sg.id, json.dumps({"name": "Owl", "owner": owner.id})),
    )
    raw.execute(
        "INSERT INTO familiar (id, storyguide_id, body) VALUES (?, ?, ?)",
        ("fam-2", ghost_sg, json.dumps({"name": "Cat", "owner": ghost_owner})),
    )
    raw.commit()
    raw.close()

    with pytest.raises(LinkError, match="assigned"):
        seats.set_role(sg.id, "player")
    assert {p.id: p.role for p in seats.load().players}[sg.id] == "storyguide"
    with pytest.raises(LinkError, match="name them"):
        seats.remove_player(sg.id)
    with pytest.raises(LinkError, match="name them"):
        seats.remove_player(owner.id)
    assert {sg.id, owner.id} <= {p.id for p in seats.load().players}

    tokens = iter(("aa" * 12, "bb" * 12, "cc" * 12))
    monkeypatch.setattr(secrets, "token_hex", lambda _n=12: next(tokens))
    minted = seats.create_player("Fresh", "player")
    assert minted.id == "player-" + ("cc" * 12)
    monkeypatch.undo()

    assert owner_of(Familiar(id="fam-1", name="Owl", owner=owner.id)) == owner.id
    assert owner_of(Covenant(id="cov-1", name="Durenmar")) == ""
    assert (
        player_reference_problem(
            Familiar(id="fam-1", name="Owl", owner="gone-player"),
            frozenset({"gone-player"}),
            {},
        )
        == "That Player has been removed."
    )
    for sentinel in (HOST, TROUPE, ""):
        assert owner_of(Familiar(id="fam-1", name="Owl", owner=sentinel)) == ""
        assert (
            player_reference_problem(
                Familiar(id="fam-1", name="Owl", owner=sentinel),
                frozenset({"gone-player"}),
                {},
            )
            is None
        )


def test_saga_reads_exposes_players_without_credentials_and_seat_auth_reader_reads_secrets(
    saga: SagaStore, tmp_path: Path
):
    """SagaReads / SagaReader exposes only non-credential player roster
    entries (`SagaPlayer`) and retired ids, while `SeatAuthReader` reads
    passcode hashes, devices, Invites and requests."""
    pin = "ab" * 32
    salt, digest = "11" * 16, "22" * 32
    inv_hash, cred_hash = "33" * 32, "44" * 32
    seats = saga.seats()
    ana = seats.create_player("Ana", "player", salt, digest)
    gone = seats.create_player("Gone", "player")
    seats.remove_player(gone.id)
    seats.save_invite(
        SavedInvite(
            code_hash=inv_hash, player_id=ana.id, host_pin=pin, expires_at=9999999.0
        ),
        now=100.0,
    )
    seats.redeem_invite(
        inv_hash,
        SavedJoinRequest(
            id="dev-1",
            player_id=ana.id,
            credential_hash=cred_hash,
            name="Laptop",
            words=("oak", "ash", "thorn"),
            host_pin=pin,
            state="waiting",
            expires_at=9999999.0,
        ),
        now=100.0,
    )
    seats.approve_device("dev-1", host_pin=pin, now=100.0)

    with SagaReader.open(saga.path) as reader:
        assert reader.players() == (SagaPlayer(id=ana.id, name="Ana", role="player"),)
        assert reader.retired_players() == frozenset({gone.id})
        assert not hasattr(reader, "saved_players")
        assert not hasattr(reader, "saved_seats")
        assert not hasattr(reader, "seats")
        (listed,) = reader.players()
        assert not hasattr(listed, "passcode_salt")
        assert not hasattr(listed, "passcode_digest")

    with SeatAuthReader.open(saga.path) as auth, auth.snapshot():
        (saved_ana,) = auth.saved_players()
        assert saved_ana.passcode_salt == salt
        assert saved_ana.passcode_digest == digest
        state = auth.saved_seats()
        assert state.players == (saved_ana,)
        assert len(state.devices) == 1
        assert state.devices[0].credential_hash == cred_hash
        assert not hasattr(auth, "retired_players")

    with pytest.raises(NotASaga):
        SeatAuthReader.open(tmp_path / "missing.armarius")


def test_a_change_costs_the_same_however_long_the_diary_is(saga: SagaStore):
    def cost(record_id: str) -> int:
        """The steps SQLite takes to make one change and ask what it changed."""
        steps = 0

        def count() -> int:
            nonlocal steps
            steps += 1
            return 0

        # SQLite counts steps only through the connection that takes them.
        connection = saga._connection  # pyright: ignore[reportPrivateUsage]
        connection.set_progress_handler(count, 1)
        with saga.write() as tx:
            made = tx.create(Covenant(id="", name="Fengheld"))
            tx.put(Covenant(id=record_id, name="Durenmar"))
            tx.put_all((Covenant(id=f"{record_id}-b", name="Irencillia"),), found_in="")
            tx.write_diary("", "Kept.", {made, record_id})
        now = saga.change_counter
        saga.changes_since(now - 1)
        assert saga.has_diary_at(now, INFO.date)
        assert not saga.other_storyguide_changed_since(now - 1, "")
        connection.set_progress_handler(None, 1)
        return steps

    cost("cov-0")
    short = cost("cov-1")
    with saga.write() as tx:
        for at in range(500):
            tx.keep_diary(INFO.date, "", f"Entry {at}.", [f"gone-{at}"])

    assert cost("cov-2") < 1.2 * short


@pytest.mark.parametrize("abbeys_first", [True, False])
def test_a_season_undone_brings_back_records_linked_both_ways(
    saga: SagaStore, monkeypatch: pytest.MonkeyPatch, abbeys_first: bool
):
    """Two kinds may link to each other, whichever is registered first."""

    @dataclass(frozen=True, slots=True, kw_only=True)
    class Abbey(Record):
        id: str
        known: bool = False
        abbot_id: str | None = None

    @dataclass(frozen=True, slots=True, kw_only=True)
    class Monk(Record):
        id: str
        known: bool = False
        abbey_id: str | None = None

    abbeys: store_kinds.Kind[Record] = store_kinds.Kind("abbey", Abbey, ("abbot_id",))
    monks: store_kinds.Kind[Record] = store_kinds.Kind("monk", Monk, ("abbey_id",))
    both = (abbeys, monks) if abbeys_first else (monks, abbeys)
    for kind in both:
        monkeypatch.setitem(store_kinds.BY_NAME, kind.name, kind)
        monkeypatch.setitem(store_kinds.BY_RECORD, kind.record, kind)
    raw = sqlite3.connect(saga.path)
    for table, link, linked in (
        ("abbey", "abbot_id", "monk"),
        ("monk", "abbey_id", "abbey"),
    ):
        raw.execute(
            f"CREATE TABLE {table} (id TEXT PRIMARY KEY REFERENCES record (id) "
            f"ON DELETE CASCADE, {link} TEXT REFERENCES {linked} (id), "
            "body TEXT NOT NULL) STRICT"
        )
    raw.close()
    records: dict[str, Record] = {
        "abbey": Abbey(id="ab-1", abbot_id="mo-1"),
        "monk": Monk(id="mo-1", abbey_id="ab-1"),
    }
    held = [records[kind.name] for kind in both]
    with saga.write() as tx:
        tx.put_all(held, found_in="import")

    with saga.write() as tx:
        assert tx.restore_game_state(INFO, held, (), (), ()) == {"ab-1", "mo-1"}
    for record in held:
        assert saga.get(type(record), record.id) == Stored(record, 2)

    lost = Monk(id="mo-1", abbey_id="nowhere")
    with (
        saga.write() as tx,
        pytest.raises(LinkError, match="monk 'mo-1' .* season snapshot"),
    ):
        tx.restore_game_state(INFO, (records["abbey"], lost), (), (), ())
    assert saga.get(Monk, "mo-1") == Stored(records["monk"], 2)


def test_a_column_of_the_wrong_type_is_refused_even_if_the_body_repeats_it(
    saga: SagaStore,
):
    with saga.write() as tx:
        tx.keep_diary(INFO.date, "", "Durenmar was founded.")
    raw = sqlite3.connect(saga.path, autocommit=True)
    # A day February lacks, which each column by itself may hold.
    for table in ("saga", "diary"):
        raw.execute(f"UPDATE {table} SET month = 2, day = 30")
    for read in (saga.info, saga.diary):
        with pytest.raises(InvalidRecord, match="damaged"):
            read()
    raw.execute("UPDATE saga SET month = 3, day = 1")
    raw.execute(
        "UPDATE saga SET body = json_set(body, '$.date', json_object("
        "'year', 1221, 'month', 3, 'day', 1, 'night', json('false')))"
    )
    with pytest.raises(InvalidRecord, match="doesn't fit its row"):
        saga.info()
    raw.execute("UPDATE saga SET body = json_remove(body, '$.date')")
    assert saga.info() == INFO
    for column, whole, damaged in (("night", "0", "0.0"), ("year", "1220", "1220.0")):
        raw.execute(f"ALTER TABLE saga DROP COLUMN {column}")
        raw.execute(f"ALTER TABLE saga ADD COLUMN {column} ANY")
        raw.execute(f"UPDATE saga SET {column} = {damaged}")
        with pytest.raises(InvalidRecord, match="damaged"):
            saga.info()
        raw.execute(f"UPDATE saga SET {column} = {whole}")
        assert saga.info() == INFO
    raw.close()
