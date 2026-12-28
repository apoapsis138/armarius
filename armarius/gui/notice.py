"""A notice: a few words over the page, and OK."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QWidget

from .style.frame import CLOSE
from .style.pieces import serif, text
from .style.tokens import NARROW, VALUE
from .style.window_frame import Window
from .themes import Palette


def reason(error: Exception, path: Path) -> str:
    """Why `error` happened to the file at `path`, in words for a notice: the
    system's own words and that file, as the error may name a temporary one."""
    if isinstance(error, OSError) and error.strerror:
        return f"{error.strerror}: {path}"
    return str(error)


class Notice(Window):
    controls = (CLOSE,)

    def __init__(self, title: str, words: str, p: Palette, parent: QWidget) -> None:
        """Both are shown as written: they may name a file or a person."""
        super().__init__(title, p, parent, as_written=True)
        self.add_heading(title)
        said = text(words, p["foreground"], serif(VALUE, symbols=True), wrap=True)
        said.setTextFormat(Qt.TextFormat.PlainText)
        self.column.addWidget(said, 1)
        self.add_close_row()
        self.close_button.setText("OK")
        self.setMinimumWidth(NARROW)

    def showEvent(self, event: QShowEvent) -> None:
        """Be as high as its words are at the width it opens at. Qt opens it as
        high as they would be if it were wider."""
        super().showEvent(event)
        width = self.width()
        self.resize(width, max(self.height(), self.heightForWidth(width)))
