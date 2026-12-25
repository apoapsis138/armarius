"""The top of a character's sheet: their name, and their Characteristics as
cards over the chapter and the Inspector both, past the rail.

How the cards sit is a choice kept for every sheet in the app's settings: one
row of eight, or two rows of four.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFontMetrics, QResizeEvent
from PySide6.QtWidgets import QGridLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import settings
from ..port import SectionView
from .cards import ClickableCard
from .style.pieces import PAGE_MARGIN, NameTitle, own_sheet, serif, text
from .style.tokens import HEADING, LABEL, S
from .themes import Palette
from .widgets import Codex, chip_row, relight_chips
from .widgets.places import at

#: The app setting holding how the cards sit, and its two values.
CHARACTERISTICS_LAYOUT = "characteristics_layout"
ONE_ROW, TWO_ROWS = "one_row", "two_rows"

#: Each way the cards can sit: what it is called, and the cards in a row.
LAYOUTS: dict[str, tuple[str, int]] = {
    ONE_ROW: ("One row", 8),
    TWO_ROWS: ("Two rows", 4),
}

#: A card's height, in pixels.
CARD_HEIGHT = 64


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
        self.setFont(serif(LABEL, caps=True))
        self.setStyleSheet(own_sheet(f"color:{colour}; background:transparent;"))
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


class CharacteristicCards(QWidget):
    """The Characteristics as cards, each score coloured by its sign; a click
    calls `choose` with its key."""

    def __init__(
        self, section: SectionView, p: Palette, choose: Callable[[str], None]
    ) -> None:
        super().__init__()
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(S)
        self.cards: dict[str, ClickableCard] = {}
        fellows: list[Caption] = []
        for entry in section.entries:
            name, score = entry.cells
            colour = {"+": "text-success", "-": "text-error"}.get(score[0], "dim")
            card = at(ClickableCard(p, pad=6), section.key, entry.key)
            card.setAccessibleName(f"{name} {score}")
            card.setFixedHeight(CARD_HEIGHT)
            card.column.setSpacing(0)
            number = text(score, p[colour], serif(HEADING, bold=True))
            number.setAlignment(Qt.AlignmentFlag.AlignCenter)
            card.column.addWidget(number)
            # The books write Quickness "Qik", and cut the rest short.
            short = "Qik" if entry.key == "quickness" else name[:3]
            card.column.addWidget(Caption(name, short, p["label"], fellows))
            card.clicked = partial(choose, entry.key)
            self.cards[entry.key] = card

    def lay(self, per_row: int) -> None:
        """Lay the cards out `per_row` to a row, each the same card as before,
        so one with the focus keeps it."""
        for place, card in enumerate(self.cards.values()):
            self.grid.addWidget(card, place // per_row, place % per_row)
        for column in range(self.grid.columnCount()):
            self.grid.setColumnStretch(column, int(column < per_row))

    def mark(self, key: str) -> None:
        """Outline the card with that key alone."""
        for name, card in self.cards.items():
            card.set_chosen(name == key)


def characteristics_layout() -> str:
    """How the cards sit, as last chosen."""
    chosen = settings.load_settings().get(CHARACTERISTICS_LAYOUT)
    return chosen if isinstance(chosen, str) and chosen in LAYOUTS else TWO_ROWS


def remember_characteristics_layout(layout: str) -> None:
    """Keep `layout` for every sheet; one that can't be written lasts as long
    as the page."""
    try:
        settings.update_settings(**{CHARACTERISTICS_LAYOUT: layout})
    except OSError:
        pass


def layout_switch(p: Palette, chosen: Callable[[str], None]) -> QWidget:
    """One row or Two rows, for a sheet's Manage chapter: a click keeps the
    choice, tells `chosen` and lights its chip."""

    def choose(layout: str) -> None:
        remember_characteristics_layout(layout)
        chosen(layout)
        relight_chips(row, [name == layout for name in LAYOUTS], p)

    now = characteristics_layout()
    chips = [
        (label, name == now, partial(choose, name))
        for name, (label, _per_row) in LAYOUTS.items()
    ]
    row = chip_row("Characteristics", chips, p)
    for chip in row.findChildren(QPushButton):
        at(chip, CHARACTERISTICS_LAYOUT, chip.text())
    return row


class CharacterHeader(QWidget):
    """The name and its line over the Characteristic `cards`, if there are
    any, from the left edge of the Codex's chapter to the page's right edge.
    Compact, for a short window, the name takes one line and so do the cards."""

    def __init__(
        self,
        name: str,
        subtitle: str,
        p: Palette,
        cards: CharacteristicCards | None,
        codex: Codex,
    ) -> None:
        super().__init__()
        self.title = NameTitle(name, subtitle, p, cuts=True)
        self.cards, self.codex, self.compact = cards, codex, False
        self.layout_name = characteristics_layout()
        self.column = QVBoxLayout(self)
        self.column.setSpacing(S)
        self.column.addWidget(self.title)
        if cards is not None:
            self.column.addWidget(cards)
        self.lay(self.layout_name)
        codex.splitterMoved.connect(self.fit)
        codex.resized.connect(self.fit)
        self.fit()

    def lay(self, layout: str) -> None:
        self.layout_name = layout
        if self.cards is not None:
            _, per_row = LAYOUTS[ONE_ROW if self.compact else layout]
            self.cards.lay(per_row)

    def set_compact(self, compact: bool) -> None:
        if compact != self.compact:
            self.compact = compact
            self.title.set_compact(compact)
            self.lay(self.layout_name)

    def fit(self, *_moved: int) -> None:
        """Start where the chapter does, wherever the rail's edge is."""
        codex = self.codex
        rail = codex.rail_width() if codex.sizes()[0] else 0
        left = rail + codex.handleWidth() + PAGE_MARGIN
        self.column.setContentsMargins(left, 0, PAGE_MARGIN, 0)
