"""Whole-saga JSON export and import, through the store's door."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from armarius.records import Character, Covenant, SagaInfo
from armarius.store import (
    InvalidRecord,
    LinkError,
    NewerSaga,
    Overflow,
    SagaStore,
    export_saga,
    import_saga,
)

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG = b"\xff\xd8\xff\xe0" + b"\x01" * 32


@pytest.fixture
def saga(tmp_path: Path):
    store = SagaStore.create(
        tmp_path / "Durenmar.armarius",
        SagaInfo(name="Durenmar", year=1220, season="Autumn"),
    )
    with store.write() as tx:
        portrait = tx.keep_picture("portraits", PNG)
        tx.keep_picture("maps", JPEG)
        tx.put(Covenant(id="cov-1", name="Durenmar"))
        tx.put(
            Character(
                id="ch-1",
                name="Bonisagus",
                covenant_id="cov-1",
                owner="seat-1",
                portrait=portrait,
                concept="Founder",
            )
        )
        # Each holds the other's voting sigil, so neither can be read in first.
        tx.put(Character(id="ch-2", name="Tremere", sigil_holder_id="ch-1"))
        tx.put(replace(store.get(Character, "ch-1").record, sigil_holder_id="ch-2"))
        tx.keep_overflow("ch-1", "Houses of Hermes: Societates", "lineage", ["a"])
        tx.write_diary("", "Durenmar was founded.", {"cov-1", "ch-1"})
    with store.write() as tx:
        tx.set_info(SagaInfo(name="Durenmar", year=1220, season="Winter"))
        tx.write_diary("seat-1", "The saga moved on to Winter 1220.", as_player=True)
    yield store
    store.close()


def _target(tmp_path: Path) -> Path:
    (tmp_path / "copy").mkdir(exist_ok=True)
    return tmp_path / "copy" / "Durenmar.armarius"


def test_an_exported_saga_imports_whole(saga: SagaStore, tmp_path: Path):
    text = export_saga(saga)

    with import_saga(text, _target(tmp_path)) as copy:
        assert copy.info() == saga.info()
        assert [s.record for s in copy.find(Character)] == [
            s.record for s in saga.find(Character)
        ]
        assert copy.find(Covenant)[0].record == Covenant(id="cov-1", name="Durenmar")
        assert copy.overflow("ch-1") == [
            Overflow("ch-1", "Houses of Hermes: Societates", "lineage", ["a"])
        ]
        portrait = copy.get(Character, "ch-1").record.portrait
        assert portrait is not None and copy.picture(portrait) == PNG
        assert export_saga(copy) == text


def test_the_diary_imports_in_its_order(saga: SagaStore, tmp_path: Path):
    with import_saga(export_saga(saga), _target(tmp_path)) as copy:
        kept = [
            (e.year, e.season, e.actor, e.words, e.about, e.as_player)
            for e in copy.diary()
        ]
        assert kept == [
            (1220, "Autumn", "", "Durenmar was founded.", {"cov-1", "ch-1"}, False),
            (1220, "Winter", "seat-1", "The saga moved on to Winter 1220.", None, True),
        ]
        later = copy.change_counter + 1
        with copy.write() as tx:
            tx.put(Covenant(id="cov-2", name="Crintera"))
            tx.write_diary("", "Crintera was founded.")
        assert [e.change_counter for e in copy.diary()][-1] == later


def test_a_picture_whose_file_had_gone_stays_missing_after_import(
    saga: SagaStore, tmp_path: Path
):
    portrait = saga.get(Character, "ch-1").record.portrait
    assert portrait is not None
    (saga.path.with_name("Durenmar.pictures") / "portraits" / portrait).unlink()

    with import_saga(export_saga(saga), _target(tmp_path)) as copy:
        assert copy.missing_pictures() == [(portrait, "portraits")]


def _broken(text: str, change: Any) -> str:
    document = json.loads(text)
    change(document)
    return json.dumps(document)


def _drop_covenant(document: dict[str, Any]) -> None:
    document["records"]["covenant"] = []


def _drop_holder(document: dict[str, Any]) -> None:
    del document["records"]["character"][1]


def _bad_record(document: dict[str, Any]) -> None:
    document["records"]["character"][0]["name"] = 3


def _swapped_picture(document: dict[str, Any]) -> None:
    document["pictures"][0]["data"] = document["pictures"][1]["data"]


def _newer(document: dict[str, Any]) -> None:
    document["format_version"] = 99


def _unknown_kind(document: dict[str, Any]) -> None:
    document["records"]["dragon"] = []


def _twice_named(document: dict[str, Any]) -> None:
    document["records"]["character"].append(
        {**document["records"]["character"][0], "name": "Trianoma"}
    )


def _twice_kept(document: dict[str, Any]) -> None:
    document["overflow"].append({**document["overflow"][0], "value": ["b"]})


def _wordless_diary(document: dict[str, Any]) -> None:
    document["diary"][0]["words"] = ""


def _blank_diary(document: dict[str, Any]) -> None:
    document["diary"][0]["words"] = "   "


def _not_ascii(document: dict[str, Any]) -> None:
    document["pictures"][0]["data"] = "é"


@pytest.mark.parametrize(
    ("change", "error", "why"),
    [
        (_drop_covenant, LinkError, "links to something"),
        (_drop_holder, LinkError, "character 'ch-1' not saved: it links to something"),
        (_bad_record, InvalidRecord, "character 'ch-1' in the import is damaged"),
        (_swapped_picture, InvalidRecord, "doesn't match its bytes"),
        (_newer, NewerSaga, "newer Armarius"),
        (_unknown_kind, InvalidRecord, "dragon"),
        (_twice_named, InvalidRecord, "'ch-1' twice"),
        (_twice_kept, InvalidRecord, "'lineage' twice"),
        (_not_ascii, InvalidRecord, "isn't base64"),
        (_wordless_diary, InvalidRecord, r"diary\.0\.words"),
        (_blank_diary, InvalidRecord, r"diary\.0\.words"),
    ],
)
def test_an_invalid_import_is_refused_whole(
    saga: SagaStore, tmp_path: Path, change: Any, error: type[Exception], why: str
):
    target = _target(tmp_path)

    with pytest.raises(error, match=why):
        import_saga(_broken(export_saga(saga), change), target)

    assert list(target.parent.iterdir()) == []


def test_an_older_export_imports_with_no_diary_and_an_id_for_each_copy(
    saga: SagaStore, tmp_path: Path
):
    def no_diary(document: dict[str, Any]) -> None:
        del document["diary"]
        held = [{"id": "vf_tough"}, {"id": "vf_tough"}]
        document["records"]["character"][0]["virtues_and_flaws"] = held

    with import_saga(_broken(export_saga(saga), no_diary), _target(tmp_path)) as copy:
        assert copy.diary() == []
        record = copy.get(Character, "ch-1").record
        assert record.name == "Bonisagus"
        ids = {held.copy_id for held in record.virtues_and_flaws}
        assert len(ids) == 2 and "" not in ids

    def no_id_at_all(document: dict[str, Any]) -> None:
        held = [{"id": "vf_tough", "copy_id": None}]
        document["records"]["character"][0]["virtues_and_flaws"] = held

    target = _target(tmp_path).with_name("Second.armarius")
    with pytest.raises(InvalidRecord):
        import_saga(_broken(export_saga(saga), no_id_at_all), target)


def test_text_that_isnt_an_export_is_refused(tmp_path: Path):
    target = _target(tmp_path)

    with pytest.raises(InvalidRecord):
        import_saga("{not json", target)
    with pytest.raises(InvalidRecord):
        import_saga('{"format": "something else"}', target)

    assert list(target.parent.iterdir()) == []


def test_an_import_never_overwrites_a_saga(saga: SagaStore):
    with pytest.raises(FileExistsError):
        import_saga(export_saga(saga), saga.path)


def test_an_import_leaves_other_files_beside_it_alone(saga: SagaStore, tmp_path: Path):
    target = _target(tmp_path)
    neighbour = target.with_name("Durenmar.importing.armarius")
    neighbour.write_bytes(b"someone else's")

    import_saga(export_saga(saga), target).close()

    assert neighbour.read_bytes() == b"someone else's"
    assert sorted(p.name for p in target.parent.iterdir()) == [
        "Durenmar.armarius",
        "Durenmar.importing.armarius",
        "Durenmar.pictures",
    ]


def test_unplaced_values_whose_words_run_together_both_import(
    saga: SagaStore, tmp_path: Path
):
    with saga.write() as tx:
        tx.keep_overflow(None, "A B", "C", 1)
        tx.keep_overflow(None, "A", "B C", 2)

    with import_saga(export_saga(saga), _target(tmp_path)) as copy:
        assert len(copy.overflow(None)) == 2


def test_the_export_carries_its_format_version(saga: SagaStore):
    assert json.loads(export_saga(saga))["format_version"] == 1


def test_an_empty_saga_round_trips(tmp_path: Path):
    with SagaStore.create(
        tmp_path / "Empty.armarius", SagaInfo(name="Empty", year=1220, season="Winter")
    ) as empty:
        text = export_saga(empty)

    with import_saga(text, _target(tmp_path)) as copy:
        assert export_saga(copy) == text
        assert copy.find(Character) == []


def test_a_large_saga_round_trips(tmp_path: Path):
    with SagaStore.create(
        tmp_path / "Big.armarius", SagaInfo(name="Big", year=1220, season="Winter")
    ) as big:
        with big.write() as tx:
            tx.put(Covenant(id="cov", name="Covenant"))
            for n in range(3000):
                tx.put(Character(id=f"ch-{n:05}", name=f"Grog {n}", covenant_id="cov"))
        text = export_saga(big)

    with import_saga(text, _target(tmp_path)) as copy:
        assert len(copy.find(Character)) == 3000
