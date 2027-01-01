"""The figures of a sheet's Health: the wound track, with a box for each level
of wound, and the Fatigue ladder, with a chip for each level of Fatigue. Each
is drawn from the section the port hands over, and a click asks the act its
entry has, if any."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..port import Entry, SectionView
from .acts import Ask
from .places import at
from .plain_text import plain_label, set_plain_tooltip
from .style.pieces import mix, serif, text
from .style.tokens import LABEL, XS, M
from .themes import Palette


class WoundBox(QAbstractButton):
    """One level's box: filled in its colour with such a wound, and with how
    many when there is more than one."""

    FRAME = QRectF(6, 6, 22, 22)

    def __init__(self, count: int, colour: QColor, p: Palette) -> None:
        super().__init__()
        self.count, self.colour, self.p = count, colour, p
        self.setFixedSize(34, 30)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(self.colour, 1.5))
        painter.setBrush(self.colour if self.count else Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(self.FRAME, 4, 4)
        if self.count > 1:
            painter.setPen(QColor(self.p["background"]))
            painter.setFont(serif(LABEL, bold=True))
            painter.drawText(self.FRAME, Qt.AlignmentFlag.AlignCenter, str(self.count))
        painter.end()


def _asks(button: QAbstractButton, entry: Entry, section: str, ask: Ask) -> None:
    """Have `button` ask what may be done with `entry`."""
    (act,) = entry.acts
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.clicked.connect(lambda _checked=False: ask(act))
    set_plain_tooltip(button, act.in_full)
    button.setAccessibleName(act.in_full)
    at(button, section, entry.key)


def wound_track(listed: SectionView, p: Palette, ask: Ask) -> QWidget:
    """The Damage Table as a row of boxes, the worst at the right, each over its
    level's name and what it takes to cause it."""
    track = QWidget()
    row = QHBoxLayout(track)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(M)
    last = max(len(listed.entries) - 1, 1)
    for place, entry in enumerate(listed.entries):
        name, figures = entry.cells
        count = entry.score or 0
        box = WoundBox(count, mix(p["text-warning"], p["text-error"], place / last), p)
        if entry.acts:
            _asks(box, entry, listed.key, ask)
        else:
            box.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            box.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            box.setAccessibleName(f"{name}: {count}")
        cell = QVBoxLayout()
        cell.setSpacing(XS)
        cell.addWidget(box, 0, Qt.AlignmentFlag.AlignHCenter)
        for label in (
            text(name, p["foreground"], serif(LABEL, caps=True)),
            text(figures, p["label"]),
        ):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cell.addWidget(label)
        row.addLayout(cell)
    row.addStretch(1)
    return track


def fatigue_ladder(listed: SectionView, ask: Ask, *beside: QWidget) -> QWidget:
    """The Fatigue levels left to right, the one they are at lit, then `beside`."""
    ladder = QWidget()
    row = QHBoxLayout(ladder)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(XS)
    for entry in listed.entries:
        (words,) = entry.cells
        if entry.acts:
            chip: QWidget = (button := QPushButton(words))
            _asks(button, entry, listed.key, ask)
        else:
            chip = plain_label(words)
        chip.setProperty("step", "lit" if entry.score else "other")
        row.addWidget(chip)
    for each in beside:
        row.addSpacing(XS)
        row.addWidget(each)
    row.addStretch(1)
    return ladder
