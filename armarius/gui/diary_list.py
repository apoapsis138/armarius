"""The one Diary list every Diary page draws: a character's, a laboratory's,
a covenant's and a Tribunal's. The bar and what is said over it are the same on each;
each page brings only its own steps, how the entries the bar lets through
are drawn and what an empty Diary shows."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtWidgets import QVBoxLayout, QWidget

from ..commands import Choice
from ..page_lists import PageList
from .filter_bar import FilterBar, page_list_bar
from .style.pieces import serif, text
from .style.tokens import VALUE
from .themes import Palette
from .widgets.layouts import clear_layout


def diary_list(
    page: PageList,
    entries: Sequence[Choice],
    p: Palette,
    draw: Callable[[list[int]], QWidget],
    empty: Callable[[], QWidget],
) -> tuple[FilterBar, QWidget]:
    """The filter bar of `page` over a Diary's `entries` (page_lists), and
    the box under it. Whenever the search or a filter changes, `draw` gets
    the places in the Diary of the entries let through (in the order
    listed), even none, so a page can let go of what it showed; the box
    holds what it drew, what the bar says should none be left, or `empty`
    for a Diary with nothing in it, which has no bar, since it would filter
    nothing. The filters come back as last chosen."""
    holder = QVBoxLayout()
    holder.setContentsMargins(0, 0, 0, 0)
    box = QWidget()
    box.setLayout(holder)

    def show(passing: list[Choice], said: str) -> None:
        drawn = draw([entry.value for entry in passing])
        clear_layout(holder)
        holder.addWidget(
            drawn
            if passing
            else text(said, p["dim"], serif(VALUE, italic=True))
            if entries
            else empty()
        )

    bar = page_list_bar(page, lambda: entries, p, show)
    bar.setVisible(bool(entries))
    return bar, box
