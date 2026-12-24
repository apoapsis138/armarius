"""The desktop's Ahead: what is coming, a season to a column and a card
to an entry (ahead.py works it out), with the storyguide's own calendar
entries added, edited and deleted here (forms/ahead.py). The saga's
Seasons page shows the whole saga, with a chip per kind of entry; a
covenant's Seasons chapter only what concerns it."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import (
    QGridLayout,
    QVBoxLayout,
    QWidget,
)

from .. import ahead, deeds, hermetic_projects, seat, section_verbs
from ..commands import Act
from ..forms import ahead as ahead_forms
from ..forms import hunting as hunting_forms
from ..forms import travel as travel_forms
from ..models import SEASONS, Covenant, Saga, season_order
from ..models.saga import AheadShow
from ..sections import AHEAD_SECTION, COV_AHEAD_SECTION
from .cards import ClickableCard, edit_button
from .character_sheet import section
from .editing import Chooser, Run, verb_buttons
from .medallions import Medallion, beside
from .pages import action_rows
from .style.pieces import serif, text
from .style.tokens import LABEL, VALUE, M, S
from .themes import Palette
from .widgets.layouts import chip_row

#: Seasons shown across: a year to a row.
ACROSS = len(SEASONS)

Inspect = Callable[[str, str, str], None]


def _chips(saga: Saga, p: Palette, run: Run) -> QWidget:
    """Show: a chip per kind of entry, the one shown lit."""

    def pick(show: AheadShow) -> Callable[[], None]:
        def apply() -> None:
            saga.ahead_show = show

        return lambda: run(Act(apply))

    return chip_row(
        "Show",
        [(show, show == saga.ahead_show, pick(show)) for show in ahead.SHOWS],
        p,
    )


def _edge(p: Palette, entry: ahead.Entry) -> str | None:
    if entry.show == ahead.STORIES:
        return p["text-warning"]
    if entry.show in (ahead.TRIBUNAL, ahead.EVERYTHING):
        return p["heading"]
    return None


def ahead_section(
    saga: Saga,
    p: Palette,
    run: Run,
    inspect: Inspect,
    covenant: Covenant | None = None,
) -> QWidget:
    """Ahead (for `covenant`, or the whole saga with its chips): each
    season's entries as cards, Add, Edit and Delete for the storyguide's
    own, and the span."""
    found = ahead.shown(saga, covenant)
    chooser = Chooser()
    cards: list[ClickableCard] = []
    body = QWidget()
    column = QVBoxLayout(body)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(S)
    if covenant is None:
        column.addWidget(_chips(saga, p, run))
    grid_box = QWidget()
    grid_box.setObjectName("calendar")
    grid = QGridLayout(grid_box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(M)
    grid.setVerticalSpacing(M)
    row_index = 0
    first_year = saga.current_year
    seasons = ahead.by_season(found)
    # Only the seasons from the first to the last that hold anything, so
    # a span with Winter alone isn't pushed into the page's right quarter.
    used = [SEASONS.index(season) for _year, season, _entries in seasons]
    first_used = min(used, default=0)
    across = max(used, default=ACROSS - 1) - first_used + 1
    for year, season, entries in seasons:
        cell = QWidget()
        cell_column = QVBoxLayout(cell)
        cell_column.setContentsMargins(0, 0, 0, 0)
        cell_column.setSpacing(S)
        now = season_order(season=season, year=year) == ahead.now(saga)
        cell_column.addWidget(
            beside(
                Medallion(saga, season, year, p, radius=16, now=now),
                text(
                    ahead.season_text(saga, year, season),
                    p["heading"] if now else p["label"],
                    serif(LABEL, bold=now),
                ),
                gap=4,
            )
        )
        for entry in entries:
            card = ClickableCard(p, pad=8, edge=_edge(p, entry))
            card.column.addWidget(
                text(entry.title, p["foreground"], serif(VALUE), wrap=True)
            )
            index = row_index
            row_index += 1

            def clicked(entry: ahead.Entry = entry, index: int = index) -> None:
                chooser.choose(index)
                inspect(
                    entry.title,
                    f"{entry.season} {entry.year} · {entry.show}",
                    ahead.detail_text(saga, entry),
                )

            card.clicked = clicked
            cards.append(card)
            cell_column.addWidget(card)
        cell_column.addStretch(1)
        # A year to a row and a season to a column, as a calendar.
        grid.addWidget(cell, year - first_year, SEASONS.index(season) - first_used)
    for column_index in range(across):
        grid.setColumnStretch(column_index, 1)

    def outline(chosen: int | None) -> None:
        for index, card in enumerate(cards):
            card.set_chosen(index == chosen)

    chooser.listeners.append(outline)
    if found:
        column.addWidget(grid_box)
    else:
        column.addWidget(
            text(
                "Nothing coming in this span: add your own.",
                p["dim"],
                serif(VALUE, italic=True),
            )
        )
    ops = (
        section_verbs.ops_of(saga, saga)[AHEAD_SECTION]
        if covenant is None
        else section_verbs.ops_of(saga, covenant)[COV_AHEAD_SECTION]
    )
    buttons = verb_buttons(ops, chooser, run, p)
    return section(
        ahead.title(saga, covenant),
        p,
        body,
        edits={"Looking ahead": lambda: run(ahead_forms.looking_form(saga))},
        buttons=buttons,
    )


def undertakings_section(
    saga: Saga, p: Palette, run: Run, covenant: Covenant | None = None
) -> QWidget:
    """Undertakings (for `covenant`, or the whole saga): what the troupe
    sets out to do besides the seasons' plans, each button beside a line
    on what it does. A covenant begins its Hermetic Projects here; anyone
    works out a journey, and hunts and seeks along the road."""
    notes = deeds.UNDERTAKING_NOTES
    rows: list[tuple[QWidget, str]] = []
    if covenant is not None and not seat.read_only():
        rows.append(
            (
                edit_button(
                    hermetic_projects.BEGIN_PROJECT,
                    p,
                    lambda: run(hermetic_projects.begin_form(saga, covenant)),
                    "more",
                ),
                notes["begin_project"],
            )
        )
    rows += [
        (
            edit_button(
                "Travel", p, lambda: run(travel_forms.travel(saga, covenant)), "more"
            ),
            notes["travel"],
        ),
        (
            edit_button(
                hunting_forms.HUNT_TITLE,
                p,
                lambda: run(hunting_forms.hunt_on_journey(saga, covenant)),
                "more",
            ),
            notes["hunt"],
        ),
        (
            edit_button(
                hunting_forms.AREA_LORE_TITLE,
                p,
                lambda: run(hunting_forms.area_lore_on_journey(saga, covenant)),
                "more",
            ),
            notes["area_lore"],
        ),
    ]
    return section(deeds.UNDERTAKINGS, p, action_rows(rows, p))
