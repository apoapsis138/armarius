"""The practice pack: made-up entries, one for each shape of effect, brought
into a saga as a Saga source with no code of their own."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import fields, is_dataclass
from pathlib import Path
from typing import cast

from conftest import new_saga, writer_on

from armarius.catalog import (
    EntryRef,
    load_definitive_edition,
    read_pack,
    source_entries,
)
from armarius.commands import (
    AddSource,
    Applied,
    Desk,
    RecordsRead,
    SingleWriter,
    SpendCreationXp,
    TakeVirtueOrFlaw,
)
from armarius.port import Told, bring_in, character_sheet, character_worksheet
from armarius.records import Character, Chosen
from armarius.seats import DESKTOP
from armarius.store import SagaReader

PACKS = Path(__file__).parent
BO = Character(id="bo", name="Bo", play_state="In Creation", year_of_birth=1195)


def _words(view: object) -> str:
    """Everything a view says."""
    if isinstance(view, str):
        return view + "\n"
    if isinstance(view, (tuple, list)):
        return "".join(_words(each) for each in cast("Sequence[object]", view))
    if not is_dataclass(view) or isinstance(view, type):
        return ""
    return "".join(_words(getattr(view, each.name)) for each in fields(view))


def _read(path: Path) -> RecordsRead:
    with SagaReader.open(path) as saga:
        return RecordsRead({BO.id: saga.get(Character, BO.id).version})


def _take(writer: SingleWriter, path: Path, name: str, *chosen: Chosen) -> None:
    entry = EntryRef(id=f"practice:{name}", choices=chosen)
    asked = TakeVirtueOrFlaw(
        actor=Desk(), character_id=BO.id, read=_read(path), entry=entry
    )
    done = writer.submit(asked).result(10)
    assert isinstance(done, Applied), done


def _spend_on_bows(writer: SingleWriter, path: Path) -> str:
    """What the worksheet says once 5 more experience points are in Bows."""
    asked = SpendCreationXp(
        actor=Desk(),
        character_id=BO.id,
        read=_read(path),
        budget="stage_later_life",
        target="ab_bows",
        amount=5,
    )
    done = writer.submit(asked).result(10)
    assert isinstance(done, Applied), done
    with SagaReader.open(path) as saga:
        catalog = writer.catalog_for(saga)
        return _words(character_worksheet(saga, DESKTOP, BO.id, catalog))


def test_each_practice_entry_works_on_a_character(tmp_path: Path):
    path = new_saga(tmp_path, BO)
    pack = read_pack(PACKS / "practice_pack")
    with writer_on(path) as writer:
        added = AddSource(
            actor=Desk(),
            prefix=pack.info.name,
            abbreviation="PP",
            title="Practice Pack",
            entries=source_entries(pack),
        )
        assert isinstance(writer.submit(added).result(10), Applied)
        closed = _spend_on_bows(writer, path)

        _take(writer, path, "turnip_champion")
        strength = Chosen(blank="characteristic", value="strength")
        _take(writer, path, "oddly_gifted", strength)
        _take(writer, path, "turnip_farmer")
        _take(writer, path, "drill_yard_child")
        _take(writer, path, "extra_chores")
        _take(writer, path, "too_old_for_this")

        opened = _spend_on_bows(writer, path)
        with SagaReader.open(path) as saga:
            sheet = character_sheet(saga, DESKTOP, BO.id, writer.catalog_for(saga))

    assert sheet is not None
    assert sheet.confidence is not None and sheet.confidence.score == 2
    said = _words(sheet)
    assert "1 (+1 from Oddly Good Strength (Practice))" in said
    assert "Turnip Lore (Practice)" in said
    assert "30 experience points left to spend." in opened
    assert "Not for their type: Too Old for This (Practice)." in opened
    needs = "This experience needs a Virtue to be spent on Bows."
    assert needs in closed
    assert needs not in opened


def test_a_practice_entry_with_a_mistake_is_refused_by_file_and_field(
    tmp_path: Path,
):
    path = new_saga(tmp_path, BO)
    with SagaReader.open(path) as saga:
        folder = PACKS / "practice_pack_refused"
        told = bring_in(folder, saga, DESKTOP, load_definitive_edition())
    assert isinstance(told, Told)
    assert "virtues.json: entries.0.virtue.modifiers.0.total" in told.words
