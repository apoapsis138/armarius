"""Pictures: content-addressed files in a folder beside the saga, one folder
per kind (ADR 0029), each named in the saga's `picture` table."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from ars_magica_manager.records import Character, SagaInfo
from ars_magica_manager.store import InvalidRecord, LinkError, SagaReader, SagaStore
from ars_magica_manager.store.pictures import KINDS

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG = b"\xff\xd8\xff\xe0" + b"\x01" * 32


@pytest.fixture
def saga(tmp_path: Path):
    store = SagaStore.create(
        tmp_path / "Durenmar.armarius",
        SagaInfo(name="Durenmar", year=1220, season="Spring"),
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


def test_a_portrait_must_be_a_kept_picture(saga: SagaStore):
    with pytest.raises(LinkError), saga.write() as tx:
        tx.put(Character(id="ch-1", name="Bonisagus", portrait="nowhere.png"))


def test_a_picture_whose_file_has_gone_reads_as_missing(saga: SagaStore):
    with saga.write() as tx:
        name = tx.keep_picture("maps", JPEG)
    (saga.path.with_name("Durenmar.pictures") / "maps" / name).unlink()

    assert saga.picture(name) is None
    assert saga.missing_pictures() == [name]


def test_a_name_that_isnt_a_kept_picture_reads_nothing(saga: SagaStore):
    assert saga.picture("../Durenmar.armarius") is None
