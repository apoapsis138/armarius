"""The desktop's page lists on the filter bar: Saga Content's Spells and a
character's Spells search, filter, count and clear like a picker, and
the filters chosen (not the search) come back on a fresh page, read again
from the settings file."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QComboBox, QPushButton
from screen_helpers import _sample_saga_with_covenant

from ars_magica_manager import catalog, settings
from ars_magica_manager import catalog_filters as cf
from ars_magica_manager import page_lists as pls
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.filter_bar import FilterBar
from ars_magica_manager.gui.saga_content import SagaContentPage
from ars_magica_manager.gui.themes import SCRIPTORUM
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import KnownSpell, Saga


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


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
    page = SagaContentPage(_sample_saga_with_covenant(), SCRIPTORUM)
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
def test_saga_contents_show_everything_lists_the_spells_left_out() -> None:
    saga = _sample_saga_with_covenant()
    saga.books_in_play = []
    page = SagaContentPage(saga, SCRIPTORUM)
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
def test_saga_contents_spell_filters_come_back_but_not_the_search() -> None:
    saga = _sample_saga_with_covenant()
    page = SagaContentPage(saga, SCRIPTORUM)
    bar = page.spell_bar
    total = _count(bar)[1]
    form = _form(bar)
    form.setCurrentIndex(form.findData("Ignem"))
    _type_chip(bar, cf.RITUAL).click()
    bar.search.setText("ward")
    page.deleteLater()

    again = SagaContentPage(saga, SCRIPTORUM)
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
    page = SagaContentPage(_sample_saga_with_covenant(), SCRIPTORUM)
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
