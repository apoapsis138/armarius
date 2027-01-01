"""The change of season, and the show made of it: the dial, its weather and the
season's sound.

Pattern: Observer. A `SeasonWatch` tells of each change of a saga's season,
whoever made it and wherever the saga is open, so nothing that moves the date
knows of the show. Each desktop puts it on by its own computer's settings.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import shiboken6
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QWidget

from ..calendarium import SeasonYear, season_of
from ..records import SEASONS, MedallionSet, SagaInfo
from . import widgets

if TYPE_CHECKING:
    from .season_dial import SeasonDial
    from .window import MainWindow


@dataclass(frozen=True, slots=True)
class SeasonTurn:
    now: SeasonYear
    back: bool
    medallions: MedallionSet


def _in_order(of: SeasonYear) -> tuple[int, int]:
    return of.year, SEASONS.index(of.season)


class SeasonWatch(QObject):
    """Compares a saga's season with the one last seen, `info`'s at first."""

    turned = Signal(SeasonTurn)

    def __init__(self, info: SagaInfo, parent: QObject) -> None:
        super().__init__(parent)
        self._seen = season_of(info.date)

    def see(self, info: SagaInfo) -> None:
        was, now = self._seen, season_of(info.date)
        if now != was:
            self._seen = now
            back = _in_order(now) < _in_order(was)
            self.turned.emit(SeasonTurn(now, back, info.medallions))


class SeasonShow:
    """Puts on `window`'s show, one at a time: a new one ends the last."""

    def __init__(self, window: MainWindow) -> None:
        self._window = window
        self._dial: SeasonDial | None = None
        #: What had the keyboard before the dial took it.
        self._focus: QWidget | None = None
        self._place = widgets.Place()

    def play(self, turn: SeasonTurn) -> None:
        """Show `turn` over its saga's page. Over Help there is only its
        sound, as somebody is reading."""
        window = self._window
        if window.saga is None and not window.in_joined:
            return
        # start-up: load the dial and the sounds only when a season turns.
        from .season_dial import sound_the_season, turn_the_dial

        self.stop()
        if window.help.page is not None:
            sound_the_season(turn.now.season)
            return
        self._focus = window.focusWidget()
        self._place = widgets.focused(window.page())
        area = window.sheet_layout.geometry()
        self._dial = turn_the_dial(window, area, turn, window.palette_, self._over)

    def stop(self) -> None:
        if self._dial is not None and shiboken6.isValid(self._dial):
            self._dial.finish()

    def _over(self, dial: SeasonDial) -> None:
        """Give the keyboard back, unless it has gone elsewhere since."""
        self._dial = None
        focus, self._focus = self._focus, None
        if self._window.focusWidget() is not dial:
            return
        page = self._window.page()
        # One drawn again since is hidden, and deleted soon after.
        if focus is not None and shiboken6.isValid(focus) and focus.isVisible():
            focus.setFocus()
        elif not widgets.refocus(page, self._place):
            widgets.focus_rail(page)
