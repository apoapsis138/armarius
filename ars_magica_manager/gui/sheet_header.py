"""The top of a sheet with Characteristics (a character's, a familiar's or
a creature's): the Characteristic cards, and the grid the header is laid
out on so that it lines up with the Codex below.

The header has three tracks, the Codex's columns: over the rail the
portrait (or a symbol in its frame), the height of the whole header; over
the chapter the name and state, with the cards under them; over the
inspector the cards' Edit button and the bookmark, the name's row running
on above them.
The header follows the Codex (SheetHeader.follow): when the window is
resized or the inspector's edge is dragged, the tracks move with it.

How the cards sit is a display choice kept for every sheet in the app's
settings (characteristics_layout): one row of eight, or two rows of four.
Each is a builder in LAYOUTS, picked by the setting's name.

A card, clicked, shows its Characteristic in the page's inspector and
stays outlined until the inspector shows something else.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import QRect, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFontMetrics,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
    QResizeEvent,
)
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLayoutItem,
    QVBoxLayout,
    QWidget,
    QWidgetItem,
)

from .. import artwork, settings
from ..models import Characteristics
from ..sheets import creature as creature_sheet
from . import pictures
from .editing import Chooser, choose_cards
from .style.pieces import PAGE_MARGIN
from .themes import Palette
from .widgets import (
    FOOT_GAP,
    INSPECTOR_MARGIN,
    ClickableCard,
    Codex,
    chip_row,
    clear_layout,
    serif,
    text,
)

#: The Characteristics in the order the cards show them.
CHARACTERISTIC_NAMES = (
    "intelligence",
    "perception",
    "strength",
    "stamina",
    "presence",
    "communication",
    "dexterity",
    "quickness",
)

#: The books' abbreviations of the captions, for a card too narrow for
#: the whole word: a stat block's (sheets/creature.py), with Cunning.
ABBREVIATIONS: dict[str, str] = {
    name.title(): short for short, name in creature_sheet.CHARACTERISTICS
} | {"Cunning": "Cun"}

#: The app setting holding how the cards sit, and its two values.
CHARACTERISTICS_LAYOUT = "characteristics_layout"
ONE_ROW, TWO_ROWS = "one_row", "two_rows"


class Caption(QLabel):
    """A card's caption: the whole word while every caption of its
    `fellows` (the other cards') fits, the books' abbreviation once any
    card is too narrow for its word, so the cards never mix the two."""

    def __init__(
        self, words: str, short: str, colour: str, fellows: list[Caption]
    ) -> None:
        super().__init__()
        self.words, self.short = words, short
        self.fellows = fellows
        fellows.append(self)
        self.setFont(serif(10.5, caps=True))
        self.setStyleSheet(f"color:{colour}; background:transparent;")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setText(words)

    def needs(self) -> int:
        """The width the whole word takes."""
        return self._width(self.words)

    def _width(self, words: str) -> int:
        return QFontMetrics(self.font()).horizontalAdvance(words) + 2

    def sizeHint(self) -> QSize:
        return QSize(self.needs(), super().sizeHint().height())

    def minimumSizeHint(self) -> QSize:
        return QSize(self._width(self.short), super().minimumSizeHint().height())

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        short = any(c.needs() > c.width() for c in self.fellows)
        for caption in self.fellows:
            caption.setText(caption.short if short else caption.words)


#: Shows the Characteristic named (a field of Characteristics) in the
#: page's inspector.
Inspect = Callable[[str], None]


class CharacteristicCards(QWidget):
    """The eight Characteristics as cards, `per_row` to a row, each
    coloured by its sign; `captions` renames some (a creature's Cunning).
    A click shows its Characteristic in the inspector (`inspect`) and
    outlines the card (`chooser`) until the inspector shows something
    else (let_go)."""

    def __init__(
        self,
        ch: Characteristics,
        p: Palette,
        captions: dict[str, str] | None,
        per_row: int,
        inspect: Inspect,
    ) -> None:
        super().__init__()
        self.chooser = Chooser()
        #: True while a card's own Characteristic is being shown.
        self._inspecting = False
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(8)
        fellows: list[Caption] = []
        cards: list[ClickableCard] = []
        for at, name in enumerate(CHARACTERISTIC_NAMES):
            value = getattr(ch, name)
            colour = (
                p["text-success"]
                if value > 0
                else p["text-error"]
                if value < 0
                else p["dim"]
            )
            card = ClickableCard(p, pad=6)
            card.setFixedHeight(64)
            card.column.setSpacing(0)
            number = text(f"{value:+d}" if value else "0", colour, serif(20, bold=True))
            number.setAlignment(Qt.AlignmentFlag.AlignCenter)
            words = (captions or {}).get(name, name.title())
            card.column.addWidget(number)
            card.column.addWidget(
                Caption(words, ABBREVIATIONS.get(words, words), p["label"], fellows)
            )
            card.clicked = partial(self._inspect, inspect, name)
            cards.append(card)
            grid.addWidget(card, at // per_row, at % per_row)
        for column in range(per_row):
            grid.setColumnStretch(column, 1)
        choose_cards(cards, self.chooser)

    def _inspect(self, inspect: Inspect, name: str) -> None:
        self._inspecting = True
        try:
            inspect(name)
        finally:
            self._inspecting = False

    def let_go(self) -> None:
        """The inspector shows something else: no card is chosen, unless
        it is a card's own Characteristic being shown."""
        if not self._inspecting:
            self.chooser.choose(None)


def characteristic_cards(
    ch: Characteristics,
    p: Palette,
    captions: dict[str, str] | None = None,
    per_row: int = 8,
    inspect: Inspect | None = None,
) -> CharacteristicCards:
    """The cards (CharacteristicCards), showing nothing when clicked
    unless told how to `inspect`."""
    return CharacteristicCards(
        ch, p, captions, per_row, inspect if inspect is not None else _nothing
    )


def _nothing(_name: str) -> None:
    pass


#: Builds the cards: the Characteristics, the palette, any captions and
#: what a click shows.
CardsBuilder = Callable[
    [Characteristics, Palette, "dict[str, str] | None", Inspect], CharacteristicCards
]


def one_row(
    ch: Characteristics,
    p: Palette,
    captions: dict[str, str] | None,
    inspect: Inspect,
) -> CharacteristicCards:
    """All eight cards side by side."""
    return characteristic_cards(ch, p, captions, 8, inspect)


def two_rows(
    ch: Characteristics,
    p: Palette,
    captions: dict[str, str] | None,
    inspect: Inspect,
) -> CharacteristicCards:
    """Int, Per, Str and Sta above; Pre, Com, Dex and Qik under them."""
    return characteristic_cards(ch, p, captions, 4, inspect)


#: Each way the cards can sit, by its setting's value: its label in the
#: Manage chapter and the builder that lays it out.
LAYOUTS: dict[str, tuple[str, CardsBuilder]] = {
    ONE_ROW: ("One row", one_row),
    TWO_ROWS: ("Two rows", two_rows),
}


def characteristics_layout() -> str:
    """How the cards sit, as last chosen: TWO_ROWS (the default) or
    ONE_ROW."""
    chosen = settings.load_settings().get(CHARACTERISTICS_LAYOUT)
    return chosen if isinstance(chosen, str) and chosen in LAYOUTS else TWO_ROWS


def remember_characteristics_layout(layout: str) -> None:
    """Keep `layout` for every sheet. Settings are only conveniences: one
    that can't be written is let go, the choice lasting this session."""
    try:
        settings.update_settings(**{CHARACTERISTICS_LAYOUT: layout})
    except OSError:
        pass


def layout_switch(p: Palette, chosen: Callable[[str], None]) -> QWidget:
    """Characteristics: One row or Two rows, for a sheet's Manage chapter.
    A click keeps the choice for every sheet, hands it to `chosen` (which
    lays the cards out again) and lights its chip."""
    holder = QWidget()
    column = QVBoxLayout(holder)
    column.setContentsMargins(0, 0, 0, 0)

    def choose(layout: str) -> Callable[[], None]:
        def clicked() -> None:
            remember_characteristics_layout(layout)
            chosen(layout)
            fill(layout)

        return clicked

    def fill(shown: str) -> None:
        clear_layout(column)
        column.addWidget(
            chip_row(
                "Characteristics",
                [
                    (label, name == shown, choose(name))
                    for name, (label, _build) in LAYOUTS.items()
                ],
                p,
            )
        )

    fill(characteristics_layout())
    return holder


#: The room between the name's row and the cards under it.
ROW_GAP = 10


class HeaderGrid(QLayout):
    """The header's three tracks (see the module's docstring). Its four
    places are filled once with `place`; `set_tracks` gives the widths of
    the left and right tracks, and the middle one takes the rest."""

    PLACES = ("portrait", "info", "cards", "side")

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setContentsMargins(0, 0, 0, 0)
        self._items: dict[str, QLayoutItem] = {}
        #: The rail's width and the inspector's, the rule beside the rail
        #: with the rail, as the Codex opens until it says otherwise (fit).
        rail, _chapter, inspector = Codex.SIZES
        self.left, self.right = rail + 1, inspector

    def place(self, where: str, widget: QWidget) -> None:
        """Put `widget` in the place `where`, in place of any there."""
        assert where in self.PLACES
        old = self._items.pop(where, None)
        if old is not None and (gone := old.widget()) is not None:
            gone.setParent(None)
            gone.deleteLater()
        self.addChildWidget(widget)
        self._items[where] = QWidgetItem(widget)
        self.invalidate()

    def widget_at(self, where: str) -> QWidget | None:
        item = self._items.get(where)
        return item.widget() if item is not None else None

    def set_tracks(self, left: int, right: int) -> None:
        if (left, right) != (self.left, self.right):
            self.left, self.right = left, right
            self.invalidate()

    def addItem(self, item: QLayoutItem) -> None:
        raise TypeError("A header's widgets go in a place: HeaderGrid.place")

    def _listed(self) -> list[QLayoutItem]:
        return [self._items[w] for w in self.PLACES if w in self._items]

    def count(self) -> int:
        return len(self._listed())

    def itemAt(self, index: int) -> QLayoutItem | None:
        listed = self._listed()
        return listed[index] if 0 <= index < len(listed) else None

    def takeAt(self, index: int) -> QLayoutItem | None:
        listed = self._listed()
        if not 0 <= index < len(listed):
            return None
        item = listed[index]
        for where, kept in list(self._items.items()):
            if kept is item:
                del self._items[where]
        return item

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation.Horizontal

    def _size(self, where: str, minimum: bool) -> QSize:
        item = self._items.get(where)
        if item is None:
            return QSize(0, 0)
        return item.minimumSize() if minimum else item.sizeHint()

    def _rows(self, width: int | None = None) -> tuple[int, int]:
        """The heights of the name's row and the cards' row: the name's
        row as tall as it needs at the header's `width`, where it wraps
        (a creature's facts), else at its preferred width."""
        top = self._size("info", False).height()
        info = self._items.get("info")
        if width is not None and info is not None and info.hasHeightForWidth():
            top = info.heightForWidth(self._info_width(width))
        lower = max(
            self._size("cards", False).height(), self._size("side", False).height()
        )
        return top, lower

    def _info_start(self, width: int) -> int:
        """Where the name's row starts, at a header `width` wide: over the
        chapter, or further left, over the portrait's track, when there
        isn't room for it there."""
        portrait_least = self._least("portrait", FOOT_GAP)
        left = max(portrait_least, min(self.left, width))
        info_least = self._least("info", PAGE_MARGIN)
        return max(portrait_least, min(left, width - info_least))

    def _info_width(self, width: int) -> int:
        return width - self._info_start(width) - PAGE_MARGIN

    def hasHeightForWidth(self) -> bool:
        info = self._items.get("info")
        return info is not None and info.hasHeightForWidth()

    def heightForWidth(self, width: int) -> int:
        top, lower = self._rows(width)
        return max(top + ROW_GAP + lower, self._size("portrait", True).height())

    def _least(self, where: str, beside: int) -> int:
        """The least width of `where`'s track: its widget's, with `beside`."""
        return self._size(where, True).width() + beside

    def _measure(self, minimum: bool) -> QSize:
        top, lower = self._rows()
        height = max(top + ROW_GAP + lower, self._size("portrait", True).height())
        cards = self._size("cards", minimum).width() + 2 * PAGE_MARGIN
        below = self.left + cards + self._least("side", INSPECTOR_MARGIN)
        info = self._size("info", minimum).width() + PAGE_MARGIN
        if minimum:
            # Where room is short the name's row runs on over the
            # portrait's track (setGeometry), so it needs no more than it
            # would beside the portrait at its least.
            return QSize(max(self._least("portrait", FOOT_GAP) + info, below), height)
        return QSize(
            max(self.left + info, below, self.left + cards + self.right), height
        )

    def sizeHint(self) -> QSize:
        return self._measure(minimum=False)

    def minimumSize(self) -> QSize:
        return self._measure(minimum=True)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        x, y, width, height = rect.x(), rect.y(), rect.width(), rect.height()
        top, lower = self._rows(width)
        # A track is never narrower than what it holds, even with the
        # rail or the inspector dragged shut.
        portrait_least = self._least("portrait", FOOT_GAP)
        left = max(portrait_least, min(self.left, width))
        cards_least = self._least("cards", 2 * PAGE_MARGIN)
        # The inspector's track, narrowed only when the cards would
        # otherwise be squeezed below their least width.
        right = max(
            self._least("side", INSPECTOR_MARGIN),
            min(self.right, width - left - cards_least),
        )
        middle = max(0, width - left - right)
        start = self._info_start(width)
        placed = {
            "portrait": QRect(x, y, start - FOOT_GAP, height),
            "info": QRect(x + start + PAGE_MARGIN, y, width - start - PAGE_MARGIN, top),
            "cards": QRect(
                x + left + PAGE_MARGIN,
                y + top + ROW_GAP,
                max(0, middle - 2 * PAGE_MARGIN),
                lower,
            ),
            "side": QRect(
                x + left + middle + INSPECTOR_MARGIN,
                y + top + ROW_GAP,
                right - INSPECTOR_MARGIN,
                lower,
            ),
        }
        for where, item in self._items.items():
            item.setGeometry(placed[where])


class Frame(QWidget):
    """A gilt frame filling the header's track over the rail: a picture,
    cropped to fill it, or else a symbol in its middle."""

    #: The least it is drawn at, and its symbol's size.
    LEAST = QSize(64, 80)
    SYMBOL = 96

    def __init__(
        self, p: Palette, symbol: QPixmap, picture: QPixmap | None = None
    ) -> None:
        super().__init__()
        self.p = p
        self.setMinimumSize(self.LEAST)
        self.symbol = symbol
        self.picture = picture if picture is not None else QPixmap()

    @classmethod
    def of_symbol(cls, p: Palette, concept: str) -> Frame:
        """A frame holding the symbol of `concept` (artwork.icon), for a
        page with no portrait (a familiar's, a creature's)."""
        return cls(
            p, pictures.pixmap(artwork.icon(concept), p["heading"], cls.SYMBOL, 2.0)
        )

    def sizeHint(self) -> QSize:
        return self.LEAST

    def minimumSizeHint(self) -> QSize:
        return self.LEAST

    def has_picture(self) -> bool:
        return not self.picture.isNull()

    def inner(self) -> QRectF:
        """The frame's inside, where the picture or symbol goes."""
        return QRectF(self.rect()).adjusted(5, 5, -5, -5)

    def symbol_place(self, inner: QRectF) -> QRectF:
        """Where the symbol is drawn: at its own size, centred, or smaller
        to fit a small frame."""
        side = min(float(self.SYMBOL), inner.width() - 8, inner.height() - 8)
        centre = inner.center()
        return QRectF(centre.x() - side / 2, centre.y() - side / 2, side, side)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        outer = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        inner = self.inner()
        painter.setPen(QPen(QColor(self.p["accent"]), 2))
        painter.setBrush(QColor(self.p["panel"]))
        painter.drawRoundedRect(outer, 4, 4)
        if self.has_picture():
            # Fill the frame, cropping what overhangs it.
            picture = self.picture
            scale = max(
                inner.width() / picture.width(), inner.height() / picture.height()
            )
            w, h = inner.width() / scale, inner.height() / scale
            source = QRectF((picture.width() - w) / 2, (picture.height() - h) / 2, w, h)
            painter.drawPixmap(inner, picture, source)
        else:
            painter.drawPixmap(self.symbol_place(inner).toRect(), self.symbol)
        painter.setPen(QPen(QColor(self.p["heading"]), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(inner)
        painter.end()


def characteristics_side(edit: QWidget | None, bookmark: QWidget | None) -> QWidget:
    """Over the inspector, beside the cards: their Edit button (if whoever
    sits here may change them), and the bookmark (if the page has one) at
    the header's right edge."""
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(6)
    if edit is not None:
        row.addWidget(edit, 0, Qt.AlignmentFlag.AlignVCenter)
    row.addStretch(1)
    if bookmark is not None:
        row.addWidget(bookmark, 0, Qt.AlignmentFlag.AlignBottom)
    return box


#: Builds the cards for a page in the layout named (a LAYOUTS key).
CardsFor = Callable[[str], CharacteristicCards]


def cards_for(
    characteristics: Callable[[], Characteristics],
    p: Palette,
    inspect: Inspect,
    captions: dict[str, str] | None = None,
) -> CardsFor:
    """The page's cards in any layout: its Characteristics as they are
    when laid out, with any `captions` (an animal's or a creature's
    Cunning), a click showing one in the page's inspector (`inspect`)."""
    return lambda layout: LAYOUTS[layout][1](characteristics(), p, captions, inspect)


class SheetHeader(QWidget):
    """The header of a sheet with Characteristics (a character's, a
    familiar's, a creature's) on its HeaderGrid (`grid`): the portrait's `frame`, the
    `info` row and the cards' `side` in their places, the cards laid out
    as chosen (`lay`), following the Codex under it once told to."""

    def __init__(
        self, frame: QWidget, info: QWidget, side: QWidget, cards: CardsFor
    ) -> None:
        super().__init__()
        self.grid = HeaderGrid(self)
        self.codex: Codex | None = None
        self.cards = cards
        self.grid.place("portrait", frame)
        self.grid.place("info", info)
        self.grid.place("side", side)
        self.lay()

    def lay(self, layout: str = "") -> None:
        """Lay the cards out as `layout`, or as last chosen, keeping the
        chosen card outlined."""
        old = self.grid.widget_at("cards")
        cards = self.cards(layout or characteristics_layout())
        if isinstance(old, CharacteristicCards):
            cards.chooser.choose(old.chooser.index)
        self.grid.place("cards", cards)

    def switch(self, p: Palette) -> QWidget:
        """The Manage chapter's One row / Two rows switch for this header."""
        return layout_switch(p, self.lay)

    def follow(self, codex: Codex) -> None:
        """Keep the tracks over the Codex's columns: told whenever the
        inspector's edge is dragged or the Codex is resized. (Bound
        methods, so Qt lets go of them when the header goes.)"""
        self.codex = codex
        codex.splitterMoved.connect(self.fit)
        codex.resized.connect(self.fit)
        codex.inspector.shown.connect(self.let_go)
        self.fit()

    def let_go(self) -> None:
        """The inspector shows something else: the chosen card lets go of
        its outline (CharacteristicCards.let_go)."""
        cards = self.grid.widget_at("cards")
        if isinstance(cards, CharacteristicCards):
            cards.let_go()

    def fit(self, *_moved: int) -> None:
        """Set the tracks from the Codex's column widths now: the rail
        with the rule beside it, and the inspector."""
        if self.codex is None:
            return
        rail, _chapter, inspector = self.codex.sizes()
        self.grid.set_tracks(rail + self.codex.handleWidth(), inspector)
