"""Deleting a saga from the save folder: all of it goes to the Recycle Bin,
from where it can be put back whole, or it is refused."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from collections.abc import Callable
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import INFO, new_saga, writer_on

from armarius.calendarium import season_of
from armarius.commands import AdvanceSeason, Applied, Desk, SetPortrait, WholeSaga
from armarius.commands import RecordsRead as Read
from armarius.records import Character
from armarius.saga_list import ListedSaga, delete_saga, listed_sagas, make_saga
from armarius.store import SagaReader, removal
from armarius.store.writer import claim, release

PNG = b"\x89PNG\r\n\x1a\n" + bytes(16)


@pytest.fixture
def saves(tmp_path: Path) -> Path:
    """A save folder with one saga that has a portrait and a season to undo."""
    folder = tmp_path / "sagas"
    folder.mkdir()
    path = new_saga(folder, Character(id="leandro", name="Leandro"))
    with writer_on(path) as writer:
        for asked in (
            SetPortrait(
                actor=Desk(),
                read=Read({"leandro": 1}),
                character_id="leandro",
                picture=PNG,
            ),
            AdvanceSeason(actor=Desk(), read=WholeSaga(2)),
        ):
            assert isinstance(writer.submit(asked).result(10), Applied)
    return folder


def into(folder: Path, *, but: str = "") -> Callable[[Path], bool]:
    """A Recycle Bin at `folder` that won't take the file named `but`."""
    folder.mkdir(exist_ok=True)

    def trash(path: Path) -> bool:
        if path.name == but:
            return False
        shutil.move(path, folder / path.name)
        return True

    return trash


def listed(path: Path) -> ListedSaga:
    """The saga at `path` as the Saga list has it now."""
    [found] = [each for each in listed_sagas(path.parent) if each.path == path]
    return found


def there(folder: Path) -> set[str]:
    """What is in `folder`, without the lock and SQLite's working files."""
    return {
        each.name
        for each in folder.iterdir()
        if not each.name.endswith((".lock", "-shm"))
        and (each.is_dir() or each.stat().st_size)
    }


WHOLE = {"Durenmar.armarius", "Durenmar.pictures", "Durenmar.season-undo.json"}


def test_a_deleted_saga_can_be_put_back_whole_and_its_name_used_again(
    saves: Path, tmp_path: Path
):
    path, bin_ = saves / "Durenmar.armarius", tmp_path / "bin"
    # Saved by an app that was killed: the last change is only in the `-wal`.
    with writer_on(path) as writer:
        old = path.read_bytes()
        advance = AdvanceSeason(actor=Desk(), read=WholeSaga(3))
        assert isinstance(writer.submit(advance).result(10), Applied)
        saved = [path, path.with_name(path.name + "-wal")]
        copies = {each: each.read_bytes() for each in saved}
        assert copies[path] == old
    for each, held in copies.items():
        each.write_bytes(held)

    assert delete_saga(listed(path), into(bin_)) is None

    assert there(saves) == set()
    assert there(bin_) == WHOLE
    assert listed_sagas(saves) == []
    assert make_saga(saves, INFO) == path
    with SagaReader.open(bin_ / path.name) as reader:
        assert str(season_of(reader.info().date)) == "Autumn 1220"
        assert reader.get(Character, "leandro").record.portrait


@pytest.mark.parametrize("use", ["writing", "reading", "reading again"])
def test_a_saga_open_or_hosted_anywhere_is_not_deleted(
    saves: Path, tmp_path: Path, use: str
):
    path = saves / "Durenmar.armarius"
    before = there(saves)
    trash = into(tmp_path / "bin")
    if use == "reading again":
        # A delete that failed has already folded the saga into one file.
        assert delete_saga(
            listed(path), into(tmp_path / "bin", but="Durenmar.pictures")
        )
    if use == "writing":
        with writer_on(path):
            refused = delete_saga(listed(path), trash)
    else:
        with SagaReader.open(path) as reader, reader.snapshot():
            reader.info()
            refused = delete_saga(listed(path), trash)
    assert refused is not None
    assert refused.words == (
        "The saga is open in another window or program. Close it there, then delete it."
    )
    assert (there(saves), there(tmp_path / "bin")) == (before, set())


@pytest.mark.parametrize("stuck", sorted(WHOLE))
def test_what_the_recycle_bin_wont_take_stays_and_delete_can_finish_later(
    saves: Path, tmp_path: Path, stuck: str
):
    path, bin_ = saves / "Durenmar.armarius", tmp_path / "bin"
    refused = delete_saga(listed(path), into(bin_, but=stuck))
    assert refused is not None
    assert stuck in refused.words
    assert there(saves) | there(bin_) == WHOLE
    assert there(saves) & there(bin_) == set()
    assert ("nothing was deleted" in refused.words) == (there(bin_) == set())
    # It is still listed and still opens, whatever went first.
    again = listed(path)
    assert again.counts == (0, 1)

    assert delete_saga(again, into(bin_)) is None
    assert (there(saves), there(bin_)) == (set(), WHOLE)
    # Neither a file that is gone nor another saga in its place is deleted.
    gone = delete_saga(again, into(bin_))
    new_saga(saves)
    assert gone == delete_saga(again, into(bin_))
    assert gone is not None
    assert gone.words == "The saga's file is no longer in the save folder."
    assert there(saves) == {path.name}
    # Nor is one in a file given the same number.
    before = listed(path)
    other = new_saga(tmp_path)
    path.write_bytes(other.read_bytes())
    assert listed(path).file.number == before.file.number
    assert delete_saga(before, into(bin_)) == gone
    assert path.read_bytes() == other.read_bytes()


def test_a_saga_from_before_sagas_had_ids_is_deleted(saves: Path, tmp_path: Path):
    path, bin_ = saves / "Durenmar.armarius", tmp_path / "bin"
    with closing(sqlite3.connect(path, autocommit=True)) as raw:
        raw.execute("ALTER TABLE saga DROP COLUMN saga_id")
        raw.execute("PRAGMA user_version = 1")
    older = listed(path)
    assert delete_saga(older, into(bin_, but=path.name))
    assert delete_saga(older, into(bin_)) is None
    assert there(bin_) == WHOLE


def test_a_saga_open_but_idle_is_moved_whole_or_not_at_all(saves: Path, tmp_path: Path):
    path = saves / "Durenmar.armarius"
    with SagaReader.open(path):
        refused = delete_saga(listed(path), into(tmp_path / "bin"))
    # Windows moves no open file; other systems do, and lose nothing by it.
    assert (refused is not None) == (sys.platform == "win32")
    assert there(saves) == (WHOLE if refused else set())
    assert there(tmp_path / "bin") == (set() if refused else WHOLE)


def test_a_file_that_cant_be_read_is_deleted_with_what_is_beside_it(tmp_path: Path):
    path, bin_ = tmp_path / "Damaged.armarius", tmp_path / "bin"
    log = tmp_path / "Damaged.armarius-wal"
    path.write_text("Not a saga." * 200)
    log.write_text("What was last saved.")
    # The saga is listed until everything beside it is gone.
    assert delete_saga(listed(path), into(bin_, but=log.name))
    assert there(bin_) == set()
    assert delete_saga(listed(path), into(bin_)) is None
    assert there(bin_) == {path.name, log.name}


def test_a_saga_this_armarius_cant_fold_into_one_file_is_left_as_it_is(
    saves: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    path, bin_ = saves / "Durenmar.armarius", tmp_path / "bin"
    log = path.with_name(path.name + "-wal")
    journal = path.with_name(path.name + "-journal")
    for locked in (path, log, journal):
        locked.touch()
        if locked == log:
            # On Linux, SQLite makes an empty one writable again.
            log.write_text("Not SQLite's.")
        locked.chmod(0o444)
        try:
            refused = delete_saga(listed(path), into(bin_))
        finally:
            locked.chmod(0o666)
            # And reading a read-only saga leaves these read-only too.
            for each in (log, path.with_name(path.name + "-shm")):
                each.unlink(missing_ok=True)
        assert refused is not None
        assert f"{locked.name} is read-only" in refused.words
    # One that can't be read to tell is no damaged file.
    before = listed(path)
    log.unlink(missing_ok=True)
    journal.unlink()
    log.mkdir()
    unread = listed(path)
    for each in (before, unread):
        refused = delete_saga(each, into(bin_))
        assert refused is not None
        assert "can't be read" in refused.words
    log.rmdir()
    # Listed while it couldn't be read, it is still the same saga.
    refused = delete_saga(unread, into(bin_, but="Durenmar.pictures"))
    assert refused is not None
    assert "nothing was deleted" in refused.words
    assert there(bin_) == set()

    # Saved by a newer Armarius that was killed: so says only the `-wal`.
    with closing(sqlite3.connect(path, autocommit=True)) as raw:
        raw.execute("PRAGMA journal_mode = WAL")
        raw.execute("PRAGMA user_version = 9999")
        newer = {each.name: each.read_bytes() for each in (path, log)}
    for name, held in newer.items():
        (saves / name).write_bytes(held)
    # If the Recycle Bin won't take the saga's file, its last changes stay too.
    assert delete_saga(listed(path), into(bin_, but=path.name))
    assert {name: (saves / name).read_bytes() for name in newer} == newer
    assert there(saves) == set(newer)
    # If they can't be put back either, their copy is kept for the next list.
    with monkeypatch.context() as patch:
        patch.setattr(removal, "publish", _refuse)
        assert delete_saga(listed(path), into(bin_, but=path.name))
    [kept] = saves.glob(".deleting-*/*-wal")
    assert kept.read_bytes() == newer[log.name]
    again = listed(path)
    assert again.put_back
    assert delete_saga(again, into(bin_)) is None
    assert there(saves) == set()
    assert {name: (bin_ / name).read_bytes() for name in newer} == newer


def _refuse(*_: object) -> Path:
    raise PermissionError


@pytest.mark.parametrize("version", [None, 9999])
def test_a_saga_left_half_saved_is_put_right_and_deleted(
    saves: Path, tmp_path: Path, version: int | None
):
    path, bin_ = saves / "Durenmar.armarius", tmp_path / "bin"
    journal = path.with_name(path.name + "-journal")
    with closing(sqlite3.connect(path, autocommit=True)) as raw:
        raw.execute("PRAGMA journal_mode = DELETE")
        if version:
            raw.execute(f"PRAGMA user_version = {version}")
        saved = path.read_bytes()
        raw.execute("PRAGMA cache_size = 1")
        raw.execute("BEGIN")
        raw.execute("CREATE TABLE half (body)")
        for _ in range(100):
            raw.execute("INSERT INTO half VALUES (zeroblob(3000))")
        killed = {each: each.read_bytes() for each in (path, journal)}
        raw.execute("ROLLBACK")
    assert killed[path] != saved
    for each, held in killed.items():
        each.write_bytes(held)

    # What it is can't be read until it is put right, and is asked again then.
    found = listed(path)
    another = replace(found, file=replace(found.file, saga="another"))
    refused = delete_saga(another, into(bin_))
    assert refused is not None
    assert refused.words == "The saga's file is no longer in the save folder."
    assert there(bin_) == set()
    assert delete_saga(found, into(bin_)) is None
    assert (there(saves), there(bin_)) == (set(), WHOLE)
    assert (bin_ / path.name).read_bytes() == saved


#: Deletes the saga at argv[1] in an app that is killed when it reaches its
#: file, with what went before it in argv[2].
KILLED = """
import os, shutil, sys
from pathlib import Path
from armarius.saga_list import delete_saga, listed_sagas
path, bin_ = Path(sys.argv[1]), Path(sys.argv[2])
def trash(each):
    if each == path:
        os._exit(9)
    shutil.move(each, bin_ / each.name)
    return True
[saga] = listed_sagas(path.parent)
delete_saga(saga, trash)
"""


@pytest.fixture
def unfinished(saves: Path, tmp_path: Path) -> dict[Path, bytes]:
    """A newer Armarius's saga whose delete was cut short: its file and the
    `-wal` with its last changes, as they were. The `-wal` is gone."""
    path, bin_ = saves / "Durenmar.armarius", tmp_path / "bin"
    log = path.with_name(path.name + "-wal")
    with closing(sqlite3.connect(path, autocommit=True)) as raw:
        raw.execute("PRAGMA journal_mode = WAL")
        raw.execute("PRAGMA user_version = 9999")
        newer = {each: each.read_bytes() for each in (path, log)}
    for each, held in newer.items():
        each.write_bytes(held)
    bin_.mkdir()
    killed = subprocess.run([sys.executable, "-c", KILLED, path, bin_], check=False)
    assert killed.returncode == 9
    assert (bin_ / log.name).read_bytes() == newer[log]
    assert not log.exists()
    return newer


@pytest.mark.parametrize("since", ["", "read", "put back, unsaid"])
def test_a_delete_cut_short_is_put_back_when_the_list_next_appears(
    saves: Path, tmp_path: Path, unfinished: dict[Path, bytes], since: str
):
    path, log = unfinished
    # Another folder of that name, which nobody could read, is no hindrance.
    spoilt = saves / ".deleting-spoilt"
    spoilt.mkdir()
    (spoilt / "sums.json").write_text("[" * 200_000, encoding="utf-8")
    if since == "put back, unsaid":
        # Armarius was killed again, as it put the copy back.
        [copy] = saves.glob(".deleting-*/*-wal")
        copy.rename(log)
    elif since:
        # Reading the saga meanwhile leaves an empty `-wal`.
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as raw:
            raw.execute("SELECT * FROM saga").fetchall()
        assert log.read_bytes() == b""

    [found] = listed_sagas(saves)
    assert found.put_back
    assert {each: each.read_bytes() for each in unfinished} == unfinished
    assert list(saves.glob(".deleting-*")) == [spoilt]
    shutil.rmtree(spoilt)
    # Said once, and it can be deleted again.
    again = listed(path)
    assert not again.put_back
    assert delete_saga(again, into(tmp_path / "bin")) is None
    assert there(saves) == set()


def test_a_delete_cut_short_waits_for_whoever_reads_the_saga(
    saves: Path, unfinished: dict[Path, bytes]
):
    path, log = unfinished
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)):
        meanwhile = listed(path).put_back
    after = listed(path).put_back
    # Only Windows tells of one who reads.
    assert (meanwhile, after) == (
        (False, True) if sys.platform == "win32" else (True, False)
    )
    assert log.read_bytes() == unfinished[log]


@pytest.mark.parametrize("last_is", ["whole", "spoilt", "not known"])
def test_only_the_last_delete_cut_short_is_put_back(
    saves: Path, unfinished: dict[Path, bytes], last_is: str
):
    path, log = unfinished
    [last] = saves.glob(".deleting-*")
    for name, age in ((".deleting-", -60), (".deleting-zzzzzzzz", -30)):
        # Deletes cut short before the saga's last changes were made.
        shutil.copytree(last, saves / name)
        (saves / name / log.name).write_bytes(b"Older changes.")
        older = saves / name / "sums.json"
        sums = json.loads(older.read_bytes())
        sums[log.name] = hashlib.sha256(b"Older changes.").hexdigest()
        older.write_text(json.dumps(sums), encoding="utf-8")
        when = (last / "sums.json").stat().st_mtime + age
        os.utime(older, (when, when))
    if last_is == "spoilt":
        (last / log.name).write_bytes(b"")
    elif last_is == "not known":
        # A disk that keeps times in whole seconds, or a copied folder.
        for each in saves.glob(".deleting-*/sums.json"):
            os.utime(each, (0, 0))

    whole = last_is == "whole"
    assert listed(path).put_back == whole
    assert (log.read_bytes() if log.exists() else b"") == (
        unfinished[log] if whole else b""
    )
    # And no older one later.
    assert not listed(path).put_back


@pytest.mark.parametrize(
    "why",
    [
        "another saga",
        "a new -wal",
        "a -wal made as it is checked",
        "a -wal made as it is moved",
        "a -wal made, then killed",
        "a folder of that name",
        "no log named",
        "a spoilt copy",
        "deleting",
        "stuck",
        "gone",
    ],
)
def test_a_delete_cut_short_is_put_back_only_when_that_is_safe(
    saves: Path,
    unfinished: dict[Path, bytes],
    monkeypatch: pytest.MonkeyPatch,
    why: str,
):
    path, log = unfinished
    [copy] = saves.glob(".deleting-*/*-wal")
    held = None
    with monkeypatch.context() as patch:
        match why:
            case "another saga":
                path.write_bytes(new_saga(saves.parent).read_bytes())
            case "a new -wal":
                log.write_bytes(b"What was saved since.")
            case "a spoilt copy":
                copy.write_bytes(unfinished[log][:-1])
            case "a -wal made, then killed":
                # It had been set aside, to be looked at.
                copy.with_name("aside").write_bytes(b"What was saved since.")
            case "a folder of that name":
                log.mkdir()
                (log / "kept.txt").touch()
            case "no log named":
                sums = copy.with_name("sums.json")
                sums.write_text(
                    json.dumps({path.name: json.loads(sums.read_bytes())[path.name]})
                )
            case "deleting":
                held = claim(path)
            case "stuck":
                patch.setattr(removal, "publish", _refuse)
            case "a -wal made as it is checked" | "a -wal made as it is moved":
                step = "_sum" if why.endswith("checked") else "publish"
                do = vars(removal)[step]

                def meanwhile(*asked: Path) -> object:
                    if asked[0] == copy:
                        log.write_bytes(b"What was saved since.")
                    return do(*asked)

                patch.setattr(removal, step, meanwhile)
            case _:
                path.unlink()
        before = {each: each.read_bytes() for each in (path, log) if each.is_file()}
        if "-wal made" in why:
            before[log] = b"What was saved since."
        kept = copy.read_bytes()

        assert not any(each.put_back for each in listed_sagas(saves))

        for each in (path, log):
            now = each.read_bytes() if each.is_file() else b""
            assert now == before.get(each, b"")
        assert copy.read_bytes() == kept
        assert not log.is_dir() or (log / "kept.txt").exists()
    if held:
        release(held)
    # What only had to wait is put back the next time.
    waited = why in ("deleting", "stuck")
    assert any(each.put_back for each in listed_sagas(saves)) == waited
    assert copy.exists() != waited
