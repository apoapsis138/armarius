"""What the saga page's Stories chapter shows, worked out from the saga's
records: Story due, the chapter's title, and its
stories the filter lets through. The story-side counterpart of the
Region's sheet (sheets/region.py)."""

from __future__ import annotations

from .. import stories, story_filter, viewing
from ..grids import Grid
from ..models import Neighbour, Saga
from ..page_lists import NOTHING_MATCHES
from ..references import Fact


def _soonest(saga: Saga) -> tuple[Neighbour, str] | None:
    """The story whose next dated stage comes soonest, of every story the
    viewer may read, whatever the filters, and its words."""
    due = [
        (found, n)
        for n in story_filter.every(saga)
        if (found := stories.due(saga, n)) is not None
    ]
    if not due:
        return None
    (_when, words), story = min(due, key=lambda pair: pair[0])
    return story, words


def story_due(saga: Saga) -> str:
    """The story whose next stage comes soonest: "The Hollow Crown,
    Winter 1220"; "" if none has a dated stage to come (and for the
    players, who never see what is still to come)."""
    soonest = _soonest(saga)
    return soonest[1] if soonest else ""


def due_story(saga: Saga) -> Neighbour | None:
    """The story Story due names, to open from the chapter."""
    soonest = _soonest(saga)
    return soonest[0] if soonest else None


def facts(saga: Saga) -> list[Fact]:
    """The chapter's facts, over its filter bar: Story due, for a
    storyguide (the players never see what is still to come)."""
    if not viewing.storyguide_reads():
        return []
    return [Fact("Story due", story_due(saga))]


def title(saga: Saga) -> str:
    """ "Stories (5)", the open ones, or "(2 of 5)" while filtered: of
    those the list chooses among (the told ones only when asked for)."""
    shown = len(story_filter.shown(saga))
    if not story_filter.active(saga):
        return f"Stories ({shown})"
    return f"Stories ({shown} of {len(story_filter.pool(saga))})"


def grid(saga: Saga) -> Grid:
    """The stories the filter lets through: each one's kind, name, state
    and its next stage due."""
    rows = [
        [
            stories.kind(found).name,
            found.name,
            stories.state(found),
            stories.next_text(saga, found),
        ]
        for found in story_filter.shown(saga)
    ]
    held = bool(story_filter.every(saga))
    filtered = story_filter.active(saga) and held
    return Grid(
        ["Kind", "Name", "State", "Next stage due"],
        rows,
        list(range(len(rows))),
        NOTHING_MATCHES
        if filtered
        else "Every story here is told: the State filter shows them."
        if held
        else "None yet: add a tale, a threat or an opportunity here.",
        caps=[12, 28, 8, 0],
        filtered=filtered,
    )
