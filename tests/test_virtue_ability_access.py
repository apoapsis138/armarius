"""Which Ability groups and Lores a Virtue or Flaw opens at creation (the
Definitive Edition's Virtues and Flaws chapter, pp. 72-76, 78, 98, 104,
111-116, 133, 136 and 140)."""

import pytest

from ars_magica_manager import catalog
from ars_magica_manager.forms.virtue import param_choices
from ars_magica_manager.models import Character, VirtueFlawInstance
from ars_magica_manager.rules import creation_access as ca

RESTRICTED = {"Academic", "Arcane", "Martial"}


def person(*vfs: VirtueFlawInstance) -> Character:
    c = Character(id="c", name="Hugh", type="companion")
    c.virtues_flaws.extend(vfs)
    return c


def vf(vf_id: str, **params: str) -> VirtueFlawInstance:
    return VirtueFlawInstance(vf_id=vf_id, params=dict(params))


def groups(*vfs: VirtueFlawInstance) -> set[str]:
    return ca.opened_types(person(*vfs)) - {"General"}


@pytest.mark.parametrize(
    ("vf_id", "opens"),
    [
        ("vf_brother_sergeant", {"Martial"}),
        ("vf_emir", {"Martial"}),
        ("vf_prestigious_student", {"Academic"}),
        ("vf_templar_commander", {"Academic", "Martial"}),
        ("vf_mentored_by_demons", RESTRICTED),
    ],
)
def test_a_virtue_opens_the_groups_the_book_gives(vf_id, opens):
    assert groups(vf(vf_id)) == opens


@pytest.mark.parametrize(
    ("vf_id", "named", "opens"),
    [
        ("vf_custos", "martial", {"Martial"}),
        ("vf_custos", "arcane", {"Arcane"}),
        ("vf_templar_specialist", "academic", {"Academic"}),
        ("vf_wise_one", "arcane", {"Arcane"}),
        ("vf_wise_one", "academic", {"Academic"}),
    ],
)
def test_a_one_group_virtue_opens_only_the_group_it_names(vf_id, named, opens):
    assert groups(vf(vf_id, ability_group=named)) == opens


@pytest.mark.parametrize(
    ("vf_id", "opens"),
    [
        ("vf_custos", RESTRICTED),
        ("vf_templar_specialist", RESTRICTED),
        ("vf_wise_one", {"Academic", "Arcane"}),
    ],
)
def test_a_one_group_virtue_with_no_group_named_keeps_its_choices_open(vf_id, opens):
    assert groups(vf(vf_id)) == opens


def test_the_group_is_chosen_from_the_groups_the_book_allows():
    by_id = catalog.load_virtue_flaw_catalog_by_id()

    def offered(vf_id: str) -> list[str]:
        return [value for _, value in param_choices(by_id[vf_id])["ability_group"]]

    assert offered("vf_custos") == ["academic", "arcane", "martial"]
    assert offered("vf_templar_specialist") == ["academic", "arcane", "martial"]
    assert offered("vf_wise_one") == ["academic", "arcane"]


def test_a_named_group_shows_in_the_virtues_name():
    by_id = catalog.load_virtue_flaw_catalog_by_id()
    label = catalog.describe_virtue_flaw(
        vf("vf_custos", ability_group="martial"), by_id
    )
    assert label == "Custos (Martial)"


@pytest.mark.parametrize(
    ("vfs", "opens"),
    [
        ([vf("vf_pagan", lore="magic lore")], {"Magic Lore"}),
        ([vf("vf_pagan", lore="faerie lore")], {"Faerie Lore"}),
        ([vf("vf_pagan")], {"Magic Lore", "Faerie Lore"}),
        ([vf("vf_magical_fascination", lore="faerie lore")], {"Faerie Lore"}),
        ([vf("vf_magical_fascination")], {"Magic Lore", "Faerie Lore"}),
        ([vf("vf_outsider")], set()),
        ([vf("vf_demonic_blood")], {"Infernal Lore"}),
        ([vf("vf_blood_of_the_nephilim")], {"Dominion Lore"}),
        (
            [vf("vf_sufi")],
            {"Theology: Islam", "Islamic Law", "Dominion Lore"},
        ),
        ([vf("vf_imagined_folk_tradition_vulnerability")], {"Faerie Lore"}),
    ],
)
def test_a_virtue_opens_the_lores_the_book_names(vfs, opens):
    assert ca.opened_by_virtues(person(*vfs)) == opens


def test_the_lore_is_chosen_from_the_two_the_book_gives():
    by_id = catalog.load_virtue_flaw_catalog_by_id()
    for vf_id in ("vf_pagan", "vf_magical_fascination"):
        lores = [value for _, value in param_choices(by_id[vf_id])["lore"]]
        assert lores == ["faerie lore", "magic lore"]


@pytest.mark.parametrize(
    ("vfs", "ability", "cap"),
    [
        ([vf("vf_imagined_folk_tradition_vulnerability")], "Faerie Lore", 1),
        ([vf("vf_magical_fascination", lore="magic lore")], "Magic Lore", 1),
        ([vf("vf_magical_fascination")], "Magic Lore", 1),
        ([vf("vf_pagan", lore="magic lore")], "Magic Lore", 5),
        (
            [
                vf("vf_imagined_folk_tradition_vulnerability"),
                vf("vf_faerie_upbringing"),
            ],
            "Faerie Lore",
            5,
        ),
        ([vf("vf_arcane_lore"), vf("vf_magical_fascination")], "Magic Lore", 5),
    ],
)
def test_a_lore_opened_only_by_a_flaw_stops_at_a_score_of_one(vfs, ability, cap):
    assert ca.ability_cap_for(person(*vfs), 25, ability) == cap


@pytest.mark.parametrize(
    "vf_id",
    ["vf_custos", "vf_wise_one", "vf_templar_specialist", "vf_pagan"],
)
def test_a_choice_that_may_stay_blank_asks_for_nothing_of_a_quick_form(vf_id):
    assert not catalog.load_virtue_flaw_catalog_by_id()[vf_id].names_something


@pytest.mark.parametrize("group", ["martial", "arcane"])
def test_a_custos_outside_the_academic_group_may_still_learn_latin(group):
    c = person(vf("vf_custos", ability_group=group))
    assert ca.may_learn(c, "Dead Language: Latin")
    assert not ca.may_learn(
        person(vf("vf_wise_one", ability_group=group)), "Great Weapon"
    )


def test_mentored_by_demons_opens_the_restricted_groups_but_not_for_animals():
    assert groups(vf("vf_mentored_by_demons")) == RESTRICTED
    assert "vf_mentored_by_demons" not in ca.OPENS


def test_a_major_pagan_opens_the_lores_like_a_minor_one():
    c = person(vf("vf_pagan_major", lore="magic lore"))
    assert ca.opened_by_virtues(c) == {"Magic Lore"}


def test_a_flaw_that_caps_a_lore_leaves_other_abilities_alone():
    c = person(vf("vf_imagined_folk_tradition_vulnerability"))
    assert ca.ability_cap_for(c, 25, "Brawl") == 5
