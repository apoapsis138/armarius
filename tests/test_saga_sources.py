"""Saga sources: a Content pack copied into a saga, and in or out of play."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from conftest import write_content_pack, writer_on

from armarius.catalog import Catalog, VirtueOrFlaw, read_pack, source_entries
from armarius.commands import (
    AddSource,
    AdvanceSeason,
    Applied,
    Command,
    Desk,
    DropVirtueOrFlaw,
    NeedsConfirmation,
    RecordsRead,
    Refused,
    RemoveSource,
    ReplaceSource,
    Result,
    Seat,
    SingleWriter,
    SwitchSource,
    UndoSeason,
    WholeSaga,
)
from armarius.port import SheetView, character_sheet
from armarius.records import AbilityXp, Character, Chosen, TakenEntry
from armarius.rules import Place, RuleContext, points_held, soak_total
from armarius.seats import DESKTOP, Role
from armarius.store import SagaReader, SagaStore, export_saga, import_saga

CITED = {"book": "Practice Pack", "page": 1, "verified": False}
MARSH_BORN = {
    "id": "practice:marsh_born",
    "kind": "virtue",
    "name": "Marsh-Born",
    "size": "minor",
    "category": "general",
    "text": "You grew up on the fen.",
    "modifiers": [{"total": "soak", "amount": 1}],
    **CITED,
}
FEN_LORE = {
    "id": "practice:fen_lore",
    "kind": "ability",
    "name": "Fen Lore",
    "type": "general",
    "needs_experience": False,
    "specialties": ["reeds"],
    "text": "Knowledge of the fen.",
    **CITED,
}


def pack(folder: Path, *entries: Mapping[str, Any], name: str = "practice") -> Path:
    return write_content_pack(folder / name, {"entries.json": entries}, name=name)


def bring_in(
    writer: SingleWriter,
    folder: Path,
    abbreviation: str = "PP",
    title: str = "Practice Pack",
) -> str:
    """The new source's id."""
    read = read_pack(folder)
    done = answer(
        writer,
        AddSource(
            actor=Desk(),
            prefix=read.info.name,
            abbreviation=abbreviation,
            title=title,
            entries=source_entries(read),
        ),
    )
    assert isinstance(done, Applied), done
    with SagaReader.open(folder.parent / "Durenmar.armarius") as saga:
        return saga.saga_sources()[-1].id


def answer(writer: SingleWriter, command: Command | UndoSeason) -> Result:
    return writer.submit(command).result(timeout=10)


def played(writer: SingleWriter, path: Path) -> Catalog:
    """What the saga is played by now."""
    with SagaReader.open(path) as saga:
        return writer.catalog_for(saga)


def test_a_source_changes_the_open_sagas_catalog_as_it_is_switched(
    tmp_path: Path, path: Path
):
    folder = pack(tmp_path, MARSH_BORN, FEN_LORE)
    with writer_on(path) as writer:
        books = played(writer, path)
        seen: list[bool] = []
        writer.on_change(
            lambda _: seen.append("practice:fen_lore" in played(writer, path))
        )

        source = bring_in(writer, folder)
        for child in folder.iterdir():
            child.unlink()
        with SagaReader.open(path) as saga, saga.snapshot():
            assert "practice:fen_lore" in writer.catalog_for(saga)
            answer(writer, SwitchSource(actor=Desk(), source_id=source, in_play=False))
            # A page half drawn goes on by the entries its characters had.
            assert "practice:fen_lore" in writer.catalog_for(saga)
        assert "practice:fen_lore" not in played(writer, path)
        assert played(writer, path).entries == books.entries
        kept = played(writer, path).known("practice:marsh_born")
        assert kept is not None and kept.name == "Marsh-Born"

        answer(writer, SwitchSource(actor=Desk(), source_id=source, in_play=True))
    # Whoever hears of a change finds the catalog already changed.
    assert seen == [True, False, True]
    with writer_on(path) as reopened:
        assert "practice:fen_lore" in played(reopened, path)


@pytest.mark.parametrize("wrong", [{"type": "no such type"}, {"colour": "green"}])
def test_an_entry_kept_in_the_saga_passes_the_checks_a_file_does(
    tmp_path: Path, path: Path, wrong: dict[str, str]
):
    """One that no longer does takes its source out of play, and the saga still opens."""
    with writer_on(path) as writer:
        bring_in(writer, pack(tmp_path, MARSH_BORN, FEN_LORE))
    damage(path, "practice:fen_lore", {**FEN_LORE, **wrong})

    with writer_on(path) as writer:
        [out] = played(writer, path).out_of_play
        assert "Ability: Fen Lore" in out.problem
        assert played(writer, path).get("practice:marsh_born") is None
        assert played(writer, path).known("practice:marsh_born") is not None
        off = SwitchSource(actor=Desk(), source_id=out.source_id, in_play=False)
        assert isinstance(answer(writer, off), Applied)


def test_undoing_a_season_puts_the_sources_and_their_entries_back(
    tmp_path: Path, path: Path
):
    with writer_on(path) as writer:
        first = bring_in(writer, pack(tmp_path, MARSH_BORN))
        with SagaReader.open(path) as saga:
            as_it_was = saga.saga_sources()
            counter = saga.change_counter
        answer(writer, AdvanceSeason(actor=Desk(), read=WholeSaga(counter)))
        answer(writer, RemoveSource(actor=Desk(), source_id=first))
        later = {**FEN_LORE, "id": "later:fen_lore"}
        bring_in(writer, pack(tmp_path, later, name="later"), "LP", "Later Pack")

        warned = answer(writer, UndoSeason(actor=Desk()))
        assert isinstance(warned, NeedsConfirmation)
        answer(writer, UndoSeason(actor=Desk(), confirm_at=warned.change_counter))

        assert "practice:marsh_born" in played(writer, path)
        assert "later:fen_lore" not in played(writer, path)
    with SagaReader.open(path) as saga:
        assert saga.saga_sources() == as_it_was


def test_an_export_carries_the_sagas_sources(tmp_path: Path, path: Path):
    with writer_on(path) as writer:
        source = bring_in(writer, pack(tmp_path, MARSH_BORN, FEN_LORE))
        answer(writer, SwitchSource(actor=Desk(), source_id=source, in_play=False))
    (tmp_path / "copy").mkdir()
    with SagaStore.open(path) as saga:
        text = export_saga(saga)
        with import_saga(text, tmp_path / "copy" / path.name) as copy:
            assert copy.saga_sources() == saga.saga_sources() != ()


BOUND = {
    **MARSH_BORN,
    "id": "practice:bound",
    "name": "Bound to a {place}",
    "blanks": [{"name": "place", "kind": "words"}],
    "modifiers": [],
}


def holding(path: Path, *held: TakenEntry) -> None:
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(Character(id="alys", name="Alys", virtues_and_flaws=held))
        tx.put(Character(id="gunnar", name="Gunnar", private_notes=held[0].id))


def test_a_pack_brought_in_again_keeps_what_a_character_has(tmp_path: Path, path: Path):
    marsh = TakenEntry(id="practice:marsh_born", copy_id="m")
    bound = TakenEntry(
        id="practice:bound",
        copy_id="b",
        choices=(Chosen(blank="place", value="tower"),),
    )
    holding(path, marsh, bound)
    with writer_on(path) as writer:
        source = bring_in(writer, pack(tmp_path, MARSH_BORN, BOUND, FEN_LORE))

        def again(name: str, *entries: Mapping[str, Any]) -> Result:
            read = read_pack(pack(tmp_path / name, *entries))
            return answer(
                writer,
                ReplaceSource(
                    actor=Desk(),
                    source_id=source,
                    instead_of=seen,
                    entries=source_entries(read),
                ),
            )

        with SagaReader.open(path) as saga:
            seen = saga.saga_sources()[0].entries

        before = played(writer, path)
        for name, wrong in {
            "kind": {**BOUND, "kind": "flaw"},
            "choices": {**BOUND, "blanks": [{"name": "place", "kind": "ability"}]},
            "realm": {**BOUND, "category": "supernatural", "realm": "magic"},
        }.items():
            refused = again(name, MARSH_BORN, wrong)
            assert isinstance(refused, Refused)
            assert "Alys: Bound to a place" in refused.words
            assert played(writer, path) is before

        longer = {**BOUND, "text": "Sworn to stay."}
        assert isinstance(again("newer", longer), Applied)
        assert "practice:marsh_born" in played(writer, path)
        assert "practice:fen_lore" not in played(writer, path)
        now = played(writer, path).get("practice:bound")
        assert isinstance(now, VirtueOrFlaw) and now.text == "Sworn to stay."

        late = again("late", MARSH_BORN, BOUND)
        assert isinstance(late, Refused) and "has changed since" in late.words


def test_a_source_in_use_is_neither_removed_nor_switched_off(
    tmp_path: Path, path: Path
):
    holding(path, TakenEntry(id="practice:marsh_born", copy_id="m"))
    vale = {
        **MARSH_BORN,
        "id": "vale:warden",
        "name": "Warden",
        "modifiers": [],
        "grants": {"abilities": [{"id": "practice:fen_lore"}]},
    }
    with writer_on(path) as writer:
        practice = bring_in(writer, pack(tmp_path, MARSH_BORN, FEN_LORE))
        hidden = bring_in(
            writer, pack(tmp_path, vale, name="vale"), "HV", "The Hidden Vale"
        )

        def refusal(command: Command | UndoSeason) -> str:
            done = answer(writer, command)
            assert isinstance(done, Refused)
            return done.words

        remove = RemoveSource(actor=Desk(), source_id=practice)
        assert "• Alys: Marsh-Born\n\nTake" in refusal(remove)  # and not Gunnar
        off = SwitchSource(actor=Desk(), source_id=practice, in_play=False)
        assert "while The Hidden Vale is in play" in refusal(off)

        answer(writer, SwitchSource(actor=Desk(), source_id=hidden, in_play=False))
        assert isinstance(answer(writer, off), Applied)

        on = SwitchSource(actor=Desk(), source_id=hidden, in_play=True)
        assert "while Practice Pack is disabled" in refusal(on)


def test_what_a_character_has_from_a_source_out_of_play_does_nothing_and_can_go(
    tmp_path: Path, path: Path
):
    """It keeps its name and its points, and is marked."""
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(
            Character(
                id="alys",
                name="Alys",
                type="companion",
                virtues_and_flaws=(TakenEntry(id="practice:marsh_born", copy_id="m"),),
                abilities=(AbilityXp(id="practice:fen_lore", xp=15),),
            )
        )

    def standing() -> tuple[int, int, SheetView]:
        with SagaReader.open(path) as saga:
            alys = saga.get(Character, "alys").record
            at = Place(realm="mundane", aura=0)
            context = RuleContext(
                saga=saga.info(), character=alys, place=at, catalog=played(writer, path)
            )
            soak = soak_total(context)
            assert soak.unknown == ()
            sheet = character_sheet(saga, DESKTOP, "alys", played(writer, path))
            assert sheet is not None
            return soak.total, points_held(context, "virtue"), sheet

    with writer_on(path) as writer:
        source = bring_in(writer, pack(tmp_path, MARSH_BORN, FEN_LORE))
        assert standing()[:2] == (1, 1)

        answer(writer, SwitchSource(actor=Desk(), source_id=source, in_play=False))
        soak, points, sheet = standing()
        assert (soak, points) == (0, 1)
        listed = {part.key: part.entries for part in sheet.sections}
        [marsh], [fen] = listed["virtues_and_flaws"], listed["abilities"]
        assert marsh.cells == ("Marsh-Born", "Minor", "Out of play")
        assert (fen.cells, fen.note) == (("Fen Lore",), "Out of play")
        assert marsh.details and "Practice Pack is disabled" in marsh.details.note
        assert [act.label for act in marsh.acts] == ["Delete"]

        with SagaReader.open(path) as saga:
            read = RecordsRead({"alys": saga.get(Character, "alys").version})
        drop = DropVirtueOrFlaw(
            actor=Desk(), read=read, character_id="alys", copy_id="m"
        )
        assert isinstance(answer(writer, drop), Applied)
        assert standing()[1] == 0


@pytest.mark.parametrize("role", ["player", "storyguide"])
def test_only_a_storyguide_changes_the_sagas_sources(
    tmp_path: Path, path: Path, role: Role
):
    with writer_on(path) as writer:
        source = bring_in(writer, pack(tmp_path, MARSH_BORN))
        with SagaReader.open(path) as saga:
            had = saga.saga_sources()[0].entries
        writer.admit("ana", role)
        ana = Seat("ana")
        for asked in (
            SwitchSource(actor=ana, source_id=source, in_play=False),
            ReplaceSource(actor=ana, source_id=source, instead_of=had, entries=()),
            RemoveSource(actor=ana, source_id=source),
            AddSource(
                actor=ana, prefix="own", abbreviation="O", title="Own", entries=()
            ),
        ):
            done = answer(writer, asked)
            assert isinstance(done, Applied) == (role == "storyguide")


def damage(path: Path, entry_id: str, entry: Mapping[str, Any]) -> None:
    """Leave the entry as an app that checks otherwise would find it."""
    import sqlite3

    raw = sqlite3.connect(path)
    try:
        with raw:
            raw.execute(
                "UPDATE source_entry SET entry = ? WHERE entry_id = ?",
                (json.dumps(entry), entry_id),
            )
    finally:
        raw.close()
