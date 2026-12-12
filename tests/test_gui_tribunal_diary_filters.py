from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import bar_overflow, open_chapter, section_buttons
from PySide6.QtWidgets import QApplication, QPushButton, QTableView
from support import everything_saga

from ars_magica_manager import commands, settings
from ars_magica_manager import page_lists as pls
from ars_magica_manager.commands import Refuse
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui import tribunal as gui_tribunal
from ars_magica_manager.gui.filter_bar import FilterBar
from ars_magica_manager.gui.themes import SCRIPTORUM
from ars_magica_manager.gui.tribunal import TribunalPage
from ars_magica_manager.models import Saga, TribunalDiaryEntry

#: What a verb stood in for here gives back to be run.
RAN = Refuse("Ran", "Ran.")


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _saga() -> Saga:
    saga = everything_saga()
    saga.tribunals[0].diary[:] = [
        TribunalDiaryEntry(1214, "Summer", "Acta of the Tribunal of 1214", "Met"),
        TribunalDiaryEntry(1220, "", "A note on the levy", "Of the oak"),
        TribunalDiaryEntry(1221, "Summer", "Acta of the Tribunal of 1221", "Met"),
        TribunalDiaryEntry(1223, "Winter", "The yearly step", "Of the oak"),
    ]
    return saga


def _page(saga: Saga) -> tuple[TribunalPage, list[commands.Command]]:
    ran: list[commands.Command] = []
    page = TribunalPage(saga, saga.tribunals[0], SCRIPTORUM, run=ran.append)
    page.resize(1440, 900)
    open_chapter(page, "Diary")
    return page, ran


def _bar(page: TribunalPage) -> FilterBar:
    bar = page.findChild(FilterBar)
    assert bar is not None
    return bar


def _view(page: TribunalPage) -> QTableView:
    holder = _bar(page).parentWidget()
    assert holder is not None
    view = holder.findChild(QTableView)
    assert view is not None
    return view


def _entries(page: TribunalPage) -> list[str]:
    holder = _bar(page).parentWidget()
    assert holder is not None
    view = holder.findChild(QTableView)
    if view is None:
        return []
    model = view.model()
    return [str(model.index(row, 1).data()) for row in range(model.rowCount())]


def _season(bar: FilterBar, season: str) -> None:
    control = bar.controls[pls.SEASON]
    next(b for b in control.findChildren(QPushButton) if b.text() == season).click()


def test_the_diary_is_filtered_by_year_and_print_acts_on_the_row_shown(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    printed: list[str] = []
    monkeypatch.setattr(
        gui_tribunal.acta,
        "print_entry",
        lambda _t, _title, entry, _out: printed.append(entry.title) or RAN,
    )
    page, ran = _page(_saga())
    bar = _bar(page)
    assert len(_entries(page)) == 4
    low, high = bar.controls[pls.YEAR]
    low.setValue(1214)
    high.setValue(1221)
    assert _entries(page) == [
        "Acta of the Tribunal of 1221",
        "A note on the levy",
        "Acta of the Tribunal of 1214",
    ]
    assert bar.count.text() == "3 of 4"
    bar.search.setText("met")
    low.setValue(1215)
    assert _entries(page) == ["Acta of the Tribunal of 1221"]
    _view(page).selectRow(0)
    buttons = section_buttons(page, "Diary")
    assert "Acta of the Tribunal of 1221" in buttons["Delete"].toolTip()
    print_button = buttons["Print"]
    assert print_button.isEnabled()
    print_button.click()
    assert len(ran) == 1
    assert printed == ["Acta of the Tribunal of 1221"]


def test_disown_acts_on_the_row_shown(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    disowned: list[str] = []
    monkeypatch.setattr(
        gui_tribunal.tribunal_proxies, "disownable", lambda _s, _v, _e: ["owner"]
    )
    monkeypatch.setattr(
        gui_tribunal.proxy_forms,
        "disown",
        lambda _s, entry: disowned.append(entry.title) or RAN,
    )
    page, _ran = _page(_saga())
    _bar(page).search.setText("levy")
    _view(page).selectRow(0)
    section_buttons(page, "Diary")["Disown"].click()
    assert disowned == ["A note on the levy"]


def test_a_row_still_listed_stays_chosen_as_the_filters_change(
    app: QApplication,
) -> None:
    page, _ran = _page(_saga())
    _view(page).selectRow(1)
    _bar(page).search.setText("met")
    assert section_buttons(page, "Diary")["Print"].isEnabled()
    assert "Acta of the Tribunal of 1221" in page.codex.inspector.title.text()


def test_clear_filters_and_the_filters_kept_for_next_time(app: QApplication) -> None:
    saga = _saga()
    page, _ran = _page(saga)
    _season(_bar(page), "Winter")
    assert _entries(page) == ["The yearly step"]
    assert settings.load_settings()[pls.SETTING][pls.TRIBUNAL_DIARY.key] == {
        pls.SEASON: "Winter"
    }
    again, _ran = _page(saga)
    assert _entries(again) == ["The yearly step"]
    _bar(again).clear.click()
    assert len(_entries(again)) == 4


def test_an_entry_with_no_season_is_left_out_by_a_season_chosen(
    app: QApplication,
) -> None:
    page, _ran = _page(_saga())
    bar = _bar(page)
    assert pls.SEASON in bar.shown()
    _season(bar, "Summer")
    assert _entries(page) == [
        "Acta of the Tribunal of 1221",
        "Acta of the Tribunal of 1214",
    ]


def test_the_inspector_lets_go_of_an_entry_filtered_out(app: QApplication) -> None:
    page, _ran = _page(_saga())
    _view(page).selectRow(0)
    assert "Of the oak" in page.codex.inspector.body.text()
    _season(_bar(page), "Summer")
    assert "Of the oak" not in page.codex.inspector.body.text()


def test_the_bar_fits_a_1366_by_768_window(app: QApplication) -> None:
    page, _ran = _page(_saga())
    page.resize(1366, 768)
    page.show()
    QApplication.processEvents()
    assert bar_overflow(_bar(page)) == []
    page.close()


def test_the_tribunal_diary_keeps_its_own_filters() -> None:
    assert pls.PAGE_LISTS["tribunal_diary"] is pls.TRIBUNAL_DIARY
    assert [f.name for f in pls.TRIBUNAL_DIARY.filters] == [pls.YEAR, pls.SEASON]


def test_an_empty_diary_has_no_bar(app: QApplication) -> None:
    saga = _saga()
    saga.tribunals[0].diary[:] = []
    page, _ran = _page(saga)
    assert _bar(page).isHidden()
