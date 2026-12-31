"""The UI tweaker's handover, offscreen: the changes copied as a list, and
saved with pictures of the app before and after them."""

from __future__ import annotations

from gui_kit import app_fixture  # noqa: F401
from PySide6.QtWidgets import QAbstractScrollArea
from test_gui_ui_tweaker import (
    click,
    label,
    tweaker_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
)
from test_gui_ui_tweaker_arrange import settle
from test_gui_ui_tweaker_boxes import add, boxes, relabel
from test_gui_ui_tweaker_changes import choose, select, write

from armarius.gui.window import MainWindow
from tools.ui_tweaker.box import Box
from tools.ui_tweaker.handover import listing
from tools.ui_tweaker.session import Tweaker


def page_scroll(window: MainWindow) -> QAbstractScrollArea:
    """What the page's own column scrolls in: the tallest on show."""
    areas = window.page().findChildren(QAbstractScrollArea)
    return max(
        (area for area in areas if area.isVisible()),
        key=lambda area: area.verticalScrollBar().maximum(),
    )


def enlarge(tweaker: Tweaker, name: str, presses: int) -> None:
    for _ in range(presses):
        click(tweaker.panel.shared[name][2])


def test_pictures_show_before_and_after_and_leave_the_app_as_it_was(
    tweaker: Tweaker, window: MainWindow
) -> None:
    settle()
    plain = window.grab().toImage()
    enlarge(tweaker, "Value", 6)
    select(tweaker, label(window, "Prima"))
    add(tweaker, "below", "card")
    relabel(tweaker, "Sept")
    bar = page_scroll(window).verticalScrollBar()
    bar.setValue(bar.maximum())
    # The outline follows a scroll only once the thing is looked for again.
    tweaker.look_again()
    settle()
    down, shown = bar.value(), window.grab().toImage()
    assert down > 0

    before, after = tweaker.pictures()

    settle()
    assert page_scroll(window).verticalScrollBar().value() == down
    assert window.grab().toImage() == shown
    assert isinstance(tweaker.selected, Box)
    assert tweaker.selected.words == "Sept"
    assert not tweaker.changes.original
    # Without the outline round the box, which the window itself still has.
    tweaker.select(None)
    page_scroll(window).verticalScrollBar().setValue(down)
    settle()
    assert after.toImage() == window.grab().toImage()

    click(tweaker.panel.original)
    page_scroll(window).verticalScrollBar().setValue(down)
    settle()
    original = window.grab().toImage()
    assert before.toImage() == original
    assert tweaker.pictures()[0].toImage() == original
    assert tweaker.changes.original
    settle()
    assert window.grab().toImage() == original
    assert not boxes(window)
    page_scroll(window).verticalScrollBar().setValue(0)
    settle()
    assert window.grab().toImage() == plain


def test_the_list_names_each_change_by_screen_section_and_thing(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    select(tweaker, label(window, "House"))
    write(tweaker, "House of Hermes")
    select(tweaker, label(window, "Prima"))
    click(panel.only)
    choose(panel.colour, "accent")
    click(panel.arrows["left"])
    add(tweaker, "right", "field")
    relabel(tweaker, "Sept")
    click(panel.dimensions["width"][2])
    enlarge(tweaker, "Value", 2)
    window.open_worksheet("mag1")
    settle()

    assert listing(tweaker.changes.told, "Tried here").splitlines() == [
        "UI tweaker: 7 changes",
        "Tried here",
        "",
        "Whole app",
        "- Shared Value, 12.5 pt → 13.5 pt",
        "",
        "Sagas › Matrix › Leandro, Description",
        "- Label “House”, in “Hermetic Background”:"
        " text “House” → “House of Hermes”  (all alike)",
        "- Label “Prima”, in “Hermetic Background”:"
        " colour Label → Accent  (this one only)",
        "- Label “Prima”, in “Hermetic Background”: moved left",
        "- Label “Prima”, in “Hermetic Background”: field box added to the right",
        "- Box, in “Hermetic Background”: label “” → “Sept”",
        "- Box “Sept”, in “Hermetic Background”: width 200 → 224 px",
    ]
