"""The UI tweaker's changes, offscreen and made from its panel: each is put on
the app's screens, kept through a redraw and taken off again."""

from __future__ import annotations

import pytest
from gui_kit import app_fixture  # noqa: F401
from PySide6.QtGui import QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from test_gui_ui_tweaker import (
    click,
    label,
    redraw,
    tweaker_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
)

from armarius.gui.window import MainWindow
from tools.ui_tweaker.describe import colour_of, spacing_of
from tools.ui_tweaker.session import Tweaker

LABEL, HEADING, PAGE_TITLE = 12, 14, 24


def select(tweaker: Tweaker, widget: QWidget) -> None:
    if not tweaker.inspecting:
        click(tweaker.panel.inspect)
    click(widget)


def choose(box: QComboBox, value: str) -> None:
    """Pick the choice that stands for `value`, as from the open list."""
    index = box.findData(value)
    assert index >= 0
    assert box.isEnabled()
    box.setCurrentIndex(index)
    box.activated.emit(index)


def write(tweaker: Tweaker, words: str) -> None:
    tweaker.panel.words.selectAll()
    QTest.keyClicks(tweaker.panel.words, words)


def sizes(window: MainWindow, *words: str) -> list[float]:
    return [label(window, each).font().pointSizeF() for each in words]


def test_a_change_to_all_alike_outlives_a_redraw_and_comes_off_clean(
    tweaker: Tweaker, window: MainWindow
) -> None:
    house = label(window, "House")
    before = house.font()
    select(tweaker, house)

    choose(tweaker.panel.role, "Heading")

    assert sizes(window, "House", "Prima") == [HEADING, HEADING]

    redraw(window)

    assert label(window, "House") is not house
    assert sizes(window, "House", "Prima") == [HEADING, HEADING]

    click(tweaker.panel.undo)

    assert label(window, "House").font() == before
    assert label(window, "House").styleSheet() == ""
    assert not tweaker.panel.undo.isEnabled()


def test_just_this_one_leaves_those_alike_as_they_were(
    tweaker: Tweaker, window: MainWindow
) -> None:
    select(tweaker, label(window, "House"))
    click(tweaker.panel.only)

    choose(tweaker.panel.role, "Heading")

    assert sizes(window, "House", "Prima") == [HEADING, LABEL]


def test_the_panel_says_how_many_are_alike(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    page = window.page()
    chips = [QPushButton(words, page) for words in ("All", "Magi", "Grogs")]
    for chip in chips:
        chip.setProperty("chosen", "of a test")
        chip.show()

    select(tweaker, chips[0])

    assert panel.all_alike.text() == "All 3 alike"
    assert (panel.all_alike.isChecked(), panel.only.isChecked()) == (True, False)

    click(panel.only)
    select(tweaker, chips[1])

    # Each thing chosen starts with all alike.
    assert panel.all_alike.isChecked()


def test_each_control_changes_the_thing_and_undo_takes_back_the_last(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    p = window.palette_
    select(tweaker, label(window, "House"))
    spacing = spacing_of(label(window, "House"))
    colour = colour_of(label(window, "House"), p)

    choose(panel.colour, "accent")
    choose(panel.step, "L")
    write(tweaker, "Domus")

    held = label(window, "Domus")
    assert colour_of(held, p) == "Accent"
    assert spacing_of(held) != spacing
    # Typing is one change, however many letters it takes.
    assert panel.count.text() == "3 changes"
    assert panel.words.text() == "Domus"

    click(panel.undo)
    held = label(window, "House")
    assert panel.words.text() == "House"
    assert spacing_of(held) != spacing

    click(panel.undo)
    assert spacing_of(held) == spacing
    assert colour_of(held, p) == "Accent"

    click(panel.undo)
    assert colour_of(held, p) == colour


def test_reset_takes_every_change_off(tweaker: Tweaker, window: MainWindow) -> None:
    select(tweaker, label(window, "House"))
    choose(tweaker.panel.role, "Heading")
    select(tweaker, label(window, "Prima"))
    write(tweaker, "Rank")

    click(tweaker.panel.reset)

    assert sizes(window, "House", "Prima") == [LABEL, LABEL]
    assert tweaker.panel.count.text() == "0 changes"


def test_a_change_is_there_again_after_going_to_another_screen(
    tweaker: Tweaker, window: MainWindow
) -> None:
    select(tweaker, label(window, "House"))
    choose(tweaker.panel.role, "Heading")
    write(tweaker, "Domus")

    window.open_worksheet("mag1")
    QApplication.processEvents()
    assert tweaker.changes.lost == []
    window.open_character("mag1")
    QApplication.processEvents()

    assert sizes(window, "Domus", "Prima") == [HEADING, HEADING]


def test_what_a_thing_cannot_be_given_is_greyed(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    controls = (panel.role, panel.colour, panel.words)
    assert not any(control.isEnabled() for control in (*controls, panel.only))

    plain = QWidget(window.page())
    plain.resize(40, 40)
    plain.show()
    select(tweaker, plain)

    assert not any(control.isEnabled() for control in controls)
    assert panel.only.isEnabled()


def test_the_text_box_takes_the_ink_of_a_theme_chosen_later(
    tweaker: Tweaker, window: MainWindow
) -> None:
    select(tweaker, label(window, "House"))

    tweaker.panel.mode.textActivated.emit("Dark")

    ink = QPalette.ColorRole.Text
    assert tweaker.panel.words.palette().color(ink) == QApplication.palette().color(ink)


def test_a_value_the_app_sets_on_a_changed_thing_is_kept(
    tweaker: Tweaker, window: MainWindow
) -> None:
    held = label(window, "House")
    select(tweaker, held)
    write(tweaker, "Domus")
    # Another change between them makes the second rewrite one of its own.
    choose(tweaker.panel.colour, "accent")
    write(tweaker, "Sodales")
    # The app's own words, that are also those of the change underneath.
    held.setText("Domus")

    for _ in range(3):
        click(tweaker.panel.undo)

    assert held.text() == "Domus"


def test_a_colour_is_the_themes_own_after_a_change_of_theme(
    tweaker: Tweaker, window: MainWindow
) -> None:
    select(tweaker, label(window, "House"))
    choose(tweaker.panel.colour, "accent")

    tweaker.panel.theme.textActivated.emit("Tremere")

    p = window.palette_
    assert colour_of(label(window, "House"), p) == "Accent"
    assert colour_of(label(window, "Prima"), p) == "Accent"


def test_a_thing_no_longer_alike_loses_the_change(
    tweaker: Tweaker, window: MainWindow
) -> None:
    chips = [QPushButton(words, window.page()) for words in ("All", "Magi")]
    for chip, chosen in zip(chips, (True, False), strict=True):
        chip.setProperty("chosen", chosen)
        chip.show()
    first, second = chips
    select(tweaker, second)
    choose(tweaker.panel.role, "Heading")
    assert [chip.font().pointSizeF() for chip in chips] == [LABEL, HEADING]

    first.setProperty("chosen", False)
    second.setProperty("chosen", True)
    QApplication.processEvents()

    assert [chip.font().pointSizeF() for chip in chips] == [HEADING, LABEL]


def test_a_change_to_what_holds_a_thing_leaves_that_thing_alone(
    tweaker: Tweaker, window: MainWindow
) -> None:
    holder, inside = QLabel("Holder", window.page()), QLabel("Inside")
    QVBoxLayout(holder).addWidget(inside)
    holder.show()
    before = inside.font().pointSizeF()
    select(tweaker, inside)
    click(tweaker.panel.only)
    choose(tweaker.panel.role, "Page title")
    click(tweaker.panel.undo)

    click(tweaker.panel.up)
    click(tweaker.panel.only)
    choose(tweaker.panel.role, "Page title")

    assert holder.font().pointSizeF() == PAGE_TITLE
    assert inside.font().pointSizeF() == before


@pytest.mark.parametrize("only", [True, False])
def test_a_thing_taken_off_its_screen_leaves_its_change_not_applied(
    tweaker: Tweaker, window: MainWindow, only: bool
) -> None:
    held = QPushButton("Of a test", window.page())
    held.setProperty("chosen", "of a test")
    held.show()
    select(tweaker, held)
    if only:
        click(tweaker.panel.only)
    choose(tweaker.panel.colour, "accent")
    assert tweaker.changes.lost == []

    held.hide()
    QApplication.processEvents()

    assert [change.describe() for change in tweaker.changes.lost] == [
        "Button “Of a test”, colour Label → Accent"
    ]
