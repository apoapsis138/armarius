"""The pickers: Virtue/Flaw, ability and spell pickers, their search and
details (the catalog filter row is test_screens_filter_row.py's)."""

import asyncio
from collections.abc import Callable
from typing import Any

import pytest
from screen_helpers import (
    _open_familiar_section,
    _open_section,
    _saga_with_bare_character,
    _saga_with_familiar,
    _select_character,
    _select_familiar,
    _wait_for_picker_ready,
    _wait_for_screen,
)
from support import wait_until
from textual.widgets import Button, Input, Select, Static

from ars_magica_manager import storage
from ars_magica_manager.commands import Answer, Choice, Choose, Confirm, PickerKind
from ars_magica_manager.forms import ability as ability_forms
from ars_magica_manager.forms import covenant as covenant_forms
from ars_magica_manager.forms import virtue as virtue_forms
from ars_magica_manager.markup import escape
from ars_magica_manager.models import Covenant, Laboratory, Saga
from ars_magica_manager.tui.app import ArsMagicaManagerApp
from ars_magica_manager.tui.screens import (
    ConfirmScreen,
    FieldsDialog,
    SpellChooserScreen,
    WorkspaceScreen,
)
from ars_magica_manager.tui.screens.prompts import MenuScreen
from ars_magica_manager.tui.screens.steps import ChooseScreen, run_steps


def _add_ability() -> Choose:
    step = ability_forms.ability_ops([]).add()
    assert isinstance(step, Choose)
    return step


def _add_boon() -> Choose:
    saga = Saga(id="s", name="S")
    return covenant_forms.add_boon_hook(saga, Covenant("c", "s", "C"), "Boon")


def _add_lab_virtue_flaw() -> Choose:
    saga = Saga(id="s", name="S")
    lab = Laboratory("l", None, "L")
    step = virtue_forms.virtue_flaw_ops(saga, lab).add()
    assert isinstance(step, Choose)
    return step


def _entry(picker: ChooseScreen, item_id: str) -> Any:
    """The catalog entry behind a shown row (its id is choice-<index>)."""
    return picker._all()[int(item_id.removeprefix("choice-"))].value


async def test_overlapping_picker_refills_leave_only_the_newest():
    # Two refills in flight at once (the first fill, and a search typed
    # before it finished) interleaved their rows into one mixed list.
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        step = _add_ability()
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        await _wait_for_picker_ready(pilot, app)
        await asyncio.gather(picker._render_list(""), picker._render_list("lore"))
        await pilot.pause()
        expected = [
            picker._item_id(entry)
            for entry in picker._candidates()
            if "lore" in picker._search_text(entry).lower()
        ]
        assert await wait_until(
            pilot, lambda: sorted(picker.shown_ids()) == sorted(expected)
        ), picker.shown_ids()[:10]


async def test_spell_picker_details_follow_the_highlight():
    # Every spell picker shows the highlighted spell's details, so the choice
    # is an informed one.
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(120, 45)) as pilot:
        picker = SpellChooserScreen(Saga(id="s", name="S"))
        app.push_screen(picker)
        await _wait_for_picker_ready(pilot, app)
        details = picker.query_one("#picker-details-text", Static)
        first, second = (picker._by_item_id[i] for i in picker.shown_ids()[:2])
        assert first.name in str(details.render())
        await pilot.press("down")  # the next row, typing still in the search box
        assert await wait_until(pilot, lambda: second.name in str(details.render()))


@pytest.mark.parametrize(
    "make_step",
    [_add_boon, _add_lab_virtue_flaw, _add_ability],
    ids=["boons-hooks", "lab-virtues-flaws", "abilities"],
)
async def test_catalog_picker_details_follow_the_highlight(
    make_step: Callable[[], Choose],
):
    # The Boon/Hook, lab Virtue/Flaw and Ability pickers show the
    # highlighted entry's rules text and book under the list, as the spell
    # picker does; a search with no match empties the panel.
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(120, 45)) as pilot:
        step = make_step()
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        await _wait_for_picker_ready(pilot, app)
        details = picker.query_one("#picker-details-text", Static)

        def shown() -> str:
            return " ".join(str(details.render()).split())

        def described(entry: Any) -> str:
            return " ".join(entry.description.split())[:40]

        first, second = (_entry(picker, i) for i in picker.shown_ids()[:2])
        assert described(first) in shown()
        assert "Source: " in shown()
        await pilot.press("down")
        assert await wait_until(pilot, lambda: described(second) in shown())
        picker.query_one("#picker-search", Input).value = "zzzz no such entry"
        assert await wait_until(pilot, lambda: shown() == "")


async def test_vf_picker_opens_on_the_side_of_its_section():
    # The Flaws section's picker lists Flaws, the Virtues one Virtues.
    storage.save_saga(_saga_with_bare_character())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 60)) as pilot:
        await _select_character(pilot, app)
        for section, side, title in (
            ("section-vf-flaws", "Flaw", "Add a Flaw"),
            ("section-vf-virtues", "Virtue", "Add a Virtue"),
        ):
            await _open_section(pilot, app, section)
            await pilot.press("a")
            await _wait_for_screen(pilot, app, ChooseScreen)
            picker = app.screen
            assert picker.step.title == title
            assert {c.value.type for c in picker.choices} == {side}
            await pilot.press("escape")
            await wait_until(pilot, lambda: isinstance(app.screen, WorkspaceScreen))


async def test_familiar_vf_picker_offers_animal_and_magic_being_entries():
    storage.save_saga(_saga_with_familiar())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 70)) as pilot:
        await _select_familiar(pilot, app)
        await _open_familiar_section(pilot, app, "section-fam-vf-virtues")
        await pilot.press("a")
        await _wait_for_screen(pilot, app, ChooseScreen)
        listed = {c.value.id for c in app.screen.choices}
        assert {"vf_aggressive", "vf_gift_of_speech", "vf_common_sense"} <= listed
        assert not {"vf_faerie_beast", "vf_nephilim", "vf_adept_laboratory_student"} & (
            listed
        )


async def test_a_companion_can_become_a_mythic_companion():
    saga = _saga_with_bare_character()
    saga.characters[0].type = "companion"
    storage.save_saga(saga)
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 60)) as pilot:
        await _select_character(pilot, app)
        app.screen._edit_character_info()
        await _wait_for_screen(pilot, app, FieldsDialog)
        field = app.screen.query_one("#fld-type", Select)
        assert field.value == "companion"
        field.value = "mythic companion"
        await pilot.pause()
        app.screen.query_one("#btn-save", Button).press()
        await wait_until(pilot, lambda: isinstance(app.screen, WorkspaceScreen))
    assert storage.load_saga("test_saga").characters[0].type == "mythic companion"


async def test_a_menu_is_a_short_numbered_list_on_the_same_key():
    # Inventory's a asks which kind of item to add as a menu: each kind
    # numbered, its number picking it.
    storage.save_saga(_saga_with_bare_character())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 60)) as pilot:
        await _select_character(pilot, app)
        await _open_section(pilot, app, "section-inventory")
        await pilot.press("a")
        await _wait_for_screen(pilot, app, MenuScreen)
        menu = app.screen
        assert menu.menu_title == "Add which kind of item?"
        assert [(n, label) for n, _, label in menu.items] == [
            ("1", "Weapon"),
            ("2", "Armor"),
            ("3", "Item"),
        ]
        await pilot.press("3")
        await _wait_for_screen(pilot, app, FieldsDialog)
        assert "Add an Item" in app.screen.title_text


async def test_a_menu_keeps_its_markup_and_its_help_page():
    # A menu's title and entries are markup already, as a list's are: a
    # record's own brackets stay escaped once, its dim note stays dim.
    menu = Choose(
        f"Arrange {escape('Liber [Ignem]')}",
        lambda: [Choice("Weak  [dim]200 Build Points[/]", "weak")],
        print,
        kind=PickerKind.MENU,
        anchor="Arrange",
        help_id="import-data",
    )
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        run_steps(app, menu, print)
        await _wait_for_screen(pilot, app, MenuScreen)
        shown = app.screen
        assert shown.menu_title == r"Arrange Liber \[Ignem]"
        assert shown.items[0][2] == "Weak  [dim]200 Build Points[/]"
        assert shown.help_id == "import-data"


async def test_a_menu_shows_the_highlighted_entrys_detail_under_it():
    menu = Choose(
        "Import Data",
        lambda: [
            Choice("Books", "books", "Books exported from the Library."),
            Choice("Spells", "spells", "Spells exported from a sheet."),
        ],
        print,
        kind=PickerKind.MENU,
        anchor="Import",
    )
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        run_steps(app, menu, print)
        await _wait_for_screen(pilot, app, MenuScreen)
        detail = app.screen.query_one("#menu-detail", Static)
        assert str(detail.render()) == "Books exported from the Library."
        await pilot.press("down")
        assert await wait_until(
            pilot, lambda: str(detail.render()) == "Spells exported from a sheet."
        )


async def test_a_question_with_four_answers_shows_each_whole_at_80_columns():
    question = Confirm(
        "A book named On Flame is already in the saga.",
        print,
        yes_label="Skip",
        others=tuple(
            Answer(label, print) for label in ("Skip All", "Duplicate", "Duplicate All")
        ),
    )
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(80, 24)) as pilot:
        run_steps(app, question, print)
        await _wait_for_screen(pilot, app, ConfirmScreen)
        await pilot.pause()
        box = app.screen.query_one("#confirm-buttons").content_region
        clipped = [
            str(b.label)
            for b in app.screen.query(Button)
            if not box.contains_region(b.region)
        ]
        assert not clipped, f"answers cut off: {clipped}"


async def test_a_question_with_more_answers_reads_cancel_others_then_main():
    # As on the desktop: Cancel first, the main answer last, on the right.
    question = Confirm(
        "Delete the story?",
        print,
        yes_label="Delete Both",
        others=(Answer("Keep Chapters", print),),
    )
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(80, 24)) as pilot:
        run_steps(app, question, print)
        await _wait_for_screen(pilot, app, ConfirmScreen)
        row = app.screen.query_one("#confirm-buttons")
        assert [str(b.label) for b in row.query(Button)] == [
            "Cancel",
            "Keep Chapters",
            "Delete Both",
        ]


async def test_enter_on_a_question_takes_its_safe_default():
    ran: list[str] = []
    question = Confirm(
        "Delete the story?",
        lambda: ran.append("both"),
        yes_label="Delete Both",
        others=(
            Answer("Delete Story", lambda: ran.append("story")),
            Answer("Keep", lambda: ran.append("kept"), safe=True),
        ),
        default="Keep",
    )
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(80, 24)) as pilot:
        run_steps(app, question, print)
        await _wait_for_screen(pilot, app, ConfirmScreen)
        await pilot.press("enter")
        assert await wait_until(pilot, lambda: ran == ["kept"]), ran


async def test_a_question_that_deletes_wears_the_delete_colour():
    question = Confirm(
        "Delete the story?",
        print,
        yes_label="Delete Both",
        others=(Answer("Keep Chapters", print),),
    )
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        run_steps(app, question, print)
        await _wait_for_screen(pilot, app, ConfirmScreen)
        assert app.screen.query_one("#btn-yes", Button).variant == "error"
