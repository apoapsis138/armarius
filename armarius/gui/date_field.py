"""The field of a question that asks a day: typed, or chosen on a small month
that its button drops."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget

from ..port import Question, SmallCalendar
from ..port.almanac import month_number, typed_date
from . import pictures
from .month_squares import MonthSquares, Square, month_turner, weekday_row
from .plain_text import set_plain_tooltip
from .season_panel import GiltPanel
from .style.paper import lift
from .style.pieces import serif, text
from .style.tokens import HEADING, HINT, M, S
from .themes import Palette

_WIDTH = 150


class DateField(QWidget):
    def __init__(self, said: Callable[[str], None], p: Palette) -> None:
        super().__init__()
        self.p, self._said = p, said
        self._calendar: SmallCalendar | None = None
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(S)
        self.line = QLineEdit()
        self.line.setFixedWidth(_WIDTH)
        self.line.textEdited.connect(said)
        row.addWidget(self.line)
        self.button = QPushButton(pictures.icon("calendar", p["label"], 16), "")
        self.button.setObjectName("edit")
        self.button.setAutoDefault(False)
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.setAccessibleName("Choose a Day")
        set_plain_tooltip(self.button, "Choose a Day")
        self.button.clicked.connect(self._drop)
        row.addWidget(self.button)
        self.setFocusProxy(self.line)

    def stops(self) -> list[QWidget]:
        """What Tab goes to in it, in order."""
        return [self.line, self.button]

    def show_question(self, question: Question) -> None:
        self._calendar = question.calendar
        self.line.setPlaceholderText(question.example)
        self.line.setAccessibleName(question.label)
        if self.line.text() != question.now:
            self.line.setText(str(question.now))

    def _drop(self) -> None:
        if self._calendar is not None:
            SmallMonthPanel(self, self._calendar).drop_under(self.button)

    def choose(self, day: str) -> None:
        self.line.setText(day)
        self._said(day)


class SmallMonthPanel(GiltPanel):
    """The month of the day typed, or today's, which can be turned to others."""

    def __init__(self, field: DateField, calendar: SmallCalendar) -> None:
        super().__init__(field.p, parent=field, flags=Qt.WindowType.Popup)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        lift(self, field.p, blur=24, drop=4)
        self._field, self._calendar = field, calendar
        column = QVBoxLayout(self)
        column.setContentsMargins(M, M, M, M)
        column.setSpacing(S)
        self._head = QHBoxLayout()
        self._head.setSpacing(0)
        self.title = text("", field.p["heading"], serif(HEADING))
        self._head.addWidget(self.title, 1)
        self._turners: list[QPushButton] = []
        column.addLayout(self._head)
        column.addWidget(weekday_row(field.p, HINT, letters=2))
        self.squares = MonthSquares(field.p, self._take, large=False)
        column.addWidget(self.squares)
        typed = typed_date(field.line.text())
        self.turn(month_number(typed or calendar.today), typed.day if typed else 0)

    def turn(self, number: int, day: int = 0) -> None:
        """Show that month, with its `day` chosen unless that is 0."""
        month = self._calendar.month(number)
        self._days = month.days
        self.title.setText(month.title)
        later = self._turners[1].hasFocus() if self._turners else False
        for old in self._turners:
            self._head.removeWidget(old)
            old.deleteLater()
        ways = ((False, month.before), (True, month.after))
        self._turners = [month_turner(w, self.p, to, self.turn) for w, to in ways]
        for button in self._turners:
            self._head.addWidget(button)
        days = enumerate(zip(month.days, month.marks, strict=True))
        squares = [
            Square(
                number=n + 1,
                label=words,
                marks=marks,
                today=n == month.today,
                sunday=(month.blanks + n) % 7 == 0,
            )
            for n, (words, marks) in days
        ]
        self.squares.fill(squares, month.blanks, month.today)
        self.squares.setAccessibleName(month.title)
        if day:
            self.squares.choose(day - 1)
        elif self.isVisible():
            self._turners[later].setFocus(Qt.FocusReason.OtherFocusReason)
        self.adjustSize()

    def _take(self, day: int) -> None:
        self.close()
        self._field.choose(self._days[day])

    def drop_under(self, button: QWidget) -> None:
        """Show it just under `button`, or over it where there is no room, with
        the keyboard on its days."""
        room = button.screen().availableGeometry()
        corner = button.mapToGlobal(QPoint(0, button.height()))
        if corner.y() + self.height() > room.bottom():
            corner.setY(corner.y() - button.height() - self.height())
        corner.setX(max(room.left(), min(corner.x(), room.right() - self.width())))
        self.move(corner)
        self.show()
        self.squares.setFocus()
