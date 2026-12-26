"""The opening lines of a longer text, as a card shows them."""

from __future__ import annotations

from typing import Final

from PySide6.QtCore import QSize
from PySide6.QtGui import QFont, QFontMetricsF, QResizeEvent

from .pieces import EndLine

LINES: Final = 2


def opening_lines(words: str, metrics: QFontMetricsF, width: float) -> list[str]:
    """The first `LINES` lines of `words`, broken between words, the last
    ending in "…" where more follows."""

    def fits(line: str) -> bool:
        return metrics.horizontalAdvance(line) <= width

    lines = [""]
    for word in words.split():
        longer = f"{lines[-1]} {word}".lstrip()
        if fits(longer) or not lines[-1]:
            lines[-1] = longer
        elif len(lines) < LINES:
            lines.append(word)
        else:
            kept = lines[-1].split()
            while len(kept) > 1 and not fits(f"{' '.join(kept)}…"):
                kept.pop()
            lines[-1] = f"{' '.join(kept).rstrip(',;:.')}…"
            break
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

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        shown = "\n".join(self._lines(self.width()))
        if shown != self.text():
            self.setText(shown)
