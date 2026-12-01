"""The terminal's filter row over a picker, from the same core declaration
as the desktop's bar: Add a spell's Technique, Form, Level from/to,
Type (Ritual or Formulaic) and Book, the count and Clear filters."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest
from screen_helpers import _fray, _saga_with_people, _sample_saga_with_covenant
from support import wait_until
from textual.app import App
from textual.widgets import Button, Input, OptionList, Select, Static

from ars_magica_manager import arts, commands, fights, sourcebooks
from ars_magica_manager import catalog_filters as cf
from ars_magica_manager.commands import Choose, PickerMemory
from ars_magica_manager.forms import device as device_forms
from ars_magica_manager.forms import spell as spell_forms
from ars_magica_manager.forms import spell_guideline as guideline_forms
from ars_magica_manager.forms import travel
from ars_magica_manager.forms import virtue as virtue_forms
from ars_magica_manager.forms import worksheet as worksheet_forms
from ars_magica_manager.models import Character
from ars_magica_manager.tui.app import ArsMagicaManagerApp
from ars_magica_manager.tui.screens.fields import FieldsDialog
from ars_magica_manager.tui.screens.filter_row import FilterRow
from ars_magica_manager.tui.screens.pickers import SpellChooserScreen
from ars_magica_manager.tui.screens.prompts import terminal_fields
from ars_magica_manager.tui.screens.steps import ChooseScreen, run_steps


def _add_a_spell(*, core_only: bool = False) -> Choose:
    saga = _sample_saga_with_covenant()
    if core_only:
        saga.books_in_play = [sourcebooks.CORE]
    magus = next(c for c in saga.characters if c.type == "magus")
    ops = spell_forms.known_spell_ops(saga, magus)
    assert ops.add is not None
    step = ops.add()
    assert isinstance(step, Choose)
    return step


def _listed(picker: ChooseScreen) -> bool:
    """Whether the picker is up with its list filled."""
    return bool(picker.query("#choose-list")) and bool(picker.shown_ids())


def _count(picker: ChooseScreen) -> tuple[int, int]:
    words = str(picker.query_one("#choose-count", Static).render())
    shown, total = words.replace(",", "").split(" of ")
    return int(shown), int(total)


async def test_add_a_spells_filter_row_narrows_the_list_and_clears() -> None:
    step = _add_a_spell()
    app: App[Any] = App()
    async with app.run_test(size=(140, 60)) as pilot:
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        assert await wait_until(pilot, lambda: _listed(picker))
        shown, total = _count(picker)
        assert shown == total == len(picker.shown_ids()) > 1000

        form = picker.query_one("#choose-filter-1", Select)
        assert str(form.prompt) == "Any Form"
        form.value = "Ignem"
        assert await wait_until(pilot, lambda: _count(picker)[0] < total)
        ignem = _count(picker)[0]
        assert ignem == len(picker.shown_ids())
        options = picker.query_one("#choose-list", OptionList)
        assert "Ignem" in str(options.get_option_at_index(0).prompt)

        # Ritual or Formulaic, either alone, as the desktop's two chips.
        kind = picker.query_one("#choose-filter-3", Select)
        assert str(kind.prompt) == "Any type"
        kind.value = "Ritual"
        assert await wait_until(pilot, lambda: 0 < _count(picker)[0] < ignem)
        rituals = _count(picker)[0]
        kind.value = "Formulaic"
        assert await wait_until(pilot, lambda: _count(picker)[0] == ignem - rituals)

        picker.query_one("#choose-filter-2-from", Input).value = "10"
        picker.query_one("#choose-filter-2-to", Input).value = "20"
        assert await wait_until(pilot, lambda: 0 < _count(picker)[0] < ignem - rituals)

        picker.query_one("#choose-clear", Button).press()
        assert await wait_until(pilot, lambda: _count(picker) == (total, total))
        assert form.is_blank()


class _Seat(App[None]):
    """An app object keeping its pickers' filters, as the terminal's does."""

    def __init__(self) -> None:
        super().__init__()
        self.picker_filters: PickerMemory = {}


async def test_a_picker_reopens_with_its_filters_but_not_its_search() -> None:
    assert ArsMagicaManagerApp().picker_filters == {}
    step = _add_a_spell()
    app = _Seat()
    async with app.run_test(size=(140, 60)) as pilot:
        run_steps(app, step, lambda _end: None)
        assert await wait_until(pilot, lambda: isinstance(app.screen, ChooseScreen))
        picker = app.screen
        assert isinstance(picker, ChooseScreen)
        assert await wait_until(pilot, lambda: _listed(picker))
        total = _count(picker)[1]
        picker.query_one("#choose-filter-1", Select).value = "Ignem"
        assert await wait_until(pilot, lambda: _count(picker)[0] < total)
        picker.query_one("#picker-search", Input).value = "flame"
        await pilot.press("escape")
        assert await wait_until(pilot, lambda: not isinstance(app.screen, ChooseScreen))

        run_steps(app, step, lambda _end: None)
        assert await wait_until(pilot, lambda: isinstance(app.screen, ChooseScreen))
        again = app.screen
        assert isinstance(again, ChooseScreen) and again is not picker
        assert await wait_until(pilot, lambda: _listed(again))
        assert again.query_one("#choose-filter-1", Select).value == "Ignem"
        assert again.query_one("#picker-search", Input).value == ""
        assert await wait_until(pilot, lambda: _count(again)[0] < total)


def _link_a_record(kinds: tuple[str, ...]) -> Choose:
    """A record picker filtered by Kind and Book, one record of each of
    `kinds` in each of two books."""
    return Choose(
        "Link a record",
        lambda: [
            commands.Choice(
                f"{kind} {book}", (kind, book), facets=(("Kind", kind), ("Book", book))
            )
            for kind in kinds
            for book in ("Core", "Covenants")
        ],
        commands.Picked,
        filters=("Kind", "Book"),
        kind=commands.PickerKind.RECORD,
        picker="message_link",
    )


async def _opened(pilot: Any, app: App[Any], step: Choose) -> ChooseScreen:
    run_steps(app, step, lambda _end: None)
    assert await wait_until(pilot, lambda: isinstance(app.screen, ChooseScreen))
    picker = app.screen
    assert isinstance(picker, ChooseScreen)
    assert await wait_until(pilot, lambda: _listed(picker))
    return picker


async def test_a_filter_left_off_the_row_keeps_what_was_remembered() -> None:
    app = _Seat()
    async with app.run_test(size=(140, 60)) as pilot:
        picker = await _opened(pilot, app, _link_a_record(("Character", "Covenant")))
        picker.query_one("#choose-filter-0", Select).value = "Covenant"
        assert await wait_until(pilot, lambda: len(picker.shown_ids()) == 2)
        await pilot.press("escape")
        # Over covenants alone Kind is left off the row; choosing a Book
        # there forgets no Kind.
        alone = await _opened(pilot, app, _link_a_record(("Covenant",)))
        assert not alone.query_one("#choose-filter-0", Select).display
        alone.query_one("#choose-filter-1", Select).value = "Core"
        assert await wait_until(pilot, lambda: len(alone.shown_ids()) == 1)
        await pilot.press("escape")

        again = await _opened(pilot, app, _link_a_record(("Character", "Covenant")))
        assert again.query_one("#choose-filter-0", Select).value == "Covenant"
        assert again.query_one("#choose-filter-1", Select).value == "Core"


async def test_a_reversed_level_range_says_so_where_the_count_goes() -> None:
    step = _add_a_spell()
    app: App[Any] = App()
    async with app.run_test(size=(140, 60)) as pilot:
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        assert await wait_until(pilot, lambda: _listed(picker))
        count = picker.query_one("#choose-count", Static)
        picker.query_one("#choose-filter-2-from", Input).value = "20"
        picker.query_one("#choose-filter-2-to", Input).value = "10"
        assert await wait_until(pilot, lambda: str(count.render()) == cf.REVERSED_RANGE)
        assert picker.shown_ids() == []
        picker.query_one("#choose-filter-2-to", Input).value = "30"
        assert await wait_until(pilot, lambda: _listed(picker))
        assert _count(picker)[0] > 0


async def test_the_level_filter_keeps_to_0_to_100_as_the_desktops_does() -> None:
    step = _add_a_spell()
    app: App[Any] = App()
    async with app.run_test(size=(140, 60)) as pilot:
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        assert await wait_until(pilot, lambda: _listed(picker))
        row = picker.query_one(FilterRow)
        low = picker.query_one("#choose-filter-2-from", Input)
        high = picker.query_one("#choose-filter-2-to", Input)
        low.value = "-5"
        high.value = "500"
        assert await wait_until(pilot, lambda: row.chosen[cf.LEVEL] == (0, 100))
        assert await wait_until(pilot, lambda: (low.value, high.value) == ("0", "100"))


async def test_f3_joins_each_form_and_offers_the_books_out_of_play() -> None:
    step = _add_a_spell(core_only=True)
    app: App[Any] = App()
    async with app.run_test(size=(140, 60)) as pilot:
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        assert await wait_until(pilot, lambda: _listed(picker))
        book = picker.query_one("#choose-filter-4", Select)
        in_play = len(book._options)  # pyright: ignore[reportPrivateUsage]
        total = _count(picker)[1]
        picker.action_toggle_other_books()
        assert await wait_until(pilot, lambda: _count(picker)[1] > total)
        headings = [
            picker._heading(int(e.removeprefix("choice-")))  # pyright: ignore[reportPrivateUsage]
            for e in picker.shown_ids()
        ]
        starts = [h for i, h in enumerate(headings) if i == 0 or headings[i - 1] != h]
        assert starts[:10] == list(arts.FORMS)
        assert len(starts) == len(set(starts))
        assert len(book._options) > in_play  # pyright: ignore[reportPrivateUsage]


async def test_a_filter_of_one_value_is_hidden_until_f3_adds_more() -> None:
    # Only the core book in play: Book narrows nothing until F3 lists the
    # spells of the other books.
    step = _add_a_spell(core_only=True)
    app: App[Any] = App()
    async with app.run_test(size=(140, 60)) as pilot:
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        assert await wait_until(pilot, lambda: _listed(picker))
        book = picker.query_one("#choose-filter-4", Select)
        assert not book.display
        assert picker.query_one("#choose-filter-0", Select).display
        picker.action_toggle_other_books()
        assert await wait_until(pilot, lambda: book.display)
        picker.action_toggle_other_books()
        assert await wait_until(pilot, lambda: not book.display)


async def test_a_kept_value_only_f3_offers_comes_back_when_it_is_pressed() -> None:
    step = _add_a_spell(core_only=True)
    app = _Seat()
    app.picker_filters["add_spell"] = {cf.BOOK: "Covenants"}
    async with app.run_test(size=(140, 60)) as pilot:
        picker = await _opened(pilot, app, step)
        total = _count(picker)[1]
        assert _count(picker)[0] == total
        # Another filter changed meanwhile: the kept book is not let go.
        picker.query_one("#choose-filter-1", Select).value = "Ignem"
        assert await wait_until(pilot, lambda: _count(picker)[0] < total)
        assert app.picker_filters["add_spell"][cf.BOOK] == "Covenants"
        picker.action_toggle_other_books()
        book = picker.query_one("#choose-filter-4", Select)
        assert await wait_until(pilot, lambda: book.value == "Covenants")
        row = picker.query_one(FilterRow)
        assert await wait_until(pilot, lambda: row.chosen[cf.BOOK] == "Covenants")
        assert await wait_until(pilot, lambda: bool(picker.shown_ids()))
        assert app.picker_filters["add_spell"][cf.FORM] == "Ignem"
        assert app.picker_filters["add_spell"][cf.BOOK] == "Covenants"


async def test_a_kept_value_waits_again_when_f3_hides_its_entries() -> None:
    step = _add_a_spell(core_only=True)
    app = _Seat()
    app.picker_filters["add_spell"] = {cf.BOOK: "Covenants"}
    async with app.run_test(size=(140, 60)) as pilot:
        picker = await _opened(pilot, app, step)
        row = picker.query_one(FilterRow)
        picker.action_toggle_other_books()
        assert await wait_until(pilot, lambda: row.chosen[cf.BOOK] == "Covenants")
        picker.action_toggle_other_books()
        assert await wait_until(pilot, lambda: row.chosen[cf.BOOK] is None)
        await pilot.pause()
        assert app.picker_filters["add_spell"][cf.BOOK] == "Covenants"
        picker.action_toggle_other_books()
        assert await wait_until(pilot, lambda: row.chosen[cf.BOOK] == "Covenants")


async def test_clear_filters_lets_go_of_a_value_waiting_for_f3() -> None:
    step = _add_a_spell(core_only=True)
    app = _Seat()
    app.picker_filters["add_spell"] = {cf.BOOK: "Covenants"}
    async with app.run_test(size=(140, 60)) as pilot:
        picker = await _opened(pilot, app, step)
        picker.query_one("#choose-clear", Button).press()
        assert await wait_until(
            pilot, lambda: app.picker_filters["add_spell"].get(cf.BOOK) is None
        )
        picker.action_toggle_other_books()
        await pilot.pause()
        assert picker.query_one(FilterRow).chosen[cf.BOOK] is None


async def test_a_value_is_never_chosen_on_a_hidden_drop_down() -> None:
    step = _add_a_spell(core_only=True)
    row = FilterRow(commands.bar(step, step.choices()), step.choices(), prefix="t")
    app: App[Any] = App()
    async with app.run_test(size=(140, 20)) as pilot:
        await app.mount(row)
        await pilot.pause()
        book = row.query_one("#t-filter-4", Select)
        assert not book.display
        row.choose({cf.BOOK: "Ars Magica Definitive Edition"})
        await pilot.pause()
        assert book.is_blank() and row.chosen[cf.BOOK] is None


def test_a_hidden_filter_wants_any_before_the_row_is_drawn() -> None:
    # A page list fills its list before its row is drawn: a value kept for
    # a filter of one value, so hidden, is any from the start.
    step = _add_a_spell(core_only=True)
    row = FilterRow(
        commands.bar(step, step.choices()),
        step.choices(),
        prefix="spells",
        chosen={cf.BOOK: "Ars Magica Definitive Edition"},
    )
    assert row.chosen[cf.BOOK] is None


async def test_who_goes_filters_the_saga_by_kind_of_character() -> None:
    saga = _saga_with_people()
    grogs = sum(1 for c in saga.characters if c.type == "grog")
    step = travel.choose_traveller(saga)(None)
    app: App[Any] = App()
    async with app.run_test(size=(120, 45)) as pilot:
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        assert await wait_until(pilot, lambda: _listed(picker))
        total = _count(picker)[1]
        kind = picker.query_one("#choose-filter-0", Select)
        assert str(kind.prompt) == "Any kind"
        kind.value = "Grogs"
        assert await wait_until(pilot, lambda: _count(picker) == (grogs, total))
        assert len(picker.shown_ids()) == grogs


async def test_a_combatant_picker_filters_the_fight_by_kind() -> None:
    saga = _saga_with_people()
    step = fights.edit_combatant(saga, _fray(saga))
    assert isinstance(step, Choose)
    app: App[Any] = App()
    async with app.run_test(size=(120, 45)) as pilot:
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        assert await wait_until(pilot, lambda: _listed(picker))
        assert _labels(picker) == ["Bandit", "Black Dog", "Corvinus", "Old Thomae"]
        picker.query_one("#choose-filter-0", Select).value = "Creatures"
        assert await wait_until(pilot, lambda: _count(picker) == (1, 4))
        assert _labels(picker) == ["Black Dog"]


def _ruler_like() -> Choose:
    """A record picker of mixed kinds with an action entry, last."""
    return Choose(
        "Ruler or Leader",
        lambda: [
            commands.Choice("Wulfric", 1, facets=((cf.KIND, "Grogs"),)),
            commands.Choice("Aelfgifu", 2, facets=((cf.KIND, "Magi"),)),
            commands.Choice("Matthias", 3, facets=((cf.KIND, "Magi"),)),
            commands.Choice("Type a name...", None, action=True),
        ],
        commands.Picked,
        kind=commands.PickerKind.RECORD,
    )


def _labels(picker: ChooseScreen) -> list[str]:
    options = picker.query_one("#choose-list", OptionList)
    return [str(options.get_option(item_id).prompt) for item_id in picker.shown_ids()]


async def test_an_action_entry_stays_on_top_in_italic_and_uncounted() -> None:
    step = _ruler_like()
    app: App[Any] = App()
    async with app.run_test(size=(120, 45)) as pilot:
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        assert await wait_until(pilot, lambda: _listed(picker))
        assert _labels(picker) == [
            "[i]Type a name...[/]",
            "Aelfgifu",
            "Matthias",
            "Wulfric",
        ]
        # It opens on the first record, not on the action above it.
        opening = picker.query_one("#choose-list", OptionList).highlighted_option
        assert opening is not None and str(opening.prompt) == "Aelfgifu"
        assert _count(picker) == (3, 3)
        picker.query_one("#choose-filter-0", Select).value = "Magi"
        assert await wait_until(pilot, lambda: _count(picker) == (2, 3))
        assert _labels(picker)[0] == "[i]Type a name...[/]"
        picker.query_one("#picker-search", Input).value = "matt"
        assert await wait_until(pilot, lambda: _count(picker) == (1, 3))
        assert _labels(picker) == ["[i]Type a name...[/]", "Matthias"]
        # The highlight starts on the first record, so Enter takes it.
        options = picker.query_one("#choose-list", OptionList)
        highlighted = options.highlighted_option
        assert highlighted is not None
        assert str(highlighted.prompt) == "Matthias"
        # Only the action is left: the list still says nothing matches.
        picker.query_one("#picker-search", Input).value = "wulf"
        assert await wait_until(pilot, lambda: _count(picker) == (0, 3))
        assert _labels(picker) == ["[i]Type a name...[/]"]
        last = options.get_option_at_index(options.option_count - 1)
        assert last.disabled and "Nothing matches" in str(last.prompt)


async def test_recent_entries_sit_above_the_actions_with_a_rule_after_them() -> None:
    step = replace(
        _ruler_like(),
        recent=lambda: [commands.Choice("Matthias", 3, facets=((cf.KIND, "Magi"),))],
    )
    app: App[Any] = App()
    async with app.run_test(size=(120, 45)) as pilot:
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        assert await wait_until(pilot, lambda: _listed(picker))
        assert _labels(picker) == [
            "Matthias",
            "[i]Type a name...[/]",
            "Aelfgifu",
            "Matthias",
            "Wulfric",
        ]
        options = picker.query_one("#choose-list", OptionList)
        prompts = [
            str(options.get_option_at_index(i).prompt)
            for i in range(options.option_count)
        ]
        assert prompts[:3] == [
            f"[b]{commands.RECENT}[/]",
            "Matthias",
            "[i]Type a name...[/]",
        ]
        # A rule under the last recent entry, and nowhere else.
        assert _ruled(options) == [1]
        picker.query_one("#picker-search", Input).value = "matt"
        assert await wait_until(
            pilot, lambda: _labels(picker) == ["[i]Type a name...[/]", "Matthias"]
        )
        assert _ruled(options) == []


def _ruled(options: OptionList) -> list[int]:
    """The options a rule is drawn under (Textual keeps a separator as a
    mark on the option before it). `_divider` is Textual's own (8.2): the
    one place this test reads it, so an upgrade that renames it fails
    here alone."""
    return [
        i
        for i in range(options.option_count)
        if options.get_option_at_index(i)._divider
    ]


async def test_the_guidelines_f2_steps_their_technique_under_their_forms() -> None:
    step = guideline_forms.choose_guideline(_sample_saga_with_covenant())
    app: App[Any] = App()
    async with app.run_test(size=(140, 60)) as pilot:
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        assert await wait_until(pilot, lambda: _listed(picker))
        total = _count(picker)[1]
        prompts = [
            str(picker.query_one(f"#choose-filter-{i}", Select).prompt)
            for i in range(3)
        ]
        assert prompts == ["Any Technique", "Any Form", "Any Book"]
        # F2 steps the first filter, Technique, to its first value: Creo.
        await pilot.press("f2")
        assert await wait_until(pilot, lambda: 0 < _count(picker)[0] < total)
        assert picker.chosen[cf.TECHNIQUE] == "Creo"
        options = picker.query_one("#choose-list", OptionList)
        assert str(options.get_option_at_index(0).prompt) in {
            f"[b]{form}[/]" for form in arts.FORMS
        }


async def test_the_whole_filter_row_shows_at_120_columns() -> None:
    step = _add_a_spell()
    app: App[Any] = App()
    async with app.run_test(size=(120, 45)) as pilot:
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        assert await wait_until(pilot, lambda: _listed(picker))
        ends = [
            *picker.query("#choose-filters > *").results(),
            picker.query_one("#choose-clear", Button),
        ]
        for widget in ends:
            right = widget.region.right - 1
            hit = picker.get_widget_at(right, widget.region.y)[0]
            assert hit is widget or widget in hit.ancestors, widget


async def test_add_a_virtues_type_tier_and_show_everything_in_the_terminal() -> None:
    saga = _sample_saga_with_covenant()
    companion = Character(id="comp1", name="Alys", type="companion")
    saga.characters.append(companion)
    ops = virtue_forms.virtue_flaw_ops(saga, companion)
    assert ops.add is not None
    step = ops.add()
    assert isinstance(step, Choose)
    app: App[Any] = App()
    async with app.run_test(size=(140, 60)) as pilot:
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        assert await wait_until(pilot, lambda: _listed(picker))
        total = _count(picker)[1]
        kind = picker.query_one("#choose-filter-0", Select)
        assert str(kind.prompt) == "Any type"
        kind.value = "Flaw"
        assert await wait_until(pilot, lambda: 0 < _count(picker)[0] < total)
        flaws = _count(picker)[0]
        tier = picker.query_one("#choose-filter-1", Select)
        tier.value = "Minor"
        assert await wait_until(pilot, lambda: 0 < _count(picker)[0] < flaws)
        labels = [
            str(picker.query_one("#choose-list", OptionList).get_option(i).prompt)
            for i in picker.shown_ids()
        ]
        assert all("[Minor Flaw" in label for label in labels), labels[:3]

        picker.query_one("#choose-clear", Button).press()
        assert await wait_until(pilot, lambda: _count(picker) == (total, total))
        # F3 lists what a companion may not take too, each saying why.
        await pilot.press("f3")
        assert await wait_until(pilot, lambda: _count(picker)[1] > total)
        options = picker.query_one("#choose-list", OptionList)
        prompts = [str(options.get_option(i).prompt) for i in picker.shown_ids()]
        assert any("(needs The Gift)" in p for p in prompts)


def _add_a_virtue() -> Choose:
    saga = _sample_saga_with_covenant()
    magus = next(c for c in saga.characters if c.type == "magus")
    add = virtue_forms.virtue_flaw_ops(saga, magus, "Virtue").add
    assert add is not None
    step = add()
    assert isinstance(step, Choose)
    return step


async def test_f3_lists_its_extras_last_under_not_offered() -> None:
    step = _add_a_virtue()
    app: App[Any] = App()
    async with app.run_test(size=(140, 60)) as pilot:
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        assert await wait_until(pilot, lambda: _listed(picker))
        offered = len(picker.shown_ids())
        await pilot.press("f3")
        assert await wait_until(pilot, lambda: len(picker.shown_ids()) > offered)
        headings = [
            picker._heading(int(e.removeprefix("choice-")))  # pyright: ignore[reportPrivateUsage]
            for e in picker.shown_ids()
        ]
        assert headings == [""] * offered + [commands.NOT_OFFERED] * (
            len(headings) - offered
        )
        options = picker.query_one("#choose-list", OptionList)
        heads = [
            str(options.get_option_at_index(i).prompt)
            for i in range(options.option_count)
            if options.get_option_at_index(i).disabled
        ]
        assert len(heads) == 1 and commands.NOT_OFFERED in heads[0], heads


async def test_a_search_lists_what_it_names_first_and_an_extra_says_why() -> None:
    step = _add_a_virtue()
    app: App[Any] = App()
    async with app.run_test(size=(140, 60)) as pilot:
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        assert await wait_until(pilot, lambda: _listed(picker))
        everything = len(picker.shown_ids())
        options = picker.query_one("#choose-list", OptionList)
        picker.query_one("#picker-search", Input).value = "magic"
        assert await wait_until(pilot, lambda: len(picker.shown_ids()) < everything)
        names = [
            str(options.get_option(i).prompt).split("  ")[0].lower()
            for i in picker.shown_ids()
        ]
        named = ["magic" in name for name in names]
        # Those named Magic first, then those whose text says it.
        assert True in named and False in named
        assert named == sorted(named, reverse=True)

        picker.query_one("#picker-search", Input).value = ""
        await pilot.press("f3")
        assert await wait_until(pilot, lambda: len(picker.shown_ids()) > everything)
        picker.highlight(picker.shown_ids()[everything])
        details = picker.query_one("#picker-details-text", Static)
        assert await wait_until(pilot, lambda: "Not offered: " in str(details.render()))


async def test_a_search_ranks_first_the_names_with_each_word_as_the_desktop() -> None:
    # Both say "of fire"; only the second's name has both words, apart.
    choices = [
        commands.Choice("Ward against Heat", 0, search="a ward of fire"),
        commands.Choice("Fire of the Hearth", 1, search="the hearth of fire"),
    ]
    step = Choose(
        "Pick", lambda: choices, lambda _value: None, kind=commands.PickerKind.RECORD
    )
    app: App[Any] = App()
    async with app.run_test(size=(140, 60)) as pilot:
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        assert await wait_until(pilot, lambda: _listed(picker))
        picker.query_one("#picker-search", Input).value = "of fire"
        assert await wait_until(
            pilot, lambda: picker.shown_ids() == ["choice-1", "choice-0"]
        )


async def test_a_search_matches_each_word_typed_in_any_order_as_the_desktop() -> None:
    # "fire pilum" is in no name as typed, but each word is in the first's.
    choices = [
        commands.Choice("Pilum of Fire", 0),
        commands.Choice("Ward against Heat", 1, search="a ward of fire"),
    ]
    step = Choose(
        "Pick", lambda: choices, lambda _value: None, kind=commands.PickerKind.RECORD
    )
    app: App[Any] = App()
    async with app.run_test(size=(140, 60)) as pilot:
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        assert await wait_until(pilot, lambda: _listed(picker))
        picker.query_one("#picker-search", Input).value = "fire pilum"
        assert await wait_until(pilot, lambda: picker.shown_ids() == ["choice-0"])


async def test_a_filters_drop_down_starts_on_its_own_words() -> None:
    labels = ("Ruler", "Liege", "Place", "Claimant", "Links")
    step = Choose(
        "Go To",
        lambda: [
            commands.Choice(f"{each} 0", each, facets=(("Named as", each),))
            for each in labels
        ],
        commands.Picked,
        filters=(cf.Facet("Named as", any_words="Any name"),),
        kind=commands.PickerKind.RECORD,
    )
    app: App[Any] = App()
    async with app.run_test(size=(140, 60)) as pilot:
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        assert await wait_until(pilot, lambda: _listed(picker))
        select = picker.query_one("#choose-filter-0", Select)
        assert select.prompt == "Any name"


async def test_f3_is_left_off_a_picker_it_would_add_nothing_to() -> None:
    # Flambeau's Puissant Perdo or Ignem, both in play: nothing to add.
    saga = _sample_saga_with_covenant()
    magus = next(c for c in saga.characters if c.type == "magus")
    magus.hermetic.house = "house_flambeau"
    step = worksheet_forms.add_house_virtue(saga, magus)
    assert isinstance(step, Choose) and step.others is not None
    app: App[Any] = App()
    async with app.run_test(size=(140, 60)) as pilot:
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        assert await wait_until(pilot, lambda: _listed(picker))
        assert "f3" not in picker.active_bindings
        assert not picker.query("#picker-books")
        # All in play, a spell list too says nothing of books out of play.
        spells = SpellChooserScreen(saga)
        app.push_screen(spells)
        assert await wait_until(
            pilot,
            lambda: (
                bool(spells.query("#spell-chooser-list")) and bool(spells.shown_ids())
            ),
        )
        assert "f3" not in spells.active_bindings
        books = spells.query("#picker-books")
        assert not books or not books.first().display


@pytest.mark.parametrize(
    ("side", "prompt"),
    [("Virtue", "Search Virtues…"), ("Flaw", "Search Flaws…")],
)
async def test_the_terminal_virtue_picker_searches_its_side_and_f3_shows_everything(
    side: str, prompt: str
) -> None:
    saga = _sample_saga_with_covenant()
    magus = next(c for c in saga.characters if c.type == "magus")
    add = virtue_forms.virtue_flaw_ops(saga, magus, side).add
    assert add is not None
    step = add()
    assert isinstance(step, Choose)
    app: App[Any] = App()
    async with app.run_test(size=(140, 60)) as pilot:
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        assert await wait_until(pilot, lambda: _listed(picker))
        assert picker.query_one("#picker-search", Input).placeholder == prompt
        f3 = picker.active_bindings.get("f3")
        assert f3 is not None and f3.binding.description == "Show everything"


async def test_a_devices_shape_and_material_field_opens_the_filtered_picker() -> None:
    form = FieldsDialog(
        "Add a Shape & Material bonus",
        terminal_fields(
            device_forms.bonus_fields(
                None, attunement=False, year=1220, season="Spring"
            )
        ),
    )
    app: App[Any] = App()
    async with app.run_test(size=(140, 60)) as pilot:
        app.push_screen(form)
        await pilot.pause()
        form.query_one("#fld-catalog", Button).press()
        assert await wait_until(pilot, lambda: isinstance(app.screen, ChooseScreen))
        picker = app.screen
        assert isinstance(picker, ChooseScreen)
        assert await wait_until(pilot, lambda: _listed(picker))
        assert picker.query_one("#picker-search", Input).placeholder == (
            "Search shapes and materials…"
        )
        total = _count(picker)[1]
        book = picker.query_one("#choose-filter-0", Select)
        assert str(book.prompt) == "Any Book"
        book.value = "Houses of Hermes: Mystery Cults"
        assert await wait_until(pilot, lambda: 0 < _count(picker)[0] < total)


async def test_the_shape_and_material_details_show_the_bonus_its_book_and_page() -> (
    None
):
    # Covenants p. 88: a Book, +6 to changing thoughts.
    step = device_forms.choose_shape_material()
    app: App[Any] = App()
    async with app.run_test(size=(140, 60)) as pilot:
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        assert await wait_until(pilot, lambda: _listed(picker))
        picker.query_one("#picker-search", Input).value = "changing thoughts"
        details = picker.query_one("#picker-details-text", Static)

        def shown() -> list[str]:
            return [
                " ".join(line.split()) for line in str(details.render()).split("\n")
            ]

        assert await wait_until(pilot, lambda: "+6 to changing thoughts" in shown())
        lines = shown()
        assert lines.index("Source: Covenants, p. 88") > lines.index(
            "+6 to changing thoughts"
        )


async def test_nothing_matching_says_what_to_do_in_the_terminal() -> None:
    # With books out of play, so F3 has spells to show.
    step = _add_a_spell(core_only=True)
    app: App[Any] = App()
    async with app.run_test(size=(140, 60)) as pilot:
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        assert await wait_until(pilot, lambda: _listed(picker))
        picker.query_one("#picker-search", Input).value = "no spell is called this"
        options = picker.query_one("#choose-list", OptionList)

        def said() -> str:
            return str(options.get_option_at_index(0).prompt)

        # Every filter at any: none to clear.
        assert await wait_until(
            pilot, lambda: said() == "Nothing matches: press F3 for Show everything."
        )
        assert _count(picker)[0] == 0
        picker.query_one("#choose-filter-1", Select).value = "Ignem"
        assert await wait_until(
            pilot,
            lambda: (
                said()
                == "Nothing matches: clear the filters or press F3 for Show everything."
            ),
        )
        # With everything shown, only the filters are left to clear.
        picker.action_toggle_other_books()
        assert await wait_until(pilot, lambda: said() == cf.NOTHING_MATCHES_ALL_SHOWN)


async def test_a_reversed_level_range_is_what_an_empty_picker_says() -> None:
    # With books out of play: F3 would mend nothing.
    step = _add_a_spell(core_only=True)
    app: App[Any] = App()
    async with app.run_test(size=(140, 60)) as pilot:
        picker = ChooseScreen(step, step.choices())
        app.push_screen(picker)
        assert await wait_until(pilot, lambda: _listed(picker))
        picker.query_one("#choose-filter-2-from", Input).value = "20"
        picker.query_one("#choose-filter-2-to", Input).value = "10"
        options = picker.query_one("#choose-list", OptionList)
        assert await wait_until(
            pilot,
            lambda: str(options.get_option_at_index(0).prompt) == cf.REVERSED_RANGE,
        )
