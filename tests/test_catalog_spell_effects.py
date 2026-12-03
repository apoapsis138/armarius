"""The published spells carry their effects as data (ADR 0002), each citing
the catalog's own source and page."""

import json
from pathlib import Path

import pytest

from ars_magica_manager import catalog
from ars_magica_manager.forms.spell_effects import CONDITION_TOTALS
from ars_magica_manager.models.common import Modifier
from ars_magica_manager.models.traits import Spell, SpellEffect


def _spell(spell_id: str) -> Spell:
    return catalog.load_spell_catalog_by_id()[spell_id]


def _with_effects() -> list[Spell]:
    return [s for s in catalog.load_spell_catalog() if s.effects]


def test_every_catalog_effect_validates_at_load() -> None:
    raw = json.loads(catalog.SPELL_CATALOG_PATH.read_text(encoding="utf-8"))
    entries = [e for s in raw["spells"] for e in s.get("effects") or []]
    assert len(entries) > 45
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


#: Conditions that change no total: they remind the storyguide of what the
#: spell leaves for them to judge.
REMINDERS = {"spell_curse_of_the_desert"}


def test_every_catalog_condition_changes_a_total_the_rules_count() -> None:
    offenders = [
        (spell.id, effect.condition)
        for spell in _with_effects()
        for effect in spell.effects
        if effect.kind == "condition"
        and (
            (not effect.modifiers and spell.id not in REMINDERS)
            or any(m.applies_to not in CONDITION_TOTALS for m in effect.modifiers)
        )
    ]
    assert offenders == []


def test_every_spell_with_effects_cites_its_source_and_page() -> None:
    assert [s.id for s in _with_effects() if not (s.source and s.page)] == []


def test_every_condition_is_named_after_its_spell() -> None:
    # The two longest names are shortened to their heart.
    offenders = [
        (spell.name, effect.condition)
        for spell in _with_effects()
        for effect in spell.effects
        if effect.kind == "condition"
        and effect.condition.casefold() not in spell.name.casefold()
    ]
    assert offenders == []


@pytest.mark.parametrize(
    "spell_id",
    [
        # The target's own Stamina roll shakes off the disease.
        "spell_curse_of_the_leprous_flesh",
        # A trap: it wounds whoever later springs it, not a chosen target.
        "spell_trap_for_the_thief_in_the_night",
        # Aimed with Perception + Finesse against Defense, a roll not made.
        "spell_the_fall",
        # A wind and a chill that linger over an area.
        "spell_talons_of_the_winds",
        "spell_conjuration_of_the_indubitable_cold",
    ],
)
def test_a_spell_the_storyguide_judges_carries_no_effects(spell_id: str) -> None:
    assert _spell(spell_id).effects == []


@pytest.mark.parametrize(
    ("spell_id", "effects", "cited"),
    [
        ("spell_pilum_of_fire", [SpellEffect("damage", amount=15)], ("DE", "344")),
        (
            "spell_the_wound_that_weeps",
            [SpellEffect("wound", wound="light")],
            ("DE", "335"),
        ),
        (
            "spell_the_chirurgeon_s_healing_touch",
            [SpellEffect("healing", wound="light", sources=["injury", "deprivation"])],
            ("DE", "332"),
        ),
        (
            "spell_gentle_touch_of_the_purified_body",
            [SpellEffect("healing", wound="light", sources=["disease", "poison"])],
            ("DE", "332"),
        ),
        (
            "spell_purification_of_the_festering_wounds",
            [SpellEffect("healing", amount=9)],
            ("DE", "332"),
        ),
        (
            "spell_invocation_of_weariness",
            [SpellEffect("fatigue", amount=1)],
            ("DE", "336"),
        ),
        (
            "spell_gift_of_the_bear_s_fortitude",
            [
                SpellEffect(
                    "condition",
                    condition="Gift of the Bear's Fortitude",
                    modifiers=[Modifier("soak", amount=3)],
                )
            ],
            ("DE", "334"),
        ),
        # Damage armour doesn't stop.
        (
            "spell_wizard_s_icy_grip",
            [SpellEffect("damage", amount=20, no_armour=True)],
            ("DE", "346"),
        ),
        (
            "spell_parching_wind",
            [SpellEffect("damage", amount=10, no_armour=True)],
            ("DE", "323"),
        ),
        (
            "spell_curse_of_the_desert",
            [
                SpellEffect("damage", amount=15, no_armour=True),
                SpellEffect("condition", condition="Curse of the Desert"),
            ],
            ("DE", "323"),
        ),
        # A supplement's spell carries its own book.
        (
            "spell_fist_of_crippling",
            [SpellEffect("wound", wound="heavy")],
            ("HP", "86"),
        ),
    ],
)
def test_a_published_spell_carries_its_effects_and_source(
    spell_id: str, effects: list[SpellEffect], cited: tuple[str, str]
) -> None:
    spell = _spell(spell_id)
    assert spell.effects == effects
    assert (spell.source, spell.page) == cited
