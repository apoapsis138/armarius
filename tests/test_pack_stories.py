"""The shipped packs' stories in the shape the app saves them: a story's
place and faction are records it Involves, its lead a record where one
record has that name, and a rebuild with nothing changed rewrites
nothing."""

from __future__ import annotations

import json
import re
from dataclasses import asdict
from typing import Any

import pytest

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
from ars_magica_manager.book_packs import builder, overlays, rhine, stable_ids
from ars_magica_manager.book_packs.builder import Builder
from ars_magica_manager.models import Neighbour, Saga


def _involves(story: Neighbour, kind: str, target_id: str) -> bool:
    return any(x.kind == kind and x.target_id == target_id for x in story.links)


def test_a_story_built_with_its_ties_leads_involves_and_gives_away():
    b = Builder("Test")
    forest = b.place("The Black Forest", summary="Dark woods.")
    wolf = b.neighbour("lord", "Wolfram", summary="A cruel baron.")
    hunt = b.story(
        "The Baron's Hunt",
        kind=story_kinds.OPPORTUNITY,
        summary="He offers a place in the hunt.",
        lead=wolf,
        involves=[forest],
        stages=[
            Builder.stage("The invitation", clues="A herald comes.", taken="They ride.")
        ],
    )
    oath = b.tie(wolf, hunt, "His oath", "He swore to the forest's spirit.")
    b.gives_away(hunt, "The invitation", oath)
    b.gives_away(hunt, "The invitation", oath)
    assert stories.kind(hunt).name == story_kinds.OPPORTUNITY
    assert stories.lead_record(b.saga, hunt) is wolf
    assert _involves(hunt, "neighbours", wolf.id)
    assert _involves(hunt, "places", forest.id)
    [kept] = [s for s in wolf.secrets if s.title == "His oath"]
    assert kept is oath and kept.part_of == [hunt.id]
    [stage] = hunt.details["stages"]
    assert stage[stories.GIVES_AWAY] == [kept.id]
    assert "ignored" not in stage


def test_a_tie_keeps_the_record_s_storyguide_notes_last_and_refuses_their_title():
    b = Builder("Test")
    wolf = b.neighbour(
        "lord",
        "Wolfram",
        summary="",
        secrets=[builder.titled(builder.STORYGUIDE_NOTES, "He lies.")],
    )
    hunt = b.story("The Baron's Hunt", kind=story_kinds.THREAT, summary="")
    oath = b.tie(wolf, hunt, "His oath", "He swore.")
    assert [s.title for s in wolf.secrets] == ["His oath", builder.STORYGUIDE_NOTES]
    assert wolf.secrets[0] is oath
    with pytest.raises(ValueError, match="Storyguide Notes"):
        b.tie(wolf, hunt, builder.STORYGUIDE_NOTES, "More.")


def test_a_record_s_own_secret_is_made_part_of_a_story_once():
    b = Builder("Test")
    wolf = b.neighbour(
        "lord",
        "Wolfram",
        summary="A cruel baron.",
        secrets=[builder.titled("His oath", "He swore to the forest's spirit.")],
    )
    hunt = b.story("The Baron's Hunt", kind=story_kinds.THREAT, summary="")
    oath = b.part_of(wolf, "His oath", hunt)
    b.part_of(wolf, "His oath", hunt)
    assert oath is wolf.secrets[0]
    assert oath.part_of == [hunt.id]
    with pytest.raises(ValueError, match="Wolfram.*No such secret"):
        b.part_of(wolf, "No such secret", hunt)


def test_gives_away_names_its_stage_by_title():
    b = Builder("Test")
    hunt = b.story(
        "The Baron's Hunt",
        kind=story_kinds.THREAT,
        summary="",
        stages=[Builder.stage("The invitation")],
    )
    with pytest.raises(ValueError, match="The feast"):
        b.gives_away(hunt, "The feast")


def test_a_built_story_keeps_only_its_own_kind_stage_words():
    b = Builder("Test")
    tale = b.story(
        "A wedding",
        kind=story_kinds.TALE,
        summary="",
        stages=[Builder.stage("The feast", happened="All goes well.")],
    )
    [stage] = tale.details["stages"]
    assert stage["happened"] == "All goes well."
    assert "ignored" not in stage and "taken" not in stage


def test_a_story_stage_in_another_kind_s_words_is_refused():
    b = Builder("Test")
    with pytest.raises(ValueError, match="taken"):
        b.story(
            "A wedding",
            kind=story_kinds.TALE,
            summary="",
            stages=[Builder.stage("The feast", taken="They ride.")],
        )


def test_a_stage_settled_as_history_takes_only_its_kind_s_outcome():
    b = Builder("Test")
    tale = b.story(
        "A wedding",
        kind=story_kinds.TALE,
        summary="",
        stages=[Builder.stage("The feast", year=1208, outcome="Happened")],
    )
    assert tale.details["stages"][0]["outcome"] == "Happened"
    with pytest.raises(ValueError, match="Happened"):
        b.story(
            "A ride",
            kind=story_kinds.OPPORTUNITY,
            summary="",
            stages=[Builder.stage("The ride", year=1208, outcome="Happened")],
        )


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


def _named(records: list[Any], name: str) -> Any:
    return next(r for r in records if r.name == name)


def test_the_rhine_stories_carry_their_kinds_leads_and_ties():
    saga = rhine.build()
    story = {n.name: n for n in saga.neighbours if n.kind == story_kinds.STORY}
    georgen = story["The destruction of St Georgen"]
    reopening = story["Reopening St Georgen"]
    attacks = story["Monastery attacks by the King of the Black Mountain"]
    assert stories.kind(georgen).name == story_kinds.TALE
    assert stories.kind(reopening).name == story_kinds.OPPORTUNITY
    king = _named(saga.creatures, "The King Fir of the Black Forest")
    assert stories.lead_record(saga, attacks) is king
    forest = _named(saga.neighbours, "The Black Forest")
    assert stories.lead_record(saga, georgen) is forest
    dankmar = _named(saga.covenants, "Dankmar")
    [tied] = [s for s in dankmar.secrets if georgen.id in s.part_of]
    assert reopening.id in tied.part_of
    given = [i for st in stories.stages(reopening) for i in stories.given_away(st)]
    assert tied.id in given
    assert _involves(georgen, "covenants", dankmar.id)


def test_every_secret_part_of_a_rhine_story_is_given_away_by_a_stage():
    saga = rhine.build()
    records = (*saga.neighbours, *saga.characters, *saga.covenants, *saga.creatures)
    given = {
        i
        for n in saga.neighbours
        if n.kind == story_kinds.STORY
        for st in stories.stages(n)
        for i in stories.given_away(st)
    }
    never = [
        (r.name, s.title)
        for r in records
        for s in r.secrets
        if s.part_of and s.id not in given
    ]
    assert not never


def test_every_rhine_story_has_a_lead():
    saga = rhine.build()
    leaderless = [
        n.name
        for n in saga.neighbours
        if n.kind == story_kinds.STORY and not n.details.get("lead")
    ]
    assert not leaderless


def test_no_rhine_story_keeps_a_copy_of_a_secret_its_records_hold():
    saga = rhine.build()
    others = [n for n in saga.neighbours if n.kind != story_kinds.STORY]
    held = {
        s.title
        for r in (*others, *saga.characters, *saga.covenants, *saga.creatures)
        for s in r.secrets
    }
    copies = [
        (n.name, s.title)
        for n in saga.neighbours
        if n.kind == story_kinds.STORY
        for s in n.secrets
        if s.title in held and s.title != builder.STORYGUIDE_NOTES
    ]
    assert not copies


def test_the_shipped_rhine_pack_keeps_its_story_ties():
    saga = transfer.read(book_packs.path_of(book_packs.PACKS["rhine"]))["saga"]
    reopening = next(
        n for n in saga["neighbours"] if n["name"] == "Reopening St Georgen"
    )
    dankmar = next(c for c in saga["covenants"] if c["name"] == "Dankmar")
    [tied] = [s for s in dankmar["secrets"] if reopening["id"] in s.get("part_of", [])]
    given = [
        i for st in reopening["details"]["stages"] for i in st.get("gives_away", [])
    ]
    assert tied["id"] in given


def _starters() -> list[tuple[str, dict[str, Any]]]:
    """Every shipped saga starter's saga, by file name."""
    return [
        (path.name, transfer.read(path)["saga"])
        for path in sorted(packs.STARTERS_DIR.glob("*" + transfer.SUFFIX))
    ]


def test_every_saga_starter_starts_and_reopens_with_no_values_reset():
    """A word outside its field's set (a Technique as a Might Form) would
    show the Values Reset notice on every saga started from it, or on
    every reopening."""
    offenders = []
    for name, data in _starters():
        _saga, resets = storage.opened_from_data(data)
        offenders += [(name, str(r)) for r in resets]
        started = Saga(id="s", name="S")
        packs.start_from(started, packs.STARTERS_DIR / name)
        _saga, resets = storage.opened_from_data(
            json.loads(json.dumps(asdict(started)))
        )
        offenders += [(name, "reopened: " + str(r)) for r in resets]
    assert offenders == []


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
