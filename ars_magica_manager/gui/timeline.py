"""The season timeline: people down, seasons across, each season a pill in
its kind's colour (laboratory, study, writing...), a planned one hollow;
and one character's seasons as a calendar, a row per year.

What each season was comes from the core (saga_overview); this draws it.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import NamedTuple

from PySide6.QtCore import (
    QModelIndex,
    QPersistentModelIndex,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
)
from PySide6.QtGui import (
    QColor,
    QPainter,
    QPen,
    QPixmap,
    QShowEvent,
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from .. import artwork
from .. import saga_overview as ov
from ..markup import markdown_text
from ..models import SEASONS, Saga
from ..models.common import Season
from . import pictures
from .medallions import paint_season
from .style.pieces import data_font, own_sheet
from .style.tokens import DATA, HINT, LABEL, VALUE, XS, M, S
from .themes import Palette
from .widgets import serif, text

#: The item-data role holding a cell's ov.Season.
SEASON = Qt.ItemDataRole.UserRole + 2


class KindLook(NamedTuple):
    """How a kind of season is drawn: its palette colour, and the artwork
    concept whose icon tells it apart without that colour."""

    colour: str
    concept: str

    @property
    def ink(self) -> str:
        """The palette ink for words and the icon on this colour."""
        return f"on-{self.colour}"


KIND_LOOKS = {
    ov.LAB: KindLook("season-lab", "laboratory"),
    ov.STUDY: KindLook("season-study", "library"),
    ov.WRITING: KindLook("season-writing", "story"),
    ov.WORK: KindLook("season-work", "silver"),
    ov.ADVENTURE: KindLook("season-adventure", "combat"),
    ov.REST: KindLook("season-rest", "twilight"),
    ov.OTHER: KindLook("season-other", "more"),
}
CELL_WIDTH, CELL_HEIGHT = 104, 40
MARK_SIDE = 14
MARK_INSET = XS + MARK_SIDE + XS
SHORT: dict[Season, str] = {
    "Spring": "Sp",
    "Summer": "Su",
    "Autumn": "Au",
    "Winter": "Wi",
}

Choose = Callable[[str, str, ov.Season | None], None]


def paint_mark(painter: QPainter, centre: QPointF, kind: str, ink: str) -> None:
    """Draw `kind`'s icon in `ink`, centred on `centre`."""
    icon = artwork.icon(KIND_LOOKS[kind].concept)
    painter.drawPixmap(
        QPointF(centre.x() - MARK_SIDE / 2, centre.y() - MARK_SIDE / 2),
        pictures.pixmap(icon, ink, MARK_SIDE, 2.0),
    )


class SeasonDelegate(QStyledItemDelegate):
    """Draws a cell's season as a rounded pill in its kind's colour:
    filled once done, hollow while only planned; the saga's current season
    is shaded, and a rule marks where each year begins."""

    def __init__(self, p: Palette, current: int, *, year_starts: Sequence[int]) -> None:
        super().__init__()
        self.p, self.current, self.year_starts = p, current, set(year_starts)

    def sizeHint(
        self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex
    ) -> QSize:
        return QSize(CELL_WIDTH, CELL_HEIGHT)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        p = self.p
        cell = QRectF(option.rect)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if index.column() == self.current:
            painter.fillRect(cell, QColor(p["selection"]))
        if index.column() in self.year_starts:
            painter.setPen(QPen(QColor(p["rule-strong"]), 1))
            painter.drawLine(cell.topLeft(), cell.bottomLeft())
        season = index.data(SEASON)
        if season is not None:
            look = KIND_LOOKS[season.kind]
            colour = QColor(p[look.colour])
            pill = cell.adjusted(4, 7, -4, -7)
            if season.planned:
                pen = QPen(colour, 2, Qt.PenStyle.DashLine)
                painter.setPen(pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
            else:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(colour)
            painter.drawRoundedRect(pill, 6, 6)
            # The icon and words on a fill take the fill's own ink; a
            # planned season's, on the bare page, the page's ink.
            ink = p["foreground"] if season.planned else p[look.ink]
            paint_mark(
                painter,
                QPointF(pill.left() + XS + MARK_SIDE / 2, pill.center().y()),
                season.kind,
                ink,
            )
            painter.setPen(QColor(ink))
            painter.setFont(data_font(DATA))
            words = pill.adjusted(MARK_INSET, 0, -3, 0)
            painter.drawText(
                words,
                Qt.AlignmentFlag.AlignCenter,
                painter.fontMetrics().elidedText(
                    f"{season.label} · {season.result}"
                    if season.result
                    else season.label,
                    Qt.TextElideMode.ElideRight,
                    round(words.width()),
                ),
            )
        if option.state & QStyle.StateFlag.State_Selected:
            painter.setPen(QPen(QColor(p["heading"]), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(cell.adjusted(2, 4, -2, -4), 7, 7)
        painter.restore()


LEGEND_KEY_SIDE = 20


def _legend_key(p: Palette, kind: str) -> QPixmap:
    look = KIND_LOOKS[kind]
    key = QPixmap(2 * LEGEND_KEY_SIDE, 2 * LEGEND_KEY_SIDE)
    key.setDevicePixelRatio(2.0)
    key.fill(Qt.GlobalColor.transparent)
    painter = QPainter(key)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(p[look.colour]))
    painter.drawRoundedRect(QRectF(0, 0, LEGEND_KEY_SIDE, LEGEND_KEY_SIDE), 4, 4)
    paint_mark(
        painter,
        QPointF(LEGEND_KEY_SIDE / 2, LEGEND_KEY_SIDE / 2),
        kind,
        p[look.ink],
    )
    painter.end()
    return key


def legend(p: Palette) -> QWidget:
    """A key to the kinds, each its colour and icon, and how a planned
    season looks, four to a line so it fits a narrow chapter."""
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(M)
    grid.setVerticalSpacing(XS)
    for index, words in enumerate((*ov.KINDS, "Planned")):
        entry = QWidget()
        row = QHBoxLayout(entry)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(S)
        swatch = QLabel()
        swatch.setFixedSize(LEGEND_KEY_SIDE, LEGEND_KEY_SIDE)
        if words in KIND_LOOKS:
            swatch.setPixmap(_legend_key(p, words))
        else:
            swatch.setStyleSheet(
                own_sheet(
                    f"border:2px dashed {p['label']}; border-radius:4px;"
                    " background:transparent"
                )
            )
        row.addWidget(swatch)
        row.addWidget(text(words, p["label"]))
        row.addStretch(1)
        grid.addWidget(entry, index // 4, index % 4)
    grid.setColumnStretch(4, 1)
    return box


class SeasonTimeline(QTableView):
    """People down, seasons across; choosing a season calls `on_choose`
    with the person's name, the season ("Spring 1220") and what they did,
    if anything."""

    def __init__(self, timeline: ov.Timeline, p: Palette, on_choose: Choose) -> None:
        super().__init__()
        self.timeline, self.on_choose = timeline, on_choose
        model = QStandardItemModel(len(timeline.rows), len(timeline.columns))
        for column, (season, year) in enumerate(timeline.columns):
            words = f"{SHORT[season]}\n{year}" if season == "Spring" else SHORT[season]
            head = QStandardItem(words)
            head.setToolTip(f"{season} {year}")
            model.setHorizontalHeaderItem(column, head)
        for row, (_id, name, seasons) in enumerate(timeline.rows):
            model.setVerticalHeaderItem(row, QStandardItem(name))
            for column in range(len(timeline.columns)):
                cell = QStandardItem()
                cell.setEditable(False)
                season = seasons.get(column)
                if season is not None:
                    cell.setData(season, SEASON)
                    cell.setToolTip(f"{season.label}\n{season.detail}".strip())
                model.setItem(row, column, cell)
        self.setModel(model)
        starts = [
            i
            for i, (season, _year) in enumerate(timeline.columns)
            if season == "Spring"
        ]
        self.setItemDelegate(SeasonDelegate(p, timeline.current, year_starts=starts))
        self.setShowGrid(False)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        across = self.horizontalHeader()
        across.setDefaultSectionSize(CELL_WIDTH)
        across.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        across.setFont(serif(HINT))
        across.setMinimumHeight(44)
        down = self.verticalHeader()
        down.setDefaultSectionSize(CELL_HEIGHT)
        down.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        down.setFont(serif(VALUE))
        down.setMinimumWidth(150)
        self.setStyleSheet(
            f"QTableView {{ background:{p['surface']};"
            f" border:1px solid {p['rule-strong']}; }}"
            f" QHeaderView::section {{ background:{p['surface']}; color:{p['label']};"
            f" border:none; border-bottom:1px solid {p['rule-strong']};"
            " padding:2px 8px; }"
        )
        self.setFixedHeight(
            CELL_HEIGHT * max(len(timeline.rows), 1) + 44 + 2 * self.frameWidth() + 16
        )
        self.selectionModel().currentChanged.connect(self._chosen)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        # Open on now: the current season toward the right, the past to
        # its left.
        index = self.model().index(
            0, min(self.timeline.current + 3, self.model().columnCount() - 1)
        )
        self.scrollTo(index, QAbstractItemView.ScrollHint.PositionAtCenter)
        bar = self.horizontalScrollBar()
        bar.setValue(
            max(0, (self.timeline.current + 4) * CELL_WIDTH - self.viewport().width())
        )

    def _chosen(self, current: QModelIndex, _previous: QModelIndex) -> None:
        if not current.isValid():
            return
        _id, name, seasons = self.timeline.rows[current.row()]
        season, year = self.timeline.columns[current.column()]
        self.on_choose(name, f"{season} {year}", seasons.get(current.column()))


def season_text(season: ov.Season | None) -> str:
    """A chosen season's details for the inspector (app markup)."""
    if season is None:
        return "[dim]Nothing recorded or planned.[/]"
    state = "Planned" if season.planned else "Done"
    lines = [f"[b]{season.label}[/]", f"[$label]{season.kind}  ·  {state}[/]"]
    if season.result:
        lines.append(f"Expected: {season.result}")
    if season.detail:
        lines += ["", markdown_text(season.detail)]
    return "\n".join(lines)


class Calendar(QWidget):
    """One character's seasons, a row per year (newest first) with its four
    seasons; choosing one calls `on_choose`."""

    def __init__(
        self,
        rows: Sequence[tuple[int, Sequence[ov.Season | None]]],
        p: Palette,
        on_choose: Choose,
        *,
        who: str,
        saga: Saga,
    ) -> None:
        super().__init__()
        current = (saga.current_season, saga.current_year)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        model = QStandardItemModel(len(rows), len(SEASONS))
        model.setHorizontalHeaderLabels(list(SEASONS))
        for row, (year, seasons) in enumerate(rows):
            model.setVerticalHeaderItem(row, QStandardItem(str(year)))
            for i, season in enumerate(seasons):
                cell = QStandardItem()
                cell.setEditable(False)
                if season is not None:
                    cell.setData(season, SEASON)
                    cell.setToolTip(
                        "\n".join(
                            part
                            for part in (season.label, season.result, season.detail)
                            if part
                        )
                    )
                model.setItem(row, i, cell)
        view = QTableView()
        view.setHorizontalHeader(SeasonHeader(saga, p))
        view.setModel(model)
        years = [year for year, _ in rows]
        now = years.index(current[1]) if current[1] in years else -1
        view.setItemDelegate(_CalendarDelegate(p, now, SEASONS.index(current[0])))
        view.setShowGrid(False)
        view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        view.horizontalHeader().setFont(serif(LABEL, caps=True))
        down = view.verticalHeader()
        down.setDefaultSectionSize(CELL_HEIGHT)
        down.setFont(serif(VALUE, bold=True))
        view.setStyleSheet(
            f"QTableView {{ background:{p['surface']};"
            f" border:1px solid {p['rule-strong']}; }}"
            f" QHeaderView::section {{ background:{p['surface']}; color:{p['label']};"
            f" border:none; border-bottom:1px solid {p['rule-strong']};"
            " padding:4px 10px; }"
        )
        view.setFixedHeight(
            CELL_HEIGHT * len(rows) + view.horizontalHeader().sizeHint().height() + 4
        )
        view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        def chosen(current_index: QModelIndex, _previous: QModelIndex) -> None:
            if current_index.isValid():
                year = rows[current_index.row()][0]
                season = SEASONS[current_index.column()]
                on_choose(who, f"{season} {year}", current_index.data(SEASON))

        view.selectionModel().currentChanged.connect(chosen)
        self.view = view
        column.addWidget(view)


class SeasonHeader(QHeaderView):
    """A calendar's column heads: each season's name with its medallion
    (this year's, in the saga's set) before it, the present one glowing."""

    RADIUS = 16

    def __init__(self, saga: Saga, p: Palette) -> None:
        super().__init__(Qt.Orientation.Horizontal)
        self.saga, self.p = saga, p

    def sizeHint(self) -> QSize:
        return QSize(super().sizeHint().width(), 2 * self.RADIUS + 26)

    def paintSection(self, painter: QPainter, rect: QRect, logicalIndex: int) -> None:
        if not rect.isValid() or not 0 <= logicalIndex < len(SEASONS):
            return
        p, saga, r = self.p, self.saga, self.RADIUS
        season = SEASONS[logicalIndex]
        now = season == saga.current_season
        painter.save()
        painter.fillRect(rect, QColor(p["surface"]))
        painter.setPen(QColor(p["rule-strong"]))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        painter.setFont(serif(LABEL, caps=True, bold=now))
        words = painter.fontMetrics().horizontalAdvance(season)
        left = rect.center().x() - (2 * r + 10 + words) / 2
        paint_season(
            painter,
            saga,
            QPointF(left + r, rect.center().y()),
            r,
            season,
            saga.current_year,
            p,
            now=now,
        )
        painter.setPen(QColor(p["heading"] if now else p["label"]))
        painter.drawText(
            QRectF(left + 2 * r + 10, rect.top(), words + 4, rect.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            season,
        )
        painter.restore()


class _CalendarDelegate(SeasonDelegate):
    """The timeline's pills, with the current season marked by its row
    and column rather than a whole column."""

    def __init__(self, p: Palette, row: int, column: int) -> None:
        super().__init__(p, -1, year_starts=())
        self.now = (row, column)

    def sizeHint(
        self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex
    ) -> QSize:
        return QSize(120, CELL_HEIGHT)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        if (index.row(), index.column()) == self.now:
            painter.fillRect(option.rect, QColor(self.p["selection"]))
        super().paint(painter, option, index)
