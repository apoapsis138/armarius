"""A notice: a few words over the page, and OK."""

from __future__ import annotations

import html
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent, QShowEvent
from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget

from ..port import Passage
from . import pictures
from .sheet_parts import fixed_font
from .style.frame import CLOSE
from .style.pieces import serif, text
from .style.tokens import NARROW, VALUE, M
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

    def __init__(
        self,
        title: str,
        words: str,
        p: Palette,
        parent: QWidget,
        *,
        passages: tuple[Passage, ...] = (),
        helps: bool = False,
    ) -> None:
        """All are shown as written: they may name a file or a person."""
        super().__init__(title, p, parent, as_written=True)
        self.add_heading(title)
        said = text(words, p["foreground"], serif(VALUE, symbols=True), wrap=True)
        said.setTextFormat(Qt.TextFormat.PlainText)
        self.column.addWidget(said, 0 if passages else 1)
        for passage in passages:
            self._add(passage, p)
        if passages:
            self.column.addStretch(1)
        self._helps = helps
        #: Whether it was closed by asking for Help.
        self.wants_help = False
        row = self.add_close_row()
        self.close_button.setText("OK")
        if helps:
            button = QPushButton("Help")
            button.setIcon(pictures.icon("help", p["label"]))
            button.setAutoDefault(False)
            button.clicked.connect(self._help)
            row.insertWidget(0, button)
        self.setMinimumWidth(NARROW)

    def _add(self, passage: Passage, p: Palette) -> None:
        """One part, under its title in bold and close to it."""
        part = QVBoxLayout()
        part.setSpacing(0)
        self.column.addLayout(part)
        if passage.title:
            family = ",".join(f"'{each}'" for each in fixed_font().families())
            code = html.escape(passage.code)
            title = f'{html.escape(passage.title)}<span style="font-family:{family}">'
            heading = text(
                f"<b>{title}{code}</span></b>", p["foreground"], serif(VALUE), wrap=True
            )
            heading.setTextFormat(Qt.TextFormat.RichText)
            part.addWidget(heading)
        if not passage.lines:
            return
        mark = "• " if passage.typed else ""
        lines = "\n".join(f"{mark}{line}" for line in passage.lines)
        face = serif(VALUE, symbols=True)
        if passage.typed:  # the typewriter face, as large as the words around it
            face.setFamilies(fixed_font().families())
        body = text(lines, p["foreground"], face, wrap=True)
        body.setTextFormat(Qt.TextFormat.PlainText)
        if passage.typed:
            body.setContentsMargins(M, 0, 0, 0)
        part.addWidget(body)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """`?` and F1 ask for Help, as on a page."""
        if self._helps and (event.key() == Qt.Key.Key_F1 or event.text() == "?"):
            self._help()
        else:
            super().keyPressEvent(event)

    def _help(self) -> None:
        self.wants_help = True
        self.accept()

    def showEvent(self, event: QShowEvent) -> None:
        """Be as high as its words are at the width it opens at. Qt opens it as
        high as they would be if it were wider."""
        super().showEvent(event)
        width = self.width()
        self.resize(width, max(self.height(), self.heightForWidth(width)))
