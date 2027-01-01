"""The Calendarium: the month on show as a page of a Book of Hours, under the
buttons that move the date."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import QEvent, QObject, QPoint, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..port import Act, DayMarkKind, DayView, SagaView
from .acts import act_button, asks_for_menu, delete_asked
from .day_inspector import CALENDARIUM, day_menu, deleted_by_key
from .medallions import Medallion
from .month_squares import MonthSquares, Square, mark_picture, month_turner, weekday_row
from .picks import Picks
from .places import at
from .plain_text import plain_label, set_plain_tooltip
from .season_panel import GiltPanel
from .style.pieces import serif, text
from .style.titles import INITIAL_SCALE, GiltName
from .style.tokens import HEADING, HINT, LABEL, PAGE_TITLE, XL, L, M, S
from .themes import Palette

_KEY: tuple[tuple[DayMarkKind, str], ...] = (
    ("holy_day", "Holy day"),
    ("evil_day", "Evil day"),
    ("entry", "Calendar entry"),
    ("due", "Falls due"),
)


class MonthPage(QWidget):
    def __init__(
        self,
        view: SagaView,
        p: Palette,
        picks: Picks,
        ask: Callable[[Act], object],
        turn: Callable[[int], object],
    ) -> None:
        super().__init__()
        self.view, self.p, self.picks, self.ask = view, p, picks, ask
        self.month = view.calendarium
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(S)
        if self.month.acts:
            column.addLayout(self._buttons())
        page = GiltPanel(p, flourish=26)
        inside = QVBoxLayout(page)
        inside.setContentsMargins(XL, L, XL, L)
        inside.setSpacing(S)
        inside.addLayout(self._head(turn))
        inside.addWidget(weekday_row(p, LABEL))
        self.squares = at(MonthSquares(p, self._choose, large=True), CALENDARIUM)
        self.squares.setAccessibleName(self.month.title)
        days = self.month.days
        today = next((n for n, day in enumerate(days) if day.is_today), None)
        self.squares.fill([_square(day) for day in days], self.month.blanks, today)
        _DayActions(self)
        inside.addWidget(self.squares, 1)
        inside.addLayout(self._key())
        column.addWidget(page, 1)
        picks.listed(CALENDARIUM, self._mark)

    def _buttons(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(M)
        buttons = [
            act_button(act.label, self.p, partial(self.ask, act), CALENDARIUM)
            for act in self.month.acts
        ]
        if self.month.until:
            until = act_button("Advance Until…", self.p, self._drop_until, CALENDARIUM)
            self.until: QPushButton = until
            buttons.insert(1, until)
        for button in buttons:
            row.addWidget(button)
        row.addStretch(1)
        return row

    def _head(self, turn: Callable[[int], object]) -> QGridLayout:
        p, view, month = self.p, self.view, self.month
        head = QGridLayout()
        # Over the middle of the month whatever is beside it.
        head.setColumnStretch(0, 1)
        head.setColumnStretch(2, 1)
        name = GiltName(month.title, p, PAGE_TITLE.size * INITIAL_SCALE)
        middle = Qt.AlignmentFlag.AlignVCenter
        head.addWidget(name, 0, 0, middle | Qt.AlignmentFlag.AlignLeft)
        medallion = Medallion(
            month.season, month.year, p, radius=26, now=True, drawn_as=view.medallions
        )
        set_plain_tooltip(medallion, "")
        head.addWidget(medallion, 0, 1, Qt.AlignmentFlag.AlignCenter)
        side = QHBoxLayout()
        side.setSpacing(0)
        side.addStretch(1)
        side.addWidget(text(month.season, p["label"], serif(HEADING, italic=True)))
        side.addSpacing(S)
        for later, to in ((False, month.before), (True, month.after)):
            button = month_turner(later, p, to, turn)
            side.addWidget(at(button, CALENDARIUM, "later" if later else "earlier"))
        head.addLayout(side, 0, 2)
        return head

    def _key(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(S)
        row.setContentsMargins(L, 0, L, 0)
        for mark, words in _KEY:
            picture = plain_label()
            picture.setPixmap(mark_picture(mark, self.p))
            row.addWidget(picture)
            row.addWidget(text(words, self.p["label"], serif(HINT, italic=True)))
            row.addSpacing(M)
        row.addStretch(1)
        return row

    def _choose(self, day: int) -> None:
        self.picks.choose(CALENDARIUM, self.month.days[day].title)

    def _mark(self, title: str) -> None:
        days = enumerate(self.month.days)
        self.squares.choose(next((n for n, day in days if day.title == title), None))

    def _drop_until(self) -> None:
        # start-up: load the list only when it is asked for.
        from .until_list import UntilList

        UntilList(self.view, self.p, self.ask, self).drop_under(self.until)


class _DayActions(QObject):
    """The menu of a day (right-click, Menu, Shift+F10) and its Delete key."""

    def __init__(self, page: MonthPage) -> None:
        super().__init__(page)
        self._page, squares = page, page.squares
        squares.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        squares.customContextMenuRequested.connect(self._clicked)
        squares.installEventFilter(self)

    def _clicked(self, spot: QPoint) -> None:
        squares = self._page.squares
        index = squares.indexAt(spot)
        if index.isValid() and index.flags() != Qt.ItemFlag.NoItemFlags:
            squares.setCurrentIndex(index)
            self._open(spot)

    def _open(self, spot: QPoint) -> None:
        squares = self._page.squares
        day = self._page.month.days[squares.standing()]
        self._page.picks.choose(CALENDARIUM, day.title)
        menu = day_menu(squares, day, self._page.ask)
        if menu is not None:
            menu.popup(squares.viewport().mapToGlobal(spot))

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if isinstance(event, QKeyEvent) and event.type() == QEvent.Type.KeyPress:
            squares = self._page.squares
            if asks_for_menu(event):
                self._open(squares.visualRect(squares.currentIndex()).center())
                return True
            day = self._page.month.days[squares.standing()]
            if delete := delete_asked(event, deleted_by_key(day)):
                self._page.ask(delete)
                return True
        return super().eventFilter(watched, event)


def _square(day: DayView) -> Square:
    marks: dict[DayMarkKind, None] = {}
    for each in day.events:
        marks |= {mark: None for mark in (each.mark, each.also) if mark}
    names = tuple((each.name, each.mark == "holy_day") for each in day.events)
    said = [day.title, *(["today"] if day.is_today else []), *(n for n, _ in names)]
    return Square(
        number=day.number,
        label=", ".join(said),
        marks=tuple(mark for mark in marks if mark != "event"),
        names=names,
        today=day.is_today,
        sunday=day.is_sunday,
    )
