"""The magi a pack builds from a profile are legal by the creation rules
the app's own checker enforces: one Social Status, one Magical Focus, no
Virtue or Flaw taken more often than allowed, and no xp thrown away."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from ars_magica_manager import book_packs
from ars_magica_manager.book_packs import generated
from ars_magica_manager.models import Character, Saga
from ars_magica_manager.rules import creation_virtues

GENERATED = "prints no stat block"
#: The checks this sweep holds every generated magus to: one Social Status
#: (DE pp. 85-86) and each Virtue only as often as allowed, one Magical Focus
#: among them (DE pp. 94, 99).
RULES = {
    "One Social Status, unless they fit together",
    "Each taken only as often as allowed",
}


Built = list[tuple[str, Saga, Character, dict[str, Any]]]


@pytest.fixture(scope="module")
def built() -> Iterator[Built]:
    """Every generated magus of every pack, with its saga and the stat
    block it was built from."""
    blocks: dict[str, dict[str, Any]] = {}
    real = generated.stat_block

    def record(
        character: Character, profile: generated.Profile, year: int, source: str = ""
    ):
        block, age = real(character, profile, year, source)
        blocks[character.id] = block
        return block, age

    patch = pytest.MonkeyPatch()
    patch.setattr(generated, "stat_block", record)
    found = []
    try:
        for pack_id, pack in book_packs.PACKS.items():
            saga = pack.build()
            for magus in saga.characters:
                if GENERATED in magus.description.biography:
                    found.append((pack_id, saga, magus, blocks[magus.id]))
    finally:
        patch.undo()
    yield found


def test_the_sweep_covers_every_generated_magus(built: Built):
    assert len(built) > 200


def test_a_generated_magus_breaks_no_virtue_or_flaw_rule(built: Built):
    broken = [
        f"{pack_id}/{magus.id}: {c.label}: {c.detail}"
        for pack_id, saga, magus, _ in built
        for c in creation_virtues.virtue_flaw_checks(saga, magus)
        if c.status != "pass" and c.label in RULES
    ]
    assert not broken, "\n".join(broken)


def test_a_generated_magus_throws_away_no_whole_experience_point(built: Built):
    wasted = {
        f"{pack_id}/{magus.id}": block["unspent_xp"]
        for pack_id, _, magus, block in built
        if block["unspent_xp"] >= 1
    }
    assert not wasted
