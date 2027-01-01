"""Pictures: content-addressed files in a folder beside the saga, one folder
per kind (ADR 0029), each named in the saga's `picture` table."""

from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

import pytest

from armarius.records import Character, SagaDate, SagaInfo
from armarius.store import (
    DamagedSaga,
    InvalidRecord,
    LinkError,
    SagaReader,
    SagaStore,
)
from armarius.store.pictures import KINDS

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG = b"\xff\xd8\xff\xe0" + b"\x01" * 32


@pytest.fixture
def saga(tmp_path: Path):
    store = SagaStore.create(
        tmp_path / "Durenmar.armarius",
        SagaInfo(name="Durenmar", date=SagaDate(year=1220, month=3, day=1)),
    )
    yield store
    store.close()


def test_a_picture_is_kept_by_its_hash_in_its_kinds_folder(saga: SagaStore):
    with saga.write() as tx:
        name = tx.keep_picture("portraits", PNG)
        again = tx.keep_picture("portraits", PNG)
        tx.put(Character(id="ch-1", name="Bonisagus", portrait=name))

    assert name == again == hashlib.sha256(PNG).hexdigest() + ".png"
    folder = saga.path.with_name("Durenmar.pictures")
    assert (folder / "portraits" / name).read_bytes() == PNG
    assert saga.picture(name) == PNG
    with SagaReader.open(saga.path) as reader:
        assert reader.picture(name) == PNG


@pytest.mark.parametrize(
    ("data", "why"),
    [
        (b"GIF89a" + b"\x00" * 10, "PNG, JPEG or WebP"),
        (JPEG + b"\x00" * KINDS["portraits"].cap, "larger than 5 MB"),
    ],
)
def test_a_picture_that_isnt_one_or_is_too_large_is_refused(
    saga: SagaStore, data: bytes, why: str
):
    with pytest.raises(InvalidRecord, match=why), saga.write() as tx:
        tx.keep_picture("portraits", data)

    assert not saga.path.with_name("Durenmar.pictures").exists()


def test_a_webp_at_its_kinds_cap_is_kept(saga: SagaStore):
    webp = b"RIFF\x00\x00\x00\x00WEBP"
    webp += b"\x00" * (KINDS["portraits"].cap - len(webp))
    with saga.write() as tx:
        name = tx.keep_picture("portraits", webp)

    assert name.endswith(".webp")
    assert saga.picture(name) == webp


def test_the_same_picture_may_be_kept_as_two_kinds(saga: SagaStore):
    with saga.write() as tx:
        tx.keep_picture("portraits", PNG)
        name = tx.keep_picture("handouts", PNG)

    assert saga.kept_pictures() == [(name, "handouts"), (name, "portraits")]
    (saga.path.with_name("Durenmar.pictures") / "handouts" / name).unlink()
    assert saga.picture(name) == saga.picture(name, "portraits") == PNG
    assert saga.picture(name, "handouts") is None
    assert saga.missing_pictures() == [(name, "handouts")]


def test_a_portrait_must_be_a_kept_portrait(saga: SagaStore):
    with saga.write() as tx:
        a_map = tx.keep_picture("maps", JPEG)

    for name in ("nowhere.png", a_map):
        with pytest.raises(LinkError), saga.write() as tx:
            tx.put(Character(id="ch-1", name="Bonisagus", portrait=name))


@pytest.mark.parametrize(
    "name", ["../Durenmar.armarius", "g" * 64 + ".png", "a" * 64 + ".gif"]
)
def test_the_saga_lists_only_names_shaped_like_a_kept_picture(
    saga: SagaStore, name: str
):
    raw = sqlite3.connect(saga.path)
    with pytest.raises(sqlite3.IntegrityError):
        raw.execute("INSERT INTO picture (name, kind) VALUES (?, 'portraits')", (name,))
    raw.close()


def test_a_listing_made_outside_armarius_never_reads_outside_its_folder(
    saga: SagaStore,
):
    (saga.path.parent / "secret.txt").write_text("not a picture")
    raw = sqlite3.connect(saga.path)
    with raw:
        raw.execute("DROP TABLE picture")
        raw.execute("CREATE TABLE picture (kind TEXT, name TEXT)")
        raw.execute("INSERT INTO picture VALUES ('portraits', '../../secret.txt')")
    raw.close()

    with pytest.raises(DamagedSaga, match="damaged"):
        saga.picture("../../secret.txt")


def test_a_picture_whose_file_has_gone_reads_as_missing(saga: SagaStore):
    with saga.write() as tx:
        name = tx.keep_picture("maps", JPEG)
    (saga.path.with_name("Durenmar.pictures") / "maps" / name).unlink()

    assert saga.picture(name) is None
    assert saga.missing_pictures() == [(name, "maps")]


def test_a_name_that_isnt_a_kept_picture_reads_nothing(saga: SagaStore):
    assert saga.picture("../Durenmar.armarius") is None


def test_a_write_that_fails_takes_back_only_the_picture_files_it_made(
    saga: SagaStore, monkeypatch: pytest.MonkeyPatch
):
    folder = saga.path.with_name("Durenmar.pictures")
    with saga.write() as tx:
        shared = tx.keep_picture("portraits", PNG)
        gone = tx.keep_picture("maps", PNG)
    (folder / "maps" / gone).unlink()

    with pytest.raises(RuntimeError), saga.write() as tx:
        assert tx.keep_picture("portraits", PNG) == shared
        tx.keep_picture("maps", PNG)
        for _ in range(2):
            made = tx.keep_picture("handouts", JPEG)
        assert (folder / "handouts" / made).is_file()
        raise RuntimeError("refused")

    def files() -> list[str]:
        return sorted(p.name for p in folder.rglob("*") if p.is_file())

    assert files() == [gone, shared]
    assert saga.missing_pictures() == []
    assert saga.kept_pictures() == [(gone, "maps"), (shared, "portraits")]

    def full(*_: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr("os.replace", full)
    with saga.write() as tx, pytest.raises(OSError, match="disk full"):
        tx.keep_picture("handouts", JPEG)
    assert files() == [gone, shared]
    assert len(saga.kept_pictures()) == 2


def test_a_picture_that_couldnt_be_kept_isnt_told_as_a_change(
    saga: SagaStore, monkeypatch: pytest.MonkeyPatch
):
    def full(*_: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr("os.replace", full)
    with saga.write() as tx:
        with pytest.raises(OSError, match="disk full"):
            tx.keep_picture("handouts", JPEG)
        tx.put(Character(id="ch-1", name="Milo"))
        tx.write_diary("", "Milo came.")
    assert saga.changes_since(0) == (("ch-1",), False)
