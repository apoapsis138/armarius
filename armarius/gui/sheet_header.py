"""The top of a sheet with Characteristics (a character's, a familiar's or
a creature's): the Characteristic cards, and the grid the header is laid
out on so that it lines up with the Codex below.

The header has two tracks: over the rail the portrait (or a symbol in its
frame), the largest 4:5 the track holds (Frame.fit); past it, to the header's right
edge, the name and state, with the bookmark at the row's end (and, on a
familiar's or a creature's, the cards' Characteristics button before it),
and the cards under them, running over the chapter and the inspector both.
The header follows the Codex (SheetHeader.follow): when the window is
resized or the rail's edge is dragged, the tracks move with it.

How the cards sit is a display choice kept for every sheet in the app's
settings (characteristics_layout): one row of eight, or two rows of four.
Each is a number of cards a row in LAYOUTS, picked by the setting's name.

A card, clicked, shows its Characteristic in the page's inspector and
stays outlined until the inspector shows something else. Double-clicked
(or Enter or F2 on a focused card), its score is edited in place; the
finished edit is told to the page, which runs its command and carries on
on the page drawn again (SheetHeader.save).
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QKeyEvent, QResizeEvent
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLayout,
    QLayoutItem,
    QWidget,
    QWidgetItem,
)

from .. import seat
from ..commands import Command
from ..forms.characteristic import set_characteristic
from ..models import Character, Characteristics, Creature, Familiar, Saga
from ..rules.characteristics import signed
from ..sheets import creature as creature_sheet
from .characteristic_cards import (
    LAYOUTS,
    ONE_ROW,
    Caption,
    characteristics_layout,
    layout_switch,
)
from .editing import Chooser, RunRedrawn, choose_cards
from .figures import compact_figures
from .portrait_frame import Frame
from .score_field import ScoreCard, Typing, score_label
from .style.pieces import COMPACT_PICTURE, PAGE_MARGIN, NameTitle
from .style.tokens import S
from .themes import Palette
from .widgets.buttons import roll_die
from .widgets.codex import Codex
from .widgets.layouts import discard
from .widgets.rail import FOOT_GAP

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

#: Shows the Characteristic named (a field of Characteristics) in the
#: page's inspector.
Inspect = Callable[[str], None]

#: Told a card's edit is finished: the Characteristic, the score typed,
#: and which card to edit next (+1 the next, after Tab; -1 the one
#: before, after Shift+Tab; 0 none).
Edit = Callable[[str, int, int], None]

#: Told the score in a card being edited, not yet saved: the
#: Characteristic and the score, as the field opens and at each change.
Typed = Callable[[str, int], None]

#: Rolls the Characteristic named (Roll from the sheet, on a chosen card).
Roll = Callable[[str], None]

#: A chosen card's d10, in from its bottom-right corner past the flourish.
DIE_INSET_X, DIE_INSET_Y = 10, 5

#: The field's bounds: no range the rules set (beasts go well below -3,
#: DE p. 436), only what a spin box needs.
FIELD_LIMIT = 999


class CharacteristicCard(ScoreCard):
    """One Characteristic's card. With a `roll`, it has a d10 (`die`) in its
    bottom-right corner, shown while it is chosen, and R rolls too."""

    def __init__(
        self,
        p: Palette,
        score: int,
        caption: QWidget,
        edit: Callable[[int, int], None] | None,
        typed: Callable[[int], None] | None = None,
        roll: Callable[[], None] | None = None,
    ) -> None:
        number = score_label(score, signed(score), p)
        super().__init__(p, score, number, caption, edit, typed, most=FIELD_LIMIT)
        self.roll = roll
        self.die = roll_die(p, roll, self) if roll is not None else None

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if self.die is not None:
            # Inside the frame, clear of its corner's flourish.
            self.die.move(
                self.width() - self.die.width() - DIE_INSET_X,
                self.height() - self.die.height() - DIE_INSET_Y,
            )
            self.die.raise_()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if self._rolls_on(event):
            assert self.roll is not None
            self.roll()
        else:
            super().keyPressEvent(event)

    def _rolls_on(self, event: QKeyEvent) -> bool:
        """R alone, on the chosen card (the one whose d10 shows)."""
        return (
            self.die is not None
            and not self.die.isHidden()
            and event.key() == Qt.Key.Key_R
            and event.modifiers() == Qt.KeyboardModifier.NoModifier
        )


class CharacteristicCards(QWidget):
    """The eight Characteristics as cards, `per_row` to a row, each
    coloured by its sign; `captions` renames some (a creature's Cunning).
    A click shows its Characteristic in the inspector (`inspect`) and
    outlines the card (`chooser`) until the inspector shows something
    else (let_go). With an `edit`, a card can be edited in place
    (CharacteristicCard), the finished edit told to `edit` and the score
    being typed to `typed`, if given (it may show it in the inspector).
    With a `roll`, the chosen card's d10 (or R) rolls its Characteristic.
    A `banner` lies across the cards' track, above them."""

    def __init__(
        self,
        ch: Characteristics,
        p: Palette,
        captions: dict[str, str] | None,
        per_row: int,
        inspect: Inspect,
        edit: Edit | None = None,
        typed: Typed | None = None,
        roll: Roll | None = None,
        banner: QWidget | None = None,
    ) -> None:
        super().__init__()
        self.chooser = Chooser()
        #: True while a card's own Characteristic is being shown.
        self._inspecting = False
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(S)
        fellows: list[Caption] = []
        self.cards: dict[str, CharacteristicCard] = {}
        for at, name in enumerate(CHARACTERISTIC_NAMES):
            words = (captions or {}).get(name, name.title())
            card = CharacteristicCard(
                p,
                getattr(ch, name),
                Caption(words, ABBREVIATIONS.get(words, words), p["label"], fellows),
                partial(edit, name) if edit is not None else None,
                partial(self._typed, typed, name) if typed is not None else None,
                partial(roll, name) if roll is not None else None,
            )
            card.setFixedHeight(64)
            card.clicked = partial(self._inspect, inspect, name)
            self.cards[name] = card
            grid.addWidget(card, at // per_row + (banner is not None), at % per_row)
        if banner is not None:
            grid.addWidget(banner, 0, 0, 1, per_row)
        for column in range(per_row):
            grid.setColumnStretch(column, 1)
        choose_cards(list(self.cards.values()), self.chooser)
        if roll is not None:
            self.chooser.listeners.append(self._show_die)

    def _show_die(self, index: int | None) -> None:
        """The chosen card's d10 alone shows."""
        for at, card in enumerate(self.cards.values()):
            if card.die is not None:
                card.die.setVisible(at == index)

    def _inspect(self, inspect: Inspect, name: str) -> None:
        self._own(lambda: inspect(name))

    def _typed(self, typed: Typed, name: str, score: int) -> None:
        self._own(lambda: typed(name, score))

    def _own(self, show: Callable[[], None]) -> None:
        """Show a card's own Characteristic in the inspector, the card
        staying chosen."""
        self._inspecting = True
        try:
            show()
        finally:
            self._inspecting = False

    def let_go(self) -> None:
        """The inspector shows something else: no card is chosen, unless
        it is a card's own Characteristic being shown."""
        if not self._inspecting:
            self.chooser.choose(None)

    def chosen(self) -> str | None:
        """The Characteristic whose card is chosen (shown in the
        inspector), if any."""
        index = self.chooser.index
        return CHARACTERISTIC_NAMES[index] if index is not None else None

    def carry_on(self, name: str, move: int, inspected: bool) -> None:
        """After `name`'s edit (saved, or left unchanged): edit the card
        `move` along from it, if there is one; else give `name`'s card the
        focus (for another edit from the keys) and show it in the
        inspector again, at its new score, if it was shown there."""
        at = CHARACTERISTIC_NAMES.index(name) + move
        if move and 0 <= at < len(CHARACTERISTIC_NAMES):
            self.cards[CHARACTERISTIC_NAMES[at]].start()
            return
        self.cards[name].setFocus()
        if inspected:
            self.cards[name].clicked()

    def take_edit(self) -> tuple[str, Typing] | None:
        """The Characteristic whose card is being edited and the typing in
        its field, the field let go (ScoreField.drop): for the cards laid
        out in their place to carry on with it (resume)."""
        for name, card in self.cards.items():
            if card.editing is not None:
                return name, card.editing.drop()
        return None

    def resume(self, name: str, typing: Typing) -> None:
        """Edit `name`'s card again, its field's `typing` as it stood."""
        card = self.cards[name]
        card.start()
        if card.editing is not None:
            card.editing.resume(typing)


#: The room between the name's row and the cards under it.
ROW_GAP = S


class HeaderGrid(QLayout):
    """The header's two tracks (see the module's docstring). Its four
    places are filled once with `place`; `set_rail` gives the width of the
    left track, and the cards take the rest. The portrait is the largest
    4:5 its track holds (Frame.fit); in the compact header (`compact`)
    that track is only COMPACT_PICTURE wide."""

    PLACES = ("portrait", "info", "cards", "side")

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setContentsMargins(0, 0, 0, 0)
        self._items: dict[str, QLayoutItem] = {}
        #: The rail's width, with the rule beside it, as the Codex opens
        #: until it says otherwise (fit).
        self.rail = Codex.RAIL_LEAST + 1
        self.compact = False

    def place(self, where: str, widget: QWidget) -> None:
        """Put `widget` in the place `where`, in place of any there."""
        assert where in self.PLACES
        old = self._items.pop(where, None)
        if old is not None and (gone := old.widget()) is not None:
            discard(gone)
        self.addChildWidget(widget)
        self._items[where] = QWidgetItem(widget)
        self.invalidate()

    def widget_at(self, where: str) -> QWidget | None:
        item = self._items.get(where)
        return item.widget() if item is not None else None

    def set_rail(self, left: int) -> None:
        if left != self.rail:
            self.rail = left
            self.invalidate()

    def set_compact(self, compact: bool) -> None:
        self.compact = compact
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
        (a creature's facts, a character's buttons), else at its preferred
        width, and never shorter than the pieces at its end
        (characteristics_side)."""
        top = self._size("info", False).height()
        info = self._items.get("info")
        if width is not None and info is not None and info.hasHeightForWidth():
            top = info.heightForWidth(self._info_width(width))
        return max(top, self._size("side", False).height()), self._size(
            "cards", False
        ).height()

    def _side_room(self) -> int:
        """The room the name's row leaves at its end: the pieces there
        (characteristics_side), a gap before them, and the margin past
        them."""
        side = self._size("side", False).width()
        return (side + S if side else 0) + PAGE_MARGIN

    def _left(self, width: int) -> int:
        """The portrait's track, at a header `width` wide: the rail's, and
        never narrower than its least, even with the rail dragged shut."""
        return max(self._least("portrait", FOOT_GAP), min(self.rail, width))

    def _info_start(self, width: int) -> int:
        """Where the name's row starts, at a header `width` wide: past the
        portrait's track, which the row leaves alone (its name and the
        line under it are cut short instead, NameTitle); in the compact
        header, further left, over the track, when there isn't room."""
        left = self._left(width)
        if not self.compact:
            return left
        portrait_least = self._least("portrait", FOOT_GAP)
        info_least = self._least("info", PAGE_MARGIN) + self._side_room()
        return max(portrait_least, min(left, width - info_least))

    def _info_width(self, width: int) -> int:
        return max(0, width - self._info_start(width) - PAGE_MARGIN - self._side_room())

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
        below = self.rail + self._size("cards", minimum).width() + 2 * PAGE_MARGIN
        info = self._size("info", minimum).width() + PAGE_MARGIN + self._side_room()
        # The row starts past the portrait's track; only the compact
        # header's runs on over it where room is short (_info_start), so
        # at its least it needs no more than beside the portrait at its
        # least.
        start = (
            self._least("portrait", FOOT_GAP)
            if minimum and self.compact
            else self._left(self.rail)
        )
        return QSize(max(start + info, below), height)

    def sizeHint(self) -> QSize:
        return self._measure(minimum=False)

    def minimumSize(self) -> QSize:
        return self._measure(minimum=True)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        x, y, width, height = rect.x(), rect.y(), rect.width(), rect.height()
        top, lower = self._rows(width)
        # Given less height than its wrapped name's row needs (a page short
        # of room), the cards keep their row and the name's row is cut
        # short: never the cards slid out of sight under the Codex.
        top = max(0, min(top, height - ROW_GAP - lower))
        left = self._left(width)
        start = self._info_start(width)
        end = x + width - PAGE_MARGIN
        side = self._size("side", False).width()
        track = QRect(
            x, y, COMPACT_PICTURE if self.compact else start - FOOT_GAP, height
        )
        placed = {
            "portrait": Frame.fit(track),
            "info": QRect(x + start + PAGE_MARGIN, y, self._info_width(width), top),
            "cards": QRect(
                x + left + PAGE_MARGIN,
                y + top + ROW_GAP,
                max(0, end - x - left - PAGE_MARGIN),
                lower,
            ),
            "side": QRect(end - side, y, side, top),
        }
        for where, item in self._items.items():
            item.setGeometry(placed[where])


def characteristics_side(edit: QWidget | None, bookmark: QWidget | None) -> QWidget:
    """At the right end of the name's row: the cards' Characteristics button
    (a familiar's or a creature's; a character's sits with its other
    buttons, so it passes none), and the bookmark (if the page has one)
    after it, level with the top of the row."""
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(S)
    if edit is not None:
        row.addWidget(edit, 0, Qt.AlignmentFlag.AlignTop)
    if bookmark is not None:
        row.addWidget(bookmark, 0, Qt.AlignmentFlag.AlignTop)
    return box


#: Builds the cards for a page in the layout named (a LAYOUTS key).
CardsFor = Callable[[str], CharacteristicCards]


def cards_for(
    characteristics: Callable[[], Characteristics],
    p: Palette,
    inspect: Inspect,
    captions: dict[str, str] | None = None,
    edit: Edit | None = None,
    typed: Typed | None = None,
    roll: Roll | None = None,
    banner: Callable[[], QWidget] | None = None,
) -> CardsFor:
    """The page's cards in any layout: its Characteristics as they are
    when laid out, with any `captions` (an animal's or a creature's
    Cunning), a click showing one in the page's inspector (`inspect`), a
    finished edit told to `edit` and the score being typed to `typed`:
    neither where whoever sits here may not change the record
    (seat.read_only), whose cards only inspect. A `roll` (Roll from the
    sheet, where the page offers it) is given the chosen card's
    Characteristic."""
    if seat.read_only():
        edit = typed = None
    return lambda layout: CharacteristicCards(
        characteristics(),
        p,
        captions,
        LAYOUTS[layout][1],
        inspect,
        edit,
        typed,
        roll,
        banner() if banner is not None else None,
    )


def saved_on(
    saga: Saga,
    record: Character | Familiar | Creature,
    header: Callable[[], SheetHeader],
    run: RunRedrawn,
) -> Edit:
    """A page's finished edits: the score set on `record`
    (forms.characteristic.set_characteristic) and saved by the page's
    `header`, asked for when an edit finishes (the header holds the
    cards, so it is built after this)."""
    return lambda name, score, move: header().save(
        set_characteristic(saga, record, name, score), name, move, run
    )


def carry_on(page: QWidget, name: str, move: int, inspected: bool) -> None:
    """On `page` drawn again after `name`'s edit was saved: its header's
    cards carry on (CharacteristicCards.carry_on); a page with no header
    (another page drawn in its place) has nothing to carry on."""
    header = getattr(page, "header", None)
    if isinstance(header, SheetHeader):
        header.cards_widget().carry_on(name, move, inspected)


class SheetHeader(QWidget):
    """The header of a sheet with Characteristics (a character's, a
    familiar's, a creature's) on its HeaderGrid (`grid`): the portrait's `frame`, the
    `info` row and the cards' `side` in their places, the cards laid out
    as chosen (`lay`), following the Codex under it once told to. The
    window chooses its form (set_compact): compact, the `title` (the name
    in `info`) takes one row, the portrait is COMPACT_PICTURE wide, any
    seal (a familiar's Might) is smaller and the cards sit in one row
    whatever was chosen."""

    def __init__(
        self,
        frame: Frame,
        info: QWidget,
        side: QWidget,
        cards: CardsFor,
        title: NameTitle | None = None,
    ) -> None:
        super().__init__()
        self.grid = HeaderGrid(self)
        self.codex: Codex | None = None
        self.cards = cards
        self.frame, self.title = frame, title
        self.compact = False
        self.grid.place("portrait", frame)
        self.grid.place("info", info)
        self.grid.place("side", side)
        self.lay()

    def set_compact(self, compact: bool) -> None:
        """Take the compact form (or the full one); nothing to do when it
        is already in that form."""
        if compact == self.compact:
            return
        self.compact = compact
        if self.title is not None:
            self.title.set_compact(compact)
        self.frame.set_compact(compact)
        compact_figures(self, compact)
        self.grid.set_compact(compact)
        self.lay()

    def lay(self, layout: str = "") -> None:
        """Lay the cards out as `layout`, or as last chosen (in one row
        while compact), keeping the chosen card outlined and any score
        being typed open in its card, as typed."""
        old = self.grid.widget_at("cards")
        chosen = layout or characteristics_layout()
        cards = self.cards(ONE_ROW if self.compact else chosen)
        editing = None
        if isinstance(old, CharacteristicCards):
            cards.chooser.choose(old.chooser.index)
            editing = old.take_edit()
        self.grid.place("cards", cards)
        if editing is not None:
            # Shown now, not when the grid is next laid out, so the field
            # takes the focus.
            cards.show()
            cards.resume(*editing)

    def cards_widget(self) -> CharacteristicCards:
        """The cards as laid out now (lay places them as it is built)."""
        cards = self.grid.widget_at("cards")
        assert isinstance(cards, CharacteristicCards)
        return cards

    def switch(self, p: Palette) -> QWidget:
        """The Manage chapter's One row / Two rows switch for this header."""
        return layout_switch(p, self.lay)

    def follow(self, codex: Codex) -> None:
        """Keep the cards' track starting past the Codex's rail: told
        whenever an edge is dragged or the Codex is resized. (Bound
        methods, so Qt lets go of them when the header goes.)"""
        self.codex = codex
        codex.splitterMoved.connect(self.fit)
        codex.resized.connect(self.fit)
        codex.inspector.shown.connect(self.let_go)
        self.fit()

    def let_go(self) -> None:
        """The inspector shows something else: the chosen card lets go of
        its outline (CharacteristicCards.let_go)."""
        self.cards_widget().let_go()

    def save(
        self, command: Command | None, name: str, move: int, run: RunRedrawn
    ) -> None:
        """Save `name`'s finished edit by running `command` (None: the
        score is unchanged, nothing to run), then carry on on the page
        drawn again: the next card edited after Tab, or the card shown in
        the inspector again at its new score if it was shown there. A
        change answered No leaves the page as it was, and carries on
        there."""
        cards = self.cards_widget()
        inspected = cards.chosen() == name
        if command is None:
            cards.carry_on(name, move, inspected)
            return
        redrawn = False

        def drawn(page: QWidget) -> None:
            nonlocal redrawn
            redrawn = True
            carry_on(page, name, move, inspected)

        run(command, redrawn=drawn)
        if not redrawn and self.isVisible():
            cards.carry_on(name, move, inspected)

    def fit(self, *_moved: int) -> None:
        """Set the left track from the Codex's rail as it is now, with the
        rule beside it: rail_width, as the Codex may not have laid the rail
        out at it yet, or none if the rail is dragged shut."""
        codex = self.codex
        if codex is None:
            return
        rail = codex.rail_width() if codex.sizes()[0] else 0
        self.grid.set_rail(rail + codex.handleWidth())
