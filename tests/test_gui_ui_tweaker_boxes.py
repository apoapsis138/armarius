"""The UI tweaker's "Add a box" tab, offscreen: a placeholder is put beside a
thing, resized and labelled, kept through a redraw and taken off again."""

from __future__ import annotations

import pytest
from gui_kit import app_fixture  # noqa: F401
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QWidget
from test_gui_ui_tweaker import (
    click,
    label,
    redraw,
    said,
    tweaker_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
)
from test_gui_ui_tweaker_arrange import button, drawn, select_section, settle
from test_gui_ui_tweaker_changes import select

from armarius.gui.window import MainWindow
from tools.ui_tweaker.address import shown_in
from tools.ui_tweaker.arrange import Side
from tools.ui_tweaker.box import Box, Size
from tools.ui_tweaker.outline import Outline
from tools.ui_tweaker.session import Tweaker


def boxes(window: MainWindow) -> list[Box]:
    settle()
    return [box for box in window.findChildren(Box) if box.isVisible()]


def labelled(window: MainWindow, words: str) -> Box:
    return next(box for box in boxes(window) if box.words == words)


def frame(window: MainWindow, widget: QWidget) -> QRect:
    settle()
    return QRect(widget.mapTo(window, QPoint(0, 0)), widget.size())


def add(tweaker: Tweaker, side: Side, size: Size) -> Box:
    """Add a box beside the selected thing; it is then the selected one."""
    click(tweaker.panel.sides[side])
    click(tweaker.panel.box_sizes[size])
    click(tweaker.panel.add_box)
    shown = boxes(tweaker.window)
    box = tweaker.selected
    assert isinstance(box, Box)
    assert box in shown
    return box


def relabel(tweaker: Tweaker, words: str) -> None:
    tweaker.panel.box_label.selectAll()
    QTest.keyClicks(tweaker.panel.box_label, words)


def gap(side: Side, box: QRect, thing: QRect) -> int:
    """How far `box` is clear of `thing` on that side of it."""
    return {
        "above": thing.top() - box.bottom(),
        "below": box.top() - thing.bottom(),
        "left": thing.left() - box.right(),
        "right": box.left() - thing.right(),
    }[side]


@pytest.mark.parametrize(
    ("chosen", "side", "size", "px"),
    [
        ("Prima", "above", "field", (200, 44)),
        ("Muscaria", "above", "card", (320, 120)),
        ("Prima", "below", "card", (320, 120)),
        ("Prima", "left", "button", (96, 28)),
        ("Muscaria", "right", "field", (200, 44)),
    ],
)
def test_a_box_goes_on_the_side_asked_for_of_a_whole_field(
    tweaker: Tweaker,
    window: MainWindow,
    chosen: str,
    side: Side,
    size: Size,
    px: tuple[int, int],
) -> None:
    before = drawn(window.page())
    select(tweaker, label(window, chosen))

    box = add(tweaker, side, size)

    assert (box.width(), box.height()) == px
    name = frame(window, label(window, "Prima"))
    value = frame(window, label(window, "Muscaria"))
    assert gap(side, frame(window, box), name.united(value)) > 0
    assert value.top() > name.top()
    assert said(tweaker)[:2] == ["Box", f"{px[0]} × {px[1]} px"]
    assert tweaker.panel.count.text() == "1 change"

    click(tweaker.panel.undo)
    assert drawn(window.page()) == before
    assert not boxes(window)


@pytest.mark.parametrize("side", ["above", "below", "left", "right"])
def test_a_box_goes_beside_a_button_and_a_section(
    tweaker: Tweaker, window: MainWindow, side: Side
) -> None:
    before = drawn(window.page())
    select(tweaker, button(window, "In Play"))
    box = add(tweaker, side, "button")
    beside = frame(window, button(window, "In Play"))
    assert gap(side, frame(window, box), beside) > 0

    select_section(tweaker, "Hermetic Background")
    box = add(tweaker, side, "card")
    title = frame(window, label(window, "Hermetic Background"))
    assert gap(side, frame(window, box), title) > 0

    click(tweaker.panel.reset)
    assert drawn(window.page()) == before


def test_a_box_is_resized_and_labelled_through_a_redraw_and_undone(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    select(tweaker, label(window, "House"))
    add(tweaker, "right", "field")
    narrower, width, wider = panel.dimensions["width"]
    _, height, taller = panel.dimensions["height"]

    click(wider)
    click(wider)
    click(taller)
    relabel(tweaker, "Parens")

    def shown() -> tuple[int, int, str]:
        (box,) = boxes(window)
        assert tweaker.selected is box
        assert (width.text(), height.text(), panel.box_label.text()) == (
            f"{box.width()} px",
            f"{box.height()} px",
            box.words,
        )
        return box.width(), box.height(), box.words

    # At once, or it would jump at every press.
    click(wider)
    outline, box = tweaker.window.findChildren(Outline)[-1], tweaker.selected
    assert box is not None
    around = box.mapTo(window, QPoint(0, 0)) - QPoint(2, 2)
    settle()
    assert outline.pos() == around == frame(window, box).topLeft() - QPoint(2, 2)
    click(narrower)

    assert shown() == (248, 52, "Parens")
    # Pressing on, like typing on, is one change.
    assert panel.count.text() == "4 changes"
    assert said(tweaker)[0] == "Box “Parens”"
    relabelled = tweaker.changes.changes[-1].describe()
    assert relabelled == "Box, label “” → “Parens”"

    redraw(window)
    assert shown() == (248, 52, "Parens")

    click(panel.undo)
    click(panel.undo)
    assert shown() == (248, 44, "")
    click(narrower)
    click(narrower)
    # Back at what it was, it is no change.
    assert (shown(), panel.count.text()) == ((200, 44, ""), "1 change")


def test_a_box_is_there_when_its_screen_is_opened_again(
    tweaker: Tweaker, window: MainWindow
) -> None:
    select(tweaker, label(window, "House"))
    add(tweaker, "right", "field")
    relabel(tweaker, "Parens")

    window.open_page("saga")
    QApplication.processEvents()
    assert not boxes(window)
    assert tweaker.selected is None
    assert tweaker.panel.lost.isHidden()

    window.open_character("mag1")
    QApplication.processEvents()
    (box,) = boxes(window)
    assert box.words == "Parens"
    beside = frame(window, label(window, "House"))
    assert gap("right", frame(window, box), beside) > 0


def test_a_box_gets_no_smaller_than_can_be_seen(
    tweaker: Tweaker, window: MainWindow
) -> None:
    select(tweaker, label(window, "House"))
    add(tweaker, "right", "button")
    for less, _, _ in tweaker.panel.dimensions.values():
        for _ in range(9):
            click(less)
        assert not less.isEnabled()
    (box,) = boxes(window)
    assert (box.width(), box.height()) == (24, 12)


def test_a_box_goes_on_growing_while_plus_is_held(
    tweaker: Tweaker, window: MainWindow
) -> None:
    select(tweaker, label(window, "House"))
    add(tweaker, "right", "button")
    _, _, taller = tweaker.panel.dimensions["height"]

    QTest.mousePress(taller, Qt.MouseButton.LeftButton)
    for _ in range(100):
        QTest.qWait(50)
        if boxes(window)[0].height() >= 28 + 2 * 8:
            break
    QTest.mouseRelease(taller, Qt.MouseButton.LeftButton)

    assert boxes(window)[0].height() >= 28 + 2 * 8
    assert tweaker.panel.count.text() == "2 changes"


def test_only_a_selected_box_can_be_resized_or_labelled(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel

    def enabled() -> list[bool]:
        presses = [
            b for less, _, more in panel.dimensions.values() for b in (less, more)
        ]
        return [each.isEnabled() for each in (*presses, panel.box_label)]

    assert (panel.add_box.isEnabled(), any(enabled())) == (False, False)
    select(tweaker, label(window, "House"))
    assert (panel.add_box.isEnabled(), any(enabled())) == (True, False)

    add(tweaker, "below", "card")
    assert all(enabled())
    # It is the tweaker's own, so there is no look of the app's to change.
    assert not (panel.role.isEnabled() or panel.step.isEnabled())
    assert not (panel.words.isEnabled() or panel.all_alike.isEnabled())


def test_show_original_takes_a_box_off_and_brings_it_back_selected(
    tweaker: Tweaker, window: MainWindow
) -> None:
    before = drawn(window.page())
    select(tweaker, label(window, "House"))
    add(tweaker, "right", "field")
    relabel(tweaker, "Parens")

    click(tweaker.panel.original)
    assert drawn(window.page()) == before
    panel = tweaker.panel
    controls = (*panel.sides.values(), *panel.box_sizes.values(), panel.add_box)
    assert not any(control.isEnabled() for control in controls)

    click(tweaker.panel.original)
    assert tweaker.selected is labelled(window, "Parens")


def test_a_box_goes_with_the_thing_it_is_beside_and_comes_back_with_it(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel, house = tweaker.panel, label(window, "House")
    select(tweaker, house)
    add(tweaker, "right", "field")
    relabel(tweaker, "Parens")
    box = labelled(window, "Parens")
    select(tweaker, label(window, "Wizard's Sigil"))
    click(panel.beside)

    house.hide()
    click(box)

    assert panel.said.text() == "Can't put it there: that has gone from the screen."
    assert panel.count.text() == "2 changes · 2 not applied"

    # What is not applied is not judged while no change is on.
    click(panel.original)
    house.show()
    settle()
    assert panel.count.text() == "2 changes · 2 not applied"
    click(panel.original)
    assert labelled(window, "Parens").isVisible()
    assert panel.count.text() == "2 changes"


def test_a_card_is_not_named_after_a_box_in_it(
    tweaker: Tweaker, window: MainWindow
) -> None:
    select(tweaker, label(window, "House"))
    add(tweaker, "right", "field")
    relabel(tweaker, "Parens")
    box = labelled(window, "Parens")
    holder = box.parentWidget()
    assert holder is not None
    assert box not in shown_in(holder)


def test_boxes_are_told_apart_and_arranged_as_any_thing_is(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    before = drawn(window.page())
    select(tweaker, label(window, "House"))
    for words in ("One", "Two"):
        add(tweaker, "right", "button")
        relabel(tweaker, words)

    def along() -> list[str]:
        shown = boxes(window)
        return [b.words for b in sorted(shown, key=lambda b: frame(window, b).x())]

    assert along() == ["One", "Two"]
    click(panel.arrows["left"])
    assert along() == ["Two", "One"]

    select(tweaker, labelled(window, "One"))
    click(panel.hide_it)
    assert (along(), panel.hide_it.text()) == (["Two"], "Show")
    click(panel.hide_it)

    # A thing of the app's can go beside a box, too.
    select(tweaker, label(window, "Wizard's Sigil"))
    click(panel.beside)
    click(labelled(window, "One"))
    redraw(window)
    one = frame(window, labelled(window, "One"))
    assert gap("right", frame(window, label(window, "Wizard's Sigil")), one) > 0
    assert panel.lost.isHidden()

    click(panel.reset)
    assert drawn(window.page()) == before
    assert not boxes(window)


def test_a_box_below_a_lone_label_is_not_taken_for_its_value(
    tweaker: Tweaker, window: MainWindow
) -> None:
    title = label(window, "At a Glance")
    select(tweaker, title)
    add(tweaker, "below", "button")

    click(tweaker.panel.hide_it)

    assert not boxes(window)
    assert title.isVisible()


def test_a_box_in_a_table_is_refused_and_said(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    before = drawn(window.page())
    trait = select_section(tweaker, "Personality Traits (3)").findChildren(QLabel)[-1]
    select(tweaker, trait)

    click(panel.add_box)

    assert panel.box_said.text() == (
        "Can't add a box there: this is a table, whose columns line up across rows."
    )
    assert (panel.count.text(), boxes(window)) == ("0 changes", [])
    assert tweaker.selected is trait
    assert drawn(window.page()) == before

    select(tweaker, label(window, "House"))
    assert not panel.box_said.text()


def test_a_box_is_drawn_in_the_colours_of_the_theme_switched_to(
    tweaker: Tweaker, window: MainWindow
) -> None:
    select(tweaker, label(window, "House"))
    add(tweaker, "right", "card")

    def border() -> set[str]:
        (box,) = boxes(window)
        picture = box.grab().toImage()
        return {picture.pixelColor(x, 1).name() for x in range(8, 60)}

    light = border()
    tweaker.panel.mode.textActivated.emit("Dark")

    assert window.palette_["dim"].lower() in border() - light
