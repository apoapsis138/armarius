"""Take Up the Tale on a chosen row, for either front-end: a story in the
Region's Stories, a covenant's Diary line naming an open story, or a
story on Needs You (story_chapters writes the chapter). On a story's own
page it acts on the story (story_chapters.take_up). A Diary line naming
a story also opens it (open_story).

Pattern: Strategy as a dict, one function per list, each finding what
its chosen row takes up."""

from __future__ import annotations

from collections.abc import Callable

from .. import attention, stories, story_chapters, story_filter, story_lines
from ..commands import Act, Command, Go, Refuse
from ..models import Covenant, Neighbour, Saga
from ..references import ref
from ..sections import ATTENTION_SECTION, COV_DIARY_TAB, REGION_STORIES_SECTION

_NONE = Refuse(story_chapters.TAKE_UP, "Choose a story under way first.")


def _under_way(story: object) -> bool:
    return stories.is_story(story) and not (
        stories.is_told(story) or stories.is_dormant(story)
    )


def _region(saga: Saga, row: int, _covenant: Covenant | None) -> Command | None:
    found = story_filter.shown(saga)
    if not 0 <= row < len(found) or not _under_way(found[row]):
        return None
    return story_chapters.take_up(saga, found[row])


def _diary(saga: Saga, row: int, covenant: Covenant | None) -> Command | None:
    if covenant is None or not 0 <= row < len(covenant.diary):
        return None
    story = story_lines.story_of(saga, covenant.diary[row])
    if story is None or not _under_way(story):
        return None
    return story_chapters.take_up(saga, story)


def _attention(saga: Saga, row: int, _covenant: Covenant | None) -> Command | None:
    found = attention.items(saga)
    if not 0 <= row < len(found) or found[row].take_up is None:
        return None
    take_up = found[row].take_up
    assert take_up is not None
    return take_up()


#: Each list Take Up the Tale is offered on, and what its row takes up.
LISTS: dict[str, Callable[[Saga, int, Covenant | None], Command | None]] = {
    REGION_STORIES_SECTION: _region,
    COV_DIARY_TAB: _diary,
    ATTENTION_SECTION: _attention,
}


def offered(
    saga: Saga, section: str, row: int | None, covenant: Covenant | None
) -> bool:
    """Whether the chosen row of `section` can be taken up."""
    found = LISTS.get(section)
    return (
        found is not None and row is not None and found(saga, row, covenant) is not None
    )


def command(
    saga: Saga, section: str, row: int | None, covenant: Covenant | None
) -> Command:
    """Take Up the Tale on `section`'s chosen row."""
    found = LISTS.get(section)
    step = found(saga, row, covenant) if found is not None and row is not None else None
    return step if step is not None else _NONE


#: The covenant Diary's verb that opens the story a line names.
OPEN_STORY = "Open the Story"


def _line_story(saga: Saga, covenant: Covenant, row: int | None) -> Neighbour | None:
    if row is None or not 0 <= row < len(covenant.diary):
        return None
    return story_lines.story_of(saga, covenant.diary[row])


def opens_story(saga: Saga, covenant: Covenant, row: int | None) -> bool:
    """Whether the covenant's Diary line at `row` names a story (its
    Story Event, or a chapter of it)."""
    return _line_story(saga, covenant, row) is not None


def open_story(saga: Saga, covenant: Covenant, row: int | None) -> Command:
    """Open the story the covenant's Diary line at `row` names."""
    found = ref(_line_story(saga, covenant, row))
    if found is None:
        return Refuse(OPEN_STORY, "Choose a line of a story first.")
    return Act(lambda: Go(found))
