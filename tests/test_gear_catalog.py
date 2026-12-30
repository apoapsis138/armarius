"""Weapons, shields and armor as catalog entries (DE pp. 399-402)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from catalog_kit import HEAD, SWORD
from conftest import write_content_pack

from armarius.catalog import (
    Armor,
    Catalog,
    CatalogError,
    Coverage,
    Weapon,
    load_catalog,
    load_definitive_edition,
    load_pack,
)

BOW = {**SWORD, "id": "practice:bow", "type": "missile", "range": 30}
SHIELD = {**SWORD, "id": "practice:shield", "type": "shield", "attack": 0, "damage": 0}
#: A way to fight with no weapon.
UNARMED: dict[str, Any] = {
    **SWORD,
    "id": "practice:headbutt",
    "ability": "ab_brawl",
    "load": 0,
    "cost": None,
    "min_strength": None,
}
MAIL: dict[str, Any] = {
    **HEAD,
    "id": "practice:mail",
    "kind": "armor",
    "partial": {"protection": 6, "load": 4},
    "full": {"protection": 9, "load": 6},
    "cost": "expensive",
}
FIGURES = ("initiative", "attack", "defense", "damage", "min_strength")


def _said(entry: dict[str, Any]) -> dict[str, Any]:
    """`entry` without the keys an author leaves out."""
    return {key: value for key, value in entry.items() if value is not None}


def _pack(tmp_path: Path, *entries: dict[str, Any]) -> Catalog:
    """The book's catalog with a Content pack of `entries` on top."""
    folder = tmp_path / "practice"
    files = {"gear.json": [_said(entry) for entry in entries]}
    write_content_pack(folder, files, name="practice")
    return load_pack(folder, base=load_definitive_edition())


def _refusal(tmp_path: Path, *entries: dict[str, Any]) -> str:
    with pytest.raises(CatalogError) as raised:
        _pack(tmp_path, *entries)
    message = str(raised.value)
    assert str(tmp_path) not in message
    assert "leak" not in message
    return message


@pytest.mark.parametrize(
    ("entry", "patch", "where", "words"),
    [
        *(
            (SWORD, {name: figure}, name, words)
            for name in FIGURES
            for figure, words in (
                (101, "at most 100"),
                (-101, "at least -100"),
                (True, "integer"),
                ("leak", "integer"),
                (1.5, "integer"),
            )
        ),
        (SWORD, {"load": -1}, "load", "must not be negative"),
        (SWORD, {"load": 101}, "load", "at most 100"),
        (BOW, {"range": 0}, "range", "positive"),
        (BOW, {"range": 1001}, "range", "at most 1000"),
        *(
            (SWORD, {name: None}, name, "Field required")
            for name in ("type", "ability", "initiative", "defense", "load")
        ),
        (SWORD, {"type": "leak"}, "type", "Input should be 'melee'"),
        (SWORD, {"cost": "leak"}, "cost", "Input should be 'inexpensive'"),
        (SWORD, {"ability": "C:/leak"}, "ability", "a catalog id"),
        (SWORD, {"name": "Sword of {leak}"}, "name", "no blank"),
        (BOW, {"range": None}, "range", "a missile weapon needs one"),
        (SWORD, {"range": 5}, "range", "only a missile weapon has one"),
        (SHIELD, {"range": 5}, "range", "only a missile weapon has one"),
        (SWORD, {"cost": None}, "cost", "go together"),
        (SWORD, {"min_strength": None}, "cost", "go together"),
        (SWORD, {"attack": None}, "attack", "only a way to fight unarmed"),
        (SWORD, {"damage": None}, "damage", "only a way to fight unarmed"),
        (UNARMED, {"attack": None}, "damage", "go together"),
        (UNARMED, {"load": 1}, "load", "unarmed"),
        (UNARMED, {"type": "shield"}, "type", "unarmed"),
        (SWORD, {"text": "leak "}, "text", "spaces"),
        (SWORD, {"text": "leak" * 188}, "summary", "needs one"),
        (SWORD, {"leaked by a long key C:/": 1}, "", "Unexpected keyword"),
        (MAIL, {"partial": None, "full": None}, "", "partial, full or both"),
        (MAIL, {"cost": None}, "cost", "Field required"),
        (MAIL, {"full": {"protection": 9}}, "full.load", "Field required"),
        *(
            (MAIL, {part: {"protection": 1, "load": 1, name: figure}}, at, words)
            for part in ("partial", "full")
            for name in ("protection", "load")
            for at in (f"{part}.{name}",)
            for figure, words in (
                (-1, "must not be negative"),
                (101, "at most 100"),
                (True, "integer"),
            )
        ),
    ],
)
def test_a_pack_with_bad_gear_is_refused_whole_at_the_field_its_author_wrote(
    tmp_path: Path, entry: dict[str, Any], patch: dict[str, Any], where: str, words: str
) -> None:
    good = {**SWORD, "id": "practice:good"}
    message = _refusal(tmp_path, good, {**entry, **patch})
    place = ".".join(filter(None, ("entries.1", entry["kind"], where)))
    assert message.startswith(f"practice/gear.json: {place}: ")
    assert words in message


@pytest.mark.parametrize(
    ("ability", "words"),
    [
        ("ab_swords", "names unknown Ability 'ab_swords'"),
        ("vf_tough", "names unknown Ability 'vf_tough'"),
        ("ab_area_lore", "gives 'ab_area_lore' and doesn't say which"),
    ],
)
def test_a_weapon_names_an_ability_the_catalog_has(
    tmp_path: Path, ability: str, words: str
) -> None:
    said = _refusal(tmp_path, {**SWORD, "ability": ability})
    assert said == f"practice/gear.json: entry 'practice:sword' ability {words}."


def test_two_pieces_of_gear_with_one_id_are_refused(tmp_path: Path) -> None:
    said = _refusal(tmp_path, SWORD, {**MAIL, "id": SWORD["id"]})
    assert said == "practice/gear.json: duplicate catalog entry id 'practice:sword'."


def test_the_odd_ones_load_as_they_are_written(tmp_path: Path) -> None:
    """A dodge, a bow, a shield, and armor of only one coverage."""
    dodge = {**UNARMED, "id": "practice:duck", "attack": None, "damage": None}
    partial = {**MAIL, "id": "practice:quilt", "full": None}
    full = {**MAIL, "id": "practice:shell", "partial": None}
    entries = (dodge, UNARMED, BOW, SHIELD, partial, full)
    made = _pack(tmp_path, *entries)

    weapons = [made.get(f"practice:{i}") for i in ("duck", "headbutt", "bow", "shield")]
    assert [
        (w.type, w.attack, w.damage, w.range, w.is_unarmed)
        for w in weapons
        if isinstance(w, Weapon)
    ] == [
        ("melee", None, None, None, True),
        ("melee", 4, 6, None, True),
        ("missile", 4, 6, 30, False),
        ("shield", 0, 0, None, False),
    ]
    quilt, shell = made.get("practice:quilt"), made.get("practice:shell")
    assert isinstance(quilt, Armor) and isinstance(shell, Armor)
    assert (quilt.partial, quilt.full) == (Coverage(protection=6, load=4), None)
    assert (shell.partial, shell.full) == (None, Coverage(protection=9, load=6))


def test_a_weapon_needs_its_ability_loaded_beside_it(tmp_path: Path) -> None:
    file = tmp_path / "gear.json"
    sword = {**SWORD, "id": "sword"}
    file.write_text(json.dumps({"entries": [sword]}), encoding="utf-8")
    with pytest.raises(CatalogError, match="unknown Ability 'ab_single_weapon'"):
        load_catalog(tmp_path)
