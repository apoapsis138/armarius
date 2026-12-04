"""Folding the Inspector away (gui/fold.py): on every record's page its ›
folds it to a thin strip on the right, giving the chapter its room, and a
click on the strip opens it again. It folds as the Chronicle pane does,
and whether it is folded is remembered on this computer, never in the
saga."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QCheckBox
from support import everything_saga

from ars_magica_manager import settings, storage
from ars_magica_manager.gui import motion, pictures
from ars_magica_manager.gui.chronicle_pane import ChroniclePane
from ars_magica_manager.gui.fold import FOLD, FoldingPane, FoldStrip
from ars_magica_manager.gui.themes import SCRIPTORUM
from ars_magica_manager.gui.widgets import Codex
from ars_magica_manager.gui.window import MainWindow


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


@pytest.fixture
def window(app: QApplication) -> Iterator[MainWindow]:
    saga = everything_saga()
    storage.save_saga(saga)
    shown = MainWindow(saga_ids=[saga.id])
    shown.resize(1366, 768)
    shown.show()
    yield shown
    shown.close()
    shown.deleteLater()
    QApplication.processEvents()


def _codex(window: MainWindow) -> Codex:
    page = window.page()
    assert page is not None
    codex = page.findChild(Codex)
    assert isinstance(codex, Codex)
    QApplication.processEvents()
    return codex


def _character(window: MainWindow) -> Codex:
    assert window.saga is not None
    window.show_character(window.saga.characters[0].id)
    return _codex(window)


def test_folding_the_inspector_hides_it_and_widens_the_chapter(
    window: MainWindow,
) -> None:
    codex = _character(window)
    pane = codex.inspector_pane
    assert isinstance(pane, FoldingPane)
    assert codex.inspector.isVisible() and not pane.strip.isVisible()
    open_width = codex.pages.width()

    QTest.mouseClick(pane.fold_button, Qt.MouseButton.LeftButton)
    QApplication.processEvents()

    assert pane.collapsed
    assert not codex.inspector.isVisible() and pane.strip.isVisible()
    assert pane.width() == pane.strip.width()
    assert codex.pages.width() > open_width + 200

    QTest.mouseClick(pane.strip, Qt.MouseButton.LeftButton)
    QApplication.processEvents()

    assert not pane.collapsed
    assert codex.inspector.isVisible() and not pane.strip.isVisible()
    assert codex.inspector.width() >= Codex.SIZES[1] - 1
    assert abs(codex.pages.width() - open_width) <= 1


def test_the_strip_names_the_inspector_and_has_no_count(window: MainWindow) -> None:
    pane = _character(window).inspector_pane
    pane.set_collapsed(True)
    assert isinstance(pane.strip, FoldStrip)
    assert pane.strip.name == "Inspector"
    assert pane.strip.toolTip() == "Open the Inspector"
    assert pane.fold_button.toolTip() == "Fold the Inspector to a strip"
    assert pane.fold_button.text() == FOLD
    assert pane.strip.count == 0


def test_the_fold_is_remembered_on_every_page_but_not_in_the_saga(
    window: MainWindow,
) -> None:
    assert window.saga is not None
    saga_file = storage.saga_path(window.saga.id).read_bytes()
    _character(window).inspector_pane.set_collapsed(True)
    assert settings.load_settings().get("inspector_pane_collapsed") is True

    window.open_covenant(window.saga.covenants[0].id)
    covenant = _codex(window)
    assert covenant.inspector_pane.collapsed
    assert not covenant.inspector.isVisible()
    # Opened folded, the chapter has the room from the start.
    assert covenant.inspector_pane.width() == covenant.inspector_pane.strip.width()
    assert covenant.pages.width() > window.width() - 400

    covenant.inspector_pane.set_collapsed(False)
    window.open_tribunal(window.saga.tribunals[0].id)
    assert not _codex(window).inspector_pane.collapsed
    assert storage.saga_path(window.saga.id).read_bytes() == saga_file


def test_a_switch_shown_in_the_inspector_sits_left_of_the_fold(
    window: MainWindow,
) -> None:
    codex = _character(window)
    switch = QCheckBox()
    codex.inspect("A", "", "words", action=switch)
    top = codex.inspector.top
    fold = codex.inspector_pane.fold_button
    assert 0 <= top.indexOf(switch) < top.indexOf(fold)
    codex.inspect("B", "", "words")  # the switch goes, the fold stays
    assert top.indexOf(fold) >= 0


def test_something_shown_in_a_folded_inspector_pulses_its_strip(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(motion, "moving", lambda: True)
    codex = _character(window)
    pane = codex.inspector_pane
    codex.inspect("Open", "", "words")
    assert pane.pulses == 0
    pane.set_collapsed(True)
    codex.inspect("Folded", "", "words")
    assert pane.pulses == 1
    assert pane.collapsed  # it pulses, never opens itself


def test_tab_goes_through_the_fold_with_the_inspector(window: MainWindow) -> None:
    codex = _character(window)
    assert codex.tab_parts()[-1] is codex.inspector_pane


def test_folding_from_the_keyboard_leaves_you_on_the_strip(
    window: MainWindow,
) -> None:
    pane = _character(window).inspector_pane
    window.activateWindow()
    pane.fold_button.setFocus()
    QTest.keyClick(pane.fold_button, Qt.Key.Key_Space)
    QApplication.processEvents()
    assert pane.collapsed
    assert pane.strip.hasFocus()

    QTest.keyClick(pane.strip, Qt.Key.Key_Space)
    QApplication.processEvents()
    assert not pane.collapsed
    assert pane.fold_button.hasFocus()


def test_opened_again_the_inspector_keeps_the_width_it_was_given(
    window: MainWindow,
) -> None:
    codex = _character(window)
    rail, chapter, inspector = codex.sizes()
    codex.setSizes([rail, chapter - 100, inspector + 100])
    QApplication.processEvents()
    dragged = codex.sizes()[2]
    codex.inspector_pane.set_collapsed(True)
    codex.inspector_pane.set_collapsed(False)
    assert abs(codex.sizes()[2] - dragged) <= 1


def test_the_folded_strip_cannot_be_dragged_shut(window: MainWindow) -> None:
    codex = _character(window)
    at = codex.indexOf(codex.inspector_pane)
    assert codex.isCollapsible(at)  # open, it may still be dragged shut
    codex.inspector_pane.set_collapsed(True)
    assert not codex.isCollapsible(at)
    codex.inspector_pane.set_collapsed(False)
    assert codex.isCollapsible(at)


@pytest.mark.usefixtures("app")
def test_a_pane_reads_its_setting_once_when_it_opens_as_it_was_left(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings.update_settings(inspector_pane_collapsed=True)
    reads: list[int] = []
    load = settings.load_settings

    def counted() -> dict[str, object]:
        reads.append(1)
        return load()

    monkeypatch.setattr(settings, "load_settings", counted)
    pane = FoldingPane(SCRIPTORUM, "Inspector", "inspector_pane_collapsed")
    pane.restore()
    assert pane.collapsed
    assert len(reads) == 1


@pytest.mark.usefixtures("app")
def test_the_chronicle_pane_folds_the_same_way() -> None:
    """One fold for both panes: the Chronicle's strip and › are the
    Inspector's."""
    pane = ChroniclePane(SCRIPTORUM, lambda _command: None)
    assert isinstance(pane, FoldingPane)
    assert isinstance(pane.strip, FoldStrip) and pane.strip.name == "Chronicle"
    assert pane.fold_button.text() == FOLD
    assert pane.fold_button.toolTip() == "Fold the Chronicle to a strip"
