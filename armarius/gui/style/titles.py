"""Chapter headings, rubricated names, painted initials and elided lines."""

from __future__ import annotations

import html
import math
from math import ceil

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QFont,
    QFontMetricsF,
    QPainter,
    QPaintEvent,
    QResizeEvent,
)
from PySide6.QtWidgets import QBoxLayout, QHBoxLayout, QVBoxLayout, QWidget

from ...style import fonts
from ...style.palettes import Palette
from ..plain_text import PlainLabel, RichLabel, plain_label, set_plain_tooltip
from . import gilding, liveries
from .ornaments import FleuronRule
from .sheet import repolish
from .tokens import HEADING, PAGE_TITLE, VALUE, XS, Role, S
from .typography import heading, heading_ink, serif, set_ink, text


def chapter_title(
    words: str, p: Palette, *, rule: bool = True, emblem: QWidget | None = None
) -> QWidget:
    """A heading in small-caps serif over a rule that opens with a hedera
    leaf and fades out (the rule left to the caller when not `rule`), with
    `emblem` (a season's medallion) before the words."""
    box = QWidget()
    column = QVBoxLayout(box)
    column.setContentsMargins(0, S, 0, XS if rule else 0)
    column.setSpacing(0)
    # Beside buttons (no rule of its own), a long title wraps rather than
    # push them off the page.
    label = text(words, heading_ink(p), heading(HEADING, p, caps=True), wrap=not rule)
    label.setProperty("chapterHeading", words)
    if emblem is None:
        column.addWidget(label)
    else:
        line = QHBoxLayout()
        line.setSpacing(S)
        line.addWidget(emblem, 0, Qt.AlignmentFlag.AlignVCenter)
        line.addWidget(label, 1, Qt.AlignmentFlag.AlignVCenter)
        column.addLayout(line)
    if rule:
        column.addWidget(FleuronRule(p))
    return box


class GiltName(RichLabel):
    """A record's name in the book face, its first letter a rubricated
    initial in the display face with a gilt edge, as a chapter of a
    manuscript opens. Its text is
    the name as rich text, so it reads (and is read) as a plain label;
    only its painting is its own. Once `cut` is set (set_cut) it asks for
    no more than its initial and "…", and is cut short with "…" where room
    runs out, the whole name in its tooltip. One that is `even` has an
    initial of the rest's own face and size, all of it in the heading colour."""

    #: The room it leaves past the name, so the last letter isn't clipped.
    SLACK = 4

    def __init__(
        self, name: str, p: Palette, size: float, *, even: bool = False
    ) -> None:
        super().__init__()
        self.name, self.p, self.cut = name, p, False
        self.initial = serif(PAGE_TITLE) if even else QFont(fonts.DISPLAY)
        if even:
            self.setFont(self.initial)
            set_ink(self, p["heading"])
        else:
            self.setObjectName("sheetName")
        self._set_initial(size)

    def set_cut(self, cut: bool) -> None:
        self.cut = cut
        self.updateGeometry()
        self._fit()

    def shown(self) -> str:
        """The name as it is painted: whole, or cut short with "…"."""
        if not self.cut:
            return self.name
        room = self.contentsRect().width() - self.SLACK - self._initial_advance()
        return self.name[0] + QFontMetricsF(self.font()).elidedText(
            self.name[1:], Qt.TextElideMode.ElideRight, max(0.0, room)
        )

    def _fit(self) -> None:
        set_plain_tooltip(self, self.name if self.shown() != self.name else "")

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit()

    def _set_initial(self, size: float) -> None:
        first, rest = html.escape(self.name[0]), html.escape(self.name[1:])
        self.setText(
            f"<span style=\"font-family:'{self.initial.family()}';"
            f'font-size:{size}pt">{first}</span>{rest}'
        )
        self.initial.setPointSizeF(size)

    def set_role(self, role: Role) -> None:
        """Set the name at `role`'s size (the style sheet's PAGE_TITLE
        until told), its initial grown in the same proportion."""
        self.setProperty("compact", role != PAGE_TITLE)
        repolish(self)
        self._set_initial(role.size * INITIAL_SCALE)
        self.updateGeometry()
        self.update()
        self._fit()

    def _initial_advance(self) -> float:
        return gilding.initial_advance(self.name[0], self.initial, self.p)

    def _reach(self) -> tuple[float, float]:
        """How far the name reaches above its line and below it: the rest
        of the name's ascent and descent, or the initial's own box
        (Look.initial_box) where it reaches further."""
        small = QFontMetricsF(self.font())
        box = liveries.look(self.p).initial_box(self.name[0], self.initial)
        return max(-box.top(), small.ascent()), max(box.bottom(), small.descent())

    def _size(self, rest: str) -> QSize:
        """Its size showing its initial and then `rest`."""
        small = QFontMetricsF(self.font())
        width = self._initial_advance() + small.horizontalAdvance(rest)
        height = sum(self._reach())
        margins = self.contentsMargins()
        return QSize(
            ceil(width) + self.SLACK + margins.left() + margins.right(),
            ceil(height) + margins.top() + margins.bottom(),
        )

    def sizeHint(self) -> QSize:
        return self._size(self.name[1:])

    def minimumSizeHint(self) -> QSize:
        hint = self.sizeHint()
        if not self.cut:
            return hint
        least = self._size("…")
        return QSize(min(least.width(), hint.width()), hint.height())

    def paintEvent(self, _event: QPaintEvent) -> None:
        box = QRectF(self.contentsRect())
        ascent, descent = self._reach()
        baseline = box.top() + (box.height() - ascent - descent) / 2 + ascent
        painter = QPainter(self)
        gilding.gilt_letter(
            painter, self.name[0], self.initial, QPointF(box.left(), baseline), self.p
        )
        painter.setFont(self.font())
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.drawText(
            QPointF(box.left() + self._initial_advance(), baseline),
            self.shown()[1:],
        )
        painter.end()


class PaintedInitial(QWidget):
    """A passage's opening letter, painted as a name's initial is
    (gilding.gilt_letter), `size` points high: for a House theme whose
    initials are small illuminated letters. It is sized to all the
    initial covers (Look.initial_box), so nothing of it is cut off."""

    def __init__(self, letter: str, p: Palette, size: float) -> None:
        super().__init__()
        self.letter, self.p = letter, p
        self.font_ = QFont(fonts.DISPLAY)
        self.font_.setPointSizeF(size)
        box = liveries.look(p).initial_box(letter, self.font_)
        left = min(0.0, box.left())
        right = max(gilding.initial_advance(letter, self.font_, p), box.right())
        #: Where the letter's line starts in the widget.
        self.baseline = QPointF(1 - left, 1 - box.top())
        self.setFixedSize(ceil(right - left) + 2, ceil(box.height()) + 2)
        self.setAccessibleName(letter)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        gilding.gilt_letter(painter, self.letter, self.font_, self.baseline, self.p)
        painter.end()


def initial_letter(letter: str, p: Palette, size: float) -> QWidget:
    """A passage's opening letter, `size` points high: in the display face
    in the heading's colour, or, in a House theme whose form paints a
    passage's initial (Look.paints_passage_initials, the Societates'), a
    small illuminated letter."""
    if liveries.look(p).paints_passage_initials:
        return PaintedInitial(letter, p, size)
    label = plain_label(letter)
    label.setFont(QFont(fonts.DISPLAY, round(size)))
    set_ink(label, p["heading"])
    return label


#: How much larger a name's initial is than the rest of it.
INITIAL_SCALE = 34 / PAGE_TITLE.size

#: The width of a record header's portrait or symbol in its compact form
#: (a portrait's frame is 4:5, a symbol square).
COMPACT_PICTURE = 48


def display_name(name: str, p: Palette) -> GiltName:
    """A name in the book face with its first letter a gilt-edged
    initial."""
    return GiltName(name or "(unnamed)", p, PAGE_TITLE.size * INITIAL_SCALE)


class EndLine(PlainLabel):
    """A line that, once `cut` is set, asks for no width of its own and is
    cut short with "…" where room runs out (the whole of it in its
    tooltip)."""

    def __init__(self, words: str, colour: str, font: QFont) -> None:
        super().__init__(words)
        self.words, self.cut = words, False
        set_ink(self, colour)
        self.setFont(font)

    def set_cut(self, cut: bool) -> None:
        self.cut = cut
        self.updateGeometry()
        self._fit()

    def minimumSizeHint(self) -> QSize:
        hint = super().minimumSizeHint()
        return QSize(0, hint.height()) if self.cut else hint

    def sizeHint(self) -> QSize:
        """The whole line's size, even while it shows cut short, so it is
        given its whole width back where there is room."""
        hint = super().sizeHint()
        whole = QFontMetricsF(self.font()).horizontalAdvance(self.words)
        margins = self.contentsMargins()
        width = math.ceil(whole) + margins.left() + margins.right()
        return QSize(max(hint.width(), width), hint.height())

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        shown = self.words
        if self.cut:
            shown = QFontMetricsF(self.font()).elidedText(
                self.words, Qt.TextElideMode.ElideRight, self.width()
            )
        if shown != self.text():
            self.setText(shown)
        set_plain_tooltip(self, self.words if shown != self.words else "")


class NameTitle(QWidget):
    """A record's name (display_name) with its line under it (`line`, if
    it has one). Where it `cuts` (a header whose name row keeps clear of
    the portrait, sheet_header.HeaderGrid) each is cut short with "…"
    where room runs out: the line first, being as wide as the name or
    wider, and then the name. `cut_subtitle` also allows the line to cut.
    Compact (set_compact), the name is at a heading's size with the line
    beside it and only the line is cut, so the header takes one row."""

    def __init__(
        self,
        name: str,
        subtitle: str,
        p: Palette,
        cuts: bool = False,
        *,
        cut_subtitle: bool = False,
    ) -> None:
        super().__init__()
        self.cuts = cuts
        self.cut_subtitle = cut_subtitle
        self.name = display_name(name, p)
        self.line = (
            EndLine(subtitle, p["label"], serif(VALUE, italic=True))
            if subtitle
            else None
        )
        self.box = QBoxLayout(QBoxLayout.Direction.TopToBottom, self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(0)
        self.box.addWidget(self.name)
        if self.line is not None:
            self.box.addWidget(self.line)
        self.compact = False
        self._cut()

    def _cut(self) -> None:
        if self.line is not None:
            self.line.set_cut(self.cuts or self.cut_subtitle or self.compact)
        self.name.set_cut(self.cuts and not self.compact)

    def set_compact(self, compact: bool) -> None:
        self.compact = compact
        self.name.set_role(HEADING if compact else PAGE_TITLE)
        self._cut()
        self.box.setDirection(
            QBoxLayout.Direction.LeftToRight
            if compact
            else QBoxLayout.Direction.TopToBottom
        )
        self.box.setSpacing(S if compact else 0)
        if self.line is not None:
            self.box.setStretchFactor(self.line, 1 if compact else 0)
            # Beside the name, the line sits on the name's baseline.
            self.box.setAlignment(
                self.line,
                Qt.AlignmentFlag.AlignBottom if compact else Qt.AlignmentFlag(0),
            )
