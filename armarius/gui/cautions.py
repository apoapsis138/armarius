"""The "are you sure" questions a person has asked not to be asked again: the
tick on each, and the part of Settings that brings them all back.

The names are kept with this computer's own settings, never in a saga.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import get_args

from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QVBoxLayout, QWidget

from .. import paths, settings
from ..port import Caution
from .acts import act_button
from .style.pieces import heading as heading_font
from .style.pieces import serif, set_ink, text
from .style.tokens import HEADING, VALUE, L, S
from .themes import Palette

ASK_NO_MORE = "Do not ask this again"
_CAUTIONS: frozenset[Caution] = frozenset(get_args(Caution))


def is_off(caution: Caution | None) -> bool:
    return caution is not None and caution in settings.cautions_off()


def turn_off(
    caution: Caution | None,
    tick: QCheckBox | None,
    window: QWidget,
    tell: Callable[[str, str], None],
) -> None:
    """Ask `caution` no more if `tick` says so, and say it in any Settings that
    `window` has open; `tell` is told if that can't be kept."""
    if caution is None or tick is None or not tick.isChecked():
        return
    try:
        settings.turn_off_caution(caution)
    except OSError as error:
        # start-up: load the notice only on a settings write failure.
        from .notice import reason

        tell("This Choice Wasn't Saved", reason(error, paths.settings_file()))
    for part in window.findChildren(CautionsPart):
        part.refresh()


def tick_over(column: QVBoxLayout, caution: Caution | None) -> QCheckBox | None:
    """The tick that turns that question off, at the foot of `column`; None for
    a question that is always asked."""
    if caution is None:
        return None
    tick = QCheckBox(ASK_NO_MORE)
    tick.setFont(serif(VALUE))
    column.addWidget(tick)
    return tick


class CautionsPart(QWidget):
    """How many of the questions are turned off, and the button that turns them
    on again; hidden while none is. `failed` is told of settings that can't be written."""

    def __init__(self, p: Palette, failed: Callable[[OSError], None]) -> None:
        super().__init__()
        self._failed = failed
        column = QVBoxLayout(self)
        column.setContentsMargins(0, S, 0, 0)
        column.setSpacing(S)
        self._heading = text("Cautions", p["heading"], heading_font(HEADING, p))
        column.addWidget(self._heading)
        self.says = text("", p["label"], serif(VALUE, italic=True), wrap=True)
        self._row = QHBoxLayout()
        self._row.setSpacing(L)
        self._row.addWidget(self.says, 1)
        self.reset = act_button("Reset Cautions", p, self._reset, "Settings")
        self._row.addWidget(self.reset)
        column.addLayout(self._row)
        self.refresh()

    def refresh(self) -> None:
        """Say what is turned off now."""
        off = len(_CAUTIONS.intersection(settings.cautions_off()))
        words, them = ("question", "it") if off == 1 else ("questions", "them")
        self.says.setText(
            f'You turned off {off} "Are you sure?" {words}. '
            f"Reset {them} to be asked again."
        )
        self.setVisible(bool(off))

    def _reset(self) -> None:
        try:
            settings.reset_cautions()
        except OSError as error:
            self._failed(error)
        self.refresh()

    def set_palette(self, p: Palette) -> None:
        set_ink(self._heading, p["heading"])
        self._heading.setFont(heading_font(HEADING, p))
        set_ink(self.says, p["label"])
        fresh = act_button("Reset Cautions", p, self._reset, "Settings")
        self._row.replaceWidget(self.reset, fresh)
        self.reset.deleteLater()
        self.reset = fresh
        self.refresh()
