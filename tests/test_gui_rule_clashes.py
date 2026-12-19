from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from sagas import _sample_saga_with_covenant

from ars_magica_manager import catalog, seat, sourcebooks, storage, updates
from ars_magica_manager import saga_content as sc
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.saga_content import SagaContentPage
from ars_magica_manager.gui.widgets import ClickableCard, ToggleSwitch
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.markup import TODO_GLYPH
from ars_magica_manager.rules import options as rule_options
from ars_magica_manager.sheets import saga_content as scs

HAZARDOUS = rule_options.OPTIONS_BY_KEY[rule_options.HAZARDOUS_LAB_TEXTS].label
BY_HAND = rule_options.OPTIONS_BY_KEY[rule_options.NO_MAGICAL_LAB_TEXTS].label
TME = "Transforming Mythic Europe"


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
    sc.set_books_in_play(saga, ["Covenants", "TME"])
    saga.rule_options = {}
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_content()
    return window, saga.id


def _page(window: MainWindow) -> SagaContentPage:
    page = window.page()
    assert isinstance(page, SagaContentPage)
    return page


def _words(page: SagaContentPage) -> list[str]:
    return [label.text() for label in page.findChildren(QLabel)]


def _cards(page: SagaContentPage) -> set[str]:
    return {
        label.text()
        for label in page.findChildren(QLabel)
        if isinstance(label.parentWidget(), ClickableCard) and label.isVisibleTo(page)
    }


def _open(window: MainWindow, title: str) -> SagaContentPage:
    card = next(
        label.parentWidget()
        for label in _page(window).findChildren(QLabel)
        if label.text() == title and isinstance(label.parentWidget(), ClickableCard)
    )
    assert isinstance(card, ClickableCard)
    card.clicked()
    return _page(window)


def _rule_switch(page: SagaContentPage, label: str) -> ToggleSwitch:
    return next(
        switch
        for named in page.findChildren(QLabel)
        if named.text() == label and named.parentWidget() is not None
        for switch in named.parentWidget().findChildren(ToggleSwitch)
    )


def test_the_count_narrows_the_books_page_to_the_marked_books_and_back(app):
    window, _saga_id = _window()
    page = _page(window)
    count = page.clash_count
    assert "1 rule clash to settle in 1 book" in count.text()
    assert TME in _cards(page) and "Covenants" in _cards(page)
    count.linkActivated.emit("1")
    assert TME in _cards(page) and "Covenants" not in _cards(page)
    assert scs.SHOW_EVERY in count.text()
    count.linkActivated.emit("0")
    assert "Covenants" in _cards(page)
    assert f"{TODO_GLYPH} {scs.CLASH_ON_CARD}" in _words(page)


def test_a_narrowed_lines_switch_still_speaks_for_the_whole_line(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        sourcebooks, "BOOK_GROUPS", (("One line", "", ("TME", "Covenants", "HoH:TL")),)
    )
    window, _saga_id = _window()
    page = _page(window)
    page.clash_count.linkActivated.emit("1")
    shown = [
        label.text()
        for label in page.book_groups.findChildren(QLabel)
        if label.isVisibleTo(page)
    ]
    assert scs.MIXED in shown


def test_unticking_a_clashing_rule_on_its_books_page_settles_it(app):
    window, saga_id = _window()
    page = _open(window, TME)
    words = _words(page)
    assert any(w.casefold() == "rule clashes (1)" for w in words)
    assert "Transforming Mythic Europe · p. 103" in words
    assert "Transforming Mythic Europe · p. 104" in words
    tips = {label.toolTip() for label in page.findChildren(QLabel)}
    assert scs.clash_tip(window.saga, rule_options.HAZARDOUS_LAB_TEXTS) in tips
    answering(window, True)
    _rule_switch(page, BY_HAND).click()
    saved = storage.load_saga(saga_id)
    assert rule_options.is_on(saved, rule_options.HAZARDOUS_LAB_TEXTS)
    assert not rule_options.clashes(saved)
    words = _words(_page(window))
    assert "Transforming Mythic Europe · p. 103" not in words
    assert _rule_switch(_page(window), HAZARDOUS).isChecked()


def test_settling_the_clash_clears_the_gears_notice(app):
    window, _saga_id = _window()
    page = _open(window, TME)
    answering(window, True)
    _rule_switch(page, BY_HAND).click()
    assert "rule clash" not in window.settings.toolTip()


def test_a_seat_sees_the_clash_without_live_ticks(app, monkeypatch):
    monkeypatch.setattr(seat, "read_only", lambda *_part: True)
    window, _saga_id = _window()
    books = _page(window)
    assert "1 rule clash to settle in 1 book" in books.clash_count.text()
    assert f"{TODO_GLYPH} {scs.CLASH_ON_CARD}" in _words(books)
    page = _open(window, TME)
    assert "Transforming Mythic Europe · p. 104" in _words(page)
    tips = {label.toolTip() for label in page.findChildren(QLabel)}
    assert scs.clash_tip(window.saga, rule_options.HAZARDOUS_LAB_TEXTS) in tips
    assert _rule_switch(page, HAZARDOUS).read_only


def test_the_settings_row_opens_the_books_page(app):
    window, _saga_id = _window()
    assert "1 rule clash to settle" in window.settings.toolTip()
    window.open_settings()
    settings = window._settings
    assert settings is not None
    words = {label.text() for label in settings.findChildren(QLabel)}
    assert f"{TODO_GLYPH} 1 rule clash to settle, in {TME}" in words
    button = next(
        b for b in settings.findChildren(QPushButton) if b.text() == "Open the Books"
    )
    button.click()
    assert isinstance(window.page(), SagaContentPage)
    assert window._chapter_on_show() == "Books"


def test_an_open_settings_window_drops_the_row_once_the_clash_is_settled(app):
    window, _saga_id = _window()
    window.open_settings()
    window.open_books()
    answering(window, True)
    _rule_switch(_open(window, TME), BY_HAND).click()
    settings = window._settings
    assert settings is not None and settings.isVisible()
    words = {label.text() for label in settings.findChildren(QLabel)}
    assert "Rule clashes" not in words


def test_the_gear_names_an_app_update_and_a_clash_together(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    window, _saga_id = _window()
    notice = updates.Notice(updates.UPDATE, "9.9.9", "Armarius 9.9.9 is available")
    monkeypatch.setattr(updates, "notice", lambda _copy: notice)
    window.update_notices.refresh()
    saga = window.saga
    assert saga is not None
    assert window.settings.toolTip() == (
        f"Settings: Armarius 9.9.9 is available; 1 rule clash to settle in {saga.name}"
    )


def test_a_seat_has_no_settings_notice(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(seat, "may_change", lambda *_args: False)
    window, _saga_id = _window()
    assert "rule clash" not in window.settings.toolTip()
