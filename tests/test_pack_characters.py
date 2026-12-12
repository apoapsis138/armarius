"""Every character a content pack generates passes the creation rules: each
is checked as if In Creation, and no must is broken or left undone."""

from __future__ import annotations

from collections.abc import Iterator
from copy import deepcopy

from ars_magica_manager import book_packs
from ars_magica_manager.models import Character, Saga
from ars_magica_manager.rules import creation_base

GENERATED = "prints no stat block"
#: Every generated character the packs held when this was written.
AT_LEAST = 460


def _generated() -> Iterator[tuple[str, Saga, Character]]:
    for pack_id, pack in book_packs.PACKS.items():
        saga = pack.build()
        for character in saga.characters:
            if GENERATED in character.description.biography:
                yield pack_id, saga, character


def _unmet(saga: Saga, character: Character) -> list[str]:
    probe = deepcopy(character)
    probe.in_creation = True
    return [
        f"{c.step} · {c.label}: {c.detail}"
        for c in creation_base.unmet_musts(creation_base.checks(saga, probe))
    ]


def test_every_generated_character_meets_every_must():
    reached, failures = 0, []
    for pack_id, saga, character in _generated():
        reached += 1
        failures += [f"{pack_id}/{character.id}: {u}" for u in _unmet(saga, character)]
    assert reached >= AT_LEAST
    assert failures == []
