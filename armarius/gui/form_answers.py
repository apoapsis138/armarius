"""What the answers to a form come to, drawn under its questions: the tables and
facts of them, and then what it says of them and why it refuses."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from functools import partial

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

from ..port import Act, Asked, Fact, Question, SectionView
from .act_rows import act_rows
from .form_fields import Rows
from .pick_rows import PickRows
from .sections import fact_rows, hint_line, plain_line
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


def fields_of(asked: Asked) -> tuple[Question, ...]:
    """What is asked in fields: all but what a table's rows answer."""
    by_rows = {each.answers for each in asked.tables}
    by_rows |= {row.key for x in asked.tables if x.is_each_asked for row in x.entries}
    return tuple(each for each in asked.questions if each.key not in by_rows)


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

    def stops(self) -> list[QWidget]:
        return self._outcome.stops()

    def comes_to(self, asked: Asked) -> bool:
        """Show it; whether there is anything to show."""
        found = self._outcome.comes_to(asked)
        if asked.tables:
            fits = self._outcome.sizeHint().height()
            self.setFixedHeight(max(self.height(), min(fits, _MOST)))
        return found


def _changed(parts: list[QWidget]) -> list[PickRows]:
    """The tables whose rows are each changed in a box."""
    rows = [each for each in parts if isinstance(each, PickRows)]
    return [each for each in rows if each.listed.is_each_asked]


class Outcome(QWidget):
    """What a form has to be settled first, its tables and its facts, drawn
    again only as they change, over what it says."""

    def __init__(
        self,
        says: QLabel,
        p: Palette,
        settle: Callable[[Act], object],
        answer: Callable[[str, str], object],
        change: Callable[[str], object],
    ) -> None:
        """`change` asks, in a box of its own, the question of that key."""
        super().__init__()
        self.says, self.p, self._settle, self._answer = says, p, settle, answer
        self._change = change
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
            self._shown, before = now, self._parts
            at = self.window().focusWidget()
            was_in = {x.listed.key for x in _changed(before) if x.view is at}
            self._parts = [
                part for each in asked.tables for part in self._table(each, asked)
            ]
            for part in before:
                self._column.removeWidget(part)
                if part not in self._parts:
                    discard(part)
            if first := asked.to_settle:
                title = f"{first.title} ({len(first.entries)})"
                rows = act_rows(first, self.p, self._settle)
                self._parts[:0] = [chapter_title(title, self.p), rows]
            if asked.facts:
                self._parts.append(fact_rows(asked.facts, self.p))
            for place, part in enumerate(self._parts):
                self._column.insertWidget(place, part)
                part.show()
            for rows in _changed(self._parts):
                if rows.listed.key in was_in:
                    rows.view.setFocus()
        return bool(self._parts or self.says.text())

    def stops(self) -> list[QWidget]:
        """What Tab comes to here: each table with a row to choose, and each
        button that asks something of its own."""
        return [
            stop
            for each in self._parts
            if isinstance(each, PickRows)
            for stop in (*([each.view] if each.open_to else []), *each.asks)
        ]

    def _rows(self, listed: SectionView, asked: Asked) -> PickRows:
        """Its rows to choose from: those on show already, if only the one chosen
        is another, which keeps the keyboard where it is."""
        if listed.is_each_asked:
            return self._rows_to_change(listed)
        (question,) = [x for x in asked.questions if x.key == listed.answers]
        open_to = frozenset(x.key for x in listed.entries if x.key in question.values)
        for each in self._parts:
            if (
                isinstance(each, PickRows)
                and each.open_to == open_to
                and replace(each.listed, chosen="") == replace(listed, chosen="")
            ):
                each.show_chosen(listed.chosen)
                return each
        pick = partial(self._answer, question.key)
        return PickRows(listed, open_to, self.p, pick, self._settle)

    def _rows_to_change(self, listed: SectionView) -> PickRows:
        """Its rows, at the one that was come to if it is still there."""
        open_to = frozenset(each.key for each in listed.entries)
        rows = PickRows(listed, open_to, self.p, self._change, self._settle)
        for each in self._parts:
            if isinstance(each, PickRows) and each.listed.key == listed.key:
                rows.show_chosen(each.chosen)
        return rows

    def _table(self, listed: SectionView, asked: Asked) -> list[QWidget]:
        columns = listed.columns
        if not listed.entries:
            advice = [plain_line(x, self.p["foreground"]) for x in listed.advice]
            empty = hint_line(listed.empty, self.p)
            return [*advice, chapter_title(listed.title, self.p), empty]
        if listed.answers or listed.is_each_asked:
            return [self._rows(listed, asked)]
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
    answer: Callable[[str, str], object],
    change: Callable[[str], object],
) -> tuple[QLabel, QLabel, QLabel, Foot | Outcome, Rows | None]:
    """Build and attach the form's rows container, summary label, warnings and
    error label to `column`. Only the last two never scroll out of view."""
    if listing:
        face = serif(VALUE, symbols=True)
    says = text("", p["foreground"], face, wrap=True)
    says.setTextFormat(Qt.TextFormat.RichText)
    warns = text("", p["text-warning"], face, wrap=True)
    warns.setTextFormat(Qt.TextFormat.PlainText)
    warns.hide()
    error = text("", p["text-error"], serif(VALUE, italic=True), wrap=True)
    error.setTextFormat(Qt.TextFormat.PlainText)
    outcome = Outcome(says, p, settle, answer, change)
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
    column.addWidget(warns)
    column.addWidget(error)
    error.hide()
    return says, warns, error, foot, scrolls
