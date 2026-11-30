"""The terminal picker's keys and words (SearchablePickerScreen), the same
as the desktop's: focus opens in the search box, Up, Down, PgUp and PgDn
move the list while typing, Enter chooses, Ctrl+L empties the search, and
the search prompt names what is listed, and a long row ends in "…". (The
books list's "None" on F4 is in test_sourcebooks.py.)"""

from screen_helpers import _wait_for_picker_ready
from support import wait_until
from textual.widgets import Input, OptionList

from ars_magica_manager import commands
from ars_magica_manager.forms import spell as spell_forms
from ars_magica_manager.models import Character, Saga
from ars_magica_manager.tui.app import ArsMagicaManagerApp
from ars_magica_manager.tui.screens import SpellChooserScreen
from ars_magica_manager.tui.screens.steps import ChooseScreen


async def test_down_and_up_move_the_list_while_the_search_box_keeps_focus():
    app = ArsMagicaManagerApp()
    chosen: list[str | None] = []
    async with app.run_test(size=(120, 45)) as pilot:
        picker = SpellChooserScreen(Saga(id="s", name="S"))
        app.push_screen(picker, chosen.append)
        await _wait_for_picker_ready(pilot, app)
        search = picker.query_one("#picker-search", Input)
        listed = picker.query_one(f"#{picker.LIST_VIEW_ID}", OptionList)
        assert app.focused is search

        await pilot.press("down", "down", "pagedown", "pageup", "up")
        assert await wait_until(pilot, lambda: listed.highlighted == 1)
        assert app.focused is search
        second = picker.shown_ids()[1]
        await pilot.press("enter")

        assert await wait_until(pilot, lambda: bool(chosen))
        assert chosen == [picker._by_item_id[second].id]


async def test_ctrl_l_empties_the_search():
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(120, 45)) as pilot:
        picker = SpellChooserScreen(Saga(id="s", name="S"))
        app.push_screen(picker)
        await _wait_for_picker_ready(pilot, app)
        everything = len(picker.shown_ids())
        search = picker.query_one("#picker-search", Input)
        search.value = "Lance"
        assert await wait_until(pilot, lambda: len(picker.shown_ids()) < everything)

        await pilot.press("ctrl+l")

        assert await wait_until(pilot, lambda: len(picker.shown_ids()) == everything)
        assert search.value == ""


async def test_the_search_prompt_names_the_things_listed():
    magus = Character(id="m", name="Magus", type="magus")
    saga = Saga(id="s", name="S", characters=[magus])
    add = spell_forms.known_spell_ops(saga, magus).add
    assert add is not None
    step = add()
    assert isinstance(step, commands.Choose)
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(120, 45)) as pilot:
        for picker in (ChooseScreen(step, step.choices()), SpellChooserScreen(saga)):
            app.push_screen(picker)
            await _wait_for_picker_ready(pilot, app)
            search = picker.query_one("#picker-search", Input)
            assert search.placeholder == "Search spells…"
            picker.dismiss(None)
            await pilot.pause()


async def test_a_long_row_is_one_line_ending_in_an_ellipsis():
    tale = "Tale of " + " and ".join(["the Wandering Quaesitor"] * 6)
    step = commands.Choose(
        "Choose a tale", list, lambda value: value, kind=commands.PickerKind.RECORD
    )
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(120, 45)) as pilot:
        picker = ChooseScreen(
            step, [commands.Choice(tale, 1), commands.Choice("Short", 2)]
        )
        app.push_screen(picker)
        await _wait_for_picker_ready(pilot, app)
        rows = picker.query_one(f"#{picker.LIST_VIEW_ID}", OptionList)

        first, second = (rows.render_line(y).text.rstrip() for y in (0, 1))

        assert first.startswith("Tale of the Wandering")
        assert first.endswith("…")
        assert second == "Short"
