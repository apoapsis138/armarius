"""Creating a hedge tradition's member: the Tradition Training step."""

from support import offer_only

from ars_magica_manager import creation, sourcebooks, storage, traditions, worksheet
from ars_magica_manager.forms import menu_steps
from ars_magica_manager.forms import worksheet as wf
from ars_magica_manager.models import Character, CreationXp, Saga, VirtueFlawInstance
from ars_magica_manager.rules import creation as rules
from ars_magica_manager.rules import creation_access as access
from ars_magica_manager.rules import creation_tradition as ct
from ars_magica_manager.rules import creation_virtues as cv


def _saga(*offered: str) -> Saga:
    return offer_only(Saga(id="s", name="S"), *offered)


def _member(tradition: str, *vf_ids: str, kind: str = "companion") -> Character:
    character = Character(id="c", name="Hild", type=kind)
    character.traditions = [tradition]
    character.in_creation = True
    character.virtues_flaws = [VirtueFlawInstance(v) for v in vf_ids]
    return character


def _checks(saga: Saga, character: Character) -> dict[str, str]:
    return {
        c.label: c.status for c in rules.checks(saga, character) if c.step == "training"
    }


def test_a_gifted_vitki_trains_and_is_opened():
    saga = _saga("trad_vitkir")
    vitki = _member("trad_vitkir", "vf_the_gift")
    assert "training" in [s.key for s in rules.steps_for(vitki)]
    assert (ct.xp_budget(vitki), ct.level_budget(vitki)) == (290, 120)
    wf.add_tradition_virtues(vitki).apply()
    assert {vf.vf_id for vf in vitki.virtues_flaws} >= {"vf_vitki"}
    assert len(ct.unopened(vitki)) == 24
    wf.open_tradition(vitki).apply()
    fehu = next(a for a in vitki.abilities if a.name == "Fehu")
    assert (fehu.xp, fehu.xp_table) == (0, "art")
    assert "Fehu" in ct.targets(vitki)
    checks = _checks(saga, vitki)
    assert checks["The Opening's Arts and Abilities given"] == "pass"
    assert checks["Rune Magic at least 1"] == "warn"
    assert checks["At least 120 xp on the tradition's Arts"] == "warn"


def test_runes_have_the_tradition_cap_not_the_age_cap():
    vitki = _member("trad_vitkir", "vf_the_gift")
    assert access.ability_cap_for(vitki, 25, "Fehu") == 10
    assert access.ability_cap_for(vitki, 25, "Brawl") is not None


def test_spending_the_apprenticeship_and_the_rune_cap():
    saga = _saga("trad_vitkir")
    vitki = _member("trad_vitkir", "vf_the_gift", "vf_vitki")
    wf.open_tradition(vitki).apply()
    creation.spend_creation_xp(vitki, CreationXp("training", "Fehu", 66))  # 11
    creation.spend_creation_xp(vitki, CreationXp("training", "Uruz", 55))
    checks = _checks(saga, vitki)
    assert checks["At least 120 xp on the tradition's Arts"] == "pass"
    assert checks["No Art above 10 at creation"] == "warn"
    assert checks["Apprenticeship xp: 290"] == "pass"


def test_a_gifted_member_trains_one_supernatural_ability_without_its_virtue():
    saga = _saga("trad_vitkir")
    vitki = _member("trad_vitkir", "vf_the_gift", "vf_vitki")
    assert "Second Sight" in ct.targets(vitki)
    creation.spend_creation_xp(vitki, CreationXp("training", "Second Sight", 5))
    assert "Only the tradition's Arts and open Abilities" not in _checks(saga, vitki)


def test_an_ungifted_vitki_is_told_to_take_the_gift():
    saga = _saga("trad_vitkir")
    found = rules.checks(saga, _member("trad_vitkir", "vf_vitki"))
    gift = next(c for c in found if c.label == "A Vitkir member has The Gift")
    assert (gift.step, gift.status) == ("concept", "warn")


def test_well_and_poorly_trained_change_the_apprenticeship():
    gruagach = _member(
        "trad_gruagachan", "vf_well_trained_gruagach", "vf_well_trained_gruagach"
    )
    assert (ct.xp_budget(gruagach), ct.level_budget(gruagach)) == (164, 82)
    gifted = _member("trad_gruagachan", "vf_the_gift", "vf_poorly_trained_gruagach")
    assert (ct.xp_budget(gifted), ct.level_budget(gifted)) == (110, 55)


def test_a_nightwalker_has_no_training_step():
    nightwalker = _member("trad_nightwalkers", "vf_nightwalker")
    assert "training" not in [s.key for s in rules.steps_for(nightwalker)]
    assert ct.missing_virtues(nightwalker) == ["vf_nightwalker_tradition"]


def test_the_opening_gives_free_virtues_outside_the_balance():
    magician = _member("trad_learned_magicians", "vf_the_gift", "vf_entreat_the_powers")
    benefit = cv.free_benefit(magician, books=sourcebooks.RuleBooks.ALL)
    assert benefit.virtue_points == 3
    assert benefit.giver == "the tradition"
    assert cv.virtue_allowance(magician, 0, books=sourcebooks.RuleBooks.ALL) == (3, 3)


def test_a_vitki_takes_one_free_minor_supernatural_virtue():
    vitki = _member("trad_vitkir", "vf_the_gift", "vf_vitki")
    assert cv.free_benefit(vitki, books=sourcebooks.RuleBooks.ALL).missing == (
        "a Minor Supernatural Virtue from the master",
    )
    vitki.virtues_flaws.append(VirtueFlawInstance("vf_fast_caster_runes"))
    assert cv.free_benefit(vitki, books=sourcebooks.RuleBooks.ALL).virtue_points == 1


def test_the_worksheet_offers_the_tradition_on_concept():
    saga = _saga("trad_folk_witches")
    witch = Character(id="c", name="Agnes", type="companion")
    labels = [
        a.label for a in worksheet.panel_for(witch, "concept").actions(saga, witch)
    ]
    assert "Choose tradition" in labels
    choose = wf.choose_tradition(saga, witch)
    (choice,) = choose.choices()
    choose.apply(choice.value)
    assert witch.traditions == ["trad_folk_witches"]
    assert "vf_folk_witch" in {vf.vf_id for vf in witch.virtues_flaws}


def test_a_saga_offering_no_tradition_offers_nothing():
    saga = _saga()
    companion = Character(id="c", name="A", type="companion")
    labels = [
        a.label
        for a in worksheet.panel_for(companion, "concept").actions(saga, companion)
    ]
    assert "Choose tradition" not in labels
    assert "training" not in [s.key for s in rules.steps_for(companion)]


def _ex_misc(*vf_ids: str) -> Character:
    magus = _member("trad_tempestaria", "vf_the_gift", *vf_ids, kind="magus")
    magus.hermetic.house = "house_ex_miscellanea"
    return magus


def test_only_magi_are_offered_the_hermetic_house_traditions():
    saga = _saga(
        "trad_beast_masters",
        "trad_criamon_mysteries",
        "trad_bjornaer_mysteries",
        "trad_merinita_mysteries",
        "trad_verditius_mysteries",
        "trad_folk_witches",
    )
    companion = Character(id="c", name="Agnes", type="companion")
    assert [t.id for t in traditions.joinable(saga, companion)] == ["trad_folk_witches"]
    assert [t.id for t in traditions.joinable(saga, _ex_misc())] == [
        "trad_beast_masters"
    ]


def test_a_companion_is_offered_the_fectores_and_a_magus_the_hermetic_fectores():
    # Against the Dark p. 44.
    saga = _saga("trad_fectores", "trad_hermetic_fectores")
    companion = Character(id="c", name="Bendis", type="companion")
    assert [t.id for t in traditions.joinable(saga, companion)] == ["trad_fectores"]
    assert [t.id for t in traditions.joinable(saga, _ex_misc())] == [
        "trad_hermetic_fectores"
    ]


def test_a_fector_joins_with_the_gift_the_fector_virtue_and_second_sight():
    # Against the Dark p. 44, "Fector Characters".
    saga = _saga("trad_fectores")
    fector = Character(id="c", name="Bendis", type="companion")
    fector.virtues_flaws = [VirtueFlawInstance("vf_the_gift")]
    wf.choose_tradition(saga, fector).apply("trad_fectores")
    assert {vf.vf_id for vf in fector.virtues_flaws} >= {
        "vf_the_gift",
        "vf_fector",
        "vf_second_sight",
    }


def test_a_hermetic_fector_joins_with_a_focus_and_weak_spontaneous_magic():
    # Against the Dark p. 44, "Hermetic Fectores".
    saga = _saga("trad_hermetic_fectores")
    magus = Character(id="m", name="Murat", type="magus")
    magus.hermetic.house = "house_ex_miscellanea"
    wf.choose_tradition(saga, magus).apply("trad_hermetic_fectores")
    held = {vf.vf_id for vf in magus.virtues_flaws}
    assert {"vf_minor_magical_focus", "vf_weak_spontaneous_magic"} <= held
    assert not held & {"vf_fector", "vf_second_sight"}
    assert (
        cv.house_slot_indices(magus, books=sourcebooks.RuleBooks.ALL)["major_virtue"]
        is None
    )


def test_a_practice_art_fills_a_hermetic_fectors_major_non_hermetic_slot():
    # Against the Dark pp. 133-134.
    magus = _member(
        "trad_hermetic_fectores",
        "vf_minor_magical_focus",
        "vf_weak_spontaneous_magic",
        "vf_slay_art",
        kind="magus",
    )
    magus.hermetic.house = "house_ex_miscellanea"
    assert (
        cv.house_slot_indices(magus, books=sourcebooks.RuleBooks.ALL)["major_virtue"]
        == 2
    )
    assert "Slay" in access.granted_supernatural(magus)


def test_a_magus_saved_in_the_fectores_opens_in_the_hermetic_fectores():
    magus = _member("trad_fectores", "vf_the_gift", kind="magus")
    companion = _member("trad_fectores", "vf_the_gift")
    companion.id = "c2"
    storage.save_saga(Saga(id="old", name="Old", characters=[magus, companion]))
    loaded = {c.id: c.traditions for c in storage.load_saga("old").characters}
    assert loaded == {"c": ["trad_hermetic_fectores"], "c2": ["trad_fectores"]}


def test_a_foe_art_virtue_gives_the_foe_art_it_names():
    # Against the Dark p. 133.
    hunter = _member("trad_hunters", "vf_slay_art")
    hunter.virtues_flaws.append(VirtueFlawInstance("vf_foe_art", {"foe": "vampire"}))
    assert "Foe: Vampire" in access.granted_supernatural(hunter)
    assert access.may_learn(hunter, "Foe: Vampire")
    assert not access.may_learn(hunter, "Foe: Ghost")


def test_the_first_practice_art_brings_one_foe_art_free():
    # Against the Dark p. 132.
    hunter = _member("trad_hunters", "vf_slay_art")
    foe = {"foe": "vampire"}
    hunter.virtues_flaws += [
        VirtueFlawInstance("vf_foe_art", foe),
        VirtueFlawInstance("vf_foe_art", {"foe": "ghost"}),
    ]
    benefit = cv.free_benefit(hunter, books=sourcebooks.RuleBooks.ALL)
    assert 1 in benefit.free_indices and 2 not in benefit.free_indices
    assert cv.virtue_allowance(hunter, 3, books=sourcebooks.RuleBooks.ALL) == (4, 4)
    alone = _member("trad_hunters")
    alone.virtues_flaws.append(VirtueFlawInstance("vf_foe_art", foe))
    assert not cv.free_benefit(alone, books=sourcebooks.RuleBooks.ALL).free_indices


def test_a_hermetic_fectors_foe_art_is_free_beside_the_house_package():
    # Against the Dark pp. 44, 132.
    magus = _member(
        "trad_hermetic_fectores",
        "vf_minor_magical_focus",
        "vf_weak_spontaneous_magic",
        "vf_ban_art",
        kind="magus",
    )
    magus.hermetic.house = "house_ex_miscellanea"
    magus.virtues_flaws.append(VirtueFlawInstance("vf_foe_art", {"foe": "vampire"}))
    assert cv.free_benefit(
        magus, books=sourcebooks.RuleBooks.ALL
    ).free_indices == frozenset({0, 1, 2, 3})


def test_joining_house_criamon_adds_only_the_enigma():
    magus = Character(id="c", name="A", type="magus")
    form = menu_steps.character_traditions(_saga("trad_criamon_mysteries"), magus)
    (field,) = form.fields()
    assert field.key == "tradition-trad_criamon_mysteries"
    form.apply({field.key: True})
    assert magus.traditions == ["trad_criamon_mysteries"]
    assert [vf.vf_id for vf in magus.virtues_flaws] == ["vf_the_enigma"]


def test_a_magus_of_ex_miscellanea_chooses_his_houses_tradition():
    saga = _saga("trad_tempestaria", "trad_sol_invictus", "trad_folk_witches")
    magus = Character(id="m", name="Ulla", type="magus")
    magus.hermetic.house = "house_ex_miscellanea"
    labels = [
        a.label for a in worksheet.panel_for(magus, "concept").actions(saga, magus)
    ]
    assert "Choose tradition" in labels
    choose = wf.choose_tradition(saga, magus)
    assert [c.value for c in choose.choices()] == [
        "trad_sol_invictus",
        "trad_tempestaria",
    ]
    choose.apply("trad_tempestaria")
    assert magus.traditions == ["trad_tempestaria"]
    held = {vf.vf_id for vf in magus.virtues_flaws}
    assert {
        "vf_whistle_up_the_wind",
        "vf_affinity_with_art",
        "vf_necessary_condition",
    } <= held
    # A magus of another House may join only a Hermetic society.
    other = Character(id="o", name="Odo", type="magus")
    other.hermetic.house = "house_bonisagus"
    assert [t.id for t in wf.traditions.joinable(saga, other)] == ["trad_sol_invictus"]


def test_the_ex_miscellanea_package_is_the_traditions_virtues():
    magus = _ex_misc()
    assert cv.house_benefit(magus, books=sourcebooks.RuleBooks.ALL).missing == (
        "Affinity with Art (a free Minor Hermetic Virtue, from the Tempestaria)",
        "Whistle Up The Wind (a free Major non-Hermetic Virtue, from the Tempestaria)",
        "Necessary Condition (the compulsory Major Hermetic Flaw, from the Tempestaria)",
    )
    # Another Major Supernatural Virtue isn't the tradition's free one.
    magus.virtues_flaws.append(VirtueFlawInstance("vf_entrancement"))
    assert cv.house_benefit(magus, books=sourcebooks.RuleBooks.ALL).virtue_points == 0
    wf.add_tradition_virtues(magus).apply()
    benefit = cv.house_benefit(magus, books=sourcebooks.RuleBooks.ALL)
    assert (benefit.virtue_points, benefit.flaw_points, benefit.missing) == (4, 3, ())
