"""The Diary a page of it at a time: its bar, the entries the bar lets through,
newest first, and **Older Entries** to list more under them. What narrows it is
asked of where the Diary is kept, and only the newest answer is drawn.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from functools import partial
from typing import Final

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget
from shiboken6 import isValid

from ..port import Entry, SectionView
from ..port.diary import (
    MOST_SEARCHED,
    DiaryAsk,
    DiaryPage,
    asked_by,
    diary_section,
    narrowed_by,
)
from ..port.filters import Narrowing
from .acts import Ask, act_button, act_buttons
from .filter_bar import FilterBar
from .picks import Pick, Picks, Shown
from .places import at, focused, has_focus, refocus
from .row_tables import row_table
from .sections import dim_line, section
from .source import TYPING_RESTS
from .style.pieces import serif
from .style.tokens import VALUE, M, S
from .themes import Palette
from .waiting import Deliver
from .widgets.inspector import Manner
from .widgets.layouts import discard

#: Reads a page of a Diary; None if it can't be had.
type ReadDiary = Callable[[DiaryAsk, Deliver[DiaryPage | None]], None]

KEY: Final = "Diary"
_OUT_OF_REACH: Final = "The Diary can't be read while the host is out of reach."


@dataclass(frozen=True, slots=True, kw_only=True)
class DiaryListing:
    """How the reader left the list while the page stays open."""

    asked: Narrowing = field(default_factory=Narrowing)
    #: The pages listed, which answered `asked`.
    pages: tuple[DiaryPage, ...] = ()
    #: The key of the entry chosen; empty for none.
    chosen: str = ""


def diary_shown(p: Palette, ask: Ask) -> Shown:
    """How the Inspector shows an entry, with what may be done to it."""

    def buttons(entry: Entry) -> QWidget | None:
        if not entry.acts:
            return None
        box = QWidget()
        along = QHBoxLayout(box)
        along.setContentsMargins(0, M, 0, 0)
        along.setSpacing(S)
        for act in entry.acts:
            does = partial(ask, act)
            along.addWidget(act_button(act.label, p, does, "Inspector", act.in_full))
        along.addStretch(1)
        return box

    return Shown(manner=Manner(quiet=True), extra=buttons)


class DiaryList(QWidget):
    """The Diary of `character_id`, as `left` to start with."""

    def __init__(
        self,
        character_id: str,
        p: Palette,
        picks: Picks,
        ask: Ask,
        read: ReadDiary,
        left: DiaryListing,
    ) -> None:
        super().__init__()
        self.character_id, self.p, self.picks, self.ask = character_id, p, picks, ask
        self._read, self._left = read, left
        #: How many times it was asked for: only the newest answer is wanted.
        self._turn = 0
        self.bar: FilterBar | None = None
        self._head, self._listed = QWidget(), QWidget()
        self._said: SectionView | None = None
        self.older = at(QPushButton("Older Entries"), KEY, "older")
        self.older.setObjectName("edit")
        self.older.setFont(serif(VALUE))
        self.older.setCursor(Qt.CursorShape.PointingHandCursor)
        self.older.clicked.connect(self._add_older)
        column = self._column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(S)
        column.addWidget(self._head)
        column.addWidget(self._listed)
        column.addWidget(self.older, 0, Qt.AlignmentFlag.AlignHCenter)
        self.older.hide()
        if left.pages:
            self._give_bar(left.pages[0], left.asked)
        self._fetch(max(len(left.pages), 1))
        if self._said is None:
            self._draw()

    def as_left(self) -> DiaryListing:
        chosen = self.picks.chosen
        ours = chosen.key if chosen is not None and chosen.section == KEY else ""
        return replace(self._left, asked=self._asked(), chosen=ours)

    def _asked(self) -> Narrowing:
        return self.bar.asked if self.bar is not None else self._left.asked

    def _give_bar(self, page: DiaryPage, asked: Narrowing) -> None:
        self.bar = FilterBar(
            SectionView(key=KEY, title=KEY, columns=(), entries=()),
            "character_diary",
            self.p,
            partial(self._fetch, 1),
            words=asked.words,
            show_all=asked.show_all,
            facets=narrowed_by(page),
            search_delay_ms=TYPING_RESTS,
        )
        self.bar.search.setMaxLength(MOST_SEARCHED)
        self._column.insertWidget(1, self.bar)

    # Reading it

    def _add_older(self) -> None:
        self._fetch(len(self._left.pages) + 1, self._left.pages)

    def _fetch(self, wanted: int, so_far: tuple[DiaryPage, ...] = ()) -> None:
        """Read on from `so_far` until there are `wanted` pages, or no more."""
        self._turn += 1
        turn, asked = self._turn, self._asked()

        def came(so_far: tuple[DiaryPage, ...], page: DiaryPage | None) -> None:
            if not isValid(self) or turn != self._turn:
                return
            if page is None:
                self._lose(asked)
                return
            pages = (*so_far, page)
            if page.older and len(pages) < wanted:
                go_on(pages)
            else:
                self._list(asked, pages)

        def go_on(so_far: tuple[DiaryPage, ...]) -> None:
            older = so_far[-1].older if so_far else None
            ask = asked_by(asked, self.character_id, older=older)
            self._read(ask, partial(came, so_far))

        go_on(so_far)

    def _list(self, asked: Narrowing, pages: tuple[DiaryPage, ...]) -> None:
        if self.bar is None:
            self._give_bar(pages[0], asked)
            if self._asked() != asked:
                # The filters last kept, which the page doesn't answer.
                self._fetch(1)
                return
        left = self._left
        if self._said is None or (left.asked, left.pages) != (asked, pages):
            self._left = replace(left, asked=asked, pages=pages)
            self._draw()

    def _lose(self, asked: Narrowing) -> None:
        """Keep what is listed, unless it answers something else."""
        if self._left.pages and self._left.asked == asked:
            return
        self._left = replace(self._left, asked=asked, pages=())
        self._draw(_OUT_OF_REACH)

    # Drawing it

    def _draw(self, instead: str = "") -> None:
        pages, asked = self._left.pages, self._left.asked
        listed = (
            diary_section(pages, show_all=asked.show_all)
            if pages
            else SectionView(key=KEY, title=KEY, columns=(), entries=(), empty=instead)
        )
        before, self._said = self._said, listed
        if before is None or (before.title, before.acts) != (listed.title, listed.acts):
            buttons = act_buttons(listed, self.p, self.ask)
            head = section(listed.title, self.p, buttons=buttons)
            self._head = self._put(head, self._head)
        if self.bar is not None:
            self.bar.setVisible(bool(instead or (pages and pages[0].every)))
            if pages:
                self.bar.offer(narrowed_by(pages[0]))
                self.bar.show_count(pages[0].count, pages[0].total)
        self._listed = self._put(self._rows(listed), self._listed)
        self.older.setVisible(bool(pages and pages[-1].older))

    def _rows(self, listed: SectionView) -> QWidget:
        """Its rows, with the one chosen still so: the first if that is gone."""
        picks, keys = self.picks, [entry.key for entry in listed.entries]
        chosen = picks.chosen
        ours = chosen is not None and chosen.section == KEY
        key = chosen.key if chosen and ours else self._left.chosen
        self._left = replace(self._left, chosen="")
        picks.clear_listed(KEY)
        picks.add({Pick(KEY, each.key): each for each in listed.entries})
        if not listed.columns:
            rows: QWidget = dim_line(listed.empty, self.p)
        else:
            rows = row_table(listed, self.p, picks, self.ask, adds=(), stretch=2)
        if key and keys:
            picks.choose(KEY, key if key in keys else keys[0], quietly=True)
        elif ours:
            picks.clear()
        return rows

    def _put(self, new: QWidget, old: QWidget) -> QWidget:
        """`new` where `old` was, with the keyboard where it was on that."""
        place = focused(self) if has_focus(old) else None
        self._column.replaceWidget(old, new)
        discard(old)
        if place is not None:
            refocus(self, place)
        return new
