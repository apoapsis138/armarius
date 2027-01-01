"""A calendar of someone's seasons: a row to a year, newest first, each season a
pill in the colour of its kind, filled once it is over and a dashed outline
while it is planned; and the key to the kinds.

Each kind has an icon too, so that none is told by its colour alone.
"""

from __future__ import annotations

from collections.abc import Mapping
from functools import partial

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
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QGridLayout,
    QHeaderView,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
    QWidget,
)

from .. import artwork
from ..port import SEASON_KINDS, Entry, PageView, SeasonKind, SectionView
from ..records import SEASONS
from . import medallions, pictures
from .picks import Picks
from .places import at
from .plain_text import plain_label
from .style.pieces import data_font, serif, text
from .style.tokens import DATA, HINT, LABEL, VALUE, XS, M, S
from .themes import Palette
from .widgets.ledgers import KEY, mark_key, on_choosing

#: The palette's colour for each kind of season.
_COLOURS: Mapping[SeasonKind, str] = {
    "laboratory": "season-lab",
    "study": "season-study",
    "writing": "season-writing",
    "work": "season-work",
    "adventure": "season-adventure",
    "recovery": "season-rest",
    "other": "season-other",
}
#: The item-data role holding the entry a cell shows.
_ENTRY = Qt.ItemDataRole.UserRole + 1
_HEAD_HEIGHT, _YEAR_HEIGHT, _YEAR_WIDTH = 52, 40, 60
_ICON, _SWATCH, _MEDALLION = 14, 20, 16
#: How many of the key's kinds are on a line.
_ACROSS = 4


def season_calendar(
    listed: SectionView, view: PageView, p: Palette, picks: Picks
) -> QTableView:
    """The seasons `listed` marks, each chosen by its cell."""
    marked = [(entry, entry.season) for entry in listed.entries if entry.season]
    years = sorted({view.year, *(mark.year for _, mark in marked)}, reverse=True)
    model = QStandardItemModel(len(years), len(SEASONS))
    model.setHorizontalHeaderLabels(SEASONS)
    model.setVerticalHeaderLabels([str(year) for year in years])
    for row in range(len(years)):
        for column in range(len(SEASONS)):
            blank = QStandardItem()
            blank.setFlags(Qt.ItemFlag.NoItemFlags)
            model.setItem(row, column, blank)
    row_of = {year: row for row, year in enumerate(years)}
    for entry, mark in marked:
        cell = QStandardItem(" · ".join(filter(None, entry.cells[1:])))
        cell.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        cell.setData(entry.key, KEY)
        cell.setData(entry, _ENTRY)
        state = "Planned" if mark.planned else "Done"
        said = f"{entry.key}: {cell.text()}. {state}"
        cell.setData(said, Qt.ItemDataRole.AccessibleTextRole)
        model.setItem(row_of[mark.year], SEASONS.index(mark.season), cell)
    table = QTableView()
    table.setProperty("calendar", True)
    table.setHorizontalHeader(_SeasonHeader(view, p))
    table.setModel(model)
    table.setItemDelegate(_Pills(p, table))
    table.setShowGrid(False)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    down = table.verticalHeader()
    down.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
    down.setDefaultSectionSize(_YEAR_HEIGHT)
    down.setFixedWidth(_YEAR_WIDTH)
    down.setFont(serif(VALUE))
    down.setHighlightSections(False)
    table.setFixedHeight(_HEAD_HEIGHT + _YEAR_HEIGHT * len(years) + 2)
    table.setAccessibleName(listed.title)
    on_choosing(table, picks.chooser(listed.key))
    picks.listed(listed.key, partial(mark_key, table))
    return at(table, listed.key)


def season_key(p: Palette) -> QWidget:
    """What each kind of season, and one that is planned, looks like."""
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(S)
    grid.setVerticalSpacing(XS)
    kinds: list[tuple[SeasonKind | None, str]] = [*SEASON_KINDS.items()]
    for place, (kind, name) in enumerate([*kinds, (None, "Planned")]):
        row, column = divmod(place, _ACROSS)
        swatch = plain_label()
        swatch.setPixmap(_swatch(kind, p))
        named = text(name, p["label"], serif(HINT))
        named.setContentsMargins(0, 0, M, 0)
        grid.addWidget(swatch, row, 2 * column)
        grid.addWidget(named, row, 2 * column + 1)
    grid.setColumnStretch(2 * _ACROSS, 1)
    return box


def _swatch(kind: SeasonKind | None, p: Palette) -> QPixmap:
    """A square in the colour of `kind`, or the dashed outline of a planned one."""
    key = QPixmap(2 * _SWATCH, 2 * _SWATCH)
    key.setDevicePixelRatio(2.0)
    key.fill(Qt.GlobalColor.transparent)
    painter = QPainter(key)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    box = QRectF(1, 1, _SWATCH - 2, _SWATCH - 2)
    _shape(painter, box, QColor(p[_COLOURS[kind] if kind else "label"]), not kind)
    if kind:
        _icon(painter, box.center(), kind, p[f"on-{_COLOURS[kind]}"])
    painter.end()
    return key


def _shape(painter: QPainter, box: QRectF, colour: QColor, planned: bool) -> None:
    line = Qt.PenStyle.DashLine if planned else Qt.PenStyle.SolidLine
    painter.setPen(QPen(colour, 2, line))
    painter.setBrush(Qt.BrushStyle.NoBrush if planned else colour)
    painter.drawRoundedRect(box, 5, 5)


def _icon(painter: QPainter, centre: QPointF, kind: SeasonKind, ink: str) -> None:
    drawn = pictures.pixmap(artwork.icon(kind), ink, _ICON, 2.0)
    painter.drawPixmap(centre - QPointF(_ICON / 2, _ICON / 2), drawn)


class _Pills(QStyledItemDelegate):
    """Draws the season in a cell, with a ring round the one chosen."""

    def __init__(self, p: Palette, view: QTableView) -> None:
        super().__init__(view)
        self.p = p

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        entry = index.data(_ENTRY)
        if not isinstance(entry, Entry) or entry.season is None:
            return
        p, mark = self.p, entry.season
        cell, colour = QRectF(option.rect), _COLOURS[mark.kind]
        pill = cell.adjusted(5, 7, -5, -7)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        _shape(painter, pill, QColor(p[colour]), mark.planned)
        ink = p["foreground" if mark.planned else f"on-{colour}"]
        left = QPointF(pill.left() + S + _ICON / 2, pill.center().y())
        _icon(painter, left, mark.kind, ink)
        painter.setPen(QColor(ink))
        painter.setFont(data_font(DATA))
        words = pill.adjusted(S + _ICON + XS, 0, -XS, 0)
        said = painter.fontMetrics().elidedText(
            str(index.data()), Qt.TextElideMode.ElideRight, int(words.width())
        )
        painter.drawText(words, Qt.AlignmentFlag.AlignCenter, said)
        if option.state & QStyle.StateFlag.State_Selected:
            painter.setPen(QPen(QColor(p["heading"]), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(cell.adjusted(2, 3, -2, -3), 7, 7)
        painter.restore()


class _SeasonHeader(QHeaderView):
    """The seasons' names, each after its medallion, the present one glowing."""

    def __init__(self, view: PageView, p: Palette) -> None:
        super().__init__(Qt.Orientation.Horizontal)
        self.view, self.p = view, p

    def sizeHint(self) -> QSize:
        return QSize(super().sizeHint().width(), _HEAD_HEIGHT)

    def paintSection(self, painter: QPainter, rect: QRect, logicalIndex: int) -> None:
        p, view, season = self.p, self.view, SEASONS[logicalIndex]
        now = season == view.season
        painter.save()
        painter.setPen(QColor(p["rule-strong"]))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        painter.setFont(serif(LABEL, caps=True, bold=now))
        wide = painter.fontMetrics().horizontalAdvance(season)
        left = rect.center().x() - (2 * _MEDALLION + M + wide) / 2
        centre = QPointF(left + _MEDALLION, rect.center().y())
        medallions.paint(
            painter,
            view.medallions,
            centre,
            _MEDALLION,
            season,
            view.year,
            p,
            now=now,
        )
        painter.setPen(QColor(p["heading" if now else "label"]))
        words = QRectF(centre.x() + _MEDALLION + M, rect.top(), wide + S, rect.height())
        painter.drawText(words, Qt.AlignmentFlag.AlignVCenter, season)
        painter.restore()
