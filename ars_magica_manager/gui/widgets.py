"""The desktop sheet's building blocks: headings, cards, pips,
the experience bar the tables draw, and the inspector, with the printer's
ornaments (ornaments.py) a book sets around them.

Colours always come from the palette, so a widget is rebuilt (not
restyled) when the theme changes.
"""

from __future__ import annotations

import math
import weakref
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from PySide6.QtCore import (
    QEvent,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFontMetrics,
    QFontMetricsF,
    QIcon,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPixmap,
    QResizeEvent,
    QShowEvent,
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLayout,
    QLayoutItem,
    QListView,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionComboBox,
    QStyleOptionViewItem,
    QTableView,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QWidgetItem,
)

from .. import artwork, seat, viewing
from ..arts import ART_ABBREVIATIONS, ARTS, FORMS, TECHNIQUES, Technique
from ..arts import Form as ArtForm
from ..catalog_filters import HIGHEST_LEVEL, LOWEST_LEVEL
from ..page_summary import Summary
from ..style.palettes import words_on
from ..tables import Table
from ..tribunal_packages.rhine import gild_tree
from . import marks, motion, pictures, sounds
from .fold import FoldingPane
from .markup_html import cell_style, struck, to_html
from .style import focus_ring, gilding, liveries
from .style.ornaments import corner_flourishes
from .style.paper import lift, shade, translucent
from .style.pieces import (
    CARDS_ACROSS,
    FILTER,
    SETTING,
    STATUS,
    Card,
    GiltName,
    NameTitle,
    badge,
    card_grid,
    chapter_title,
    data_font,
    display_name,
    light_chip,
    mix,
    own_sheet,
    pill,
    scrolling_page,
    serif,
    text,
    tier_badge,
)
from .style.pieces import heading as heading_font
from .style.tokens import DATA, HEADING, HINT, LABEL, VALUE, XL, XS, M, S
from .themes import HOVER_WASH, WASH, Palette

#: What the app's other modules take from style through here.
__all__ = [
    "CARDS_ACROSS",
    "FILTER",
    "SETTING",
    "STATUS",
    "Card",
    "GiltName",
    "badge",
    "card_grid",
    "chapter_title",
    "display_name",
    "mix",
    "pill",
    "scrolling_page",
    "serif",
    "text",
    "tier_badge",
]

#: The item-data role holding an experience bar's (fraction, text).
XP_BAR = Qt.ItemDataRole.UserRole + 1
#: Where an experience bar that moved since it was last drawn grows from
#: (XpBarDelegate.at of the way to its new length).
XP_FROM = Qt.ItemDataRole.UserRole + 2

#: What the inspector shows beside a title: an SVG symbol, or a picture.
Symbol = Path | QPixmap | None


def edit_button(
    words: str,
    p: Palette,
    on_click: Callable[[], None],
    concept: str = "edit",
    main: bool = False,
) -> QPushButton:
    """A section's button (Edit, Add, Delete...), with its verb's icon; the
    `main` one is in the heading ink, as a dialog's default button is."""
    ink = p["heading" if main else "label"]
    button = QPushButton(pictures.icon(concept, ink, 14), f" {words}")
    button.setObjectName("edit")
    button.setProperty("main", main)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.clicked.connect(lambda _checked=False: on_click())
    return button


#: A roll die's side and its icon's, in pixels (roll_die).
DIE_SIDE, DIE_ICON = 22, 16


def roll_die(p: Palette, on_click: Callable[[], None], parent: QWidget) -> QToolButton:
    """A small flat d10 that rolls (Roll from the sheet), drawn on the row
    or card it rolls for: named "Roll", reached by Tab, hidden until
    shown."""
    die = QToolButton(parent)
    die.setIcon(pictures.icon("d10", p["label"], DIE_ICON))
    die.setIconSize(QSize(DIE_ICON, DIE_ICON))
    die.setAutoRaise(True)
    die.setFixedSize(DIE_SIDE, DIE_SIDE)
    die.setToolTip("Roll")
    die.setAccessibleName("Roll")
    die.setCursor(Qt.CursorShape.PointingHandCursor)
    die.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    die.clicked.connect(lambda _checked=False: on_click())
    die.hide()
    return die


def rule(p: Palette) -> QWidget:
    """A thin line across, in the theme's rule colour: between parts of a
    card, or rows of a list."""
    line = QLabel()
    line.setFixedHeight(1)
    line.setStyleSheet(own_sheet(f"background:{p['rule']}"))
    return line


#: The property a button that asks a menu carries: the menu's anchor
#: (commands.Choose.anchor), which forms.anchor_button finds it by.
ANCHOR = "menu-anchor"


def set_anchor[ButtonT: QAbstractButton](button: ButtonT, anchor: str) -> ButtonT:
    """Mark `button` as the one the menu with this `anchor` drops from
    ("": none); the button."""
    if anchor:
        button.setProperty(ANCHOR, anchor)
    return button


def changing_button(
    words: str, p: Palette, on_click: Callable[[], None], concept: str = "edit"
) -> QPushButton:
    """An edit_button that changes the record its page is of: not shown
    where whoever sits here may not change that record (seat.read_only)."""
    button = edit_button(words, p, on_click, concept)
    if seat.read_only():
        button.hide()
    return button


def chip_row(
    label: str,
    chips: Sequence[tuple[str, bool, Callable[[], None]]],
    p: Palette,
) -> QWidget:
    """A line of filter pills after an italic `label`: each its words, lit
    (filled, so being chosen never shows by colour alone) or not, and what
    clicking it does (Ahead's Show, a history's records, a filter bar's
    values). Chips that don't fit the width go on to further lines,
    starting under the first chip, rather than widen the page."""
    row = QWidget()
    line = QHBoxLayout(row)
    line.setContentsMargins(0, 0, 0, 0)
    line.setSpacing(S)
    heading = text(label, p["label"], serif(HINT, italic=True))
    line.addWidget(heading, 0, Qt.AlignmentFlag.AlignTop)
    block = FlowBlock()
    for words, lit, on_click in chips:
        block.flow.addWidget(
            pill(FILTER, words, p["label"], p, on_click=on_click, chosen=lit)
        )
    line.addWidget(block, 1)
    # The label sits level with the first line of chips (as tall as the
    # tallest chip, its words centred), not the block's middle.
    if chips:
        heading.setMinimumHeight(block.flow.one_line().height())
        heading.setAlignment(Qt.AlignmentFlag.AlignVCenter)
    return row


class FlowBlock(QWidget):
    """Widgets in a block that asks for them all on one line, and wraps
    them onto more (its FlowLayout) only where the width given is less: a
    chip_row's chips, a sheet header's buttons. Given `tallest`, it is
    never so narrow that its lines take more height than that."""

    def __init__(self, tallest: int | None = None) -> None:
        super().__init__()
        self.flow = FlowLayout(self, spacing=S, row_spacing=XS)
        self.flow.setContentsMargins(0, 0, 0, 0)
        self.tallest = tallest

    def sizeHint(self) -> QSize:
        return self.flow.one_line()

    def minimumSizeHint(self) -> QSize:
        least = self.flow.minimumSize()
        if self.tallest is None:
            return least
        # The narrowest width at which they fit `tallest`: a wider block is
        # never taller, so halve the range between one item and one line.
        low, high = least.width(), max(least.width(), self.flow.one_line().width())
        while low < high:
            middle = (low + high) // 2
            if self.flow.heightForWidth(middle) <= self.tallest:
                high = middle
            else:
                low = middle + 1
        return QSize(low, least.height())


class WrapBeforeCut(QHBoxLayout):
    """A row, left to right, whose FlowBlock (`block`) wraps before its
    name (`name`, a NameTitle cut short where room runs out) gives up any
    width: laid out as a row is, then the room the name lost is taken back
    from the block, down to its least, and what lies between them moves
    along. The row's height is the row's own: the block's `tallest` keeps
    its lines within it. Compact, the name is left as the row lays it out."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.name: NameTitle | None = None
        self.block: FlowBlock | None = None

    def keep(self, name: NameTitle, block: FlowBlock) -> None:
        """Keep `name` whole before `block` lays out on one line."""
        self.name, self.block = name, block
        self.invalidate()

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        name, block = self.name, self.block
        if name is None or block is None or name.compact or block.isHidden():
            return
        short = name.sizeHint().width() - name.width()
        spare = block.width() - block.minimumSizeHint().width()
        shift = min(short, spare)
        if shift <= 0:
            return
        between = False
        for index in range(self.count()):
            item = self.itemAt(index)
            if item is None:
                continue
            widget = item.widget()
            place = item.geometry()
            if widget is name:
                item.setGeometry(place.adjusted(0, 0, shift, 0))
                between = True
            elif widget is block:
                # The row's whole height, so the block, narrower, is as
                # tall as its lines now need.
                item.setGeometry(
                    QRect(
                        place.x() + shift,
                        rect.y(),
                        place.width() - shift,
                        rect.height(),
                    )
                )
                between = False
            elif between:
                item.setGeometry(place.translated(shift, 0))


def relight_chips(row: QWidget, lit: Sequence[bool], p: Palette) -> None:
    """Light a `chip_row`'s chips again, in order, without drawing the row
    again: a page that keeps its row (so the chip clicked keeps the focus)
    calls it as the choice changes."""
    chips = row.findChildren(QPushButton)
    for chip, on in zip(chips, lit, strict=True):
        light_chip(chip, on, p["label"], p)


def discard(widget: QWidget) -> None:
    """Take `widget` off the page and delete it once events are handled.
    Hidden first: one placed since events were last handled is still to be
    shown, and unparented would open as a window of its own."""
    widget.hide()
    widget.setParent(None)
    widget.deleteLater()


def clear_layout(holder: QLayout) -> None:
    """Take every widget out of `holder`, to be drawn again."""
    while holder.count():
        item = holder.takeAt(0)
        old = item.widget() if item is not None else None
        if old is not None:
            discard(old)


#: A group of a CardDeck: its key, its heading (None: none) and its cards' ids.
DeckGroup = tuple[str, str | None, Sequence[str]]


class CardDeck(QWidget):
    """Cards in grids under headings, drawn again as a filter changes. Each
    card is made once, by `make` from its id, and kept: making cards is
    what costs, and one keystroke in a search may bring back hundreds. A
    group's grid is kept too, so a card that stays in its group is only
    placed again, never moved to another parent (which costs nearly as
    much as making it). Pattern: an object pool of the cards."""

    def __init__(self, make: Callable[[str], QWidget], p: Palette) -> None:
        super().__init__()
        self._make, self._p = make, p
        self._column = QVBoxLayout(self)
        self._column.setContentsMargins(0, 0, 0, 0)
        self._column.setSpacing(M)
        self._cards: dict[str, QWidget] = {}
        self._grids: dict[str, QWidget] = {}

    def draw(self, groups: Sequence[DeckGroup], empty: str = "") -> None:
        """Each group's heading and its cards in order, or `empty` alone
        when there are none. Only the cards and grids left out this time
        are hidden: hiding one that is shown again costs a repaint."""
        placed = {i for _key, _heading, ids in groups for i in ids}
        kept = {key for key, _heading, _ids in groups}
        while self._column.count():
            item = self._column.takeAt(0)
            old = item.widget() if item is not None else None
            if old is not None and old not in self._grids.values():
                discard(old)
        for i, card in self._cards.items():
            if i not in placed:
                card.hide()
        for key, box in self._grids.items():
            if key not in kept:
                box.hide()
            grid = box.layout()
            while grid is not None and grid.count():
                grid.takeAt(0)
        if not groups and empty:
            self._column.addWidget(
                text(empty, self._p["dim"], serif(VALUE, italic=True))
            )
        for key, heading, ids in groups:
            if heading is not None:
                self._column.addWidget(chapter_title(heading, self._p))
            if key not in self._grids:
                self._grids[key] = card_grid([])
            box = self._grids[key]
            grid = box.layout()
            assert isinstance(grid, QGridLayout)
            for n, i in enumerate(ids):
                if i not in self._cards:
                    self._cards[i] = self._make(i)
                card = self._cards[i]
                grid.addWidget(card, n // CARDS_ACROSS, n % CARDS_ACROSS)
                # A new card, or one left out last time; show() on one
                # already shown would still cost.
                if card.isHidden():
                    card.show()
            self._column.addWidget(box)
            if box.isHidden():
                box.show()


class FlowLayout(QLayout):
    """Items left to right, starting a new row when the next one won't
    fit the width: a row of seals that wraps instead of widening the page.
    Its height follows its width, so the page around it grows downward.
    `row_spacing` is the gap between rows (`spacing` when not given). An
    item wider than the whole width is given the width and the height it
    then needs (a long fact on a card, wrapping)."""

    def __init__(
        self,
        parent: QWidget | None = None,
        spacing: int = 4,
        row_spacing: int | None = None,
    ) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self.setSpacing(spacing)
        self._row_spacing = spacing if row_spacing is None else row_spacing

    def addItem(self, item: QLayoutItem) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int) -> QLayoutItem | None:
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def replace(self, old: QWidget, new: QWidget) -> None:
        """Put `new` where `old` was in the row, and let `old` go."""
        at = next(i for i, item in enumerate(self._items) if item.widget() is old)
        self.addChildWidget(new)
        self._items[at] = QWidgetItem(new)
        old.hide()
        old.deleteLater()
        self.invalidate()

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._place(QRect(0, 0, width, 0), move=False)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._place(rect, move=True)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        # As narrow as its widest item: never wider, so it never widens
        # the page around it.
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        return size + QSize(m.left() + m.right(), m.top() + m.bottom())

    def one_line(self) -> QSize:
        """The room every shown item takes on a single line: a holder
        that wants them side by side where it can asks for this."""
        hints = [item.sizeHint() for item in self._items if not item.isEmpty()]
        m = self.contentsMargins()
        width = sum(h.width() for h in hints) + self.spacing() * max(len(hints) - 1, 0)
        height = max((h.height() for h in hints), default=0)
        return QSize(width + m.left() + m.right(), height + m.top() + m.bottom())

    def _place(self, rect: QRect, move: bool) -> int:
        """Lay the items out in `rect` (only measuring unless `move`), and
        return the height they take."""
        area = rect.marginsRemoved(self.contentsMargins())
        gap = self.spacing()
        # The items in lines, each item where it starts along its line.
        lines: list[list[tuple[int, QLayoutItem, QSize]]] = [[]]
        x = area.x()
        for item in self._items:
            if item.isEmpty():  # a hidden widget takes no room
                continue
            hint = item.sizeHint()
            if hint.width() > area.width() > 0 and item.hasHeightForWidth():
                hint = QSize(area.width(), item.heightForWidth(area.width()))
            if x > area.x() and x + hint.width() > area.right() + 1:
                lines.append([])
                x = area.x()
            lines[-1].append((x, item, hint))
            x += hint.width() + gap
        y = area.y()
        for line in lines:
            tall = max((hint.height() for _, _, hint in line), default=0)
            if move:
                # Each item centred on its line: a chip beside a drop-down.
                for start, item, hint in line:
                    top = y + (tall - hint.height()) // 2
                    item.setGeometry(QRect(QPoint(start, top), hint))
            y += tall + self._row_spacing
        return y - self._row_spacing - rect.y() + self.contentsMargins().bottom()


#: A read-only switch's tooltip: what it stands at, and who changes it.
READ_ONLY_SWITCH = "{}: only the storyguide changes it."


class ToggleSwitch(QAbstractButton):
    """A small drawn switch, on or off: a tradition offered or not. Greyed
    out while disabled. With no `on_click` it is read only, for a seat that
    may not change it: drawn as it stands, not greyed out, with no hand or
    Tab stop, and a click on it goes on to the card under it."""

    def __init__(
        self, on: bool, p: Palette, on_click: Callable[[], None] | None
    ) -> None:
        super().__init__()
        self.p = p
        self.read_only = on_click is None
        self.setCheckable(True)
        self.setChecked(on)
        self.setFixedSize(34, 18)
        if on_click is None:
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.setToolTip(READ_ONLY_SWITCH.format("On" if on else "Off"))
            return
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(lambda _checked=False: on_click())

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self.read_only:
            event.ignore()  # on to the card under it
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self.read_only:
            event.ignore()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QColor(self.p["text-success" if self.isChecked() else "dim"])
        if not self.isEnabled():
            track.setAlpha(90)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(QRectF(0, 1, 34, 16), 8, 8)
        painter.setBrush(QColor(self.p["background"]))
        painter.drawEllipse(QRectF(20 if self.isChecked() else 2, 3, 12, 12))


class StateSwitch(QWidget):
    """The ToggleSwitch with more than two stops, left to right: a click on
    a stop picks it, as do the arrow keys. Its track takes the tone of the
    stop it stands at; standing at none (`state` not one of `stops`, its
    books in different states) it is an outline with a dot at each stop.
    With no `on_pick` it is read only, as a ToggleSwitch is."""

    STOP = 16

    def __init__(
        self,
        stops: Sequence[str],
        state: str,
        tones: dict[str, str],
        p: Palette,
        on_pick: Callable[[str], None] | None,
    ) -> None:
        super().__init__()
        self.stops, self.state, self.tones, self.p = list(stops), state, tones, p
        self.on_pick = on_pick
        self.read_only = on_pick is None
        self.setFixedSize(self.STOP * len(self.stops) + 2, 18)
        if self.read_only:
            self.setToolTip(READ_ONLY_SWITCH.format(state))
            return
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def _pick(self, stop: int) -> None:
        stop = max(0, min(stop, len(self.stops) - 1))
        if self.on_pick is not None and self.stops[stop] != self.state:
            self.on_pick(self.stops[stop])

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self.read_only or event.button() != Qt.MouseButton.LeftButton:
            event.ignore()  # on to the card under it
            return
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self.read_only or event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
            return
        event.accept()
        if self.rect().contains(event.position().toPoint()):
            self._pick(int(event.position().x() * len(self.stops) / self.width()))

    def keyPressEvent(self, event: QKeyEvent) -> None:
        step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(Qt.Key(event.key()))
        if self.read_only or step is None:
            super().keyPressEvent(event)
            return
        at = self.stops.index(self.state) if self.state in self.stops else 1
        self._pick(at + step)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = self.width()
        if self.state not in self.stops:
            painter.setPen(QPen(QColor(self.p["label"]), 1.4))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(1, 1.5, width - 2, 15), 7.5, 7.5)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(self.p["label"]))
            for stop in range(len(self.stops)):
                painter.drawEllipse(QRectF(7 + self.STOP * stop, 7, 4, 4))
            return
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self.p[self.tones[self.state]]))
        painter.drawRoundedRect(QRectF(0, 1, width, 16), 8, 8)
        painter.setBrush(QColor(self.p["background"]))
        stop = self.stops.index(self.state)
        painter.drawEllipse(QRectF(2 + self.STOP * stop, 3, 12, 12))


#: The keys that do what a click on a card does (each card's PRESS_KEYS,
#: which tells style/tab_order.py that Enter acts on it).
CARD_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space)


def card_key(card: QWidget, event: QKeyEvent, click: Callable[[], None]) -> bool:
    """Do what a click on `card` does if `event` is Enter or Space pressed
    on the card itself, with no modifier: once per press, as a button, as a
    key held down repeats. Whether it was such a key."""
    plain = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
    if not (
        card.hasFocus()
        and event.key() in CARD_KEYS
        and plain == Qt.KeyboardModifier.NoModifier
    ):
        return False
    event.accept()
    if not event.isAutoRepeat():
        click()
    return True


class NewCard(QFrame):
    """A blank card at the end of a list of cards, which makes one more:
    a dashed gilt outline with the kind's icon, faint, and what it makes
    in italics. Tab stops at it, as at any card, and Enter or Space
    click it."""

    #: The keys that do what a click does.
    PRESS_KEYS = CARD_KEYS

    def __init__(
        self,
        words: str,
        concept: str,
        p: Palette,
        on_click: Callable[[], None],
        hint: str = "",
    ) -> None:
        super().__init__()
        self.words = words
        self.on_click = on_click
        self.setObjectName("newCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setProperty(focus_ring.OUTSIDE, True)
        self.setToolTip(hint or words)
        self.setStyleSheet(
            f"QFrame#newCard {{ background:transparent;"
            f" border:1.5px dashed {p['accent']}; border-radius:6px; }}"
            f" QFrame#newCard:hover {{ background:{translucent(p['surface'], 160)}; }}"
            " QFrame#newCard QLabel { background:transparent; border:none; }"
        )
        self.setMinimumHeight(64)
        row = QHBoxLayout(self)
        row.setContentsMargins(M, S, M, S)
        row.setSpacing(S)
        symbol = QLabel()
        symbol.setPixmap(pictures.pixmap(artwork.icon(concept), p["dim"], 28, 2.0))
        row.addWidget(symbol, 0, Qt.AlignmentFlag.AlignVCenter)
        column = QVBoxLayout()
        column.setSpacing(0)
        column.addWidget(text(words, p["label"], serif(VALUE, italic=True)))
        if hint:
            column.addWidget(text(hint, p["dim"], serif(HINT, italic=True), wrap=True))
        row.addLayout(column, 1)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.on_click()
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if not card_key(self, event, self.on_click):
            super().keyPressEvent(event)


class Pips(QWidget):
    """Filled and empty pips, as on a paper sheet."""

    SIZE = 14

    def __init__(self, filled: int, total: int, colour: str) -> None:
        super().__init__()
        self.filled, self.total, self.colour = filled, total, colour
        self.setFixedSize(total * self.SIZE, self.SIZE)
        self.setToolTip(f"{filled} of {total}")

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(self.colour), 1.2))
        for i in range(self.total):
            if i < self.filled:
                painter.setBrush(QColor(self.colour))
            else:
                painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QRectF(i * self.SIZE + 2, 2, 10, 10))
        painter.end()


#: A table row's height, in pixels.
ROW_HEIGHT = 30
#: The widest a table's column (but its stretching one) grows, in pixels.
WIDEST_COLUMN = 320
#: Marks a table's total row (Table.footed), for RuledRows to rule it off.
FOOT_ROLE = Qt.ItemDataRole.UserRole + 7


class TallRows(QStyledItemDelegate):
    """Draws cells as usual in rows `height` tall (ROW_HEIGHT unless the
    table's icons need more)."""

    def __init__(self, height: int = ROW_HEIGHT) -> None:
        super().__init__()
        self.height = height

    def sizeHint(
        self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex
    ) -> QSize:
        size = super().sizeHint(option, index)
        size.setHeight(max(size.height(), self.height))
        return size


class XpBarDelegate(TallRows):
    """Draws a cell's XP_BAR data, (fraction, text), as a scribe would: a
    line inked in the mark colour along a dotted rule as far as the
    experience reaches, ending in a rubric lozenge, with the words in
    italic after it."""

    def __init__(self, p: Palette, height: int = ROW_HEIGHT) -> None:
        super().__init__(height)
        self.p = p
        #: How far a bar with an XP_FROM has grown to its new length.
        self.at = 1.0

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        bar = index.data(XP_BAR)
        if bar is None:
            super().paint(painter, option, index)
            return
        fraction, words = bar
        grown_from = index.data(XP_FROM)
        if isinstance(grown_from, float):
            fraction = grown_from + (fraction - grown_from) * self.at
        p = self.p
        cell = QRectF(option.rect).adjusted(8, 0, -8, 0)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(serif(HINT, italic=True))
        room = painter.fontMetrics().horizontalAdvance(words) + 12
        y = cell.center().y()
        start, stop = cell.left(), max(cell.left(), cell.right() - room)
        painter.setPen(QPen(QColor(p["rule"]), 1, Qt.PenStyle.DotLine))
        painter.drawLine(QPointF(start, y), QPointF(stop, y))
        reach = start + (stop - start) * min(max(fraction, 0.0), 1.0)
        if reach > start:
            ink = QPen(QColor(p["mark"]), 2.6)
            ink.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(ink)
            painter.drawLine(QPointF(start, y), QPointF(reach, y))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p["heading"]))
        lozenge = QPainterPath(QPointF(reach, y - 3.2))
        lozenge.lineTo(reach + 3.2, y)
        lozenge.lineTo(reach, y + 3.2)
        lozenge.lineTo(reach - 3.2, y)
        lozenge.closeSubpath()
        painter.drawPath(lozenge)
        painter.setPen(QColor(p["label"]))
        painter.drawText(
            QRectF(cell.right() - room + 8, cell.top(), room, cell.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            words,
        )
        painter.restore()


class Spread(QObject):
    """How far the gold wash has spread across a table's newly chosen row
    (0 to 1, from the left), its leaf showing once the wash is most of the
    way. Other chosen rows are washed in full."""

    #: How far the wash spreads before the leaf begins to show.
    LEAF = 0.6

    def __init__(self, view: QAbstractItemView) -> None:
        super().__init__(view)
        self.view = view
        self.chosen = QPersistentModelIndex()
        self.at = 1.0

    def reach(self, index: QModelIndex | QPersistentModelIndex) -> float:
        current = self.view.currentIndex()
        if index.row() != current.row() or index.parent() != current.parent():
            return 1.0
        chosen = QPersistentModelIndex(current.siblingAtColumn(0))
        if chosen != self.chosen:
            self.chosen = chosen
            motion.tween(self, self._spread, motion.QUICK, name="spread")
        return self.at

    def _spread(self, value: float) -> None:
        self.at = value
        self.view.viewport().update()


class RuledRows(QStyledItemDelegate):
    """A table's own delegate (`inner`) with the table ruled as a ledger:
    a hairline under every row and a gilt double rule under a heading,
    the chosen row in a gold wash fading to the right with a leaf in the
    margin before it, and no fill of the platform's own. With a `margin`
    (a table chosen by the row), the first column keeps room for the
    leaf. It belongs to `view`, and goes when the view does."""

    #: The first column's margin, which the chosen row's leaf sits in.
    MARGIN = 14

    def __init__(
        self,
        inner: QStyledItemDelegate,
        p: Palette,
        view: QAbstractItemView,
        *,
        margin: bool = True,
        spread: Spread | None = None,
    ) -> None:
        super().__init__(view)
        if type(inner) is QStyledItemDelegate:
            # Qt's own default, which the view owns and deletes with
            # itself: one of ours instead, which goes with this one, so no
            # wrapper outlives it for a later view to be handed back.
            inner = QStyledItemDelegate(self)
        self.inner, self.p, self.spread = inner, p, spread
        self.margin = self.MARGIN if margin else 0

    def sizeHint(
        self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex
    ) -> QSize:
        size = self.inner.sizeHint(option, index)
        if index.column() == 0:
            size.setWidth(size.width() + self.margin)
        return size

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        p, rect = self.p, QRectF(option.rect)
        state = option.state
        chosen = bool(state & QStyle.StateFlag.State_Selected)
        under = bool(state & QStyle.StateFlag.State_MouseOver)
        heading = not index.flags() & Qt.ItemFlag.ItemIsSelectable
        view = option.widget
        width = view.viewport().width() if isinstance(view, QAbstractItemView) else 0
        reach = 1.0
        if chosen and not heading and self.spread is not None:
            reach = self.spread.reach(index)
        if (chosen or under) and not heading:
            alpha = WASH if chosen else HOVER_WASH
            washed = rect.intersected(
                QRectF(0, rect.top(), max(width, 1) * reach, rect.height())
            )
            painter.fillRect(washed, gilding.wash(p, 0, max(width, 1), alpha))
        plain = QStyleOptionViewItem(option)
        plain.state &= ~(
            QStyle.StateFlag.State_Selected
            | QStyle.StateFlag.State_HasFocus
            | QStyle.StateFlag.State_MouseOver
        )
        if index.column() == 0 and not heading:
            plain.rect = option.rect.adjusted(self.margin, 0, 0, 0)
        self.inner.paint(painter, plain, index)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        leaf = (reach - Spread.LEAF) / (1 - Spread.LEAF)
        if chosen and self.margin and index.column() == 0 and not heading and leaf > 0:
            painter.setOpacity(leaf)
            gilding.margin_leaf(
                painter, rect.left() + 7, rect.center().y(), p["heading"]
            )
            painter.setOpacity(1.0)
        if index.data(FOOT_ROLE):
            # A total: a double rule above it, as a ledger closes a column.
            painter.setPen(QPen(QColor(p["accent"]), 0.9))
            for top in (rect.top() + 0.5, rect.top() + 3.5):
                painter.drawLine(
                    QPointF(rect.left(), top), QPointF(rect.right() + 1, top)
                )
        y = rect.bottom() + 0.5
        painter.setPen(QPen(shade(p["rule"], 170), 0.8))
        painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right() + 1, y))
        if heading:
            painter.setPen(QPen(shade(p["accent"], 200), 0.8))
            painter.drawLine(
                QPointF(rect.left(), y - 2.5), QPointF(rect.right() + 1, y - 2.5)
            )
        painter.restore()


class TitledRows(QStyledItemDelegate):
    """A list's rows as a ledger's two columns: what comes before a row's
    first ": " in rubric, the rest ruled up beside it in ink. A list whose
    rows aren't all written so shows them whole. Wrap in RuledRows."""

    SEPARATOR = ": "
    #: The gap between the two columns, the height added to a row, and the
    #: space left at each side of one.
    GAP, AIR, SIDE = 14, 8, 2

    def __init__(self, view: QAbstractItemView, p: Palette) -> None:
        super().__init__(view)
        self.p = p
        #: Where the second column starts: 0 while the rows have no titles.
        self.column = 0

    def measure(self, rows: list[str]) -> None:
        """Set the second column from `rows`, as they are about to show."""
        self.column = 0
        if rows and all(self.SEPARATOR in row for row in rows):
            metrics = QFontMetrics(serif(VALUE, bold=True))
            self.column = self.GAP + max(
                metrics.horizontalAdvance(row.partition(self.SEPARATOR)[0])
                for row in rows
            )

    #: How a row's words are set: from the top, wrapping to the list's width.
    FLAGS = int(
        Qt.AlignmentFlag.AlignLeft
        | Qt.AlignmentFlag.AlignTop
        | Qt.TextFlag.TextWordWrap
    )

    def column_for(self, width: int) -> int:
        """Where the second column starts in a list `width` wide: 0, each row
        whole, where the titles would take more than half of it."""
        return self.column if self.column <= width // 2 else 0

    def _flags(self, words: str, room: int) -> int:
        """FLAGS, breaking inside words too where one is wider than `room`."""
        metrics = QFontMetrics(serif(VALUE))
        if any(metrics.horizontalAdvance(word) > room for word in words.split()):
            return self.FLAGS | int(Qt.TextFlag.TextWrapAnywhere)
        return self.FLAGS

    def sizeHint(
        self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex
    ) -> QSize:
        size = super().sizeHint(option, index)
        metrics = QFontMetrics(serif(VALUE))
        view = self.parent()
        # A list not yet on screen has no width to wrap to.
        if not isinstance(view, QAbstractItemView) or not view.isVisible():
            return QSize(size.width(), metrics.height() + self.AIR)
        width = view.viewport().width()
        words = str(index.data())
        room = width - 2 * self.SIDE
        if column := self.column_for(width):
            words = words.partition(self.SEPARATOR)[2]
            room -= column
        room = max(1, room)
        wrapped = metrics.boundingRect(
            QRect(0, 0, room, 100_000), self._flags(words, room), words
        )
        return QSize(width, max(metrics.height(), wrapped.height()) + self.AIR)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        words = str(index.data())
        rect = option.rect.adjusted(self.SIDE, self.AIR // 2, -self.SIDE, 0)
        column = self.column_for(option.rect.width())
        painter.save()
        painter.setFont(serif(VALUE))
        painter.setPen(QColor(self.p["foreground"]))
        if column:
            title, _, rest = words.partition(self.SEPARATOR)
            beside = rect.adjusted(column, 0, 0, 0)
            painter.drawText(beside, self._flags(rest, beside.width()), rest)
            painter.setFont(serif(VALUE, bold=True))
            painter.setPen(QColor(self.p["heading"]))
            words = title
        painter.drawText(rect, self._flags(words, rect.width()), words)
        painter.restore()


class InkingIn(QWidget):
    """Laid over the inspector while a new item inks in: the bare leaf,
    fading away to show the words on it (for the first part of `at`, 0
    to 1), and a band of light crossing the gilt from left to right. It
    takes no clicks."""

    def __init__(self, inspector: QWidget, p: Palette) -> None:
        super().__init__(inspector)
        self.p, self.at = p, 1.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        rect = QRectF(self.rect())
        bare = 1 - min(1.0, self.at * 1.5)
        if bare > 0:
            painter.setOpacity(bare)
            gilding.gilt_leaf(painter, rect, self.p)
            painter.setOpacity(1.0)
        gilding.sheen(painter, rect, self.at)
        painter.end()


#: Where the inspector's text starts, from its left and right edges.
INSPECTOR_MARGIN = 26
#: The setting that remembers the inspector folded away.
INSPECTOR_FOLDED = "inspector_pane_collapsed"


class Inspector(QFrame):
    """The panel beside every chapter that shows what was last chosen: a
    symbol, a title, a line under it and the details (app markup) in the
    serif, on a gilt leaf (gilding.gilt_leaf). A new item inks in."""

    #: How far a new item's title drifts up as it inks in, in pixels.
    DRIFT = 4

    #: Told each time an item is shown (show_item), so what was chosen
    #: before can let go of its outline.
    shown = Signal()

    def __init__(self, p: Palette) -> None:
        super().__init__()
        self.p = p
        self.setObjectName("inspector")
        self.setStyleSheet(
            "QFrame#inspector { background:transparent; border:none; }"
            " QFrame#inspector QLabel { background:transparent; }"
        )
        lift(self, p, blur=24, drop=0)
        self.setMinimumWidth(280)
        column = QVBoxLayout(self)
        column.setContentsMargins(INSPECTOR_MARGIN, XL, INSPECTOR_MARGIN, XL)
        top = self.top = QHBoxLayout()
        self.action: QWidget | None = None
        #: The control that folds the Inspector away, on a record's page.
        self.fold: QWidget | None = None
        self.symbol = QLabel()
        top.addWidget(self.symbol)
        self.title = text("", p["heading"], heading_font(HEADING, p), wrap=True)
        self.title.setContentsMargins(0, 0, 0, self.DRIFT)
        top.addWidget(self.title, 1)
        column.addLayout(top)
        self.subtitle = text("", p["label"], serif(HINT, italic=True), wrap=True)
        column.addWidget(self.subtitle)
        column.addWidget(rule(p))
        self.body = QLabel()
        self.body.setFont(serif(VALUE))
        self.body.setTextFormat(Qt.TextFormat.RichText)
        self.body.setWordWrap(True)
        self.body.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        words = QWidget()
        self.under = QVBoxLayout(words)
        self.under.setContentsMargins(0, 0, 0, 0)
        self.under.addWidget(self.body)
        self.under.addStretch(1)
        #: What `show_item` put under the words.
        self.extra: QWidget | None = None
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(words)
        area.setStyleSheet(own_sheet("background:transparent"))
        column.addWidget(area, 1)
        self.ink = InkingIn(self, p)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        gilding.gilt_leaf(painter, QRectF(self.rect()), self.p)
        # A House theme's mark, watermarked faintly at the leaf's foot.
        liveries.look(self.p).inspector_mark(
            painter, QRectF(self.rect()).adjusted(14, 14, -14, -14), self.p
        )
        painter.end()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.ink.setGeometry(self.rect())

    def _ink_in(self) -> None:
        """The new item inks in on the leaf, its title drifting up a few
        pixels, as a sheen of light crosses the gilt."""
        if not self.isVisible():
            return
        ink = self.ink
        ink.setGeometry(self.rect())

        def step(value: float) -> None:
            ink.at = value
            drift = round(self.DRIFT * (1 - min(1.0, value * 1.5)))
            self.title.setContentsMargins(0, drift, 0, self.DRIFT - drift)
            ink.update()

        ink.show()
        ink.raise_()
        motion.tween(ink, step, motion.SLOW, name="ink", done=ink.hide)

    def show_item(
        self,
        title: str,
        subtitle: str,
        markup: str,
        symbol: Symbol = None,
        action: QWidget | None = None,
        extra: QWidget | None = None,
    ) -> None:
        """Show an item: `symbol` is an Art's or House's SVG, drawn small in
        the heading colour, or a picture already drawn (an Ability's mark),
        shown at its own size; `action` goes at the top right (a switch),
        and `extra` under the words (pictures of the choices)."""
        self._ink_in()
        self._drop_extras()
        self.extra = extra
        if extra is not None:
            self.under.insertWidget(1, extra)
        self.action = action
        if action is not None:
            # Left of the fold (set_fold), which stays at the corner.
            at = self.top.count() - (self.fold is not None)
            self.top.insertWidget(at, action, 0, Qt.AlignmentFlag.AlignTop)
        self.title.setText(title)
        self.subtitle.setText(subtitle)
        self.subtitle.setVisible(bool(subtitle))
        self.body.setText(to_html(markup, self.p))
        if symbol is None:
            self.symbol.hide()
        else:
            if isinstance(symbol, Path):
                symbol = pictures.pixmap(symbol, self.p["heading"], 34, 2.0)
            self.symbol.setPixmap(symbol)
            self.symbol.show()
        self.shown.emit()

    def _drop_extras(self) -> None:
        """Take away the last item's switch and pictures."""
        for widget in (self.extra, self.action):
            if widget is not None:
                discard(widget)
        self.extra = self.action = None

    def set_fold(self, button: QWidget) -> None:
        """Put `button` (FoldingPane.fold_button) at the top right corner,
        right of any switch an item brings."""
        self.fold = button
        self.top.addWidget(button, 0, Qt.AlignmentFlag.AlignTop)

    def showing(self, title: str, subtitle: str) -> bool:
        """Whether the item shown has this title and line."""
        return (self.title.text(), self.subtitle.text()) == (title, subtitle)

    def clear(self) -> None:
        """Show nothing, as when the item shown has gone from its list:
        no ink, and nothing told (`shown`), as nothing new is shown."""
        self._drop_extras()
        self.title.setText("")
        self.subtitle.setText("")
        self.subtitle.hide()
        self.body.setText("")
        self.symbol.hide()


class ClickableCard(Card):
    """A card that calls `clicked` when clicked, or when Enter or Space is
    pressed on it, and lights its border under the mouse. Tab stops at it,
    so the focus ring (style/focus_ring.py) shows outside its edge, clear
    of the chosen card's outline. A `flourished` card (a troupe
    covenant's) has a gilt scroll in each corner."""

    #: The keys that do what a click does.
    PRESS_KEYS = CARD_KEYS

    def __init__(
        self,
        p: Palette,
        *,
        pad: int = 12,
        edge: str | None = None,
        flourished: bool = False,
    ) -> None:
        super().__init__(p, pad=pad, edge=edge)
        self.flourished = flourished
        self.clicked: Callable[[], None] = lambda: None
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setProperty(focus_ring.OUTSIDE, True)
        left = f"border-left:4px solid {edge};" if edge else ""
        self.setStyleSheet(
            self.styleSheet()
            + f" QFrame#card:hover {{ border:1px solid {p['mark']}; {left} }}"
        )

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.clicked()
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        # A key a control on the card passed on (a switch ignores Enter)
        # goes on to the window, so its default button takes Enter.
        if not card_key(self, event, lambda: self.clicked()):
            super().keyPressEvent(event)

    def set_chosen(self, chosen: bool) -> None:
        """Outline the card as the row its section's Edit and Delete act
        on."""
        self.chosen = chosen
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        if self.flourished:
            painter = QPainter(self)
            corner_flourishes(
                painter, QRectF(self.rect()).adjusted(1, 1, -1, -1), self.p, 16
            )
            painter.end()
        if getattr(self, "chosen", False):
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor(self.p["heading"]), 2))
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 6, 6)


class RailRows(QStyledItemDelegate):
    """The chapter rail's rows, the chosen chapter's gold wash spreading
    from the left (its border and colour come from the rail's style); a
    switched-off rail lays no wash."""

    def __init__(self, rail: QAbstractItemView, p: Palette) -> None:
        super().__init__(rail)
        self.p, self.spread = p, Spread(rail)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        lit = QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_Enabled
        if option.state & lit == lit:
            rect = QRectF(option.rect)
            reach = self.spread.reach(index)
            washed = QRectF(
                rect.left(), rect.top(), rect.width() * reach, rect.height()
            )
            painter.fillRect(
                washed, gilding.wash(self.p, rect.left(), rect.right(), WASH)
            )
        super().paint(painter, option, index)


#: A widget that shows a list a Find Spot names, and how to choose a
#: record's row in it (offer_rows).
_ROW_CHOOSERS: weakref.WeakKeyDictionary[
    QWidget, tuple[str, Callable[[str], QWidget | None]]
] = weakref.WeakKeyDictionary()


def offer_rows[W: QWidget](
    widget: W, listed: str, choose: Callable[[str], QWidget | None]
) -> W:
    """Let Codex.choose_row choose a row of `widget`, which shows the
    `listed` list (saga_index.BOOKS, DEVICES, SPELLS): `choose` takes a
    record's id, chooses its row as a click would, and returns what to
    bring into view, or None when the record isn't there."""
    _ROW_CHOOSERS[widget] = (listed, choose)
    return widget


def choose_key(view: QTableView, table: Table, key: int | None) -> QWidget | None:
    """Choose the row of a table_view whose key is `key`; the view, or
    None when no row has it."""
    row = next(
        (r for r in range(len(table.rows)) if key is not None and table.key(r) == key),
        None,
    )
    if row is None:
        return None
    view.selectRow(row)
    return view


#: The room between the rail's foot (the season's panel) and the rule
#: beside the rail.
FOOT_GAP = 14


def _row_padding(short: bool) -> int:
    """The padding above and below each of the rail's rows."""
    return XS if short else S


def rail_sheet(p: Palette, padding: int) -> str:
    """The style sheet of a rail of chapters (QListWidget#rail), and of the
    pinned row at its foot, which looks like one of its rows."""
    return (
        "QListWidget#rail { background:transparent; border:none; }"
        f" QListWidget#rail::item {{ padding:{padding}px 6px; color:{p['label']};"
        " border:none; }"
        " QListWidget#rail::item:selected { background:transparent;"
        f" color:{p['heading']}; border-left:3px solid {p['heading']}; }}"
    )


def _rail_list(p: Palette) -> QListWidget:
    """A list drawn as a rail of chapters: the rail, or the pinned row at
    its foot."""
    rows = QListWidget()
    rows.setObjectName("rail")
    rows.setIconSize(QSize(20, 20))
    rows.setFont(serif(VALUE))
    rows.setTextElideMode(Qt.TextElideMode.ElideRight)
    # A long chapter name beside the rail's scroll bar (when the season's
    # panel leaves it too short for every chapter) is cut short, never
    # scrolled sideways.
    rows.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    rows.setItemDelegate(RailRows(rows, p))
    return rows


class Codex(QSplitter):
    """The Codex body every record's page shares: a rail of chapters on
    the left, the chosen chapter in the middle and the inspector, which
    shows whatever was last chosen, on the right; its › folds it to a
    strip (fold.FoldingPane), giving the chapter its room."""

    #: The Codex was resized, its columns laid out again (with
    #: splitterMoved, what a header lined up with them listens to).
    resized = Signal()
    #: The chapter's and inspector's widths when it opens.
    SIZES = (900, 340)
    #: The rail's least and greatest width (rail_width): a label longer
    #: than the greatest is cut short with "…", whole in its tooltip.
    RAIL_LEAST, RAIL_MOST = 180, 240
    #: The chapter's least width: a section's own (about 540) with the
    #: page's margins, so a narrow window (the compact header lets one be
    #: narrower than the full header did) never sets a chapter scrolling
    #: sideways.
    CHAPTER_LEAST = 560

    def __init__(self, p: Palette, summary: Summary) -> None:
        """`summary` is the page's record as the inspector shows it while
        nothing is chosen (page_summary.py)."""
        super().__init__()
        self.p = p
        self.inspector = Inspector(p)
        self.inspector.show_item(summary.title, summary.subtitle, summary.markup())
        #: The inspector, folding to a strip as the Chronicle pane does; as
        #: it was last left on this computer, on every page.
        self.inspector_pane = FoldingPane(p, "Inspector", INSPECTOR_FOLDED)
        self.inspector_pane.set_body(self.inspector)
        self.inspector.set_fold(self.inspector_pane.fold_button)
        self.inspector_pane.restore()
        self.inspector_pane.folded.connect(self._inspector_folded)
        #: The inspector's width while open, given back when it opens again.
        self._open_width = self.SIZES[1]
        self.rail = _rail_list(p)
        #: The row of its own at the rail's foot (pin).
        self.pinned_row: QListWidget | None = None
        #: The rail's row of the chapter the pinned row stands for, hidden
        #: there; None where the row is a command (pin).
        self._pinned_chapter: int | None = None
        #: What a click on the pinned row runs, off its chapter (pin).
        self._pinned_action: Callable[[], None] = lambda: None
        #: The rows are drawn short, for a short window (set_compact).
        self.compact = False
        #: The rows are drawn short, as the full rows would not all fit
        #: above the rail's foot (_fit_rows).
        self._crowded = False
        self._style_rail()
        # The viewport's own resize: the rail's comes before its viewport
        # has its new height.
        self.rail.viewport().installEventFilter(self)
        self.pages = QStackedWidget()
        self.pages.setMinimumWidth(self.CHAPTER_LEAST)
        #: Chapters not drawn yet, by row: built when first turned to.
        self._later: dict[int, Callable[[], QWidget]] = {}
        #: Turning only moves the place, building nothing, until the page
        #: knows the chapter it opens at (settle): a page reopened at its
        #: Diary never builds its first chapter on the way.
        self._held = True
        self.rail.currentRowChanged.connect(self._turn_to)
        self.rail.currentRowChanged.connect(self._turned)
        self.setHandleWidth(1)
        #: The rail, with room at its foot for what the window puts there
        #: (the season's panel: set_foot).
        self.side = QWidget()
        column = self._side = QVBoxLayout(self.side)
        column.setContentsMargins(0, 0, 0, M)
        column.setSpacing(S)
        column.addWidget(self.rail, 1)
        self.foot: QWidget | None = None
        self.addWidget(self.side)
        self.addWidget(self.pages)
        self.addWidget(self.inspector_pane)
        # Folded, never dragged shut: its strip is the way to open it.
        self.setCollapsible(2, not self.inspector_pane.collapsed)
        self.setStretchFactor(1, 1)
        self.fit_rail()
        chapter, inspector = self.SIZES
        self.setSizes(
            [
                self.rail_width(),
                *self._room(chapter, inspector, self.inspector_pane.collapsed),
            ]
        )

    def _room(self, chapter: int, inspector: int, folded: bool) -> tuple[int, int]:
        """The chapter's and the inspector's widths out of the room the two
        share: folded, the chapter takes all but the strip."""
        wanted = self.inspector_pane.folded_width() if folded else self._open_width
        return max(self.CHAPTER_LEAST, chapter + inspector - wanted), wanted

    def _inspector_folded(self, folded: bool) -> None:
        """Folded, the chapter takes the inspector's room; opened again,
        the inspector takes the width it had back from the chapter."""
        rail, chapter, inspector = self.sizes()
        if folded:  # dragged shut first, it opens at its usual width
            self._open_width = inspector or self.SIZES[1]
        self.setCollapsible(2, not folded)
        self.setSizes([rail, *self._room(chapter, inspector, folded)])

    def add(
        self,
        name: str,
        icon: str | QIcon,
        page: QWidget | Callable[[], QWidget],
        part: str = "",
    ) -> None:
        """Add a chapter, with its `icon` (a concept, artwork.ICON_NAMES,
        or an icon drawn already, as a worksheet step's state); the first
        one added is shown. A chapter given as a function that builds it
        is built only when first on show (settle, chapter), so a page
        opening draws one chapter, not all of them. `part` is the chapter's id where only
        the storyguide may read it (viewing.STORYGUIDE_ONLY): left out
        for anyone else."""
        if part and not viewing.reads(part=part):
            if isinstance(page, QWidget):
                page.deleteLater()
            return
        if not isinstance(page, QWidget):
            self._later[self.pages.count()] = page
            page = QWidget()
        self.pages.addWidget(page)
        drawn = (
            icon
            if isinstance(icon, QIcon)
            else pictures.icon(icon, self.p["label"], 20)
        )
        QListWidgetItem(drawn, name, self.rail)
        if self.rail.count() == 1:
            self.rail.setCurrentRow(0)
        self.fit_rail()
        self._fit_rows()

    def _label_width(self, row: int) -> int:
        """The width the rail's row `row` needs to show its whole label:
        its icon, label and padding, the chosen row's mark and the rule's
        clearance (FOOT_GAP), which is where the scroll bar goes when the
        rail scrolls, so a label that fits fits beside it too."""
        return self.rail.sizeHintForIndex(self.rail.model().index(row, 0)).width() + (
            FOOT_GAP
        )

    def rail_width(self) -> int:
        """The rail's width: its longest label's (or its foot's, the
        Advance Season panel, if wider), never under RAIL_LEAST nor past
        RAIL_MOST. The rail, the side under it and a header lined up with
        the Codex (sheet_header.HeaderGrid) all take this."""
        widths = [self._label_width(row) for row in range(self.rail.count())]
        if self.foot is not None:
            widths.append(self.foot.minimumSizeHint().width() + FOOT_GAP)
        return max(self.RAIL_LEAST, min(self.RAIL_MOST, max(widths, default=0)))

    def fit_rail(self) -> None:
        """Set the rail to rail_width, each label cut short past it
        showing the whole of it as its tooltip; again whenever a label or
        the foot changes. A header lined up with the rail follows it
        (resized)."""
        width = self.rail_width()
        for row in range(self.rail.count()):
            item = self.rail.item(row)
            item.setToolTip(item.text() if self._label_width(row) > width else "")
        if self.side.minimumWidth() != width:
            self.side.setFixedWidth(width)
            self.resized.emit()

    def short_rows(self) -> bool:
        """Whether the rail's rows are drawn short: on a short window, or
        where the full rows would not all fit above the rail's foot."""
        return self.compact or self._crowded

    def _fit_rows(self) -> None:
        """Draw the rows short while the full rows would not all fit in
        the rail, so every chapter shows above its foot when it can."""
        rail = self.rail
        rows = [row for row in range(rail.count()) if not rail.isRowHidden(row)]
        full = sum(rail.sizeHintForRow(row) for row in rows)
        # Each row as tall as it would be with the full padding.
        grow = _row_padding(short=False) - _row_padding(self.short_rows())
        full += 2 * grow * len(rows)
        if self.pinned_row is not None:
            # The pinned row at full height too: it is drawn short with the
            # rail's, so its room would come and go with theirs.
            full += 2 * grow
        crowded = full > rail.viewport().height()
        if crowded != self._crowded:
            self._crowded = crowded
            self._style_rail()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Resize and watched is self.rail.viewport():
            self._fit_rows()
        if (
            watched is self.pinned_row
            and isinstance(event, QKeyEvent)
            and event.type() == QEvent.Type.KeyPress
            and event.key() in CARD_KEYS
        ):
            # Enter or Space on the pinned row does what a click does.
            self._pinned_clicked()
            return True
        return super().eventFilter(watched, event)

    def _style_rail(self) -> None:
        """The rail's look: its rows' padding, shorter when short_rows."""
        padding = _row_padding(self.short_rows())
        self.rail.setStyleSheet(rail_sheet(self.p, padding))
        pinned = self.pinned_row
        if pinned is not None:
            # As tall as one of the rail's rows, short or full.
            pinned.setStyleSheet(rail_sheet(self.p, padding))
            pinned.setFixedHeight(pinned.sizeHintForRow(0) + 2 * pinned.frameWidth())

    def set_compact(self, compact: bool) -> None:
        """Draw the rail's rows short (a short window, so every chapter
        shows) or at full height."""
        if compact == self.compact:
            return
        self.compact = compact
        self._style_rail()
        self._fit_rows()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.resized.emit()

    def pin(self, name: str, icon: str, action: Callable[[], None]) -> None:
        """A row of its own at the rail's foot, under a thin rule and above
        what set_foot puts there, drawn as the rail's rows are. Where the
        page has a chapter called `name`, the row is that chapter, moved
        from the rail to its foot: lit while it is on show, and turning to
        it when clicked. Elsewhere a click, Enter or Space runs `action`,
        and the row is never lit. Once a page."""
        if self.pinned_row is not None:
            return
        row = self.pinned_row = _rail_list(self.p)
        row.setAccessibleName(name)
        row.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        QListWidgetItem(pictures.icon(icon, self.p["label"], 20), name, row)
        chapters = self.chapters()
        if name in chapters:
            self._pinned_chapter = chapters.index(name)
            self.rail.setRowHidden(self._pinned_chapter, True)
            self.rail.currentRowChanged.connect(self._light_pinned)
            self._light_pinned(self.rail.currentRow())
        self._pinned_action = action
        row.clicked.connect(lambda _index: self._pinned_clicked())
        row.installEventFilter(self)
        part = QWidget()
        column = QVBoxLayout(part)
        # Clear of the rule beside the rail, as the season's panel is.
        column.setContentsMargins(0, 0, FOOT_GAP, 0)
        column.setSpacing(XS)
        column.addWidget(rule(self.p))
        column.addWidget(row)
        self._side.insertWidget(1, part)
        self._style_rail()
        self._fit_rows()

    def _light_pinned(self, row: int) -> None:
        """Light the pinned row while its chapter is on show."""
        pinned = self.pinned_row
        if pinned is None:
            return
        if row == self._pinned_chapter:
            pinned.setCurrentRow(0)
        else:
            pinned.clearSelection()

    def _pinned_clicked(self) -> None:
        """The pinned row clicked: turn to its chapter (nothing, if on show
        already), or run its command."""
        if self._pinned_chapter is not None:
            self.rail.setCurrentRow(self._pinned_chapter)
            return
        if self.pinned_row is not None:
            self.pinned_row.clearSelection()
        self._pinned_action()

    def set_foot(self, widget: QWidget) -> None:
        """Put `widget` at the foot of the rail, in place of any there."""
        column = self._side
        if self.foot is not None:
            # Deleting it takes it out of its row.
            self.foot.deleteLater()
        self.foot = widget
        # Clear of the rule beside the rail, as the chapters' text is.
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, FOOT_GAP, 0)
        row.addWidget(widget)
        column.addLayout(row)
        self.fit_rail()

    def chapter(self, row: int) -> QWidget:
        """The chapter at `row`, built if it was not yet: once, unless its
        builder fails, when it is tried again next time. Built where the
        page stood, it is on show if the page was."""
        build = self._later.get(row)
        page = self.pages.widget(row)
        assert page is not None
        if build is None:
            return page
        built = build()
        del self._later[row]
        on_show = self.pages.currentWidget() is page
        self.pages.insertWidget(row, built)
        self.pages.removeWidget(page)
        if on_show:
            self.pages.setCurrentWidget(built)
        page.deleteLater()
        return built

    def settle(self) -> None:
        """Build the chapter on show, now that the page has the one it
        opens at; from now on a chapter is built when turned to. Opening a
        chapter or showing the page settles it too."""
        if not self._held:
            return
        self._held = False
        row = self.rail.currentRow()
        if row >= 0:
            self.chapter(row)

    def showEvent(self, event: QShowEvent) -> None:
        self.settle()
        super().showEvent(event)

    def _turn_to(self, row: int) -> None:
        if self._held:
            # Only the place: the chapter is built when the page settles.
            self.pages.setCurrentIndex(row)
            return

        def turn() -> QWidget | None:
            page = self.chapter(row) if row >= 0 else None
            self.pages.setCurrentIndex(row)
            return page

        motion.turn_page(self.pages, turn)

    def _turned(self, row: int) -> None:
        """A page turned for the chapter chosen (the chest opened for the
        Inventory), once the page is on show."""
        if self.isVisible() and row >= 0:
            name = self.rail.item(row).text()
            sounds.play("chest" if name == "Inventory" else "page")

    def chapters(self) -> list[str]:
        return [self.rail.item(i).text() for i in range(self.rail.count())]

    def tab_parts(self) -> list[QWidget]:
        """Where Tab goes first on a record's page, in order: the rail
        (with what is at its foot), the chapter on show, the inspector
        (or its strip, folded)."""
        return [self.side, self.pages, self.inspector_pane]

    def choose_row(self, listed: str, record_id: str) -> bool:
        """Choose `record_id`'s row of the `listed` list on the chapter on
        show (offer_rows), and scroll it into view; False when the
        chapter hasn't it."""
        row = self.rail.currentRow()
        if row < 0:
            return False
        chapter = self.chapter(row)
        for widget in (chapter, *chapter.findChildren(QWidget)):
            offered = _ROW_CHOOSERS.get(widget)
            if offered is None or offered[0] != listed:
                continue
            shown = offered[1](record_id)
            if shown is None:
                continue
            scroll = shown.parentWidget()
            while scroll is not None and not isinstance(scroll, QScrollArea):
                scroll = None if scroll is chapter else scroll.parentWidget()
            if scroll is not None:
                scroll.ensureWidgetVisible(shown)
            return True
        return False

    def open_chapter(self, name: str) -> None:
        """Turn to `name`; on a page not yet settled, it is the chapter the
        page opens at, built now (settle)."""
        self.rail.setCurrentRow(self.chapters().index(name))
        self.settle()

    def inspect(
        self,
        title: str,
        subtitle: str,
        markup: str,
        symbol: Symbol = None,
        action: QWidget | None = None,
        extra: QWidget | None = None,
    ) -> None:
        self.inspector.show_item(title, subtitle, markup, symbol, action, extra)
        if self.inspector_pane.collapsed:  # shown while folded: say so
            self.inspector_pane.pulse()


def table_style(view: QAbstractItemView, p: Palette) -> None:
    """Rule `view` as a ledger: no box, fill or stripes; the column titles
    in small capitals over a gilt double rule; and its delegates wrapped
    in RuledRows, so the rows are ruled and the chosen one washed in gold.
    Called after the view's own delegates are set."""
    view.setAlternatingRowColors(False)
    view.setMouseTracking(True)
    view.setStyleSheet(
        "QAbstractItemView { background:transparent; border:none; outline:0;"
        f" selection-background-color:transparent; selection-color:{p['foreground']}; }}"
        " QHeaderView { background:transparent; border:none; }"
        f" QHeaderView::section {{ background:transparent; color:{p['label']};"
        " border:none; padding:4px 6px; }"
        f" QHeaderView::section:horizontal {{ border-bottom:3px double {p['accent']}; }}"
        " QHeaderView::section:vertical { font-weight:600; }"
        " QTableCornerButton::section { background:transparent; border:none; }"
    )
    for header in (
        getattr(view, "horizontalHeader", None),
        getattr(view, "header", None),
    ):
        if header is not None:
            header().setFont(serif(LABEL, caps=True))
    # A table chosen by the row keeps a margin for the chosen row's leaf.
    margin = view.selectionBehavior() == QAbstractItemView.SelectionBehavior.SelectRows
    inner = view.itemDelegate()
    assert isinstance(inner, QStyledItemDelegate)
    spread = Spread(view)
    view.setItemDelegate(RuledRows(inner, p, view, margin=margin, spread=spread))
    model = view.model()
    # A list has one column, and no delegates of its own to wrap.
    wrapped = model is not None and not isinstance(view, QListView)
    for column in range(model.columnCount() if wrapped else 0):
        own = view.itemDelegateForColumn(column)
        if isinstance(own, QStyledItemDelegate) and not isinstance(own, RuledRows):
            view.setItemDelegateForColumn(
                column, RuledRows(own, p, view, margin=margin, spread=spread)
            )


#: The heat (0 coolest, 1 hottest) above which an arts matrix total is
#: set in bold.
HOT = 0.55


def arts_heat_grid(
    totals: dict[tuple[str, str], int],
    p: Palette,
    on_choose: Callable[[Technique, ArtForm], None],
    marks: Mapping[tuple[str, str], str] | None = None,
) -> QTableView:
    """A total for every Technique (down) and Form (across) as a heat map,
    the higher the deeper its colour; choosing a cell calls `on_choose`
    with its Technique and Form. A cell's mark in `marks` (a Casting
    Score's "½") follows its total. The Casting Scores and the Lab Totals."""
    marked = marks or {}
    values = list(totals.values())
    low, high = min(values), max(values)
    model = QStandardItemModel(len(TECHNIQUES), len(FORMS))
    for column, form in enumerate(FORMS):
        head = QStandardItem(ART_ABBREVIATIONS[form])
        head.setIcon(
            QIcon(pictures.pixmap(artwork.art_symbol(form), p["foreground"], 20, 2.0))
        )
        head.setToolTip(form)
        model.setHorizontalHeaderItem(column, head)
    for row, technique in enumerate(TECHNIQUES):
        head = QStandardItem(technique)
        head.setIcon(
            QIcon(
                pictures.pixmap(artwork.art_symbol(technique), p["foreground"], 20, 2.0)
            )
        )
        model.setVerticalHeaderItem(row, head)
        for column, form in enumerate(FORMS):
            total = totals[technique, form]
            heat = (total - low) / max(high - low, 1)
            mark = marked.get((technique, form), "")
            cell = QStandardItem(f"{total}{mark}")
            cell.setEditable(False)
            cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            fill = mix(p["surface"], p["primary"], 0.08 + 0.62 * heat)
            cell.setBackground(QBrush(fill))
            cell.setForeground(QBrush(QColor(words_on(fill.name(), p))))
            font = data_font(DATA)
            font.setBold(heat > HOT)
            cell.setFont(font)
            cell.setToolTip(f"{technique} {form}: {total}{mark}")
            model.setItem(row, column, cell)
    view = QTableView()
    view.setModel(model)
    view.setIconSize(QSize(20, 20))
    view.setShowGrid(False)
    view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    view.verticalHeader().setDefaultSectionSize(34)
    view.verticalHeader().setFont(serif(VALUE, italic=True))
    table_style(view, p)
    view.setFixedHeight(
        34 * len(TECHNIQUES) + view.horizontalHeader().sizeHint().height() + 4
    )
    view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    view.clicked.connect(
        lambda index: on_choose(TECHNIQUES[index.row()], FORMS[index.column()])
    )
    return view


def cells_table(
    columns: list[str],
    rows: list[list[str]],
    p: Palette,
    on_choose: Callable[[int], None],
) -> QTableView:
    """Rows of plain cells under their column titles (see table_view)."""
    return table_view(Table(columns, rows), p, on_choose)


def _numeric(words: str) -> bool:
    return words.lstrip("+-").isdigit() or words in ("", "-")


def _table_model(table: Table, p: Palette) -> QStandardItemModel:
    """table_view's cells: each in its markup's style, the numbers
    centred, the headings in rubric."""
    columns, rows = table.columns, table.rows

    def words(cell: str) -> tuple[str, str | None, bool, bool]:
        return cell_style(cell, p) if table.markup else (cell, None, False, False)

    def cell_of(row: list[str], c: int) -> str:
        return row[c] if c < len(row) else ""

    body = [row for r, row in enumerate(rows) if table.key(r) is not None]
    numeric = [
        bool(body) and all(_numeric(words(cell_of(row, c))[0]) for row in body)
        for c in range(len(columns))
    ]
    model = QStandardItemModel(len(rows), len(columns))
    for c, title in enumerate(columns):
        head = QStandardItem(title)
        if not numeric[c]:
            head.setTextAlignment(
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            )
        model.setHorizontalHeaderItem(c, head)
    for r, row in enumerate(rows):
        heading = table.key(r) is None
        for c in range(len(columns)):
            shown, colour, bold, italic = words(cell_of(row, c))
            cell = QStandardItem(shown)
            cell.setEditable(False)
            font = serif(VALUE) if c == 0 else data_font(DATA)
            font.setBold(bold or heading)
            font.setItalic(italic)
            font.setStrikeOut(table.markup and struck(cell_of(row, c)))
            cell.setFont(font)
            if table.footed and r == len(rows) - 1:
                cell.setData(True, FOOT_ROLE)
            if colour is not None:
                cell.setForeground(QBrush(QColor(colour)))
            if heading:
                cell.setFlags(Qt.ItemFlag.ItemIsEnabled)
                cell.setForeground(QBrush(QColor(colour or p["heading"])))
            if numeric[c] and not (heading and c == 0):
                # A heading row's numbers (a total) sit under their column
                # too; its first cell, which may span the row, stays left.
                cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            elif not heading and columns[c] == "Art" and shown.title() in ARTS:
                cell.setIcon(art_icon(shown.title(), p))
            elif (
                not heading
                and columns[c] == "Gild"
                and (tree := gild_tree(shown)) is not None
            ):
                cell.setIcon(QIcon(marks.gild_pixmap(tree, p["foreground"], 18)))
            model.setItem(r, c, cell)
    return model


def art_icon(art: str, p: Palette) -> QIcon:
    """An Art's symbol, the size of a table's text."""
    return QIcon(pictures.pixmap(artwork.art_symbol(art), p["foreground"], 18, 2.0))


def table_view(
    table: Table,
    p: Palette,
    on_choose: Callable[[int], None],
    on_open: Callable[[int], None] | None = None,
) -> QTableView:
    """The core's table, every row shown (the chapter scrolls, not the
    table); choosing a row calls `on_choose` with its key, and
    double-clicking one `on_open` (editing.opener: open what it names). The first
    column is set in the serif and the table's `stretch` column takes the
    spare room; a column of numbers is centred, the others start at the
    left, and an Art column shows each Art's symbol (a Gild column, each
    gild's). A markup cell takes
    its tags' colour, bold and italics; a heading row is bold in rubric
    colour, its first cell across the row when it has no others, and
    can't be chosen."""
    rows = table.rows
    view = QTableView()
    view.setModel(_table_model(table, p))
    for r, row in enumerate(rows):
        if table.key(r) is None and not any(row[1:]):
            view.setSpan(r, 0, 1, len(table.columns))
    view.verticalHeader().hide()
    view.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
    view.setShowGrid(False)
    view.setAlternatingRowColors(True)
    view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    header = view.horizontalHeader()
    table_style(view, p)
    # Each column as wide as its words, up to a cap, so one long cell (a
    # gild's whole membership) can't push the table past its page: what
    # is cut ends in an ellipsis, and the inspector shows the row in full.
    header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    view.setTextElideMode(Qt.TextElideMode.ElideRight)
    view.resizeColumnsToContents()
    for column in range(len(table.columns)):
        if column != table.stretch and view.columnWidth(column) > WIDEST_COLUMN:
            view.setColumnWidth(column, WIDEST_COLUMN)
    header.setSectionResizeMode(table.stretch, QHeaderView.ResizeMode.Stretch)
    rows_height = (
        max(len(rows), 1) * ROW_HEIGHT
        + header.sizeHint().height()
        + 2 * view.frameWidth()
        + 2
    )
    view.setFixedHeight(rows_height)
    view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def make_room(_least: int, most: int) -> None:
        # A table wider than its page scrolls sideways: its scroll bar
        # takes room of its own instead of hiding the last row.
        scroll_bar = view.horizontalScrollBar()
        view.setFixedHeight(
            rows_height + (scroll_bar.sizeHint().height() if most else 0)
        )

    view.horizontalScrollBar().rangeChanged.connect(make_room)

    def chosen(current: QModelIndex, _previous: QModelIndex) -> None:
        key = table.key(current.row()) if current.isValid() else None
        if key is not None:
            on_choose(key)

    view.selectionModel().currentRowChanged.connect(chosen)
    if on_open is not None:
        opened = on_open

        def double_clicked(index: QModelIndex) -> None:
            key = table.key(index.row()) if index.isValid() else None
            if key is not None:
                opened(key)

        view.doubleClicked.connect(double_clicked)
    return view


#: The room an open drop-down list keeps beside its longest value, for its
#: scroll bar and margins, so that value is read whole.
LIST_ROOM = 24


class WholeListCombo(QComboBox):
    """A drop-down whose open list is as wide as its longest value, however
    narrow the box: a value told apart from another of its name only at
    its end ("Covenant: Fengheld (2)") is read whole there. Measured as it
    opens, in the font the list is drawn in then."""

    def showPopup(self) -> None:
        _widen_list(self)
        super().showPopup()


def _widen_list(combo: QComboBox) -> None:
    view = combo.view()
    view.setMinimumWidth(view.sizeHintForColumn(0) + LIST_ROOM)


class NarrowCombo(QComboBox):
    """A drop-down `minimumContentsLength` letters wide however long its
    values, sized as Qt's AdjustToMinimumContentsLengthWithIcon sizes one,
    without that policy: it restarts a 20 ms timer whenever it or its items
    change, and Windows grants a program only 16 such timers at once. With
    `whole_list`, its open list is as wide as its longest value. One class,
    not a mix-in with WholeListCombo: PySide can't paint on a widget whose
    class has two Python QComboBox bases."""

    #: Qt's own sums for that policy's size (QComboBoxPrivate::recomputeSizeHint).
    ICON_GAP, LEAST_LINE, LINE_PAD = 4, 14, 2

    def __init__(self, whole_list: bool = True) -> None:
        super().__init__()
        self.whole_list = whole_list

    def showPopup(self) -> None:
        if self.whole_list:
            _widen_list(self)
        super().showPopup()

    def sizeHint(self) -> QSize:
        return self._narrowed()

    def minimumSizeHint(self) -> QSize:
        return self._narrowed()

    def setMinimumContentsLength(self, characters: int) -> None:
        super().setMinimumContentsLength(characters)
        self.updateGeometry()

    def _narrowed(self) -> QSize:
        icon = self.iconSize()
        chars = self.minimumContentsLength()
        letter = self.fontMetrics().horizontalAdvance("X")
        wide = chars * letter + icon.width() + self.ICON_GAP if chars else -1
        line = math.ceil(QFontMetricsF(self.font()).height())
        tall = max(line, self.LEAST_LINE, icon.height()) + self.LINE_PAD
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        return self.style().sizeFromContents(
            QStyle.ContentsType.CT_ComboBox, option, QSize(wide, tall), self
        )


def narrow_choice(chars: int = 0, *, whole_list: bool = True) -> NarrowCombo:
    """A drop-down `chars` letters wide, cutting a longer value short in
    the box; with `whole_list`, its open list shows each value whole."""
    combo = NarrowCombo(whole_list)
    combo.setMinimumContentsLength(chars)
    return combo


def filter_choice(blank: str, options: Sequence[tuple[str, object]]) -> QComboBox:
    """A filter's drop-down: `blank` (no filter) first, then `options` as
    (label, value), as wide as `blank` however long a value, its open list
    showing each whole."""
    combo = narrow_choice(len(blank))
    combo.addItem(blank, None)
    for label, value in options:
        combo.addItem(label, value)
    return combo


def level_box(
    prefix: str, lowest: int = LOWEST_LEVEL, highest: int = HIGHEST_LEVEL, step: int = 5
) -> QSpinBox:
    """A filter's level (or year), from `lowest` to `highest` by `step`:
    one step below `lowest` (shown "`prefix`: any") for none, so stepping
    up from any lands on `lowest` (a spell level: -5 for any, then 0, 5,
    10)."""
    spin = QSpinBox()
    spin.setRange(lowest - step, highest)
    spin.setSingleStep(step)
    spin.setValue(spin.minimum())
    spin.setSpecialValueText(f"{prefix}: any")
    spin.setPrefix(f"{prefix}: ")
    return spin


def ledger_table(columns: list[str], p: Palette) -> QTableWidget:
    """A ledger whose rows are refilled as data changes (fill_ledger) and
    chosen one at a time by id (ledger_choice): its names in the book face
    and its figures in the data face, as a table_view's. The core's fixed
    tables are table_view's instead."""
    table = QTableWidget(0, len(columns))
    table.setHorizontalHeaderLabels(columns)
    table.verticalHeader().hide()
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    # The columns share the window's width and a long entry wraps, so a
    # narrow window never scrolls sideways.
    table.setWordWrap(True)
    table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    table.setFont(data_font(DATA))
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    table_style(table, p)
    return table


def fill_ledger(table: QTableWidget, rows: list[tuple[str, list[str]]]) -> None:
    """Put `rows` (an id, then each column's words) in `table`, keeping the
    chosen row chosen when it is still there, else choosing the first. The
    first column names the row, in the book face; the rest are figures."""
    chosen = ledger_choice(table)
    table.setRowCount(len(rows))
    for row, (row_id, cells) in enumerate(rows):
        for column, words in enumerate(cells):
            item = QTableWidgetItem(words)
            item.setData(Qt.ItemDataRole.UserRole, row_id)
            if column == 0:
                item.setFont(serif(VALUE))
            table.setItem(row, column, item)
    ids = [row_id for row_id, _ in rows]
    if ids:
        table.selectRow(ids.index(chosen) if chosen in ids else 0)


def ledger_choice(table: QTableWidget) -> str | None:
    """The id of the row chosen, if any."""
    row = table.currentRow()
    item = table.item(row, 0) if row >= 0 else None
    return None if item is None else str(item.data(Qt.ItemDataRole.UserRole))
