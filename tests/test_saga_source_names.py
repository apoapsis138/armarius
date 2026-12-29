"""Saga sources a storyguide makes, and what each is called."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import assert_refused_unchanged, writer_on
from sources_kit import (
    FEN_LORE,
    MARSH_BORN,
    answer,
    bring_in,
    damage,
    holding,
    pack,
    played,
)

from armarius.catalog import load_definitive_edition, load_pack
from armarius.commands import (
    AddEmptySource,
    AddSource,
    Applied,
    Desk,
    EditSource,
    SwitchSource,
)
from armarius.records import SagaSource, TakenEntry
from armarius.store import (
    InvalidRecord,
    SagaReader,
    SagaStore,
)
from armarius.store.transfer import export_saga, import_saga

VALE = ({**FEN_LORE, "id": "vale:fen_lore", "book": "Practice Pack"},)


def own_sources(path: Path) -> tuple[SagaSource, ...]:
    with SagaReader.open(path) as saga:
        return saga.saga_sources()


def test_a_new_source_is_empty_and_in_play_under_a_prefix_no_other_has(
    tmp_path: Path, path: Path
):
    with writer_on(path) as writer:
        bring_in(writer, pack(tmp_path, MARSH_BORN), "PP", "Something else")
        for abbreviation, title in (
            ("HR", " House Rules "),
            ("H2", "House  rules!"),
            ("Pr", "Practice"),
            ("Æ1", "Æthelréd's"),
            ("規", "規則"),
            ("則", ""),
            ("L1", "l" * 90),
            ("L2", "l" * 64 + "b"),
        ):
            made = AddEmptySource(actor=Desk(), abbreviation=abbreviation, title=title)
            assert isinstance(answer(writer, made), Applied)
        for abbreviation in ("hr", "DE", " ", "a;b"):
            again = AddEmptySource(actor=Desk(), abbreviation=abbreviation, title="New")
            assert_refused_unchanged(writer, path, again)
        for title in (
            "house rules",
            "Covenants",
            "Ars Magica Definitive Edition",
            "Ars Magica Fifth Edition: Definitive Edition",
        ):
            dup = AddEmptySource(actor=Desk(), abbreviation="ZZ", title=title)
            assert_refused_unchanged(writer, path, dup)
            dup_pack = AddSource(
                actor=Desk(),
                prefix="dup_pack",
                abbreviation="ZZ",
                title=title,
                entries=(),
            )
            assert_refused_unchanged(writer, path, dup_pack)
        catalog = played(writer, path)
    _, *made = own_sources(path)
    assert [(each.prefix, each.title) for each in made] == [
        ("house_rules", "House Rules"),
        ("house_rules_2", "House  rules!"),
        ("practice_2", "Practice"),
        ("thelred_s", "Æthelréd's"),
        ("source", "規則"),
        ("source_2", "則"),
        ("l" * 64, "l" * 90),
        ("l" * 62 + "_2", "l" * 64 + "b"),
    ]
    assert all(each.in_play and not each.entries for each in made)
    assert {each.prefix for each in made} <= catalog.packs.keys()


def test_a_new_source_takes_no_prefix_of_a_pack_the_books_came_with(
    tmp_path: Path, path: Path
):
    books = load_pack(pack(tmp_path, MARSH_BORN), base=load_definitive_edition())
    with writer_on(path, catalog=books) as writer:
        made = AddEmptySource(actor=Desk(), abbreviation="PP", title="Practice")
        assert isinstance(answer(writer, made), Applied)
    assert [each.prefix for each in own_sources(path)] == ["practice_2"]


def test_editing_a_source_changes_only_its_names_and_what_cited_them(
    tmp_path: Path, path: Path
):
    elsewhere = {**FEN_LORE, "book": "Another Book"}
    spaced = {**MARSH_BORN, "book": " Practice Pack "}
    marsh = TakenEntry(id="practice:marsh_born")
    with writer_on(path) as writer:
        source = bring_in(writer, pack(tmp_path, spaced, elsewhere))
        bring_in(writer, pack(tmp_path, *VALE, name="vale"), "VU", "Vale")
    holding(path, marsh)
    [was, vale] = own_sources(path)

    def edit(abbreviation: str, title: str) -> EditSource:
        now = own_sources(path)[0]
        return EditSource(
            actor=Desk(),
            source_id=source,
            instead_of=(now.abbreviation, now.title),
            abbreviation=abbreviation,
            title=title,
        )

    with writer_on(path) as writer:
        for abbreviation in ("vu", "DE", ""):
            assert_refused_unchanged(writer, path, edit(abbreviation, "Usk"))
        for bad_title in ("vale", "Covenants"):
            assert_refused_unchanged(writer, path, edit("P9", bad_title))
        gone = replace(edit("X", "X"), source_id="source-gone")
        assert_refused_unchanged(writer, path, gone, match="no longer has")

        waiting = edit("P2", "Another Book")
        assert isinstance(answer(writer, edit("pp", " Usk Rules ")), Applied)
        assert_refused_unchanged(writer, path, waiting, match="has changed since")
        cited = played(writer, path).get("practice:marsh_born")
        assert cited is not None and cited.citation.book == "Usk Rules"
        now, beside = own_sources(path)
        assert beside == vale
        first, second = was.entries
        text = json.dumps({**json.loads(first.entry), "book": "Usk Rules"})
        assert now == replace(
            was,
            abbreviation="pp",
            title="Usk Rules",
            entries=(replace(first, entry=text), second),
        )
        assert isinstance(answer(writer, edit("UR", "")), Applied)
        assert own_sources(path)[0].title == "UR"


@pytest.mark.parametrize("playing", [True, False])
def test_a_source_that_does_not_pass_is_not_edited(
    tmp_path: Path, path: Path, playing: bool
):
    with writer_on(path) as writer:
        source = bring_in(writer, pack(tmp_path, FEN_LORE))
        off = SwitchSource(actor=Desk(), source_id=source, in_play=playing)
        assert isinstance(answer(writer, off), Applied)
    damage(path, "practice:fen_lore", {**FEN_LORE, "type": "no such"})
    [now] = own_sources(path)
    names = (now.abbreviation, now.title)
    with writer_on(path) as writer:
        for abbreviation, title in (("P2", "Two"), names):
            asked = EditSource(
                actor=Desk(),
                source_id=source,
                instead_of=names,
                abbreviation=abbreviation,
                title=title,
            )
            assert_refused_unchanged(writer, path, asked, match="doesn't pass")


@pytest.mark.parametrize(
    "entry", ["{}", "[]", '{"book": "Practice Pack", "page": 1e999}', "9" * 5000]
)
def test_an_entry_that_cannot_be_read_is_left_as_it_is_by_an_edit(
    tmp_path: Path, path: Path, entry: str
):
    """Which one is, only beside a pack of the same name loaded with the books:
    no reason is then given why the source doesn't pass."""
    folder = pack(tmp_path, FEN_LORE)
    with writer_on(path) as writer:
        source = bring_in(writer, folder)
    raw = sqlite3.connect(path)
    with raw:
        raw.execute("UPDATE source_entry SET entry = ?", (entry,))
    raw.close()
    books = load_pack(folder, base=load_definitive_edition())
    asked = EditSource(
        actor=Desk(),
        source_id=source,
        instead_of=("PP", "Practice Pack"),
        abbreviation="P2",
        title="Two",
    )
    with writer_on(path, catalog=books) as writer:
        assert isinstance(answer(writer, asked), Applied)
    [now] = own_sources(path)
    assert (now.title, now.entries[0].entry) == ("Two", entry)


def test_a_source_keeps_an_abbreviation_only_an_export_could_give_it(
    tmp_path: Path, path: Path
):
    with writer_on(path) as writer:
        for abbreviation in ("HR", "H R"):
            made = AddEmptySource(actor=Desk(), abbreviation=abbreviation, title="")
            assert isinstance(answer(writer, made), Applied)
    with SagaStore.open(path) as saga:
        text = export_saga(saga).replace('"HR"', '"H  R"')
    (tmp_path / "copy").mkdir()
    copy = tmp_path / "copy" / path.name
    import_saga(text, copy).close()
    first, _ = own_sources(copy)
    assert first.abbreviation == "H  R"
    asked = EditSource(
        actor=Desk(),
        source_id=first.id,
        instead_of=(first.abbreviation, first.title),
        abbreviation=first.abbreviation,
        title="House Rules",
    )
    with writer_on(copy) as writer:
        assert isinstance(answer(writer, asked), Applied)
        taken = replace(asked, instead_of=("H  R", "House Rules"), abbreviation="H R")
        assert_refused_unchanged(writer, copy, taken, match="already has a source")
    assert own_sources(copy)[0].title == "House Rules"


def test_deleted_ids_that_are_not_json_are_a_damaged_source(path: Path):
    with writer_on(path) as writer:
        made = AddEmptySource(actor=Desk(), abbreviation="HR", title="")
        assert isinstance(answer(writer, made), Applied)
    raw = sqlite3.connect(path)
    with raw:
        raw.execute("PRAGMA ignore_check_constraints = ON")
        raw.execute("UPDATE saga_source SET deleted_ids = 'no'")
    raw.close()
    with pytest.raises(InvalidRecord, match="damaged"):
        own_sources(path)
