"""The desktop Seasons page: what is coming (Ahead), what is waiting on
the storyguide (Needs You), the saga's past seasons, and the results of
the season just advanced.

It is a Codex: the rail starts with Ahead (gui/ahead.py) and Needs You
(attention.py), then lists the seasons, newest first (the season just
played out first of all, even when the saga keeps no records); a
season's chapter shows its record (seasons.record_table), grouped by
covenant, a row a person.
"""

from __future__ import annotations

from functools import partial

from PySide6.QtWidgets import QVBoxLayout, QWidget

from .. import (
    attention,
    page_summary,
    seasons,
    section_verbs,
    story_chapters,
    viewing,
    world_turns,
)
from ..forms import advance as advance_forms
from ..forms import take_up as take_up_forms
from ..markup import escape
from ..models import Saga, SeasonRecord
from ..sections import ATTENTION_SECTION, WORLD_TURNS_SECTION
from .ahead import ahead_section, undertakings_section
from .editing import Run
from .medallions import Medallion, beside
from .pages import page_header
from .record_sections import table_section
from .sheet_parts import TextBlock
from .style.pieces import scrolling_page, serif, text
from .style.tokens import HEADING, VALUE, L, M, S
from .themes import Palette
from .widgets.codex import Codex
from .widgets.tables import table_view

#: The chapter of the season just played out.
RESULTS = "Just played"
#: What changed in each player character over the season just played.
CHANGED = "What changed"

#: The chapter of what is coming.
AHEAD = "Ahead"

#: The chapter of what is waiting on the storyguide.
NEEDS_YOU = "Needs You"


class SeasonsPage(QWidget):
    """`saga`'s seasons; `played`, the season just advanced, comes first
    with the line saying what advancing did."""

    def __init__(
        self,
        saga: Saga,
        p: Palette,
        played: advance_forms.Played | None = None,
        run: Run = lambda _command: None,
    ) -> None:
        super().__init__()
        self.saga, self.p, self.run = saga, p, run
        records = list(reversed(viewing.season_records(saga)))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(L, M, M, S)
        outer.setSpacing(S)
        self.header = page_header(
            "Seasons",
            f"It is {saga.current_season} {saga.current_year} · "
            f"{len(records)} season(s) recorded",
            p,
            "season",
            emblem=Medallion(
                saga, saga.current_season, saga.current_year, p, radius=24, now=True
            ),
        )
        outer.addWidget(self.header)
        self.codex = Codex(p, page_summary.seasons(saga))
        # Each chapter is built when first on show (Codex.add).
        if played is not None:
            record = played.advanced.record
            self.codex.add(
                RESULTS,
                "season",
                partial(self._record, record, played.message, results=True),
            )
            if records and records[0] is record:
                records = records[1:]
            if played.changed:
                self.codex.add(
                    CHANGED, "season", partial(self._changed, played.changed)
                )
        self.codex.add(AHEAD, "season", self._ahead)
        if viewing.reads(part="section-attention"):
            self.codex.add(NEEDS_YOU, "season", self._needs_you)
        for record in records:
            self.codex.add(
                seasons.record_label(saga, record),
                "season",
                partial(self._record, record),
            )
        if not records and played is None:
            outer.addWidget(
                text(
                    "No seasons recorded yet: they're kept as seasons are "
                    "advanced (Advance Season, under the chapters)."
                    if saga.keep_season_records
                    else "Season records are off (the saga's settings): new seasons "
                    "aren't kept here.",
                    p["dim"],
                    serif(VALUE, italic=True),
                    wrap=True,
                )
            )
        outer.addWidget(self.codex, 1)

    def _ahead(self) -> QWidget:
        """What is coming, then each yearly step's entry, to undo."""
        saga, p = self.saga, self.p
        turns = list(reversed(saga.world_turns))

        def show(row: int) -> None:
            self.codex.inspect(
                world_turns.entry_title(turns[row]),
                "The world turned",
                world_turns.turn_text(turns[row]),
            )

        return scrolling_page(
            p,
            ahead_section(saga, p, self.run, self.codex.inspect),
            undertakings_section(saga, p, self.run),
            table_section(
                world_turns.turns_title(saga),
                world_turns.turns_grid(saga).table(),
                section_verbs.ops_of(saga, saga)[WORLD_TURNS_SECTION],
                p,
                self.run,
                empty="Nothing yet: each Winter, Advance Season asks what the "
                "year brought.",
                on_choose=show,
            ),
        )

    def _needs_you(self) -> QWidget:
        """What is waiting on the storyguide: a row each, Open going to
        the record it is dealt with on or opening the form that deals
        with it."""
        saga = self.saga
        found = attention.items(saga)

        def show(row: int) -> None:
            self.codex.inspect(
                found[row].title, found[row].need, attention.text(saga, row)
            )

        return scrolling_page(
            self.p,
            table_section(
                attention.title(saga),
                attention.grid(saga).table(),
                section_verbs.ops_of(saga, saga)[ATTENTION_SECTION],
                self.p,
                self.run,
                empty=attention.grid(saga).empty,
                on_choose=show,
                nouns=("Add", attention.OPEN_TITLE, "Delete"),
                more=[
                    (
                        story_chapters.TAKE_UP,
                        "more",
                        lambda row: take_up_forms.command(
                            saga, ATTENTION_SECTION, row, None
                        ),
                        lambda row: take_up_forms.offered(
                            saga, ATTENTION_SECTION, row, None
                        ),
                    )
                ],
            ),
        )

    def chapters(self) -> list[str]:
        return self.codex.chapters()

    def _changed(self, changed: tuple[tuple[str, tuple[str, ...]], ...]) -> QWidget:
        """What changed in each player character over the season just
        played, one paragraph each."""
        p = self.p
        return scrolling_page(
            p,
            *(
                TextBlock(f"[b]{escape(name)}:[/] {escape('; '.join(lines))}.", p)
                for name, lines in changed
            ),
        )

    def _record(
        self, record: SeasonRecord, message: str = "", *, results: bool = False
    ) -> QWidget:
        p = self.p
        parts: list[QWidget] = []
        if message:
            parts.append(TextBlock(message, p))
        parts.append(
            beside(
                Medallion(self.saga, record.season, record.year, p, radius=20),
                text(
                    f"{record.season} {record.year}",
                    p["heading"],
                    serif(HEADING, bold=True),
                ),
            )
        )
        if viewing.record_lines(self.saga, record):
            parts.append(
                table_view(seasons.record_table(self.saga, record), p, lambda _: None)
            )
        else:
            parts.append(
                TextBlock("[dim]Nobody's season was planned or applied.[/]", p)
            )
        if results:
            parts.append(
                TextBlock(f"[dim]{advance_forms.records_note(self.saga)}[/]", p)
            )
        return scrolling_page(p, *parts)
