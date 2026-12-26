"""The top of a character's sheet: their portrait over the rail, and past it,
over the chapter and the Inspector both, their name, their Confidence and their
Characteristics as cards.

How the cards sit is a choice kept for every sheet in the app's settings: one
row of eight, or two rows of four.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QFontMetrics, QResizeEvent
from PySide6.QtWidgets import (
    QBoxLayout,
    QGridLayout,
    QHBoxLayout,
    QPushButton,
    QSizePolicy,
    QSpacerItem,
    QVBoxLayout,
    QWidget,
)

from .. import settings
from ..artwork import Concept
from ..port import SHORT_NAMES, Confidence, SectionView, SheetView
from . import pictures
from .cards import ClickableCard, stat_box
from .places import at
from .plain_text import PlainLabel, set_plain_tooltip
from .portrait_frame import Frame
from .score_bars import Pips
from .style.pieces import (
    COMPACT_PICTURE,
    PAGE_MARGIN,
    NameTitle,
    own_sheet,
    serif,
    text,
)
from .style.tokens import HEADING, LABEL, XS, L, S
from .themes import Palette
from .widgets import Codex, choice_chips, relight_chips
from .widgets.rail import FOOT_GAP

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

#: The fewest pips Confidence is shown on.
PIPS = 5


class Caption(PlainLabel):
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
            short = next(
                (label for key, label in SHORT_NAMES.items() if key == entry.key),
                entry.key[:3].capitalize(),
            )
            caption = Caption(name, short, p["label"], fellows)
            card = stat_box(score, caption, p, partial(choose, entry.key))
            card.setAccessibleName(f"{name} {score}")
            card.setFixedHeight(CARD_HEIGHT)
            self.cards[entry.key] = at(card, section.key, entry.key)

    def lay(self, per_row: int) -> None:
        """Lay the cards out `per_row` to a row, each the same card as before,
        so one with the focus keeps it."""
        for place, card in enumerate(self.cards.values()):
            self.grid.addWidget(card, place // per_row, place % per_row)
        for column in range(self.grid.columnCount()):
            self.grid.setColumnStretch(column, int(column < per_row))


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

    named = {label: name for name, (label, _per_row) in LAYOUTS.items()}

    def light(layout: str) -> None:
        relight_chips(row, [name == layout for name in LAYOUTS], p)

    def choose(label: str) -> None:
        remember_characteristics_layout(named[label])
        chosen(named[label])
        light(named[label])

    row = choice_chips("Characteristics", named, choose, p, CHARACTERISTICS_LAYOUT)
    light(characteristics_layout())
    return row


class ModeToggle(QWidget):
    """Whether they are still being made, quietly, in their header: a quill In
    Creation, a seal In Play. Clicking it moves them to the other, for a viewer
    who may. Their Creation Worksheet, if the viewer has it, is a click away
    under it."""

    def __init__(
        self,
        sheet: SheetView,
        p: Palette,
        move: Callable[[SheetView], None],
        make: Callable[[str], None],
    ) -> None:
        super().__init__()
        self.box = QBoxLayout(QBoxLayout.Direction.TopToBottom, self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(XS)
        creating = sheet.play_state == "In Creation"
        switch = self._add(
            sheet.play_state, "in_creation" if creating else "in_play", p
        )
        switch.clicked.connect(lambda _checked=False: move(sheet))
        switch.setEnabled(sheet.move is not None)
        if sheet.move is not None:
            set_plain_tooltip(switch, sheet.move.label)
        if sheet.has_worksheet:
            opens = self._add("Worksheet", "worksheet", p)
            opens.clicked.connect(lambda _checked=False: make(sheet.id))
            set_plain_tooltip(opens, "Open the Creation Worksheet")

    def _add(self, words: str, icon: Concept, p: Palette) -> QPushButton:
        drawn = pictures.icon(icon, p["label"], 16)
        button = at(QPushButton(drawn, f" {words}"), "mode", icon)
        button.setObjectName("crumb")
        button.setFlat(True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.box.addWidget(button, 0, Qt.AlignmentFlag.AlignRight)
        return button

    def set_compact(self, compact: bool) -> None:
        """Take one row, for a short window."""
        ways = QBoxLayout.Direction
        self.box.setDirection(ways.LeftToRight if compact else ways.TopToBottom)


def confidence_box(confidence: Confidence, p: Palette) -> QWidget:
    """The Confidence Score, and a pip for each point left to spend."""
    # A Virtue lost after its points were spent can leave fewer than none.
    score, points = confidence.score, max(0, confidence.points)
    box = QWidget()
    column = QVBoxLayout(box)
    column.setContentsMargins(0, 0, L, 0)
    column.setSpacing(XS)
    column.addWidget(text("Confidence", p["label"], serif(LABEL, caps=True)))
    row = QHBoxLayout()
    row.addWidget(text(str(score), p["foreground"], serif(HEADING, bold=True)))
    row.addWidget(Pips(points, max(PIPS, points), p["mark"]))
    row.addStretch(1)
    column.addLayout(row)
    return box


class CharacterHeader(QWidget):
    """The `frame` over the rail; then the name and its line, `confidence` and
    `mode` at their right, over the Characteristic `cards`, if there are any,
    from the left edge of the Codex's chapter to the page's right edge.
    Compact, for a short window, the name takes one line and so do the cards."""

    def __init__(
        self,
        name: str,
        subtitle: str,
        p: Palette,
        frame: Frame,
        confidence: QWidget | None,
        mode: ModeToggle,
        cards: CharacteristicCards | None,
        codex: Codex,
    ) -> None:
        super().__init__()
        self.title = NameTitle(name, subtitle, p, cuts=True)
        self.frame, self.mode = frame, mode
        frame.setParent(self)
        self.cards, self.codex, self.compact = cards, codex, False
        self.layout_name = characteristics_layout()
        #: The rail's share of the header, and the least height it may have.
        self.room = QSpacerItem(0, 0)
        self.across = QHBoxLayout(self)
        self.across.setContentsMargins(0, 0, PAGE_MARGIN, 0)
        self.across.setSpacing(0)
        self.across.addItem(self.room)
        column = QVBoxLayout()
        column.setSpacing(S)
        self.across.addLayout(column, 1)
        named = QHBoxLayout()
        named.addWidget(self.title, 1)
        if confidence is not None:
            named.addWidget(confidence, 0, Qt.AlignmentFlag.AlignTop)
        named.addWidget(mode, 0, Qt.AlignmentFlag.AlignTop)
        column.addLayout(named)
        if cards is not None:
            column.addWidget(cards)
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
            self.mode.set_compact(compact)
            self.frame.set_compact(compact)
            self.lay(self.layout_name)
            self.fit()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._hang()

    def fit(self, *_moved: int) -> None:
        """Start where the chapter does, wherever the rail's edge is, with room
        left for the portrait where the rail is shut."""
        codex, least = self.codex, self.frame.minimumSize()
        rail = codex.rail_width() if codex.sizes()[0] else 0
        self.track = max(rail, least.width() + FOOT_GAP) - FOOT_GAP
        left = self.track + FOOT_GAP + codex.handleWidth() + PAGE_MARGIN
        ways = QSizePolicy.Policy
        self.room.changeSize(left, least.height(), ways.Fixed, ways.Minimum)
        self.across.invalidate()
        self._hang()

    def _hang(self) -> None:
        """Hang the portrait over the rail, as large as fits."""
        width = COMPACT_PICTURE if self.compact else self.track
        self.frame.setGeometry(Frame.fit(QRect(0, 0, width, self.height())))
