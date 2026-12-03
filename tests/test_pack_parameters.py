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
from ars_magica_manager.models import (
    Character,
    Creature,
    Familiar,
    Possession,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import casting, combat, penetration
from ars_magica_manager.rules.xp import ability_xp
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
    """Each Virtue/Flaw id's parameters, a lab entry's `choices` among them:
    the catalogs', then any entry the pack brings of its own."""
    declared = {
        entry.id: set(entry.parameters)
        for entry in catalog.load_virtue_flaw_catalog_by_id().values()
    }
    for entry in catalog.load_lab_virtue_flaw_catalog_by_id().values():
        declared[entry.id] = {*entry.parameters, *entry.choices}
    for d in _dicts(data):
        if not isinstance(d.get("id"), str):
            continue
        for field in ("parameters", "choices"):
            if isinstance(d.get(field), list | dict):
                declared.setdefault(d["id"], set()).update(d[field])
    return declared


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
    wrong = _undeclared()
    assert not wrong, "\n".join(f"{p}: {sorted(n)}" for p, n in sorted(wrong.items()))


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
    ("vf_id", "old", "new"),
    [
        ("vf_greater_power_quality", "detail", "power"),
        ("vf_focus_power_quality", "power", "focus"),
        ("vf_improved_attack", "detail", "weapon"),
        ("vf_improved_damage_quality", "detail", "weapon"),
        ("vf_improved_defense", "detail", "weapon"),
        ("vf_improved_initiative_quality", "detail", "weapon"),
        ("vf_ability_block", "detail", "abilities"),
        ("vf_faerie_blood", "detail", "blood"),
        ("vf_strong_faerie_blood", "detail", "blood"),
        ("vf_flawed_parma_magica", "detail", "form"),
        ("vf_deleterious_circumstances", "detail", "circumstance"),
        ("vf_essential_virtue", "detail", "trait"),
        ("vf_cyclic_magic_positive", "detail", "cycle"),
        ("vf_greater_immunity", "detail", "hazard"),
        ("vf_nature_lore", "detail", "nature"),
        ("vf_protection", "detail", "protector"),
        ("vf_ferocity", "audience", "detail"),
        ("vf_infiltrator", "status", "detail"),
        ("vf_faerie_beast", "animal", "detail"),
    ],
)
def test_a_choice_saved_under_an_old_key_loads_under_its_own(
    vf_id: str, old: str, new: str
) -> None:
    flaw = VirtueFlawInstance.from_dict({"vf_id": vf_id, "params": {old: "Drown"}})
    assert flaw.params == {new: "Drown"}


def test_a_choice_already_under_its_own_key_is_kept() -> None:
    flaw = VirtueFlawInstance.from_dict(
        {"vf_id": "vf_improved_attack", "params": {"weapon": "claw"}}
    )
    assert flaw.params == {"weapon": "claw"}


def test_an_old_key_fills_its_own_when_that_was_left_blank() -> None:
    flaw = VirtueFlawInstance.from_dict(
        {"vf_id": "vf_improved_attack", "params": {"weapon": "", "detail": "claw"}}
    )
    assert flaw.params == {"weapon": "claw"}


def test_a_griffon_s_improved_attack_names_one_of_its_attacks() -> None:
    # Legends of Hermes p. 135: the attacks are Large Claws and Large Horns.
    data = json.loads(
        (packs.SHIPPED_DIR / "legends_of_hermes.amm.json").read_text("utf-8")
    )
    wrong = set()
    for creature in data["saga"]["creatures"]:
        if not creature["name"].startswith("Griffon"):
            continue
        attacks = {a["name"].casefold() for a in creature["attacks"]}
        for vf in creature["virtues_flaws"]:
            weapon = vf.get("params", {}).get("weapon")
            if weapon and weapon != "spikes" and weapon not in attacks:
                wrong.add((creature["name"], weapon))
    assert not wrong


def _loaded(vfs: list[dict[str, Any]], **character: Any) -> Character:
    saga = Saga.from_dict(
        {
            "id": "s",
            "name": "Saga",
            "characters": [
                {
                    "id": "c",
                    "name": "C",
                    "type": "magus",
                    "virtues_flaws": vfs,
                    **character,
                }
            ],
        }
    )
    return saga.characters[0]


def test_an_improved_attack_saved_under_detail_counts_for_its_weapon() -> None:
    # RoP:M p. 40: Improved Attack is +2 Attack with one natural weapon.
    beast = _loaded([{"vf_id": "vf_improved_attack", "params": {"detail": "claw"}}])
    claws = Possession(id="c", kind="weapon", name="Claw", gear_id="natural_claw")
    teeth = Possession(id="t", kind="weapon", name="Teeth", gear_id="natural_teeth")
    clawing = combat.combat_totals(beast, claws)
    biting = combat.combat_totals(beast, teeth)
    assert clawing is not None and biting is not None
    assert clawing.attack is not None and biting.attack is not None
    assert clawing.attack.total - biting.attack.total == 2


def test_a_flawed_parma_saved_under_detail_is_halved_against_its_form() -> None:
    # DE p. 130: Parma Magica gives half its protection against one Form.
    magus = _loaded(
        [{"vf_id": "vf_flawed_parma_magica", "params": {"detail": "Ignem"}}],
        abilities=[{"name": "Parma Magica", "xp": ability_xp(3)}],
    )
    aquam = penetration.magic_resistance(magus, "Aquam")
    ignem = penetration.magic_resistance(magus, "Ignem")
    assert aquam is not None and ignem is not None
    assert (aquam.total, ignem.total) == (15, 7)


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
