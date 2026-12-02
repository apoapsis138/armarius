"""The shipped packs' stories in the shape the app saves them: a story's
place and faction are records it Involves, its lead a record where one
record has that name, and a rebuild with nothing changed rewrites
nothing."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import book_packs, packs, stories, transfer
from ars_magica_manager.book_packs import builder, overlays, stable_ids
from ars_magica_manager.book_packs.builder import Builder
from ars_magica_manager.models import Neighbour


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


def _shipped_neighbours() -> list[tuple[str, dict[str, Any]]]:
    """Every neighbour the shipped packs and overlays hold, by file."""
    found = []
    for pack in book_packs.PACKS.values():
        held = transfer.read(book_packs.path_of(pack))["saga"]["neighbours"]
        found += [(pack.key, n) for n in held]
    for overlay in overlays.OVERLAYS.values():
        for section in transfer.read(overlays.path_of(overlay))[packs.OVERLAY]:
            held = section["pack"]["saga"].get("neighbours") or []
            found += [(overlay.key, n) for n in held]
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
