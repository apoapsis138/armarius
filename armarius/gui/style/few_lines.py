"""Words held to a few lines, whatever their length."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QLabel, QScrollArea, QSizePolicy


class FewLines(QScrollArea):
    """Wrapped words that take the height they need up to `lines` lines, and
    scroll within that when they need more."""

    def __init__(self, words: QLabel, lines: int) -> None:
        super().__init__()
        self.words, self.lines = words, lines
        words.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.setAccessibleName(words.text())
        self.setWidget(words)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sized = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        sized.setHeightForWidth(True)
        self.setSizePolicy(sized)

    def _most(self) -> int:
        return self.words.fontMetrics().lineSpacing() * self.lines

    def sizeHint(self) -> QSize:
        width = self.words.sizeHint().width()
        return QSize(width, self.heightForWidth(width))

    def heightForWidth(self, width: int) -> int:
        return min(self.words.heightForWidth(width), self._most())

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        # Tab stops only where the keys have something to scroll.
        more = self.words.heightForWidth(self.width()) > self._most()
        focus = Qt.FocusPolicy.StrongFocus if more else Qt.FocusPolicy.NoFocus
        self.setFocusPolicy(focus)
