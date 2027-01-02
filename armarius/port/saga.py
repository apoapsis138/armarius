"""A saga's own page as one viewer may have it: the characters and covenants
they may know of, each in brief.

Pattern: Read Model, as the character sheet's is (`views.py`): worked out
afresh for one viewer, and nothing in it says that something was left out.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from ..calendarium import SeasonYear, season_of
from ..catalog import Catalog
from ..commands import auras_today
from ..commands.season_work import order_of
from ..records import UNNAMED, Character, Covenant, SagaInfo
from ..rules import age
from ..seats import DESKTOP, TABLE, SeenCharacter, Viewer, readable
from ..settings import SavedSagaSettings
from ..store import SagaReads
from .creation import called, characters_by_name, covenants_by_name
from .days_away import days_away_act
from .downtime import DowntimeStopped, downtime_act, downtime_stopped
from .forms import Act, DowntimeRun
from .health_forms import rest_everyone
from .month_grid import MonthGridView, month_grid
from .move_forms import date_panel
from .needs_you import NeedsYouGroup, needs_you
from .new_character import NewCharacterForm
from .places import PlacesView, places_view
from .printing import has_player
from .saga_content import in_play
from .saga_settings import SagaSettingsView, saga_settings_view
from .sheet import Fact, PageView, SeenContext, Summary
from .views import what_they_are


@dataclass(frozen=True, slots=True, kw_only=True)
class NamedView:
    """A record a page only names."""

    id: str
    name: str


@dataclass(frozen=True, slots=True, kw_only=True)
class PersonView(NamedView):
    """A character in brief."""

    subtitle: str
    detail: str = ""
    #: A magus's House, by catalog id; empty for none.
    house: str = ""
    #: Their portrait, a kept Picture's name; empty for none.
    portrait: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class SagaView(PageView):
    #: Who runs it, if that is said, and the season it has reached.
    subtitle: str
    description: str
    summary: Summary
    #: Every character the viewer may know of, by name.
    people: tuple[PersonView, ...]
    #: Those of them in no covenant the viewer may know of.
    unassigned: tuple[PersonView, ...]
    covenants: tuple[NamedView, ...]
    #: Making another character; None for the table at once, who are no one to
    #: make one for.
    new_character: Act | None
    #: Whether any of them has a player, so there is a troupe to print.
    prints_troupe: bool
    #: For a storyguide; None for a player.
    rest_everyone: Act | None
    calendarium: MonthGridView
    #: What waits for the viewer, each group with something in it.
    needs_you: tuple[NeedsYouGroup, ...]
    #: Saying who was away this season, for a storyguide; None for a player.
    days_away: Act | None
    #: Playing seasons one after another, for a storyguide; None for a player.
    run_downtime: Act | None
    #: Where the last run of downtime stopped, while that waits for something.
    downtime_stopped: DowntimeStopped | None
    seasons_played: tuple[Fact, ...]
    #: How many of the saga's own sources are in play.
    saga_sources: str
    #: Whether the viewer runs it.
    runs: bool
    #: The Saga Settings chapter, for a storyguide; None for a player.
    settings: SagaSettingsView | None = None
    #: The saga's Places; None for a player who knows of none.
    places: PlacesView | None = None


def byline(info: SagaInfo) -> str:
    """The line under a saga's name: who runs it, if named, and its season."""
    season = season_of(info.date)
    return (
        f"Storyguide {info.storyguide}  ·  {season}" if info.storyguide else str(season)
    )


def saga_view(
    saga: SagaReads,
    viewer: Viewer,
    catalog: Catalog,
    *,
    saved_settings: SavedSagaSettings | None = None,
    month: int | None = None,
    downtime: DowntimeRun | None = None,
) -> SagaView:
    """The saga's own page as `viewer` may have it. `saved_settings` is the
    host desktop's local preset and is ignored unless `viewer == DESKTOP`.
    `month` is the one the Calendarium is turned to, as its view counts them;
    None for the saga's own. `downtime` is the last run the viewer asked for."""
    with saga.snapshot():
        info, own = saga.info(), saga.saga_sources()
        covenants = readable(saga, Covenant, viewer)
        characters = readable(saga, Character, viewer)
        places = auras_today(saga, catalog, viewer)
        panel = date_panel(saga, viewer)
        calendarium = month_grid(saga, viewer, catalog, month)
        waiting = needs_you(saga, viewer, catalog)
        stopped = downtime_stopped(saga, viewer, catalog, downtime)
        played = seasons_over(saga, characters, season_of(info.date))
    known = {record.id for record in (*covenants, *characters)} | places.keys()
    read = characters_by_name(characters, viewer, known)
    people = tuple(_person(each, info, catalog) for each in read)
    named = covenants_by_name(covenants, viewer, known)
    subtitle = byline(info)
    runs = viewer.role == "storyguide"
    local = viewer == DESKTOP
    preset = saved_settings if local else None
    now = season_of(info.date)
    return SagaView(
        saga_name=info.name,
        season=now.season,
        year=now.year,
        panel=panel,
        book_codes=catalog.codes,
        medallions=info.medallions,
        subtitle=subtitle,
        description=info.description,
        summary=Summary(
            title=info.name,
            subtitle=subtitle,
            facts=(
                Fact(label="Covenants", value=str(len(named))),
                Fact(label="Characters", value=str(len(people))),
            ),
        ),
        people=people,
        unassigned=tuple(
            person
            for person, each in zip(people, read, strict=True)
            if not each.character.covenant_id
        ),
        covenants=tuple(
            NamedView(id=each.record.id, name=each.record.name or UNNAMED)
            for each in named
        ),
        new_character=Act(label="New Character", form=NewCharacterForm())
        if viewer != TABLE
        else None,
        prints_troupe=any(has_player(each) for each in read),
        rest_everyone=rest_everyone(viewer, characters),
        saga_sources=in_play(own, catalog),
        runs=runs,
        settings=saga_settings_view(info, preset, catalog, local=local)
        if runs
        else None,
        places=places_view(places, named, viewer),
        calendarium=calendarium,
        needs_you=waiting,
        days_away=days_away_act(viewer, now),
        run_downtime=downtime_act(viewer, now),
        downtime_stopped=stopped,
        seasons_played=_played(played),
    )


def seasons_over(
    saga: SagaReads, whose: Iterable[Character], now: SeasonYear
) -> list[SeasonYear]:
    """Each season before `now` that ended with one of theirs worked out, the
    last first."""
    played = saga.played_seasons({each.id for each in whose})
    over = [each for each in played if order_of(each) < order_of(now)]
    return sorted(over, key=order_of, reverse=True)


def _played(played: list[SeasonYear]) -> tuple[Fact, ...]:
    last = played[0] if played else None
    return (
        Fact(label="Years", value=str(len({each.year for each in played}))),
        Fact(label="Last", value=str(last) if last else "None"),
    )


def _person(
    seen_character: SeenCharacter, info: SagaInfo, catalog: Catalog
) -> PersonView:
    viewed = SeenContext(saga=info, seen=seen_character, catalog=catalog)
    character = viewed.character
    years = age(viewed.rules)
    return PersonView(
        id=character.id,
        name=called(seen_character),
        subtitle=what_they_are(seen_character, catalog),
        detail="" if years is None else f"Age {years}",
        house=character.house or "" if character.type == "magus" else "",
        portrait=character.portrait or "",
    )
