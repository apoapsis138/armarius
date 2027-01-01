"""What the answers to a form come to, drawn under its questions: the tables and
facts of them, and then what it says of them and why it refuses."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QGridLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..port import Act, Asked, Fact, SectionView
from .act_rows import act_rows
from .form_fields import Rows
from .sections import fact_rows, hint_line
from .style.pieces import serif, text
from .style.titles import chapter_title
from .style.tokens import VALUE, M, S
from .style.window_frame import Window
from .themes import Palette
from .widgets.layouts import discard
from .widgets.ledgers import rows_model, rows_view, show_picked

#: How high what a long list's answers would do is, in pixels.
_SUMMARY = 111
#: How high it may grow to fit a table.
_MOST = 2 * _SUMMARY
#: How high a box may be before its questions scroll, in pixels.
TALLEST = 820


def height_of(box: Window, scrolls: Rows | None, width: int) -> int:
    """How high `box` is at `width`, its questions scrolling past `TALLEST`.
    Qt says so only while a line on it wraps."""

    def now() -> int:
        # A layout measures by what it was last told, which a row shown or a
        # list made less high since only posts.
        QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
        box.column.invalidate()
        wraps = box.hasHeightForWidth()
        return box.heightForWidth(width) if wraps else box.sizeHint().height()

    if scrolls is None or scrolls.isHidden():
        return now()
    sides = box.column.contentsMargins()
    inside = width - sides.left() - sides.right()
    scrolls.fit(inside)
    most = min(TALLEST, box.screen().availableGeometry().height())
    if (over := now() - most) > 0:
        scrolls.fit(inside, over)
    return now()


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
    """What a form has to be settled first, its tables and its facts, drawn
    again only as they change, over what it says."""

    def __init__(
        self, says: QLabel, p: Palette, settle: Callable[[Act], object]
    ) -> None:
        super().__init__()
        self.says, self.p, self._settle = says, p, settle
        self._shown: tuple[
            SectionView | None, tuple[SectionView, ...], tuple[Fact, ...]
        ] = (None, (), ())
        self._parts: list[QWidget] = []
        self._column = QVBoxLayout(self)
        self._column.setContentsMargins(0, 0, 0, 0)
        self._column.setSpacing(S)
        self._column.addWidget(says)

    def comes_to(self, asked: Asked) -> bool:
        """Show them; whether there is anything to show."""
        self.says.setVisible(bool(self.says.text()))
        if (now := (asked.to_settle, asked.tables, asked.facts)) != self._shown:
            self._shown = now
            for part in self._parts:
                self._column.removeWidget(part)
                discard(part)
            self._parts = [part for each in asked.tables for part in self._table(each)]
            if first := asked.to_settle:
                title = f"{first.title} ({len(first.entries)})"
                rows = act_rows(first, self.p, self._settle)
                self._parts[:0] = [chapter_title(title, self.p), rows]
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
    settle: Callable[[Act], object],
) -> tuple[QLabel, QLabel, Foot | Outcome, Rows | None]:
    """Build and attach the form's rows container, summary label, and error
    label to `column`."""
    if listing:
        face = serif(VALUE, symbols=True)
    says = text("", p["foreground"], face, wrap=True)
    says.setTextFormat(Qt.TextFormat.RichText)
    error = text("", p["text-error"], serif(VALUE, italic=True), wrap=True)
    error.setTextFormat(Qt.TextFormat.PlainText)
    outcome = Outcome(says, p, settle)
    foot: Foot | Outcome = outcome
    if listing:
        scrolls: Rows | None = None
        column.addLayout(grid, 1)
        column.addSpacing(M)
        says.setAlignment(Qt.AlignmentFlag.AlignTop)
        foot = Foot(outcome)
        column.addWidget(foot)
    else:
        scrolls = Rows(grid, foot, gap=0 if confirming else M)
        column.addWidget(scrolls, 1)
    column.addWidget(error)
    error.hide()
    return says, error, foot, scrolls
