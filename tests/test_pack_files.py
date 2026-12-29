"""A Saga source as one Content pack file: what is read of one from outside,
and what is written (ADR 0049, docs/threat-model-content-packs.md)."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import assert_refused_unchanged, new_saga, writer_on
from hypothesis import given
from hypothesis import strategies as st
from sources_kit import FEN_LORE, MARSH_BORN, pack

from armarius.catalog import (
    CatalogError,
    NewerPack,
    PackLimits,
    entries_in_saga,
    load_definitive_edition,
    pack_file_text,
    read_pack,
    read_pack_file,
    source_entries,
)
from armarius.catalog.pack_file import shared_pack
from armarius.commands import (
    AddSource,
    Applied,
    Desk,
    ReplaceSource,
    SourceSnapshot,
    UsedSource,
)
from armarius.records import SagaSource, SourceEntry
from armarius.store import SagaReader

BOOKS = load_definitive_edition()


def envelope(**changes: Any) -> dict[str, Any]:
    made: dict[str, Any] = {
        "format": "armarius-pack",
        "format_version": 1,
        "id": "source-fen",
        "name": "practice",
        "title": "Practice Pack",
        "abbreviation": "PP",
        "needs": [],
        "entries": [MARSH_BORN, FEN_LORE],
    }
    return made | changes


def written(folder: Path, content: object, name: str = "Fen.json") -> Path:
    path = folder / name
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        text = content if isinstance(content, str) else json.dumps(content)
        path.write_text(text, encoding="utf-8")
    return path


def refusal(path: Path, **limits: int) -> str:
    with pytest.raises(CatalogError) as raised:
        source_entries(read_pack_file(path, limits=PackLimits(**limits)).pack)
    said = str(raised.value)
    assert str(path.parent) not in said
    return said


NOT_ONE = "isn't a Content pack file"
OTHER = {"id": "source-other", "name": "other", "title": "Other"}


@pytest.mark.parametrize(
    ("content", "said"),
    [
        (b"\xff\xfe\x00", "UTF-8"),
        ("", NOT_ONE),
        ('{"format": "armarius-pack", "format_ver', NOT_ONE),
        ("[" * 50_000, NOT_ONE),
        ([], NOT_ONE),
        ({"name": "practice", "format_version": 1}, NOT_ONE),
        ({"format": "armarius-saga", "format_version": 99}, NOT_ONE),
        (envelope(format_version=0), "format_version"),
        (envelope(format_version=True), "format_version"),
        (envelope(id=""), "id"),
        (envelope(id="../../evil"), "id"),
        (envelope(name="Not Plain"), "name"),
        (envelope(title=" "), "title"),
        (envelope(entries=[]), "entries"),
        (envelope(entries=[1]), "entries"),
        (envelope(path="C:/Users"), "path"),
        (envelope(needs=[OTHER, OTHER]), "needs"),
        (envelope(needs=[{**OTHER, "name": "practice"}]), "needs"),
        (envelope(needs=[{**OTHER, "id": "source-fen"}]), "needs"),
        (envelope(entries=[MARSH_BORN, MARSH_BORN]), "practice:marsh_born"),
        (envelope(entries=[{**MARSH_BORN, "id": "vf_iron_hide"}]), "practice:"),
        (envelope(entries=[{**MARSH_BORN, "colour": "red"}]), "colour"),
        (json.dumps(envelope()).replace('"page": 1', '"page": NaN'), "isn't JSON"),
        (json.dumps(envelope()).replace("Marsh-Born", "\\ud800"), "Fen.json"),
    ],
)
def test_a_file_that_is_no_sound_pack_is_refused_without_its_path(
    tmp_path: Path, content: object, said: str
):
    assert said in refusal(written(tmp_path, content))


def test_a_file_is_refused_for_its_size_before_it_is_read_as_a_pack(tmp_path: Path):
    path = written(tmp_path, envelope())
    size = path.stat().st_size
    assert "size limit" in refusal(path, max_file_bytes=size - 1)
    # Each refused value costs far more to report than to write.
    junk = written(tmp_path, envelope(entries=[1] * 1_000), "junk.json")
    assert "too many values" in refusal(junk, max_commas=500)
    assert "not a regular file" in refusal(tmp_path)
    assert "could not be read" in refusal(tmp_path / "gone.json")


def test_a_newer_file_asks_for_an_update_whatever_else_it_holds(tmp_path: Path):
    start = '{"format": "armarius-pack", "format_version": '
    deep = "[" * 250 + "]" * 250
    for rest in ('2, "rules": {}}', f'2, "rules": {deep}}}', "9" * 5_000 + "}"):
        with pytest.raises(NewerPack, match="update Armarius"):
            read_pack_file(written(tmp_path, start + rest))


def test_a_source_reads_back_as_it_was_and_tells_nothing_the_saga_kept(tmp_path: Path):
    mine = json.dumps({**MARSH_BORN, "name": "Bog-Born"})
    source = SagaSource(
        id="source-fen",
        prefix="practice",
        title="Practice Pack",
        abbreviation="PP",
        in_play=False,
        entries=(
            SourceEntry(
                id="practice:marsh_born", entry=mine, delivered=json.dumps(MARSH_BORN)
            ),
            SourceEntry(id="practice:fen_lore", entry=json.dumps(FEN_LORE)),
        ),
        deleted_ids=("practice:gone",),
    )
    text = pack_file_text(source)
    assert json.loads(text).keys() == envelope().keys()
    assert "Marsh-Born" not in text and "gone" not in text

    back = read_pack_file(written(tmp_path, text))
    assert (back.id, back.title, back.abbreviation) == (
        "source-fen",
        "Practice Pack",
        "PP",
    )
    assert back.pack.info.name == "practice"
    entries = source_entries(back.pack)
    assert [json.loads(each.entry) for each in entries] == [
        json.loads(each.entry) for each in source.entries
    ]


def test_ids_fit_the_saga_that_takes_a_file_by_the_lasting_ids_of_its_sources(
    tmp_path: Path,
):
    """A prefix says nothing of whose a source is: two sagas may use one."""
    uses = {
        **MARSH_BORN,
        "text": "practice:fen_lore",
        "grants": {"entries": [{"id": "practice:fen_lore"}, {"id": "other:reed"}]},
    }
    file = envelope(needs=[OTHER], entries=[uses, FEN_LORE])
    shared = read_pack_file(written(tmp_path, file))

    def source(source_id: str, prefix: str) -> SagaSource:
        reed = json.dumps({**FEN_LORE, "id": f"{prefix}:reed"})
        return SagaSource(
            id=source_id,
            prefix=prefix,
            title=prefix,
            abbreviation=prefix,
            in_play=True,
            entries=(SourceEntry(id=f"{prefix}:reed", entry=reed),),
        )

    stranger = source("source-stranger", "other")
    with pytest.raises(CatalogError, match="uses entries from Other"):
        entries_in_saga(shared, "practice_2", (stranger,), BOOKS)
    theirs = source("source-other", "other_2")
    marsh, fen = entries_in_saga(shared, "practice_2", (stranger, theirs), BOOKS)
    assert (marsh.id, fen.id) == ("practice_2:marsh_born", "practice_2:fen_lore")
    kept = json.loads(marsh.entry)
    assert kept["grants"]["entries"] == [
        {"id": "practice_2:fen_lore"},
        {"id": "other_2:reed"},
    ]
    assert kept["text"] == uses["text"] and marsh.entry == marsh.delivered

    # What the source it needs lacks isn't found in the one with that prefix.
    def naming(entry_id: str) -> tuple[SourceEntry, ...]:
        one = {**MARSH_BORN, "grants": {"entries": [{"id": entry_id}]}}
        file = json.dumps(envelope(needs=[OTHER], entries=[one]))
        held = (stranger, theirs)
        return entries_in_saga(shared_pack(file, "a"), "practice", held, BOOKS)

    [lacks] = naming("other:eel")
    assert json.loads(lacks.entry)["grants"]["entries"] == [{"id": "other_2:eel"}]
    with pytest.raises(CatalogError, match="a source it doesn't name"):
        naming("anyone:eel")

    # Words typed for a choice are the author's, even ones that look like an id.
    # Which blank is for words is said by the entry that has it.
    def answers(prefix: str, words: str) -> dict[str, Any]:
        lore = f"{prefix}:fen_lore"
        outlaw = {"blank": "crime", "value": words}
        careless = {"blank": "ability", "value": lore}
        return {
            "requires": [
                {
                    "condition": {"kind": "holds", "entry": "vf_outlaw", "least": 1}
                    | {"if_chosen": outlaw},
                    "words": "An outlaw.",
                }
            ],
            "grants": {
                "entries": [
                    {"id": "vf_outlaw", "choices": [outlaw]},
                    {"id": "vf_careless_with_ability", "choices": [careless]},
                ]
            },
        }

    for words in ("practice:fen_lore", "vale:reed"):
        born = {**MARSH_BORN, **answers("practice", words)}
        text = json.dumps(envelope(entries=[born, FEN_LORE]))
        marsh, _ = entries_in_saga(shared_pack(text, "a"), "here", (), BOOKS)
        said = json.loads(marsh.entry)
        asked = answers("here", words)
        assert {key: said[key] for key in asked} == asked

    # So is a column a table's author named, though ids go by that name elsewhere.
    table = {
        **{key: MARSH_BORN[key] for key in ("book", "page", "verified")},
        "id": "practice:odd",
        "kind": "table",
        "name": "Odd",
        "measures": "reputation_type",
        "columns": {"distance": "text", "value": "text"},
        "rows": [{"at": 1, "values": {"distance": "Far", "value": "vale:reed"}}],
    }
    text = json.dumps(envelope(entries=[table]))
    [odd] = entries_in_saga(shared_pack(text, "a"), "here", (), BOOKS)
    assert json.loads(odd.entry) == {**table, "id": "here:odd"}

    long = envelope(entries=[{**FEN_LORE, "id": "practice:" + "x" * 191}])
    with pytest.raises(CatalogError, match="entry id"):
        entries_in_saga(shared_pack(json.dumps(long), "a"), "practice_2", (), BOOKS)


def test_the_writer_refuses_a_file_whose_sources_changed_as_it_was_asked_about(
    tmp_path: Path,
):
    path = new_saga(tmp_path)
    [marsh] = source_entries(read_pack(pack(tmp_path, MARSH_BORN)))
    add = AddSource(
        actor=Desk(),
        prefix="practice",
        abbreviation="PP",
        title="Practice Pack",
        entries=(marsh,),
        lasting_id="source-fen",
    )
    gone = replace(add, uses=(UsedSource(id="source-other", prefix="other"),))
    again = replace(add, prefix="marsh", abbreviation="MP", title="Marsh Pack")
    with writer_on(path) as writer:
        assert_refused_unchanged(writer, path, gone, match="has changed since")
        assert isinstance(writer.submit(add).result(5), Applied)
        assert_refused_unchanged(writer, path, again, match="already has a copy")
        with SagaReader.open(path) as saga:
            [fen] = saga.saga_sources()
        newer = ReplaceSource(
            actor=Desk(),
            source_id=fen.id,
            instead_of=SourceSnapshot.of(fen),
            entries=(marsh,),
            uses=(UsedSource(id=fen.id, prefix="marsh"),),
        )
        assert_refused_unchanged(writer, path, newer, match="has changed since")


_JSON = st.recursive(
    st.none() | st.booleans() | st.integers() | st.floats() | st.text(),
    lambda inner: st.lists(inner) | st.dictionaries(st.text(), inner),
    max_leaves=10,
)
_FIELDS = st.sampled_from([*envelope(), "surprise"])
_ENTRY_FIELDS = st.sampled_from([*MARSH_BORN, "surprise"])


@given(
    st.dictionaries(_FIELDS, _JSON, max_size=3),
    st.dictionaries(_ENTRY_FIELDS, _JSON, max_size=3),
    st.integers(0, 400),
    st.text(max_size=5),
)
def test_a_file_changed_anyhow_is_read_or_refused_and_nothing_else(
    outer: dict[str, Any], inner: dict[str, Any], cut: int, junk: str
):
    sound = envelope(entries=[{**MARSH_BORN, **inner}]) | outer
    text = json.dumps(sound)
    for each in (text, text[:cut] + junk + text[cut:], text[:cut]):
        try:
            shared = shared_pack(each, "Fen.json")
            source_entries(shared.pack)
        except CatalogError as error:
            assert str(error).startswith("Fen.json")
            continue
        try:
            entries = entries_in_saga(shared, "here", (), BOOKS)
        except CatalogError:
            continue
        for kept in entries:
            kept.entry.encode("utf-8")
            assert kept.id.startswith("here:")
            assert json.loads(kept.entry)["id"] == kept.id
