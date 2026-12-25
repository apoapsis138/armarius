"""The cards a page lists its records on, and the page heading and buttons
beside them.

A record's own words are always shown as plain text, never read as HTML:
another player may have written them.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import artwork
from ..port import Entry, Group, SectionView
from . import pictures
from .sheet_parts import side_by_side
from .style import focus_ring
from .style.ornaments import corner_flourishes
from .style.pieces import (
    COMPACT_PICTURE,
    Card,
    NameTitle,
    chapter_title,
    serif,
    text,
    tier_badge,
)
from .style.sheet import styled
from .style.tokens import HEADING, HINT, LABEL, VALUE, L, M, S
from .themes import Palette
from .widgets.places import at


def edit_button(
    words: str,
    p: Palette,
    on_click: Callable[[], None],
    concept: artwork.Concept,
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


def card_clicked(event: QMouseEvent, click: Callable[[], None]) -> None:
    """Do what a click on a card does if it is the left button's."""
    if event.button() == Qt.MouseButton.LeftButton:
        click()


class ClickableCard(Card):
    """A card that calls `clicked` when clicked, or when Enter or Space is
    pressed on it, and lights its border under the mouse. Tab stops at it,
    so the focus ring (style/focus_ring.py) shows outside its edge, clear
    of the chosen card's outline. A `flourished` card (a troupe
    covenant's) has a gilt scroll in each corner."""

    PRESS_KEYS = CARD_KEYS

    def __init__(
        self,
        p: Palette,
        *,
        pad: int = M,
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
        card_clicked(event, self.clicked)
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
        concept: artwork.Concept,
        p: Palette,
        on_click: Callable[[], None],
        hint: str = "",
    ) -> None:
        super().__init__()
        self.words = words
        self.on_click = on_click
        styled(self, p, "newCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setProperty(focus_ring.OUTSIDE, True)
        self.setToolTip(hint or words)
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
        card_clicked(event, self.on_click)
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if not card_key(self, event, self.on_click):
            super().keyPressEvent(event)


def vf_card(
    entry: Entry, colour: str, p: Palette, on_click: Callable[[], None]
) -> ClickableCard:
    """A Virtue or Flaw as a card edged in `colour`: its name, tier and
    category, or what is said of one with neither."""
    name, tier, category = (*entry.cells, "", "")[:3]
    card = ClickableCard(p, edge=colour, pad=10)
    card.setAccessibleName(name)
    top = QHBoxLayout()
    title = text(name, p["foreground"], serif(HEADING, bold=True), wrap=True)
    top.addWidget(as_written(title), 1)
    if tier:
        top.addWidget(tier_badge(tier, colour, p), 0, Qt.AlignmentFlag.AlignTop)
    card.column.addLayout(top)
    card.column.addWidget(
        text(category or entry.note, p["dim"], serif(LABEL, caps=True))
    )
    card.clicked = on_click
    return card


def vf_columns(
    section: SectionView, choose: Callable[[str], None], p: Palette
) -> tuple[list[QWidget], dict[str, ClickableCard]]:
    """The Virtues beside the Flaws, then what the catalog knows as neither
    under them both; and each one's card by its key."""
    colours = {"virtue": p["text-success"], "flaw": p["text-error"]}
    cards: dict[str, ClickableCard] = {}
    for entry in section.entries:
        colour = colours.get(entry.group, p["dim"])
        card = vf_card(entry, colour, p, partial(choose, entry.key))
        cards[entry.key] = at(card, section.key, entry.key)

    def listed(group: Group) -> QWidget:
        column = QWidget()
        stack = QVBoxLayout(column)
        stack.setContentsMargins(0, 0, 0, 0)
        stack.setSpacing(S)
        stack.addWidget(chapter_title(group.title, p))
        held = [cards[e.key] for e in section.entries if e.group == group.key]
        for card in held:
            stack.addWidget(card)
        if not held:
            stack.addWidget(text(group.empty, p["dim"], serif(HINT, italic=True)))
        stack.addStretch(1)
        return column

    parts = [side_by_side(*map(listed, section.groups), spacing=L)]
    parts += [cards[entry.key] for entry in section.entries if not entry.group]
    return parts, cards


def stat_box(
    score: str, caption: QWidget, p: Palette, on_click: Callable[[], None]
) -> ClickableCard:
    """A score coloured by its sign over what it is a score of."""
    card = ClickableCard(p, pad=6)
    card.column.setSpacing(0)
    colour = {"+": "text-success", "-": "text-error"}.get(score[0], "dim")
    number = text(score, p[colour], serif(HEADING, bold=True))
    number.setAlignment(Qt.AlignmentFlag.AlignCenter)
    card.column.addWidget(number)
    card.column.addWidget(caption)
    card.clicked = on_click
    return card


def symbol_label(path: Path, p: Palette, size: int = 36) -> QLabel:
    label = QLabel()
    label.setPixmap(pictures.pixmap(path, p["heading"], size, 2.0))
    return label


def as_written(label: QLabel) -> QLabel:
    """`label` showing its words as plain text, never read as HTML."""
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label


def card_title(
    card: Card,
    title: str,
    subtitle: str,
    p: Palette,
    symbol: QLabel | None,
    action: QWidget | None = None,
) -> None:
    top = QHBoxLayout()
    top.setSpacing(S)
    if symbol is not None:
        top.addWidget(symbol, 0, Qt.AlignmentFlag.AlignTop)
    names = QVBoxLayout()
    names.setSpacing(0)
    name = text(title, p["foreground"], serif(HEADING, bold=True), wrap=True)
    names.addWidget(as_written(name))
    if subtitle:
        line = text(subtitle, p["label"], serif(HINT, italic=True), wrap=True)
        names.addWidget(as_written(line))
    top.addLayout(names, 1)
    if action is not None:
        top.addWidget(
            action, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight
        )
    card.column.addLayout(top)


def record_card(
    title: str,
    subtitle: str,
    p: Palette,
    symbol: QLabel,
    on_click: Callable[[], None] | None = None,
    *,
    pad: int = 16,
) -> Card:
    """A record as a card, its `symbol` beside its name, which does `on_click`
    if it is given anything to do."""
    if on_click is None:
        card = Card(p, pad=pad)
    else:
        card = ClickableCard(p, pad=pad)
        card.setAccessibleName(title)
        card.clicked = on_click
    card_title(card, title, subtitle, p, symbol)
    return card


def card_facts(card: Card, facts: list[tuple[str, str]], p: Palette) -> None:
    """A row of facts at the foot of `card`, each its label in small
    capitals, then its value."""
    row = QHBoxLayout()
    row.setSpacing(L)
    for name, value in facts:
        fact = QHBoxLayout()
        fact.setSpacing(S)
        fact.addWidget(text(name, p["label"], serif(LABEL, caps=True)))
        fact.addWidget(text(value, p["foreground"], serif(VALUE)))
        row.addLayout(fact)
    row.addStretch(1)
    card.column.addLayout(row)


class PageHeader(QWidget):
    """A page's title: its concept's icon, the name with a rubricated
    initial, and the line under it, or beside it when compact."""

    def __init__(
        self, title: str, subtitle: str, p: Palette, concept: artwork.Concept
    ) -> None:
        super().__init__()
        self.title = NameTitle(title, subtitle, p, cut_subtitle=True)
        #: Take less height, for a short window.
        self.set_compact = self.title.set_compact
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(M)
        symbol = symbol_label(artwork.icon(concept), p, COMPACT_PICTURE)
        row.addWidget(symbol, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(self.title, 1, Qt.AlignmentFlag.AlignTop)
