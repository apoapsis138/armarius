"""Raw vis on the desktop: Inventory and the Creation Worksheet's Equipment
step, each control clicked."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import saga_snapshot
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    button_of,
    buttons_of,
    click_rail,
    click_row,
    menu_of,
    open_chapter,
    pick,
    pick_in_menu,
    press,
    press_on,
    rows,
    saga,
    sagas_fixture,  # noqa: F401
    typed,
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtWidgets import QCheckBox, QDialog, QWidget
from test_port_raw_vis import ACORNS, AMBER, FEATHER, HOLDS, VOWS
from test_raw_vis import INFERNAL

from armarius.gui.form_blocks import field_for
from armarius.gui.form_fields import make_row
from armarius.gui.form_window import FormWindow
from armarius.gui.widgets import Codex
from armarius.gui.widgets.switches import StateSwitch
from armarius.gui.window import MainWindow
from armarius.port import Question
from armarius.records import Character, TaintedVisUsed, VisLot
from armarius.seats import Viewer
from armarius.store import SagaReader

WREN = Character(id="ch-wren", name="Wren", known=True)
#: Run on this desktop, where a storyguide of their own is another seat's.
HERS = replace(HOLDS, storyguide_id="")
EVERY = ["Add", "Edit", "Delete", "Give to…"]
CONSUME = "Consume a Pawn"


def shown(window: MainWindow) -> QWidget:
    codex = window.page().findChild(Codex)
    assert codex is not None
    page = codex.pages.currentWidget()
    assert page is not None
    return page


def inventory_of(window: MainWindow, folder: Path, *people: Character) -> Path:
    path = saga(folder, records=(*people, WREN))
    window.open_saga(path)
    window.open_character(people[0].id)
    open_chapter(window, "Inventory")
    return path


def lots(path: Path, who: str = "bens") -> tuple[VisLot, ...]:
    with SagaReader.open(path) as reader:
        return reader.get(Character, who).record.raw_vis


def on_form(drive: Callable[[FormWindow], object]) -> Callable[[QDialog], None]:
    def with_form(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        drive(box)

    return with_form


def pressing(label: str) -> Callable[[QDialog], None]:
    return on_form(lambda box: press(box, label))


@pytest.mark.shows("tab/character/Inventory | Inventory > Raw Vis")
@pytest.mark.shows("tab/character/Inventory | Inventory: Give (vis)")
def test_vis_is_added_changed_given_and_deleted(window: MainWindow, sagas: Path):
    path = inventory_of(window, sagas, replace(HERS, raw_vis=(ACORNS, AMBER)))
    assert "Raw Vis (2)" in words(shown(window))
    assert list(buttons_of(shown(window), "raw_vis")) == [*EVERY, CONSUME]
    waits = [button_of(shown(window), each, "raw_vis") for each in EVERY]
    assert [each.isEnabled() for each in waits] == [True, False, False, False]

    def add(box: FormWindow) -> None:
        def unknown() -> tuple[bool, bool]:
            tick = rows(box)["Unknown"]
            assert isinstance(tick, QCheckBox)
            return tick.isEnabled(), tick.isChecked()

        assert unknown() == (False, False)
        pick(box, "Art", "vim")
        typed(box, "Pawns", "2")
        typed(box, "What it's in", "a bone flute")
        pick(box, "Taint", INFERNAL)
        assert unknown() == (True, True)
        press(box, "Add")

    def edit(box: FormWindow) -> None:
        typed(box, "Pawns", "4")
        press(box, "Save")

    def give(box: FormWindow) -> None:
        pick(box, "To", WREN.id)
        typed(box, "Pawns", "3")
        press(box, "Give")

    drives = (on_form(add), on_form(edit), on_form(give))
    titles = answers(window, *drives, *[pressing("Cancel")] * 4, pressing("Delete"))
    press_on(shown(window), "Add", "raw_vis")
    assert "Infernal (unknown)" in words(shown(window))
    flute = lots(path)[2]
    assert (flute.pawns, flute.taint, flute.taint_known) == (2, INFERNAL, False)

    click_row(shown(window), "a bone flute")
    press_on(shown(window), "Edit", "raw_vis")
    assert lots(path)[2] == replace(flute, pawns=4)
    click_row(shown(window), "three golden acorns")
    press_on(shown(window), "Give to…", "raw_vis")
    assert [each.pawns for each in lots(path, WREN.id)] == [3]
    assert lots(path) == (AMBER, replace(flute, pawns=4))

    menu = menu_of(shown(window), "a knot of amber")
    assert menu == [*EVERY[1:], "---", "Add Raw Vis"]
    before = saga_snapshot(path)
    for each in ("Add Raw Vis", *EVERY[1:2], *EVERY[3:], "Delete"):
        pick_in_menu(shown(window), "a knot of amber", each)
    assert saga_snapshot(path) == before
    press_on(shown(window), "Delete", "raw_vis")
    assert lots(path) == (replace(flute, pawns=4),)
    assert titles == [
        "Add Raw Vis",
        "Edit Vim vis",
        "Give Ignem vis",
        "Add Raw Vis",
        "Edit Vim vis",
        "Give Vim vis",
        *["Are you sure?"] * 2,
    ]


def test_a_pawn_is_consumed_once_its_lot_and_any_warning_are_agreed_to(
    window: MainWindow, sagas: Path
):
    path = inventory_of(window, sagas, replace(HERS, raw_vis=(FEATHER, ACORNS)))

    def which(box: FormWindow) -> None:
        pick(box, "From", "feather")
        press(box, "Consume")

    drives = (on_form(which), pressing("Cancel"), pressing("Consume"))
    titles = answers(window, *drives, pressing("Consume"))
    before = saga_snapshot(path)
    press_on(shown(window), CONSUME)
    assert saga_snapshot(path) == before
    press_on(shown(window), CONSUME)
    assert [each.pawns for each in lots(path)] == [1, 2]
    pick_in_menu(shown(window), "Infernal", CONSUME)
    assert lots(path) == (replace(ACORNS, pawns=2),)
    which_lot, warned = "Consume a Pawn of Ignem vis", "Consume this pawn?"
    assert titles == [which_lot, warned, which_lot, warned]
    # One lot is left, with nothing to warn of.
    press_on(shown(window), CONSUME)
    assert lots(path) == (replace(ACORNS, pawns=1),)
    press_on(shown(window), CONSUME)
    assert not button_of(shown(window), CONSUME).isEnabled()


def test_reminders_are_over_the_list_and_only_what_may_be_done_is_offered(
    window: MainWindow, sagas: Path
):
    flaws = (*HERS.virtues_and_flaws, VOWS)
    vowed = replace(HERS, virtues_and_flaws=flaws, raw_vis=(FEATHER,))
    inventory_of(window, sagas, vowed)
    said = words(shown(window))
    assert "☞ Monastic Vows (Hermetic): you cannot own vis (DE p. 138)." in said
    assert any(each.startswith("☞ Hunger for Ignem Magic: only") for each in said)

    window.open_character(WREN.id)
    open_chapter(window, "Inventory")
    assert "No raw vis yet." in words(shown(window))
    assert list(buttons_of(shown(window), "raw_vis")) == EVERY


def test_a_player_is_shown_no_sign_of_a_hidden_taint(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    inventory_of(window, sagas, replace(HERS, raw_vis=(AMBER,)))
    monkeypatch.setattr(window, "viewer", Viewer(id="ben", role="player"))
    window.open_character("bens")
    open_chapter(window, "Inventory")
    click_row(shown(window), "a knot of amber")
    said = words(window.page())
    assert "Taint" in said and "Infernal" not in " ".join(said)


def test_the_equipment_step_lists_the_vis_someone_starts_with(
    window: MainWindow, sagas: Path
):
    made = replace(
        HERS,
        play_state="In Creation",
        virtues_and_flaws=(*HERS.virtues_and_flaws, VOWS),
        raw_vis=(AMBER,),
    )
    path = saga(sagas, records=(made, WREN))
    window.open_saga(path)
    window.open_worksheet("bens")
    codex = window.page().findChild(Codex)
    assert codex is not None
    click_rail(codex, "Equipment")
    assert list(buttons_of(shown(window), "raw_vis")) == EVERY[:3]
    vow = "☞ Monastic Vows (Hermetic): you cannot own vis (DE p. 138)."
    assert {"Raw Vis", "Infernal (unknown)", vow} <= set(words(shown(window)))
    assert menu_of(shown(window), "a knot of amber") == [
        *EVERY[1:3],
        "---",
        "Add Raw Vis",
    ]

    def add(box: FormWindow) -> None:
        pick(box, "Art", "ignem")
        press(box, "Add")

    def edit(box: FormWindow) -> None:
        typed(box, "Pawns", "1")
        press(box, "Save")

    answers(window, on_form(add), on_form(edit), pressing("Delete"))
    press_on(shown(window), "Add", "raw_vis")
    click_row(shown(window), "a knot of amber")
    press_on(shown(window), "Edit", "raw_vis")
    assert [(each.art, each.pawns) for each in lots(path)] == [("vim", 1), ("ignem", 1)]
    press_on(shown(window), "Delete", "raw_vis")
    assert [each.art for each in lots(path)] == ["ignem"]


@pytest.mark.shows("tab/character/Secrets")
def test_the_storyguide_alone_reads_and_sets_how_much_infernal_vis_was_used(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    used = replace(HERS, tainted_vis_used=(TaintedVisUsed(taint=INFERNAL, pawns=7),))
    path = inventory_of(window, sagas, used)
    open_chapter(window, "Secrets")
    assert "Infernal vis used: 7 pawns" in words(shown(window))

    def sets(pawns: str) -> Callable[[QDialog], None]:
        def edit(box: FormWindow) -> None:
            typed(box, "Pawns", pawns)
            press(box, "OK")

        return on_form(edit)

    titles = answers(window, sets("1"), sets("0"))
    press_on(shown(window), "Edit", "tainted_vis_used")
    assert "Infernal vis used: 1 pawn" in words(shown(window))

    with monkeypatch.context() as playing:
        playing.setattr(window, "viewer", Viewer(id="ben", role="player"))
        window.open_character("bens")
        codex = window.page().findChild(Codex)
        assert codex is not None and "Secrets" not in codex.chapters()
        for chapter in codex.chapters():
            open_chapter(window, chapter)
            assert "vis used" not in " ".join(words(window.page()))

    window.open_character("bens")
    open_chapter(window, "Secrets")
    press_on(shown(window), "Edit", "tainted_vis_used")
    assert "vis used" not in " ".join(words(shown(window)))
    with SagaReader.open(path) as reader:
        assert reader.get(Character, "bens").record.tainted_vis_used == ()
    assert titles == ["Infernal vis used"] * 2


@pytest.mark.parametrize("quick", ["", "reserves"])
def test_a_yes_or_no_can_be_changed_as_soon_as_nothing_stops_it(
    window: MainWindow, quick: str
):
    """A form drawn again keeps the field of a question it still asks."""
    asked = Question(key="k", label="Unknown", kind="yes_no", now=False, quick=quick)
    p = window.palette_
    field = field_for(asked, lambda _: None, p, lambda _: None)
    row = make_row(replace(asked, fixed="Used today"), field, p)
    does = row.field.widget.findChild(StateSwitch) or row.field.widget
    for fixed in ("Used today", "", "Used today"):
        row.field.show(replace(asked, fixed=fixed))
        assert does.isEnabled() is not bool(fixed)
