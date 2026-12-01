"""The terminal's page lists on the filter row: Saga Content's Spells, a
magus's Known Spells and the Armarium search, filter, count and clear as a
picker's row does, and the filters chosen (not the search) come back on a
fresh app, read again from the settings file. (A laboratory's Lab Texts:
test_lab_texts.py.)"""

from __future__ import annotations

from screen_helpers import (
    _open_section,
    _open_workspace,
    _sample_saga_with_covenant,
    _select,
    _select_character,
    _show_tab,
)
from support import wait_until
from textual.pilot import Pilot
from textual.widget import Widget
from textual.widgets import Button, Checkbox, Input, Select, Static

from ars_magica_manager import catalog, storage
from ars_magica_manager.models import Book, EnchantedDevice, KnownSpell, Saga
from ars_magica_manager.models.devices import INVESTED
from ars_magica_manager.tui.app import ArsMagicaManagerApp
from ars_magica_manager.tui.screens import SelectableList, SpellListView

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
        assert str(form.query_one("#label", Static).render()) == "Ignem"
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
