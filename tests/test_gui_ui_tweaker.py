"""The developer's UI tweaker, offscreen: the app's own window on the fixture
saga, with the tweaker's panel beside it."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from gui_kit import app_fixture  # noqa: F401
from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QWidget

from armarius import paths
from armarius.gui.window import MainWindow
from tools import fixture_saga
from tools.ui_tweaker import address
from tools.ui_tweaker.session import Tweaker


@pytest.fixture(name="window")
def window_fixture(
    app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[MainWindow]:
    monkeypatch.setenv(paths.ENV_VAR, str(tmp_path))
    paths.sagas_dir().mkdir(parents=True)
    saga = paths.sagas_dir() / "tweak.armarius"
    fixture_saga.build(saga)
    window = MainWindow()
    window.resize(1280, 720)
    window.show()
    window.open_saga(saga)
    window.open_character("mag1")
    app.processEvents()
    yield window
    window.close()


def label(window: MainWindow, words: str) -> QLabel:
    return next(
        found
        for found in window.findChildren(QLabel)
        if found.isVisible() and found.text() == words
    )


def redraw(window: MainWindow) -> None:
    window.redraw_in_place()
    QApplication.processEvents()


def test_the_selected_thing_is_found_again_after_a_redraw(window: MainWindow) -> None:
    held: QWidget = label(window, "House")
    where = address.of(held)

    redraw(window)

    found = where.find(window)
    assert found is not None
    assert found is not held
    assert found is label(window, "House")


def test_a_thing_the_page_no_longer_shows_is_not_found(window: MainWindow) -> None:
    where = address.of(label(window, "House"))

    window.open_character("mag2")
    QApplication.processEvents()
    window.back()
    QApplication.processEvents()

    assert where.find(window) is None


class Blocks(QObject):
    """Counts the times a window is shut off by a modal one."""

    def __init__(self, watched: QWidget) -> None:
        super().__init__(watched)
        self.count = 0
        watched.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        self.count += event.type() == QEvent.Type.WindowBlocked
        return False


def test_the_panel_stays_usable_while_a_dialog_of_the_app_is_open(
    window: MainWindow,
) -> None:
    tweaker = Tweaker(window)
    panel, page = Blocks(tweaker.panel), Blocks(window)
    dialog = QDialog(window)
    QTimer.singleShot(0, dialog.accept)

    window.ask(dialog)

    assert (panel.count, page.count) == (0, 1)
    assert dialog.windowModality() == Qt.WindowModality.WindowModal
    tweaker.close()
