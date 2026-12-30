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
    QLineEdit,
    QListWidget,
    QPushButton,
    QWidget,
)

from armarius import paths
from armarius.gui import joined
from armarius.gui.plain_text import plain_label, rich_label
from armarius.gui.style.ornaments import FleuronRule
from armarius.gui.style.pieces import Card
from armarius.gui.window import MainWindow
from armarius.seats import DESKTOP, TABLE
from tools.ui_tweaker import address
from tools.ui_tweaker.__main__ import open_on_a_copy
from tools.ui_tweaker.address import words_of
from tools.ui_tweaker.describe import describe, drawn_as_one_piece
from tools.ui_tweaker.outline import Outline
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


def test_each_thing_on_the_screen_is_found_by_its_own_address(
    window: MainWindow,
) -> None:
    shown = [w for w in window.findChildren(QWidget) if w.isVisible()]
    # One in a window of its own is found from that window.
    shown = [w for w in shown if w.window() is window]

    assert [w for w in shown if address.of(w).find(window) is not w] == []


def test_a_thing_the_page_no_longer_shows_is_let_go(
    tweaker: Tweaker, window: MainWindow
) -> None:
    click(tweaker.panel.inspect)
    click(label(window, "House"))

    label(window, "House").hide()
    tweaker.look_again()

    assert tweaker.selected is None
    assert not any(o.isVisible() for o in window.findChildren(Outline))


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
    form = QDialog(window)
    # As a picker's Read in full does: a dialog's own dialog, run by itself.
    nested = QDialog(form)
    seen: list[object] = []

    def use_the_panel() -> None:
        click(tweaker.panel.player)
        # Read before Inspect, which redraws the panel by itself.
        player = tweaker.panel.player
        seen.extend((player.isEnabled(), player.isChecked()))
        click(tweaker.panel.inspect)
        seen.append(tweaker.inspecting)
        seen.append(window.viewer)
        nested.accept()

    def open_nested() -> None:
        QTimer.singleShot(0, use_the_panel)
        nested.exec()
        form.accept()

    QTimer.singleShot(0, open_nested)

    window.ask(form)

    assert seen == [False, False, True, DESKTOP]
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
    assert spacing == "Margins 0 px · spacing 24 px · XL across, 8 px · S down"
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
    held = label(window, "House")
    assert tweaker.selected is held
    outline = next(o for o in window.findChildren(Outline) if o.isVisible())
    corner = held.mapTo(window, held.rect().topLeft())
    assert outline.geometry().contains(corner)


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


def test_player_view_keeps_hold_of_a_thing_it_still_shows(
    tweaker: Tweaker, window: MainWindow
) -> None:
    click(tweaker.panel.inspect)
    click(label(window, "House"))

    click(tweaker.panel.player)

    assert tweaker.selected is label(window, "House")


def test_up_a_level_right_after_a_redraw_starts_from_the_new_widget(
    tweaker: Tweaker, window: MainWindow
) -> None:
    click(tweaker.panel.inspect)
    click(label(window, "House"))

    redraw(window)
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    click(tweaker.panel.up)

    assert tweaker.selected is label(window, "House").parentWidget()


def test_words_that_look_like_markup_are_read_as_written(window: MainWindow) -> None:
    assert words_of(plain_label("A <b> B")) == "A <b> B"
    assert words_of(QPushButton("<none>", window)) == "<none>"


def test_the_readout_knows_a_house_themes_headings_links_and_fields(
    tweaker: Tweaker, window: MainWindow
) -> None:
    tweaker.panel.theme.textActivated.emit("Tremere")
    QApplication.processEvents()
    p = window.palette_

    def held(words: str) -> QLabel:
        return next(
            found
            for found in window.findChildren(QLabel)
            if found.isVisible() and words_of(found) == words
        )

    assert describe(held("At a Glance"), p).lines[0].startswith("Heading style")
    assert describe(held("Criamon"), p).lines[1].startswith("Heading colour")
    field = QLineEdit(window)
    assert " pt" in describe(field, p).lines[0]


def test_a_painted_leaf_on_the_page_says_so(
    tweaker: Tweaker, window: MainWindow
) -> None:
    click(tweaker.panel.inspect)
    click(next(f for f in window.page().findChildren(FleuronRule) if f.isVisible()))

    assert said(tweaker)[1].startswith("Drawn as one piece")


def test_no_saga_but_its_own_can_be_opened_until_it_closes(
    tweaker: Tweaker, window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    told: list[str] = []
    monkeypatch.setattr(window, "tell", lambda title, words: told.append(title))
    window.back()
    window.back()
    QApplication.processEvents()

    for words in ("Open a Saga File", "Join a Saga"):
        click(
            next(
                found
                for found in window.findChildren(QPushButton)
                if found.isVisible() and found.text().strip() == words
            )
        )

    assert told == ["Not in the UI Tweaker"] * 2

    refused = joined.join_saga
    tweaker.close()

    assert joined.join_saga is not refused
    assert window.choose_file == MainWindow.choose_file.__get__(window)


def test_words_in_more_than_one_colour_are_not_given_one(
    tweaker: Tweaker, window: MainWindow
) -> None:
    mixed = rich_label('Body <span style="color:#123456">aside</span>', window)

    assert describe(mixed, window.palette_).lines[1].startswith("Several colours")
