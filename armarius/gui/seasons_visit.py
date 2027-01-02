"""Going to the Seasons page and back: the years it is turned to, and where it
was opened from.

Pattern: Memento. What was on show is kept as `MainWindow.go` takes it, and given
back to it unread.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..calendarium import SeasonYear
from ..port.downtime import DowntimeForm
from ..port.forms import ActForm, DowntimeRun
from ..port.move_forms import AdvanceSeasonForm
from ..port.pages import PageAsk
from ..port.seasons_page import SeasonsView
from .open_saga import SEASONS
from .source import page_if_readable
from .waiting import later
from .widgets import codex_of

if TYPE_CHECKING:
    from PySide6.QtWidgets import QWidget

    from .window import MainWindow


class SeasonsVisit:
    def __init__(self, window: MainWindow) -> None:
        self._window = window
        #: None for the page above it on the trail.
        self._before: tuple[str | None, str | None, bool] | None = None
        #: The last run of downtime asked for from here.
        self.downtime: DowntimeRun | None = None

    def forget(self) -> None:
        self._before = self.downtime = None

    def asks(self, before: QWidget | None) -> PageAsk:
        """The page at the year `before` has on show, if it is that page to be
        drawn again, or else at the last year played."""
        # start-up: load SeasonsPage only when opening the Seasons page.
        from .seasons_page import SeasonsPage

        year = before.year if isinstance(before, SeasonsPage) else None
        return PageAsk(kind="seasons", year=year, downtime=self.downtime)

    def open(self) -> None:
        """Open the page at the last season played."""
        if self._window.slot != SEASONS:
            self._before = None
        self._window.open_page(SEASONS, at_first=True)
        # Opened from itself, it is at the chapter that was on show.
        if (codex := codex_of(self._window.current_page())) is not None:
            codex.open_chapter(codex.chapters()[0])

    def show_after(self, moved: ActForm) -> None:
        """Open the page at the last season `moved` played, if it played any."""
        match moved:
            case AdvanceSeasonForm():
                self._show_played(moved.ends)
            case DowntimeForm():
                if self.downtime and (last := self.downtime.last_played):
                    self._show_played(last)
            case _:
                pass

    def _show_played(self, season: SeasonYear) -> None:
        """Open the page at the season just played, from which Back returns to
        the page on show before. A move that stopped within the season, or a
        season in which nobody did anything, leaves that page on show."""
        window, played = self._window, self.turned_to(season.year)
        if played is None or played.seasons[0].title != str(season):
            return
        before = self._before
        if window.slot != SEASONS:
            before = window.character_id, window.slot, window.making
        self.open()
        self._before = before

    def turned_to(self, year: int) -> SeasonsView | None:
        """The page turned to `year`; None if it can't be read now."""
        source = self._window.changes.source
        if source is None:
            return None

        def unread() -> None:
            # The page is being drawn or turned, and is then drawn to say why.
            later(self._window, self._window.redraw_in_place)

        page = page_if_readable(source, PageAsk(kind="seasons", year=year), unread)
        view = page.view if page else None
        return view if isinstance(view, SeasonsView) and view.shown == year else None

    def back(self) -> bool:
        """Return to where the page was opened from, if that isn't the page
        above it; whether it was."""
        if self._window.slot != SEASONS or self._before is None:
            return False
        self._window.go(*self._before)
        return True
