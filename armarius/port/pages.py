"""Whichever page of a saga a front-end asks for, read whole in one snapshot:
the desktop reads it from the saga it has open, and a Remote seat is sent the
same one by its host.

Pattern: Facade over the page views. A page that is gone, or was never open to
the viewer, gives the one it is reached from.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

from ..catalog import Catalog
from ..seats import Viewer
from ..settings import SavedSagaSettings
from ..store import SagaReads
from .saga import SagaView, saga_view
from .saga_content import SagaContentView, saga_content_view
from .sheet import SheetView
from .views import character_sheet
from .worksheet import WorksheetView, character_worksheet
from .xp_table import Typed, XpRows, xp_table_rows

PageKind = Literal["saga", "content", "sheet", "worksheet"]


@dataclass(frozen=True, slots=True, kw_only=True)
class PageAsk:
    """Which page, with what was typed on it and not saved."""

    kind: PageKind = "saga"
    #: Whose sheet or worksheet it is; empty for a page of the saga's own.
    character_id: str = ""
    #: The year chosen in each stage given year by year.
    chosen_years: Mapping[str, int | None] = field(
        default_factory=dict[str, int | None]
    )
    #: What is typed in each stage's table, and the year it was typed for.
    typed: Mapping[str, Typed] = field(default_factory=dict[str, Typed])
    ages: Mapping[str, int | None] = field(default_factory=dict[str, int | None])


@dataclass(frozen=True, slots=True, kw_only=True)
class Page:
    view: SagaView | SagaContentView | SheetView | WorksheetView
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
    saved_settings: SavedSagaSettings | None = None,
) -> Page:
    """The page `ask` names as `viewer` may have it."""
    with saga.snapshot():
        if ask.kind == "content":
            return Page(view=saga_content_view(saga, viewer, catalog))
        if ask.kind == "worksheet":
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
        return Page(
            view=sheet
            or saga_view(saga, viewer, catalog, saved_settings=saved_settings),
            superseded=any(typed.is_changed for typed in ask.typed.values()),
        )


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
