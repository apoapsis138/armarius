"""A note over the window that asks for nothing: a joined saga's lost connection,
or a picture on its way to the host. It stays until that is over."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from .plain_text import PlainLabel
from .style.pieces import serif
from .style.sheet import repolish, styled
from .style.tokens import VALUE
from .themes import Palette

#: Where it lies on the window, over the headpiece's rule (px).
PLACE = (142, 40)


class NoteStrip(PlainLabel):
    """One line on a paper slip, which clicks go through."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__("", parent)
        # Qt counts a sheet's margins only when it first draws a label by it.
        self.setObjectName("noteStrip")
        self.setFont(serif(VALUE, italic=True))
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def say(self, words: str, p: Palette) -> None:
        """Show `words` until it is told otherwise; nothing hides it."""
        self.setVisible(bool(words))
        if not words:
            return
        styled(self, p, self.objectName())
        repolish(self)
        self.setText(words)
        self.adjustSize()
        self.move(*PLACE)
        self.raise_()
