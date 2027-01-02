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
from ..port.diary import MOST_SEARCHED, DiaryPage, diary_section, narrowed_by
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

#: Reads a page of whichever Diary is listed, narrowed so and starting from that
#: `older` of the page before, None for the newest; None if it can't be had.
type ReadPage = Callable[[Narrowing, int | None, Deliver[DiaryPage | None]], None]

KEY: Final = "Diary"
_UNREAD: Final = "The Diary can't be read from the host now."


@dataclass(frozen=True, slots=True, kw_only=True)
class DiaryListing:
    """How the reader left the list while the page stays open."""

    #: What the bar asks for.
    asked: Narrowing = field(default_factory=Narrowing)
    #: The pages listed, and what they answered: not yet `asked` while that is read.
    pages: tuple[DiaryPage, ...] = ()
    answered: Narrowing = field(default_factory=Narrowing)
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
    """A Diary, and whose it is only `read` knows. Its filters are kept as
    `kept_as`."""

    def __init__(
        self,
        kept_as: str,
        p: Palette,
        picks: Picks,
        ask: Ask,
        read: ReadPage,
        left: DiaryListing,
    ) -> None:
        super().__init__()
        self.kept_as, self.p, self.picks, self.ask = kept_as, p, picks, ask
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
        same = self._asked() == left.answered
        self._fetch(max(len(left.pages), 1) if same else 1)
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
            self.kept_as,
            self.p,
            partial(self._fetch, 1),
            words=asked.words,
            show_all=asked.show_all,
            facets=_offered(page, asked),
            search_delay_ms=TYPING_RESTS,
        )
        self.bar.search.setMaxLength(MOST_SEARCHED)
        self._column.insertWidget(1, self.bar)

    def _add_older(self) -> None:
        if self._asked() == self._left.answered:
            self._fetch(len(self._left.pages) + 1, self._left.pages)
        else:
            self._fetch(1)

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
            if so_far and page.count != so_far[0].count:
                # Entries came or went between the two, and they don't meet.
                self._fetch(wanted)
                return
            pages = (*so_far, page)
            if page.older and len(pages) < wanted:
                go_on(pages)
            else:
                self._list(asked, pages)

        def go_on(so_far: tuple[DiaryPage, ...]) -> None:
            older = so_far[-1].older if so_far else None
            self._read(asked, older, partial(came, so_far))

        go_on(so_far)

    def _list(self, asked: Narrowing, pages: tuple[DiaryPage, ...]) -> None:
        if self.bar is None:
            self._give_bar(pages[0], asked)
            if self._asked() != asked:
                # The filters last kept, which the page doesn't answer.
                self._fetch(1)
                return
        left, held = self._left, self._said
        if held is None or (left.answered, left.pages) != (asked, pages):
            self._left = replace(left, asked=asked, answered=asked, pages=pages)
            more = left.answered == asked and pages[: len(left.pages)] == left.pages
            self._draw(held=held if more else None)

    def _lose(self, asked: Narrowing) -> None:
        """Keep what is listed, unless it answers something else."""
        if self._left.pages and self._left.answered == asked:
            return
        self._left = replace(self._left, asked=asked, answered=asked, pages=())
        self._draw(_UNREAD)

    def _draw(self, instead: str = "", *, held: SectionView | None = None) -> None:
        """List the pages, or say something `instead`. Those of `held` are still
        the first of them, if it is given."""
        pages, asked = self._left.pages, self._left.answered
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
        self._listed = self._put(self._rows(listed, held), self._listed)
        self.older.setVisible(bool(pages and pages[-1].older))

    def _rows(self, listed: SectionView, held: SectionView | None) -> QWidget:
        """Its rows, with the one chosen still so: the first if that is gone."""
        picks, keys = self.picks, [entry.key for entry in listed.entries]
        chosen = picks.chosen
        ours = chosen is not None and chosen.section == KEY
        key = chosen.key if chosen and ours else self._left.chosen
        self._left = replace(self._left, chosen="")
        if held is not None:
            # By its place, as older lines that read the same take its key.
            was = [entry.key for entry in held.entries]
            key = keys[was.index(key)] if key in was else key
        picks.clear_listed(KEY)
        picks.add({Pick(KEY, each.key): each for each in listed.entries})
        if not listed.entries:
            rows: QWidget = (said := dim_line(listed.empty, self.p))
            said.setWordWrap(True)
        else:
            rows = row_table(listed, self.p, picks, self.ask, stretch=2)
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


def _offered(page: DiaryPage, asked: Narrowing) -> dict[str, tuple[str, ...]]:
    """What the bar offers over `page`, with what is chosen already though no entry
    has it any more."""
    return {
        name: values
        if (chosen := asked.chosen.get(name)) in (None, *values)
        else (*values, chosen)
        for name, values in narrowed_by(page).items()
    }
