"""A month as ruled squares in weeks from Sunday: the large one of the
Calendarium, and the small one a date is chosen on.

Pattern: Model/View, as Qt has it: a table of days, and a delegate that draws
each of its squares.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from math import ceil

from PySide6.QtCore import (
    QModelIndex,
    QPersistentModelIndex,
    QPointF,
    QRectF,
    QSignalBlocker,
    QSize,
    Qt,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QIcon,
    QKeyEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QResizeEvent,
    QTextLayout,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from ..port import DayMarkKind
from ..records import WEEKDAYS
from . import pictures
from .cards import CARD_KEYS
from .plain_text import set_plain_tooltip
from .style import gilding, liveries
from .style.flourish import fading, lozenge
from .style.paper import shade
from .style.pieces import serif, text
from .style.tokens import HEADING, HINT, LABEL, XS, Role
from .themes import Palette

_WEEK = 7
_SUNDAY = WEEKDAYS.index("sunday")
_DAYS = WEEKDAYS[_SUNDAY:] + WEEKDAYS[:_SUNDAY]
#: The least height of a large square, the size of a small one, and the most
#: lines of names in a large one.
_TALL, _SMALL, _LINES = 71, QSize(40, 34), 2


@dataclass(frozen=True, slots=True, kw_only=True)
class Square:
    """One day as it is drawn."""

    number: int
    #: All of it in words, for a screen reader.
    label: str
    marks: tuple[DayMarkKind, ...] = ()
    #: What is written in it, and whether each is a holy day's name.
    names: tuple[tuple[str, bool], ...] = ()
    today: bool = False
    sunday: bool = False

    @property
    def holy(self) -> bool:
        return "holy_day" in self.marks


class MonthSquares(QTableWidget):
    """`chosen` is told the place among its days of the one clicked, or come to
    with Enter or Space; in the large one, of each the arrow keys come to."""

    def __init__(
        self, p: Palette, chosen: Callable[[int], object], *, large: bool
    ) -> None:
        super().__init__(0, _WEEK)
        self.p, self.large = p, large
        self.squares: tuple[Square, ...] = ()
        self.blanks = 0
        #: The square a House's sigil closes the month in; None for none.
        self.tailpiece: int | None = None
        #: The place among its days of the one chosen; None for none.
        self.chosen: int | None = None
        self._tell = chosen
        self.setHorizontalHeaderLabels([day.capitalize() for day in _DAYS])
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setShowGrid(False)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.setTabKeyNavigation(False)
        self.viewport().setAutoFillBackground(False)
        for bar in (self.setVerticalScrollBarPolicy, self.setHorizontalScrollBarPolicy):
            bar(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        for header in (self.horizontalHeader(), self.verticalHeader()):
            header.hide()
            header.setMinimumSectionSize(1)
            header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.setItemDelegate(_SquareInk(self))
        self.cellClicked.connect(self._clicked)

    def fill(self, squares: Sequence[Square], blanks: int, now: int | None) -> None:
        """Show those days after that many blank squares, the keyboard on the
        one at `now`, if it is there, with none of them chosen."""
        self.squares, self.blanks, self.chosen = tuple(squares), blanks, None
        rows = ceil((blanks + len(squares)) / _WEEK)
        with QSignalBlocker(self):
            self.clearSpans()
            self.setRowCount(rows)
            for at in range(rows * _WEEK):
                item = QTableWidgetItem()
                if (square := self.square_at(at)) is None:
                    item.setFlags(Qt.ItemFlag.NoItemFlags)
                else:
                    item.setText(str(square.number))
                    item.setData(Qt.ItemDataRole.AccessibleTextRole, square.label)
                self.setItem(*divmod(at, _WEEK), item)
            left = rows * _WEEK - blanks - len(squares)
            closes = self.large and left and liveries.of_palette(self.p).mark
            self.tailpiece = blanks + len(squares) if closes else None
            if closes and left > 1:
                self.setSpan(rows - 1, _WEEK - left, 1, left)
            self._stand_on(now or 0)
        if self.large:
            self.setMinimumHeight(rows * _TALL)
        else:
            self.setFixedSize(_WEEK * _SMALL.width(), rows * _SMALL.height())

    def square_at(self, at: int) -> Square | None:
        day = at - self.blanks
        return self.squares[day] if 0 <= day < len(self.squares) else None

    def choose(self, day: int | None) -> None:
        """Mark that day as the one chosen, and stand on it."""
        self.chosen = day
        if day is not None:
            with QSignalBlocker(self):
                self._stand_on(day)
        self.viewport().update()

    def standing(self) -> int:
        """The day the keyboard is on."""
        return self.currentRow() * _WEEK + self.currentColumn() - self.blanks

    def _stand_on(self, day: int) -> None:
        self.setCurrentCell(*divmod(self.blanks + day, _WEEK))

    def _clicked(self, row: int, column: int) -> None:
        if self.square_at(row * _WEEK + column) is not None:
            self._tell(row * _WEEK + column - self.blanks)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """The arrow keys go from day to day, over the ends of a week."""
        steps = {
            Qt.Key.Key_Left: -1,
            Qt.Key.Key_Right: 1,
            Qt.Key.Key_Up: -_WEEK,
            Qt.Key.Key_Down: _WEEK,
        }
        here = self.standing()
        if step := steps.get(Qt.Key(event.key())):
            if 0 <= here + step < len(self.squares):
                self._stand_on(here + step)
                if self.large:
                    self._tell(here + step)
        elif event.key() in CARD_KEYS:
            self._tell(here)
        else:
            super().keyPressEvent(event)


class _SquareInk(QStyledItemDelegate):
    def __init__(self, month: MonthSquares) -> None:
        super().__init__(month)
        self.month = month

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        month, p = self.month, self.month.p
        at = index.row() * _WEEK + index.column()
        rect, square = QRectF(option.rect), month.square_at(at)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if square is not None:
            # The last rules across and down are drawn inside the month's edge.
            room = QRectF(month.viewport().rect()).adjusted(0, 0, -1, -1)
            ruled = QRectF(rect.topLeft() + QPointF(0.5, 0.5), rect.size())
            ruled = ruled.intersected(room.translated(0.5, 0.5))
            _ground(painter, ruled, square, p, large=month.large)
            chosen = at - month.blanks == month.chosen
            (_large if month.large else _small)(painter, ruled, square, p, chosen)
        elif at == month.tailpiece:
            _tailpiece(painter, rect, p)
        elif month.large:
            _wave(painter, rect.center(), p)
        painter.restore()


def _ground(
    painter: QPainter, rect: QRectF, square: Square, p: Palette, *, large: bool
) -> None:
    if square.today:
        painter.fillRect(rect, QColor(p["selection"]))
    elif square.sunday and large:
        painter.fillRect(rect, shade(p["heading"], 26))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(p["rule-strong"]), 1))
    painter.drawRect(rect)


def _large(
    painter: QPainter, rect: QRectF, square: Square, p: Palette, chosen: bool
) -> None:
    if square.today:
        gilding.gilt_frame(painter, rect.adjusted(1.5, 1.5, -1.5, -1.5), p, gap=0)
    if chosen:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for inset, width in ((2.5, 1.6), (5, 1)):
            painter.setPen(QPen(QColor(p["mark"]), width))
            painter.drawRect(rect.adjusted(inset, inset, -inset, -inset))
    red = square.sunday or square.holy
    inside = rect.adjusted(9, 5, -8, -4)
    number, ink = serif(HEADING, bold=red), p["heading" if red else "foreground"]
    _write(painter, inside, str(square.number), number, ink)
    right = inside.right() - 5
    for mark in reversed(square.marks):
        paint_mark(painter, mark, QPointF(right, inside.top() + 9), 5, p)
        right -= 14
    if square.today:
        said = QRectF(inside.left(), inside.top(), right + 5 - inside.left(), 18)
        painter.setPen(QColor(p["foreground"]))
        painter.setFont(serif(HINT, italic=True))
        painter.drawText(said, Qt.AlignmentFlag.AlignRight, "today")
    top = inside.top() + QFontMetricsF(number).height() - 2
    left, room = inside.left() - 1, rect.width() - 13
    for words, holy in _names(square):
        font = serif(HINT, italic=not holy)
        height = QFontMetricsF(font).height() - 2
        most = 1 if len(square.names) > 1 else _LINES
        for line in _in_lines(words, font, room, most):
            if top + height > rect.bottom() + 1:
                return
            spot = QRectF(left, top, room + 2, height + 2)
            _write(painter, spot, line, font, p["heading" if holy else "foreground"])
            top += height


def _small(
    painter: QPainter, rect: QRectF, square: Square, p: Palette, chosen: bool
) -> None:
    red = square.sunday or square.holy
    spot = rect.adjusted(5, 0, 0, 0)
    font, middle = serif(LABEL, bold=square.sunday), Qt.AlignmentFlag.AlignVCenter
    ink = p["heading" if red else "foreground"]
    _write(painter, spot, str(square.number), font, ink, middle)
    right = rect.right() - 7
    for mark in square.marks[:1]:
        paint_mark(painter, mark, QPointF(right, rect.center().y()), 4, p)
    if chosen:
        painter.setPen(QPen(QColor(p["mark"]), 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(rect.adjusted(1, 1, -1, -1))


def _write(
    painter: QPainter,
    spot: QRectF,
    words: str,
    font: QFont,
    ink: str,
    align: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignTop,
) -> None:
    painter.setFont(font)
    painter.setPen(QColor(ink))
    painter.drawText(spot, align | Qt.AlignmentFlag.AlignLeft, words)


def _names(square: Square) -> tuple[tuple[str, bool], ...]:
    """What there is room to name: all of two, or the first of more."""
    if len(square.names) <= _LINES:
        return square.names
    return square.names[0], (f"{len(square.names) - 1} more", False)


def _in_lines(words: str, font: QFont, width: float, most: int) -> list[str]:
    """`words` as that many lines at most, cut short with "…" where they run on."""
    layout, starts = QTextLayout(words, font), list[int]()
    layout.beginLayout()
    while len(starts) <= most and (line := layout.createLine()).isValid():
        line.setLineWidth(width)
        starts.append(line.textStart())
    layout.endLayout()
    ends = [*starts[1:most], len(words)]
    measured = QFontMetricsF(font)
    return [
        measured.elidedText(words[a:b].strip(), Qt.TextElideMode.ElideRight, width)
        for a, b in zip(starts[:most], ends, strict=True)
    ]


def _wave(painter: QPainter, centre: QPointF, p: Palette) -> None:
    """A faint stroke of the pen, as a scribe fills an empty square."""
    x, y = centre.x(), centre.y()
    line = QPainterPath(QPointF(x - 27, y))
    line.cubicTo(x - 9, y - 12, x + 3, y + 12, x + 27, y)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(shade(p["accent"], 110), 1.1))
    painter.drawPath(line)


def _tailpiece(painter: QPainter, rect: QRectF, p: Palette) -> None:
    """A House's sigil between two fading rules, closing its theme's month."""
    side = min(46.0, rect.height() - 12, rect.width() - 12)
    middle, look = rect.center(), liveries.look(p)
    sign = look.sign(p["heading"], 46)
    near, far = side / 2 + 20, min(side / 2 + 140, rect.width() / 2 - 6)
    if far > near:
        for way in (-1, 1):
            start, end = middle.x() + way * near, middle.x() + way * far
            painter.setPen(fading(p["accent"], start, end, 1.1))
            painter.drawLine(QPointF(start, middle.y()), QPointF(end, middle.y()))
    spot = QRectF(middle.x() - side / 2, middle.y() - side / 2, side, side)
    # The rules of the days over it and before it, which end at its edge.
    painter.setPen(QPen(QColor(p["rule-strong"]), 1))
    edge = rect.adjusted(0.5, 0.5, 0, 0)
    painter.drawPolyline([edge.bottomLeft(), edge.topLeft(), edge.topRight()])
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.drawPixmap(spot, sign, QRectF(sign.rect()))


def paint_mark(
    painter: QPainter, kind: DayMarkKind, centre: QPointF, r: float, p: Palette
) -> None:
    """The mark of what falls on a day, told from the rest by its shape: a
    cross pattée, a triangle, a lozenge or a ring; none for another event."""
    x, y = centre.x(), centre.y()
    painter.setPen(Qt.PenStyle.NoPen)
    if kind == "holy_day":
        painter.setBrush(QColor(p["heading"]))
        # A limb of the cross: how far out from its centre, and how far aside.
        limb = ((0.1, 0.18), (1, 0.62), (1, -0.62), (0.1, -0.18))
        for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            corners = [
                QPointF(x + r * (a * out + b * aside), y + r * (b * out + a * aside))
                for out, aside in limb
            ]
            painter.drawPolygon(QPolygonF(corners))
        painter.drawRect(QRectF(x - r * 0.25, y - r * 0.25, r * 0.5, r * 0.5))
    elif kind == "evil_day":
        painter.setBrush(QColor(p["foreground"]))
        points = ((-r, -r * 0.9), (r, -r * 0.9), (0, r))
        painter.drawPolygon(QPolygonF([QPointF(x + a, y + b) for a, b in points]))
    elif kind == "entry":
        painter.setBrush(QColor(p["mark"]))
        lozenge(painter, x, y, r)
    elif kind == "due":
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(p["mark"]), r * 0.36))
        painter.drawEllipse(centre, r * 0.8, r * 0.8)


def mark_picture(kind: DayMarkKind, p: Palette, side: int = 14) -> QPixmap:
    """That mark as a picture, for a label or a row."""
    picture = QPixmap(side * 2, side * 2)
    picture.fill(Qt.GlobalColor.transparent)
    picture.setDevicePixelRatio(2)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    paint_mark(painter, kind, QPointF(side / 2, side / 2), side * 0.36, p)
    painter.end()
    return picture


class WeekdayRow(QWidget):
    """The names of the days over a month's columns, or that many `letters` of
    each; three where the names have no room."""

    def __init__(self, p: Palette, size: Role, letters: int | None = None) -> None:
        super().__init__()
        self._letters, self._days = letters, list[QLabel]()
        along = QHBoxLayout(self)
        along.setContentsMargins(0, 0, 0, 0)
        along.setSpacing(0)
        for name in _DAYS:
            first = name == _DAYS[0]
            face = serif(size, caps=True, bold=first)
            day = text(
                name.capitalize()[:letters], p["heading" if first else "label"], face
            )
            day.setAlignment(Qt.AlignmentFlag.AlignCenter)
            day.setMinimumWidth(1)
            day.setAccessibleName(name.capitalize())
            self._days.append(day)
            along.addWidget(day, 1)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if self._letters is None:
            names = [name.capitalize() for name in _DAYS]
            room = self.width() / _WEEK - XS
            named = zip(self._days, names, strict=True)
            fits = all(
                QFontMetricsF(day.font()).horizontalAdvance(name) <= room
                for day, name in named
            )
            for day, name in zip(self._days, names, strict=True):
                day.setText(name if fits else name[:3])


def month_turner(
    later: bool, p: Palette, to: int | None, turn: Callable[[int], object]
) -> QPushButton:
    """The caret that turns to the month `to`, if there is one."""
    words = "Next Month" if later else "Previous Month"
    icon: QIcon = pictures.icon("after" if later else "before", p["mark"], 18)
    button = QPushButton(icon, "")
    button.setObjectName("turner")
    button.setAutoDefault(False)
    button.setFixedSize(24, 24 + XS)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setAccessibleName(words)
    set_plain_tooltip(button, words)
    button.setEnabled(to is not None)
    button.clicked.connect(lambda _checked=False: None if to is None else turn(to))
    return button
