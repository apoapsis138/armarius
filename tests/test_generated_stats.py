"""Stats generated for the magi a book describes but prints no stat
block for: each comes from a profile by the creation rules, balanced,
within the caps, the same on every build, and says it was generated."""

from __future__ import annotations

import pytest

from ars_magica_manager import book_packs, catalog, sourcebooks
from ars_magica_manager.book_packs import generated
from ars_magica_manager.book_packs.rhine.stats_sketched import PROFILES
from ars_magica_manager.models import Character, Saga
from ars_magica_manager.rules import (
    creation_access,
    creation_base,
    creation_characteristics,
    creation_finish,
    creation_magus,
    creation_virtues,
    creation_xp,
)
from ars_magica_manager.rules.xp import score_from_xp

RHINE = book_packs.PACKS["rhine"]
GENERATED = "Guardians of the Forests: The Rhine Tribunal prints no stat block"
GENERATED_ANY = "prints no stat block"


@pytest.fixture(scope="module")
def saga():
    return RHINE.build()


@pytest.fixture(scope="module")
def unaged():
    """The Rhine before pre-play aging, which may lower Characteristics."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(generated, "age_before_play", lambda saga, character: None)
        patch.setattr(generated, "check_built", lambda key, b: None)
        return RHINE.build()


def _generated(saga) -> list[Character]:
    return [c for c in saga.characters if c.id in PROFILES]


def test_every_magus_of_the_rhine_is_statted(saga):
    magi = [c for c in saga.characters if c.type == "magus"]
    assert all(c.detail == "Full" for c in magi)
    assert len(_generated(saga)) == len(PROFILES) == 60
    for magus in _generated(saga):
        assert magus.description.biography.startswith(GENERATED)


def test_a_generated_magus_balances_their_virtues_and_flaws(saga):
    for magus in _generated(saga):
        found = creation_virtues.tally(magus)
        allowed, _ = creation_virtues.virtue_allowance(
            magus, found.flaw_points, books=sourcebooks.RuleBooks.ALL
        )
        assert found.virtue_points == allowed, magus.name
        assert found.flaw_points <= creation_virtues.MAX_FLAW_POINTS, magus.name
        assert not found.repeated, magus.name


def test_a_generated_magus_spends_seven_points_on_characteristics(unaged):
    for magus in _generated(unaged):
        bought = {
            name: getattr(magus.characteristics, name)
            for name in generated.CHARACTERISTICS
        }
        for vf in magus.virtues_flaws:
            if vf.vf_id == creation_characteristics.GREAT:
                bought[vf.params["characteristic"]] -= 1
        assert sum(creation_characteristics.cost(v) for v in bought.values()) == 7


def test_scores_stay_within_the_caps_and_spells_within_the_lab_total(saga):
    spells = catalog.load_spell_catalog_by_id()
    for magus in _generated(saga):
        arts = {a: score_from_xp(s.xp, 1) for a, s in magus.arts.items()}
        assert all(v <= generated.ART_CAP for v in arts.values())
        theory = next(
            (
                score_from_xp(a.xp, 5)
                for a in magus.abilities
                if a.name == "Magic Theory"
            ),
            0,
        )
        for known in magus.spells_known:
            spell = spells[known.spell_id]
            lowest = min(
                arts[a.lower()] for a in (spell.technique, *spell.requisites)
            ) + min(arts[a.lower()] for a in (spell.form, *spell.requisites))
            total = lowest + magus.characteristics.intelligence + theory + 3
            assert (spell.level or 0) <= total, (magus.name, spell.name)


def test_a_generated_magus_has_the_confidence_creation_gives(saga):
    for magus in _generated(saga):
        b = magus.background
        assert (b.confidence_score, b.confidence_points) == (
            creation_finish.expected_confidence(magus)
        ), magus.name


def test_no_generated_ability_passes_its_creation_cap():
    # DE p. 48: the age cap, two more with an Affinity.
    for pack in book_packs.PACKS.values():
        built = pack.build()
        for magus in built.characters:
            if GENERATED_ANY not in magus.description.biography:
                continue
            age = built.current_year - (magus.background.year_born or 0)
            for ability in magus.abilities:
                cap = creation_access.ability_cap_for(magus, age, ability.name)
                assert cap is None or ability.level <= cap, (magus.id, ability.name)


def test_an_ex_miscellanea_magus_takes_a_compulsory_major_hermetic_flaw():
    # DE p. 92: a compulsory Major Hermetic Flaw, outside the balance.
    magus = Character(id="m", name="M", type="magus", summary="")
    magus.hermetic.house = "house_ex_miscellanea"
    block, _ = generated.stat_block(magus, generated.Profile(), 1220)
    flaws = [e for e in block["virtues_flaws"] if e in generated.EX_MISC_FLAWS]
    assert len(flaws) == 1
    again, _ = generated.stat_block(magus, generated.Profile(), 1220)
    assert again["virtues_flaws"] == block["virtues_flaws"]


def _step_xp(block, step: str) -> int:
    return sum(x.xp for x in block["creation_xp"] if x.step == step)


def test_a_generated_magus_records_each_creation_steps_xp():
    # DE pp. 48-51: 75 + 45 in childhood, 15 a year of later life, 240 xp
    # and 120 spell levels in apprenticeship, 30 points a year past it.
    magus = Character(id="m", name="M", type="magus", summary="")
    block, age = generated.stat_block(magus, generated.Profile(age=60), 1220)
    native = [x for x in block["creation_xp"] if x.note == creation_xp.NATIVE]
    assert [(x.target, x.xp) for x in native] == [("Living Language: High German", 75)]
    assert _step_xp(block, "childhood") == 120
    assert _step_xp(block, "later_life") <= (10 - 5) * 15
    assert _step_xp(block, "apprenticeship") <= 240
    assert _step_xp(block, "apprenticeship_spells") <= 120
    past = age - 10 - 15
    assert (
        0
        < _step_xp(block, "gauntlet") + _step_xp(block, "gauntlet_spells")
        <= (past * 30)
    )


def test_a_generated_redcap_records_300_xp_then_15_a_year():
    # DE p. 105: 300 xp for the fifteen years' training, later years at 15.
    redcap = Character(id="r", name="R", type="magus", summary="")
    redcap.hermetic.house = "house_mercere"
    block, age = generated.stat_block(
        redcap,
        generated.Profile(
            gifted=False,
            age=40,
            virtues=["Redcap", "Greedy (Minor)", "Dutybound", "Close Family Ties"],
        ),
        1220,
    )
    later = age - 5
    assert _step_xp(block, "later_life") <= 300 + (later - 15) * 15
    assert not [x for x in block["creation_xp"] if x.step.startswith("appren")]
    assert not [x for x in block["creation_xp"] if x.step.startswith("gauntlet")]


def test_an_aging_magus_rolled_their_aging_under_a_longevity_ritual(saga):
    # DE pp. 261, 391-392: a ritual from their own Creo Corpus Lab Total,
    # then honest rolls from 35, and no one starts at Decrepitude 5.
    old = [
        c
        for c in _generated(saga)
        if (creation_magus.age(saga, c) or 0) > creation_magus.aging_age(c)
    ]
    assert old
    for magus in old:
        assert magus.aging.longevity_modifier > 0, magus.id
        assert creation_magus.aging_due(saga, magus) == 0, magus.id
        assert magus.aging.decrepitude < generated.DYING, magus.id


def test_an_aging_redcap_has_the_houses_free_ritual(saga):
    # DE p. 105: from a magus of Lab Total 50, for a mundane subject.
    redcaps = [
        c
        for c in _generated(saga)
        if c.type == "companion"
        and (creation_magus.age(saga, c) or 0) > creation_magus.aging_age(c)
    ]
    assert redcaps
    for redcap in redcaps:
        assert redcap.aging.longevity_modifier == 5, redcap.id


def test_a_magus_who_reaches_decrepitude_5_ages_again_on_the_next_seed(
    monkeypatch: pytest.MonkeyPatch,
):
    seeds: list[float] = []

    def aging(_saga, character, rng):
        seeds.append(rng.random())
        character.aging.decrepitude = 5 if len(seeds) == 1 else 2
        return []

    monkeypatch.setattr(generated, "_roll_aging", aging)
    magus = Character(id="m", name="M", type="magus")
    generated.age_before_play(Saga(id="s", name="s"), magus)
    assert len(seeds) == 2 and seeds[0] != seeds[1]
    assert magus.aging.decrepitude == 2


def test_an_elder_their_own_ritual_cant_carry_has_a_specialists(
    monkeypatch: pytest.MonkeyPatch,
):
    def aging(_saga, character, _rng):
        weak = character.aging.longevity_modifier < 12
        character.aging.decrepitude = 5 if weak else 3

    monkeypatch.setattr(generated, "_roll_aging", aging)
    magus = Character(id="m", name="Elder", type="magus")
    magus.aging.longevity_modifier = 7
    generated.age_before_play(Saga(id="s", name="s"), magus)
    assert magus.aging.longevity_modifier == 12
    assert magus.aging.decrepitude == 3


def test_a_magus_who_dies_on_every_seed_fails_the_build(
    monkeypatch: pytest.MonkeyPatch,
):
    def aging(_saga, character, _rng):
        character.aging.decrepitude = 5
        return []

    monkeypatch.setattr(generated, "_roll_aging", aging)
    magus = Character(id="m", name="Old Mother", type="magus")
    with pytest.raises(ValueError, match="Old Mother"):
        generated.age_before_play(Saga(id="s", name="s"), magus)


def test_a_merinita_untouched_by_the_fay_has_their_parens_warping_point():
    # DE p. 236 (creation_finish.MERINITA_SOURCE).
    built = book_packs.PACKS["alps"].build()
    charlotte = next(c for c in built.characters if c.id == "charlotte")
    assert not creation_finish.touched_by_the_fay(charlotte)
    assert charlotte.aging.warping_points == 1


def test_the_pack_generates_the_same_stats_every_build(saga):
    again = {c.id: c for c in RHINE.build().characters}
    for magus in _generated(saga):
        twin = again[magus.id]
        assert twin.arts == magus.arts
        assert twin.abilities == magus.abilities
        assert twin.spells_known == magus.spells_known


def test_an_age_the_book_leaves_out_is_assumed_and_said(saga):
    by_id = {c.id: c for c in saga.characters}
    caprea = by_id["caprea"]
    assert caprea.background.year_born == saga.current_year - 50
    assert "no age: 50 is assumed from the magus's rank" in (
        caprea.description.biography
    )
    assert "assumed" not in by_id["murion"].description.biography


def test_an_age_with_nothing_to_go_on_says_it_is_the_default():
    provence = book_packs.PACKS["provence"].build()
    jorin = next(c for c in provence.characters if c.name == "Jorin")
    assert jorin.background.year_born == provence.current_year - generated.DEFAULT_AGE
    assert "the default for a magus of unknown age" in jorin.description.biography
    assert "from the magus's rank" not in jorin.description.biography


def test_a_mystery_house_or_cult_magus_leaves_their_initiations_to_the_storyguide(
    saga,
):
    mysteries = "\n\nMysteries: the pack gives this magus no initiations."
    for magus in _generated(saga):
        mystery_house = magus.hermetic.house in generated.MYSTERY_HOUSES
        assert (mysteries in magus.description.biography) == mystery_house, magus.id
    assert any(m.hermetic.house == "house_bjornaer" for m in _generated(saga)), (
        "the Rhine has a generated Bjornaer to check"
    )
    cultist = next(
        c
        for c in book_packs.PACKS["transylvania"].build().characters
        if c.id == "oeagrus"
    )
    assert cultist.hermetic.house not in generated.MYSTERY_HOUSES
    assert cultist.description.biography.endswith(
        "Which Mysteries they hold, if any, is the storyguide's to decide."
    )


def test_an_ungifted_redcap_has_abilities_but_no_arts(saga):
    horst = next(c for c in saga.characters if c.id == "horst")
    names = {v.vf_id for v in horst.virtues_flaws}
    assert "vf_redcap" in names and "vf_the_gift" not in names
    assert not horst.arts and not horst.spells_known
    assert any(a.name == "Magic Theory" for a in horst.abilities)


def test_an_unsworn_wizard_is_a_gifted_companion_with_arts():
    arash = next(
        c for c in book_packs.PACKS["levant"].build().characters if c.name == "Arash"
    )
    assert arash.type == "companion"
    assert arash.arts and not arash.hermetic.held_sigils


def test_a_profile_whose_virtues_outweigh_its_flaws_fails_the_build():
    magus = Character(
        id="x", name="X", type="magus", summary="Master of House Bonisagus"
    )
    magus.hermetic.house = "house_bonisagus"
    with pytest.raises(ValueError, match="outweigh"):
        generated.stat_block(magus, generated.Profile(virtues=["Wealthy"]), 1220)
    block, age = generated.stat_block(
        magus, generated.Profile(virtues=["Wealthy", "Enemies"]), 1220
    )
    assert age == 50 and "Wealthy" in block["virtues_flaws"]


def test_a_profile_with_a_second_social_status_fails_the_build():
    magus = Character(
        id="x", name="X", type="magus", summary="Master of House Bonisagus"
    )
    magus.hermetic.house = "house_bonisagus"
    profile = generated.Profile(virtues=["Outlaw Leader", "Enemies"])
    with pytest.raises(ValueError, match="one Social Status"):
        generated.stat_block(magus, profile, 1220)


def test_a_pack_whose_generated_magus_breaks_a_creation_rule_fails_to_build(
    monkeypatch: pytest.MonkeyPatch,
):
    broken = creation_base.Check("gauntlet", "A rule", "warn", "broken", "DE p. 1")
    monkeypatch.setattr(creation_base, "checks", lambda saga, record: [broken])
    with pytest.raises(
        ValueError, match=r"rhine/\S+ \(Murion\): gauntlet · A rule: broken"
    ):
        RHINE.build()


def test_a_magus_whose_refused_spells_were_dropped_says_so(
    saga, monkeypatch: pytest.MonkeyPatch
):
    assert not all(
        generated.SPELLS_NOTE in m.description.biography
        for m in _generated(saga)
        if m.type == "magus"
    )
    monkeypatch.setattr(
        creation_magus, "spell_assessment", lambda *_: ("warn", "refused")
    )
    monkeypatch.setattr(generated, "check_built", lambda key, b: None)
    magi = [m for m in _generated(RHINE.build()) if m.type == "magus"]
    assert magi
    for magus in magi:
        assert not magus.spells_known, magus.name
        assert magus.description.biography.endswith(generated.SPELLS_NOTE)


def _abilities(block) -> dict[str, tuple[int, str]]:
    return {name: (score, spec) for name, score, spec in block["abilities"]}


def test_a_theban_magus_learns_the_art_in_greek_and_knows_their_tribunal():
    magus = Character(id="y", name="Y", type="magus")
    magus.hermetic.house = "house_mercere"
    block, _ = generated.stat_block(
        magus, generated.Profile(native="Greek"), 1220, "TSE"
    )
    found = _abilities(block)
    score, specialty = found["Dead Language: Classical Greek"]
    assert score >= 4 and specialty == "Hermetic usage"
    assert "Dead Language: Latin" not in found
    assert "Area Lore: Rhine Tribunal" not in found
    lore = found.get("Organization Lore: Order of Hermes")
    assert lore is None or lore[1] == "the Theban Tribunal"
    # An incomer trained in the West keeps Latin.
    block, _ = generated.stat_block(
        magus, generated.Profile(hermetic="Latin"), 1220, "TSE"
    )
    assert "Dead Language: Latin" in _abilities(block)


def test_a_levant_magus_may_learn_the_art_in_a_living_language():
    magus = Character(id="z", name="Z", type="magus")
    magus.hermetic.house = "house_jerbiton"
    arabic = "Living Language: Arabic"
    block, _ = generated.stat_block(
        magus, generated.Profile(native="Arabic", hermetic=arabic), 1220, "B&S"
    )
    found = _abilities(block)
    assert found[arabic][0] >= 5
    assert not any(name.startswith("Dead Language") for name in found)
    lore = found.get("Organization Lore: Order of Hermes")
    assert lore is None or lore[1] == "the Levant Tribunal"
    # The rest of the Tribunal's magi learnt it in Latin.
    block, _ = generated.stat_block(
        magus, generated.Profile(native="French"), 1220, "B&S"
    )
    found = _abilities(block)
    assert found["Dead Language: Latin"][1] == "Hermetic usage"
    assert arabic not in found


def test_the_import_form_offers_the_book_s_sketches_instead():
    from ars_magica_manager import packs, transfer
    from ars_magica_manager.models import Saga

    data = book_packs.data(RHINE)
    fields = {f.key: f for f in packs.import_fields(data)}
    tick = fields[packs.GENERATED]
    assert tick.value is True and tick.label.startswith("Generated stats for magi (")
    assert packs.INFERRED in tick.hint
    assert tick.show_if is not None and not tick.show_if({"people": False})
    ticked = {key: True for key in fields}
    sketched = packs.narrow(data, {**ticked, packs.GENERATED: False})
    target = Saga(id="dst", name="Target")
    transfer.apply(target, transfer.plan_import(target, sketched))
    by_name = {c.name: c for c in target.characters}
    murion = by_name["Murion"]
    assert murion.detail == "Sketch" and not murion.arts and not murion.virtues_flaws
    assert not murion.description.biography
    assert by_name["Philippus Niger"].detail == "Full"
    assert data["saga"]["characters"], "the pack itself is untouched"
    full = Saga(id="full", name="Full")
    transfer.apply(full, transfer.plan_import(full, packs.narrow(data, ticked)))
    murion = next(c for c in full.characters if c.name == "Murion")
    assert murion.detail == "Full" and packs.INFERRED in murion.description.biography
