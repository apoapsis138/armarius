"""Every Virtue or Flaw a shipped pack gives names only the parameters its
catalog entry declares, so an effect reading `{technique}` finds it; and a
saga that imported a Deficient Technique under `art` is repaired on load
(DE p. 125)."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from functools import cache
from typing import Any

import pytest

from ars_magica_manager import catalog, packs
from ars_magica_manager.models import Creature, Familiar, Saga, VirtueFlawInstance
from ars_magica_manager.rules import casting
from ars_magica_manager.tutorials import TUTORIALS_DIR


def _dicts(value: Any) -> Iterator[dict[str, Any]]:
    """Every dict in a JSON-ready structure."""
    if isinstance(value, dict):
        yield value
        for v in value.values():
            yield from _dicts(v)
    elif isinstance(value, list):
        for v in value:
            yield from _dicts(v)


def _declared(data: dict[str, Any]) -> dict[str, set[str]]:
    """Each Virtue/Flaw id's parameters: the catalogs', then any entry the
    pack brings of its own."""
    declared = {
        entry.id: set(entry.parameters)
        for entries in (
            catalog.load_virtue_flaw_catalog_by_id(),
            catalog.load_lab_virtue_flaw_catalog_by_id(),
        )
        for entry in entries.values()
    }
    for d in _dicts(data):
        if isinstance(d.get("id"), str) and isinstance(d.get("parameters"), list):
            declared.setdefault(d["id"], set()).update(d["parameters"])
    return declared


#: Undeclared (entry, key) pairs the shipped packs and saga starters
#: already give, to be
#: fixed separately: free-text `detail` notes on entries that
#: declare none, creatures' `power` and `focus`, and keys such as Improved
#: Attack's `detail` where the entry reads `weapon`. A new pair fails the
#: guard; a fixed one must leave this list.
KNOWN_UNDECLARED: frozenset[tuple[str, str]] = frozenset(
    {
        ("labvf_greater_feature", "specialization"),
        ("labvf_labyrinth", "specialization"),
        ("labvf_specimens", "specialization"),
        ("vf_ability_block", "detail"),
        ("vf_afflicted_tongue", "detail"),
        ("vf_ambitious", "detail"),
        ("vf_ambitious_major", "detail"),
        ("vf_animal_companion", "detail"),
        ("vf_cyclic_magic_positive", "detail"),
        ("vf_dark_secret", "detail"),
        ("vf_deleterious_circumstances", "detail"),
        ("vf_dependent", "detail"),
        ("vf_disfigured", "detail"),
        ("vf_driven", "detail"),
        ("vf_driven_major", "detail"),
        ("vf_dutybound", "detail"),
        ("vf_enemies", "detail"),
        ("vf_essential_virtue", "detail"),
        ("vf_external_vis", "detail"),
        ("vf_faerie_beast", "animal"),
        ("vf_faerie_blood", "detail"),
        ("vf_favors", "detail"),
        ("vf_fear", "detail"),
        ("vf_ferocity", "audience"),
        ("vf_ferocity", "detail"),
        ("vf_flawed_parma_magica", "detail"),
        ("vf_focus_power_quality", "focus"),
        ("vf_focus_power_quality", "power"),
        ("vf_fury", "detail"),
        ("vf_greater_immunity", "detail"),
        ("vf_greater_malediction", "detail"),
        ("vf_greater_power_quality", "detail"),
        ("vf_greater_power_quality", "power"),
        ("vf_hatred", "detail"),
        ("vf_heartbeast", "detail"),
        ("vf_higher_purpose", "detail"),
        ("vf_homing_instinct", "detail"),
        ("vf_improved_attack", "detail"),
        ("vf_improved_damage_quality", "detail"),
        ("vf_improved_defense", "detail"),
        ("vf_improved_initiative_quality", "detail"),
        ("vf_improved_powers_quality", "detail"),
        ("vf_infamous", "detail"),
        ("vf_infiltrator", "status"),
        ("vf_keen_vision", "detail"),
        ("vf_large", "detail"),
        ("vf_lesser_malediction", "detail"),
        ("vf_lesser_power_quality", "power"),
        ("vf_magic_spirit", "detail"),
        ("vf_mentor", "detail"),
        ("vf_mythic_blood", "detail"),
        ("vf_nature_lore", "detail"),
        ("vf_negative_reaction", "detail"),
        ("vf_oversensitive", "detail"),
        ("vf_personal_power_quality", "power"),
        ("vf_personal_vis_source", "detail"),
        ("vf_plagued_by_supernatural_entity", "detail"),
        ("vf_poor_memory", "detail"),
        ("vf_prohibition", "detail"),
        ("vf_protection", "detail"),
        ("vf_restriction", "detail"),
        ("vf_ritual_power_quality", "power"),
        ("vf_social_handicap", "detail"),
        ("vf_strong_faerie_blood", "detail"),
        ("vf_temporal_influence", "detail"),
        ("vf_time_or_place_of_power", "detail"),
        ("vf_tormenting_master", "detail"),
        ("vf_true_friend", "detail"),
        ("vf_true_love_major", "detail"),
        ("vf_unaging", "detail"),
        ("vf_vow", "detail"),
        ("vf_warped_magic", "detail"),
        ("vf_weak_magic_resistance", "detail"),
        ("vf_weakness", "detail"),
    }
)


@cache
def _undeclared() -> dict[tuple[str, str], set[str]]:
    """Each undeclared (entry, key) pair the shipped packs give, with the
    packs that give it."""
    found: dict[tuple[str, str], set[str]] = {}
    shipped = [
        *sorted(packs.SHIPPED_DIR.glob("*.amm.json")),
        *sorted(packs.STARTERS_DIR.glob("*.json")),
        *sorted(TUTORIALS_DIR.glob("*.json")),
    ]
    for path in shipped:
        data = json.loads(path.read_text(encoding="utf-8"))
        declared = _declared(data)
        for d in _dicts(data):
            vf_id, params = d.get("vf_id"), d.get("params")
            if not isinstance(vf_id, str) or not isinstance(params, dict):
                continue
            for key in set(params) - declared.get(vf_id, set(params)):
                found.setdefault((vf_id, key), set()).add(path.name)
    return found


def test_every_shipped_pack_gives_only_declared_parameters() -> None:
    wrong = {
        pair: names
        for pair, names in _undeclared().items()
        if pair not in KNOWN_UNDECLARED
    }
    assert not wrong, "\n".join(f"{p}: {sorted(n)}" for p, n in sorted(wrong.items()))


def test_every_known_undeclared_pair_is_still_given() -> None:
    fixed = KNOWN_UNDECLARED - set(_undeclared())
    assert not fixed, sorted(fixed)


def test_a_deficient_technique_saved_under_art_loads_as_its_technique() -> None:
    saga = Saga.from_dict(
        {
            "id": "s",
            "name": "Saga",
            "characters": [
                {
                    "id": "m",
                    "name": "Magus",
                    "type": "magus",
                    "virtues_flaws": [
                        {"vf_id": "vf_deficient_technique", "params": {"art": "Perdo"}}
                    ],
                }
            ],
        }
    )
    magus = saga.characters[0]
    [flaw] = magus.virtues_flaws
    assert flaw.params == {"technique": "Perdo"}
    assert casting.multiplier(casting.casting_score(magus, "Perdo", "Corpus")) == 0.5
    assert casting.multiplier(casting.casting_score(magus, "Creo", "Corpus")) == 1


def test_a_stray_art_beside_its_technique_is_dropped_on_load() -> None:
    flaw = VirtueFlawInstance.from_dict(
        {
            "vf_id": "vf_deficient_technique",
            "params": {"art": "Muto", "technique": "Perdo"},
        }
    )
    assert flaw.params == {"technique": "Perdo"}


@pytest.mark.parametrize(
    "load",
    [
        Creature.from_dict,
        Familiar.from_dict,
    ],
)
def test_every_holder_of_virtues_repairs_them_on_load(
    load: Callable[[dict[str, Any]], Creature | Familiar],
) -> None:
    held = load(
        {
            "id": "x",
            "character_id": "m",
            "name": "X",
            "virtues_flaws": [
                {"vf_id": "vf_deficient_technique", "params": {"art": "Perdo"}},
                {"vf_id": "vf_brother_priest"},
            ],
        }
    )
    assert [(vf.vf_id, vf.params) for vf in held.virtues_flaws] == [
        ("vf_deficient_technique", {"technique": "Perdo"}),
        ("vf_brother_chaplain", {}),
    ]
