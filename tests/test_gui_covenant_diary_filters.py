"""The covenant's Diary on the desktop: its cards narrowed by the filter
bar (Category, the years from and to, Season, and a search), newest first,
the verbs acting on the card clicked among those shown."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, section_buttons
from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QPushButton
from sagas import _sample_saga_with_covenant

from ars_magica_manager import page_lists as pls
from ars_magica_manager import storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.covenant import CovenantPage
from ars_magica_manager.gui.filter_bar import FilterBar
from ars_magica_manager.gui.widgets import ClickableCard
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import CovenantDiaryEntry, Saga

#: The Diary's lines' names, as the cards show them.
NAMES = ("Vis harvested", "The warden", "A feast", "Vis spent")


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _saga() -> Saga:
    saga = _sample_saga_with_covenant()
    saga.covenants[0].diary = [
        CovenantDiaryEntry(1220, "Spring", NAMES[0], "From the tarn", "Vis"),
        CovenantDiaryEntry(1220, "Summer", NAMES[1], "At the gate", "Council"),
        CovenantDiaryEntry(1221, "Autumn", NAMES[2], "Guests from the abbey"),
        CovenantDiaryEntry(1223, "Winter", NAMES[3], "On the Aegis", "Vis"),
    ]
    storage.save_saga(saga)
    return saga


def _open(saga: Saga) -> tuple[MainWindow, CovenantPage]:
    window = MainWindow(saga_ids=[saga.id])
    window.open_covenant(saga.covenants[0].id)
    page = window.page()
    assert isinstance(page, CovenantPage)
    page.codex.open_chapter("Diary")
    return window, page


def _cards(bar: FilterBar) -> list[ClickableCard]:
    holder = bar.parentWidget()
    assert holder is not None
    return holder.findChildren(ClickableCard)


def _names(bar: FilterBar) -> list[str]:
    """The Diary's cards' line names, as shown (newest first)."""
    return [
        label.text()
        for card in _cards(bar)
        for label in card.findChildren(QLabel)
        if label.text() in NAMES
    ]


def _choose(bar: FilterBar, name: str, value: str) -> None:
    control = bar.controls[name]
    if isinstance(control, QComboBox):
        control.setCurrentIndex(control.findData(value))
        return
    next(b for b in control.findChildren(QPushButton) if b.text() == value).click()


def test_the_covenant_diary_is_filtered_and_edit_acts_on_the_card_shown(
    app: QApplication,
) -> None:
    saga = _saga()
    window, page = _open(saga)
    bar = page.covenant_diary_bar
    assert _names(bar) == list(reversed(NAMES))
    _choose(bar, pls.CATEGORY, "Vis")
    assert _names(bar) == ["Vis spent", "Vis harvested"]
    low, _high = bar.controls[pls.YEAR]
    low.setValue(1221)
    assert _names(bar) == ["Vis spent"]
    [card] = _cards(bar)
    card.clicked()
    asked = answering(window, {"name": "Vis spent on the Aegis"})
    section_buttons(page, "Diary")["Edit"].click()
    assert asked
    saved = storage.load_saga(saga.id).covenants[0].diary
    assert saved[3].name == "Vis spent on the Aegis"


def test_the_inspector_lets_go_of_an_entry_filtered_out(app: QApplication) -> None:
    _window, page = _open(_saga())
    bar = page.covenant_diary_bar
    _cards(bar)[0].clicked()
    assert "On the Aegis" in page.inspector.body.text()
    _choose(bar, pls.CATEGORY, pls.NO_CATEGORY)
    assert "On the Aegis" not in page.inspector.body.text()


def test_the_inspector_keeps_an_entry_still_listed(app: QApplication) -> None:
    _window, page = _open(_saga())
    bar = page.covenant_diary_bar
    _cards(bar)[0].clicked()
    _choose(bar, pls.CATEGORY, "Vis")
    assert "On the Aegis" in page.inspector.body.text()


def test_the_filters_are_kept_when_the_diary_is_drawn_again(
    app: QApplication,
) -> None:
    saga = _saga()
    _window, page = _open(saga)
    _choose(page.covenant_diary_bar, pls.CATEGORY, pls.NO_CATEGORY)
    _window, again = _open(saga)
    assert _names(again.covenant_diary_bar) == ["A feast"]


def test_an_empty_diary_has_no_bar(app: QApplication) -> None:
    saga = _sample_saga_with_covenant()
    saga.covenants[0].diary = []
    storage.save_saga(saga)
    _window, page = _open(saga)
    assert page.covenant_diary_bar.isHidden()


def _fits(bar: FilterBar) -> list[str]:
    """The bar's controls cut short or running past its right edge."""
    wrong = []
    for name, control in bar.controls.items():
        for each in control if isinstance(control, tuple) else (control,):
            if not each.isVisible():
                continue
            right = each.mapTo(bar, each.rect().topRight()).x()
            if each.width() < each.minimumSizeHint().width() or right > bar.width():
                wrong.append(name)
    return wrong


def test_the_bar_fits_a_1366_by_768_window(app: QApplication) -> None:
    saga = _saga()
    window, page = _open(saga)
    window.resize(1366, 768)
    window.show()
    QApplication.processEvents()
    assert _fits(page.covenant_diary_bar) == []
    window.close()
