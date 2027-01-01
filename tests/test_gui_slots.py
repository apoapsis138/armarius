"""The shell's slot for a feature's own page (`gui/slots.py`), and the season its
pages are headed with, offscreen."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from gui_kit import (
    FLAMMA,
    RECORDS,
    WAIT,
    app_fixture,  # noqa: F401
    saga,
    sagas_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QScrollArea

from armarius.catalog import SHIPPED_CODES
from armarius.commands import (
    AdvanceSeason,
    Applied,
    Desk,
    Put,
    RecordsRead,
    WholeSaga,
)
from armarius.gui.open_saga import OpenSaga
from armarius.gui.slots import SHELL_PAGES, ShellPage
from armarius.gui.themes import Palette
from armarius.gui.window import MainWindow
from armarius.port import DatePanel, PageView
from armarius.records import Character, SagaInfo
from armarius.seats import Viewer, seen
from armarius.store import SagaReader


def test_a_features_page_opens_in_the_shell_and_is_drawn_again_on_a_change(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    def build(
        open_saga: OpenSaga, viewer: Viewer, p: Palette
    ) -> tuple[PageView, QScrollArea]:
        page = QScrollArea()
        found = seen(viewer, open_saga.reader, "ch-flamma")
        assert found is not None
        assert isinstance(found.record, Character)
        page.setWidget(QLabel(f"{viewer.id} reads {found.record.name}"))
        return (
            PageView(
                saga_name="Durenmar",
                season="Winter",
                year=1221,
                panel=DatePanel(date="Mon 1 December", night=False),
                book_codes=SHIPPED_CODES,
            ),
            page,
        )

    monkeypatch.setitem(SHELL_PAGES, "chronicle", ShellPage("Chronicle", build))
    # Under any key, a feature's page is never what a saga opens on.
    monkeypatch.setitem(SHELL_PAGES, "", ShellPage("Unnamed", build))
    window.open_saga(saga(sagas, records=(*RECORDS, FLAMMA)))
    assert window.crumb_names() == ["Sagas", "Durenmar"]
    window.open_page("chronicle")
    assert window.crumb_names() == ["Sagas", "Durenmar", "Chronicle"]
    # The saga is in another season, so only the page's view can have said this.
    assert window.headpiece.date == ("Winter", 1221)
    assert words(window.page()) == ["host reads Flamma"]

    # A change draws the feature's page again, as it does any other.
    assert window.saga is not None
    change = Put(
        actor=Desk(),
        read=RecordsRead({"ch-flamma": 1}),
        record=replace(FLAMMA, name="Flamma the Bold"),
        words="Flamma is renamed.",
    )
    assert isinstance(window.saga.writer.submit(change).result(WAIT), Applied)
    QApplication.processEvents()
    assert words(window.page()) == ["host reads Flamma the Bold"]
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert window.crumb_names() == ["Sagas", "Durenmar"]
    # A page no feature has added shows the saga's own.
    window.open_page("virtual_tabletop")
    assert window.crumb_names() == ["Sagas", "Durenmar"]


def test_a_page_and_its_season_are_of_one_moment(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    """A season that passes while the page is drawn is in none of it."""
    window.open_saga(saga(sagas))
    assert window.saga is not None
    ours, writer = window.saga.reader, window.saga.writer
    first_read = SagaReader.info
    passes = [AdvanceSeason(actor=Desk(), read=WholeSaga(ours.change_counter))]

    def read_then_passed(reader: SagaReader) -> SagaInfo:
        info = first_read(reader)
        if reader is ours and passes:
            assert isinstance(writer.submit(passes.pop()).result(WAIT), Applied)
        return info

    def shown() -> tuple[object, bool]:
        return window.headpiece.date, "Summer 1220" in words(window.page())

    monkeypatch.setattr(SagaReader, "info", read_then_passed)
    window.redraw()
    assert not passes
    assert shown() == (("Spring", 1220), False)
    window.redraw()
    assert shown() == (("Summer", 1220), True)
