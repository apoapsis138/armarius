"""The opening lines of a longer text, as a card shows them."""

from __future__ import annotations

from typing import Final, override

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFont, QFontMetricsF

from .pieces import EndLine

LINES: Final = 2


def opening_lines(words: str, metrics: QFontMetricsF, width: float) -> list[str]:
    """The first `LINES` lines of `words`, broken between words, the last
    ending in "…" where more follows."""

    def fits(line: str) -> bool:
        return metrics.horizontalAdvance(line) <= width

    def cut(line: str) -> str:
        """`line`, too wide by its last word, without what there is no room for."""
        first, *more = line.split()
        kept = [first, *more[:-1]]
        while len(kept) > 1 and not fits(f"{' '.join(kept)}…"):
            kept.pop()
        ended = f"{' '.join(kept).rstrip(',;:.')}…"
        return metrics.elidedText(ended, Qt.TextElideMode.ElideRight, width)

    lines = [""]
    for word in words.split():
        longer = f"{lines[-1]} {word}".lstrip()
        if not fits(longer) and lines[-1] and len(lines) < LINES:
            lines.append("")
            longer = word
        if not fits(longer):
            lines[-1] = cut(longer)
            break
        lines[-1] = longer
    return lines


class Opening(EndLine):
    """A text's opening lines, wrapped to the width it is given."""

    def __init__(self, words: str, colour: str, font: QFont) -> None:
        super().__init__(" ".join(words.split()), colour, font)
        policy = self.sizePolicy()
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def _lines(self, width: int) -> list[str]:
        return opening_lines(self.words, QFontMetricsF(self.font()), width)

    def heightForWidth(self, width: int) -> int:
        line = QFontMetricsF(self.font()).lineSpacing()
        return round(line * len(self._lines(width)))

    def minimumSizeHint(self) -> QSize:
        return QSize(0, self.heightForWidth(self.width()))

    def sizeHint(self) -> QSize:
        return self.minimumSizeHint()

    @override
    def fit(self) -> None:
        shown = "\n".join(self._lines(self.width()))
        if shown != self.text():
            self.setText(shown)
