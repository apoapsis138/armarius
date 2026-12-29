"""A pane on the right of the window that folds away to a thin gilt strip
and opens again: the Chronicle pane and every record's Inspector.

Open, the grip on the pane's left edge (`fold_button`) folds it. Folded,
it is a strip on the right edge, its name running up it (and, for the
Chronicle, a count of entries come since in a small seal at its head),
with no grip; a click on the strip opens it. Whether it is folded is
remembered on this computer, under the pane's own setting (app_settings.json),
never in the saga.

Pattern: Template Method. FoldingPane folds and opens, remembers which,
and lays out its strip, grip and body; a pane extends set_collapsed with
what else it does."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPaintEvent, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QHBoxLayout,
    QPushButton,
    QSizePolicy,
    QWidget,
)

from .. import settings
from . import motion
from .image_cache import cached_image
from .plain_text import set_plain_tooltip
from .style import gilding
from .style.fonts import number_font
from .style.paper import paper
from .style.pieces import heading as heading_font
from .style.pieces import heading_ink
from .style.sheet import styled
from .style.tokens import LABEL
from .themes import Palette

#: The folded strip's width, in pixels.
STRIP = 34
#: The left-edge grip's size, in pixels.
GRIP_WIDTH, GRIP_HEIGHT = 16, 68
#: How long the strip's pulse lasts, in milliseconds.
PULSE_MS = 900
#: Qt's "no greatest width", which PySide6 doesn't export.
QWIDGETSIZE_MAX = (1 << 24) - 1


def remembered(key: str) -> bool:
    """Whether the pane whose setting is `key` was last left folded here."""
    return settings.load_settings().get(key) is True


@cached_image
def _grip_pixmap(colour: str) -> QPixmap:
    ratio = 2.0
    width, height = GRIP_WIDTH, GRIP_HEIGHT - 8
    picture = QPixmap(round(width * ratio), round(height * ratio))
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(ratio, ratio)
    pen = QPen(QColor(colour), 1.8)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    centre = width / 2
    for offset in (-2.2, 2.2):
        painter.drawLine(
            QPointF(centre + offset, 2.0), QPointF(centre + offset, height - 2.0)
        )
    painter.end()
    picture.setDevicePixelRatio(ratio)
    return picture


def _grip_icon(colour: str) -> QIcon:
    """Two vertical rules in `colour`, drawn sharp at 2x scale for the
    Inspector's left-edge fold grip."""
    return QIcon(_grip_pixmap(colour))


class FoldStrip(QAbstractButton):
    """A folded pane: its name running up a thin gilt strip, and a count
    (the Chronicle's entries come since) in a small seal at its head."""

    def __init__(self, p: Palette, name: str) -> None:
        super().__init__()
        self.p = p
        self.name = name
        self.count = 0
        #: 0-1: how far through a pulse it is (0: none).
        self.glow = 0.0
        self.setObjectName(f"{name.lower()}-strip")
        self.setFixedWidth(STRIP)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        set_plain_tooltip(self, f"Open the {name}")
        self.setAccessibleName(name)

    def set_count(self, count: int) -> None:
        self.count = count
        self.setAccessibleName(f"{self.name}, {count} new" if count else self.name)
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        painter.drawTiledPixmap(rect.toRect(), paper(self.p))
        gilding.gilt_frame(painter, rect, self.p, gap=3)
        if self.glow:
            accent = QColor(self.p["accent"])
            accent.setAlpha(round(160 * (1 - abs(1 - 2 * self.glow))))
            painter.fillRect(rect.adjusted(3, 3, -3, -3), accent)
        top = 12.0
        if self.count:
            seal = QRectF(rect.center().x() - 11, top, 22, 22)
            painter.setBrush(QColor(self.p["primary"]))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(seal)
            painter.setPen(QColor(self.p["background"]))
            painter.setFont(number_font(9))
            painter.drawText(seal, Qt.AlignmentFlag.AlignCenter, str(self.count))
            top += 34
        painter.save()
        painter.translate(rect.center().x(), top)
        painter.rotate(90)
        painter.setPen(QColor(heading_ink(self.p)))
        painter.setFont(heading_font(LABEL, self.p, caps=True))
        painter.drawText(QPoint(0, 5), self.name)
        painter.restore()
        painter.end()


class FoldingPane(QWidget):
    """A pane that folds to a FoldStrip: `name` is what the strip and the
    left-edge grip say, `key` the setting that remembers it folded. The pane
    gives its open body (set_body); the grip sits on the body's left edge
    while open and hides when folded."""

    #: Told when the pane folds (True) or opens (False).
    folded = Signal(bool)

    def __init__(self, p: Palette, name: str, key: str) -> None:
        super().__init__()
        self.p = p
        self.key = key
        self.collapsed = False
        #: What the setting holds, once read (restore, set_collapsed).
        self._saved: bool | None = None
        #: How many times the strip has pulsed.
        self.pulses = 0
        self.body: QWidget | None = None
        self.outer = QHBoxLayout(self)
        self.outer.setContentsMargins(0, 0, 0, 0)
        self.outer.setSpacing(0)
        self.strip = FoldStrip(p, name)
        self.strip.clicked.connect(lambda: self.set_collapsed(False))
        self.outer.addWidget(self.strip)
        self.fold_button = QPushButton()
        styled(self.fold_button, p, "fold-grip")
        self.fold_button.setFlat(True)
        self.fold_button.setFixedSize(GRIP_WIDTH, GRIP_HEIGHT)
        self.fold_button.setIcon(_grip_icon(p["heading"]))
        self.fold_button.setIconSize(QSize(GRIP_WIDTH, GRIP_HEIGHT - 8))
        self.fold_button.setCursor(Qt.CursorShape.PointingHandCursor)
        set_plain_tooltip(self.fold_button, f"Fold the {name} to a strip")
        self.fold_button.setAccessibleName(f"Fold the {name}")
        self.fold_button.clicked.connect(lambda: self.set_collapsed(True))
        self.outer.addWidget(self.fold_button, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_body(self, body: QWidget) -> None:
        """The open pane, beside the left-edge grip."""
        self.body = body
        self.outer.addWidget(body, 1)
        self._draw_strip()

    def restore(self) -> None:
        """Fold or open as the pane was last left on this computer."""
        self._saved = remembered(self.key)
        self.set_collapsed(self._saved)

    def set_collapsed(self, collapsed: bool) -> None:
        """Fold to the strip, or open again; remembered here when settings can
        be written. Folded from the keyboard, you are left on the strip;
        opened, on the grip."""
        focused = QApplication.focusWidget()
        held = focused is not None and (focused is self or self.isAncestorOf(focused))
        changed = collapsed != self.collapsed
        self.collapsed = collapsed
        self._draw_strip()
        if held:
            (self.strip if collapsed else self.fold_button).setFocus()
        if changed:
            self.folded.emit(collapsed)
        if self._saved is None:
            self._saved = remembered(self.key)
        if collapsed != self._saved:
            try:
                settings.update_settings(**{self.key: collapsed})
            except OSError:
                return
            self._saved = collapsed

    def toggle(self) -> None:
        self.set_collapsed(not self.collapsed)

    def pulse(self) -> None:
        """Pulse the strip once, to say something came while folded
        (nothing with Reduce motion)."""
        if not motion.moving():
            return
        self.pulses += 1
        strip = self.strip

        def step(value: float) -> None:
            strip.glow = value
            strip.update()

        def done() -> None:
            strip.glow = 0.0
            strip.update()

        motion.tween(strip, step, PULSE_MS, name="pulse", done=done)

    def folded_width(self) -> int:
        """How wide the pane is folded: its strip and the margins beside it."""
        margins = self.outer.contentsMargins()
        return STRIP + margins.left() + margins.right()

    def _draw_strip(self) -> None:
        """Show the strip or the grip and body; folded, the pane is no wider
        than its strip, so a splitter it sits in gives the room to its
        neighbour."""
        if self.body is not None:
            self.body.setVisible(not self.collapsed)
        self.fold_button.setVisible(not self.collapsed)
        self.strip.setVisible(self.collapsed)
        self.setMaximumWidth(self.folded_width() if self.collapsed else QWIDGETSIZE_MAX)
