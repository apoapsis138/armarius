"""The UI tweaker's changes, offscreen: each is put on the app's screens, kept
through a redraw and taken off again."""

from __future__ import annotations

from dataclasses import replace

from gui_kit import app_fixture  # noqa: F401
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout
from test_gui_ui_tweaker import (
    label,
    redraw,
    tweaker_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
)

from armarius.gui.window import MainWindow
from tools.ui_tweaker.change_list import (
    ColourChange,
    GapChange,
    TypeChange,
    WordsChange,
    target_of,
)
from tools.ui_tweaker.describe import colour_of
from tools.ui_tweaker.session import Tweaker


def test_a_change_to_all_alike_outlives_a_redraw_and_comes_off_clean(
    tweaker: Tweaker, window: MainWindow
) -> None:
    house = label(window, "House")
    before = house.font()
    target = target_of(house)

    tweaker.change(TypeChange(target, "Label · 12", "Heading"))

    def sizes() -> list[float]:
        words = ("House", "Prima")
        return [label(window, each).font().pointSizeF() for each in words]

    assert sizes() == [14, 14]

    redraw(window)

    assert label(window, "House") is not house
    assert sizes() == [14, 14]

    tweaker.undo()

    assert label(window, "House").font() == before
    assert label(window, "House").styleSheet() == ""


def test_a_value_the_app_sets_on_a_changed_thing_is_kept(
    tweaker: Tweaker, window: MainWindow
) -> None:
    held = label(window, "House")
    target = target_of(held)
    for words in ("Domus", "Sodales"):
        tweaker.change(WordsChange(target, "“House”", words))
    # The app's own words, that are also those of the change underneath.
    held.setText("Domus")

    tweaker.undo()
    tweaker.undo()

    assert held.text() == "Domus"


def test_a_colour_is_the_themes_own_after_a_change_of_theme(
    tweaker: Tweaker, window: MainWindow
) -> None:
    tweaker.change(ColourChange(target_of(label(window, "House")), "Label", "accent"))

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
    tweaker.change(TypeChange(target_of(second), "Label · 12", "Heading"))
    assert [chip.font().pointSizeF() for chip in chips] == [12, 14]

    first.setProperty("chosen", False)
    second.setProperty("chosen", True)
    QApplication.processEvents()

    assert [chip.font().pointSizeF() for chip in chips] == [14, 12]


def test_a_change_to_what_holds_a_thing_leaves_that_thing_alone(
    tweaker: Tweaker, window: MainWindow
) -> None:
    holder, inside = QLabel("Holder", window.page()), QLabel("Inside")
    QVBoxLayout(holder).addWidget(inside)
    holder.show()
    before = inside.font().pointSizeF()
    tweaker.change(TypeChange(replace(target_of(inside), only=True), "", "Page title"))
    tweaker.undo()

    tweaker.change(TypeChange(replace(target_of(holder), only=True), "", "Page title"))

    assert holder.font().pointSizeF() == 24
    assert inside.font().pointSizeF() == before


def test_a_thing_taken_off_its_screen_leaves_its_change_not_applied(
    tweaker: Tweaker, window: MainWindow
) -> None:
    held = label(window, "House")
    only = replace(target_of(held), only=True)
    tweaker.change(GapChange(only, "0 px", "M"))
    assert tweaker.changes.lost == []

    held.hide()
    QApplication.processEvents()

    assert [change.describe() for change in tweaker.changes.lost] == [
        "Label “House”, spacing 0 px → M · 12"
    ]
