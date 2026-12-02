"""The Ars Magica Open License obligations: every catalog
carries Atlas's attribution line, and Help's About this App shows the licences
and credits."""

import json

import pytest

from ars_magica_manager import DATA_DIR, ROOT, catalog

#: The attribution statement Atlas Games asks for, word for word.
ATLAS = (
    "Based on the material for Ars Magica, ©1993–2024, licensed by Trident, "
    "Inc. d/b/a Atlas Games®, under Creative Commons Attribution-ShareAlike "
    '4.0 International license 4.0 ("CC-BY-SA 4.0").'
)
CATALOGS = sorted(DATA_DIR.glob("*_catalog.json"))


def test_there_are_catalogs_to_check():
    assert len(CATALOGS) >= 7


@pytest.mark.parametrize("path", CATALOGS, ids=lambda path: path.name)
def test_every_catalog_carries_atlas_attribution(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    assert data["attribution"].endswith(ATLAS)


def test_catalog_loads_a_bare_list_or_an_attributed_file(tmp_path):
    entry = {"id": "house_x", "name": "X", "description": "An X."}
    bare = tmp_path / "bare.json"
    bare.write_text(json.dumps([entry]), encoding="utf-8")
    attributed = tmp_path / "attributed.json"
    attributed.write_text(
        json.dumps({"attribution": ATLAS, "entries": [entry]}), encoding="utf-8"
    )
    assert catalog.load_house_catalog(bare) == catalog.load_house_catalog(attributed)
    assert catalog.load_house_catalog(bare)[0].name == "X"


def test_notice_names_the_licences_and_trademarks():
    notice = " ".join((ROOT / "NOTICE.md").read_text(encoding="utf-8").split())
    assert ATLAS in notice
    assert "GNU General Public License, version 3" in notice
    assert "Paradox Interactive AB and are used with permission." in notice
    assert "GNU GENERAL PUBLIC LICENSE" in (ROOT / "LICENSE").read_text(
        encoding="utf-8"
    )
