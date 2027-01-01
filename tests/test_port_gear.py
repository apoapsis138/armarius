"""Personal Gear at the port: what a sheet lists of what someone has, what each
form asks, and what its answers change.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- Armor: p. 400
- Weapons and shields: pp. 400-401
- Load, Burden and Encumbrance: p. 403
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import assert_refused_unchanged, new_saga, worn, writer_on
from seat_permissions_kit import ANAS, BENS, OPEN, UNSEEN, outcome
from sources_kit import answer, played, practice
from test_gear_catalog import MAIL

from armarius.catalog import Catalog, load_definitive_edition
from armarius.commands import Desk, SingleWriter, SwitchSource
from armarius.port import Entry, SectionView, SheetView, character_sheet
from armarius.port.forms import ActForm, Answer
from armarius.port.personal_gear import (
    GIVE,
    AddGearForm,
    DeleteGearForm,
    EditGearForm,
    GiveGearForm,
    MoveGearForm,
)
from armarius.port.worksheet import character_worksheet
from armarius.records import Character, GearItem, TakenEntry
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
ANA = Viewer(id="ana", role="player")
BEN = Viewer(id="ben", role="player")
#: Whoever runs the hidden one.
RUNS = Viewer(id="sg", role="storyguide")
HAMMER = GearItem(id="hammer", entry="weapon_warhammer")
SPEAR = GearItem(id="spear", entry="weapon_spear_long", place="left_behind")
LEATHER = replace(worn("armor_metal_reinforced_leather"), id="leather")
CHAIN = GearItem(id="chain", entry="armor_chain_mail", coverage="partial")
TORCHES = GearItem(id="torches", name="Torches", quantity=6)
ALL = (HAMMER, SPEAR, LEATHER, CHAIN, TORCHES)
GUNNAR = replace(
    ANAS, name="Gunnar", known=True, covenant_id=None, strength=1, gear=ALL
)


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(tmp_path, GUNNAR, BENS, OPEN, UNSEEN)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        single.admit("ana", "player")
        single.admit("ben", "player")
        yield single


def _of(item_id: str) -> dict[str, str]:
    return {"character_id": "anas", "item_id": item_id}


def _asked(path: Path, form: ActForm, viewer: Viewer = ANA) -> Any:
    with SagaReader.open(path) as saga:
        return form.request(saga, viewer, CATALOG)


def _done(writer: SingleWriter, path: Path, form: ActForm, **given: Answer) -> str:
    """Answer what is `given`, and every other question with what it starts at."""
    request = _asked(path, form)
    rest = {each.key: each.now for each in request.asked(given).questions}
    return outcome(answer(writer, request.command(rest | given)))


def _gear(path: Path, who: str = "anas") -> dict[str, GearItem]:
    with SagaReader.open(path) as saga:
        return {each.id: each for each in saga.get(Character, who).record.gear}


def _sheet(path: Path, viewer: Viewer = ANA, catalog: Catalog = CATALOG) -> SheetView:
    with SagaReader.open(path) as saga:
        sheet = character_sheet(saga, viewer, "anas", catalog)
    assert sheet is not None
    return sheet


def _section(sheet: SheetView, key: str) -> SectionView:
    return next(each for each in sheet.sections if each.key == key)


def _rows(sheet: SheetView, key: str) -> list[tuple[str, ...]]:
    return [each.cells for each in _section(sheet, key).entries]


def _entry(sheet: SheetView, section: str, key: str) -> Entry:
    return next(each for each in _section(sheet, section).entries if each.key == key)


def _facts(entry: Entry) -> Mapping[str, str]:
    assert entry.details
    return {each.label: each.value for each in entry.details.facts}


def test_each_kind_is_listed_with_what_the_book_gives_it(path: Path):
    sheet = _sheet(path)
    assert _rows(sheet, "weapons") == [
        ("Warhammer", "Carried", "Standard", "1", "0", "+6", "0", "+12", "3"),
        ("Spear, Long", "Left behind", "Inexpensive", "1", "+3", "+3", "+1", "+7", "3"),
    ]
    assert _rows(sheet, "armor") == [
        ("Metal Reinforced Leather, full", "Worn", "Standard", "1", "+4", "4"),
        ("Chain Mail, partial", "Carried", "Expensive", "1", "+6", "4"),
    ]
    assert _rows(sheet, "other_items") == [("Torches", "Carried", "6", "0")]
    hammer = _entry(sheet, "weapons", "hammer")
    assert _facts(hammer)["Weapon"] == "Warhammer (Great Weapon, Min Str +2)"
    assert hammer.details and [each.words for each in hammer.details.remarks] == [
        "Needs Strength +2 and Gunnar has +1, so it can't be used."
    ]
    assert [each.label for each in hammer.acts] == ["Edit", "Delete", GIVE]


def test_encumbrance_is_worked_out_piece_by_piece(path: Path):
    """DE p. 403: a Load of 11 is a Burden of 4, less a Strength of 1."""
    entries = _section(_sheet(path), "personal_gear").entries
    assert [each.cells for each in entries] == [
        ("Load", "11"),
        ("Burden", "4"),
        ("Encumbrance", "3"),
        ("Armor Protection", "4"),
    ]
    whole = entries[2]
    assert whole.details and whole.breakdown
    assert [(each.title, each.lines) for each in whole.details.passages] == [
        (
            "Load carried:",
            ("Metal Reinforced Leather: 4", "Chain Mail: 4", "Warhammer: 3"),
        ),
        ("Not counted:", ("Spear, Long: left behind",)),
    ]
    assert _facts(whole) == {"Load": "11", "Burden": "4, from a Load of 10"}
    assert [(each.label, each.amount) for each in whole.breakdown.terms] == [
        ("Burden of Load 11", 4),
        ("Strength", -1),
    ]


def test_what_a_flaw_changes_of_armor_is_said(tmp_path: Path):
    """DE p. 141: Primitive Equipment and armor that isn't Inexpensive."""
    flaw = TakenEntry(id="vf_primitive_equipment", copy_id="p")
    who = replace(GUNNAR, gear=(LEATHER,), virtues_and_flaws=(flaw,))
    sheet = _sheet(new_saga(tmp_path, who))
    gear = _section(sheet, "personal_gear")
    assert gear.entries[1].cells == ("Burden", "3")
    assert _facts(gear.entries[2]) == {"Load": "4", "Burden": "3"}
    assert gear.entries[3].cells == ("Armor Protection", "3*")
    assert gear.notes == ("* Includes -1 from Primitive Equipment",)
    # The armor's own row has the book's figure.
    armor = _section(sheet, "armor")
    assert armor.entries[0].cells[armor.columns.index("Prot")] == "+4"


def test_a_second_suit_put_on_takes_the_place_of_the_first(
    path: Path, writer: SingleWriter
):
    pick = _entry(_sheet(path), "armor", "chain").pick
    assert pick is not None
    assert [each.label for each in pick.choices] == ["Worn", "Carried", "Left behind"]
    put_on = pick.choices[0].form
    assert not _asked(path, put_on).asked().questions
    assert _done(writer, path, put_on) == "applied"
    now = _gear(path)
    assert (now["chain"].place, now["leather"].place) == ("worn", "carried")
    # The row they were chosen in is out of date by now.
    assert _asked(path, put_on) is None
    late = _asked(path, pick.choices[2].form).command({})
    assert_refused_unchanged(writer, path, late, reason="stale")


def test_none_of_several_suits_is_worn(path: Path, writer: SingleWriter):
    edit = EditGearForm(**_of("chain"))
    assert _done(writer, path, edit, quantity=2) == "applied"
    assert _asked(path, MoveGearForm(**_of("chain"), version=2, place="worn")) is None
    pick = _entry(_sheet(path), "armor", "chain").pick
    assert pick and [each.label for each in pick.choices] == ["Carried", "Left behind"]


def test_gear_is_given_only_to_those_the_giver_knows_of(
    path: Path, writer: SingleWriter
):
    form = _asked(path, GiveGearForm(**_of("torches")))
    to, many = form.asked().questions
    assert [each.label for each in to.choices] == ["A grog", "Bonisagus"]
    assert to.unmade and form.asked().problem
    assert many.note == "Gunnar has 6."
    assert form.asked({"to": "open", "many": 7}).problem == "Give from 1 to 6."
    runs = _asked(path, GiveGearForm(**_of("torches")), RUNS).asked().questions[0]
    assert [each.label for each in runs.choices] == ["A grog", "Bonisagus", "Tremere"]

    give = GiveGearForm(**_of("torches"))
    assert _done(writer, path, give, to="open", many=2) == "applied"
    assert _gear(path)["torches"].quantity == 4
    [got] = _gear(path, "open").values()
    assert (got.name, got.quantity, got.place) == ("Torches", 2, "carried")
    whole = _asked(path, GiveGearForm(**_of("hammer")))
    assert [each.key for each in whole.asked().questions] == ["to"]
    assert _done(writer, path, GiveGearForm(**_of("hammer")), to="open") == "applied"
    assert "hammer" not in _gear(path)
    late = whole.command({"to": "open"})
    assert_refused_unchanged(writer, path, late, reason="stale")


def test_what_is_added_is_checked_as_it_is_asked(path: Path):
    form = _asked(path, AddGearForm(character_id="anas"))
    assert form.asked().problem == "Weapon: choose one."
    offered = {each.label for each in form.asked().questions[1].choices}
    assert {"Knife (Brawl)", "Knife (Thrown Weapon)", "Axe"} <= offered
    assert "Kick" not in offered
    weak = form.asked({"weapon": "weapon_warhammer"})
    assert (weak.problem, weak.advice) == (
        "",
        "☞ Needs Strength +2 and Gunnar has +1. It can still be carried.",
    )
    unknown = form.asked({"kind": "obsolete"})
    assert unknown.problem and [each.key for each in unknown.questions] == ["kind"]
    assert form.asked({"kind": "item"}).problem == "Say what it is."
    heavy = form.asked({"kind": "item", "name": "Anvil", "load": 101})
    assert heavy.problem == "Load must be at most 100."
    suits = {"kind": "armor", "armor": "armor_chain_mail full", "quantity": 2}
    assert form.asked(suits | {"armor_where": "worn"}).problem == (
        "Only one suit of armor is worn."
    )


def test_gear_is_added_changed_and_deleted_through_its_forms(
    path: Path, writer: SingleWriter
):
    given: dict[str, Answer] = {
        "weapon": "weapon_axe",
        "name": "Biter",
        "weapon_where": "in_hand",
        "description": "Notched.",
    }
    assert _done(writer, path, AddGearForm(character_id="anas"), **given) == "applied"
    [new] = set(_gear(path)) - {each.id for each in ALL}
    axe = _entry(_sheet(path), "weapons", new)
    assert axe.cells[:2] == ("Biter", "In hand")
    assert _facts(axe)["Weapon"].startswith("Axe (")
    assert _facts(axe)["Description"] == "Notched."
    edit = EditGearForm(**_of("chain"))
    assert _done(writer, path, edit, armor="armor_chain_mail full") == "applied"
    assert _gear(path)["chain"] == replace(CHAIN, coverage="full")
    assert _done(writer, path, DeleteGearForm(**_of("torches"))) == "applied"
    assert "torches" not in _gear(path)
    assert _asked(path, EditGearForm(**_of("torches"))) is None


def test_only_who_has_or_runs_someone_changes_their_gear(path: Path):
    for form in (
        AddGearForm(character_id="anas"),
        EditGearForm(**_of("hammer")),
        DeleteGearForm(**_of("hammer")),
        MoveGearForm(**_of("hammer"), version=1, place="in_hand"),
        GiveGearForm(**_of("hammer")),
    ):
        assert _asked(path, form, BEN) is None
        assert _asked(path, form, DESKTOP) is not None
    seen = _sheet(path, BEN)
    assert _rows(seen, "weapons") == _rows(_sheet(path), "weapons")
    assert not _section(seen, "personal_gear").acts
    for entry in _section(seen, "weapons").entries:
        assert not entry.acts and entry.pick is None


def test_gear_the_catalog_lacks_is_listed_and_may_be_moved(tmp_path: Path):
    gone = GearItem(id="gone", entry="weapon_gone", place="in_hand")
    mail = replace(worn(MAIL["id"]), id="mail")
    cut = GearItem(id="cut", entry="practice:cut", coverage="full")
    # The book has this one as partial only.
    unmade = GearItem(id="unmade", entry="armor_heavy_leather", coverage="full")
    path = new_saga(tmp_path, replace(GUNNAR, gear=(gone, mail, cut, unmade)))
    practice(path, tmp_path / "packs", MAIL)
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        with SagaReader.open(path) as saga:
            [source] = saga.saga_sources()
        off = SwitchSource(actor=Desk(), source_id=source.id, in_play=False)
        assert outcome(answer(writer, off)) == "applied"
        sheet = _sheet(path, catalog=played(writer, path))
        [lost], suits = _rows(sheet, "weapons"), _rows(sheet, "armor")
        assert lost == (
            "weapon_gone",
            "In hand",
            "Not in the catalog",
            "1",
            *("",) * 5,
        )
        assert [suit[2] for suit in suits] == ["Out of play", "Not in the catalog", ""]
        details = _entry(sheet, "weapons", "gone").details
        assert details and details.note == "The catalog doesn't have it."
        assert _section(sheet, "personal_gear").entries[0].cells == ("Load", "0")
        move = MoveGearForm(**_of("gone"), version=1, place="left_behind")
        assert _done(writer, path, move) == "applied"
        assert _gear(path)["gone"].place == "left_behind"


def test_someone_in_creation_has_a_step_for_what_they_start_with(tmp_path: Path):
    """One list of every kind, with the advice of their Social Status and
    nobody to give anything to."""
    knight = TakenEntry(id="vf_knight", copy_id="s")
    simple = TakenEntry(id="vf_primitive_equipment", copy_id="p")
    path = new_saga(
        tmp_path,
        replace(GUNNAR, play_state="In Creation", virtues_and_flaws=(knight, simple)),
        replace(OPEN, owner="ana", play_state="In Creation"),
    )
    with SagaReader.open(path) as saga:
        [step, bare] = (
            next(each for each in sheet.steps if each.key == "equipment")
            for who in ("anas", "open")
            if (sheet := character_worksheet(saga, ANA, who, CATALOG))
        )
    assert (step.mark, step.checks[0].step) == ("☞", "Knight")
    assert [(each.label, each.value) for each in step.facts] == [
        ("Load", "11"),
        ("Burden", "5"),
        ("Encumbrance", "4"),
    ]
    listed = step.sections[0]
    # The step has no Armor Protection for a note to explain.
    assert listed.notes == ()
    assert [each.cells[0] for each in listed.entries] == [
        "Warhammer",
        "Spear, Long",
        "Metal Reinforced Leather, full",
        "Chain Mail, partial",
        "Torches",
    ]
    assert listed.entry_acts == ("Edit", "Delete")
    assert [act.label for act in listed.acts] == ["Add"]
    assert (bare.mark, bare.sections[0].entries) == ("○", ())
