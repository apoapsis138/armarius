"""The terminal picker's keys and words (SearchablePickerScreen), the same
as the desktop's: focus opens in the search box, Up, Down, PgUp and PgDn
move the list while typing, Enter chooses, Ctrl+L empties the search, and
the search prompt names what is listed, and a long row ends in "…" beside
a details pane, else wraps. (The
books list's "None" on F4 is in test_sourcebooks.py.)"""

from screen_helpers import _wait_for_picker_ready
from support import wait_until
from textual.widgets import Input, Label, ListItem, OptionList

from ars_magica_manager import commands
from ars_magica_manager.forms import saga_content as saga_content_forms
from ars_magica_manager.forms import spell as spell_forms
from ars_magica_manager.models import Character, Saga
from ars_magica_manager.tui.app import ArsMagicaManagerApp
from ars_magica_manager.tui.screens import RemovalPickerScreen, SpellChooserScreen
from ars_magica_manager.tui.screens.filter_row import FilterRow
from ars_magica_manager.tui.screens.finder import FinderScreen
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
    hide = saga_content_forms.hide_entry_choose(saga, "virtues_flaws")
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(120, 45)) as pilot:
        for picker, prompt in (
            (
                ChooseScreen(step, step.choices()),
                "Search spells by name or Arts (e.g. CrIg)…",
            ),
            (SpellChooserScreen(saga), "Search spells by name or Arts (e.g. CrIg)…"),
            (
                ChooseScreen(hide, hide.choices()),
                "Search entries by name or book…",
            ),
            (FinderScreen(saga), "Search records for a name, a place or a Tribunal…"),
        ):
            app.push_screen(picker)
            await _wait_for_picker_ready(pilot, app)
            search = picker.query_one("#picker-search", Input)
            assert search.placeholder == prompt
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


async def test_nothing_matching_in_find_which_has_no_filters_says_just_that():
    saga = Saga(id="s", name="S", characters=[Character("m", "Magus", "magus")])
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(120, 45)) as pilot:
        picker = FinderScreen(saga)
        app.push_screen(picker)
        await _wait_for_picker_ready(pilot, app)
        picker.query_one("#picker-search", Input).value = "zzqx"
        rows = picker.query_one(f"#{picker.LIST_VIEW_ID}", OptionList)

        assert await wait_until(
            pilot, lambda: rows.render_line(0).text.strip() == "Nothing matches."
        )


async def test_nothing_matching_in_hide_an_entry_says_to_clear_its_filters():
    # Hide an entry lists every entry whatever its book: no Show everything.
    hide = saga_content_forms.hide_entry_choose(Saga(id="s", name="S"), "spells")
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(120, 45)) as pilot:
        picker = ChooseScreen(hide, hide.choices())
        app.push_screen(picker)
        await _wait_for_picker_ready(pilot, app)
        picker.query_one("#picker-search", Input).value = "zzqx"
        rows = picker.query_one(f"#{picker.LIST_VIEW_ID}", OptionList)
        # Every filter on Any: there is nothing to clear.
        assert await wait_until(
            pilot, lambda: rows.render_line(0).text.strip() == "Nothing matches."
        )
        picker.query_one(FilterRow).choose({"Form": "Ignem"})

        assert await wait_until(
            pilot,
            lambda: (
                rows.render_line(0).text.strip()
                == "Nothing matches: clear the filters."
            ),
        )


async def test_an_empty_list_that_show_everything_would_fill_says_to_tick_it():
    others = [commands.not_offered(commands.Choice("Short", 2), "book not in play")]
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(120, 45)) as pilot:
        for step, said in (
            (
                commands.Choose(
                    "Choose a tale",
                    list,
                    lambda value: value,
                    others=lambda: others,
                    kind=commands.PickerKind.RECORD,
                ),
                "Nothing matches: press F3 for Show everything.",
            ),
            (
                commands.Choose(
                    "Choose a tale",
                    list,
                    lambda value: value,
                    kind=commands.PickerKind.RECORD,
                ),
                "Nothing matches.",
            ),
        ):
            picker = ChooseScreen(step, [])
            app.push_screen(picker)
            await _wait_for_picker_ready(pilot, app)
            rows = picker.query_one(f"#{picker.LIST_VIEW_ID}", OptionList)

            assert await wait_until(
                pilot,
                lambda rows=rows, said=said: rows.render_line(0).text.strip() == said,
            )
            picker.dismiss(None)
            await pilot.pause()


async def test_an_empty_which_one_picker_says_nothing_matches():
    # The generic "which one?" picker has no sentence of its own.
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(120, 45)) as pilot:
        picker = RemovalPickerScreen("Remove which?", [])
        app.push_screen(picker)
        await pilot.pause()

        assert await wait_until(
            pilot,
            lambda: (
                [
                    str(label.content)
                    for label in picker.query(ListItem).first().query(Label)
                ]
                == [commands.NOTHING_MATCHES_UNFILTERED]
            ),
        )


async def test_a_long_row_wraps_in_a_picker_with_no_details():
    # Find has no details pane to read the rest in, so a long row wraps.
    tale = "Tale of " + " and ".join(["the Wandering Quaesitor"] * 6)
    saga = Saga(
        id="s",
        name="S",
        characters=[
            Character(id="t", name=tale, type="magus"),
            Character(id="b", name="Brother", type="grog"),
        ],
    )
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(120, 45)) as pilot:
        picker = FinderScreen(saga)
        app.push_screen(picker)
        await _wait_for_picker_ready(pilot, app)
        rows = picker.query_one(f"#{picker.LIST_VIEW_ID}", OptionList)

        lines = [rows.render_line(y).text.rstrip() for y in range(4)]

        assert not any(line.endswith("…") for line in lines)
        assert "Wandering" in lines[1]
