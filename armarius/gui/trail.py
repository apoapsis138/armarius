"""The trail across the top of the window: a crumb for each page, the one on
show last, and the title bar's Help, Settings and window controls."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from ..paths import APP_NAME
from . import pictures, widgets
from .plain_text import set_plain_tooltip
from .style.frame import BarRule, DragStrip, WindowButtons
from .style.pieces import text
from .style.sheet import repolish
from .style.tokens import XS, M, S
from .themes import Palette


@dataclass(frozen=True, slots=True)
class TopBar:
    """The main window's title bar layout and its interactive controls."""

    layout: QHBoxLayout
    crumbs: QHBoxLayout
    drag: DragStrip
    help_button: QPushButton
    help_rule: BarRule
    settings: QPushButton
    controls: WindowButtons

    def set_palette(self, p: Palette, *, has_help: bool, restyle: bool) -> None:
        """Redraw the title bar's controls in palette `p`."""
        self.drag.set_palette(p)
        self.controls.set_palette(p)
        if not has_help:
            self.help_button.setIcon(pictures.icon("help", p["label"]))
            self.help_rule.set_palette(p)
        self.settings.setIcon(pictures.gear_icon(p["label"]))
        if not restyle:
            repolish(self.help_button)
            repolish(self.settings)


def draw_trail(
    crumbs: QHBoxLayout, names: list[str], p: Palette, up_to: Callable[[int], None]
) -> None:
    """The page on show, the last of `names`, can't be clicked; `up_to` gets
    the level of any other that is."""
    widgets.clear_layout(crumbs)
    for at, name in enumerate(names):
        if at:
            crumbs.addWidget(text("›", p["label"]))
        crumb = QPushButton(name)
        crumb.setObjectName("crumb")
        crumb.setFlat(True)
        crumb.setEnabled(at < len(names) - 1)
        crumb.clicked.connect(lambda _checked=False, at=at: up_to(at))
        crumbs.addWidget(crumb)


def help_controls(
    window: QWidget, p: Palette, on_open: Callable[[], None]
) -> tuple[QPushButton, BarRule]:
    """The title bar's Help button, separator rule, and `?`/`F1` shortcuts,
    built without importing `help_over` until Help is opened."""
    button = QPushButton("  Help")
    button.setFlat(True)
    # A click leaves the keyboard where it was, to be given back there.
    button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
    set_plain_tooltip(button, "Help on this page (? or F1)")
    button.clicked.connect(on_open)
    rule = BarRule(p)

    def typed() -> None:
        if not widgets.typing_in_a_field():
            on_open()

    # `?` is Shift and another key on most keyboards. Qt matches both
    # spellings there, and calls the press ambiguous.
    for keys, run in (("?", typed), ("Shift+?", typed), ("F1", on_open)):
        shortcut = QShortcut(QKeySequence(keys), window)
        shortcut.activated.connect(run)
        shortcut.activatedAmbiguously.connect(run)
    return button, rule


def settings_button(run: Callable[[], None]) -> QPushButton:
    """The title bar's gear, which opens Settings with `run`."""
    button = QPushButton()
    button.setFlat(True)
    set_plain_tooltip(button, "Settings")
    button.setAccessibleName("Settings")
    button.clicked.connect(run)
    return button


def build_top_bar(
    window: QWidget,
    p: Palette,
    on_help: Callable[[], None],
    on_settings: Callable[[], None],
) -> TopBar:
    """The window's title bar: the trail on the left, the app's name in the
    middle (drag it to move the window), and Help, the settings gear and the
    window's own buttons on the right."""
    crumbs = QHBoxLayout()
    crumbs.setSpacing(XS)
    bar = QHBoxLayout()
    bar.setContentsMargins(M, XS, S, 0)
    bar.addLayout(crumbs)
    drag = DragStrip(window, p, APP_NAME)
    bar.addWidget(drag, 1)
    help_button, help_rule = help_controls(window, p, on_help)
    bar.addWidget(help_button)
    bar.addWidget(help_rule)
    settings = settings_button(on_settings)
    bar.addWidget(settings)
    bar.addSpacing(10)
    controls = WindowButtons(window, p)
    bar.addWidget(controls, 0, Qt.AlignmentFlag.AlignTop)
    return TopBar(bar, crumbs, drag, help_button, help_rule, settings, controls)
