"""The developer's UI tweaker, offscreen: the app's own window on the fixture
saga, with the tweaker's panel beside it."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from gui_kit import app_fixture  # noqa: F401
from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QPaintEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QLabel,
    QListWidget,
    QPushButton,
    QWidget,
)

from armarius import paths
from armarius.gui.style.pieces import Card
from armarius.gui.window import MainWindow
from armarius.seats import DESKTOP, TABLE
from tools.ui_tweaker import address
from tools.ui_tweaker.__main__ import open_on_a_copy
from tools.ui_tweaker.describe import drawn_as_one_piece
from tools.ui_tweaker.session import Tweaker


@pytest.fixture(name="tweaker")
def tweaker_fixture(
    app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Tweaker]:
    monkeypatch.setenv(paths.ENV_VAR, str(tmp_path))
    tweaker = open_on_a_copy(tmp_path)
    tweaker.window.open_character("mag1")
    app.processEvents()
    yield tweaker
    tweaker.close()


@pytest.fixture(name="window")
def window_fixture(tweaker: Tweaker) -> MainWindow:
    return tweaker.window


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
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel, page = Blocks(tweaker.panel), Blocks(window)
    dialog = QDialog(window)
    QTimer.singleShot(0, dialog.accept)

    window.ask(dialog)

    assert (panel.count, page.count) == (0, 1)


def said(tweaker: Tweaker) -> list[str]:
    card = tweaker.panel.card
    assert card is not None
    return [found.text() for found in card.findChildren(QLabel)]


def click(widget: QWidget) -> None:
    QTest.mouseClick(widget, Qt.MouseButton.LeftButton)


def test_a_click_selects_only_while_inspecting(
    tweaker: Tweaker, window: MainWindow
) -> None:
    edit = next(
        found
        for found in window.findChildren(QPushButton)
        if found.isVisible() and found.text().strip() == "Edit" and found.isEnabled()
    )
    pressed: list[bool] = []
    edit.clicked.disconnect()
    edit.clicked.connect(lambda: pressed.append(True))

    click(tweaker.panel.inspect)
    click(edit)

    assert (tweaker.selected, pressed) == (edit, [])
    assert said(tweaker)[0] == "Button “Edit”"

    click(tweaker.panel.inspect)
    click(edit)

    assert (tweaker.selected, pressed) == (None, [True])


def test_the_readout_names_the_role_colour_and_spacing(
    tweaker: Tweaker, window: MainWindow
) -> None:
    click(tweaker.panel.inspect)
    click(label(window, "House"))

    title, style, colour, spacing, warning = said(tweaker)

    assert title == "Label “House”"
    assert style == "Label style · EB Garamond · 12 pt"
    assert colour.startswith("Label colour · ")
    assert spacing.startswith("Margins 0 px · spacing ")
    assert "one-off" in warning


def test_up_a_level_selects_what_holds_it(tweaker: Tweaker, window: MainWindow) -> None:
    click(tweaker.panel.inspect)
    held = label(window, "House")
    click(held)

    click(tweaker.panel.up)

    assert tweaker.selected is held.parentWidget()


def test_the_selection_and_its_outline_follow_a_change_of_theme(
    tweaker: Tweaker, window: MainWindow
) -> None:
    click(tweaker.panel.inspect)
    click(label(window, "House"))

    tweaker.panel.mode.textActivated.emit("Dark")
    QApplication.processEvents()
    tweaker.look_again()

    assert window.dark
    assert tweaker.selected is label(window, "House")


def test_leaving_the_screen_lets_the_selection_go(
    tweaker: Tweaker, window: MainWindow
) -> None:
    click(tweaker.panel.inspect)
    click(label(window, "House"))

    window.back()
    QApplication.processEvents()
    tweaker.look_again()

    assert (tweaker.selected, tweaker.inspecting) == (None, True)


def test_only_a_painted_leaf_is_drawn_as_one_piece(window: MainWindow) -> None:
    card = next(
        found for found in window.findChildren(Card) if found.findChildren(QWidget)
    )

    class Painted(QWidget):
        def paintEvent(self, event: QPaintEvent) -> None:
            pass

    assert not drawn_as_one_piece(card)
    assert not drawn_as_one_piece(label(window, "House"))
    assert drawn_as_one_piece(Painted(window))


def test_player_view_reads_for_the_table_and_back(
    tweaker: Tweaker, window: MainWindow
) -> None:
    def chapters() -> list[str]:
        QApplication.processEvents()
        rail = next(
            found
            for found in window.page().findChildren(QListWidget)
            if found.isVisible()
        )
        return [rail.item(row).text() for row in range(rail.count())]

    assert "Secrets" in chapters()

    click(tweaker.panel.player)

    assert window.viewer == TABLE
    assert "Secrets" not in chapters()

    click(tweaker.panel.storyguide)

    assert window.viewer == DESKTOP
    assert "Secrets" in chapters()


def test_the_panel_sets_theme_and_size_and_esc_in_it_leaves_the_page(
    tweaker: Tweaker, window: MainWindow
) -> None:
    trail = window.crumb_names()

    tweaker.panel.theme.textActivated.emit("Tremere")
    tweaker.panel.size_choice.activated.emit(1)
    QTest.keyClick(tweaker.panel, Qt.Key.Key_Escape)

    assert window.theme.name == "Tremere"
    assert (window.width(), window.height()) == (1366, 768)
    assert window.crumb_names() == trail
