"""The tweaker's panel: the viewing controls, Inspect, the readout of the
selected thing and the controls that change it. It only shows and asks;
`Tweaker` answers."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from PySide6.QtCore import Qt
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

from armarius.gui.style import liveries
from armarius.gui.style.paper import Paper
from armarius.gui.style.pieces import Card, serif, set_ink, text, title
from armarius.gui.style.tokens import HEADING, HINT, LABEL, VALUE, XS, M, S
from armarius.gui.themes import Palette

from .arrange import Side, Way
from .box import STEPS as BOX_STEPS
from .box import Dimension, Shape, Size
from .describe import (
    Readout,
    colour_name,
    palette_keys,
    role_words,
    step_words,
)
from .scale import GROUPS, ROLES, STEPS

WIDTH = 384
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
    #: Whether it can be asked to go elsewhere, as the window itself can't.
    movable: bool = False
    #: How many columns it is laid out in; None where they can't be changed.
    columns: int | None = None
    hidden: bool = False
    #: What it is, if it is a placeholder.
    box: Shape | None = None


@dataclass(frozen=True, slots=True)
class Shared:
    """One of the app's shared values, as the panel says it."""

    words: str
    #: Whether it may be no smaller.
    least: bool


#: What a click in the app is waited for: the thing to go beside, or the card
#: or section to go into.
type Choosing = Literal["beside", "room"]
_ARROWS: dict[Way, str] = {"up": "↑", "down": "↓", "left": "←", "right": "→"}
_SIDES: dict[Side, str] = {
    "above": "Above",
    "below": "Below",
    "left": "Left",
    "right": "Right",
}
_BOXES: dict[Size, str] = {"field": "Field", "button": "Button", "card": "Card"}
_DIMENSIONS: dict[Dimension, str] = {"width": "Width", "height": "Height"}
#: Room for a dimension in pixels, so the buttons round it stay still.
_PX_ROOM = 48
#: Room for a shared value and how many files use it.
_SHARED_ROOM = 136
_ASKS: dict[Choosing, str] = {
    "beside": "Click the thing to place it beside.",
    "room": "Click the card or section to move it to.",
}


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
        column.setContentsMargins(M, M, M, M)
        column.setSpacing(S)
        column.addLayout(_row(self.theme, self.mode, self.size_choice))
        column.addLayout(_row(self.storyguide, self.player, gap=0))
        column.addLayout(_row(self.inspect, self.up))
        self._readout = QVBoxLayout()
        column.addLayout(self._readout)
        self.tabs = QTabWidget()
        self._names: list[QLabel] = []
        self.tabs.addTab(self._change_tab(p), "Change")
        self.tabs.addTab(self._arrange_tab(p), "Arrange")
        self.tabs.addTab(self._box_tab(p), "Add a box")
        self.tabs.addTab(self._shared_tab(p), "Shared")
        column.addWidget(self.tabs)
        column.addStretch(1)
        self.count = text("", p["dim"], serif(HINT, italic=True))
        self.lost = text("", p["dim"], serif(HINT, italic=True), wrap=True)
        self.undo = QPushButton("Undo")
        self.reset = QPushButton("Reset")
        self.original = QPushButton()
        self.original.setCheckable(True)
        column.addWidget(self.count)
        column.addWidget(self.lost)
        column.addLayout(_row(self.undo, self.reset, self.original))
        self.copy_changes = QPushButton("Copy changes")
        self.save_pictures = QPushButton("Save pictures…")
        self.handed = text("", p["dim"], serif(HINT, italic=True), wrap=True)
        column.addLayout(_row(self.copy_changes, self.save_pictures))
        column.addWidget(self.handed)
        self._held = Held()
        self.shown: Readout | None = None
        self._words_stale = False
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
        change = QWidget()
        rows = _rows(change)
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

    def _arrange_tab(self, p: Palette) -> QWidget:
        """The controls that put the selected thing elsewhere or hide it."""
        self.arrows: dict[Way, QPushButton] = {
            way: QPushButton(arrow) for way, arrow in _ARROWS.items()
        }
        for way, button in self.arrows.items():
            button.setAccessibleName(f"Move {way}")
        self.fewer, self.more = QPushButton("−"), QPushButton("+")
        self.fewer.setAccessibleName("Fewer columns")
        self.more.setAccessibleName("More columns")
        self.columns = text("", p["foreground"], serif(VALUE))
        self.beside, self.move_to = QPushButton(), QPushButton()
        self.hide_it, self.cancel = QPushButton(), QPushButton("Cancel")
        self.said = text("", p["dim"], serif(HINT, italic=True), wrap=True)
        page = QWidget()
        rows = _rows(page)
        self._add_row(rows, "Move").addLayout(_row(*self.arrows.values()))
        columns = self._add_row(rows, "Columns")
        columns.addLayout(_row(self.fewer, self.columns, self.more))
        at = rows.rowCount()
        rows.addLayout(_row(self.beside, self.move_to, self.hide_it), at, 0, 1, 2)
        rows.addWidget(self.said, at + 1, 0, 1, 2)
        rows.addLayout(_row(self.cancel), at + 2, 0, 1, 2)
        rows.setRowStretch(at + 3, 1)
        return page

    def _box_tab(self, p: Palette) -> QWidget:
        """The controls that add a placeholder and change a selected one."""
        self.sides: dict[Side, QPushButton] = {
            side: _choice(name) for side, name in _SIDES.items()
        }
        self.box_sizes: dict[Size, QPushButton] = {
            size: _choice(name) for size, name in _BOXES.items()
        }
        self.add_box = QPushButton("Add box")
        self.box_said = text("", p["dim"], serif(HINT, italic=True), wrap=True)
        self.dimensions: dict[Dimension, tuple[QPushButton, QLabel, QPushButton]] = {}
        self.box_label = QLineEdit()
        self.box_label.setAccessibleName("Label")
        page = QWidget()
        rows = _rows(page)
        self._add_row(rows, "Side").addLayout(_row(*self.sides.values(), gap=0))
        self._add_row(rows, "Size").addLayout(_row(*self.box_sizes.values(), gap=0))
        at = rows.rowCount()
        rows.addLayout(_row(self.add_box), at, 0, 1, 2)
        rows.addWidget(self.box_said, at + 1, 0, 1, 2)
        for dimension, name in _DIMENSIONS.items():
            self.dimensions[dimension] = stepper = _stepper(p, dimension, _PX_ROOM)
            self._add_row(rows, name).addLayout(_row(*stepper))
        self._add_row(rows, "Label").addWidget(self.box_label)
        rows.setRowStretch(rows.rowCount(), 1)
        return page

    def _shared_tab(self, p: Palette) -> QWidget:
        """The controls that change what the whole app shares, a group of
        them at a time."""
        self.groups = {name: _choice(name) for name in GROUPS}
        self.shared: dict[str, tuple[QPushButton, QLabel, QPushButton]] = {}
        self._group_rows: dict[str, QWidget] = {}
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(0, S, 0, 0)
        column.setSpacing(XS)
        column.addLayout(_row(*self.groups.values(), gap=0))
        for name, group in GROUPS.items():
            self._group_rows[name] = held = QWidget()
            rows = _rows(held, above=0)
            for member in group.members:
                self.shared[member] = stepper = _stepper(p, member, _SHARED_ROOM)
                self._add_row(rows, member).addLayout(_row(*stepper))
            column.addWidget(held)
        self.shared_notes = [
            text("", p["dim"], serif(HINT, italic=True), wrap=True) for _ in range(3)
        ]
        for note in self.shared_notes:
            column.addWidget(note)
        column.addStretch(1)
        return page

    def _add_row(self, rows: QGridLayout, name: str) -> QHBoxLayout:
        """A row named `name`, and where its controls go."""
        label = text(name, self.p["label"], serif(LABEL))
        self._names.append(label)
        at, room = rows.rowCount(), QHBoxLayout()
        rows.addWidget(label, at, 0)
        rows.addLayout(room, at, 1)
        return room

    def show_arranging(self, choosing: Choosing | None, said: str) -> None:
        """Offer what can be done with the thing `show_held` was given, or only
        to cancel while a click is waited for; `said` is why the last thing
        asked for was refused."""
        held = self._held
        free = held.movable and not held.fixed and choosing is None
        for button in (*self.arrows.values(), self.hide_it):
            button.setEnabled(free)
        self.columns.setText("" if held.columns is None else str(held.columns))
        for button in (self.fewer, self.more):
            button.setEnabled(free and held.columns is not None)
        self.hide_it.setText("Show" if held.hidden else "Hide")
        for button, what, rest, chosen in (
            (self.beside, "beside", "Place beside", "✓ Placing beside"),
            (self.move_to, "room", "Move to", "✓ Moving to"),
        ):
            button.setText(chosen if choosing == what else rest)
            button.setEnabled(free or choosing == what)
            _press(button, choosing == what)
        self.said.setText(said if choosing is None else _ASKS[choosing])
        self.cancel.setVisible(choosing is not None)

    def show_boxing(self, side: Side, size: Size, said: str) -> None:
        """Show the side and size a new box would have, and what the selected
        one has; `said` is why the last one asked for was refused."""
        held = self._held
        chosen = [(b, each == side) for each, b in self.sides.items()]
        chosen += [(b, each == size) for each, b in self.box_sizes.items()]
        for button, on in chosen:
            button.setChecked(on)
            _press(button, on)
            button.setEnabled(not held.fixed)
        self.add_box.setEnabled(held.movable and not held.fixed)
        self.box_said.setText(said)
        self.box_said.setVisible(bool(said))
        box = held.box
        now = {"width": box.width, "height": box.height} if box else {}
        for dimension, (less, px, more) in self.dimensions.items():
            value = now.get(dimension)
            px.setText("" if value is None else f"{value} px")
            less.setEnabled(value is not None and value >= 2 * BOX_STEPS[dimension])
            more.setEnabled(value is not None)
        self.box_label.setEnabled(box is not None)
        _write(self.box_label, box.words if box else "")

    def show_shared(
        self, group: str, values: Mapping[str, Shared], notes: Sequence[str]
    ) -> None:
        """Show the values of `group`, and under them `notes`, a line each."""
        for name, button in self.groups.items():
            button.setChecked(name == group)
            _press(button, name == group)
            self._group_rows[name].setVisible(name == group)
        for name, value in values.items():
            less, said, more = self.shared[name]
            said.setText(value.words)
            less.setEnabled(not value.least and not self._held.fixed)
            more.setEnabled(not self._held.fixed)
        for at, note in enumerate(self.shared_notes):
            note.setText(notes[at] if at < len(notes) else "")
            note.setVisible(at < len(notes))

    def show_held(self, held: Held) -> None:
        self._held = held
        _reword(self.role, role_words)
        _reword(self.step, step_words)
        for box, value in (
            (self.role, held.role),
            (self.step, held.step),
            (self.colour, held.colour),
        ):
            box.setEnabled(value is not None and not held.fixed)
            box.setCurrentIndex(-1 if value is None else box.findData(value))
        self.words.setEnabled(held.words is not None and not held.fixed)
        _write(self.words, held.words or "")
        self.all_alike.setText(f"All {held.alike} alike" if held.alike else "All alike")
        for button, chosen in ((self.all_alike, not held.only), (self.only, held.only)):
            can_aim = held.alike > 0 and not held.fixed
            _press(button, chosen and can_aim)
            button.setChecked(chosen)
            button.setEnabled(can_aim)

    def show_handover(self, said: str) -> None:
        """`said` is what became of the last list or pictures asked for."""
        self.handed.setText(said)
        self.handed.setVisible(bool(said))

    def show_changes(
        self, count: int, lost: Sequence[str], *, original: bool, copied: bool
    ) -> None:
        """Say how many changes there are and which are not applied, whether
        the app shows without them and whether they were handed over."""
        handed = " · copied" if copied else ""
        _press(self.copy_changes, count > 0 and not copied)
        missing = f" · {len(lost)} not applied" if lost else ""
        self.count.setText(changes_words(count) + handed + missing)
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

    def redraw_words(self) -> None:
        """Have the next readout ink every word again."""
        self._words_stale = True

    def show_readout(self, readout: Readout | None, p: Palette) -> None:
        """Draw `readout` in the theme `p`; None says how to select."""
        inked = p == self.p and not self._words_stale
        if readout == self.shown and inked and self.card is not None:
            return
        self._words_stale = False
        if not inked:
            # A line of text keeps the last theme's ink until it is polished.
            _polish(self.words)
            _polish(self.box_label)
        self.shown, self.p = readout, p
        for name in self._names:
            set_ink(name, p["label"])
        for quiet in (
            self.count,
            self.lost,
            self.said,
            self.box_said,
            self.handed,
            *self.shared_notes,
        ):
            set_ink(quiet, p["dim"])
        steppers = (*self.dimensions.values(), *self.shared.values())
        for value in (self.columns, *(said for _, said, _ in steppers)):
            set_ink(value, p["foreground"])
        if self.card is not None:
            self.card.hide()
            self.card.deleteLater()
        self.card = card = Card(p, pad=M)
        card.column.setSpacing(XS)
        hint = serif(HINT, italic=True)
        if readout is None:
            card.column.addWidget(text(_HOW_TO, p["dim"], hint, wrap=True))
        else:
            heading = title(HEADING, p)
            card.column.addWidget(
                text(readout.title, p["foreground"], heading, wrap=True)
            )
            for line in readout.lines:
                card.column.addWidget(
                    text(line, p["foreground"], serif(VALUE), wrap=True)
                )
            card.column.addWidget(text(readout.warning, p["dim"], hint, wrap=True))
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


def _choice(name: str) -> QPushButton:
    """One of a set of buttons, of which one is chosen."""
    button = QPushButton(name)
    button.setCheckable(True)
    return button


def _stepper(p: Palette, of: str, room: int) -> tuple[QPushButton, QLabel, QPushButton]:
    """A number with minus and plus round it, which repeat while held; `room`
    is its own, so they stay still."""
    less, more = QPushButton("−"), QPushButton("+")
    less.setAccessibleName(f"Less {of}")
    more.setAccessibleName(f"More {of}")
    less.setAutoRepeat(True)
    more.setAutoRepeat(True)
    number = text("", p["foreground"], serif(VALUE))
    number.setMinimumWidth(room)
    number.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return less, number, more


def _reword(box: QComboBox, words: Callable[[str], str]) -> None:
    """Have each choice of `box` read as `words` says it now."""
    for at in range(box.count()):
        if (now := words(box.itemData(at))) != box.itemText(at):
            box.setItemText(at, now)


def _write(line: QLineEdit, words: str) -> None:
    """Have `line` read `words`. Setting the same again would move the caret of
    whoever is typing."""
    if words != line.text():
        line.setText(words)


def _rows(tab: QWidget, above: int = S) -> QGridLayout:
    """Lay `tab` out in rows, each with a name and what it names."""
    rows = QGridLayout(tab)
    rows.setContentsMargins(0, above, 0, 0)
    rows.setHorizontalSpacing(S)
    rows.setVerticalSpacing(XS)
    rows.setColumnStretch(1, 1)
    return rows


def _row(*widgets: QWidget, gap: int = XS) -> QHBoxLayout:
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
