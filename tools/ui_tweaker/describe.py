"""What the panel says a widget is made of."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtWidgets import QAbstractButton, QGridLayout, QLabel, QWidget

from armarius.gui.style import tokens
from armarius.gui.themes import Palette

from .address import words_of

#: The palette's names a colour is said by, before any other that matches it.
_INKS = ("foreground", "heading", "label", "dim", "accent", "text-accent")
_STEPS: dict[int, str] = dict(
    zip(tokens.SPACING, ("XS", "S", "M", "L", "XL"), strict=True)
)
_ROLES = {
    "Page title": tokens.PAGE_TITLE,
    "Heading": tokens.HEADING,
    "Label": tokens.LABEL,
    "Value": tokens.VALUE,
    "Data": tokens.DATA,
    "Hint": tokens.HINT,
}
_ONE_PIECE = "Drawn as one piece: its insides can't be changed here."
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
    step = _STEPS.get(value)
    return f"{value} px · {step}" if step else f"{value} px"


def _margins(widget: QWidget) -> str:
    layout = widget.layout()
    m = layout.contentsMargins() if layout else widget.contentsMargins()
    sides = m.left(), m.top(), m.right(), m.bottom()
    if len(set(sides)) == 1:
        return _px(sides[0])
    return f"{' '.join(map(str, sides))} px"


def _spacing(widget: QWidget) -> str:
    """The gap between what `widget` holds, or else between it and its
    neighbours."""
    layout = widget.layout()
    if layout is None:
        parent = widget.parentWidget()
        layout = parent.layout() if parent else None
    if layout is None:
        return "none"
    if isinstance(layout, QGridLayout):
        across, down = layout.horizontalSpacing(), layout.verticalSpacing()
        return _px(across) if across == down else f"{across} across, {down} down"
    return _px(layout.spacing())


def _colour(widget: QWidget, p: Palette) -> str:
    drawn = widget.palette().color(widget.foregroundRole()).name()
    named = sorted(
        (key for key, value in p.colours.items() if value.lower() == drawn),
        key=lambda key: _INKS.index(key) if key in _INKS else len(_INKS),
    )
    return f"{named[0].replace('-', ' ').capitalize()} colour" if named else drawn


def _text_style(widget: QWidget) -> str:
    font = widget.font()
    role = next(
        (
            name
            for name, role in _ROLES.items()
            if font.family() == role.face and font.pointSizeF() == role.size
        ),
        None,
    )
    style = f"{role} style" if role else "No text style"
    return f"{style} · {font.family()} · {font.pointSizeF():g} pt"


def describe(widget: QWidget, p: Palette) -> Readout:
    """What `widget` is made of, its colour named from the theme `p`."""
    words = words_of(widget).strip()
    title = _kind(widget)
    if words:
        shown = words if len(words) <= 30 else f"{words[:29]}…"
        title = f"{title} “{shown}”"
    size = f"{widget.width()} × {widget.height()} px"
    spaced = f"Margins {_margins(widget)} · spacing {_spacing(widget)}"
    if drawn_as_one_piece(widget):
        return Readout(title, (_ONE_PIECE, size, spaced))
    if not words:
        return Readout(title, (size, spaced))
    return Readout(
        title, (_text_style(widget), f"{_colour(widget, p)} · {size}", spaced)
    )
