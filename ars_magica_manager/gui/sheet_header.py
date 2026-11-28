"""The top of a character's sheet: the Characteristic cards, and the grid
the header is laid out on so that it lines up with the Codex below.

The header has three tracks, the Codex's columns: over the rail the
portrait, the height of the whole header; over the chapter the name and
state of the character, with the cards under them; over the inspector the
cards' Edit button and the bookmark, the name's row running on above them.
The header follows the Codex (SheetHeader.follow): when the window is
resized or the inspector's edge is dragged, the tracks move with it.

How the cards sit is a display choice kept for every sheet in the app's
settings (characteristics_layout): one row of eight, or two rows of four.
Each is a builder in LAYOUTS, picked by the setting's name.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QFontMetrics, QResizeEvent
from PySide6.QtWidgets import (
    QGridLayout,
    QLabel,
    QLayout,
    QLayoutItem,
    QWidget,
    QWidgetItem,
)

from .. import settings
from ..models import Characteristics
from ..sheets import creature as creature_sheet
from .style.pieces import PAGE_MARGIN
from .themes import Palette
from .widgets import FOOT_GAP, Card, Codex, serif, text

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


def characteristic_cards(
    ch: Characteristics,
    p: Palette,
    captions: dict[str, str] | None = None,
    per_row: int = 8,
) -> QWidget:
    """The eight Characteristics as cards, `per_row` to a row, each
    coloured by its sign; `captions` renames some (a creature's Cunning)."""
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setSpacing(8)
    fellows: list[Caption] = []
    for at, name in enumerate(CHARACTERISTIC_NAMES):
        value = getattr(ch, name)
        colour = (
            p["text-success"]
            if value > 0
            else p["text-error"]
            if value < 0
            else p["dim"]
        )
        card = Card(p, pad=6)
        card.setFixedHeight(64)
        card.column.setSpacing(0)
        number = text(f"{value:+d}" if value else "0", colour, serif(20, bold=True))
        number.setAlignment(Qt.AlignmentFlag.AlignCenter)
        words = (captions or {}).get(name, name.title())
        card.column.addWidget(number)
        card.column.addWidget(
            Caption(words, ABBREVIATIONS.get(words, words), p["label"], fellows)
        )
        grid.addWidget(card, at // per_row, at % per_row)
    for column in range(per_row):
        grid.setColumnStretch(column, 1)
    return box


#: Builds the cards: the Characteristics, the palette and any captions.
CardsBuilder = Callable[[Characteristics, Palette, "dict[str, str] | None"], QWidget]


def one_row(
    ch: Characteristics, p: Palette, captions: dict[str, str] | None = None
) -> QWidget:
    """All eight cards side by side."""
    return characteristic_cards(ch, p, captions, per_row=8)


def two_rows(
    ch: Characteristics, p: Palette, captions: dict[str, str] | None = None
) -> QWidget:
    """Int, Per, Str and Sta above; Pre, Com, Dex and Qik under them."""
    return characteristic_cards(ch, p, captions, per_row=4)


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
    settings.update_settings(**{CHARACTERISTICS_LAYOUT: layout})


#: The room between the name's row and the cards under it.
ROW_GAP = 10
#: Where the inspector's text starts, from its left edge (Inspector).
INSPECTOR_MARGIN = 26


class HeaderGrid(QLayout):
    """The header's three tracks (see the module's docstring). Its four
    places are filled once with `place`; `set_tracks` gives the widths of
    the left and right tracks, and the middle one takes the rest."""

    PLACES = ("portrait", "info", "cards", "side")

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setContentsMargins(0, 0, 0, 0)
        self._items: dict[str, QLayoutItem] = {}
        #: The rail's width and the inspector's, with the rules between.
        self.left, self.right = 181, 340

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
        # Widgets come in through place(); an item added otherwise takes
        # the first place still empty.
        free = [w for w in self.PLACES if w not in self._items]
        if free:
            self._items[free[0]] = item
            self.invalidate()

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

    def _rows(self) -> tuple[int, int]:
        """The heights of the name's row and the cards' row."""
        top = self._size("info", False).height()
        lower = max(
            self._size("cards", False).height(), self._size("side", False).height()
        )
        return top, lower

    def _measure(self, minimum: bool) -> QSize:
        top, lower = self._rows()
        height = max(top + ROW_GAP + lower, self._size("portrait", True).height())
        info = self._size("info", minimum).width()
        below = (
            self._size("cards", minimum).width()
            + 2 * PAGE_MARGIN
            + self._size("side", minimum).width()
            + INSPECTOR_MARGIN
        )
        if not minimum:
            below = max(below, self.right + self._size("cards", False).width())
        return QSize(self.left + max(info + PAGE_MARGIN, below), height)

    def sizeHint(self) -> QSize:
        return self._measure(minimum=False)

    def minimumSize(self) -> QSize:
        return self._measure(minimum=True)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        x, y, width, height = rect.x(), rect.y(), rect.width(), rect.height()
        top, lower = self._rows()
        left = min(self.left, width)
        cards_least = self._size("cards", True).width() + 2 * PAGE_MARGIN
        # The inspector's track, narrowed only when the cards would
        # otherwise be squeezed below their least width.
        right = max(0, min(self.right, width - left - cards_least))
        middle = width - left - right
        placed = {
            "portrait": QRect(x, y, max(0, left - FOOT_GAP), height),
            "info": QRect(x + left + PAGE_MARGIN, y, width - left - PAGE_MARGIN, top),
            "cards": QRect(
                x + left + PAGE_MARGIN,
                y + top + ROW_GAP,
                max(0, middle - 2 * PAGE_MARGIN),
                lower,
            ),
            "side": QRect(
                x + left + middle + INSPECTOR_MARGIN,
                y + top + ROW_GAP,
                max(0, right - INSPECTOR_MARGIN),
                lower,
            ),
        }
        for where, item in self._items.items():
            item.setGeometry(placed[where])


class SheetHeader(QWidget):
    """The header on its HeaderGrid, following the Codex under it."""

    def __init__(self) -> None:
        super().__init__()
        self.grid = HeaderGrid(self)

    def place(self, where: str, widget: QWidget) -> None:
        self.grid.place(where, widget)

    def follow(self, codex: Codex) -> None:
        """Keep the tracks over the Codex's columns: told whenever the
        inspector's edge is dragged or the Codex is resized."""
        codex.splitterMoved.connect(lambda *_moved: self.fit(codex))
        codex.resized.connect(lambda: self.fit(codex))
        self.fit(codex)

    def fit(self, codex: Codex) -> None:
        """Set the tracks from the Codex's column widths now: the rail
        with the rule beside it, and the inspector."""
        rail, _chapter, inspector = codex.sizes()
        self.grid.set_tracks(rail + codex.handleWidth(), inspector)
