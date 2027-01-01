"""Going to the Seasons page and back: the year it is turned to, and where it was
opened from.

Pattern: Memento. What was on show is kept as `MainWindow.go` takes it, and given
back to it unread.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..calendarium import SeasonYear
from ..port.pages import PageAsk
from ..port.seasons_page import SeasonsView
from .open_saga import SEASONS
from .source import page_if_readable
from .waiting import later
from .widgets import codex_of

if TYPE_CHECKING:
    from .window import MainWindow


class SeasonsVisit:
    def __init__(self, window: MainWindow) -> None:
        self._window = window
        #: None for the last year played.
        self._year: int | None = None
        #: None for the page above it on the trail.
        self._before: tuple[str | None, str | None, bool] | None = None

    def forget(self) -> None:
        self._year = self._before = None

    def asks(self) -> PageAsk:
        return PageAsk(kind="seasons", year=self._year)

    def open(self) -> None:
        """Open the page at the last season played."""
        if self._window.slot != SEASONS:
            self._before = None
        self._year = None
        self._window.open_page(SEASONS)
        # The window turns it to the chapter last on show.
        if (codex := codex_of(self._window.current_page())) is not None:
            codex.open_chapter(codex.chapters()[0])

    def show_played(self, season: SeasonYear) -> None:
        """Open the page at the season just played, from which Back returns to
        the page on show before. A move that stopped within the season, or a
        season in which nobody did anything, leaves that page on show."""
        window, year = self._window, self._year
        played = self.turned_to(season.year)
        self._year = year
        if played is None or played.seasons[0].title != str(season):
            return
        before = self._before
        if window.slot != SEASONS:
            before = window.character_id, window.slot, window.making
        self.open()
        self._before = before

    def turned_to(self, year: int) -> SeasonsView | None:
        """The page turned to `year`; None if it can't be read now."""
        self._year, source = year, self._window.changes.source
        if source is None:
            return None

        def unread() -> None:
            # The page is being drawn or turned, and is then drawn to say why.
            later(self._window, self._window.redraw_in_place)

        page = page_if_readable(source, self.asks(), unread)
        view = page.view if page else None
        return view if isinstance(view, SeasonsView) and view.shown == year else None

    def back(self) -> bool:
        """Return to where the page was opened from, if that isn't the page
        above it; whether it was."""
        if self._window.slot != SEASONS or self._before is None:
            return False
        self._window.go(*self._before)
        return True
