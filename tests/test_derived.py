"""Derived character values."""

import pytest

from ars_magica_manager import sheet_text
from ars_magica_manager.models import (
    AnimalForm,
    Background,
    Character,
    Characteristics,
    Condition,
    Modifier,
    Possession,
    VirtueFlawInstance,
    Wounds,
)
from ars_magica_manager.rules import derived, divine_state
from ars_magica_manager.rules.breakdown import Breakdown, Line


def _character(*vf_ids: str, **kw) -> Character:
    return Character(
        id="c",
        name="C",
        type="companion",
        virtues_flaws=[VirtueFlawInstance(vf_id=v) for v in vf_ids],
        **kw,
    )


@pytest.mark.parametrize(
    ("vf_ids", "size"),
    [((), 0), (("vf_large",), 1), (("vf_giant_blood",), 2), (("vf_dwarf",), -2)],
)
def test_size_from_virtues_and_flaws(vf_ids, size):
    assert derived.size(_character(*vf_ids)).total == size


def test_size_text_shows_where_it_comes_from():
    assert sheet_text.size_text(_character()) == "0"
    assert sheet_text.size_text(_character("vf_large")) == "1 (base 0, Large +1)"


@pytest.mark.parametrize(
    ("size", "bands"),
    [
        (0, [(1, 5), (6, 10), (11, 15), (16, 20), (21, None)]),
        (2, [(1, 7), (8, 14), (15, 21), (22, 28), (29, None)]),
        (-3, [(1, 2), (3, 4), (5, 6), (7, 8), (9, None)]),
        (-6, [(1, 1), (2, 2), (3, 3), (4, 4), (5, None)]),
    ],
)
def test_damage_table(size, bands):
    assert [(low, high) for _, low, high in derived.wound_ranges(size)] == bands


def test_wound_for_an_excess():
    assert derived.wound_for(0, 0) is None
    assert derived.wound_for(7, 0) == "Medium"
    assert derived.wound_for(21, 0) == "Dead"
    assert derived.wound_for(7, 2) == "Light"


def test_penalties_add_up():
    assert derived.wound_penalty(Wounds(light=2, medium=1, heavy=1)) == -10
    assert derived.fatigue_penalty("tired") == -3
    assert derived.fatigue_penalty("winded") == 0


@pytest.mark.parametrize(
    ("load", "burden"), [(0, 0), (1, 1), (2, 1), (3, 2), (7, 3), (55, 10), (66, 11)]
)
def test_burden(load, burden):
    assert derived.burden(load) == burden


def test_encumbrance_is_burden_less_positive_strength():
    assert derived.encumbrance(7, 0) == 3
    assert derived.encumbrance(7, 2) == 1
    assert derived.encumbrance(7, 5) == 0
    assert derived.encumbrance(7, -2) == 3  # no extra penalty for low Strength


def test_soak_from_stamina_armour_virtues_and_the_adjustment():
    character = _character(
        "vf_tough",
        characteristics=Characteristics(stamina=2),
        inventory=[
            Possession(
                id="a", kind="armor", name="Leather", armor_protection=2, load=2
            ),
            Possession(id="b", kind="armor", name="Chain", armor_protection=6, load=6),
            Possession(id="w", kind="weapon", name="Sword", load=1, quantity=2),
        ],
        wounds=Wounds(soak=-1),
    )
    soak = derived.soak(character)
    assert soak.total == 2 + 6 + 3 - 1
    assert derived.terms(soak) == "Stamina +2, Chain +6, Tough +3, Adjustment -1"
    # Only the armour worn (the Chain) and the weapons carried (DE p. 403).
    assert derived.carried_load(character.inventory) == 6 + 2


def test_armour_soak_is_what_the_worn_armour_adds():
    bare = _character(characteristics=Characteristics(stamina=2))
    assert derived.armour_soak(bare) == 0
    mail = Possession(id="b", kind="armor", name="Chain", armor_protection=6, load=6)
    worn = _character("vf_tough", inventory=[mail])
    assert derived.armour_soak(worn) == 6
    assert derived.soak(worn).total == 6 + 3


def test_frail_and_nephilim():
    assert derived.soak(_character("vf_frail")).total == -3
    assert derived.size(_character("vf_blood_of_the_nephilim")).total == 1


def test_a_penalty_made_better_stops_at_zero():
    # No Fatigue's +5 lifts Weary's -1 no further than 0.
    assert derived.fatigue_penalty("weary", [VirtueFlawInstance("vf_no_fatigue")]) == 0


def test_an_unknown_fatigue_level_has_no_penalty_to_worsen():
    worse = Condition(
        name="Drained", modifiers=[Modifier("fatigue_penalty", amount=-2)]
    )
    assert derived.fatigue_penalty("nonsense", conditions=[worse]) == 0


def test_a_multiplier_only_soak_modifier_adds_nothing():
    held = Condition(name="Doubled", modifiers=[Modifier("soak", multiplier=2)])
    person = _character(characteristics=Characteristics(stamina=2), conditions=[held])
    assert derived.soak(person).total == 2


def test_soak_s_total_is_its_lines_added_up():
    person = _character(
        "vf_tough",
        characteristics=Characteristics(stamina=1),
        animal=AnimalForm(kind="hoofed", protection=2),
        background=Background(church_rank="Pope"),
    )
    found = derived.soak(person)
    assert found.total == sum(line.amount or 0 for line in found.lines)
    assert {line.label: line.amount for line in found.lines}["Natural Protection"] == 2


@pytest.mark.parametrize(
    ("amounts", "skip", "said"),
    [
        ((0, 3), True, "Tough +3"),
        ((0, 3), False, "Stamina +0, Tough +3"),
        ((1, 0), True, "Stamina +1, Tough +0"),
    ],
)
def test_terms_skip_only_a_first_zero_when_asked(amounts, skip, said):
    found = Breakdown(
        total=sum(amounts),
        lines=[Line("Stamina", amount=amounts[0]), Line("Tough", amount=amounts[1])],
    )
    assert derived.terms(found, skip_first_zero=skip) == said


def test_worn_armour_is_the_suit_worn_or_none():
    suit = Possession(
        id="a", name="Mail", kind="armor", armor_protection=3, carried=True
    )
    assert derived.worn_armour([]) is None
    assert derived.worn_armour([suit]) is suit


def test_a_catalog_entry_s_cost_wins_over_the_typed_quality():
    dagger = Possession(
        id="w",
        name="Dagger",
        kind="weapon",
        gear_id="weapon_dagger",
        gear_quality="Standard",
    )
    assert derived.weapon_cost(dagger) == "Inexpensive"
    leather = Possession(
        id="a",
        name="Leather",
        kind="armor",
        gear_id="armor_heavy_leather",
        gear_quality="Standard",
        carried=True,
    )
    primitive = _character("vf_primitive_equipment")
    assert derived.primitive_armour(primitive, leather) is False
    padded = Possession(
        id="p",
        name="Padded",
        kind="armor",
        gear_id="armor_piece_padded_cuirass",
        gear_quality="Standard",
        carried=True,
    )
    assert derived.primitive_armour(primitive, padded) is False


def test_a_halved_penalty_rounds_down():
    # No rounding named, so down (DE p. 6): a Medium wound's -3 halved is -2.
    hurt = _character(wounds=Wounds(medium=1))
    assert derived.body_lines(hurt, halved=True) == [
        Line("Wounds", amount=-2, source=derived.BODY_SOURCE)
    ]


def test_a_divine_form_s_soak_counts_in_the_total():
    contemplative = _character(characteristics=Characteristics(stamina=1))
    divine_state.set_path(contemplative, divine_state.CONTEMPLATIVE)
    divine_state.note_ascent(contemplative)
    contemplative.aging.warping_score = 6
    assert derived.soak(contemplative).total == 1 + 1
