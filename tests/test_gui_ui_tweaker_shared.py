"""The UI tweaker's "Shared" tab, offscreen: what the whole app shares is
changed from the panel, and put back."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from gui_kit import app_fixture  # noqa: F401
from PySide6.QtCore import QCoreApplication, QEvent, QPoint
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QAbstractButton, QDialog, QWidget
from test_gui_ui_tweaker import (
    click,
    label,
    redraw,
    said,
    tweaker_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
)
from test_gui_ui_tweaker_arrange import (
    button,
    drawn,
    in_order,
    select_section,
    settle,
)
from test_gui_ui_tweaker_changes import choose, select, sizes

import armarius.gui
from armarius.gui.style import tokens
from armarius.gui.style.pieces import Card
from armarius.gui.window import MainWindow
from tools.ui_tweaker import scale
from tools.ui_tweaker.session import Tweaker


def press(tweaker: Tweaker, name: str, times: int = 1) -> None:
    """Press plus beside a shared value, or minus for fewer than none."""
    less, _, more = tweaker.panel.shared[name]
    for _ in range(abs(times)):
        click(more if times > 0 else less)
        # Outside Qt's own loop, the pages drawn before pile up.
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    settle()


def choose_mode(tweaker: Tweaker, mode: str) -> None:
    tweaker.panel.mode.setCurrentText(mode)
    tweaker.panel.mode.textActivated.emit(mode)
    settle()


def reads(tweaker: Tweaker, name: str) -> str:
    return tweaker.panel.shared[name][1].text().partition(" · ")[0]


def notes(tweaker: Tweaker) -> list[str]:
    return [n.text() for n in tweaker.panel.shared_notes if not n.isHidden()]


def test_a_type_size_changes_everywhere_and_goes_back(
    tweaker: Tweaker, window: MainWindow
) -> None:
    before = drawn(window)
    select(tweaker, label(window, "Muscaria"))

    press(tweaker, "Value", 5)

    assert sizes(window, "Muscaria", "House") == pytest.approx([15, 12], abs=1e-3)
    assert said(tweaker)[1] == "Value style · EB Garamond · 15 pt"
    assert reads(tweaker, "Value") == "15 pt"
    assert tweaker.panel.count.text() == "1 change"
    assert tweaker.panel.role.currentText() == "Value · 15"

    redraw(window)
    assert sizes(window, "Muscaria") == pytest.approx([15], abs=1e-3)

    click(tweaker.panel.original)
    assert sizes(window, "Muscaria") == [12.5]
    assert reads(tweaker, "Value") == "12.5 pt"
    assert not any(b.isEnabled() for b in tweaker.panel.shared["Value"][::2])
    click(tweaker.panel.original)
    assert sizes(window, "Muscaria") == pytest.approx([15], abs=1e-3)

    click(tweaker.panel.undo)
    click(tweaker.panel.inspect)
    assert tweaker.panel.count.text() == "0 changes"
    assert drawn(window) == before


def test_a_spacing_step_reaches_the_top_bar_and_a_card_drawn_after(
    tweaker: Tweaker, window: MainWindow
) -> None:
    def along() -> int:
        crumbs = window.findChildren(QAbstractButton)
        sagas = next(c for c in crumbs if c.isVisible() and c.text() == "Sagas")
        return sagas.mapTo(window, QPoint(0, 0)).x()

    def pad() -> int:
        card = Card(window.palette_)
        return card.column.contentsMargins().left()

    first = along(), pad()

    click(tweaker.panel.groups["Spacing"])
    press(tweaker, "M", 6)

    assert (along(), pad()) == (first[0] + 6, first[1] + 6)
    assert tweaker.panel.step.itemText(2) == "M · 18"

    click(tweaker.panel.reset)
    settle()
    assert (along(), pad()) == first


def test_a_width_is_the_next_dialogs_and_picker_follows_wide_until_changed(
    tweaker: Tweaker, window: MainWindow
) -> None:
    widths: list[int] = []

    def ask(dialog: QDialog) -> int:
        widths.append(dialog.width())
        return 0

    window.ask = ask

    def opened() -> list[int]:
        widths.clear()
        click(button(window, "Edit"))
        click(button(window, "Choose tradition"))
        return list(widths)

    first = opened()
    click(tweaker.panel.groups["Widths"])
    press(tweaker, "Wide", 2)
    assert opened() == [width + 40 for width in first] == [760, 760]

    press(tweaker, "Picker", -1)
    press(tweaker, "Wide", 1)
    assert opened() == [780, 740]
    assert (reads(tweaker, "Wide"), reads(tweaker, "Picker")) == ("780 px", "740 px")

    click(tweaker.panel.reset)
    assert opened() == first


def test_what_the_window_built_once_follows_too(
    tweaker: Tweaker, window: MainWindow
) -> None:
    window.close_saga()
    window.redraw()
    window.help.open()
    for name in ("Heading", "Value", "XS", "M"):
        press(tweaker, name, 3)
    choose_mode(tweaker, "Dark")

    def made(top: MainWindow) -> list[object]:
        settle()
        shown = [w for w in top.findChildren(QWidget) if w.isVisible()]
        return [(type(w), w.font().pointSizeF(), w.geometry()) for w in shown]

    changed = made(window)
    fresh = MainWindow()
    fresh.resize(window.size())
    fresh.show()
    fresh.help.open()
    assert changed == made(fresh)
    fresh.close()


def test_the_lines_name_who_uses_the_value_last_changed(tweaker: Tweaker) -> None:
    panel = tweaker.panel
    files = Path(armarius.gui.__file__).parent.rglob("*.py")
    naming = [f for f in files if re.search(r"\bHEADING\b", f.read_text("utf-8"))]
    users = len(naming) - 1  # but for `tokens`, where it is set
    # The first told of is Value, whose 12.5 is typed into these two.
    left = "Numbers written in the code don't follow: Hall, Season dial."
    panel.tabs.setCurrentIndex(3)
    assert notes(tweaker)[1] == left

    press(tweaker, "Heading")

    assert panel.shared["Heading"][1].text() == f"14.5 pt · used by {users}"
    assert notes(tweaker) == [
        f"Heading: Cards, Character sheet, Characteristic cards and {users - 3} more.",
        "Numbers written in the code don't follow.",
    ]

    click(panel.groups["Widths"])
    assert notes(tweaker) == [
        "Wide: Fields dialog, Form window, Join.",
        "Picker follows Wide until it is changed itself.",
        "Numbers written in the code don't follow.",
    ]
    assert [
        name for name, (less, _, _) in panel.shared.items() if less.isVisible()
    ] == [*scale.GROUPS["Widths"].members]


def test_the_warning_counts_style_sheets_and_named_spacing() -> None:
    assert "Sheet" in scale.left_behind("M")  # `padding: 4px 12px`
    assert {"Covenant", "Familiar"} <= {*scale.left_behind("L")}  # `spacing=18`
    assert "Sheet parts" in scale.left_behind("XL")  # `spacing: int = 24`
    # A value written into a style sheet by its name does follow.
    assert "Pills" not in scale.left_behind("S")


def test_steps_of_one_size_are_named_only_where_one_was_chosen(
    tweaker: Tweaker, window: MainWindow
) -> None:
    select(tweaker, label(window, "House"))
    choose(tweaker.panel.step, "M")
    assert said(tweaker)[3].endswith("spacing 12 px · M")

    press(tweaker, "S", 4)

    assert said(tweaker)[3].endswith("spacing 12 px")
    assert tweaker.panel.step.currentText() == "M · 12"
    click(tweaker.panel.undo)
    assert said(tweaker)[3].endswith("spacing 12 px · M")


@pytest.mark.parametrize(
    ("group", "name", "presses", "least"),
    [
        ("Type sizes", "Hint", 10, "6 pt"),
        ("Spacing", "XS", 3, "1 px"),
        ("Widths", "Narrow", 11, "200 px"),
    ],
)
def test_minus_stops_at_the_least(
    tweaker: Tweaker, group: str, name: str, presses: int, least: str
) -> None:
    less, _, more = tweaker.panel.shared[name]
    click(tweaker.panel.groups[group])

    press(tweaker, name, 1 - presses)
    assert less.isEnabled()
    press(tweaker, name, -1)

    assert reads(tweaker, name) == least
    assert (less.isEnabled(), more.isEnabled()) == (False, True)


def test_a_run_of_presses_back_to_the_first_is_no_change(tweaker: Tweaker) -> None:
    press(tweaker, "Label", 2)
    press(tweaker, "Label", -1)
    press(tweaker, "Value", 1)
    assert tweaker.panel.count.text() == "2 changes"

    click(tweaker.panel.undo)
    press(tweaker, "Label", -1)

    assert tweaker.panel.count.text() == "0 changes"


def test_it_stands_with_changes_to_one_thing_and_an_arrangement(
    tweaker: Tweaker, window: MainWindow
) -> None:
    before = drawn(window)
    select(tweaker, label(window, "House"))
    choose(tweaker.panel.role, "Heading")
    alike = tweaker.panel.all_alike.text()
    select_section(tweaker, "Hermetic Background")
    click(tweaker.panel.arrows["up"])
    moved = in_order(window, "At a Glance", "Hermetic Background")

    # Two roles come to one size, and are still told apart.
    press(tweaker, "Label", 4)
    press(tweaker, "Heading", 1)

    assert sizes(window, "House", "Age") == pytest.approx([14.5, 14.5], abs=1e-3)
    assert in_order(window, "At a Glance", "Hermetic Background") == moved
    assert tweaker.panel.count.text() == "4 changes"
    select(tweaker, label(window, "House"))
    assert tweaker.panel.all_alike.text() == alike
    assert said(tweaker)[1].startswith("Heading style")
    press(tweaker, "Label", 1)
    select(tweaker, label(window, "Muscaria"))
    assert said(tweaker)[1].startswith("Value style")

    click(tweaker.panel.inspect)
    click(tweaker.panel.reset)
    assert drawn(window) == before


def test_the_panel_keeps_its_size_and_takes_a_new_theme(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    click(panel.inspect)

    def look() -> list[object]:
        settle()
        return [
            (type(w), w.font().pointSizeF(), w.sizeHint())
            for w in (
                panel.tabs.tabBar(),
                panel.undo,
                panel.mode,
                panel.mode.view(),
                panel.words,
                panel.inspect,
            )
        ]

    before = look()
    for name in ("Value", "Data", "Hint"):
        press(tweaker, name, 6)
    assert look() == before

    choose_mode(tweaker, "Dark")

    assert look() == before
    assert sizes(window, "Muscaria") == pytest.approx([15.5], abs=1e-3)
    press(tweaker, "Value", -1)
    dark = window.palette_["foreground"]
    said_in = panel.shared["Value"][1].palette()
    assert said_in.color(QPalette.ColorRole.WindowText).name() == dark.lower()
    click(panel.reset)
    assert panel.styleSheet() == ""
    assert look() == before
    # Its own style sheet gone, it takes the app's again.
    ink = panel.undo.palette().buttonText().color().name()
    choose_mode(tweaker, "Light")
    assert panel.undo.palette().buttonText().color().name() != ink
    choose_mode(tweaker, "Dark")
    assert panel.undo.palette().buttonText().color().name() == ink


def test_closing_puts_every_value_back(tweaker: Tweaker, window: MainWindow) -> None:
    first = {name: scale.value(name) for name in tweaker.panel.shared}
    press(tweaker, "Data", 8)
    press(tweaker, "Wide", 3)

    tweaker.close()

    assert {name: scale.value(name) for name in tweaker.panel.shared} == first
    assert tokens.SPACING == tuple(scale.step_named(name) for name in scale.STEPS)
    assert not window.isVisible()
