"""The parts every sheet and page is laid out with: core text as a label
or a grid of labels, widgets side by side, and the line over a part of a
section. None of them reads a saga."""

from __future__ import annotations

import re

from PySide6.QtCore import Qt
from PySide6.QtGui import (
    QFont,
    QFontDatabase,
)
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QWidget,
)

from .markup_html import to_html
from .plain_text import RichLabel
from .style.pieces import (
    serif,
    text,
)
from .style.tokens import LABEL, VALUE, XS, M, S
from .themes import Palette


def _fixed_font() -> QFont:
    font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    font.setFamilies(["Cascadia Mono", "Consolas", font.family()])
    return font


class TextBlock(RichLabel):
    """Core text (app markup) as a selectable, wrapping label."""

    def __init__(
        self, words: str, palette: Palette, *, pre: bool = False, mono: bool = False
    ) -> None:
        """`pre` keeps runs of spaces; `mono` also sets a fixed-pitch font,
        for the core's tables padded into columns."""
        super().__init__(to_html(words, palette, pre=pre or mono))
        if mono:
            self.setFont(_fixed_font())
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)


class PointsLine(TextBlock):
    """The creation points under a Characteristic card's description in
    the inspector while `name`'s card is edited In Creation, set again
    (show_points) at each change of the score."""

    def __init__(self, name: str, palette: Palette) -> None:
        super().__init__("", palette)
        self.name, self.p = name, palette
        self.setFont(serif(VALUE))
        self.setContentsMargins(0, S, 0, 0)

    def show_points(self, points: str) -> None:
        self.setText(to_html(points, self.p))


_ALIGNED = re.compile(r"^\[\$label\](.*?):\s*\[/\] (.*)$")


def is_aligned(line: str) -> bool:
    """Whether `line` is one of the core's `label: value` lines
    (markup.aligned)."""
    return _ALIGNED.match(line) is not None


def aligned_parts(line: str) -> tuple[str, str]:
    """One of the core's `label: value` lines (is_aligned) as its label,
    without the colon, and its value (markup)."""
    match = _ALIGNED.match(line)
    assert match is not None, line
    return match.group(1).strip(), match.group(2)


def label_values(words: str, palette: Palette) -> QWidget:
    """The core's `label: value` lines (markup.aligned) as a two-column
    grid, since a proportional font can't line them up with spaces; any
    other text as a TextBlock."""
    lines = [_ALIGNED.match(line) for line in words.splitlines()]
    if not lines or not all(lines):
        return TextBlock(words, palette)
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(M)
    grid.setVerticalSpacing(XS)
    for row, match in enumerate(lines):
        assert match is not None
        grid.addWidget(
            text(f"{match.group(1)}:", palette["label"]),
            row,
            0,
            Qt.AlignmentFlag.AlignTop,
        )
        grid.addWidget(TextBlock(match.group(2), palette), row, 1)
    grid.setColumnStretch(1, 1)
    grid.setRowStretch(len(lines), 1)
    return box


_GAP = re.compile(r"\s{2,}")
_BOLD_LINE = re.compile(r"^\[b\](.*)\[/\]$")


def columns_text(words: str, p: Palette) -> QWidget:
    """The core's text padded into columns with spaces, as a grid, since
    the page's proportional type can't line them up: a line in bold stays
    bold in every cell, and the first column doesn't wrap."""
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(M)
    grid.setVerticalSpacing(XS)
    rows: list[list[str]] = []
    for line in words.splitlines():
        bold = _BOLD_LINE.match(line.strip())
        inner = bold.group(1) if bold else line
        cells = _GAP.split(inner.strip()) if inner.strip() else [""]
        if bold:
            cells = [f"[b]{cell}[/]" if cell else "" for cell in cells]
        if inner.startswith("  ") and len(cells) > 1:
            cells.insert(0, "")
        rows.append(cells)
    width = max((len(cells) for cells in rows), default=1)
    for row, cells in enumerate(rows):
        if len(cells) == 1:
            grid.addWidget(TextBlock(cells[0] or " ", p), row, 0, 1, width)
            continue
        for column, cell in enumerate(cells):
            block = TextBlock(cell, p)
            if column == 0:
                block.setWordWrap(False)
            span = width - column if column == len(cells) - 1 else 1
            grid.addWidget(block, row, column, 1, span)
    grid.setColumnStretch(width - 1, 1)
    return box


def side_by_side(*widgets: QWidget, spacing: int = 24) -> QWidget:
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(spacing)
    for widget in widgets:
        row.addWidget(widget, 1, Qt.AlignmentFlag.AlignTop)
    return box


def subheading(words: str, p: Palette) -> QLabel:
    label = text(words, p["heading"], serif(LABEL, italic=True))
    label.setContentsMargins(0, S, 0, 0)
    return label
