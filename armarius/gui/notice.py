"""A notice: a few words over the page, and OK."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from .style.frame import CLOSE
from .style.pieces import serif, text
from .style.tokens import NARROW, VALUE
from .style.window_frame import Window
from .themes import Palette


class Notice(Window):
    controls = (CLOSE,)

    def __init__(self, title: str, words: str, p: Palette, parent: QWidget) -> None:
        """`words` are shown as written: they may name a file."""
        super().__init__(title, p, parent)
        self.add_heading(title)
        said = text(words, p["foreground"], serif(VALUE), wrap=True)
        said.setTextFormat(Qt.TextFormat.PlainText)
        self.column.addWidget(said, 1)
        self.add_close_row()
        self.close_button.setText("OK")
        self.setMinimumWidth(NARROW)
