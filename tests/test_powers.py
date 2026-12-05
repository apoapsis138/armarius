"""A character's powers from their Virtues (DE pp. 81-106): Initiative,
Fatigue and Confidence by kind, the levels each Virtue gives, a Personal
Power's limit, the items a Virtue gives, and the Powers section's form."""

from typing import Any

from ars_magica_manager.forms import power as power_forms
from ars_magica_manager.models import (
    LESSER,
    Character,
    Characteristics,
    CharacterPower,
    EnchantedDevice,
    InstilledEffect,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import powers


def person(*vf_ids: str, quickness: int = 2) -> Character:
    c = Character(
        id="c",
        name="Sula",
        type="companion",
        characteristics=Characteristics(quickness=quickness),
    )
    c.virtues_flaws.extend(VirtueFlawInstance(vf_id=v) for v in vf_ids)
    return c


def _ops(c: Character) -> Any:
    """The Powers section's Add, Edit and Delete (each there)."""
    return power_forms.ops(c)


def test_initiative_fatigue_and_confidence_by_kind():
    c = person()
    greater = CharacterPower("Owl", "Greater Power", level=30)
    lesser = CharacterPower("Warmth", "Lesser Power", level=30)
    ritual = CharacterPower("Rite", "Ritual Power", level=20)
    focus = CharacterPower("Fire", "Focus Power", level=10)
    assert powers.initiative(c, greater) == 2 - 3
    assert powers.initiative(c, lesser) == 2 - 12
    assert powers.fatigue(greater) == 1 and powers.fatigue(lesser) == 2
    assert powers.confidence(ritual) == 4 and powers.confidence(greater) == 0
    assert powers.initiative(c, focus) == 0


def test_each_virtue_gives_its_levels_and_problems_say_when_over():
    c = person("vf_lesser_power")
    c.powers = [
        CharacterPower("A", "Lesser Power", level=15, penetration=5),
        CharacterPower("B", "Lesser Power", level=10),
    ]
    assert powers.problems(c) == ["Lesser Power: 30 levels used of 25 (DE p. 90)."]
    c.virtues_flaws.append(VirtueFlawInstance(vf_id="vf_lesser_power"))
    assert powers.problems(c) == []


def test_powers_without_their_virtue_are_a_problem():
    c = person()
    c.powers = [CharacterPower("A", "Lesser Power", level=5)]
    assert powers.problems(c) == ["No Lesser Power Virtue for its powers (DE p. 90)."]


def test_a_personal_power_must_be_personal_or_constant():
    c = person("vf_personal_power")
    c.powers = [CharacterPower("Grow", "Personal Power", level=10, range="Touch")]
    assert "must be Range Personal or constant" in powers.problems(c)[0]


def test_items_from_virtues_keep_within_their_levels():
    c = person("vf_minor_enchantments")
    found = powers.item_problems(
        c,
        [(powers.MINOR_ENCHANTMENTS, [20, 10], LESSER), (powers.REDCAP, [10], LESSER)],
    )
    assert "Minor Enchantments: 30 levels of 25 (DE p. 98)." in found
    assert "No Redcap Virtue for its items." in found


def test_the_form_adds_a_power_and_its_inspector_counts_the_virtue():
    c = person("vf_greater_power")
    form = _ops(c).add()
    values = {"name": "Owl", "virtue": "Greater Power", "level": 30, "penetration": 10}
    assert "Greater Power: 40 of 50 levels" in form.live(values)
    form.apply(values)
    assert c.powers[0].name == "Owl" and c.powers[0].penetration == 10


def _owl() -> Character:
    c = person("vf_greater_power")
    c.powers = [
        CharacterPower(
            "Owl",
            "Greater Power",
            "Muto",
            "Animal",
            level=30,
            penetration=10,
            range="Personal",
            duration="Sun",
            target="Individual",
            description="Takes an owl's shape",
        )
    ]
    return c


def test_the_powers_section_shows_each_power_and_its_figures():
    c = _owl()
    assert power_forms.title(c) == "Powers (1)"
    table = power_forms.table(c)
    assert table.columns == [
        "Power",
        "Virtue",
        "Arts, level",
        "Init, Fatigue, Penetration",
    ]
    assert table.rows == [
        ["Owl", "Greater Power", "MuAn 30", "Init -1, 1 Fatigue, Pen 10"]
    ]
    info = power_forms.info(c, 0)
    assert "Muto Animal 30  ·  R: Personal  D: Sun  T: Individual" in info
    assert "Takes an owl's shape" in info
    assert info.endswith("Greater Power: 40 of 50 levels (DE p. 84)")
    assert power_forms.info(person(), None) == "[dim]No powers.[/]"


def test_a_ritual_powers_figures_name_its_confidence():
    c = person("vf_ritual_power")
    c.powers = [CharacterPower("Rite", "Ritual Power", level=20)]
    assert power_forms.table(c).rows[0][3] == "Init -6, 1 Fatigue, 4 Confidence, Pen 0"


def test_an_item_a_virtue_gives_counts_against_its_levels():
    c = person()
    saga = Saga(
        id="s",
        name="S",
        characters=[c],
        enchanted_devices=[
            EnchantedDevice(
                id="d",
                name="Ring",
                holder_kind="character",
                holder_id="c",
                type=LESSER,
                granted_by=powers.MINOR_ENCHANTMENTS,
                effects=[InstilledEffect(id="e", level=10)],
            )
        ],
    )
    assert power_forms.held_items(saga, c) == [
        (powers.MINOR_ENCHANTMENTS, [10], LESSER)
    ]
    assert any(
        "No Minor Enchantments Virtue" in line
        for line in power_forms.budget_lines(c, saga)
    )
    # The details panel warns of it too.
    assert "No Minor Enchantments Virtue" in power_forms.info(c, None, saga)


def test_editing_a_power_keeps_its_id_and_delete_asks_first():
    c = _owl()
    old = c.powers[0]
    form = _ops(c).edit(0)
    assert form.title == "Edit a Power"
    assert form.save_label == "Save"
    values = {f.key: f.value for f in form.fields()} | {"description": ""}
    # The inspector counts the edited power in place of the old one.
    assert "Greater Power: 30 of 50 levels" in form.live(values | {"level": 20})
    form.apply(values)
    [edited] = c.powers
    assert edited is not old and edited.id == old.id
    assert edited.description == ""
    ops = _ops(c)
    assert ops.rows() == ["Owl"]
    confirm = ops.remove(0)
    assert confirm.question == "Delete Owl?"
    confirm.apply()
    assert c.powers == []
