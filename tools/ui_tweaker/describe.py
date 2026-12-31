"""What the panel says a widget is made of."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCharFormat, QTextDocument
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QAbstractSpinBox,
    QComboBox,
    QFormLayout,
    QGridLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QPlainTextEdit,
    QTextEdit,
    QWidget,
)

from armarius.gui.style import liveries
from armarius.gui.themes import Palette
from armarius.gui.widgets.layouts import FlowLayout

from .address import is_rich, words_of
from .box import Box
from .scale import ROLES, STEPS, role_named, step_named

#: The palette's names a colour is said by, before any other that matches it.
_INKS = ("foreground", "heading", "label", "dim", "accent", "text-accent")
_TEXT_WIDGETS = (
    QAbstractButton,
    QAbstractItemView,
    QAbstractSpinBox,
    QComboBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QTextEdit,
)
_ONE_PIECE = "Drawn as one piece: its insides can't be changed here."
_PLACEHOLDER = "A placeholder: not part of the app."
_ONE_OFF = "Spacing may be a one-off number."


@dataclass(frozen=True, slots=True)
class Readout:
    title: str
    lines: tuple[str, ...]
    warning: str = _ONE_OFF


def drawn_as_one_piece(widget: QWidget) -> bool:
    """Whether `widget` paints itself and holds no widgets."""
    return not widget.findChildren(QWidget) and any(
        "paintEvent" in vars(kind)
        for kind in type(widget).__mro__
        if not kind.__module__.startswith(("PySide6", "Shiboken", "builtins"))
    )


def _kind(widget: QWidget) -> str:
    if isinstance(widget, QLabel):
        return "Label"
    if isinstance(widget, QAbstractButton):
        return "Button"
    name = type(widget).__name__.lstrip("_").removeprefix("Q")
    spaced = "".join(f" {c.lower()}" if c.isupper() else c for c in name)
    return spaced.strip().capitalize()


def _px(value: int) -> str:
    steps = [name for name in STEPS if step_named(name) == value]
    # Which of two of one size it was set to, the number can't say.
    return f"{value} px · {steps[0]}" if len(steps) == 1 else f"{value} px"


def _margins(widget: QWidget) -> str:
    layout = widget.layout()
    m = layout.contentsMargins() if layout else widget.contentsMargins()
    sides = m.left(), m.top(), m.right(), m.bottom()
    if len(set(sides)) == 1:
        return _px(sides[0])
    return f"{' '.join(map(str, sides))} px"


def spaced_by(widget: QWidget) -> QLayout | None:
    """The layout whose gap is between what `widget` holds, or else that of
    what holds it."""
    if (own := widget.layout()) is not None:
        return own
    parent = widget.parentWidget()
    return parent.layout() if parent else None


def step_of(widget: QWidget) -> str:
    """The step `widget`'s one gap is, or "" for none or one of several."""
    said = spacing_of(widget)
    return next((s for s in STEPS if said == f"{step_named(s)} px · {s}"), "")


def spacing_of(widget: QWidget) -> str:
    layout = spaced_by(widget)
    if layout is None:
        return "none"
    if isinstance(layout, QGridLayout | QFormLayout):
        across, down = layout.horizontalSpacing(), layout.verticalSpacing()
    elif isinstance(layout, FlowLayout):
        across, down = layout.spacing(), layout.row_spacing
    else:
        return _px(layout.spacing())
    if across == down:
        return _px(across)
    return f"{_px(across)} across, {_px(down)} down"


def run_formats(label: QLabel) -> Iterator[QTextCharFormat]:
    """How each run of a rich label's words is drawn."""
    document = QTextDocument()
    document.setHtml(label.text())
    block = document.begin()
    while block.isValid():
        pieces = block.begin()
        while not pieces.atEnd():
            if pieces.fragment().text().strip():
                yield pieces.fragment().charFormat()
            pieces += 1
        block = block.next()


def _inks(widget: QWidget) -> set[str]:
    """The colours `widget`'s words are drawn in."""
    base = widget.palette().color(widget.foregroundRole()).name()
    if not (isinstance(widget, QLabel) and is_rich(widget, widget.text())):
        return {base}
    brushes = [form.foreground() for form in run_formats(widget)]
    unset = Qt.BrushStyle.NoBrush
    return {
        base if brush.style() == unset else brush.color().name() for brush in brushes
    } or {base}


def colour_name(key: str) -> str:
    return key.replace("-", " ").capitalize()


def palette_keys(p: Palette) -> list[str]:
    """The theme's colours by name, those words are most often in first."""
    return sorted(
        p.colours, key=lambda key: _INKS.index(key) if key in _INKS else len(_INKS)
    )


def colour_key(widget: QWidget, p: Palette) -> str | None:
    """The colour of `p` that all `widget`'s words are in, or None."""
    inks = _inks(widget)
    return next((key for key in palette_keys(p) if {p[key].lower()} == inks), None)


def colour_of(widget: QWidget, p: Palette) -> str:
    """The colour `widget`'s words are in: its name in `p`, or its hex."""
    if key := colour_key(widget, p):
        return colour_name(key)
    inks = _inks(widget)
    return "Several colours" if len(inks) > 1 else inks.pop()


def face_of(role: str, p: Palette) -> str:
    """The family a type role is set in by the theme `p`."""
    look = liveries.look(p)
    themed = {"Page title": look.title_family, "Heading": look.heading_family}
    return themed.get(role, role_named(role).face)


def role_of(widget: QWidget, p: Palette) -> str | None:
    """The type role `widget`'s words are set in, or None."""
    font = widget.font()
    return next(
        (
            name
            for name in ROLES
            if font.family() in (role_named(name).face, face_of(name, p))
            and font.pointSizeF() == role_named(name).size
        ),
        None,
    )


def _points(size: float) -> str:
    """A type size, without what `scale` adds to tell one from another."""
    return f"{round(size, 3):g}"


def role_words(role: str) -> str:
    return f"{role} · {_points(role_named(role).size)}"


def type_words(widget: QWidget, p: Palette) -> str:
    """The text style of `widget`'s words, as the panel's choices say it."""
    if role := role_of(widget, p):
        return role_words(role)
    return f"{widget.font().family()} · {_points(widget.font().pointSizeF())}"


def step_words(step: str) -> str:
    return f"{step} · {step_named(step)}"


def _text_style(widget: QWidget, p: Palette) -> str:
    font, role = widget.font(), role_of(widget, p)
    style = f"{role} style" if role else "No text style"
    return f"{style} · {font.family()} · {_points(font.pointSizeF())} pt"


def shortened(words: str) -> str:
    return words if len(words) <= 30 else f"{words[:29]}…"


def title_of(widget: QWidget, words: str) -> str:
    """What the panel calls `widget`, which reads `words`."""
    words = words.strip()
    if not words:
        return _kind(widget)
    return f"{_kind(widget)} “{shortened(words)}”"


def describe(widget: QWidget, p: Palette) -> Readout:
    """What `widget` is made of, its colour named from the theme `p`."""
    title = title_of(widget, words_of(widget))
    size = f"{widget.width()} × {widget.height()} px"
    if isinstance(widget, Box):
        return Readout(title, (size,), _PLACEHOLDER)
    spaced = f"Margins {_margins(widget)} · spacing {spacing_of(widget)}"
    if drawn_as_one_piece(widget):
        return Readout(title, (_ONE_PIECE, size, spaced))
    if not isinstance(widget, _TEXT_WIDGETS):
        return Readout(title, (size, spaced))
    colour = colour_of(widget, p)
    named = colour if colour.startswith(("#", "Several")) else f"{colour} colour"
    inked = f"{named} · {size}"
    return Readout(title, (_text_style(widget, p), inked, spaced))
