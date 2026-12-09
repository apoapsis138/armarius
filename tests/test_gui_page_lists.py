"""The desktop's page lists on the filter bar: Saga Content's Spells, a
character's Spells, a laboratory's Lab Texts, the Armarium and the
Custodia search, filter, count and clear like a picker, and
the filters chosen (not the search) come back on a fresh page, read again
from the settings file."""

from __future__ import annotations

import os
import re

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QLabel,
    QPushButton,
    QTableView,
    QWidget,
)
from sagas import _sample_saga_with_covenant
from support import everything_saga

from ars_magica_manager import (
    artwork,
    catalog,
    neighbours,
    saga_index,
    settings,
    stores,
    stories,
    story_filter,
    viewing,
)
from ars_magica_manager import catalog_filters as cf
from ars_magica_manager import page_lists as pls
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.filter_bar import FilterBar
from ars_magica_manager.gui.laboratory import LaboratoryPage
from ars_magica_manager.gui.pages import region_chapter, story_list_part, symbol_label
from ars_magica_manager.gui.saga_content import SagaContentPage
from ars_magica_manager.gui.stores import StorePage
from ars_magica_manager.gui.themes import SCRIPTORUM, Palette
from ars_magica_manager.gui.widgets import ClickableCard
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import (
    Book,
    Covenant,
    EnchantedDevice,
    KnownSpell,
    Laboratory,
    Neighbour,
    Saga,
)
from ars_magica_manager.models.devices import INVESTED


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _spells_page(saga: Saga, p: Palette) -> SagaContentPage:
    """Saga Content open at its Spells (each chapter is built when turned to)."""
    page = SagaContentPage(saga, p)
    page.codex.open_chapter("Spells")
    return page


def _lab_stores_page(saga: Saga, lab: Laboratory, p: Palette) -> LaboratoryPage:
    """A laboratory open at its Stores, where its Lab Texts are."""
    page = LaboratoryPage(saga, lab, p)
    page.codex.open_chapter("Stores")
    return page


def _store_page(saga: Saga, store: stores.Store, p: Palette) -> StorePage:
    """A store's page with its one chapter built, as when shown."""
    page = StorePage(saga, store, p)
    page.codex.settle()
    return page


def _count(bar: FilterBar) -> tuple[int, int]:
    shown, total = bar.count.text().replace(",", "").split(" of ")
    return int(shown), int(total)


def _form(bar: FilterBar) -> QComboBox:
    form = bar.controls[cf.FORM]
    assert isinstance(form, QComboBox)
    return form


def _type_chip(bar: FilterBar, words: str) -> QPushButton:
    """The Type filter's chip of that name (Ritual or Formulaic)."""
    chips = bar.controls[cf.TYPE].findChildren(QPushButton)
    return next(chip for chip in chips if chip.text() == words)


@pytest.mark.usefixtures("app")
def test_saga_contents_spells_search_filter_count_and_clear() -> None:
    page = _spells_page(_sample_saga_with_covenant(), SCRIPTORUM)
    bar = page.spell_bar
    assert bar.search.placeholderText() == "Search spells…"
    shown, total = _count(bar)
    assert shown == total == page.spell_model.rowCount() > 1000

    bar.search.setText("pilum palms")
    assert [s.name for s in page.shown_spells] == ["Pilum of Fire"]
    assert _count(bar) == (1, total)
    bar.search.setText("")

    form = _form(bar)
    assert form.currentText() == "Any Form"
    form.setCurrentIndex(form.findData("Ignem"))
    ignem = _count(bar)[0]
    assert 0 < ignem < total and page.spell_model.rowCount() == ignem
    assert {s.form for s in page.shown_spells} == {"Ignem"}

    bar.clear.click()
    assert _count(bar) == (total, total)
    assert form.currentText() == "Any Form"


@pytest.mark.usefixtures("app")
def test_a_reversed_level_range_says_so_where_the_count_goes() -> None:
    page = _spells_page(_sample_saga_with_covenant(), SCRIPTORUM)
    bar = page.spell_bar
    total = _count(bar)[1]
    low, high = bar.controls[cf.LEVEL]
    low.setValue(20)
    high.setValue(10)
    assert bar.count.text() == cf.REVERSED_RANGE
    assert page.spell_model.rowCount() == 0
    high.setValue(30)
    assert 0 < _count(bar)[0] < total


@pytest.mark.usefixtures("app")
def test_saga_contents_show_everything_lists_the_spells_left_out() -> None:
    saga = _sample_saga_with_covenant()
    saga.books_in_play = []
    page = _spells_page(saga, SCRIPTORUM)
    shown, total = _count(page.spell_bar)
    assert shown == total
    page.spell_everything.setChecked(True)
    more, every = _count(page.spell_bar)
    assert more == every > total
    sources = [
        page.spell_model.item(row, 5).text()
        for row in range(page.spell_model.rowCount())
    ]
    assert any("book not in play" in source for source in sources)


@pytest.mark.usefixtures("app")
def test_a_kept_book_only_show_everything_lists_waits_for_it() -> None:
    saga = _sample_saga_with_covenant()
    saga.books_in_play = []
    kept = {pls.SAGA_CONTENT_SPELLS.key: {cf.BOOK: "Covenants"}}
    settings.update_settings(page_filters=kept)
    page = _spells_page(saga, SCRIPTORUM)
    bar = page.spell_bar
    assert bar.wanted()[cf.BOOK] is None
    # Another filter changed meanwhile: the kept book is not let go.
    _form(bar).setCurrentIndex(_form(bar).findData("Ignem"))
    saved = settings.load_settings()["page_filters"][pls.SAGA_CONTENT_SPELLS.key]
    assert saved == {cf.BOOK: "Covenants", cf.FORM: "Ignem"}
    page.spell_everything.setChecked(True)
    assert bar.wanted()[cf.BOOK] == "Covenants"
    assert page.shown_spells
    # Cleared, the book waits again, still kept.
    page.spell_everything.setChecked(False)
    assert bar.wanted()[cf.BOOK] is None
    saved = settings.load_settings()["page_filters"][pls.SAGA_CONTENT_SPELLS.key]
    assert saved[cf.BOOK] == "Covenants"
    page.spell_everything.setChecked(True)
    assert bar.wanted()[cf.BOOK] == "Covenants"


@pytest.mark.usefixtures("app")
def test_clear_filters_lets_go_of_a_book_waiting_for_show_everything() -> None:
    saga = _sample_saga_with_covenant()
    saga.books_in_play = []
    kept = {pls.SAGA_CONTENT_SPELLS.key: {cf.BOOK: "Covenants"}}
    settings.update_settings(page_filters=kept)
    page = _spells_page(saga, SCRIPTORUM)
    page.spell_bar.clear.click()
    saved = settings.load_settings()["page_filters"][pls.SAGA_CONTENT_SPELLS.key]
    assert cf.BOOK not in saved
    page.spell_everything.setChecked(True)
    assert page.spell_bar.wanted()[cf.BOOK] is None


@pytest.mark.usefixtures("app")
def test_saga_contents_spell_filters_come_back_but_not_the_search() -> None:
    saga = _sample_saga_with_covenant()
    page = _spells_page(saga, SCRIPTORUM)
    bar = page.spell_bar
    total = _count(bar)[1]
    form = _form(bar)
    form.setCurrentIndex(form.findData("Ignem"))
    _type_chip(bar, cf.RITUAL).click()
    bar.search.setText("ward")
    page.deleteLater()

    again = _spells_page(saga, SCRIPTORUM)
    bar = again.spell_bar
    assert _form(bar).currentData() == "Ignem"
    assert bar.wanted()[cf.TYPE] == cf.RITUAL
    assert bar.search.text() == ""
    assert 0 < _count(bar)[0] < total
    assert all(s.form == "Ignem" and s.ritual for s in again.shown_spells)


@pytest.mark.usefixtures("app")
def test_a_squeezed_filter_bar_keeps_the_type_chips_whole_words() -> None:
    # Saga Content's list beside the Inspector at 1366 wide left the bar
    # about 760 pixels. The drop-downs and level boxes give up width; the
    # Type chips keep their words ("Ritual", not "Ritua").
    page = _spells_page(_sample_saga_with_covenant(), SCRIPTORUM)
    page.show()
    page.spell_bar.setFixedWidth(760)
    QApplication.processEvents()
    chips = [_type_chip(page.spell_bar, words) for words in (cf.RITUAL, cf.FORMULAIC)]
    cut = [chip.text() for chip in chips if chip.width() < chip.sizeHint().width()]
    assert not cut, cut
    page.close()


def _magus_saga() -> Saga:
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    by_name = {s.name: s for s in catalog.load_spell_catalog()}
    magus.spells_known += [
        KnownSpell(spell_id=by_name[name].id)
        for name in ("Pilum of Fire", "Aegis of the Hearth")
    ]
    return saga


def _sheet(saga: Saga) -> CharacterSheet:
    window = MainWindow(saga_ids=[])
    window.load(saga)
    window.show_character(saga.characters[0].id)
    sheet = window.sheet_area.findChild(CharacterSheet)
    assert sheet is not None
    sheet.window_ = window  # pyright: ignore[reportAttributeAccessIssue]
    sheet.open_chapter("Hermetic Magic")  # the Known Spells' chapter
    return sheet


@pytest.mark.usefixtures("app")
def test_a_characters_spells_search_filter_count_and_clear() -> None:
    sheet = _sheet(_magus_saga())
    bar = sheet.spell_bar
    rows = sheet.spell_view.model().rowCount
    assert bar.search.placeholderText() == "Search spells…"
    assert _count(bar) == (3, 3) and rows() == 3

    bar.search.setText("pilum")
    assert _count(bar) == (1, 3) and rows() == 1
    bar.search.setText("")

    # A magus's few Forms are chips: Ignem (Ball of Abysmal Flame and
    # Pilum of Fire), then Vim (Aegis of the Hearth).
    chips = bar.controls[cf.FORM].findChildren(QPushButton)
    next(chip for chip in chips if chip.text() == "Ignem").click()
    assert _count(bar) == (2, 3) and rows() == 2
    chips = bar.controls[cf.FORM].findChildren(QPushButton)
    next(chip for chip in chips if chip.text() == "Vim").click()
    assert _count(bar) == (1, 3) and rows() == 1
    bar.clear.click()
    assert _count(bar) == (3, 3) and rows() == 3


@pytest.mark.usefixtures("app")
def test_a_characters_spell_filters_come_back_but_not_the_search() -> None:
    saga = _magus_saga()
    sheet = _sheet(saga)
    _type_chip(sheet.spell_bar, cf.RITUAL).click()
    sheet.spell_bar.search.setText("aegis")

    again = _sheet(saga)
    bar = again.spell_bar
    assert bar.wanted()[cf.TYPE] == cf.RITUAL
    assert bar.search.text() == ""
    assert _count(bar) == (1, 3)
    assert again.spell_view.model().rowCount() == 1


@pytest.mark.usefixtures("app")
def test_find_clears_the_known_spells_filters_that_hide_its_spell() -> None:
    saga = _magus_saga()
    sheet = _sheet(saga)
    window: MainWindow = sheet.window_  # pyright: ignore[reportAttributeAccessIssue]
    _pick(sheet.spell_bar, cf.FORM, "Vim")
    sheet.spell_bar.search.setText("aegis")
    pilum = next(
        e
        for e in saga_index.entries(saga)
        if e.name == "Pilum of Fire" and e.kind == "Spell"
    )
    window.open_entry(pilum)
    page = window.page()
    assert isinstance(page, CharacterSheet)
    bar = page.spell_bar
    assert not bar.narrowed() and bar.search.text() == ""
    chosen = page.spell_view.selectionModel().selectedRows()
    assert [row.data() for row in chosen] == ["Pilum of Fire"]


@pytest.mark.usefixtures("app")
def test_known_spells_say_nothing_matches_when_the_filters_hide_every_spell() -> None:
    sheet = _sheet(_magus_saga())
    sheet.spell_bar.search.setText("no spell is called this")
    assert sheet.spell_view.model().rowCount() == 0
    assert sheet.spell_empty.isVisibleTo(sheet.spell_view.parentWidget())
    # Only the search hides them: no filter to clear.
    assert sheet.spell_empty.text() == "Nothing matches."
    _pick(sheet.spell_bar, cf.FORM, "Vim")
    assert sheet.spell_empty.text() == "Nothing matches: clear the filters."
    sheet.spell_bar.search.setText("")
    sheet.spell_bar.clear.click()
    assert not sheet.spell_empty.isVisibleTo(sheet.spell_view.parentWidget())


@pytest.mark.usefixtures("app")
def test_a_store_hidden_by_its_search_alone_says_nothing_matches() -> None:
    saga = everything_saga()
    page = _store_page(saga, stores.STORES[stores.ARMARIUM], SCRIPTORUM)
    page.bar.search.setText("no book is called this")
    assert isinstance(page.table, QLabel)
    assert page.table.text() == "Nothing matches."


@pytest.mark.usefixtures("app")
def test_the_details_clear_when_the_filters_hide_every_known_spell() -> None:
    sheet = _sheet(_magus_saga())
    inspector = sheet.codex.inspector
    sheet.spell_view.selectRow(0)
    assert inspector.title.text() != ""
    sheet.spell_bar.search.setText("no spell is called this")
    assert inspector.title.text() == ""
    assert inspector.body.text() == ""


@pytest.mark.usefixtures("app")
def test_hiding_every_known_spell_leaves_other_details_alone() -> None:
    # After a spell, something else is shown (a Virtue card, say): hiding
    # every spell then neither blanks it nor tells its card to let go.
    sheet = _sheet(_magus_saga())
    inspector = sheet.codex.inspector
    sheet.spell_view.selectRow(0)
    sheet.inspect("Puissant Ignem", "Minor Hermetic Virtue", "+3 to Ignem.")
    told: list[bool] = []
    inspector.shown.connect(lambda: told.append(True))
    sheet.spell_bar.search.setText("no spell is called this")
    assert inspector.title.text() == "Puissant Ignem"
    assert not told


def _pick(bar: FilterBar, name: str, value: str) -> None:
    """Choose `value` for the filter `name`, as a click on its chip or a
    choice in its drop-down."""
    control = bar.controls[name]
    if isinstance(control, QComboBox):
        control.setCurrentIndex(control.findData(value))
        return
    chips = control.findChildren(QPushButton)
    next(chip for chip in chips if chip.text() == value).click()


def _lab_saga() -> Saga:
    """The sample laboratory with two Lab Texts: a spell's and another."""
    saga = _sample_saga_with_covenant()
    lab = saga.laboratories[0]
    for name, spell in (("Lamp", "Lamp Without Flame"), ("Notes", "")):
        saga.books.append(
            Book(
                id=name.lower(),
                name=f"Lab Text: {name}",
                type="Lab Text",
                spell_name=spell,
                level=10,
                owner_kind="laboratory",
                owner_id=lab.id,
            )
        )
    return saga


def _lab_texts(page: LaboratoryPage) -> list[str]:
    """The Lab Texts table's names."""
    holder = page.lab_text_bar.parentWidget()
    assert holder is not None
    found = holder.findChild(QTableView)
    if found is None:
        return []
    model = found.model()
    return [str(model.index(r, 0).data()) for r in range(model.rowCount())]


@pytest.mark.usefixtures("app")
def test_lab_texts_search_filter_count_and_clear() -> None:
    saga = _lab_saga()
    page = _lab_stores_page(saga, saga.laboratories[0], SCRIPTORUM)
    bar = page.lab_text_bar
    assert bar.search.placeholderText() == "Search Lab Texts…"
    assert _count(bar) == (2, 2) and len(_lab_texts(page)) == 2

    bar.search.setText("notes")
    assert _count(bar) == (1, 2)
    bar.search.setText("")

    # Kind, Technique and Form are drop-downs, never chips: as chips they
    # ran past the laboratory page's column.
    assert all(
        isinstance(bar.controls[name], QComboBox)
        for name in (cf.KIND, cf.TECHNIQUE, cf.FORM)
    )
    _pick(bar, cf.KIND, "Spell")
    assert _count(bar) == (1, 2) and len(_lab_texts(page)) == 1
    bar.clear.click()
    assert _count(bar) == (2, 2) and len(_lab_texts(page)) == 2


@pytest.mark.usefixtures("app")
def test_lab_text_filters_come_back_but_not_the_search() -> None:
    saga = _lab_saga()
    lab = saga.laboratories[0]
    page = _lab_stores_page(saga, lab, SCRIPTORUM)
    _pick(page.lab_text_bar, cf.KIND, "Spell")
    page.lab_text_bar.search.setText("lamp")

    again = _lab_stores_page(saga, lab, SCRIPTORUM)
    assert again.lab_text_bar.wanted()[cf.KIND] == "Spell"
    assert again.lab_text_bar.search.text() == ""
    assert _count(again.lab_text_bar) == (1, 2)


def _store_saga() -> Saga:
    saga = everything_saga()
    saga.books.append(Book(id="b-lost", name="Quires Lost", type="Art Summa"))
    saga.enchanted_devices.append(EnchantedDevice(id="d-lost", name="Quillwand"))
    return saga


def _names(page: StorePage) -> list[str]:
    return [item.name for item in page.shown]


@pytest.mark.usefixtures("app")
def test_the_armarium_search_filters_count_and_clear() -> None:
    page = _store_page(_store_saga(), stores.STORES[stores.ARMARIUM], SCRIPTORUM)
    bar = page.bar
    assert bar.search.placeholderText() == "Search books…"
    every = _count(bar)[1]
    assert len(page.shown) == every > 2

    bar.search.setText("quires")
    assert _names(page) == ["Quires Lost"]
    assert _count(bar) == (1, every)
    bar.search.setText("")

    # Drop-downs, even for the sample's few holders: chips would run past
    # the page's column.
    holder = bar.controls[pls.HOLDER]
    assert isinstance(holder, QComboBox) and holder.itemText(0) == "Any holder"
    _pick(bar, pls.HOLDER, "Unassigned")
    # The sample's own unassigned book, and this one.
    assert _names(page) == ["Loose", "Quires Lost"]
    _pick(bar, pls.TYPE, "Art Summa")
    assert _names(page) == ["Quires Lost"]
    bar.clear.click()
    assert len(page.shown) == every


@pytest.mark.usefixtures("app")
def test_the_custodia_search_filters_count_and_clear() -> None:
    page = _store_page(_store_saga(), stores.STORES[stores.CUSTODIA], SCRIPTORUM)
    bar = page.bar
    assert bar.search.placeholderText() == "Search enchanted devices…"
    every = _count(bar)[1]
    assert len(page.shown) == every > 1

    bar.search.setText("quill")
    assert _names(page) == ["Quillwand"]
    assert _count(bar) == (1, every)
    bar.search.setText("")

    holder = bar.controls[pls.HOLDER]
    assert isinstance(holder, QComboBox) and holder.itemText(0) == "Any holder"
    kind = bar.controls[pls.TYPE]
    assert isinstance(kind, QComboBox) and kind.itemText(0) == "Any type"
    _pick(bar, pls.HOLDER, "Unassigned")
    assert _names(page) == ["Quillwand"]
    bar.clear.click()
    assert len(page.shown) == every


@pytest.mark.usefixtures("app")
def test_two_same_named_holders_are_two_choices_each_keeping_its_own() -> None:
    saga = _store_saga()
    first = saga.covenants[0]
    saga.covenants.append(Covenant(id="twin", saga_id=saga.id, name=first.name))
    saga.books.append(
        Book(
            id="b-twin",
            name="Quires of the Twin",
            type="Tractatus",
            owner_kind="covenant",
            owner_id="twin",
        )
    )
    page = _store_page(saga, stores.STORES[stores.ARMARIUM], SCRIPTORUM)
    holder = page.bar.controls[pls.HOLDER]
    assert isinstance(holder, QComboBox)
    same = [
        (holder.itemText(i), holder.itemData(i))
        for i in range(1, holder.count())
        if first.name in holder.itemText(i)
    ]
    assert same == [
        (f"Covenant: {first.name} (1)", f"covenant:{first.id}"),
        (f"Covenant: {first.name} (2)", "covenant:twin"),
    ]
    # The drop-down is narrow, but its list shows each whole name (the
    # number is what tells the two apart), and the chosen one's tooltip
    # gives its words in full.
    holder.view().setMinimumWidth(0)
    holder.showPopup()
    view = holder.view()
    assert view.minimumWidth() >= view.sizeHintForColumn(0)
    holder.hidePopup()
    _pick(page.bar, pls.HOLDER, "covenant:twin")
    assert _names(page) == ["Quires of the Twin"]
    assert holder.toolTip() == f"Covenant: {first.name} (2)"

    # The twin is kept, not the first of that name.
    again = _store_page(saga, stores.STORES[stores.ARMARIUM], SCRIPTORUM)
    assert again.bar.wanted()[pls.HOLDER] == "covenant:twin"
    assert _names(again) == ["Quires of the Twin"]


@pytest.mark.usefixtures("app")
def test_the_custodia_type_filter_picks_talismans_by_the_columns_word() -> None:
    saga = _store_saga()
    saga.enchanted_devices.append(
        EnchantedDevice(id="d-ring", name="Ring", type=INVESTED, talisman=True)
    )
    page = _store_page(saga, stores.STORES[stores.CUSTODIA], SCRIPTORUM)
    every = _count(page.bar)[1]
    kind = page.bar.controls[pls.TYPE]
    assert isinstance(kind, QComboBox)
    offered = [kind.itemText(i) for i in range(1, kind.count())]
    assert "Talisman" in offered and INVESTED not in offered
    _pick(page.bar, pls.TYPE, "Talisman")
    # Read from the record, not the row's words: any of the sample's own
    # talismans, and this one.
    talismans = [
        d.name for d in saga.enchanted_devices if d.talisman and d.type == INVESTED
    ]
    assert talismans[-1] == "Ring"
    assert _names(page) == talismans
    assert _count(page.bar) == (len(talismans), every) and every > len(talismans)


@pytest.mark.usefixtures("app")
def test_the_armarium_and_custodia_filters_come_back_from_the_settings() -> None:
    saga = _store_saga()
    for key, unassigned in (
        (stores.ARMARIUM, ["Loose", "Quires Lost"]),
        (stores.CUSTODIA, ["Quillwand"]),
    ):
        page = _store_page(saga, stores.STORES[key], SCRIPTORUM)
        _pick(page.bar, pls.HOLDER, "Unassigned")
        page.bar.search.setText("q")
        saved = settings.load_settings()["page_filters"]
        assert isinstance(saved, dict)
        assert saved[key] == {pls.HOLDER: "Unassigned"}

        again = _store_page(saga, stores.STORES[key], SCRIPTORUM)
        assert again.bar.wanted()[pls.HOLDER] == "Unassigned"
        assert again.bar.search.text() == ""
        assert _names(again) == unassigned


@pytest.mark.usefixtures("app")
def test_opening_a_magus_who_lacks_the_kept_book_keeps_it_for_the_rest() -> None:
    # A Book kept from one magus's Known Spells is any on a magus who has
    # no spell from it, but opening that magus writes nothing: the next
    # magus still gets it back. Typing a search writes nothing either.
    kept = {pls.CHARACTER_SPELLS.key: {cf.BOOK: "A book only another magus has"}}
    settings.update_settings(page_filters=kept)
    sheet = _sheet(_magus_saga())
    sheet.spell_bar.search.setText("pilum")
    assert settings.load_settings()["page_filters"] == kept


@pytest.mark.usefixtures("app")
def test_opening_a_magus_whose_spells_are_all_of_the_kept_book_keeps_it() -> None:
    # Every spell of this magus is the core book's, so Book narrows nothing
    # and is left off the bar; opening them still writes nothing.
    kept = {pls.CHARACTER_SPELLS.key: {cf.BOOK: "Ars Magica Definitive Edition"}}
    settings.update_settings(page_filters=kept)
    saga = _magus_saga()
    magus = saga.characters[0]
    magus.spells_known = [k for k in magus.spells_known if k.spell_id != "spell1"]
    sheet = _sheet(saga)
    assert not sheet.spell_bar.controls[cf.BOOK].isVisibleTo(sheet.spell_bar)
    assert _count(sheet.spell_bar) == (2, 2)
    assert settings.load_settings()["page_filters"] == kept


@pytest.mark.usefixtures("app")
def test_a_region_of_only_stories_has_no_neighbours_to_filter() -> None:
    saga = Saga(id="s", name="S")
    neighbours.add(saga, "story", "The Miller's Daughter")
    page = region_chapter(
        saga, SCRIPTORUM, lambda _id: None, None, lambda _id: None, None
    )
    words = [label.text() for label in page.findChildren(QLabel)]
    assert not [w for w in words if w.startswith("Nothing matches")]
    assert "None yet." in words
    # No Neighbours' bar over nothing, and the story is the Stories
    # chapter's, with its own bar there.
    assert page.findChildren(FilterBar) == []
    assert "The Miller's Daughter" not in words


@pytest.mark.usefixtures("app")
def test_a_players_neighbours_region_filter_names_no_hidden_place() -> None:
    # The lord is known, at a glade that isn't, in a region that is; the
    # fisher is known, on a coast that isn't.
    saga = Saga(id="s", name="S")
    saga.neighbours += [
        Neighbour(id="forest", name="The Black Forest", kind="place"),
        Neighbour(id="glade", name="A Glade", kind="place", place_id="forest"),
        Neighbour(id="lord", name="Lord Ulrich", kind="lord", place_id="glade"),
        Neighbour(id="hut", name="A Hut", kind="place", place_id="forest"),
        Neighbour(id="moor", name="The Moor", kind="place"),
        Neighbour(id="shepherd", name="A Shepherd", kind="faction", place_id="moor"),
        Neighbour(id="coast", name="The Coast", kind="place"),
        Neighbour(id="fisher", name="A Fisher", kind="faction", place_id="coast"),
    ]
    for hidden in ("glade", "coast"):
        record = saga.neighbour(hidden)
        assert record is not None
        record.known = False
    with viewing.reading_as(viewing.TABLE_VIEWER, saga):
        page = region_chapter(
            saga, SCRIPTORUM, lambda _id: None, None, lambda _id: None, None
        )
        bar = page.findChild(FilterBar)
        assert bar is not None
        # Two regions are two chips, not a drop-down.
        offered = [
            chip.text() for chip in bar.controls[pls.REGION].findChildren(QPushButton)
        ]
    assert offered == ["The Black Forest", "The Moor"]


def _words(card: QWidget) -> list[str]:
    """A card's words, top to bottom, its title first: a fact's label and
    value as one line, as drawn."""
    return [
        re.sub(r"<[^>]+>", "", w.text()).replace("&nbsp;", " ")
        for w in card.findChildren(QLabel)
        if w.text()
    ]


def _story_cards(part: QWidget) -> dict[str, ClickableCard]:
    """The Stories part's cards, by title, as drawn."""
    return {_words(c)[0]: c for c in part.findChildren(ClickableCard)}


@pytest.mark.usefixtures("app")
def test_the_stories_filter_by_kind_and_a_card_opens_its_story() -> None:
    saga = everything_saga()
    tale = neighbours.add(saga, "story", "The Miller's Daughter")
    tale.details = {"story_kind": "Tale"}
    opened: list[str] = []
    part = story_list_part(saga, SCRIPTORUM, opened.append, None)
    bar = part.findChild(FilterBar)
    assert bar is not None
    assert _count(bar) == (2, 2)
    assert part.findChild(QTableView) is None
    assert list(_story_cards(part)) == ["The Hollow Crown", "The Miller's Daughter"]
    crown = _story_cards(part)["The Hollow Crown"]
    assert _words(crown) == [
        "The Hollow Crown",
        "Threat · Moving",
        "Antagonist  A faerie king without a court",
        "Next  The ford floods, Winter 1220",
    ]
    _pick(bar, pls.KIND, "Tale")
    assert list(_story_cards(part)) == ["The Miller's Daughter"]
    _story_cards(part)["The Miller's Daughter"].clicked()
    assert opened == [tale.id]


def _icon_image(card: ClickableCard) -> QImage:
    [icon] = [w for w in card.findChildren(QLabel) if not w.pixmap().isNull()]
    return icon.pixmap().toImage()


@pytest.mark.usefixtures("app")
def test_each_kind_of_story_card_has_its_icon_and_its_kind_in_words() -> None:
    saga = Saga(id="s", name="S")
    for kind in ("Tale", "Threat", "Opportunity"):
        story = neighbours.add(saga, "story", f"A {kind}")
        story.details = {"story_kind": kind}
    part = story_list_part(saga, SCRIPTORUM, lambda _id: None, None)
    cards = _story_cards(part)
    for kind, concept in (
        ("Tale", "tale"),
        ("Threat", "threat"),
        ("Opportunity", "opportunity"),
    ):
        card = cards[f"A {kind}"]
        assert _words(card)[1] == f"{kind} · Waiting"
        drawn = symbol_label(artwork.icon(concept), SCRIPTORUM).pixmap()
        assert _icon_image(card) == drawn.toImage(), kind
    assert _icon_image(cards["A Tale"]) != _icon_image(cards["A Threat"])


@pytest.mark.usefixtures("app")
def test_show_n_more_draws_the_rest_of_the_stories() -> None:
    saga = Saga(id="s", name="S")
    for n in range(14):
        neighbours.add(saga, "story", f"Tale {n}")
    part = story_list_part(saga, SCRIPTORUM, lambda _id: None, None)
    cards = _story_cards(part)
    assert list(cards) == [*(f"Tale {n}" for n in range(12)), "Show 2 more"]
    assert _words(cards["Show 2 more"]) == ["Show 2 more", "The rest of the Stories"]
    cards["Show 2 more"].clicked()
    for _ in range(4):
        QApplication.processEvents()
    assert list(_story_cards(part)) == [f"Tale {n}" for n in range(14)]


def _placed_stories() -> Saga:
    """Three tales: one involving a lord in the Black Forest, one the
    coast, and one only a lord placed nowhere."""
    saga = Saga(id="s", name="S")
    forest = Neighbour(id="forest", name="The Black Forest", kind="place")
    coast = Neighbour(id="coast", name="The Coast", kind="place")
    lord = Neighbour(id="lord", name="Lord Ulrich", kind="lord", place_id="forest")
    drifter = Neighbour(id="drifter", name="A Drifter", kind="faction")
    saga.neighbours += [forest, coast, lord, drifter]
    for name, record in (("Feud", lord), ("Wreck", coast), ("Rumour", drifter)):
        tale = neighbours.add(saga, "story", name)
        tale.details = {"story_kind": "Tale"}
        stories.involve_record(tale, record)
    return saga


@pytest.mark.usefixtures("app")
def test_the_stories_filter_by_region_and_involves_and_clear_them() -> None:
    saga = _placed_stories()
    part = story_list_part(saga, SCRIPTORUM, lambda _id: None, None)
    bar = part.findChild(FilterBar)
    assert bar is not None

    def seen() -> tuple[str, list[str]]:
        titles = [w.text() for w in part.findChildren(QLabel)]
        title = next(t for t in titles if t.startswith("Stories"))
        return title, list(_story_cards(part))

    region = bar.controls[pls.REGION]
    assert isinstance(region, QComboBox)
    assert [region.itemText(i) for i in range(region.count())] == [
        "Any region",
        "The Black Forest",
        "The Coast",
    ]
    involves = bar.controls[pls.INVOLVES]
    assert isinstance(involves, QComboBox)
    assert involves.itemText(0) == "Involves anything"
    _pick(bar, pls.REGION, "forest")
    assert seen() == ("Stories (1 of 3)", ["Feud"])
    region.setCurrentIndex(0)
    _pick(bar, pls.INVOLVES, "drifter")
    assert seen() == ("Stories (1 of 3)", ["Rumour"])
    _pick(bar, pls.REGION, "coast")
    assert seen() == ("Stories (0 of 3)", [])
    bar.clear_filters()
    assert seen() == ("Stories (3)", ["Feud", "Wreck", "Rumour"])
    assert (region.currentIndex(), involves.currentIndex()) == (0, 0)


@pytest.mark.usefixtures("app")
def test_a_region_filter_of_one_region_hides_itself() -> None:
    saga = _placed_stories()
    wreck = next(n for n in saga.neighbours if n.name == "Wreck")
    saga.neighbours.remove(wreck)
    part = story_list_part(saga, SCRIPTORUM, lambda _id: None, None)
    bar = part.findChild(FilterBar)
    assert bar is not None
    assert not bar.controls[pls.REGION].isVisibleTo(bar)
    assert bar.controls[pls.INVOLVES].isVisibleTo(bar)


@pytest.mark.usefixtures("app")
def test_a_kind_chip_clicked_keeps_the_focus_and_opens_no_story() -> None:
    """Clicking Tale, then Threat, then Tale only filters the Stories: the
    chips stay, lit in place, and the chip clicked keeps the focus (were the
    row drawn again, the focus would fall to the table, whose first row
    would open)."""
    saga = everything_saga()
    tale = neighbours.add(saga, "story", "The Miller's Daughter")
    tale.details = {"story_kind": "Tale"}
    opened: list[str] = []
    part = story_list_part(saga, SCRIPTORUM, opened.append, None)
    part.show()
    QApplication.processEvents()
    bar = part.findChild(FilterBar)
    assert bar is not None
    chips = {c.text(): c for c in bar.controls[pls.KIND].findChildren(QPushButton)}
    for words in ("Tale", "Threat", "Tale"):
        chip = chips[words]
        QTest.mouseClick(chip, Qt.MouseButton.LeftButton)
        for _ in range(8):
            QApplication.processEvents()
        assert opened == [], words
        assert QApplication.focusWidget() is chip, words
        assert chip.isChecked(), words
        assert [c for c in chips.values() if c.isChecked()] == [chip], words
    # Offered the same kinds again, and cleared, the same chips are lit
    # again in place.
    bar.offer(story_filter.entries(saga))
    assert [c.text() for c in chips.values() if c.isChecked()] == ["Tale"]
    bar.clear_filters()
    assert not any(c.isChecked() for c in chips.values())
    kept = bar.controls[pls.KIND].findChildren(QPushButton)
    assert set(kept) == set(chips.values())
    assert opened == []
    part.close()
