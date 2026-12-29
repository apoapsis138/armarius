"""Fonts, palette text helpers, colour mixing and widget-local style sheets."""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QLabel

from ...style import fonts
from ...style.palettes import Palette
from ..plain_text import plain_label
from . import liveries
from .tokens import Role


def _points(size: float | Role) -> float:
    return size.size if isinstance(size, Role) else size


def serif(
    size: float | Role,
    *,
    italic: bool = False,
    bold: bool = False,
    caps: bool = False,
    symbols: bool = False,
) -> QFont:
    """The book face at a type role's size (tokens); a bare number only
    where tests/test_type_tokens.py's RAW still counts it. `symbols`: marks
    it hasn't (a check's ✔) come from the symbol face, in their colour."""
    assert not isinstance(size, Role) or size.face == fonts.SERIF, size
    font = QFont(fonts.SERIF)
    # Runes, which EB Garamond hasn't, come from the bundled runic face.
    font.setFamilies([fonts.SERIF, fonts.RUNIC, *([fonts.SYMBOL] if symbols else [])])
    font.setPointSizeF(_points(size))
    font.setItalic(italic)
    font.setBold(bold)
    if caps:
        font.setCapitalization(QFont.Capitalization.SmallCaps)
    return font


def data_font(role: Role) -> QFont:
    """The plain UI face at a data role's size: a table's figures, typed
    field text."""
    assert role.face == fonts.UI, role
    font = QFont(fonts.UI)
    font.setPointSizeF(role.size)
    return font


def heading(size: float | Role, p: Palette, *, caps: bool = False) -> QFont:
    """A section heading's font in palette `p`'s theme: bold EB Garamond
    in Scriptorum, its House family's heading type in a House theme (the
    book face's small capitals in a Societas)."""
    look = liveries.look(p)
    caps = (caps or look.always_small_caps) and look.small_caps
    font = serif(size, bold=True, caps=caps)
    font.setFamily(look.heading_family)
    return font


def title(size: float | Role, p: Palette) -> QFont:
    """A big title's font (a dialog's) in palette `p`'s theme: as a
    heading in Scriptorum, its House family's title type in a House
    theme (a Societas's blackletter)."""
    font = serif(size, bold=True)
    font.setFamily(liveries.look(p).title_family)
    return font


def heading_ink(p: Palette) -> str:
    """The colour a section heading is inked in on palette `p`'s page."""
    return p[liveries.look(p).heading_ink]


def own_sheet(rules: str) -> str:
    """A widget's own style sheet: `rules` (declarations, no selector) for
    the widget and the widgets inside it, but not for the windows it opens.
    Qt styles a tooltip or pop-up with the sheet of the widget that shows
    it, so bare rules would reach the tooltip and beat the theme's
    QToolTip rule (a transparent tooltip draws black). The rules skip a
    widget that is itself a window, so a top-level widget styles itself
    with its own selector instead. They still reach the list a drop-down
    opens (its window's children), so a widget that holds a drop-down
    takes no background or colour here."""
    return f"*:!window {{ {rules} }}"


def text(
    words: str, colour: str, font: QFont | None = None, *, wrap: bool = False
) -> QLabel:
    """A plain label in one palette colour."""
    label = plain_label(words)
    set_ink(label, colour)
    if font is not None:
        label.setFont(font)
    label.setWordWrap(wrap)
    return label


def set_ink(label: QLabel, colour: str) -> None:
    """Colour the words of a plain label via QPalette."""
    palette = label.palette()
    ink = QColor(colour)
    for group in (
        QPalette.ColorGroup.Active,
        QPalette.ColorGroup.Inactive,
        QPalette.ColorGroup.Disabled,
    ):
        palette.setColor(group, QPalette.ColorRole.WindowText, ink)
    label.setPalette(palette)
    label.setAutoFillBackground(False)


def mix(a: str, b: str, t: float) -> QColor:
    """The colour `t` of the way from `a` to `b`."""
    ca, cb = QColor(a), QColor(b)
    return QColor(
        round(ca.red() + (cb.red() - ca.red()) * t),
        round(ca.green() + (cb.green() - ca.green()) * t),
        round(ca.blue() + (cb.blue() - ca.blue()) * t),
    )
