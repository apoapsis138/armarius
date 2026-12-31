"""Pictures of the app's window as it is on show."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QAbstractScrollArea, QDialog, QWidget

from .outline import Outline


def picture(window: QWidget, dialogs: Iterable[QDialog]) -> QPixmap:
    """`window` with its `dialogs` over it, where they are on the desktop, and
    without the tweaker's outlines."""
    tops = [window, *sorted(dialogs, key=_depth)]
    outlines = [
        outline
        for top in tops
        for outline in top.findChildren(Outline)
        if outline.isVisible()
    ]
    for outline in outlines:
        outline.hide()
    try:
        return _laid_over([(top, top.grab()) for top in tops], window)
    finally:
        for outline in outlines:
            outline.show()


def _depth(dialog: QDialog) -> int:
    """How many windows `dialog` was opened from, one from another."""
    parent, depth = dialog.parentWidget(), 0
    while parent is not None:
        parent, depth = parent.window().parentWidget(), depth + 1
    return depth


def _laid_over(taken: Sequence[tuple[QWidget, QPixmap]], window: QWidget) -> QPixmap:
    if len(taken) == 1:
        return taken[0][1]
    frames = [
        QRect(window.mapFromGlobal(top.mapToGlobal(QPoint(0, 0))), top.size())
        for top, _ in taken
    ]
    whole = QRect()
    for frame in frames:
        whole = whole.united(frame)
    ratio = window.devicePixelRatioF()
    canvas = QPixmap(whole.size() * ratio)
    canvas.setDevicePixelRatio(ratio)
    canvas.fill(Qt.GlobalColor.transparent)
    painter = QPainter(canvas)
    for frame, (_, drawn) in zip(frames, taken, strict=True):
        painter.drawPixmap(frame.topLeft() - whole.topLeft(), drawn)
    painter.end()
    return canvas


def scrolled(tops: Iterable[QWidget]) -> list[tuple[int, int]]:
    """How far along and down each thing that scrolls in `tops` is."""
    return [
        (area.horizontalScrollBar().value(), area.verticalScrollBar().value())
        for area in _areas(tops)
    ]


def scroll_back(tops: Iterable[QWidget], places: Sequence[tuple[int, int]]) -> None:
    """Put each where `scrolled` found it, where the same ones are on show."""
    areas = _areas(tops)
    if len(areas) != len(places):
        return
    for area, (along, down) in zip(areas, places, strict=True):
        area.horizontalScrollBar().setValue(along)
        area.verticalScrollBar().setValue(down)


def _areas(tops: Iterable[QWidget]) -> list[QAbstractScrollArea]:
    return [
        area
        for top in tops
        for area in top.findChildren(QAbstractScrollArea)
        if area.isVisible()
    ]
