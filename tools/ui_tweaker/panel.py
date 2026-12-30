"""The tweaker's panel: the viewing controls, Inspect, the readout of the
selected thing and the controls that change it. It only shows and asks;
`Tweaker` answers."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from armarius.gui.style import liveries, tokens
from armarius.gui.style.paper import Paper
from armarius.gui.style.pieces import Card, serif, set_ink, text, title
from armarius.gui.themes import Palette

from .describe import (
    ROLES,
    STEPS,
    Readout,
    colour_name,
    palette_keys,
    role_words,
    step_words,
)

WIDTH = 340
MODES = ("Light", "Dark")
SIZES = ((1280, 720), (1366, 768), (1920, 1080))
_HOW_TO = "Choose Inspect, then click anything in the app."


@dataclass(frozen=True, slots=True)
class Held:
    """What the selected thing has now, as the panel says it; None where it
    can't be changed, and "" where it is none of the choices."""

    role: str | None = None
    step: str | None = None
    colour: str | None = None
    words: str | None = None
    #: How many are alike, itself among them; 0 where nothing is selected.
    alike: int = 0
    only: bool = False
    #: Shown and not to be changed, as while the app shows without the changes.
    fixed: bool = False


class TweakerPanel(Paper):
    """A window of its own beside the app's."""

    def __init__(self, p: Palette) -> None:
        super().__init__(p)
        self.setWindowTitle("UI tweaker")
        self.theme = QComboBox()
        self.theme.addItems([theme.name for theme in liveries.THEMES])
        self.mode = QComboBox()
        self.mode.addItems(MODES)
        self.size_choice = QComboBox()
        for width, height in SIZES:
            self.size_choice.addItem(f"{width} × {height}", (width, height))
        self.storyguide = QPushButton("Storyguide")
        self.player = QPushButton("Player")
        self.storyguide.setCheckable(True)
        self.player.setCheckable(True)
        self.inspect = QPushButton()
        self.inspect.setCheckable(True)
        self.up = QPushButton("Up a level")
        column = QVBoxLayout(self)
        column.setContentsMargins(tokens.M, tokens.M, tokens.M, tokens.M)
        column.setSpacing(tokens.S)
        column.addLayout(_row(self.theme, self.mode, self.size_choice))
        column.addLayout(_row(self.storyguide, self.player, gap=0))
        column.addLayout(_row(self.inspect, self.up))
        self._readout = QVBoxLayout()
        column.addLayout(self._readout)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._change_tab(p), "Change")
        column.addWidget(self.tabs)
        column.addStretch(1)
        self.count = text("", p["dim"], serif(tokens.HINT, italic=True))
        self.lost = text("", p["dim"], serif(tokens.HINT, italic=True), wrap=True)
        self.undo = QPushButton("Undo")
        self.reset = QPushButton("Reset")
        self.original = QPushButton()
        self.original.setCheckable(True)
        column.addWidget(self.count)
        column.addWidget(self.lost)
        column.addLayout(_row(self.undo, self.reset, self.original))
        self.shown: Readout | None = None
        self.card: Card | None = None

    def _change_tab(self, p: Palette) -> QWidget:
        """The controls that change the selected thing, a row each."""
        self.role = _choices((role_words(role), role) for role in ROLES)
        self.step = _choices((step_words(step), step) for step in STEPS)
        self.colour = _choices((colour_name(key), key) for key in palette_keys(p))
        self.words = QLineEdit()
        self.all_alike = QPushButton()
        self.only = QPushButton("Just this one")
        self.all_alike.setCheckable(True)
        self.only.setCheckable(True)
        self._names: list[QLabel] = []
        change = QWidget()
        rows = QGridLayout(change)
        rows.setContentsMargins(0, tokens.S, 0, 0)
        rows.setHorizontalSpacing(tokens.S)
        rows.setVerticalSpacing(tokens.XS)
        rows.setColumnStretch(1, 1)
        for name, control in (
            ("Type size", self.role),
            ("Spacing", self.step),
            ("Colour", self.colour),
            ("Text", self.words),
        ):
            self._add_row(rows, name).addWidget(control)
            control.setAccessibleName(name)
        aim = self._add_row(rows, "Apply to")
        aim.addLayout(_row(self.all_alike, self.only, gap=0))
        return change

    def _add_row(self, rows: QGridLayout, name: str) -> QHBoxLayout:
        """A row named `name`, and where its controls go."""
        label = text(name, self.p["label"], serif(tokens.LABEL))
        self._names.append(label)
        at, room = rows.rowCount(), QHBoxLayout()
        rows.addWidget(label, at, 0)
        rows.addLayout(room, at, 1)
        return room

    def show_held(self, held: Held) -> None:
        for box, value in (
            (self.role, held.role),
            (self.step, held.step),
            (self.colour, held.colour),
        ):
            box.setEnabled(value is not None and not held.fixed)
            box.setCurrentIndex(-1 if value is None else box.findData(value))
        self.words.setEnabled(held.words is not None and not held.fixed)
        # Left as typed while it says the same: a space at the end counts.
        if (held.words or "").strip() != self.words.text().strip():
            self.words.setText(held.words or "")
        self.all_alike.setText(f"All {held.alike} alike" if held.alike else "All alike")
        for button, chosen in ((self.all_alike, not held.only), (self.only, held.only)):
            can_aim = held.alike > 0 and not held.fixed
            _press(button, chosen and can_aim)
            button.setChecked(chosen)
            button.setEnabled(can_aim)

    def show_changes(self, count: int, lost: Sequence[str], *, original: bool) -> None:
        """Say how many changes there are and which are not applied, and
        whether the app shows without them."""
        missing = f" · {len(lost)} not applied" if lost else ""
        self.count.setText(changes_words(count) + missing)
        self.lost.setText("\n".join(f"Not applied: {change}" for change in lost))
        self.lost.setVisible(bool(lost))
        self.undo.setEnabled(count > 0 and not original)
        self.reset.setEnabled(count > 0 and not original)
        self.original.setEnabled(count > 0)
        self.original.setChecked(original)
        self.original.setText("✓ Showing original" if original else "Show original")
        _press(self.original, original)

    def show_view(self, theme: str, dark: bool, player: bool, *, locked: bool) -> None:
        self.theme.setCurrentText(theme)
        self.mode.setCurrentText(MODES[dark])
        _press(self.storyguide, not player)
        _press(self.player, player)
        for button, chosen in ((self.storyguide, not player), (self.player, player)):
            button.setChecked(chosen)
            button.setEnabled(not locked)

    def show_inspecting(self, on: bool, can_go_up: bool) -> None:
        self.inspect.setChecked(on)
        self.inspect.setText("✓ Inspecting" if on else "Inspect")
        _press(self.inspect, on)
        self.up.setEnabled(can_go_up)

    def show_readout(self, readout: Readout | None, p: Palette) -> None:
        """Draw `readout` in the theme `p`; None says how to select."""
        if readout == self.shown and p == self.p and self.card is not None:
            return
        if p != self.p:
            # A line of text keeps the last theme's ink until it is polished.
            _polish(self.words)
        self.shown, self.p = readout, p
        for name in self._names:
            set_ink(name, p["label"])
        set_ink(self.count, p["dim"])
        set_ink(self.lost, p["dim"])
        if self.card is not None:
            self.card.hide()
            self.card.deleteLater()
        self.card = card = Card(p)
        card.column.setSpacing(tokens.XS)
        quiet = serif(tokens.HINT)
        quiet.setItalic(True)
        if readout is None:
            card.column.addWidget(text(_HOW_TO, p["dim"], quiet, wrap=True))
        else:
            heading = title(tokens.HEADING, p)
            card.column.addWidget(
                text(readout.title, p["foreground"], heading, wrap=True)
            )
            for line in readout.lines:
                card.column.addWidget(
                    text(line, p["foreground"], serif(tokens.VALUE), wrap=True)
                )
            card.column.addWidget(text(readout.warning, p["dim"], quiet, wrap=True))
        self._readout.addWidget(card)
        self.update()


def changes_words(count: int) -> str:
    return f"{count} change{'' if count == 1 else 's'}"


def _choices(choices: Iterable[tuple[str, str]]) -> QComboBox:
    """A drop-down of words, each with what it stands for."""
    box = QComboBox()
    for words, value in choices:
        box.addItem(words, value)
    # A long list is no reason to widen the panel.
    box.setSizeAdjustPolicy(
        QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
    )
    return box


def _row(*widgets: QWidget, gap: int = tokens.XS) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(gap)
    for widget in widgets:
        row.addWidget(widget)
    row.addStretch(1)
    return row


def _press(button: QPushButton, down: bool) -> None:
    """Draw `button` as the chosen one of its set."""
    if button.property("main") == down:
        return
    button.setProperty("main", down)
    _polish(button)


def _polish(widget: QWidget) -> None:
    """Have `widget` read the style sheet again."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)
