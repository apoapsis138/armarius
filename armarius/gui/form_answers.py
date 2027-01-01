"""What the answers to a form come to, drawn under its questions: the tables and
facts of them, and then what it says of them and why it refuses."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QGridLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..port import Asked, Fact, SectionView
from .form_fields import Rows
from .sections import fact_rows, hint_line
from .style.pieces import serif, text
from .style.titles import chapter_title
from .style.tokens import VALUE, M, S
from .themes import Palette
from .widgets.layouts import discard
from .widgets.ledgers import rows_model, rows_view, show_picked

#: How high what a long list's answers would do is, in pixels.
_SUMMARY = 111
#: How high it may grow to fit a table.
_MOST = 2 * _SUMMARY


class Foot(QScrollArea):
    """What a long list's answers would do, at one height, scrolling past it. It
    grows to the tallest table put in it, and never shrinks again."""

    def __init__(self, outcome: Outcome) -> None:
        super().__init__()
        self._outcome = outcome
        inside = QWidget()
        self._column = QVBoxLayout(inside)
        self._column.setContentsMargins(0, 0, 0, 0)
        self._column.addWidget(outcome, 1)
        self.setWidgetResizable(True)
        self.setWidget(inside)
        self.setFixedHeight(_SUMMARY)

    def put_over(self, widget: QWidget) -> None:
        self._column.insertWidget(0, widget)

    def comes_to(self, asked: Asked) -> bool:
        """Show it; whether there is anything to show."""
        found = self._outcome.comes_to(asked)
        if asked.tables:
            fits = self._outcome.sizeHint().height()
            self.setFixedHeight(max(self.height(), min(fits, _MOST)))
        return found


class Outcome(QWidget):
    """A form's tables and facts, drawn again only as they change, over what it
    says."""

    def __init__(self, says: QLabel, p: Palette) -> None:
        super().__init__()
        self.says, self.p = says, p
        self._shown: tuple[tuple[SectionView, ...], tuple[Fact, ...]] = ((), ())
        self._parts: list[QWidget] = []
        self._column = QVBoxLayout(self)
        self._column.setContentsMargins(0, 0, 0, 0)
        self._column.setSpacing(S)
        self._column.addWidget(says)

    def comes_to(self, asked: Asked) -> bool:
        """Show them; whether there is anything to show."""
        self.says.setVisible(bool(self.says.text()))
        if (now := (asked.tables, asked.facts)) != self._shown:
            self._shown = now
            for part in self._parts:
                self._column.removeWidget(part)
                discard(part)
            self._parts = [part for each in asked.tables for part in self._table(each)]
            if asked.facts:
                self._parts.append(fact_rows(asked.facts, self.p))
            for place, part in enumerate(self._parts):
                self._column.insertWidget(place, part)
                part.show()
        return bool(self._parts or self.says.text())

    def _table(self, listed: SectionView) -> list[QWidget]:
        columns = listed.columns
        if not listed.entries:
            empty = hint_line(listed.empty, self.p)
            return [chapter_title(listed.title, self.p), empty]
        numeric = {columns.index(each) for each in listed.numeric_columns}
        rows = [(entry.key, entry.cells) for entry in listed.entries]
        view = rows_view(rows_model(columns, rows, numeric), self.p, None, stretch=0)
        view.setAccessibleName(listed.title)
        show_picked(view, listed.chosen)
        notes = [hint_line(each, self.p) for each in listed.notes]
        return [chapter_title(listed.title, self.p), view, *notes]


def make_words(
    column: QVBoxLayout,
    grid: QGridLayout,
    face: QFont,
    p: Palette,
    *,
    listing: bool,
    confirming: bool,
) -> tuple[QLabel, QLabel, Foot | Outcome, Rows | None]:
    """Build and attach the form's rows container, summary label, and error
    label to `column`."""
    if listing:
        face = serif(VALUE, symbols=True)
    says = text("", p["foreground"], face, wrap=True)
    says.setTextFormat(Qt.TextFormat.RichText)
    error = text("", p["text-error"], serif(VALUE, italic=True), wrap=True)
    error.setTextFormat(Qt.TextFormat.PlainText)
    foot: Foot | Outcome
    if listing:
        scrolls: Rows | None = None
        column.addLayout(grid, 1)
        column.addSpacing(M)
        says.setAlignment(Qt.AlignmentFlag.AlignTop)
        foot = Foot(Outcome(says, p))
        column.addWidget(foot)
    else:
        foot = Outcome(says, p)
        scrolls = Rows(grid, foot, gap=0 if confirming else M)
        column.addWidget(scrolls, 1)
    column.addWidget(error)
    error.hide()
    return says, error, foot, scrolls
