"""A character's and a laboratory's Diary on the desktop: narrowed by the
filter bar (Activity, the years from and to, Season, and a search of the
names and details), Edit acting on the entry clicked among those shown,
and the filters kept when the page is drawn again."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, section_buttons
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QLabel,
    QPushButton,
    QSpinBox,
    QTableView,
)
from sagas import _sample_saga_with_covenant

from ars_magica_manager import page_lists as pls
from ars_magica_manager import storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.filter_bar import FilterBar
from ars_magica_manager.gui.laboratory import LaboratoryPage
from ars_magica_manager.gui.widgets import ClickableCard
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import DiaryEntry, Saga


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _diary() -> list[DiaryEntry]:
    return [
        DiaryEntry(1220, "Spring", "Gathered vis", "From the oak grove", "Vis"),
        DiaryEntry(1220, "Summer", "Read Summa", "Creo, level 12", "Study"),
        DiaryEntry(1221, "Autumn", "Feast", "Guests from the abbey", ""),
        DiaryEntry(1223, "Winter", "Read Tractatus", "Of the oak", "Study"),
    ]


def _saga() -> Saga:
    saga = _sample_saga_with_covenant()
    saga.characters[0].diary[:] = _diary()
    saga.laboratories[0].diary[:] = _diary()
    storage.save_saga(saga)
    return saga


def _sheet(window: MainWindow) -> CharacterSheet:
    """The sheet on show (one drawn again replaces it)."""
    sheet = window.page()
    assert isinstance(sheet, CharacterSheet)
    return sheet


def _rows(bar: FilterBar) -> list[str]:
    """The Diary table's entries (its last column), top to bottom."""
    holder = bar.parentWidget()
    assert holder is not None
    found = holder.findChild(QTableView)
    if found is None:
        return []
    model = found.model()
    last = model.columnCount() - 1
    return [str(model.index(r, last).data()) for r in range(model.rowCount())]


def _choose(bar: FilterBar, name: str, value: str) -> None:
    """Choose `value` for the filter `name`, from its drop-down or its
    chips."""
    control = bar.controls[name]
    if isinstance(control, QComboBox):
        control.setCurrentIndex(control.findData(value))
        return
    chip = next(b for b in control.findChildren(QPushButton) if b.text() == value)
    chip.click()


def _years(bar: FilterBar) -> tuple[QSpinBox, QSpinBox]:
    low, high = bar.controls[pls.YEAR]
    return low, high


def test_a_characters_diary_is_filtered_and_edit_acts_on_the_row_shown(
    app: QApplication,
) -> None:
    saga = _saga()
    window = MainWindow(saga_ids=[saga.id])
    window.show_character(saga.characters[0].id)
    sheet = _sheet(window)
    sheet.open_chapter("Diary")
    bar = sheet.diary_bar
    assert len(_rows(bar)) == 4
    _choose(bar, pls.ACTIVITY, "Study")
    low, _high = _years(bar)
    low.setValue(1221)
    assert _rows(bar) == ["Read Tractatus"]
    assert bar.count.text() == "1 of 4"
    holder = bar.parentWidget()
    assert holder is not None
    view = holder.findChild(QTableView)
    assert view is not None
    view.setCurrentIndex(view.model().index(0, 0))
    asked = answering(window, {"name": "Read Tractatus again"})
    section_buttons(sheet, "Diary")["Edit"].click()
    assert asked
    saved = storage.load_saga(saga.id).characters[0].diary
    assert [entry.name for entry in saved] == [
        "Gathered vis",
        "Read Summa",
        "Feast",
        "Read Tractatus again",
    ]
    # Drawn again after the save, the sheet keeps its filters.
    bar = _sheet(window).diary_bar
    assert bar.wanted()[pls.ACTIVITY] == "Study"
    assert bar.wanted()[pls.YEAR] == (1221, None)


def test_the_years_run_over_the_diarys_own(app: QApplication) -> None:
    saga = _saga()
    window = MainWindow(saga_ids=[saga.id])
    window.show_character(saga.characters[0].id)
    sheet = _sheet(window)
    sheet.open_chapter("Diary")
    low, high = _years(sheet.diary_bar)
    for spin in (low, high):
        # Any, then the first year at one step up.
        assert spin.value() == spin.minimum()
        spin.stepUp()
        assert spin.value() == 1220
    assert high.maximum() == 1223


def test_no_activity_is_a_choice(app: QApplication) -> None:
    saga = _saga()
    window = MainWindow(saga_ids=[saga.id])
    window.show_character(saga.characters[0].id)
    sheet = _sheet(window)
    sheet.open_chapter("Diary")
    _choose(sheet.diary_bar, pls.ACTIVITY, pls.NO_ACTIVITY)
    assert _rows(sheet.diary_bar) == ["Feast"]


def _lab_cards(page: LaboratoryPage) -> list[str]:
    """The lab Diary's cards' entry names, as shown (newest first)."""
    holder = page.lab_diary_bar.parentWidget()
    assert holder is not None
    return [
        card.findChildren(QLabel)[1].text()
        for card in holder.findChildren(ClickableCard)
    ]


def test_a_laboratorys_diary_is_filtered_and_searched(app: QApplication) -> None:
    saga = _saga()
    lab = saga.laboratories[0]
    window = MainWindow(saga_ids=[saga.id])
    window.open_laboratory(lab.id)
    page = window.page()
    assert isinstance(page, LaboratoryPage)
    page.codex.open_chapter("Seasons")
    bar = page.lab_diary_bar
    assert _lab_cards(page) == [
        "Read Tractatus",
        "Feast",
        "Read Summa",
        "Gathered vis",
    ]
    bar.search.setText("oak")
    assert _lab_cards(page) == ["Read Tractatus", "Gathered vis"]
    _choose(bar, pls.SEASON, "Spring")
    assert _lab_cards(page) == ["Gathered vis"]
    # Clicked, the card shown chooses its entry for Edit.
    [card] = bar.parentWidget().findChildren(ClickableCard)  # type: ignore[union-attr]
    card.clicked()
    asked = answering(window, {"name": "Gathered more vis"})
    section_buttons(page, "Diary")["Edit"].click()
    assert asked
    saved = storage.load_saga(saga.id).laboratories[0].diary
    assert saved[0].name == "Gathered more vis"
    assert saved[3].name == "Read Tractatus"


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


def test_the_diary_bars_fit_a_1366_by_768_window(app: QApplication) -> None:
    saga = _saga()
    window = MainWindow(saga_ids=[saga.id])
    window.resize(1366, 768)
    window.show()
    window.show_character(saga.characters[0].id)
    sheet = _sheet(window)
    sheet.open_chapter("Diary")
    QApplication.processEvents()
    assert _fits(sheet.diary_bar) == []
    window.open_laboratory(saga.laboratories[0].id)
    page = window.page()
    assert isinstance(page, LaboratoryPage)
    page.codex.open_chapter("Seasons")
    QApplication.processEvents()
    assert _fits(page.lab_diary_bar) == []
    window.close()


def test_a_filter_with_one_value_is_left_off(app: QApplication) -> None:
    saga = _sample_saga_with_covenant()
    saga.characters[0].diary[:] = [
        DiaryEntry(1220, "Spring", "Gathered vis", "", "Vis"),
        DiaryEntry(1221, "Spring", "Read Summa", "", "Study"),
    ]
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.show_character(saga.characters[0].id)
    sheet = _sheet(window)
    sheet.open_chapter("Diary")
    assert pls.SEASON not in sheet.diary_bar.shown()
    assert pls.ACTIVITY in sheet.diary_bar.shown()


def test_an_entry_added_while_the_filters_hide_it_is_counted(
    app: QApplication,
) -> None:
    saga = _saga()
    window = MainWindow(saga_ids=[saga.id])
    window.show_character(saga.characters[0].id)
    sheet = _sheet(window)
    sheet.open_chapter("Diary")
    _choose(sheet.diary_bar, pls.ACTIVITY, "Study")
    asked = answering(window, {"name": "Feast again", "year": 1224})
    section_buttons(sheet, "Diary")["Add"].click()
    assert asked
    bar = _sheet(window).diary_bar
    assert "Feast again" not in _rows(bar)
    assert bar.count.text() == "2 of 5"
    # The new year is offered at once.
    _low, high = _years(bar)
    assert high.maximum() == 1224


def _open_diary(saga: Saga) -> tuple[MainWindow, CharacterSheet]:
    window = MainWindow(saga_ids=[saga.id])
    window.show_character(saga.characters[0].id)
    sheet = _sheet(window)
    sheet.open_chapter("Diary")
    return window, sheet


def _open_lab_diary(saga: Saga) -> tuple[MainWindow, LaboratoryPage]:
    window = MainWindow(saga_ids=[saga.id])
    window.open_laboratory(saga.laboratories[0].id)
    page = window.page()
    assert isinstance(page, LaboratoryPage)
    page.codex.open_chapter("Seasons")
    return window, page


def _let_qt_delete() -> None:
    """Delete the widgets a redraw let go of, as the event loop would."""
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)


def test_a_few_seasons_are_chips(app: QApplication) -> None:
    _window, sheet = _open_diary(_saga())
    assert not isinstance(sheet.diary_bar.controls[pls.SEASON], QComboBox)


def test_the_lab_diary_survives_filter_after_filter(app: QApplication) -> None:
    saga = _saga()
    window, page = _open_lab_diary(saga)
    bar = page.lab_diary_bar
    for season in ("Spring", "Summer", "Autumn", "Winter"):
        _choose(bar, pls.SEASON, season)
        _let_qt_delete()
    assert _lab_cards(page) == ["Read Tractatus"]
    [card] = bar.parentWidget().findChildren(ClickableCard)  # type: ignore[union-attr]
    card.clicked()
    asked = answering(window, {"name": "Read it again"})
    section_buttons(page, "Diary")["Edit"].click()
    assert asked
    assert storage.load_saga(saga.id).laboratories[0].diary[3].name == "Read it again"


def test_a_kept_year_at_the_boxs_any_still_filters(app: QApplication) -> None:
    _window, sheet = _open_diary(_saga())
    bar = sheet.diary_bar
    _low, high = _years(bar)
    # Kept from another Diary: to the year before this one's first, which
    # is the figure the To box shows for any.
    bar.choose({pls.YEAR: (None, high.minimum())})
    assert bar.wanted()[pls.YEAR] == (None, 1219)
    assert _rows(bar) == []


def test_clear_filters_clears_a_widened_year(app: QApplication) -> None:
    _window, sheet = _open_diary(_saga())
    bar = sheet.diary_bar
    bar.choose({pls.YEAR: (1210, None)})
    bar.clear.click()
    assert bar.wanted()[pls.YEAR] == (None, None)
    assert len(_rows(bar)) == 4


def test_the_characters_diary_is_searched(app: QApplication) -> None:
    _window, sheet = _open_diary(_saga())
    sheet.diary_bar.search.setText("abbey")
    assert _rows(sheet.diary_bar) == ["Feast"]


def test_delete_never_acts_on_an_entry_the_filters_hide(app: QApplication) -> None:
    saga = _sample_saga_with_covenant()
    saga.characters[0].diary[:] = [
        DiaryEntry(1220, "Spring", "Gathered vis", "", "Vis"),
        DiaryEntry(1221, "Summer", "Read Summa", "", "Study"),
    ]
    storage.save_saga(saga)
    _window, sheet = _open_diary(saga)
    sheet.diary_bar.search.setText("nothing like it")
    delete = section_buttons(sheet, "Diary")["Delete"]
    assert not delete.isEnabled()
    # One entry listed: Delete names it, not the Diary's first.
    sheet.diary_bar.search.setText("Summa")
    assert delete.isEnabled()
    assert "Read Summa" in delete.toolTip()


def test_the_inspector_lets_go_of_an_entry_filtered_out(app: QApplication) -> None:
    _window, sheet = _open_diary(_saga())
    bar = sheet.diary_bar
    holder = bar.parentWidget()
    assert holder is not None
    view = holder.findChild(QTableView)
    assert view is not None
    view.setCurrentIndex(view.model().index(0, 0))
    assert "Gathered vis" in sheet.inspector.body.text()
    _choose(bar, pls.SEASON, "Winter")
    assert "Gathered vis" not in sheet.inspector.body.text()


def test_years_are_left_off_a_diary_of_one_year(app: QApplication) -> None:
    saga = _sample_saga_with_covenant()
    saga.characters[0].diary[:] = [
        DiaryEntry(1220, "Spring", "Gathered vis", "", "Vis"),
        DiaryEntry(1220, "Summer", "Read Summa", "", "Study"),
    ]
    storage.save_saga(saga)
    _window, sheet = _open_diary(saga)
    assert pls.YEAR not in sheet.diary_bar.shown()
    assert all(not spin.isVisibleTo(sheet) for spin in _years(sheet.diary_bar))
