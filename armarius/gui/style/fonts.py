"""The bundled fonts in Qt."""

from __future__ import annotations

from PySide6.QtGui import QFont, QFontDatabase

from ...style.fonts import FONTS, UI


def number_font(size: float, *, bold: bool = True) -> QFont:
    """Numbers are set in the system's UI face (the desktop's type rules)."""
    font = QFont(UI)
    font.setPointSizeF(size)
    font.setBold(bold)
    return font


def register_fonts() -> list[str]:
    """Register the bundled fonts with Qt; the families it couldn't load
    (the app falls back to a system serif for them)."""
    failed: list[str] = []
    for family, paths in FONTS.items():
        for path in paths:
            if QFontDatabase.addApplicationFont(str(path)) < 0:
                failed.append(family)
    return sorted(set(failed))
