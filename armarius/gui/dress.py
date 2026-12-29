"""The whole app put into one theme."""

from __future__ import annotations

from PySide6.QtWidgets import QApplication

from . import choices, pictures
from .style import focus_ring, gilding
from .style.pieces import data_font
from .style.tokens import DATA
from .themes import Palette, style_sheet


def dress_application(
    app: QApplication,
    p: Palette,
    *,
    restyle: bool = True,
    sheet_palette: Palette | None = None,
) -> None:
    """Give the whole app the theme `p`: its font, style sheet, gilding,
    choice marks and focus ring. Pass `restyle=False` when only toggling
    drafting mode so the app style sheet is not reloaded."""
    if restyle:
        app.setFont(data_font(DATA))
        app.setStyleSheet(style_sheet(sheet_palette or p, pictures.SERIF))
    gilding.gild_application(app, p)
    choices.ink_choices(app, p)
    focus_ring.ring_application(app, p)
