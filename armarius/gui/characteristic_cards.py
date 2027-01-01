"""The top of a character's sheet: their portrait over the rail, and past it,
over the chapter and the Inspector both, their name, their Confidence and their
Characteristics as cards.

How the cards sit is a choice kept for every sheet in the app's settings: one
row of eight, or two rows of four.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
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
from shiboken6 import isValid

from .. import settings
from ..artwork import Concept
from ..markup import escape
from ..port import (
    SHORT_NAMES,
    Act,
    Confidence,
    ScoreEdits,
    SectionView,
    SheetView,
    StateLabel,
)
from ..records import CHARACTERISTICS, Characteristic
from . import pictures
from .acts import act_button
from .places import at
from .plain_text import PlainLabel, set_plain_tooltip
from .portrait_frame import Frame
from .score_bars import Pips
from .score_field import ScoreCard, score_label
from .style.pieces import (
    COMPACT_PICTURE,
    PAGE_MARGIN,
    NameTitle,
    serif,
    set_ink,
    text,
)
from .style.pills import pill
from .style.tokens import HEADING, LABEL, XS, L, M, S
from .themes import Palette
from .widgets import Codex, FlowBlock, WrapBeforeCut, choice_chips, relight_chips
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

#: The most height the buttons beside a name may take, in pixels.
BUTTONS_HEIGHT = 104


class Caption(PlainLabel):
    """A card's caption: the whole word while every caption of its cards fits,
    the books' abbreviation once any card is too narrow for its word, so the
    cards never mix the two."""

    def __init__(
        self,
        words: str,
        short: str,
        colour: str,
        group: list[Caption] | None = None,
    ) -> None:
        super().__init__()
        self.words, self.short, self.group = words, short, group
        if group is not None:
            group.append(self)
        self.setFont(serif(LABEL, caps=True))
        set_ink(self, colour)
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

    def set_short(self, short: bool) -> None:
        shown = self.short if short else self.words
        if self.text() != shown:
            self.setText(shown)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if self.group is not None:
            short = any(c.needs() > c.width() for c in self.group)
            for caption in self.group:
                caption.set_short(short)


@dataclass(frozen=True, slots=True, kw_only=True)
class Edits:
    """How the cards' scores are typed over: `ask` makes a change, and `say`
    says a typed score's points beside its card's description."""

    scores: ScoreEdits
    ask: Callable[[Act], object]
    say: Callable[[str], None]


class _CardsGrid(QGridLayout):
    """Grid layout that fits card captions once child card geometries settle."""

    def __init__(self, parent: QWidget, on_laid: Callable[[], None]) -> None:
        super().__init__(parent)
        self._on_laid = on_laid

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._on_laid()


class CharacteristicCards(QWidget):
    """The Characteristics as cards, each score coloured by its sign; a click
    calls `choose` with its key. With `edits`, a score can be typed over."""

    def __init__(
        self,
        section: SectionView,
        p: Palette,
        choose: Callable[[str], None],
        edits: Edits | None = None,
    ) -> None:
        super().__init__()
        self.edits, self.choose = edits, choose
        #: The cards drawn in place of these, once there are any.
        self.heir: CharacteristicCards | None = None
        self.grid = _CardsGrid(self, self._fit_captions)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(S)
        self.cards: dict[str, ScoreCard] = {}
        self._captions: list[Caption] = []
        keys: dict[str, Characteristic] = {each: each for each in CHARACTERISTICS}
        for entry in section.entries:
            key, (name, score) = keys[entry.key], entry.cells
            caption = Caption(name, SHORT_NAMES[key], p["label"])
            self._captions.append(caption)
            card = ScoreCard(
                p,
                int(score),
                score_label(int(score), score, p),
                caption,
                partial(self._edited, key) if edits else None,
                partial(self._typed, key),
                most=edits.scores.most if edits else 0,
                place=(section.key, key),
            )
            card.clicked = partial(self._clicked, key)
            card.setAccessibleName(f"{name} {score}")
            card.setFixedHeight(CARD_HEIGHT)
            self.cards[key] = card

    def _fit_captions(self) -> None:
        short = False
        for card, caption in zip(self.cards.values(), self._captions, strict=True):
            margins = card.column.contentsMargins()
            room = card.contentsRect().width() - margins.left() - margins.right()
            if caption.needs() > room:
                short = True
                break
        for caption in self._captions:
            caption.set_short(short)

    def _clicked(self, key: Characteristic) -> None:
        if self.edits is not None:
            self.edits.say("")
        self.choose(key)

    def _typed(self, key: Characteristic, score: int) -> None:
        if self.edits is not None:
            points = self.edits.scores.points(key, score)
            lines = [f"[b]{each.label}:[/] {escape(each.value)}" for each in points]
            self.edits.say("\n".join(lines))

    def _edited(self, key: Characteristic, score: int, move: int) -> None:
        """Have a score typed over saved, then carry on: with the card `move`
        along, if there is one, else with this one."""
        if self.edits is not None and score != self.cards[key].score:
            self.edits.ask(self.edits.scores.act(key, score))
        # Asking may have had the page drawn again.
        cards = self
        while cards.heir is not None:
            cards = cards.heir
        if not isValid(cards) or not cards.isVisible():
            return
        keys = [*cards.cards]
        place = keys.index(key) + move
        if move and 0 <= place < len(keys):
            cards.cards[keys[place]].start()
        else:
            cards.cards[key].setFocus()
            cards._clicked(key)

    def carry_on_from(self, before: CharacteristicCards) -> None:
        """Take the place of the cards `before`, a score half typed in one
        still open here, unless the score it was to replace has changed."""
        before.heir = self
        for key, old in before.cards.items():
            card = self.cards.get(key)
            if old.editing is None:
                continue
            typing = old.editing.drop()
            if card is not None and card.score == old.score:
                card.start()
                if card.editing is not None:
                    card.editing.resume(typing)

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


def header_buttons(
    acts: tuple[Act, ...], p: Palette, ask: Callable[[Act], object]
) -> list[QPushButton]:
    """The `acts` as buttons, each one's label in full as its tooltip."""
    buttons: list[QPushButton] = []
    for act in acts:
        button = act_button(act.label, p, partial(ask, act), "header", act.in_full)
        set_plain_tooltip(button, act.in_full)
        buttons.append(button)
    return buttons


class StateLabels(QWidget):
    """What weighs on them, a label under another and all as wide; compact, for
    a short window, beside one another."""

    def __init__(self, labels: Sequence[StateLabel], p: Palette) -> None:
        super().__init__()
        self.box = QBoxLayout(QBoxLayout.Direction.TopToBottom, self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(XS)
        inks = {"danger": p["text-error"], "warning": p["text-warning"]}
        for each in labels:
            self.box.addWidget(pill("status", each.words, inks[each.tone], p))

    def set_compact(self, compact: bool) -> None:
        ways = QBoxLayout.Direction
        self.box.setDirection(ways.LeftToRight if compact else ways.TopToBottom)


class CharacterHeader(QWidget):
    """The `frame` over the rail; then the name and its line, `confidence`, the
    `labels` of what weighs on them, and
    `mode`, the `buttons` and the `seal`, if any, at their right, over the
    Characteristic `cards`, if there are any, from the left edge of the Codex's
    chapter to the page's right edge. Compact, for a short window, the name
    takes one line and so do the cards."""

    def __init__(
        self,
        name: str,
        subtitle: str,
        p: Palette,
        frame: Frame,
        labels: Sequence[StateLabel],
        confidence: QWidget | None,
        mode: ModeToggle,
        buttons: Sequence[QWidget],
        cards: CharacteristicCards | None,
        codex: Codex,
        seal: QWidget | None = None,
    ) -> None:
        super().__init__()
        self.title = NameTitle(name, subtitle, p, cuts=True)
        self.frame, self.mode = frame, mode
        self.labels = StateLabels(labels, p) if labels else None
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
        row = QWidget()
        named = WrapBeforeCut(row)
        named.setContentsMargins(0, 0, 0, 0)
        named.setSpacing(M)
        named.addWidget(self.title, 1, Qt.AlignmentFlag.AlignTop)
        if confidence is not None:
            named.addWidget(confidence, 0, Qt.AlignmentFlag.AlignTop)
        if self.labels is not None:
            named.addWidget(self.labels, 0, Qt.AlignmentFlag.AlignTop)
        block = FlowBlock(tallest=BUTTONS_HEIGHT)
        for each in (mode, *buttons):
            block.flow.addWidget(each)
        named.addWidget(block, 0, Qt.AlignmentFlag.AlignTop)
        named.keep(self.title, block)
        if seal is not None:
            named.addWidget(seal, 0, Qt.AlignmentFlag.AlignVCenter)
        column.addWidget(row)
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
            if self.labels is not None:
                self.labels.set_compact(compact)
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
