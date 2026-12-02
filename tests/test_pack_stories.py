"""The shipped packs' stories in the shape the app saves them: a story's
place and faction are records it Involves, its lead a record where one
record has that name, and a rebuild with nothing changed rewrites
nothing."""

from __future__ import annotations

import re
from typing import Any

from ars_magica_manager import (
    book_packs,
    packs,
    storage,
    stories,
    story_kinds,
    story_lines,
    tied_lines,
    transfer,
)
from ars_magica_manager.book_packs import builder, overlays, stable_ids
from ars_magica_manager.book_packs.builder import Builder
from ars_magica_manager.models import Neighbour, Saga


def _involves(story: Neighbour, kind: str, target_id: str) -> bool:
    return any(x.kind == kind and x.target_id == target_id for x in story.links)


def test_a_built_story_involves_its_place_and_faction_and_names_its_lead():
    b = Builder("Test")
    forest = b.place("The Black Forest", summary="Dark woods.")
    cult = b.faction("The Cult of Mithras", summary="Old soldiers.")
    wolf = b.neighbour("lord", "Wolfram", summary="A cruel baron.")
    story = b.threat(
        "The Baron's Hunt",
        summary="He hunts.",
        antagonist="Wolfram",
        place=forest,
    )
    story.answers_to = cult.id
    builder.settle_stories(b.saga)
    assert story.place_id is None and story.answers_to is None
    assert _involves(story, "places", forest.id)
    assert _involves(story, "neighbours", cult.id)
    assert stories.lead_record(b.saga, story) is wolf
    assert _involves(story, "neighbours", wolf.id)


def test_a_lead_no_record_or_several_records_name_stays_typed():
    b = Builder("Test")
    b.neighbour("lord", "Otto", summary="")
    b.neighbour("town", "Otto", summary="")
    twice = b.threat("Twice", summary="", antagonist="Otto")
    none = b.threat("None", summary="", antagonist="The dragons of the Tribunal")
    builder.settle_stories(b.saga)
    assert stories.lead_value(twice) == "Otto" and not twice.links
    assert stories.lead_value(none) == "The dragons of the Tribunal"


def test_stable_ids_follow_where_an_id_sits_and_keep_references():
    data = {
        "saga": {
            "neighbours": [
                {
                    "id": "otto",
                    "links": [{"id": "0123456789ab", "target_id": "x"}],
                    "secrets": [{"id": "ba9876543210", "text": "t"}],
                    "details": {"stages": [{"gives_away": ["ba9876543210"]}]},
                }
            ]
        }
    }
    once = stable_ids.stable(data)
    otto = once["saga"]["neighbours"][0]
    secret_id = otto["secrets"][0]["id"]
    assert secret_id != "ba9876543210" and len(secret_id) == 12
    assert otto["details"]["stages"][0]["gives_away"] == [secret_id]
    # The same place gives the same id, whatever the random id was.
    otto_again = {**data["saga"]["neighbours"][0]}
    otto_again["links"] = [{"id": "aaaaaaaaaaaa", "target_id": "x"}]
    again = stable_ids.stable({"saga": {"neighbours": [otto_again]}})
    assert again["saga"]["neighbours"][0]["links"] == otto["links"]


def _starters() -> list[tuple[str, dict[str, Any]]]:
    """Every shipped saga starter's saga, by file name."""
    return [
        (path.name, transfer.read(path)["saga"])
        for path in sorted(packs.STARTERS_DIR.glob("*" + transfer.SUFFIX))
    ]


def _shipped_neighbours() -> list[tuple[str, dict[str, Any]]]:
    """Every neighbour the shipped packs, overlays and saga starters hold,
    by file."""
    found = []
    for pack in book_packs.PACKS.values():
        held = transfer.read(book_packs.path_of(pack))["saga"]["neighbours"]
        found += [(pack.key, n) for n in held]
    for overlay in overlays.OVERLAYS.values():
        for section in transfer.read(overlays.path_of(overlay))[packs.OVERLAY]:
            held = section["pack"]["saga"].get("neighbours") or []
            found += [(overlay.key, n) for n in held]
    for name, saga in _starters():
        found += [(name, n) for n in saga.get("neighbours") or []]
    return found


def _old_shape(record: dict[str, Any]) -> bool:
    if record["kind"] == "threat":
        return True
    return record["kind"] == "story" and bool(
        record.get("place_id")
        or record.get("answers_to")
        or "antagonist" in record["details"]
    )


def test_no_shipped_pack_keeps_the_old_threat_shape():
    offenders = [
        (key, record["name"])
        for key, record in _shipped_neighbours()
        if _old_shape(record)
    ]
    assert not offenders


def _loaded_starters() -> list[tuple[str, Saga]]:
    """Every shipped saga starter, loaded as the app opens a saga."""
    return [(name, storage.saga_from_data(saga)) for name, saga in _starters()]


def _story_ids(neighbours: list[Any]) -> set[str]:
    return {
        n["id"] if isinstance(n, dict) else n.id for n in neighbours if _is_story(n)
    }


def _is_story(record: Any) -> bool:
    if isinstance(record, dict):
        return record.get("kind") == story_kinds.STORY
    return stories.is_story(record)


def test_loading_a_starter_makes_no_story_of_its_own():
    """A Story Event line naming no story is the shape from before stories
    were records: loading it makes a Tale whose summary is the line's
    storyguide text. Every starter's stories are already its own."""
    offenders = [
        (name, sorted(_story_ids(loaded.neighbours) - _story_ids(raw["neighbours"])))
        for (name, raw), (_same, loaded) in zip(
            _starters(), _loaded_starters(), strict=True
        )
        if _story_ids(loaded.neighbours) != _story_ids(raw["neighbours"])
    ]
    assert not offenders


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def _runs(text: str, length: int = 8) -> set[tuple[str, ...]]:
    """Every run of `length` words in `text`."""
    words = _words(text)
    return {tuple(words[i : i + length]) for i in range(len(words) - length + 1)}


def _player_text(saga: Saga) -> list[tuple[str, str]]:
    """What players read of a saga's stories: each story's name and
    summary, and each Story Event line's name and text."""
    found = [
        (story.name, f"{story.name}. {story.summary}")
        for story in saga.neighbours
        if stories.is_story(story)
    ]
    found += [
        (line.name, f"{line.name}. {line.details}")
        for covenant in saga.covenants
        for line in covenant.diary
        if line.category == story_lines.STORY_EVENT
    ]
    return found


def test_no_starter_tells_the_players_a_secret():
    """No story's name or summary, and no Story Event line, repeats eight
    words running of a Secret."""
    offenders = []
    for name, saga in _loaded_starters():
        secrets = [
            (secret.title, _runs(secret.text))
            for record in tied_lines.keepers(saga)
            for secret in record.secrets
        ]
        for where, text in _player_text(saga):
            shown = _runs(text)
            offenders += [
                (name, where, title) for title, runs in secrets if runs & shown
            ]
    assert not offenders


def test_a_starter_story_keeps_only_its_storyguide_notes():
    """A fact about a record lives on that record; the story keeps only
    its Storyguide Notes."""
    offenders = [
        (name, story.name, secret.title)
        for name, saga in _loaded_starters()
        for story in saga.neighbours
        if stories.is_story(story)
        for secret in story.secrets
        if secret.title != "Storyguide Notes"
    ]
    assert not offenders


def _stage_problems(saga: Saga, story: Neighbour) -> list[str]:
    """What is wrong with what the story's stages give away: a Secret not
    found, kept on a record the story doesn't Involve, or not Part of
    it; and a Secret Part of it that no stage gives away."""
    involved = stories.involved(saga, story)
    given = {
        secret_id
        for stage in story.details.get("stages") or []
        for secret_id in stories.given_away(stage)
    }
    problems = []
    for secret_id in sorted(given):
        found = stories.secret_given(saga, story, secret_id)
        if found is None:
            problems.append(f"{secret_id}: no such Secret")
            continue
        record, secret = found
        if not any(record is r for r in involved):
            problems.append(f"{secret.title}: on {record.name}, not Involved")
        if story.id not in secret.part_of:
            problems.append(f"{secret.title}: not Part of the story")
    problems += [
        f"{secret.title}: Part of it, given away by no stage"
        for record in tied_lines.keepers(saga)
        for secret in record.secrets
        if story.id in secret.part_of and secret.id not in given
    ]
    return problems


def test_a_starter_story_gives_away_the_secrets_that_are_part_of_it():
    """Each stage's Gives away names a Secret, marked Part of the story, on
    a record the story Involves; and every Secret Part of a story is given
    away by one of its stages."""
    offenders = [
        (name, story.name, problem)
        for name, saga in _loaded_starters()
        for story in saga.neighbours
        if stories.is_story(story)
        for problem in _stage_problems(saga, story)
    ]
    assert not offenders
