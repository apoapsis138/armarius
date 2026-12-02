"""What the saga page's Stories chapter shows, worked out from the saga's
records: Story due, the chapter's title, and each story the filter lets
through as a card (its kind and state, its lead and next stage, its
kind's icon). The story-side counterpart of the Region's sheet
(sheets/region.py)."""

from __future__ import annotations

from .. import stories, story_filter, viewing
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


# -- a story as a card --


def card_subtitle(story: Neighbour) -> str:
    """ "Threat · Moving", "Tale · Told": its kind and how it stands."""
    return f"{stories.kind(story).name} · {stories.state(story)}"


def card_facts(saga: Saga, story: Neighbour) -> list[Fact]:
    """Its lead under its kind's label, when it has one, and its next
    stage: the storyguide's both, as on the story's own page."""
    if not viewing.storyguide_reads(story):
        return []
    lead = stories.lead_fact(saga, story)
    upcoming = stories.next_text(saga, story)
    return [
        *([lead] if lead.value else []),
        *([Fact("Next", upcoming)] if upcoming else []),
    ]


def icon_concept(story: Neighbour) -> str:
    """The artwork concept its card shows, by kind: "tale", "threat",
    "opportunity"."""
    return stories.kind(story).name.lower()


def more_cards(held_back: int) -> tuple[str, str]:
    """The card that draws the rest of the stories: its title and the
    line under it ("Show 2 more", "The rest of the Stories")."""
    return f"Show {held_back} more", "The rest of the Stories"


def empty(saga: Saga) -> str:
    """What the chapter says in place of cards when the filter lets no
    story through: why, and what to do."""
    held = bool(story_filter.every(saga))
    if story_filter.active(saga) and held:
        return NOTHING_MATCHES
    if held:
        return "Every story here is told: the State filter shows them."
    return "None yet: add a tale, a threat or an opportunity here."
