"""A story told: Resolve asks for the ending, writes it in each troupe
covenant's Diary and marks the story Told; told stories leave the
Region's Stories unless the filter asks for them."""

from __future__ import annotations

from ars_magica_manager import neighbours, stories, story_chapters, story_filter
from ars_magica_manager.commands import Confirm, Form, Then
from ars_magica_manager.models import CHAPTER, Neighbour, Saga
from ars_magica_manager.page_lists import STATE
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


def test_a_told_story_is_not_resolved_again_nor_taken_up() -> None:
    saga = everything_saga()
    tale = _tale(saga)
    _resolve(saga, tale)
    assert not isinstance(story_chapters.resolve_command(saga, tale), Confirm)
    assert not isinstance(story_chapters.take_up(saga, tale), Form)
