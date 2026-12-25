"""Words held to a few lines, whatever their length."""

from __future__ import annotations

import re

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QFrame, QLabel, QScrollArea, QSizePolicy

#: As much of an unbroken word as is sure to fit across a page.
_LONG_WORD = re.compile(r"\S{40}")
_BREAK_HERE = "\u200b"


class FewLines(QScrollArea):
    """Wrapped words that take the height they need up to `lines` lines, and
    scroll within that when they need more."""

    def __init__(self, words: QLabel, lines: int) -> None:
        super().__init__()
        self.words, self.lines = words, lines
        self.setAccessibleName(words.text())
        words.setText(_LONG_WORD.sub(rf"\g<0>{_BREAK_HERE}", words.text()))
        words.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.setWidget(words)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sized = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        sized.setHeightForWidth(True)
        self.setSizePolicy(sized)

    def _most(self) -> int:
        return self.words.fontMetrics().lineSpacing() * self.lines

    def _scrolls(self, width: int) -> bool:
        """Whether the words need more lines than they may have. A line with
        a letter from another font can be a pixel higher, which isn't one."""
        half_a_line = self.words.fontMetrics().lineSpacing() // 2
        return self.words.heightForWidth(width) > self._most() + half_a_line

    def sizeHint(self) -> QSize:
        width = self.words.sizeHint().width()
        return QSize(width, self.heightForWidth(width))

    def minimumSizeHint(self) -> QSize:
        least = self.words.minimumSizeHint().height()
        return QSize(super().minimumSizeHint().width(), min(least, self._most()))

    def heightForWidth(self, width: int) -> int:
        return (
            self._most() if self._scrolls(width) else self.words.heightForWidth(width)
        )

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        # Qt left to itself judges by the width beside the bar, so a bar once
        # shown would stay when the words fit without it.
        if self._scrolls(self.width()):
            self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        else:
            self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.clearFocus()
