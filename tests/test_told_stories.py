"""A story told: Resolve asks for the ending, writes it in each troupe
covenant's Diary and marks the story Told; told stories leave the
Region's Stories unless the filter asks for them."""

from __future__ import annotations

import random

from ars_magica_manager import (
    ahead,
    neighbours,
    stories,
    story_chapters,
    story_filter,
    world_turns,
)
from ars_magica_manager.commands import Confirm, Form, Then
from ars_magica_manager.models import CHAPTER, Neighbour, Saga
from ars_magica_manager.page_lists import KIND, STATE
from ars_magica_manager.sheets import region as region_sheet
from tests.sagas import everything_saga


def _tale(saga: Saga) -> Neighbour:
    saga.covenants[0].played = True
    tale = neighbours.add(saga, "story", "The Miller's Daughter")
    tale.details = {"story_kind": "Tale"}
    return tale


def _resolve(saga: Saga, tale: Neighbour, words: str = "She wed the miller.") -> None:
    confirm = story_chapters.resolve_command(saga, tale)
    assert isinstance(confirm, Confirm)
    then = confirm.apply()
    assert isinstance(then, Then) and isinstance(then.step, Form)
    then.step.apply({"year": 1221, "season": "Spring", "words": words})


def test_resolve_marks_the_story_told_and_writes_its_ending() -> None:
    saga = everything_saga()
    tale = _tale(saga)
    _resolve(saga, tale)
    assert stories.is_told(tale)
    assert stories.state(tale) == "Told"
    covenant = saga.covenants[0]
    ending = covenant.diary[-1]
    assert (ending.category, ending.story_id) == (CHAPTER, tale.id)
    assert (ending.year, ending.season, ending.details) == (
        1221,
        "Spring",
        "She wed the miller.",
    )


def test_a_told_story_leaves_the_stories_list_until_the_filter_asks() -> None:
    saga = everything_saga()
    tale = _tale(saga)
    _resolve(saga, tale)
    assert tale.name not in [n.name for n in story_filter.shown(saga)]
    assert tale.name not in [r[1] for r in region_sheet.stories_grid(saga).rows]
    story_filter.choose(saga, {STATE: "Told"})
    assert [n.name for n in story_filter.shown(saga)] == [tale.name]


def test_the_stories_title_counts_no_hidden_told_story() -> None:
    """Filtered by kind, "n of m" counts only the stories the list could
    show: told ones not, until the State filter asks for them."""
    saga = everything_saga()
    _resolve(saga, _tale(saga))
    untold = len([n for n in story_filter.every(saga) if not stories.is_told(n)])
    story_filter.choose(saga, {KIND: "Threat"})
    threats = len(story_filter.shown(saga))
    assert region_sheet.stories_title(saga) == f"Stories ({threats} of {untold})"
    story_filter.choose(saga, {STATE: "Told"})
    every = len(story_filter.every(saga))
    assert region_sheet.stories_title(saga) == f"Stories (1 of {every})"


def test_a_told_story_is_not_resolved_again_nor_taken_up() -> None:
    saga = everything_saga()
    tale = _tale(saga)
    _resolve(saga, tale)
    assert not isinstance(story_chapters.resolve_command(saga, tale), Confirm)
    assert not isinstance(story_chapters.take_up(saga, tale), Form)


def test_a_told_threat_moves_no_more() -> None:
    """The Hollow Crown, told, has no stage ahead and none comes as the
    world turns."""
    saga = everything_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    assert any("The Hollow Crown" in e.title for e in ahead.entries(saga))
    story_chapters.tell(saga, crown)
    assert not any("The Hollow Crown" in e.title for e in ahead.entries(saga))
    saga.current_season = "Winter"
    found = world_turns.proposals(saga, random.Random(1))
    assert not any("The Hollow Crown" in p.text for p in found)


def test_a_told_story_is_never_due_nor_counted_under_way() -> None:
    """The Hollow Crown, told, leaves the Region's Story due and the
    Tribunal's count of stories under way."""
    saga = everything_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    under_way, dormant = stories.counts(saga)
    assert stories.due(saga, crown) is not None
    story_chapters.tell(saga, crown)
    assert stories.due(saga, crown) is None
    assert stories.counts(saga) == (under_way - 1, dormant)


def test_a_told_story_is_counted_neither_under_way_nor_dormant() -> None:
    saga = everything_saga()
    tale = _tale(saga)
    tale.details["dormant"] = True
    before = stories.counts(saga)
    story_chapters.tell(saga, tale)
    assert stories.counts(saga) == (before[0], before[1] - 1)


def test_a_told_track_story_is_no_place_trigger_s_clock() -> None:
    saga = everything_saga()
    hunt = neighbours.add(saga, "story", "The Wild Hunt")
    hunt.details = {"story_kind": "Threat", "movement": "Along a track"}
    assert stories.tied(hunt)
    story_chapters.tell(saga, hunt)
    assert not stories.tied(hunt)


def test_a_damaged_told_mark_reads_as_not_told() -> None:
    saga = everything_saga()
    tale = _tale(saga)
    tale.details["told"] = {"year": "soon"}
    assert stories.told(tale) is None and not stories.is_told(tale)
