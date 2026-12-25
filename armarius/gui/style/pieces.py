"""The small pieces a page is set with: labels in the book face, chapter
titles, a name with a gilt initial, cards and pills.
"""

from __future__ import annotations

import html
import math
from collections.abc import Callable, Sequence
from math import ceil
from typing import Final, Literal, overload

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QPainter,
    QPaintEvent,
    QResizeEvent,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QBoxLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ...style import fonts
from ...style import palettes as pal
from ...style.palettes import Palette
from ..markup_html import plain_tip
from . import gilding, liveries
from .ornaments import FleuronRule, Tailpiece, corner_flourishes
from .paper import lift, translucent
from .tokens import DATA, HEADING, PAGE_TITLE, VALUE, XS, L, M, Role, S


def _points(size: float | Role) -> float:
    return size.size if isinstance(size, Role) else size


def serif(
    size: float | Role,
    *,
    italic: bool = False,
    bold: bool = False,
    caps: bool = False,
    symbols: bool = False,
) -> QFont:
    """The book face at a type role's size (tokens); a bare number only
    where tests/test_type_tokens.py's RAW still counts it. `symbols`: marks
    it hasn't (a check's ✔) come from the symbol face, in their colour."""
    assert not isinstance(size, Role) or size.face == fonts.SERIF, size
    font = QFont(fonts.SERIF)
    # Runes, which EB Garamond hasn't, come from the bundled runic face.
    font.setFamilies([fonts.SERIF, fonts.RUNIC, *([fonts.SYMBOL] if symbols else [])])
    font.setPointSizeF(_points(size))
    font.setItalic(italic)
    font.setBold(bold)
    if caps:
        font.setCapitalization(QFont.Capitalization.SmallCaps)
    return font


def data_font(role: Role) -> QFont:
    """The plain UI face at a data role's size: a table's figures, typed
    field text."""
    assert role.face == fonts.UI, role
    font = QFont(fonts.UI)
    font.setPointSizeF(role.size)
    return font


def heading(size: float | Role, p: Palette, *, caps: bool = False) -> QFont:
    """A section heading's font in palette `p`'s theme: bold EB Garamond
    in Scriptorum, its House family's heading type in a House theme (the
    book face's small capitals in a Societas)."""
    look = liveries.look(p)
    caps = (caps or look.always_small_caps) and look.small_caps
    font = serif(size, bold=True, caps=caps)
    font.setFamily(look.heading_family)
    return font


def title(size: float | Role, p: Palette) -> QFont:
    """A big title's font (a dialog's) in palette `p`'s theme: as a
    heading in Scriptorum, its House family's title type in a House
    theme (a Societas's blackletter)."""
    font = serif(size, bold=True)
    font.setFamily(liveries.look(p).title_family)
    return font


def heading_ink(p: Palette) -> str:
    """The colour a section heading is inked in on palette `p`'s page."""
    return p[liveries.look(p).heading_ink]


def own_sheet(rules: str) -> str:
    """A widget's own style sheet: `rules` (declarations, no selector) for
    the widget and the widgets inside it, but not for the windows it opens.
    Qt styles a tooltip or pop-up with the sheet of the widget that shows
    it, so bare rules would reach the tooltip and beat the theme's
    QToolTip rule (a transparent tooltip draws black). The rules skip a
    widget that is itself a window, so a top-level widget styles itself
    with its own selector instead. They still reach the list a drop-down
    opens (its window's children), so a widget that holds a drop-down
    takes no background or colour here."""
    return f"*:!window {{ {rules} }}"


def text(
    words: str, colour: str, font: QFont | None = None, *, wrap: bool = False
) -> QLabel:
    """A plain label in one palette colour."""
    label = QLabel(words)
    label.setStyleSheet(own_sheet(f"color:{colour}; background:transparent"))
    if font is not None:
        label.setFont(font)
    label.setWordWrap(wrap)
    return label


def mix(a: str, b: str, t: float) -> QColor:
    """The colour `t` of the way from `a` to `b`."""
    ca, cb = QColor(a), QColor(b)
    return QColor(
        round(ca.red() + (cb.red() - ca.red()) * t),
        round(ca.green() + (cb.green() - ca.green()) * t),
        round(ca.blue() + (cb.blue() - ca.blue()) * t),
    )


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


class GiltName(QLabel):
    """A record's name in the book face, its first letter a rubricated
    initial in the display face with a gilt edge, as a chapter of a
    manuscript opens. Its text is
    the name as rich text, so it reads (and is read) as a plain label;
    only its painting is its own. Once `cut` is set (set_cut) it asks for
    no more than its initial and "…", and is cut short with "…" where room
    runs out, the whole name in its tooltip."""

    #: The room it leaves past the name, so the last letter isn't clipped.
    SLACK = 4

    def __init__(self, name: str, p: Palette, size: float) -> None:
        super().__init__()
        self.name, self.p, self.cut = name, p, False
        self.initial = QFont(fonts.DISPLAY)
        self.setObjectName("sheetName")
        self.setTextFormat(Qt.TextFormat.RichText)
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
        self.setToolTip(plain_tip(self.name) if self.shown() != self.name else "")

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit()

    def _set_initial(self, size: float) -> None:
        first, rest = html.escape(self.name[0]), html.escape(self.name[1:])
        self.setText(
            f"<span style=\"font-family:'{fonts.DISPLAY}';"
            f'font-size:{size}pt">{first}</span>{rest}'
        )
        self.initial.setPointSizeF(size)

    def set_role(self, role: Role) -> None:
        """Set the name at `role`'s size (the style sheet's PAGE_TITLE
        until told), its initial grown in the same proportion."""
        self.setStyleSheet(
            ""
            if role == PAGE_TITLE
            else f"QLabel#sheetName {{ font-size:{role.size}pt; }}"
        )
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
    label = QLabel(letter)
    label.setFont(QFont(fonts.DISPLAY, round(size)))
    label.setStyleSheet(own_sheet(f"color:{p['heading']}; background:transparent"))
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


class EndLine(QLabel):
    """A line that, once `cut` is set, asks for no width of its own and is
    cut short with "…" where room runs out (the whole of it in its
    tooltip)."""

    def __init__(self, words: str, colour: str, font: QFont) -> None:
        super().__init__(words)
        self.words, self.cut = words, False
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setStyleSheet(own_sheet(f"color:{colour}; background:transparent"))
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
        self.setToolTip(plain_tip(self.words) if shown != self.words else "")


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


#: Cards to a row of a page.
CARDS_ACROSS = 3


class Card(QFrame):
    """A panel lying on the page, with a soft shadow and a flourish in
    each corner; `edge` colours its left border (a Virtue's green)."""

    def __init__(self, p: Palette, *, pad: int = M, edge: str | None = None) -> None:
        super().__init__()
        self.p, self.edge = p, edge
        self.setObjectName("card")
        left = f"border-left:4px solid {edge};" if edge else ""
        self.setStyleSheet(
            f"QFrame#card {{ background:{translucent(p['surface'], pal.CARD_OPACITY)};"
            f" border:1px solid {translucent(p['rule'], 150)}; border-radius:6px;"
            f" {left} }}"
            " QFrame#card QWidget { background:transparent; }"
        )
        lift(self, p)
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(pad, pad, pad, pad)
        self.column.setSpacing(S)

    def set_edge(self, edge: str) -> None:
        """Colour its left border anew (it was given one when made)."""
        assert self.edge is not None
        self.setStyleSheet(self.styleSheet().replace(self.edge, edge))
        self.edge = edge

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        frame = QRectF(self.rect()).adjusted(3 if self.edge else 0, 0, 0, 0)
        corner_flourishes(
            QPainter(self), frame, self.p, 8 if self.height() < 80 else 12
        )


def card_grid(cards: Sequence[QWidget], across: int = CARDS_ACROSS) -> QWidget:
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setSpacing(M)
    for i, card in enumerate(cards):
        grid.addWidget(card, i // across, i % across)
    for column in range(across):
        grid.setColumnStretch(column, 1)
    return box


#: Every tier pill's size, wide enough for Minor and Major.
TIER_BADGE = QSize(72, 24)

#: The three kinds of pill (`pill`): a status, read and never clicked; a
#: filter chip, outlined and filled when chosen; a setting's value, drawn
#: as a form's dropdown.
STATUS: Final = "status"
FILTER: Final = "filter"
SETTING: Final = "setting"
#: How far a status pill's tint goes from the page towards its colour.
TINT = 0.15
#: A pill's type: small, in the data face, so it reads as a mark, not prose.
_PILL_TYPE = f"font-family:'{DATA.face}'; font-size:{DATA.size}pt"


def status_tint(colour: str, p: Palette) -> tuple[str, str]:
    """A soft status pill's (ground, ink): `colour` laid faintly on the
    page, and `colour` made as dark or light as it must be to read there."""
    ground = pal.mixed(p["background"], colour, TINT)
    return ground, pal.retuned(colour, ground, pal.READABLE)


class SettingValue(QPushButton):
    """A setting's value, as a form's dropdown draws it: the value on the
    field's ground in a ruled box, with a caret at the right."""

    CARET = 4.0

    def __init__(self, words: str, colour: str) -> None:
        super().__init__(words)
        self.colour = colour
        self.setObjectName("picker")
        self.setStyleSheet(
            own_sheet(
                f"color:{colour}; text-align:left; padding:3px {L + XS}px 3px {S}px"
            )
        )

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self.colour))
        x, y, c = self.width() - S - self.CARET, self.height() / 2, self.CARET
        painter.drawPolygon(
            [
                QPointF(x - c, y - c / 2),
                QPointF(x + c, y - c / 2),
                QPointF(x, y + c / 2),
            ]
        )
        painter.end()


class StatusPill(QLabel):
    """A status pill's label: the arrow cursor, as a click on it does
    nothing; inside something a click opens (a clickable card), the click
    goes on to that, so the pill shows its hand instead."""

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if _opens_on_click(self.parentWidget()):
            self.unsetCursor()
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)


def _opens_on_click(widget: QWidget | None) -> bool:
    """Whether `widget` or one it lies in shows the hand: a click there
    does something."""
    while widget is not None:
        if (
            widget.testAttribute(Qt.WidgetAttribute.WA_SetCursor)
            and widget.cursor().shape() == Qt.CursorShape.PointingHandCursor
        ):
            return True
        widget = widget.parentWidget()
    return False


@overload
def pill(
    kind: Literal["status"], words: str, colour: str, p: Palette, *, solid: bool = ...
) -> QLabel: ...
@overload
def pill(
    kind: Literal["filter"],
    words: str,
    colour: str,
    p: Palette,
    *,
    on_click: Callable[[], None],
    chosen: bool = ...,
) -> QPushButton: ...
@overload
def pill(
    kind: Literal["setting"],
    words: str,
    colour: str,
    p: Palette,
    *,
    on_click: Callable[[], None],
) -> QPushButton: ...
def pill(
    kind: str,
    words: str,
    colour: str,
    p: Palette,
    *,
    solid: bool = False,
    on_click: Callable[[], None] | None = None,
    chosen: bool = False,
) -> QLabel | QPushButton:
    """A pill of one of three kinds, each looking like what it does:

    - STATUS (Fresh, In play, a Virtue's tier): a label, never a button, with
      the arrow cursor (StatusPill: on a clickable card, the card's hand, and
      a click goes on to the card); a soft tint of `colour` with no border, or with
      `solid` filled with `colour`, its words in the page colour or whatever
      reads there (palettes.words_on).
    - FILTER (Ahead's Show, a history's records): outlined in `colour`,
      filled in heading ink when `chosen`, with a hand cursor; clicking it
      runs `on_click`.
    - SETTING (a saga setting's value): drawn as a form's dropdown, its
      words in `colour`; clicking it runs `on_click`."""
    if kind == STATUS:
        label = StatusPill(words)
        if solid:
            ground, ink = colour, pal.words_on(colour, p)
        else:
            ground, ink = status_tint(colour, p)
        label.setStyleSheet(
            own_sheet(
                f"color:{ink}; background:{ground}; border:none; border-radius:9px;"
                f" padding:1px {S}px; font-weight:600; {_PILL_TYPE}"
            )
        )
        return label
    if on_click is None:
        raise TypeError(f"a {kind} pill needs on_click")
    if kind == SETTING:
        button: QPushButton = SettingValue(words, colour)
    else:
        assert kind == FILTER, kind
        button = QPushButton(words)
        button.setObjectName("chip")
        button.setCheckable(True)
        light_chip(button, chosen, colour, p)
        # Qt toggles it on a click; it says what it's drawn as until the page
        # chooses it and draws it again, or lights it (light_chip).
        button.toggled.connect(
            lambda: button.setChecked(bool(button.property(_CHOSEN)))
        )
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.clicked.connect(lambda _checked=False: on_click())
    return button


#: The property a FILTER pill keeps whether it is lit in.
_CHOSEN = "chosen"


def light_chip(button: QPushButton, chosen: bool, colour: str, p: Palette) -> None:
    """Draw a FILTER pill (`pill`) lit, filled in heading ink, or not,
    outlined in `colour`: as it is made, and again by a page that keeps its
    chips when the choice changes."""
    button.setProperty(_CHOSEN, chosen)
    button.setChecked(chosen)
    fill = heading_ink(p) if chosen else "transparent"
    ink = p["background"] if chosen else colour
    edge = heading_ink(p) if chosen else colour
    button.setStyleSheet(
        own_sheet(
            f"color:{ink}; border:1px solid {edge}; border-radius:9px;"
            f" padding:1px {S + XS // 2}px; background:{fill}"
        )
    )


def badge(words: str, colour: str, p: Palette) -> QLabel:
    """A solid status pill (`pill`): a book's abbreviation, a power's level."""
    return pill(STATUS, words, colour, p, solid=True)


def tier_badge(tier: str, colour: str, p: Palette) -> QLabel:
    """A Virtue's, Flaw's, Boon's or Hook's tier, as a solid status pill of
    one size whatever its word or the card beside it; a Free one is dimmed."""
    label = badge(tier, p["dim"] if tier == "Free" else colour, p)
    label.setFixedSize(TIER_BADGE)
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return label


#: The room either side of a chapter's parts (scrolling_page).
PAGE_MARGIN = L


class FewLines(QScrollArea):
    """Wrapped words that take the height they need up to `lines` lines, and
    scroll within that when they need more."""

    def __init__(self, words: QLabel, lines: int) -> None:
        super().__init__()
        self.words, self.lines = words, lines
        words.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.setAccessibleName(words.text())
        self.setWidget(words)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sized = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        sized.setHeightForWidth(True)
        self.setSizePolicy(sized)

    def _most(self) -> int:
        return self.words.fontMetrics().lineSpacing() * self.lines

    def sizeHint(self) -> QSize:
        width = self.words.sizeHint().width()
        return QSize(width, self.heightForWidth(width))

    def heightForWidth(self, width: int) -> int:
        return min(self.words.heightForWidth(width), self._most())

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        # Tab stops only where the keys have something to scroll.
        more = self.words.heightForWidth(self.width()) > self._most()
        focus = Qt.FocusPolicy.StrongFocus if more else Qt.FocusPolicy.NoFocus
        self.setFocusPolicy(focus)


def scrolling_page(p: Palette, *widgets: QWidget) -> QScrollArea:
    """A chapter: its parts one under another, closed by a tailpiece,
    scrolling."""
    body = QWidget()
    column = QVBoxLayout(body)
    column.setContentsMargins(PAGE_MARGIN, XS, PAGE_MARGIN, M)
    column.setSpacing(M)
    for widget in widgets:
        column.addWidget(widget)
    column.addWidget(Tailpiece(p))
    column.addStretch(1)
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(body)
    return area
