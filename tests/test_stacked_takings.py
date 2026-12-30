"""Virtues and Flaws taken more than once, as the port lists them."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from conftest import made_up_pack, new_saga, writer_on

from armarius.catalog import Catalog, load_definitive_edition
from armarius.commands import Applied
from armarius.port import StepView, character_sheet, character_worksheet
from armarius.port.printing import PrintOptions, printed_sheet
from armarius.port.taking import DeleteVirtueForm, EditVirtueForm
from armarius.records import Character, Chosen, Grant, TakenEntry
from armarius.seats import DESKTOP
from armarius.store import SagaReader

CATALOG = load_definitive_edition()

KIT = Character(id="ch-kit", name="Kit", known=True, play_state="In Creation")


def _virtues(path: Path, catalog: Catalog) -> StepView:
    with SagaReader.open(path) as saga:
        worksheet = character_worksheet(saga, DESKTOP, "ch-kit", catalog)
    assert worksheet is not None
    (step,) = [each for each in worksheet.steps if each.key == "virtues"]
    return step


def test_takings_that_read_the_same_are_one_row_that_takes_one_off(
    tmp_path: Path,
) -> None:
    def great(characteristic: str, copy_id: str) -> TakenEntry:
        return TakenEntry(
            id="vf_great_characteristic", detail=characteristic, copy_id=copy_id
        )

    held = (
        great("Intelligence", "first"),
        great("Stamina", "other"),
        great("Intelligence", "last"),
    )
    path = new_saga(tmp_path, replace(KIT, virtues_and_flaws=held))
    with SagaReader.open(path) as saga:
        sheet = character_sheet(saga, DESKTOP, "ch-kit", CATALOG)
    assert sheet is not None
    for key, sections, points in (
        ("virtue", _virtues(path, CATALOG).sections, ("2", "1")),
        ("virtues_and_flaws", sheet.sections, None),
    ):
        (section,) = [each for each in sections if each.key == key]
        stack, alone = section.entries
        assert [stack.cells[0], alone.cells[0]] == [
            "Great (Intelligence) \u00d7 2",
            "Great (Stamina)",
        ]
        assert points is None or (stack.cells[-1], alone.cells[-1]) == points
        assert stack.key == "#first"
        edited, deleted = (act.form for act in stack.acts)
        assert isinstance(edited, EditVirtueForm) and edited.copy_id == "last"
        assert isinstance(deleted, DeleteVirtueForm) and deleted.copy_id == "last"

    with SagaReader.open(path) as saga:
        printed = printed_sheet(saga, DESKTOP, "ch-kit", CATALOG, PrintOptions())
    assert printed is not None and "\u00d7 2 \u00d7" not in str(printed)
    assert "Great (Intelligence) \u00d7 2" in str(printed)

    with SagaReader.open(path) as saga:
        request = deleted.request(saga, DESKTOP, CATALOG)
    assert request is not None
    with writer_on(path) as writer:
        assert isinstance(writer.submit(request.command({})).result(10), Applied)
    (left, _) = _virtues(path, CATALOG).sections[0].entries
    assert (left.key, left.cells[0], left.cells[-1]) == (
        "#first",
        "Great (Intelligence)",
        "1",
    )


def test_copies_that_gave_different_things_are_listed_apart(tmp_path: Path) -> None:
    slot = {"key": "gift", "name": "Gift", "kind": "virtue", "size": "minor"}
    giver = {"id": "vf_giver", "name": "Giver", "kind": "virtue", "size": "minor"}
    giver |= {"category": "general", "most_copies": None, "most_alike": None}
    catalog = made_up_pack(
        tmp_path / "giver", giver | {"grants": {"slots": [slot]}}, base=CATALOG
    )

    def given(copy_id: str, gift: str) -> tuple[TakenEntry, TakenEntry]:
        grant = Grant(
            by="vf_giver",
            by_copy=copy_id,
            choice="gift",
            reason="Given",
            book="House Rules",
            page=9,
        )
        got = TakenEntry(id=gift, copy_id=f"{copy_id}-gift", grant=grant)
        return TakenEntry(id="vf_giver", copy_id=copy_id), got

    held = (*given("first", "vf_tough"), *given("last", "vf_large"))
    path = new_saga(tmp_path, replace(KIT, virtues_and_flaws=held))
    keys = [entry.key for entry in _virtues(path, catalog).sections[0].entries]
    assert keys == ["#first", "#first-gift", "#last", "#last-gift"]


def test_how_a_copy_was_gained_or_saved_does_not_set_it_apart(tmp_path: Path) -> None:
    later = Grant(gained="gained In Play", reason="Story", book="House Rules", page=1)
    chosen = (Chosen(blank="characteristic", value="intelligence"),)
    held = (
        TakenEntry(
            id="vf_great_characteristic", detail="Intelligence", copy_id="first"
        ),
        TakenEntry(
            id="vf_great_characteristic", choices=chosen, grant=later, copy_id="last"
        ),
    )
    kit = replace(KIT, intelligence=3, virtues_and_flaws=held)
    path = new_saga(tmp_path, kit)
    (entry,) = _virtues(path, CATALOG).sections[0].entries
    assert entry.cells[0] == "Great (Intelligence) \u00d7 2"


def test_realm_and_the_choice_a_gift_fills_set_copies_apart_but_not_order(
    tmp_path: Path,
) -> None:
    slot = {"name": "Gift", "kind": "virtue", "size": "minor"}
    giver = {"id": "vf_giver", "name": "Giver", "kind": "virtue", "size": "minor"}
    giver |= {"category": "general", "most_copies": None, "most_alike": None}
    slots = [slot | {"key": "one"}, slot | {"key": "two"}]
    gifts = [giver | {"id": f"vf_{name}", "name": name} for name in ("a", "b")]
    catalog = made_up_pack(
        tmp_path / "giver",
        giver | {"grants": {"slots": slots}},
        *gifts,
        base=CATALOG,
    )

    def gift(by: str, choice: str, entry: str, realm: str = "") -> TakenEntry:
        grant = Grant(
            by="vf_giver",
            by_copy=by,
            choice=choice,
            reason="Given",
            book="House Rules",
            page=9,
        )
        return TakenEntry(
            id=entry, copy_id=f"{by}-{choice}", grant=grant, realm=realm or None
        )

    def rows(folder: str, *gifts: TakenEntry) -> int:
        givers = (TakenEntry(id="vf_giver", copy_id=c) for c in ("first", "last"))
        kit = replace(KIT, virtues_and_flaws=(*givers, *gifts))
        (tmp_path / folder).mkdir()
        path = new_saga(tmp_path / folder, kit)
        entries = _virtues(path, catalog).sections[0].entries
        return sum(each.cells[0].startswith("Giver") for each in entries)

    first = (gift("first", "one", "vf_a"), gift("first", "two", "vf_b"))
    swapped = (gift("last", "two", "vf_b"), gift("last", "one", "vf_a"))
    assert rows("order", *first, *swapped) == 1
    moved = (gift("last", "two", "vf_a"), gift("last", "one", "vf_b"))
    assert rows("slot", *first, *moved) == 2
    of_faerie = (
        gift("last", "one", "vf_a", "faerie"),
        gift("last", "two", "vf_b"),
    )
    assert rows("realm", *first, *of_faerie) == 2
