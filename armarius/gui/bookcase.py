"""A bookcase: volumes bound in leather, standing side by side on wooden
shelves, each with a short label up its spine.

Pattern: Composite. The case lays its volumes out and moves the keyboard among
them, and each volume paints and presses itself.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from functools import partial

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QEnterEvent,
    QFocusEvent,
    QKeyEvent,
    QLinearGradient,
    QPainter,
    QPaintEvent,
    QPen,
    QResizeEvent,
)
from PySide6.QtWidgets import QAbstractButton, QWidget

from .cards import card_key
from .places import at
from .style.paper import shade
from .style.pieces import mix, serif
from .style.tokens import VALUE
from .themes import Palette

#: The leathers a volume can be bound in, as palette keys, in the order they
#: stand on the shelf.
LEATHERS = (
    "season-work",
    "season-adventure",
    "season-lab",
    "season-study",
    "season-writing",
)
#: How far along the shelf each of these keys moves the keyboard.
_STEPS = {
    Qt.Key.Key_Left: -1,
    Qt.Key.Key_Up: -1,
    Qt.Key.Key_Right: 1,
    Qt.Key.Key_Down: 1,
}


class Volume(QAbstractButton):
    """A book with raised bands and its label tooled in gilt near the foot of
    its spine. It is outlined in gilt under the pointer, with the keyboard on it
    and while it is open."""

    WIDE, TALL = 48, 176

    def __init__(self, label: str, leather: str, p: Palette) -> None:
        super().__init__()
        self.label, self.p = label, p
        self.is_open = False
        self._hovered = False
        bound = mix(mix(p[leather], p["leather"], 0.5).name(), p["binding-ink"], 0.12)
        self.leather = bound
        self.setFixedSize(self.WIDE + 2, self.TALL + 2)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.set_open(False)

    def set_open(self, is_open: bool) -> None:
        self.is_open = is_open
        self.setAccessibleName(f"{self.label}, open" if is_open else self.label)
        self.update()

    def enterEvent(self, event: QEnterEvent) -> None:
        self._hovered = True
        self.update()

    def leaveEvent(self, event: QEvent) -> None:
        self._hovered = False
        self.update()

    def focusInEvent(self, event: QFocusEvent) -> None:
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event: QFocusEvent) -> None:
        super().focusOutEvent(event)
        self.update()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if card_key(self, event, self.click):
            return
        # The case moves the keyboard along the shelf.
        event.ignore()

    def paintEvent(self, event: QPaintEvent) -> None:
        p, body = self.p, QRectF(1, 1, self.WIDE, self.TALL)
        hide, dark, light = self.leather.name(), p["binding-ink"], p["binding-light"]
        gilt = QColor(p["gilt"])
        lit = self._hovered or self.is_open or self.hasFocus()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.leather)
        painter.drawRoundedRect(body, 2, 2)
        # Raised bands: a dark groove with a lighter ridge under it.
        for y in (body.top() + 12, body.bottom() - 30):
            for colour, wide, down in (
                (mix(hide, dark, 0.4), 2, 0),
                (mix(hide, light, 0.12), 1, 2),
            ):
                painter.setPen(QPen(colour, wide))
                left, right = body.left() + 1, body.right() - 1
                painter.drawLine(QPointF(left, y + down), QPointF(right, y + down))
        # Gilt fillets at the head and the foot.
        painter.setPen(QPen(gilt, 0.8))
        for y in (body.top() + 6, body.bottom() - 6):
            painter.drawLine(QPointF(body.left() + 3, y), QPointF(body.right() - 3, y))
        painter.save()
        painter.translate(body.left(), body.bottom() - 38)
        painter.rotate(-90)
        painter.setFont(serif(VALUE))
        painter.drawText(
            QRectF(0, 0, body.height() - 60, body.width()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self.label,
        )
        painter.restore()
        self._paint_wear(painter, body)
        painter.setPen(QPen(gilt if lit else mix(hide, dark, 0.45), 1.5 if lit else 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(body, 2, 2)
        painter.end()

    def _paint_wear(self, painter: QPainter, body: QRectF) -> None:
        """The rounded back, lit down its left and falling into shade on its
        right, and the leather's scuffs, the same each time it is drawn."""
        dark, light = self.p["binding-ink"], self.p["binding-light"]
        back = QLinearGradient(body.topLeft(), body.topRight())
        for along, colour in (
            (0, shade(dark, 70)),
            (0.18, shade(light, 26)),
            (0.45, shade(light, 0)),
            (0.8, shade(dark, 30)),
            (1, shade(dark, 95)),
        ):
            back.setColorAt(along, colour)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(back)
        painter.drawRoundedRect(body, 2, 2)
        chance = random.Random(self.label)
        for _ in range(int(body.width() * body.height() / 18)):
            is_dark = chance.random() < 0.6
            strength = chance.randint(8, 26) if is_dark else chance.randint(4, 12)
            painter.setPen(shade(dark if is_dark else light, strength))
            painter.drawPoint(
                QPointF(
                    chance.uniform(body.left() + 1, body.right() - 1),
                    chance.uniform(body.top() + 1, body.bottom() - 1),
                )
            )


class Bookcase(QWidget):
    """As many volumes to a shelf as the page is wide: narrowing the window
    moves some down a shelf."""

    MARGIN, GAP, PLANK, BETWEEN = 12, 2, 9, 18

    def __init__(
        self, labels: Mapping[str, str], p: Palette, choose: Callable[[str], None]
    ) -> None:
        """`labels` has what each volume's spine says, by its key. A click,
        Enter or Space on one calls `choose` with that key."""
        super().__init__()
        self.p = p
        self.volumes: dict[str, Volume] = {}
        for place, (key, label) in enumerate(labels.items()):
            volume = Volume(label, LEATHERS[place % len(LEATHERS)], p)
            volume.setParent(self)
            volume.clicked.connect(partial(self._chosen, choose, key))
            self.volumes[key] = at(volume, "volume", key)
        #: Where each shelf's top and floor are.
        self._shelves: list[tuple[float, float]] = []
        self._arrange(self.width())

    def _chosen(
        self, choose: Callable[[str], None], key: str, _checked: bool = False
    ) -> None:
        choose(key)

    def set_open(self, key: str) -> None:
        """Mark that volume open, and no other."""
        for each, volume in self.volumes.items():
            volume.set_open(each == key)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """The arrows, Home and End move the keyboard along the shelves."""
        volumes = list(self.volumes.values())
        on = [place for place, each in enumerate(volumes) if each.hasFocus()]
        key = Qt.Key(event.key())
        if volumes and key in (Qt.Key.Key_Home, Qt.Key.Key_End):
            to = 0 if key == Qt.Key.Key_Home else len(volumes) - 1
        elif on and key in _STEPS:
            to = max(0, min(on[0] + _STEPS[key], len(volumes) - 1))
        else:
            super().keyPressEvent(event)
            return
        volumes[to].setFocus(Qt.FocusReason.OtherFocusReason)

    def _arrange(self, width: int) -> None:
        step = Volume.WIDE + 2 + self.GAP
        across = max(1, (max(width, 200) - 2 * self.MARGIN + self.GAP) // step)
        volumes = list(self.volumes.values())
        self._shelves, top = [], 0
        for start in range(0, len(volumes), across):
            for place, volume in enumerate(volumes[start : start + across]):
                volume.move(self.MARGIN + place * step, top + 10)
            floor = top + 10 + Volume.TALL + 2
            self._shelves.append((top, floor))
            top = floor + self.PLANK + self.BETWEEN
        self.setFixedHeight(max(top - self.BETWEEN, 0))

    def resizeEvent(self, event: QResizeEvent) -> None:
        self._arrange(event.size().width())

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        for top, floor in self._shelves:
            self._paint_wall(painter, top, floor)
            self._paint_plank(painter, floor)
        painter.end()

    def _paint_wall(self, painter: QPainter, top: float, floor: float) -> None:
        """The back of a shelf, in shadow under the one above and behind each
        volume."""
        width, tall = self.width(), floor - top
        wall, dark = self.p["shelf-back"], self.p["binding-ink"]
        fall = QLinearGradient(QPointF(0, top), QPointF(0, floor))
        fall.setColorAt(0, mix(wall, dark, 0.45))
        fall.setColorAt(0.35, QColor(wall))
        fall.setColorAt(1, mix(wall, dark, 0.15))
        painter.fillRect(QRectF(0, top, width, tall), fall)
        for outside, inside in ((0, 10), (width, width - 10)):
            side = QLinearGradient(QPointF(outside, 0), QPointF(inside, 0))
            side.setColorAt(0, shade(dark, 110))
            side.setColorAt(1, shade(dark, 0))
            painter.fillRect(QRectF(min(outside, inside), top, 10, tall), side)
        for volume in self.volumes.values():
            cover = volume.geometry()
            if top <= cover.top() < floor:
                edge = cover.right()
                cast = QLinearGradient(QPointF(edge, 0), QPointF(edge + 7, 0))
                cast.setColorAt(0, shade(dark, 90))
                cast.setColorAt(1, shade(dark, 0))
                behind = QRectF(edge, cover.top() + 4, 7, cover.height() - 4)
                painter.fillRect(behind, cast)

    def _paint_plank(self, painter: QPainter, floor: float) -> None:
        """The plank, lit along its edge, and its shadow falling below."""
        wood, dark = self.p["shelf-plank"], self.p["binding-ink"]
        plank = QRectF(0, floor, self.width(), self.PLANK)
        lit = QLinearGradient(plank.topLeft(), plank.bottomLeft())
        lit.setColorAt(0, mix(wood, self.p["binding-light"], 0.25))
        lit.setColorAt(0.25, QColor(wood))
        lit.setColorAt(1, mix(wood, dark, 0.35))
        painter.fillRect(plank, lit)
        under = QLinearGradient(plank.bottomLeft(), QPointF(0, plank.bottom() + 8))
        under.setColorAt(0, shade(dark, 70))
        under.setColorAt(1, shade(dark, 0))
        painter.fillRect(QRectF(0, plank.bottom(), self.width(), 8), under)
