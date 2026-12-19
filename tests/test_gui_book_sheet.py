"""A book's sheet on the desktop: a Books card opens it below Saga
Content, its content switches turn a book's lists off and on, and the
rail goes back to Saga Content."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget
from sagas import _sample_saga_with_covenant

from ars_magica_manager import book_content, catalog, seat, sourcebooks, storage
from ars_magica_manager import saga_content as sc
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.saga_content import SagaContentPage
from ars_magica_manager.gui.widgets import ClickableCard, StateSwitch, ToggleSwitch
from ars_magica_manager.gui.window import CONTENT, MainWindow, Place
from ars_magica_manager.rules import options as rule_options
from ars_magica_manager.sheets import saga_content as scs


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


@pytest.fixture(autouse=True)
def _no_saga():
    yield
    catalog.use_saga(None)


def _window() -> tuple[MainWindow, str]:
    saga = _sample_saga_with_covenant()
    sc.set_books_in_play(saga, ["Covenants"])
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_content()
    return window, saga.id


def _page(window: MainWindow) -> SagaContentPage:
    page = window.page()
    assert isinstance(page, SagaContentPage)
    return page


def _labelled(holder: QWidget, words: str) -> QWidget:
    label = next(
        label for label in holder.findChildren(QLabel) if label.text() == words
    )
    parent = label.parentWidget()
    assert parent is not None
    return parent


def _trail(window: MainWindow) -> str:
    words = []
    for n in range(window.crumbs.count()):
        item = window.crumbs.itemAt(n)
        shown = item.widget() if item is not None else None
        if isinstance(shown, QPushButton | QLabel):
            words.append(shown.text())
    return " ".join(words)


def _open(window: MainWindow, book: str) -> SagaContentPage:
    card = next(
        label.parentWidget()
        for label in _page(window).findChildren(QLabel)
        if label.text() == book and isinstance(label.parentWidget(), ClickableCard)
    )
    assert isinstance(card, ClickableCard)
    QTest.mouseClick(card, Qt.MouseButton.LeftButton)
    return _page(window)


def test_a_books_card_opens_its_sheet_below_saga_content(app):
    window, _saga_id = _window()
    page = _open(window, "Covenants")
    assert window.trail[-2:] == [Place(CONTENT), Place(CONTENT, "Covenants")]
    assert _trail(window).endswith("Saga Content › Covenants")
    assert page.book == "Covenants"
    assert page.codex.rail.currentItem().text() == "Books"
    words = {label.text() for label in page.findChildren(QLabel)}
    assert book_content.CHARACTERS.upper() in {w.upper() for w in words}
    sheet = scs.book_sheet(window.saga, "Covenants")
    assert sheet is not None and sheet.rules[0].cards[0].label in words


def test_another_chapter_on_the_rail_goes_back_to_saga_content(app):
    window, _saga_id = _window()
    page = _open(window, "Covenants")
    rail = page.codex.rail
    row = next(n for n in range(rail.count()) if rail.item(n).text() == "Spells")
    rail.setCurrentRow(row)
    assert window.trail[-1] == Place(CONTENT)
    assert _page(window).codex.rail.currentItem().text() == "Spells"
    page = _open_from_books(window, "Covenants")
    assert page.codex.rail.currentItem().text() == "Books"


def _open_from_books(window: MainWindow, book: str) -> SagaContentPage:
    _page(window).codex.open_chapter("Books")
    return _open(window, book)


def test_a_lists_switch_turns_the_books_list_off_and_saves_it(app):
    window, saga_id = _window()
    page = _open(window, "Covenants")
    card = _labelled(page, "Spells")
    switch = card.findChildren(ToggleSwitch)[0]
    assert switch.isChecked()
    switch.click()
    assert storage.load_saga(saga_id).book_content_off == {"Covenants": ["spells"]}
    page = _page(window)
    assert page.book == "Covenants"
    assert not _labelled(page, "Spells").findChildren(ToggleSwitch)[0].isChecked()


def test_a_books_card_counts_its_options_and_reads_disabled(app):
    window, _saga_id = _window()
    page = _page(window)
    sheet = scs.book_sheet(window.saga, "Covenants")
    assert sheet is not None
    words = {label.text() for label in page.findChildren(QLabel)}
    assert scs.options_line(sheet) in words
    assert scs.DISABLED in words
    assert sc.OUT_OF_PLAY not in words


def test_books_on_the_rail_goes_back_to_the_books(app):
    window, _saga_id = _window()
    page = _open(window, "Covenants")
    rail = page.codex.rail
    rail.itemClicked.emit(rail.item(0))
    assert window.trail[-1] == Place(CONTENT)
    assert _page(window).book is None


def test_a_rule_card_and_a_content_card_show_their_lists_in_the_inspector(app):
    window, _saga_id = _window()
    page = _open(window, "Covenants")
    sheet = scs.book_sheet(window.saga, "Covenants")
    assert sheet is not None
    rule = sheet.rules[0].cards[0]
    card = _labelled(page, rule.label)
    assert isinstance(card, ClickableCard)
    QTest.mouseClick(card, Qt.MouseButton.LeftButton)
    assert page.inspector.title.text() == rule.label
    card = _labelled(page, "Spells")
    assert isinstance(card, ClickableCard)
    QTest.mouseClick(card, Qt.MouseButton.LeftButton)
    assert page.inspector.title.text() == "Spells"


def test_the_sheets_state_switch_puts_the_book_content_only(app):
    window, saga_id = _window()
    page = _open(window, "Covenants")
    switch = next(
        s for s in page.findChildren(StateSwitch) if sc.CONTENT_ONLY in s.stops
    )
    switch._pick(switch.stops.index(sc.CONTENT_ONLY))
    assert "Covenants" in storage.load_saga(saga_id).content_only
    assert _page(window).book == "Covenants"


def test_a_headings_switch_turns_every_list_under_it_to_the_stop_picked(app):
    window, saga_id = _window()
    page = _open(window, "Covenants")
    row = _labelled(page, book_content.MAGIC)
    switch = row.findChildren(StateSwitch)[0]
    switch._pick(switch.stops.index(scs.OFF))
    saved = storage.load_saga(saga_id).book_content_off["Covenants"]
    sheet = scs.book_sheet(window.saga, "Covenants")
    assert sheet is not None
    magic = [c.key for c in sheet.content if c.heading == book_content.MAGIC]
    assert magic and set(magic) <= set(saved)


def test_the_core_books_sheet_says_why_it_is_always_in_play(app):
    window, _saga_id = _window()
    page = _open(window, sourcebooks.title_of(sourcebooks.CORE))
    words = {label.text() for label in page.findChildren(QLabel)}
    assert scs.ALWAYS_REASON in words


def _rule_switch(page: SagaContentPage, label: str) -> ToggleSwitch:
    return next(
        switch
        for named in page.findChildren(QLabel)
        if named.text() == label and named.parentWidget() is not None
        for switch in named.parentWidget().findChildren(ToggleSwitch)
    )


def test_a_rule_cards_switch_turns_the_rule_off_and_saves_it(app):
    window, saga_id = _window()
    page = _open(window, "Covenants")
    quality = rule_options.OPTIONS_BY_KEY[rule_options.EXTENDED_BOOK_QUALITY]
    switch = _rule_switch(page, quality.label)
    assert switch.isChecked()
    switch.click()
    saved = storage.load_saga(saga_id).rule_options
    assert saved == {rule_options.EXTENDED_BOOK_QUALITY: False}
    page = _page(window)
    assert page.book == "Covenants"
    assert not _rule_switch(page, quality.label).isChecked()


def test_a_familys_switch_turns_all_its_rules_off(app):
    window, saga_id = _window()
    saga = window.saga
    assert saga is not None
    group = scs.book_sheet(saga, "Covenants").rules[0]
    page = _open(window, "Covenants")
    switch = _labelled(page, group.family).findChildren(StateSwitch)[0]
    assert switch.state == scs.ON
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton, pos=QPoint(2, 9))
    saved = storage.load_saga(saga_id)
    assert all(not rule_options.chosen(saved, card.system) for card in group.cards)


def test_turning_on_one_of_tmes_pair_turns_the_other_off(app):
    window, saga_id = _window()
    saga = window.saga
    assert saga is not None
    sc.set_books_in_play(saga, ["Covenants", "TME"])
    storage.save_saga(saga)
    window.open_content()
    page = _open(window, "Transforming Mythic Europe")
    hazardous, by_hand = (
        rule_options.OPTIONS_BY_KEY[k].label
        for k in (rule_options.HAZARDOUS_LAB_TEXTS, rule_options.NO_MAGICAL_LAB_TEXTS)
    )
    answering(window, True, True)
    _rule_switch(page, hazardous).click()
    saved = storage.load_saga(saga_id)
    assert not rule_options.chosen(saved, rule_options.HAZARDOUS_LAB_TEXTS)
    assert rule_options.is_on(saved, rule_options.NO_MAGICAL_LAB_TEXTS)
    _rule_switch(_page(window), hazardous).click()
    saved = storage.load_saga(saga_id)
    assert rule_options.is_on(saved, rule_options.HAZARDOUS_LAB_TEXTS)
    assert not rule_options.chosen(saved, rule_options.NO_MAGICAL_LAB_TEXTS)
    page = _page(window)
    assert not _rule_switch(page, by_hand).isChecked()
    assert f"Either this or {hazardous}" in {
        label.text() for label in page.findChildren(QLabel)
    }


def test_the_core_books_rules_show_their_state_but_are_switched_in_saga_settings(app):
    window, _saga_id = _window()
    page = _open(window, sourcebooks.title_of(sourcebooks.CORE))
    assert window.saga is not None
    sheet = scs.book_sheet(window.saga, sourcebooks.CORE)
    assert sheet is not None and sheet.rules
    first = sheet.rules[0]
    assert not _labelled(page, first.cards[0].label).findChildren(ToggleSwitch)
    assert _labelled(page, first.family).findChildren(StateSwitch)[0].read_only


def test_a_content_only_books_rule_switches_cannot_be_moved(app):
    window, _saga_id = _window()
    saga = window.saga
    assert saga is not None
    saga.content_only = ["Covenants"]
    storage.save_saga(saga)
    window.open_content()
    page = _open(window, "Covenants")
    quality = rule_options.OPTIONS_BY_KEY[rule_options.EXTENDED_BOOK_QUALITY]
    assert not _rule_switch(page, quality.label).isEnabled()


def test_a_seat_sees_the_sheet_but_cannot_switch_it(app, monkeypatch):
    monkeypatch.setattr(seat, "read_only", lambda *_part: True)
    window, saga_id = _window()
    page = _open(window, "Covenants")
    assert all(s.read_only for s in page.findChildren(ToggleSwitch))
    assert all(s.read_only for s in page.findChildren(StateSwitch))
    _labelled(page, "Spells").findChildren(ToggleSwitch)[0].click()
    quality = rule_options.OPTIONS_BY_KEY[rule_options.EXTENDED_BOOK_QUALITY]
    _rule_switch(page, quality.label).click()
    saved = storage.load_saga(saga_id)
    assert saved.book_content_off == {}
    assert saved.rule_options == {}
