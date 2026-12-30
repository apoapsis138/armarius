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
    CostClass,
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


def _pack(
    tmp_path: Path, *entries: dict[str, Any], base: Catalog | None = None
) -> Catalog:
    """The book's catalog with a Content pack of `entries` on top."""
    folder = tmp_path / "practice"
    files = {"gear.json": [_said(entry) for entry in entries]}
    write_content_pack(folder, files, name="practice")
    return load_pack(folder, base=base or load_definitive_edition())


def _refusal(tmp_path: Path, *entries: dict[str, Any]) -> str:
    base = load_definitive_edition()
    before = dict(base.entries)
    with pytest.raises(CatalogError) as raised:
        _pack(tmp_path, *entries, base=base)
    assert dict(base.entries) == before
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
        (SWORD, {"min_strength": None}, "min_strength", "go together"),
        (SWORD, {"attack": None}, "attack", "only a way to fight unarmed"),
        (SWORD, {"damage": None}, "damage", "only a way to fight unarmed"),
        (UNARMED, {"attack": None}, "attack", "go together"),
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
        ("ab_penetration", "names 'ab_penetration', which is never rolled"),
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


#: The weapon tables of DE pp. 400-401, column for column: Ability, Init, Atk,
#: Dfn, Dam, Str, Load, Cost, and Range last. A dash is the book's "n/a".
PRINTED_WEAPONS = """
Dodge           | Brawl  |  0 | -  |  0 | -  | -  | 0 | -
Fist            | Brawl  |  0 | 0  |  0 | 0  | -  | 0 | -
Kick            | Brawl  | -1 | 0  | -1 | 3  | -  | 0 | -
Gauntlet        | Brawl  |  0 | 0  |  1 | 2  | -3 | 0 | Inexp
Bludgeon        | Brawl  |  0 | 2  |  0 | 2  | -2 | 1 | Inexp
Dagger          | Brawl  |  0 | 2  |  0 | 3  | -3 | 0 | Inexp
Knife           | Brawl  |  0 | 1  |  0 | 2  | -6 | 0 | Inexp
Axe             | Single |  1 | 4  |  0 | 6  | 0  | 1 | Std
Club            | Single |  1 | 2  |  1 | 3  | -2 | 1 | Inexp
Hatchet         | Single |  0 | 3  |  0 | 4  | -2 | 1 | Inexp
Lance           | Single |  2 | 4  |  0 | 5  | 0  | 2 | Std
Mace            | Single |  1 | 3  |  0 | 8  | 0  | 2 | Std
Mace and Chain  | Single |  2 | 3  |  0 | 7  | 0  | 2 | Std
Spear, Short    | Single |  2 | 2  |  0 | 5  | -1 | 1 | Inexp
Sword, Short    | Single |  1 | 3  |  1 | 5  | -1 | 1 | Std
Sword, Long     | Single |  2 | 4  |  1 | 6  | 0  | 1 | Exp
Shield, Buckler | Single |  0 | 0  |  1 | 0  | -2 | 1 | Std
Shield, Round   | Single |  0 | 0  |  2 | 0  | -1 | 2 | Inexp
Shield, Heater  | Single |  0 | 0  |  3 | 0  | 0  | 2 | Std
Cudgel          | Great  |  1 | 4  |  1 | 7  | 1  | 2 | Inexp
Farm Implement  | Great  |  1 | 3  |  1 | 5  | 0  | 2 | Inexp
Flail           | Great  |  1 | 3  |  1 | 8  | 0  | 2 | Inexp
Pole Arm        | Great  |  3 | 4  |  1 | 8  | 0  | 2 | Std
Pole Axe        | Great  |  1 | 5  |  0 | 11 | 1  | 2 | Std
Spear, Long     | Great  |  3 | 3  |  1 | 7  | 0  | 3 | Inexp
Sword, Great    | Great  |  2 | 5  |  2 | 9  | 1  | 2 | Exp
Staff           | Great  |  2 | 3  |  3 | 2  | -1 | 2 | Inexp
Warhammer       | Great  |  0 | 6  |  0 | 12 | 2  | 3 | Std
Axe, Throwing   | Thrown |  0 | 2  |  0 | 6  | 0  | 1 | Std   | 5
Javelin         | Thrown |  0 | 2  |  0 | 5  | 0  | 1 | Std   | 10
Knife           | Thrown |  0 | 1  |  0 | 2  | -2 | 0 | Inexp | 5
Sling           | Thrown | -3 | 1  |  0 | 4  | -3 | 0 | Inexp | 20
Stone           | Thrown |  0 | 1  |  0 | 2  | -1 | 1 | Inexp | 5
Bow, Long       | Bow    | -2 | 4  |  0 | 8  | 2  | 2 | Exp   | 30
Bow, Short      | Bow    | -1 | 3  |  0 | 6  | -1 | 2 | Std   | 15
"""
#: The Armor Table of DE p. 400: partial and full Prot and Load, and Cost.
PRINTED_ARMOR = """
Quilted/Fur              | 1 | 2 | - | - | Inexp
Heavy Leather            | 2 | 3 | - | - | Inexp
Metal Reinforced Leather | 2 | 2 | 4 | 4 | Std
Leather Scale            | 3 | 3 | 5 | 5 | Std
Metal Scale              | 4 | 4 | 7 | 7 | Std
Chain Mail               | 6 | 4 | 9 | 6 | Exp
"""
ABILITIES = {
    "ab_brawl": "Brawl",
    "ab_single_weapon": "Single",
    "ab_great_weapon": "Great",
    "ab_thrown_weapon": "Thrown",
    "ab_bows": "Bow",
}
COSTS: dict[CostClass | None, str] = {
    "inexpensive": "Inexp",
    "standard": "Std",
    "expensive": "Exp",
    None: "-",
}


def _rows(printed: str) -> list[list[str]]:
    lines = printed.strip().splitlines()
    return sorted([cell.strip() for cell in line.split("|")] for line in lines)


def _cells(*figures: int | None) -> list[str]:
    return ["-" if figure is None else str(figure) for figure in figures]


def test_every_weapon_and_shield_is_as_the_book_prints_it() -> None:
    entries = load_definitive_edition().entries.values()
    weapons = [entry for entry in entries if isinstance(entry, Weapon)]
    assert _rows(PRINTED_WEAPONS) == sorted(
        [
            w.name,
            ABILITIES[w.ability],
            *_cells(w.initiative, w.attack, w.defense, w.damage, w.min_strength),
            str(w.load),
            COSTS[w.cost],
            *([str(w.range)] if w.type == "missile" else []),
        ]
        for w in weapons
    )
    assert {w.name for w in weapons if w.is_unarmed} == {"Dodge", "Fist", "Kick"}
    assert all((w.type == "shield") == w.name.startswith("Shield") for w in weapons)
    pages = {(w.type, w.citation.page) for w in weapons}
    assert pages == {("melee", 400), ("shield", 400), ("missile", 401)}
    assert all(w.text for w in weapons)


def test_every_armor_is_as_the_book_prints_it() -> None:
    entries = load_definitive_edition().entries.values()
    armors = [entry for entry in entries if isinstance(entry, Armor)]
    assert _rows(PRINTED_ARMOR) == sorted(
        [
            a.name,
            *(
                cell
                for worn in (a.partial, a.full)
                for cell in (
                    _cells(worn.protection, worn.load) if worn else _cells(None, None)
                )
            ),
            COSTS[a.cost],
        ]
        for a in armors
    )
    assert all(a.text and a.citation.page == 400 for a in armors)
