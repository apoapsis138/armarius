"""The Seasons page: a chapter for each year played, with what everyone did in
each of its seasons, and for every ten finished years a bookcase with a volume
for each.

Pattern: Composite. A chapter is a stack of parts, each drawn from the part the
port hands over, and one the port adds later is drawn as it is. Only the years
turned to are read.
"""

from __future__ import annotations

from collections.abc import Callable, Collection
from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPushButton, QTableView, QVBoxLayout, QWidget

from ..port import Act, SectionView
from ..port.seasons_page import PlayedPart, PlayedSeason, SeasonsView, YearsChapter
from .acts import wire_row_actions
from .bookcase import Bookcase
from .cards import PageHeader
from .downtime_stopped import downtime_stopped_part
from .picks import Pick, Picks
from .places import at
from .season_panel import SeasonPanel
from .sections import dim_line, link_line
from .style.pieces import chapter_title, scrolling_page, serif, text
from .style.sheet import styled
from .style.tokens import LABEL, VALUE, L, M, S
from .themes import Palette
from .widgets import Codex
from .widgets.ledgers import mark_key, rows_model, rows_view
from .widgets.rows import ROW_HEIGHT

#: The least each column is wide, so that the seasons' lists line up, but for the
#: one that takes the room that is left; and the most, past which its words wrap.
_LEAST, _ROOM, _MOST = (120, 180, 0, 170), 2, 240
_NOTHING_PLAYED = "No seasons have been played."
_UNREAD = "This year can't be read now."


def _lists_in(view: SeasonsView | None) -> set[str]:
    """The key of every list in its year."""
    seasons = view.seasons if view else ()
    parts = (part for season in seasons for part in season.parts)
    return {part.listed.key for part in parts if part.listed is not None}


class SeasonsPage(QWidget):
    """Drawn again after a change, it is given the page `before` it, and has the
    same volumes and lists open."""

    def __init__(
        self,
        view: SeasonsView,
        p: Palette,
        ask: Callable[[Act], object],
        turn: Callable[[int], SeasonsView | None],
        open_character: Callable[[str], None],
        before: QWidget | None = None,
    ) -> None:
        """`turn` gives the page turned to another year, or None if it can't be
        read now."""
        super().__init__()
        self.view, self.p, self.ask = view, p, ask
        self._turn, self._open_character = turn, open_character
        #: The year of each decade's open volume, by its chapter's title.
        self.volumes: dict[str, int] = {}
        #: The folding lists that are open, by their keys.
        self.unfolded: set[str] = set()
        #: The chapters whose year couldn't be read, which are tried again when
        #: turned to again.
        self._unread: set[YearsChapter] = set()
        self.codex = Codex(p, view.summary, book_codes=view.book_codes)
        self.codex.set_foot(SeasonPanel(view, p, ask))
        self.codex.before_turn = self._drop_unread
        self.picks = Picks(self.codex, {}, {})
        #: What was chosen on the page before, until its list is drawn or
        #: something else is chosen.
        self._chosen: Pick | None = None
        if isinstance(before, SeasonsPage):
            self._chosen = before.picks.chosen
            self.volumes, self.unfolded = before.volumes, before.unfolded
        for chapter in view.chapters:
            draw = self._decade if chapter.is_decade else self._year
            icon = "history" if chapter.is_decade else "calendar"
            self.codex.add(chapter.title, icon, partial(draw, chapter))
        if not view.chapters:
            empty = scrolling_page(p, dim_line(_NOTHING_PLAYED, p))
            self.codex.add("Seasons", "calendar", empty)
        self._header = PageHeader("The Seasons", view.subtitle, p, "calendar")
        column = QVBoxLayout(self)
        column.setContentsMargins(L, M, M, S)
        column.setSpacing(S)
        column.addWidget(self._header)
        column.addWidget(self.codex, 1)

    def set_compact(self, compact: bool) -> None:
        """Take less height, for a short window."""
        self._header.set_compact(compact)
        self.codex.set_compact(compact)

    @property
    def year(self) -> int | None:
        """The year on show; of a bookcase with no volume open, the one the page
        was last turned to."""
        if not self.view.chapters:
            return None
        chapter = self.view.chapters[max(self.codex.rail.currentRow(), 0)]
        if chapter.is_decade:
            return self.volumes.get(chapter.title, self.view.shown)
        return chapter.years[0]

    def _drop_unread(self) -> None:
        for chapter in self._unread:
            row = self.view.chapters.index(chapter)
            self.codex.rebuild_later(row, partial(self._year, chapter))
        self._unread.clear()

    def _year(self, chapter: YearsChapter) -> QWidget:
        view = self._read(chapter.years[0])
        if view is None:
            self._unread.add(chapter)
        stopped = self.view.downtime_stopped
        parts = self._seasons(view)
        if stopped and chapter is self.view.chapters[0]:
            parts.insert(0, downtime_stopped_part(stopped, self.p, self.ask))
        return scrolling_page(self.p, *parts)

    def _decade(self, chapter: YearsChapter) -> QWidget:
        p, opened = self.p, QWidget()
        column = QVBoxLayout(opened)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(M)

        in_volume: set[str] = set()

        def open_volume(key: str) -> None:
            self._let_go(in_volume)
            for listed in in_volume:
                self.picks.clear_listed(listed)
            view = self._read(int(key))
            self.volumes[chapter.title] = int(key)
            in_volume.clear()
            in_volume.update(_lists_in(view))
            while (item := column.takeAt(0)) is not None:
                if (old := item.widget()) is not None:
                    old.hide()
                    old.deleteLater()
            case.set_open(key)
            for part in self._seasons(view):
                column.addWidget(part)

        case = Bookcase(
            {str(year): str(year) for year in chapter.years}, p, open_volume
        )
        if (year := self.volumes.get(chapter.title)) in chapter.years:
            open_volume(str(year))
        return scrolling_page(p, chapter_title(chapter.title, p), case, opened)

    def _let_go(self, lists: Collection[str]) -> None:
        """Choose nothing, if what is chosen is in one of these lists."""
        if self.picks.chosen is not None and self.picks.chosen.section in lists:
            self.picks.clear()

    def _read(self, year: int) -> SeasonsView | None:
        return self.view if self.view.shown == year else self._turn(year)

    def _seasons(self, view: SeasonsView | None) -> list[QWidget]:
        """What was played in its year, a part for each season; None for one that
        can't be read now."""
        if view is None:
            return [dim_line(_UNREAD, self.p)]
        return [self._season(each) for each in view.seasons]

    def _season(self, season: PlayedSeason) -> QWidget:
        box = QWidget()
        column = QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(S)
        column.addWidget(chapter_title(season.title, self.p))
        for part in season.parts:
            if part.links:
                self._links(column, season, part)
            if part.listed is not None and part.is_folded:
                column.addWidget(self._folding(part.title, part.listed))
            elif part.listed is not None:
                column.addWidget(self._list(part.listed))
        return box

    def _links(
        self, column: QVBoxLayout, season: PlayedSeason, part: PlayedPart
    ) -> None:
        p = self.p
        column.addWidget(text(part.title, p["label"], serif(LABEL, caps=True)))
        for place, act in enumerate(part.links):

            def follow(_key: str, act: Act = act) -> None:
                self.ask(act)

            links, ink = [("go", act.label)], p["text-accent"]
            line = link_line("", links, ink, follow, plain=True)
            line.setAccessibleName(act.in_full or act.label)
            line.setIndent(S)
            column.addWidget(at(line, season.title, part.key, str(place)))

    def _list(self, listed: SectionView) -> QTableView:
        """Its entries as rows; a row's menu opens its character's sheet."""

        def chosen(key: str) -> None:
            self._chosen = None
            self.picks.choose(listed.key, key)

        keyed = {Pick(listed.key, each.key): each for each in listed.entries}
        self.picks.add(keyed)
        model = rows_model(
            listed.columns, [(each.key, each.cells) for each in listed.entries], ()
        )
        view = rows_view(model, self.p, chosen, stretch=_ROOM)
        view.setAccessibleName(listed.title)
        for column, least in enumerate(_LEAST[: len(listed.columns)]):
            if column != _ROOM:
                wide = min(view.columnWidth(column) + M, _MOST)
                view.setColumnWidth(column, max(least, wide))
        view.verticalHeader().setMinimumSectionSize(ROW_HEIGHT)
        view.horizontalHeader().sectionResized.connect(
            view.resizeRowsToContents, Qt.ConnectionType.QueuedConnection
        )

        def open_character() -> None:
            if self.picks.chosen is not None:
                self._open_character(self.picks.chosen.key)

        self.picks.listed(listed.key, partial(mark_key, view))
        opens = [("Open Character", open_character)]
        wire_row_actions(view, {}, opens, self.ask, chosen)
        if self._chosen is not None and self._chosen in keyed:
            before, self._chosen = self._chosen, None
            self.picks.choose(*before, quietly=True)
        return at(view, listed.key)

    def _folding(self, title: str, listed: SectionView) -> QWidget:
        """A line that opens the list under it, drawn once it is opened."""
        box, head = QWidget(), at(QPushButton(), listed.key, "heading")
        column = QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(S)
        styled(head, self.p, "fold-line")
        head.setFont(serif(VALUE))
        head.setCursor(Qt.CursorShape.PointingHandCursor)
        column.addWidget(head)
        drawn: list[QTableView] = []

        def show() -> None:
            is_open = listed.key in self.unfolded
            head.setText(f"{'▾' if is_open else '▸'} {title}")
            head.setAccessibleName(f"{title}, {'open' if is_open else 'folded'}")
            if is_open and not drawn:
                drawn.append(self._list(listed))
                column.addWidget(drawn[0])
            for each in drawn:
                each.setVisible(is_open)
            if not is_open:
                self._let_go({listed.key})

        def turn() -> None:
            self.unfolded ^= {listed.key}
            show()

        head.clicked.connect(turn)
        show()
        return box
