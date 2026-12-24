"""Drop-downs whose open list shows its longest value whole, however narrow
they stand.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from PySide6.QtCore import QSize
from PySide6.QtGui import QFontMetricsF
from PySide6.QtWidgets import QComboBox, QSpinBox, QStyle, QStyleOptionComboBox

from ...catalog_filters import HIGHEST_LEVEL, LOWEST_LEVEL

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
