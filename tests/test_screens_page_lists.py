"""The terminal's page lists on the filter row: Saga Content's Spells and
Handouts, a magus's Known Spells, the Armarium and the Region's neighbours
search, filter, count and clear as a picker's row does, and the filters
chosen (not the search) come back on a fresh app, read again from the
settings file. (A laboratory's Lab Texts: test_lab_texts.py.)"""

from __future__ import annotations

import pytest
from screen_helpers import (
    _open_section,
    _open_workspace,
    _sample_saga_with_covenant,
    _select,
    _select_character,
    _show_tab,
)
from support import everything_saga, wait_until
from textual.pilot import Pilot
from textual.widget import Widget
from textual.widgets import (
    Button,
    Checkbox,
    Collapsible,
    Input,
    OptionList,
    Select,
    Static,
)

from ars_magica_manager import catalog, hosting, saga_index, settings, storage
from ars_magica_manager import catalog_filters as cf
from ars_magica_manager import page_lists as pls
from ars_magica_manager.models import (
    STORY_EVENT,
    Book,
    Covenant,
    CovenantDiaryEntry,
    EnchantedDevice,
    Handout,
    KnownSpell,
    Saga,
)
from ars_magica_manager.models.devices import INVESTED
from ars_magica_manager.tui.app import ArsMagicaManagerApp
from ars_magica_manager.tui.screens import (
    SelectableList,
    SpellListView,
    WorkspaceScreen,
)

#: The spells catalog's filters in bar order: Technique, Form, Level,
#: Type (Ritual or Formulaic), Book (catalog_filters).
FORM, TYPE, BOOK = 1, 3, 4


def _view(app: ArsMagicaManagerApp, name: str) -> Widget:
    """The workspace's sheet view of that name (None until drawn)."""
    return getattr(app.screen, name, None)  # pyright: ignore[reportReturnType]


def _count(view: Widget, prefix: str) -> tuple[int, int]:
    words = str(view.query_one(f"#{prefix}-count", Static).render())
    shown, total = words.replace(",", "").split(" of ")
    return int(shown), int(total)


async def _open_spells(pilot: Pilot[None], app: ArsMagicaManagerApp) -> SpellListView:
    await _open_workspace(pilot)
    await _select(pilot, app, ("saga_content",))
    assert await wait_until(pilot, lambda: _view(app, "_saga_content_view"))
    await _show_tab(pilot, app, "tab-content-spells")
    return app.screen.query_one(SpellListView)


async def test_saga_contents_spells_search_filter_count_and_clear() -> None:
    storage.save_saga(_sample_saga_with_covenant())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        view = await _open_spells(pilot, app)
        shown, total = _count(view, "spell")
        assert shown == total == len(view.shown) > 1000

        view.query_one("#spell-search", Input).value = "pilum palms"
        assert await wait_until(pilot, lambda: _count(view, "spell") == (1, total))
        assert [s.name for s in view.shown] == ["Pilum of Fire"]
        view.query_one("#spell-search", Input).value = ""

        form = view.query_one(f"#spell-filter-{FORM}", Select)
        assert str(form.prompt) == "Any Form"
        form.value = "Ignem"
        assert await wait_until(pilot, lambda: 0 < _count(view, "spell")[0] < total)
        assert {s.form for s in view.shown} == {"Ignem"}

        view.query_one("#spell-clear", Button).press()
        assert await wait_until(pilot, lambda: _count(view, "spell") == (total, total))
        assert form.is_blank()


async def test_show_everything_lists_the_spells_the_saga_leaves_out() -> None:
    saga = _sample_saga_with_covenant()
    saga.books_in_play = []
    storage.save_saga(saga)
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        view = await _open_spells(pilot, app)
        total = _count(view, "spell")[1]
        view.query_one("#spell-everything", Checkbox).value = True
        assert await wait_until(pilot, lambda: _count(view, "spell")[1] > total)


def _saved_spell_filters() -> dict[str, object]:
    return settings.load_settings()["page_filters"][pls.SAGA_CONTENT_SPELLS.key]


async def test_a_kept_book_only_show_everything_lists_waits_for_it() -> None:
    saga = _sample_saga_with_covenant()
    saga.books_in_play = []
    storage.save_saga(saga)
    settings.update_settings(
        page_filters={pls.SAGA_CONTENT_SPELLS.key: {cf.BOOK: "Covenants"}}
    )
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        view = await _open_spells(pilot, app)
        row = view.bar.row
        assert row.chosen[cf.BOOK] is None
        # Another filter changed meanwhile: the kept book is not let go.
        view.query_one(f"#spell-filter-{FORM}", Select).value = "Ignem"
        assert await wait_until(pilot, lambda: cf.FORM in _saved_spell_filters())
        assert _saved_spell_filters()[cf.BOOK] == "Covenants"
        everything = view.query_one("#spell-everything", Checkbox)
        everything.value = True
        assert await wait_until(pilot, lambda: row.chosen[cf.BOOK] == "Covenants")
        # Cleared, the book waits again, still kept.
        everything.value = False
        assert await wait_until(pilot, lambda: row.chosen[cf.BOOK] is None)
        await pilot.pause()
        assert _saved_spell_filters()[cf.BOOK] == "Covenants"
        everything.value = True
        assert await wait_until(pilot, lambda: row.chosen[cf.BOOK] == "Covenants")


async def test_clear_filters_lets_go_of_a_book_waiting_for_show_everything() -> None:
    saga = _sample_saga_with_covenant()
    saga.books_in_play = []
    storage.save_saga(saga)
    settings.update_settings(
        page_filters={pls.SAGA_CONTENT_SPELLS.key: {cf.BOOK: "Covenants"}}
    )
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        view = await _open_spells(pilot, app)
        view.query_one("#spell-clear", Button).press()
        assert await wait_until(pilot, lambda: cf.BOOK not in _saved_spell_filters())
        view.query_one("#spell-everything", Checkbox).value = True
        await pilot.pause()
        assert view.bar.row.chosen[cf.BOOK] is None


async def test_saga_contents_spell_filters_come_back_but_not_the_search() -> None:
    storage.save_saga(_sample_saga_with_covenant())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        view = await _open_spells(pilot, app)
        total = _count(view, "spell")[1]
        view.query_one(f"#spell-filter-{FORM}", Select).value = "Ignem"
        view.query_one(f"#spell-filter-{TYPE}", Select).value = "Ritual"
        view.query_one("#spell-search", Input).value = "ward"
        assert await wait_until(pilot, lambda: _count(view, "spell")[0] < total)

    again = ArsMagicaManagerApp()
    async with again.run_test(size=(140, 50)) as pilot:
        view = await _open_spells(pilot, again)
        form = view.query_one(f"#spell-filter-{FORM}", Select)
        assert form.value == "Ignem"
        # It shows it too, not "Any Form".
        label = form.query_one("#label", Static)
        assert await wait_until(
            pilot, lambda: label.render_line(0).text.strip() == "Ignem"
        )
        assert view.query_one(f"#spell-filter-{TYPE}", Select).value == "Ritual"
        assert view.query_one("#spell-search", Input).value == ""
        assert 0 < _count(view, "spell")[0] < total
        assert all(s.form == "Ignem" and s.ritual for s in view.shown)


def _magus_saga() -> Saga:
    """The sample saga, its magus knowing Pilum of Fire and Aegis of the
    Hearth beside Ball of Abysmal Flame."""
    saga = _sample_saga_with_covenant()
    by_name = {s.name: s for s in catalog.load_spell_catalog()}
    saga.characters[0].spells_known += [
        KnownSpell(spell_id=by_name[name].id)
        for name in ("Pilum of Fire", "Aegis of the Hearth")
    ]
    return saga


def _rows(view: Widget) -> int:
    rows = view.query_one("#known-spells-list", SelectableList)
    return sum(1 for index, _label in rows._rows if index is not None)  # pyright: ignore[reportPrivateUsage]


async def test_a_magus_known_spells_search_filter_count_and_clear() -> None:
    storage.save_saga(_magus_saga())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        await _select_character(pilot, app)
        await _open_section(pilot, app, "section-known-spells")
        view = _view(app, "_character_sheet_view")
        assert _count(view, "known-spell") == (3, 3) and _rows(view) == 3

        view.query_one("#known-spell-search", Input).value = "pilum"
        assert await wait_until(pilot, lambda: _count(view, "known-spell") == (1, 3))
        assert _rows(view) == 1
        view.query_one("#known-spell-search", Input).value = ""

        view.query_one(f"#known-spell-filter-{FORM}", Select).value = "Vim"
        assert await wait_until(pilot, lambda: _count(view, "known-spell") == (1, 3))
        view.query_one("#known-spell-clear", Button).press()
        assert await wait_until(pilot, lambda: _count(view, "known-spell") == (3, 3))
        assert _rows(view) == 3


async def test_find_clears_the_known_spells_filters_that_hide_its_spell() -> None:
    saga = _magus_saga()
    storage.save_saga(saga)
    pilum = next(
        e
        for e in saga_index.entries(saga)
        if e.name == "Pilum of Fire" and e.kind == "Spell"
    )
    assert pilum.spot is not None
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        await _select_character(pilot, app)
        await _open_section(pilot, app, "section-known-spells")
        view = _view(app, "_character_sheet_view")
        view.query_one(f"#known-spell-filter-{FORM}", Select).value = "Vim"
        view.query_one("#known-spell-search", Input).value = "aegis"
        assert await wait_until(pilot, lambda: _count(view, "known-spell") == (1, 3))
        workspace = app.screen
        assert isinstance(workspace, WorkspaceScreen)
        workspace.open_spot(pilum.ref, pilum.spot)
        rows = view.query_one("#known-spells-list", SelectableList)
        assert await wait_until(
            pilot, lambda: rows.chosen_text.startswith("Pilum of Fire")
        )
        # Chosen still once the cleared search and filters have been heard.
        await pilot.pause()
        assert rows.chosen_text.startswith("Pilum of Fire")
        assert _count(view, "known-spell") == (3, 3)
        assert view.query_one("#known-spell-search", Input).value == ""
        assert view.query_one(f"#known-spell-filter-{FORM}", Select).is_blank()


async def test_a_reversed_level_range_says_so_where_the_count_goes() -> None:
    storage.save_saga(_magus_saga())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        await _select_character(pilot, app)
        await _open_section(pilot, app, "section-known-spells")
        view = _view(app, "_character_sheet_view")
        count = view.query_one("#known-spell-count", Static)
        view.query_one("#known-spell-filter-2-from", Input).value = "20"
        view.query_one("#known-spell-filter-2-to", Input).value = "10"
        assert await wait_until(
            pilot,
            lambda: str(count.render()) == cf.REVERSED_RANGE,
        )
        assert _rows(view) == 0
        view.query_one("#known-spell-filter-2-to", Input).value = "100"
        assert await wait_until(pilot, lambda: _rows(view) > 0)


async def test_known_spells_filtered_to_nothing_say_nothing_matches() -> None:
    storage.save_saga(_magus_saga())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        await _select_character(pilot, app)
        await _open_section(pilot, app, "section-known-spells")
        view = _view(app, "_character_sheet_view")
        view.query_one("#known-spell-search", Input).value = "no spell is called this"
        rows = view.query_one("#known-spells-list", SelectableList)
        assert await wait_until(pilot, lambda: _count(view, "known-spell") == (0, 3))
        labels = [label for _index, label in rows._rows]  # pyright: ignore[reportPrivateUsage]
        assert labels == [f"[dim]{pls.NOTHING_MATCHES}[/]"]


async def test_the_details_clear_when_the_filters_hide_every_known_spell() -> None:
    storage.save_saga(_magus_saga())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        await _select_character(pilot, app)
        await _open_section(pilot, app, "section-known-spells")
        view = _view(app, "_character_sheet_view")
        info = view.query_one("#hermetic-info", Static)
        view.query_one("#known-spells-list", SelectableList).highlighted = 0

        def shows_a_spell() -> bool:
            return "Ball of Abysmal Flame" in str(info.render())

        assert await wait_until(pilot, shows_a_spell), str(info.render())
        view.query_one("#known-spell-search", Input).value = "no spell is called this"
        assert await wait_until(pilot, lambda: _count(view, "known-spell") == (0, 3))
        assert await wait_until(pilot, lambda: not shows_a_spell()), str(info.render())


async def test_the_details_stay_while_the_spell_shown_is_still_listed() -> None:
    storage.save_saga(_magus_saga())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        await _select_character(pilot, app)
        await _open_section(pilot, app, "section-known-spells")
        view = _view(app, "_character_sheet_view")
        info = view.query_one("#hermetic-info", Static)
        rows = view.query_one("#known-spells-list", SelectableList)
        rows.highlighted = 0
        assert await wait_until(
            pilot, lambda: "Ball of Abysmal Flame" in str(info.render())
        )
        search = view.query_one("#known-spell-search", Input)
        search.focus()
        search.value = "ball"
        assert await wait_until(pilot, lambda: _count(view, "known-spell") == (1, 3))
        await pilot.pause()
        assert "Ball of Abysmal Flame" in str(info.render()), str(info.render())
        assert rows.chosen_text == "Ball of Abysmal Flame"


async def test_a_magus_known_spell_filters_fit_a_120_column_terminal() -> None:
    # The sheet beside the tree leaves the row about 80 columns, and Book,
    # the last drop-down, ran past its edge ("Any B").
    storage.save_saga(_magus_saga())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(120, 45)) as pilot:
        await _select_character(pilot, app)
        await _open_section(pilot, app, "section-known-spells")
        view = _view(app, "_character_sheet_view")
        row = view.query_one("#known-spell-filters")
        await pilot.pause()
        book = view.query_one(f"#known-spell-filter-{BOOK}", Select)
        assert book.region.right <= row.content_region.right
        assert book.region.width >= len("Any Book") + 2


async def test_any_technique_is_shown_whole_in_a_120_column_terminal() -> None:
    storage.save_saga(_magus_saga())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(120, 45)) as pilot:
        await _select_character(pilot, app)
        await _open_section(pilot, app, "section-known-spells")
        view = _view(app, "_character_sheet_view")
        await pilot.pause()
        technique = view.query_one("#known-spell-filter-0", Select)
        label = technique.query_one("#label", Static)
        assert str(label.render()) == "Any Technique"
        assert label.region.width >= len("Any Technique")


async def test_the_level_boxes_hold_from_and_100_in_a_120_column_terminal() -> None:
    storage.save_saga(_magus_saga())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(120, 45)) as pilot:
        await _select_character(pilot, app)
        await _open_section(pilot, app, "section-known-spells")
        view = _view(app, "_character_sheet_view")
        await pilot.pause()
        boxes = list(view.query(".filter-controls Input").results(Input))
        assert [box.placeholder for box in boxes] == ["from", "to"]
        assert all(box.content_region.width >= len("from") for box in boxes)


async def test_a_spell_learnt_offers_its_form_on_the_filter_row() -> None:
    storage.save_saga(_magus_saga())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        await _select_character(pilot, app)
        await _open_section(pilot, app, "section-known-spells")
        view = _view(app, "_character_sheet_view")
        form = view.query_one(f"#known-spell-filter-{FORM}", Select)
        assert ("Corpus", "Corpus") not in form._options  # pyright: ignore[reportPrivateUsage]
        corpus = next(s for s in catalog.load_spell_catalog() if s.form == "Corpus")
        magus = view.character  # pyright: ignore[reportAttributeAccessIssue]
        magus.spells_known.append(KnownSpell(spell_id=corpus.id))
        view.refresh_section("section-known-spells")  # pyright: ignore[reportAttributeAccessIssue]
        await pilot.pause()
        assert ("Corpus", "Corpus") in form._options  # pyright: ignore[reportPrivateUsage]
        assert _count(view, "known-spell") == (4, 4)


#: The stores' filters in bar order: Holder, Type (page_lists).
STORE_HOLDER, STORE_TYPE = 0, 1


def _store_saga() -> Saga:
    """The sample saga with a covenant's Tractatus and a book no one holds."""
    saga = _sample_saga_with_covenant()
    covenant = saga.covenants[0].id
    saga.books += [
        Book(
            id="b-held",
            name="Quires Held",
            type="Tractatus",
            owner_kind="covenant",
            owner_id=covenant,
        ),
        Book(id="b-lost", name="Quires Lost", type="Art Summa"),
    ]
    return saga


async def _open_store(
    pilot: Pilot[None], app: ArsMagicaManagerApp, store: str = "armarium"
) -> Widget:
    await _open_workspace(pilot)
    await _select(pilot, app, (store,))
    assert await wait_until(pilot, lambda: _view(app, "_store_view"))
    view = _view(app, "_store_view")
    assert await wait_until(pilot, lambda: bool(view.query("#store-count")))
    return view


async def test_the_armarium_search_filter_count_and_clear() -> None:
    storage.save_saga(_store_saga())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        view = await _open_store(pilot, app)
        total = len(view.shown)  # pyright: ignore[reportAttributeAccessIssue]
        assert _count(view, "store") == (total, total)
        assert view.query_one("#store-search", Input).placeholder == "Search books…"

        view.query_one("#store-search", Input).value = "quires lost"
        assert await wait_until(pilot, lambda: _count(view, "store") == (1, total))
        assert [b.name for b in view.shown] == ["Quires Lost"]  # pyright: ignore[reportAttributeAccessIssue]
        view.query_one("#store-search", Input).value = ""

        holder = view.query_one(f"#store-filter-{STORE_HOLDER}", Select)
        assert str(holder.prompt) == "Any holder"
        assert str(view.query_one(f"#store-filter-{STORE_TYPE}", Select).prompt) == (
            "Any type"
        )
        holder.value = "Unassigned"
        assert await wait_until(pilot, lambda: _count(view, "store")[0] < total)
        assert "Quires Lost" in [b.name for b in view.shown]  # pyright: ignore[reportAttributeAccessIssue]
        assert "Quires Held" not in [b.name for b in view.shown]  # pyright: ignore[reportAttributeAccessIssue]

        view.query_one("#store-clear", Button).press()
        assert await wait_until(pilot, lambda: _count(view, "store") == (total, total))
        assert holder.is_blank()


def _offered(select: Select[str]) -> list[tuple[str, str]]:
    """A drop-down's choices as (words, value), its blank left out."""
    return [
        (str(words), value)
        for words, value in select._options  # pyright: ignore[reportPrivateUsage]
        if isinstance(value, str)
    ]


async def test_two_same_named_holders_are_two_choices_each_keeping_its_own() -> None:
    saga = _store_saga()
    first = saga.covenants[0]
    twin = Covenant(id="twin", saga_id=saga.id, name=first.name)
    saga.covenants.append(twin)
    saga.books.append(
        Book(
            id="b-twin",
            name="Quires of the Twin",
            type="Tractatus",
            owner_kind="covenant",
            owner_id=twin.id,
        )
    )
    storage.save_saga(saga)
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        view = await _open_store(pilot, app)
        holder = view.query_one(f"#store-filter-{STORE_HOLDER}", Select)
        same = [o for o in _offered(holder) if first.name in o[0]]
        assert same == [
            (f"Covenant: {first.name} (1)", f"covenant:{first.id}"),
            (f"Covenant: {first.name} (2)", "covenant:twin"),
        ]
        holder.value = "covenant:twin"
        assert await wait_until(pilot, lambda: _count(view, "store")[0] == 1)
        assert [b.name for b in view.shown] == ["Quires of the Twin"]  # pyright: ignore[reportAttributeAccessIssue]


async def test_a_long_holder_is_cut_in_the_middle_keeping_its_number() -> None:
    saga = _store_saga()
    first = saga.covenants[0]
    first.name = "Rabenstein"
    saga.covenants.append(Covenant(id="twin", saga_id=saga.id, name=first.name))
    saga.books.append(
        Book(
            id="b-twin",
            name="Twin",
            type="Tractatus",
            owner_kind="covenant",
            owner_id="twin",
        )
    )
    storage.save_saga(saga)
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(120, 45)) as pilot:
        view = await _open_store(pilot, app)
        holder = view.query_one(f"#store-filter-{STORE_HOLDER}", Select)
        holder.value = "covenant:twin"
        label = holder.query_one("#label", Static)

        def drawn() -> str:
            return label.render_line(0).text.rstrip()

        assert await wait_until(pilot, lambda: drawn().endswith("(2)"))
        assert drawn().startswith("Cov") and "…" in drawn()
        # The open list keeps each holder whole.
        overlay = holder.query_one(OptionList)
        whole = [
            str(overlay.get_option_at_index(i).prompt)
            for i in range(overlay.option_count)
        ]
        assert "Covenant: Rabenstein (2)" in whole


async def test_the_custodia_type_filter_picks_talismans_by_the_columns_word() -> None:
    saga = _store_saga()
    saga.enchanted_devices += [
        EnchantedDevice(id="d-ring", name="Ring", type=INVESTED, talisman=True),
        EnchantedDevice(id="d-staff", name="Staff", type=INVESTED),
    ]
    storage.save_saga(saga)
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        view = await _open_store(pilot, app, "custodia")
        total = len(view.shown)  # pyright: ignore[reportAttributeAccessIssue]
        # Read from the record, not the row's words.
        talismans = [
            d.name for d in saga.enchanted_devices if d.talisman and d.type == INVESTED
        ]
        assert talismans[-1] == "Ring" and "Staff" not in talismans
        kind = view.query_one(f"#store-filter-{STORE_TYPE}", Select)
        kind.value = "Talisman"
        assert await wait_until(
            pilot, lambda: _count(view, "store") == (len(talismans), total)
        )
        assert [d.name for d in view.shown] == talismans  # pyright: ignore[reportAttributeAccessIssue]


async def test_a_search_hiding_the_chosen_book_moves_the_details_on() -> None:
    storage.save_saga(_store_saga())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        view = await _open_store(pilot, app)
        assert view.choose("b-lost")  # pyright: ignore[reportAttributeAccessIssue]
        details = view.query_one("#store-details", Static)
        assert await wait_until(pilot, lambda: "Quires Lost" in str(details.render()))
        view.query_one("#store-search", Input).value = "quires held"
        assert await wait_until(pilot, lambda: _count(view, "store")[0] == 1)
        # The details follow the row chosen now.
        assert await wait_until(pilot, lambda: "Quires Held" in str(details.render()))
        assert "Quires Lost" not in str(details.render())


async def test_slash_on_the_armarium_moves_to_its_search() -> None:
    storage.save_saga(_store_saga())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        view = await _open_store(pilot, app)
        await pilot.press("slash")
        search = view.query_one("#store-search", Input)
        assert await wait_until(pilot, lambda: search.has_focus)


async def test_the_armarium_filters_come_back_and_find_clears_them() -> None:
    storage.save_saga(_store_saga())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        view = await _open_store(pilot, app)
        total = len(view.shown)  # pyright: ignore[reportAttributeAccessIssue]
        view.query_one(f"#store-filter-{STORE_TYPE}", Select).value = "Tractatus"
        assert await wait_until(pilot, lambda: _count(view, "store")[0] < total)

    again = ArsMagicaManagerApp()
    async with again.run_test(size=(140, 50)) as pilot:
        view = await _open_store(pilot, again)
        assert (
            view.query_one(f"#store-filter-{STORE_TYPE}", Select).value == "Tractatus"
        )
        assert {b.type for b in view.shown} == {"Tractatus"}  # pyright: ignore[reportAttributeAccessIssue]
        # Find's book that the filter hides: the filter is let go.
        assert view.choose("b-lost")  # pyright: ignore[reportAttributeAccessIssue]
        assert _count(view, "store")[0] == total
        assert view.query_one(f"#store-filter-{STORE_TYPE}", Select).is_blank()


#: The Region's filters in bar order: Tribunal, Region, Kind (page_lists).
REGION, KIND = 1, 2


def _lines(view: Widget, list_id: str) -> list[str]:
    rows = view.query_one(f"#{list_id}", SelectableList)
    return [str(label) for _index, label in rows._rows]  # pyright: ignore[reportPrivateUsage]


async def _open_region(pilot: Pilot[None], app: ArsMagicaManagerApp) -> Widget:
    await _open_workspace(pilot)
    await _select(pilot, app, ("region",))
    assert await wait_until(pilot, lambda: _view(app, "_region_sheet_view"))
    return _view(app, "_region_sheet_view")


async def test_the_region_s_bar_narrows_its_lists_and_its_filters_come_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    storage.save_saga(everything_saga())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 60)) as pilot:
        view = await _open_region(pilot, app)
        shown, total = _count(view, "region")
        assert shown == total > 1
        kind = view.query_one(f"#region-filter-{KIND}", Select)
        assert str(kind.prompt) == "Any kind"
        # The saga's one region offers no choice (Facet.shows): hidden.
        assert not view.query_one(f"#region-filter-{REGION}", Select).display
        kind.value = "Town"
        assert await wait_until(pilot, lambda: _count(view, "region") == (1, total))
        assert any("Soest" in line for line in _lines(view, "region-lords-list"))
        assert not any(
            "Gottfried" in line for line in _lines(view, "region-lords-list")
        )
        title = view.query_one("#section-region-lords", Collapsible).title
        assert "(1 of 2)" in str(title)

        view.query_one("#region-clear", Button).press()
        assert await wait_until(pilot, lambda: _count(view, "region") == (total, total))
        view.query_one("#region-search", Input).value = "gott"
        assert await wait_until(pilot, lambda: _count(view, "region") == (1, total))
        assert not any("Soest" in line for line in _lines(view, "region-lords-list"))
        view.query_one("#region-search", Input).value = ""
        kind.value = "Town"
        assert await wait_until(pilot, lambda: _count(view, "region") == (1, total))

    # A fresh launch: the Kind chosen comes back from the settings file.
    monkeypatch.setattr(pls, "_CHOSEN", {})
    again = ArsMagicaManagerApp()
    async with again.run_test(size=(140, 60)) as pilot:
        view = await _open_region(pilot, again)
        assert view.query_one(f"#region-filter-{KIND}", Select).value == "Town"
        assert _count(view, "region") == (1, total)
        assert not any(
            "Gottfried" in line for line in _lines(view, "region-lords-list")
        )


@pytest.mark.parametrize("hosted", [False, True])
async def test_the_region_drawn_again_keeps_its_search_and_filters(
    monkeypatch: pytest.MonkeyPatch, hosted: bool
) -> None:
    # The sheet built again (left and opened again) starts its bar from
    # what the core has the lists narrowed to, the words typed too, not
    # from the settings file (which a copy hosted for a player never reads).
    if hosted:
        monkeypatch.setenv(hosting.TRANSPORT_VAR, "web")
    storage.save_saga(everything_saga())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 60)) as pilot:
        view = await _open_region(pilot, app)
        total = _count(view, "region")[1]
        view.query_one(f"#region-filter-{KIND}", Select).value = "Town"
        view.query_one("#region-search", Input).value = "soest"
        assert await wait_until(pilot, lambda: _count(view, "region") == (1, total))

        before = view
        await _select(pilot, app, ("saga_content",))
        assert await wait_until(pilot, lambda: _view(app, "_saga_content_view"))
        await _select(pilot, app, ("region",))
        assert await wait_until(
            pilot, lambda: _view(app, "_region_sheet_view") not in (None, before)
        )
        view = _view(app, "_region_sheet_view")
        assert await wait_until(pilot, lambda: _count(view, "region") == (1, total))
        assert view.query_one("#region-search", Input).value == "soest"
        assert view.query_one(f"#region-filter-{KIND}", Select).value == "Town"


async def test_one_neighbour_edit_redraws_each_group_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    storage.save_saga(everything_saga())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 60)) as pilot:
        view = await _open_region(pilot, app)
        drawn: dict[str, int] = {}
        set_rows = SelectableList.set_rows

        def counting(rows: SelectableList, *args: object, **kwargs: object) -> None:
            drawn[str(rows.id)] = drawn.get(str(rows.id), 0) + 1
            set_rows(rows, *args, **kwargs)  # pyright: ignore[reportArgumentType]

        monkeypatch.setattr(SelectableList, "set_rows", counting)
        # What a neighbour's Edit refreshes when it is saved.
        view.refresh_section("section-region-lords")  # pyright: ignore[reportAttributeAccessIssue]
        groups = {k: n for k, n in drawn.items() if k.startswith("region-")}
        assert groups and all(n == 1 for n in groups.values()), groups


async def test_slash_on_the_region_goes_to_its_search() -> None:
    storage.save_saga(everything_saga())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 60)) as pilot:
        view = await _open_region(pilot, app)
        view.query_one("#region-lords-list", SelectableList).focus()
        await pilot.press("slash")
        assert await wait_until(
            pilot, lambda: getattr(app.focused, "id", None) == "region-search"
        )


def _handouts_saga(stories: int) -> Saga:
    """A saga with a Handout of no Story and one for each of `stories`
    Stories (the first The Black Tower)."""
    saga = _sample_saga_with_covenant()
    names = [
        ("st1", "The Black Tower", "Of the tower"),
        ("st2", "The Drowned Mill", "Of the mill"),
    ]
    saga.handouts = [Handout("h0", title="Of nothing")]
    for story_id, name, title in names[:stories]:
        saga.covenants[0].diary.append(
            CovenantDiaryEntry(
                1220, name=name, category=STORY_EVENT, status="Open", id=story_id
            )
        )
        saga.handouts.append(Handout(f"h-{story_id}", title=title, story_id=story_id))
    return saga


async def test_the_handouts_bar_hides_a_story_filter_with_one_story() -> None:
    storage.save_saga(_handouts_saga(stories=1))
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        await _open_workspace(pilot)
        await _select(pilot, app, ("saga_content",))
        assert await wait_until(pilot, lambda: _view(app, "_saga_content_view"))
        view = _view(app, "_saga_content_view")
        await _show_tab(pilot, app, "tab-content-handouts")
        assert _count(view, "handout") == (2, 2)
        assert not view.query_one("#handout-filter-0", Select).display
        assert not view.query_one("#handout-clear", Button).display


async def test_the_handouts_bar_searches_clears_and_its_story_comes_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    storage.save_saga(_handouts_saga(stories=2))
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        await _open_workspace(pilot)
        await _select(pilot, app, ("saga_content",))
        assert await wait_until(pilot, lambda: _view(app, "_saga_content_view"))
        view = _view(app, "_saga_content_view")
        await _show_tab(pilot, app, "tab-content-handouts")
        assert _count(view, "handout") == (3, 3)
        assert view.query_one("#handout-filter-0", Select).display
        view.query_one("#handout-search", Input).value = "nothing"
        assert await wait_until(pilot, lambda: _count(view, "handout") == (1, 3))
        assert any(
            "Of nothing" in line for line in _lines(view, "content-handouts-list")
        )
        view.query_one("#handout-search", Input).value = ""
        view.query_one("#handout-filter-0", Select).value = "st1"
        assert await wait_until(pilot, lambda: _count(view, "handout") == (1, 3))
        view.query_one("#handout-clear", Button).press()
        assert await wait_until(pilot, lambda: _count(view, "handout") == (3, 3))
        view.query_one("#handout-filter-0", Select).value = "st1"
        assert await wait_until(pilot, lambda: _count(view, "handout") == (1, 3))

    monkeypatch.setattr(pls, "_CHOSEN", {})
    again = ArsMagicaManagerApp()
    async with again.run_test(size=(140, 50)) as pilot:
        await _open_workspace(pilot)
        await _select(pilot, again, ("saga_content",))
        assert await wait_until(pilot, lambda: _view(again, "_saga_content_view"))
        view = _view(again, "_saga_content_view")
        await _show_tab(pilot, again, "tab-content-handouts")
        assert view.query_one("#handout-filter-0", Select).value == "st1"
        assert _count(view, "handout") == (1, 3)
        lines = _lines(view, "content-handouts-list")
        assert any("Of the tower" in line for line in lines)
        assert not any("Of nothing" in line for line in lines)


async def test_two_same_named_stories_are_two_choices_each_keeping_its_own() -> None:
    saga = _sample_saga_with_covenant()
    saga.covenants[0].diary.append(
        CovenantDiaryEntry(
            1220, name="The Black Tower", category=STORY_EVENT, status="Open", id="st1"
        )
    )
    saga.covenants.append(Covenant(id="crintera", saga_id=saga.id, name="Crintera"))
    saga.covenants[1].diary.append(
        CovenantDiaryEntry(
            1220, name="The Black Tower", category=STORY_EVENT, status="Open", id="st2"
        )
    )
    saga.handouts = [
        Handout("h1", title="Of the first tower", story_id="st1"),
        Handout("h2", title="Of Crintera's tower", story_id="st2"),
    ]
    storage.save_saga(saga)
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        await _open_workspace(pilot)
        await _select(pilot, app, ("saga_content",))
        assert await wait_until(pilot, lambda: _view(app, "_saga_content_view"))
        view = _view(app, "_saga_content_view")
        await _show_tab(pilot, app, "tab-content-handouts")
        story = view.query_one("#handout-filter-0", Select)
        assert _offered(story) == [
            ("The Black Tower (Crintera)", "st2"),
            (f"The Black Tower ({saga.covenants[0].name})", "st1"),
        ]
        story.value = "st2"
        assert await wait_until(pilot, lambda: _count(view, "handout") == (1, 2))
        assert any(
            "Of Crintera's tower" in line
            for line in _lines(view, "content-handouts-list")
        )


async def test_the_first_handout_written_brings_its_bar_and_slash_finds_it() -> None:
    storage.save_saga(_sample_saga_with_covenant())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        await _open_workspace(pilot)
        await _select(pilot, app, ("saga_content",))
        assert await wait_until(pilot, lambda: _view(app, "_saga_content_view"))
        view = _view(app, "_saga_content_view")
        await _show_tab(pilot, app, "tab-content-handouts")
        view.saga.handouts.append(Handout("h1", title="Of nothing"))  # pyright: ignore[reportAttributeAccessIssue]
        view.refresh_section("section-handouts")  # pyright: ignore[reportAttributeAccessIssue]
        assert await wait_until(pilot, lambda: _count(view, "handout") == (1, 1))
        view.query_one("#content-handouts-list", SelectableList).focus()
        await pilot.press("slash")
        assert await wait_until(
            pilot, lambda: getattr(app.focused, "id", None) == "handout-search"
        )


async def test_a_magus_known_spell_filters_come_back_but_not_the_search() -> None:
    storage.save_saga(_magus_saga())
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(140, 50)) as pilot:
        await _select_character(pilot, app)
        await _open_section(pilot, app, "section-known-spells")
        view = _view(app, "_character_sheet_view")
        view.query_one(f"#known-spell-filter-{TYPE}", Select).value = "Ritual"
        view.query_one("#known-spell-search", Input).value = "aegis"
        assert await wait_until(pilot, lambda: _count(view, "known-spell") == (1, 3))

    again = ArsMagicaManagerApp()
    async with again.run_test(size=(140, 50)) as pilot:
        await _select_character(pilot, again)
        await _open_section(pilot, again, "section-known-spells")
        view = _view(again, "_character_sheet_view")
        assert view.query_one(f"#known-spell-filter-{TYPE}", Select).value == "Ritual"
        assert view.query_one("#known-spell-search", Input).value == ""
        assert _count(view, "known-spell") == (1, 3) and _rows(view) == 1
