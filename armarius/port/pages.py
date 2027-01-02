"""Whichever page of a saga a front-end asks for, read whole in one snapshot:
the desktop reads it from the saga it has open, and a Remote seat is sent the
same one by its host.

Pattern: Facade over the page views. A page that is gone, or was never open to
the viewer, gives the one it is reached from.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Literal

from ..catalog import Catalog
from ..seats import Viewer
from ..settings import SavedSagaSettings
from ..store import SagaReads
from .forms import DowntimeRun
from .new_character import made_to_change
from .saga import SagaView, saga_view
from .saga_content import SagaContentView, saga_content_view
from .seasons_page import SeasonsView, seasons_view
from .sheet import SheetView
from .views import character_sheet
from .worksheet import WorksheetView, character_worksheet
from .xp_table import Typed, XpRows, xp_table_rows

#: "made" is the sheet of someone just made, or their worksheet if that is where
#: they are changed first.
PageKind = Literal["saga", "content", "seasons", "sheet", "worksheet", "made"]


@dataclass(frozen=True, slots=True, kw_only=True)
class PageAsk:
    """Which page, with what was typed on it and not saved."""

    kind: PageKind = "saga"
    #: Whose sheet or worksheet it is; empty for a page of the saga's own.
    character_id: str = ""
    #: The month the saga's Calendarium is turned to, as its view counts them;
    #: None for the saga's own.
    month: int | None = None
    #: The year the Seasons page is turned to; None for the last one played.
    year: int | None = None
    #: The last run of downtime asked for from there, to say where it stopped.
    downtime: DowntimeRun | None = None
    #: The year chosen in each stage given year by year.
    chosen_years: Mapping[str, int | None] = field(
        default_factory=dict[str, int | None]
    )
    #: What is typed in each stage's table, and the year it was typed for.
    typed: Mapping[str, Typed] = field(default_factory=dict[str, Typed])
    ages: Mapping[str, int | None] = field(default_factory=dict[str, int | None])


@dataclass(frozen=True, slots=True, kw_only=True)
class Page:
    view: SagaView | SagaContentView | SeasonsView | SheetView | WorksheetView
    #: Each table of a worksheet's steps with what was typed in it.
    tables: Mapping[str, XpRows] = field(default_factory=dict[str, XpRows])
    #: Whether anything typed was let go, as the saga has changed under it.
    superseded: bool = False


def read_page(
    saga: SagaReads,
    viewer: Viewer,
    catalog: Catalog,
    ask: PageAsk,
    *,
    saved_settings: Callable[[], SavedSagaSettings | None] | None = None,
) -> Page:
    """The page `ask` names as `viewer` may have it. `saved_settings` gives this
    computer's own, for the saga's page."""
    with saga.snapshot():
        kind = ask.kind
        if kind == "content":
            return Page(view=saga_content_view(saga, viewer, catalog))
        if kind == "seasons":
            played = seasons_view(
                saga, viewer, catalog, year=ask.year, downtime=ask.downtime
            )
            return Page(view=played)
        if kind == "made" and made_to_change(saga, ask.character_id):
            kind = "worksheet"
        if kind == "worksheet":
            made = character_worksheet(
                saga, viewer, ask.character_id, catalog, chosen_years=ask.chosen_years
            )
            if made is not None:
                return _worksheet(saga, viewer, catalog, ask, made)
        sheet = (
            character_sheet(saga, viewer, ask.character_id, catalog)
            if ask.character_id
            else None
        )
        lost = any(typed.is_changed for typed in ask.typed.values())
        if sheet is not None:
            return Page(view=sheet, superseded=lost)
        kept = saved_settings() if saved_settings is not None else None
        front = saga_view(
            saga,
            viewer,
            catalog,
            saved_settings=kept,
            month=ask.month,
            downtime=ask.downtime,
        )
        return Page(view=front, superseded=lost)


def _worksheet(
    saga: SagaReads,
    viewer: Viewer,
    catalog: Catalog,
    ask: PageAsk,
    made: WorksheetView,
) -> Page:
    tables: dict[str, XpRows] = {}
    superseded = False
    for table in (step.table for step in made.steps if step.table is not None):
        stage, typed = table.stage_id, ask.typed.get(table.stage_id)
        rows: XpRows | None = None
        if typed is not None and ask.ages.get(stage, table.age) != table.age:
            superseded |= typed.is_changed
        elif typed is not None:
            rows = xp_table_rows(
                saga, viewer, made.id, stage, catalog, typed, age=table.age
            )
            superseded |= rows is not None and typed.was_dropped_from(rows.typed)
        tables[stage] = rows or table.initial_rows()
    return Page(view=made, tables=tables, superseded=superseded)
