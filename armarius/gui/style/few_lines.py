"""Words held to a few lines, whatever their length."""

from __future__ import annotations

import re

from PySide6.QtCore import QSize, Qt, QTextBoundaryFinder
from PySide6.QtGui import QFontMetrics, QResizeEvent
from PySide6.QtWidgets import QFrame, QLabel, QScrollArea, QSizePolicy

#: What Qt never breaks a line within, such as words joined by hard spaces.
_UNBROKEN = re.compile(r"[^ \t\n]+")
_BREAK_HERE = "\u200b"
#: How many line heights wide a word may be before it can break anywhere.
_WIDEST_WORD = 20


def _breakable(told: str, metrics: QFontMetrics) -> str:
    """`told` with a place to break after each letter of a very wide word."""
    widest = _WIDEST_WORD * metrics.lineSpacing()

    def broken(found: re.Match[str]) -> str:
        word = found[0]
        if metrics.horizontalAdvance(word) <= widest:
            return word
        # Qt counts in UTF-16, and a letter with its accents is one letter.
        units = word.encode("utf-16-le")
        finder = QTextBoundaryFinder(QTextBoundaryFinder.BoundaryType.Grapheme, word)
        letters: list[str] = []
        start = 0
        while (end := finder.toNextBoundary()) > 0:
            letters.append(units[2 * start : 2 * end].decode("utf-16-le"))
            start = end
        return _BREAK_HERE.join(letters)

    return _UNBROKEN.sub(broken, told)


class FewLines(QScrollArea):
    """Wrapped words that take the height they need up to `lines` lines, and
    scroll within that when they need more."""

    def __init__(self, words: QLabel, lines: int) -> None:
        super().__init__()
        self.words, self.lines = words, lines
        self.setAccessibleName(words.text())
        words.setText(_breakable(words.text(), words.fontMetrics()))
        words.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.setWidget(words)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sized = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        sized.setHeightForWidth(True)
        self.setSizePolicy(sized)

    def _most(self) -> int:
        return self.words.fontMetrics().lineSpacing() * self.lines

    def sizeHint(self) -> QSize:
        width = self.words.sizeHint().width()
        return QSize(width, self.heightForWidth(width))

    def minimumSizeHint(self) -> QSize:
        least = self.words.minimumSizeHint()
        bar = self.verticalScrollBar().sizeHint().width()
        return QSize(least.width() + bar, min(least.height(), self._most()))

    def heightForWidth(self, width: int) -> int:
        """A line with a letter from another font can be a pixel higher, so
        less than half a line over isn't another line."""
        needed, most = self.words.heightForWidth(width), self._most()
        over = needed - most
        return most if over > self.words.fontMetrics().lineSpacing() // 2 else needed

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        # Qt left to itself judges by the width beside the bar, so a bar once
        # shown would stay when the words fit without it.
        if self.words.heightForWidth(self.width()) > self.height():
            self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        else:
            self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.clearFocus()
