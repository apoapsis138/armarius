"""The trail across the top of the window: a crumb for each page, the one on
show last, and the title bar's eye, Help, Settings and window controls."""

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

EYE_OFF = "Player view: see the saga as the players do, for a screen they watch"
EYE_ON = (
    "Player view is on: the saga as the players see it. Click to see everything again."
)


@dataclass(frozen=True, slots=True)
class TopBar:
    """The main window's title bar layout and its interactive controls."""

    layout: QHBoxLayout
    crumbs: QHBoxLayout
    drag: DragStrip
    eye: QPushButton
    help_button: QPushButton
    help_rule: BarRule
    settings: QPushButton
    controls: WindowButtons

    def show_eye(self, *, shown: bool, on: bool) -> None:
        """Have the eye say whether Player view is `on`, if it is `shown`."""
        self.eye.setChecked(on)
        self.eye.setText("  Player view" if on else "")
        set_plain_tooltip(self.eye, EYE_ON if on else EYE_OFF)
        self.eye.setVisible(shown)

    def follow_scale(self) -> None:
        """Set its title and the gaps between its parts, and round them, at
        the scale's sizes (`tokens`)."""
        self.drag.follow_scale()
        self.crumbs.setSpacing(XS)
        self.layout.setContentsMargins(M, XS, S, 0)

    def set_palette(self, p: Palette, *, has_help: bool, restyle: bool) -> None:
        """Redraw the title bar in palette `p`, once the app has its style
        sheet: a new one puts back the fonts it first found."""
        self.follow_scale()
        self.drag.set_palette(p)
        self.controls.set_palette(p)
        if not has_help:
            self.help_button.setIcon(pictures.icon("help", p["label"]))
            self.help_rule.set_palette(p)
        self.eye.setIcon(pictures.eye_icon(p["label"]))
        self.settings.setIcon(pictures.gear_icon(p["label"]))
        if not restyle:
            repolish(self.eye)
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


def eye_button(turn: Callable[[], None]) -> QPushButton:
    """The title bar's eye, which turns Player view on and off with `turn`."""
    button = QPushButton()
    button.setFlat(True)
    button.setCheckable(True)
    button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
    button.setAccessibleName("Player view")
    button.clicked.connect(lambda _checked=False: turn())
    button.hide()
    return button


def build_top_bar(
    window: QWidget,
    p: Palette,
    on_help: Callable[[], None],
    on_settings: Callable[[], None],
    on_eye: Callable[[], None],
) -> TopBar:
    """The window's title bar: the trail on the left, the app's name in the
    middle (drag it to move the window), and the eye, Help, the settings gear
    and the window's own buttons on the right."""
    crumbs = QHBoxLayout()
    bar = QHBoxLayout()
    bar.addLayout(crumbs)
    drag = DragStrip(window, p, APP_NAME)
    bar.addWidget(drag, 1)
    eye = eye_button(on_eye)
    bar.addWidget(eye)
    help_button, help_rule = help_controls(window, p, on_help)
    bar.addWidget(help_button)
    bar.addWidget(help_rule)
    settings = settings_button(on_settings)
    bar.addWidget(settings)
    bar.addSpacing(10)
    controls = WindowButtons(window, p)
    bar.addWidget(controls, 0, Qt.AlignmentFlag.AlignTop)
    top = TopBar(bar, crumbs, drag, eye, help_button, help_rule, settings, controls)
    top.follow_scale()
    return top
