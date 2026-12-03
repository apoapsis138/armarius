"""The published spells carry their effects as data (ADR 0002), each citing
the catalog's own source and page."""

import json
from pathlib import Path

import pytest

from ars_magica_manager import catalog
from ars_magica_manager.forms.spell_effects import CONDITION_TOTALS
from ars_magica_manager.models.common import Modifier
from ars_magica_manager.models.traits import SpellEffect


def _spell(spell_id: str):
    return catalog.load_spell_catalog_by_id()[spell_id]


def _effects_of(spell_id: str) -> list[SpellEffect]:
    return _spell(spell_id).effects


def test_every_catalog_effect_validates_at_load() -> None:
    raw = json.loads(catalog.SPELL_CATALOG_PATH.read_text(encoding="utf-8"))
    entries = [e for s in raw["spells"] for e in s.get("effects") or []]
    assert len(entries) > 50
    loaded = [e for s in catalog.load_spell_catalog() for e in s.effects]
    assert loaded == [SpellEffect.from_dict(e) for e in entries]


def test_a_catalog_with_a_bad_effect_fails_at_load(tmp_path: Path) -> None:
    bad = tmp_path / "spells.json"
    bad.write_text(
        json.dumps(
            {
                "spells": [
                    {
                        "id": "spell_x",
                        "name": "X",
                        "technique": "Perdo",
                        "form": "Corpus",
                        "effects": [{"kind": "wound", "wound": "grazed"}],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="wound effect"):
        catalog.load_spell_catalog(bad)


def test_every_catalog_condition_changes_a_total_the_rules_count() -> None:
    for spell in catalog.load_spell_catalog():
        for effect in spell.effects:
            if effect.kind == "condition":
                assert effect.modifiers, spell.id
                for m in effect.modifiers:
                    assert m.applies_to in CONDITION_TOTALS, (spell.id, m)


def test_every_spell_with_effects_cites_its_source_and_page() -> None:
    for spell in catalog.load_spell_catalog():
        if spell.effects:
            assert spell.source and spell.page, spell.id


def test_pilum_of_fire_does_plus_fifteen_damage() -> None:
    spell = _spell("spell_pilum_of_fire")
    assert spell.effects == [SpellEffect("damage", amount=15)]
    assert (spell.source, spell.page) == ("DE", "344")


def test_the_wound_that_weeps_inflicts_a_light_wound() -> None:
    spell = _spell("spell_the_wound_that_weeps")
    assert spell.effects == [SpellEffect("wound", wound="light")]
    assert (spell.source, spell.page) == ("DE", "335")


def test_the_chirurgeons_healing_touch_heals_a_light_wound() -> None:
    spell = _spell("spell_the_chirurgeon_s_healing_touch")
    assert spell.effects == [SpellEffect("healing", wound="light")]
    assert (spell.source, spell.page) == ("DE", "332")


def test_purification_of_the_festering_wounds_aids_recovery() -> None:
    assert _effects_of("spell_purification_of_the_festering_wounds") == [
        SpellEffect("healing", amount=9)
    ]


def test_invocation_of_weariness_takes_a_fatigue_level() -> None:
    assert _effects_of("spell_invocation_of_weariness") == [
        SpellEffect("fatigue", amount=1)
    ]


def test_gift_of_the_bears_fortitude_leaves_a_soak_condition() -> None:
    spell = _spell("spell_gift_of_the_bear_s_fortitude")
    assert spell.effects == [
        SpellEffect(
            "condition",
            condition="Gift of the Bear's Fortitude",
            modifiers=[Modifier("soak", amount=3)],
        )
    ]
    assert (spell.source, spell.page) == ("DE", "334")


def test_a_supplement_spell_carries_its_own_source() -> None:
    spell = _spell("spell_fist_of_crippling")
    assert spell.effects == [SpellEffect("wound", wound="heavy")]
    assert (spell.source, spell.page) == ("HP", "86")
