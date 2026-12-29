"""Laying widgets out in rows that wrap, and clearing them away."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from functools import partial

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLayout,
    QLayoutItem,
    QPushButton,
    QWidget,
    QWidgetItem,
)

from ..places import at
from ..plain_text import plain_label
from ..style.pieces import NameTitle, serif, text
from ..style.sheet import styled
from ..style.tokens import HINT, XS, S
from ..themes import Palette


def rule(p: Palette) -> QWidget:
    """A thin line across, in the theme's rule colour: between parts of a
    page, or rows of a list."""
    line = plain_label()
    line.setFixedHeight(1)
    styled(line, p, "rowRule")
    return line


def button_row(*buttons: QWidget, align_right: bool = False) -> QWidget:
    """Buttons side by side with no outer margin: left-aligned (with spare
    room at the end) or right-aligned."""
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(S)
    if align_right:
        row.addStretch(1)
    for button in buttons:
        row.addWidget(button)
    if not align_right:
        row.addStretch(1)
    return box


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
    # start-up: load pill widgets only when building a filter chip row.
    from ..style.pills import FILTER, pill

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


def choice_chips(
    label: str,
    values: Iterable[str],
    pick: Callable[[str], None],
    p: Palette,
    *place: str,
) -> QWidget:
    """A `chip_row` to choose one of `values` from, none lit yet: a click calls
    `pick` with its words. Each chip is at `place`, by its words."""
    row = chip_row(label, [(each, False, partial(pick, each)) for each in values], p)
    for chip in row.findChildren(QPushButton):
        at(chip, *place, chip.text())
    return row


def relight_chips(row: QWidget, lit: Sequence[bool], p: Palette) -> None:
    """Light a `chip_row`'s chips again, in order, without drawing the row
    again: a page that keeps its row (so the chip clicked keeps the focus)
    calls it as the choice changes."""
    # start-up: load chip styling only when relighting a chip row.
    from ..style.pills import light_chip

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
