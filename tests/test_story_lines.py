"""Where a story starts: the makers make a story with its Story Event
line, and a saga saved before stories were records is moved on load, each
open line starting a waiting Tale."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import connections, neighbours, storage, stories, story_lines
from ars_magica_manager.models import (
    CHAPTER,
    GROWN_INTO_A_THREAT,
    STORY_EVENT,
    CovenantDiaryEntry,
    Saga,
    Scene,
)
from tests.sagas import everything_saga


def _line(entry_id: str, name: str, status: str, **more: Any) -> CovenantDiaryEntry:
    return CovenantDiaryEntry(
        1219,
        "Autumn",
        name,
        f"{name}, told in full",
        category=STORY_EVENT,
        status=status,
        id=entry_id,
        **more,
    )


def _old_saga() -> Saga:
    """A saga as saved before stories were records: an open line with a
    chapter and a Scene naming it, a resolved line, and a line grown into
    a threat."""
    saga = everything_saga()
    covenant = saga.covenants[0]
    magus = saga.characters[0]
    threat = neighbours.add(saga, "story", "The Hungry Wolf")
    threat.details = {"story_kind": "Threat"}
    covenant.diary += [
        _line("old-open", "The Salamander", "Open", concerns=f"characters:{magus.id}"),
        CovenantDiaryEntry(
            1220,
            "Winter",
            "Chapter",
            "It burned the barn.",
            category=CHAPTER,
            story_id="old-open",
        ),
        _line("old-done", "The Lost Ring", "Resolved"),
        _line("old-grown", "Howling", GROWN_INTO_A_THREAT),
    ]
    saga.scenes.append(Scene(id="s1", title="At the barn", story_id="old-open"))
    data = storage.checked(saga)
    (grown,) = [d for d in data["covenants"][0]["diary"] if d.get("id") == "old-grown"]
    # Saved then, a grown line named its threat as `threat_id`.
    del grown["story_id"]
    grown["threat_id"] = threat.id
    return storage.saga_from_data(data)


def _entry(saga: Saga, entry_id: str) -> CovenantDiaryEntry:
    return next(e for e in saga.covenants[0].diary if e.id == entry_id)


def test_an_open_line_starts_a_waiting_tale_with_its_words_and_concerns() -> None:
    saga = _old_saga()
    entry = _entry(saga, "old-open")
    story = story_lines.story_of(saga, entry)
    assert story is not None
    assert (story.name, story.summary) == (
        "The Salamander",
        "The Salamander, told in full",
    )
    assert story.details["story_kind"] == "Tale"
    assert story_lines.concerns(story) == [f"characters:{saga.characters[0].id}"]
    assert not stories.is_told(story) and entry.status == "Open"


def test_its_chapters_and_scenes_name_the_story() -> None:
    saga = _old_saga()
    story = story_lines.story_of(saga, _entry(saga, "old-open"))
    assert story is not None
    (chapter,) = [e for e in saga.covenants[0].diary if e.category == CHAPTER]
    assert chapter.story_id == story.id
    assert story.details["diary"] == [
        {
            "year": 1220,
            "season": "Winter",
            "text": "It burned the barn.",
            "chapter": True,
        }
    ]
    assert saga.scenes[-1].story_id == story.id


def test_a_resolved_line_stays_as_history() -> None:
    saga = _old_saga()
    entry = _entry(saga, "old-done")
    assert entry.status == "Resolved" and story_lines.story_of(saga, entry) is None
    assert "The Lost Ring" not in [n.name for n in saga.neighbours]


def test_a_grown_line_names_its_threat_with_its_concern_merged_in() -> None:
    saga = _old_saga()
    entry = _entry(saga, "old-grown")
    story = story_lines.story_of(saga, entry)
    assert story is not None and story.name == "The Hungry Wolf"
    assert story_lines.concerns(story) == [f"covenants:{saga.covenants[0].id}"]
    assert "Howling" not in [n.name for n in saga.neighbours]


def test_the_move_runs_once() -> None:
    saga = _old_saga()
    count = len(saga.neighbours)
    again = storage.saga_from_data(storage.checked(saga))
    assert len(again.neighbours) == count
    assert story_lines.convert(again) == {}


def test_a_deleted_story_is_not_made_again_on_load() -> None:
    saga = _old_saga()
    story = story_lines.story_of(saga, _entry(saga, "old-open"))
    assert story is not None
    saga.neighbours.remove(story)
    again = storage.saga_from_data(storage.checked(saga))
    assert story.name not in [n.name for n in again.neighbours]


def test_a_character_s_connections_name_their_open_stories() -> None:
    saga = everything_saga()
    covenant = saga.covenants[0]
    leandro = saga.character("mag1")
    assert leandro is not None
    story, _line = story_lines.make(
        saga,
        covenant,
        "A salamander in the lab",
        concerning=[story_lines.concerns_of(leandro)],
    )
    found = {f.label: f for f in connections.facts(saga, leandro)}
    fact = found["Open stories"]
    assert fact.value == "A salamander in the lab"
    assert [r.id for r in fact.refs] == [story.id]
    alys = saga.character("comp1")
    assert "Open stories" not in {f.label for f in connections.facts(saga, alys)}


def test_the_concerns_field_offers_the_covenant_its_people_and_labs() -> None:
    saga = everything_saga()
    covenant = saga.covenants[0]
    values = [v for _label, v in story_lines.concerns_options(saga, covenant)]
    assert values[:2] == [f"covenants:{covenant.id}", story_lines.REGION]
    assert "characters:mag1" in values and "laboratories:lab1" in values


def test_a_maker_writes_the_line_and_its_story_this_season() -> None:
    saga = everything_saga()
    covenant = saga.covenants[0]
    story, entry = story_lines.make(
        saga, covenant, "A visitor", "A stranger knocks", concerning=["region"]
    )
    assert covenant.diary[-1] is entry and entry.story_id == story.id
    assert (entry.year, entry.season) == (saga.current_year, saga.current_season)
    assert story_lines.concerns_text(saga, story) == "the Region"
    assert story_lines.lines_of(saga, story) == [(covenant, entry)]
