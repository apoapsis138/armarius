"""The UI tweaker's changes, offscreen: each is put on the app's screens, kept
through a redraw and taken off again."""

from __future__ import annotations

from gui_kit import app_fixture  # noqa: F401
from test_gui_ui_tweaker import (
    label,
    redraw,
    tweaker_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
)

from armarius.gui.window import MainWindow
from tools.ui_tweaker.change_list import TypeChange, target_of
from tools.ui_tweaker.session import Tweaker


def test_a_change_to_all_alike_outlives_a_redraw_and_comes_off_clean(
    tweaker: Tweaker, window: MainWindow
) -> None:
    house = label(window, "House")
    before = house.font()
    target = target_of(house, window.palette_)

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
