"""Pictures of the app's window as it is on show."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

import shiboken6
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QAbstractScrollArea, QDialog, QWidget

from .outline import Outline


def picture(window: QWidget, dialogs: Iterable[QDialog]) -> QPixmap:
    """`window` with its `dialogs` over it, where they are on the desktop, and
    without the tweaker's outlines."""
    # Of two opened from one window, the one that waits for an answer is in front.
    ordered = sorted(dialogs, key=lambda each: (_depth(each), each.isModal()))
    tops = [window, *ordered]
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


type Place = tuple[int, int]


def scrolled(tops: Iterable[QWidget]) -> list[tuple[QAbstractScrollArea, Place]]:
    """How far along and down each thing on show that scrolls is."""
    return [
        (area, (area.horizontalScrollBar().value(), area.verticalScrollBar().value()))
        for top in tops
        for area in top.findChildren(QAbstractScrollArea)
        if area.isVisible()
    ]


def scroll_back(places: Iterable[tuple[QAbstractScrollArea, Place]]) -> None:
    """Put each where it was, unless a redraw has taken it away."""
    for area, (along, down) in places:
        if shiboken6.isValid(area):
            area.horizontalScrollBar().setValue(along)
            area.verticalScrollBar().setValue(down)
