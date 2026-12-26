"""The saga store's Repository seam: records go in and come back through
`SagaStore`, whatever tables hold them."""

from __future__ import annotations

import sqlite3
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from armarius.records import Character, Covenant, SagaInfo
from armarius.store import (
    InvalidRecord,
    LinkError,
    MissingRecord,
    NotASaga,
    Overflow,
    SagaReader,
    SagaStore,
    Stored,
    StoreError,
    UnreadableSaga,
)

INFO = SagaInfo(name="Durenmar", year=1220, season="Spring")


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
                    SagaInfo(name="Durenmar", year=1220, season="Bad")  # pyright: ignore[reportArgumentType]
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
                tx.keep_diary(1220, "Spring", "", "   ")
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
    ['{"name": 3}', "[1, 2]", '{"id": "cov-2", "name": "Durenmar"}', "{broken"],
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
            "INSERT INTO diary (change_counter, year, season, actor, words, about) "
            "VALUES (2, 1220, 'Spring', '', 'Bad.', '7')",
            "Diary entry .* is damaged",
        ),
        (
            "INSERT INTO diary (change_counter, year, season, actor, words, about) "
            "VALUES (2, 1220, 'Spring', '', 'Bad.', '[[1]]')",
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
        tx.set_info(SagaInfo(name="Durenmar", year=1220, season="Summer"))
    saga.close()

    with SagaStore.open(tmp_path / "Durenmar.armarius") as reopened:
        assert reopened.info() == SagaInfo(name="Durenmar", year=1220, season="Summer")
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
