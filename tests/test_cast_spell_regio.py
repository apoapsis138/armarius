"""Cast a Spell rolls the botch dice the Known Spells line shows where the
caster stands: a foreign aura's twice over in a regio (DE p. 422) and a
Magic Realm boundary's level (RoP: Magic p. 22)."""

from __future__ import annotations

import re

import pytest

from ars_magica_manager import casting_text, scene_aura
from ars_magica_manager.forms import cast_spell
from ars_magica_manager.models import Character, Neighbour, Saga, Scene, SceneUse
from ars_magica_manager.rules import table_cast
from tests.test_cast_spell import _saga, _session
from tests.test_scene_play import _set


def _botch_dice(saga: Saga, magus: Character, **typed: object) -> int:
    values = {f.key: f.value for f in cast_spell.fields(saga, magus)}
    values[cast_spell.spell_key(magus)] = "bolt"
    return table_cast.botch_dice(saga, cast_spell.casting(saga, values | typed))


def _sheet_botch_dice(saga: Saga, magus: Character) -> int:
    known = magus.spells_known[0]
    spell = next(s for s in saga.spells if s.id == known.spell_id)
    context = scene_aura.roll_context(saga, magus)
    lines = casting_text.known_spell_casting_lines(saga, magus, known, spell, context)
    found = re.search(r"(\d+) botch di", " ".join(lines))
    assert found is not None, lines
    return int(found.group(1))


def _cast_and_sheet(saga: Saga, magus: Character) -> tuple[int, int]:
    return _botch_dice(saga, magus), _sheet_botch_dice(saga, magus)


def test_a_foreign_aura_in_a_regio_rolls_twice_its_botch_dice() -> None:
    saga, magus, _grog = _saga()
    keep = saga.covenants[0]
    keep.aura, keep.aura_realm = 3, "Faerie"
    assert _botch_dice(saga, magus) == 1 + 3
    saga.neighbours.append(Neighbour(id="hill", name="The hill", kind="place"))
    keep.place_id, keep.place_level = "hill", 1
    assert _cast_and_sheet(saga, magus) == (1 + 6, 1 + 6)


def test_an_aura_typed_over_a_regio_adds_only_its_own_botch_dice() -> None:
    saga, magus, _grog = _saga()
    keep = saga.covenants[0]
    keep.aura, keep.aura_realm = 3, "Faerie"
    saga.neighbours.append(Neighbour(id="hill", name="The hill", kind="place"))
    keep.place_id, keep.place_level = "hill", 1
    assert _botch_dice(saga, magus, aura=5) == 1 + 5


def test_a_magic_realm_boundary_adds_its_level_in_botch_dice() -> None:
    saga, magus, _grog = _saga()
    saga.neighbours.append(
        Neighbour(
            id="vale",
            name="The vale",
            kind="place",
            realm="Magic",
            details={"world": "Magic Realm", "boundary": 4},
        )
    )
    keep = saga.covenants[0]
    keep.place_id = "vale"
    assert _cast_and_sheet(saga, magus) == (1 + 4, 1 + 4)


def test_a_scene_in_a_foreign_regio_level_doubles_its_botch_dice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, magus, _grog = _saga()
    saga.neighbours.append(
        Neighbour(
            id="ford",
            name="The ford",
            kind="place",
            realm="Faerie",
            details={"aura": 2, "levels": [{"aura": 2, "realm": "Faerie"}]},
        )
    )
    book = _session(saga, monkeypatch)
    session = saga.sessions[0]
    saga.scenes = [
        Scene(
            "ford",
            title="The ford",
            place_id="ford",
            place_level=1,
            aura=2,
            realm="Faerie",
        )
    ]
    session.scenes = [SceneUse("u-ford", scene_id="ford", present=["characters:m"])]
    _set(book, saga, session, "u-ford")
    assert _cast_and_sheet(saga, magus) == (1 + 4, 1 + 4)


def _scene_at_boundary(saga: Saga, monkeypatch: pytest.MonkeyPatch, aura: int) -> None:
    saga.neighbours.append(
        Neighbour(
            id="vale",
            name="The vale",
            kind="place",
            realm="Magic",
            details={"world": "Magic Realm", "boundary": 4},
        )
    )
    book = _session(saga, monkeypatch)
    session = saga.sessions[0]
    saga.scenes = [
        Scene("vale", title="The vale", place_id="vale", aura=aura, realm="Magic")
    ]
    session.scenes = [SceneUse("u-vale", scene_id="vale", present=["characters:m"])]
    _set(book, saga, session, "u-vale")


def test_a_scene_at_a_boundary_adds_its_level_in_botch_dice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, magus, _grog = _saga()
    _scene_at_boundary(saga, monkeypatch, aura=14)
    assert _cast_and_sheet(saga, magus) == (1 + 4, 1 + 4)


def test_an_aura_typed_over_a_boundary_scene_adds_no_boundary_dice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, magus, _grog = _saga()
    _scene_at_boundary(saga, monkeypatch, aura=5)
    assert _botch_dice(saga, magus) == 1
