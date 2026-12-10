"""The small edges of the rule modules, each driven through the rule
itself: a refusal, an empty case, a label a page shows."""

import random

from ars_magica_manager import catalog
from ars_magica_manager.models import (
    Alchemy,
    AnimalForm,
    Character,
    Covenant,
    Description,
    Digestion,
    Investment,
    Laboratory,
    Marriage,
    Saga,
    SeasonPlan,
    Ship,
    Siege,
    TraditionEffect,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import (
    activities,
    animal_aging,
    animal_grogs,
    apprentice_seasons,
    aura_kinds,
    baraka,
    complexion,
    creation,
    creation_packages,
    creation_xp,
    criamon,
    devotion,
    dice,
    divine_state,
    gods_aid,
    great_library,
    grog_discipline,
    hedge_effects,
    hermetic_law,
    holy_influence,
    house_magic,
    hybrid_magic,
    lab_seasons,
    merchants,
    mysticism,
    pilgrimage,
    scholarship,
    schools,
    ship_building,
    ships,
    siege,
    tmre_alchemy,
    tmre_divination,
)
from ars_magica_manager.rules import marriage as marriage_rules
from ars_magica_manager.seasons import character_effects, covenant, pairs, plans
from ars_magica_manager.seasons.lab_queue import lab_queue_info
from ars_magica_manager.seasons.projection import projection


def _lab_saga() -> Saga:
    covenant_ = Covenant(id="cov", saga_id="s", name="Keep")
    magus = Character(id="m", name="Tiberius", type="magus", covenant_id="cov")
    teacher = Character(id="t", name="Livia", type="magus", covenant_id="cov")
    magus.assigned_lab_id = "lab"
    lab = Laboratory(id="lab", covenant_id="cov", name="Tower", owner_id="m")
    return Saga(
        id="s",
        name="S",
        covenants=[covenant_],
        characters=[magus, teacher],
        laboratories=[lab],
    )


def _lab_work(saga: Saga, activity: str, teacher_id: str = "") -> list[str]:
    plan = SeasonPlan(
        "m", 1220, "Spring", activity, lab_id="lab", teacher_id=teacher_id
    )
    return lab_seasons.work(saga, saga.character("m"), plan)[0]


def _magus() -> Character:
    return Character(id="m", name="Tiberius", type="magus")


def test_spells_are_taught_by_another_magus():
    """DE p. 251: a teacher who knows the spells spends the season on it."""
    saga = _lab_saga()
    assert _lab_work(saga, lab_seasons.TAUGHT_SPELLS) == [
        "Choose the magus who teaches the spells."
    ]
    assert _lab_work(saga, lab_seasons.TAUGHT_SPELLS, teacher_id="m") == [
        "Choose the magus who teaches the spells."
    ]


def test_a_teacher_teaching_needs_spells_to_teach():
    saga = _lab_saga()
    saga.season_plans.append(SeasonPlan("t", 1220, "Spring", "teach"))
    assert _lab_work(saga, lab_seasons.TAUGHT_SPELLS, teacher_id="t") == [
        "Choose the spells to be taught."
    ]


def test_no_vis_is_extracted_without_an_aura():
    """DE p. 250: vis is extracted only in a Magic aura."""
    found = _lab_work(_lab_saga(), lab_seasons.EXTRACT)
    assert found == [
        "Vis is extracted only where there is a Magic aura; Tower's is 0 (DE p. 250)."
    ]


def test_a_healing_aura_past_five_warps_those_without_a_magic_power():
    assert aura_kinds.alignment_effects("Healing", 6) == (
        "Healing: +3 to Recovery Totals; those living here without a Magic "
        "power slowly warp"
    )
    assert "warp" not in aura_kinds.alignment_effects("Healing", 5)


def test_the_hajj_gives_a_pilgrim_without_piety_pious_plus_three():
    pilgrim = Character(id="p", name="Yusuf", type="companion")
    assert baraka.make_hajj(pilgrim) == [
        "They gain Pious +3.",
        "They gain 3 Faith Points.",
    ]
    assert [(t.name, t.score) for t in pilgrim.personality_traits] == [("Pious", 3)]


def test_a_complexion_names_its_touch_of_another():
    line = complexion.text(
        Description(complexion="sanguine", complexion_minor="choleric")
    )
    assert line.startswith("Sanguine, a touch choleric (hot and moist, blood)")


def test_a_childhood_reads_as_its_abilities():
    assert creation_xp.childhood_label(creation_xp.CHILDHOODS[0]) == (
        "Athletic: Athletics 15, Brawl 15, Swim 15"
    )


def test_no_path_has_no_next_station():
    assert criamon.next_station(_magus(), None) is None


def test_five_blows_of_flogging_deal_two_light_wounds():
    assert grog_discipline.wounds_dealt(grog_discipline.FLOGGING, blows=5) == [
        "light",
        "light",
    ]


def test_a_cover_role_without_status_costs_only_its_keeping_up():
    assert house_magic.cover_burden(None) == "nothing beyond keeping it up"
    assert house_magic.effect_problems(_magus(), None) == []


def test_no_goetic_art_stands_in_for_an_ordinary_ability():
    assert hybrid_magic.goetic_substitute(_magus(), "Latin") is None


def test_labor_points_and_bands():
    assert merchants.seasons_text(0) == "no Labor Points"
    worker = Character(id="c", name="Hans", type="companion")
    worker.virtues_flaws.append(VirtueFlawInstance("vf_not_a_status", {}))
    assert merchants.default_band(worker) == ""
    worker.investments.append(Investment(merchants.SPECULATION, name="Wool", lp=4))
    assert merchants.investment_lines(worker, 1220)[0].startswith(
        "Speculation (Wool): 4 Labor Points, +"
    )


def test_travel_elements_of_a_pilgrimage_are_named():
    assert pilgrimage.element_label(pilgrimage.CHRISTIAN_ABROAD) == (
        "Travel in a Christian land outside their homeland and native land"
    )
    assert pilgrimage.element_label(pilgrimage.HEATHEN_LANDS) == (
        "Travel in non-Christian or heretic-controlled lands"
    )


def test_a_school_teaches_its_minor_subjects_to_half_its_limit():
    assert scholarship.limit_lines("urban_parish") == [
        "Artes Liberales, Latin to 3",
        "Theology to 2",
    ]


def test_artes_liberales_is_a_subject_of_the_schools():
    assert schools.subjects_of("Artes Liberales") == {"artes liberales"}


def test_no_shipwright_builds_no_ship():
    assert ship_building.seasons_to_build(0) == 0


def test_a_sunk_ship_is_badly_off():
    assert ships.condition(Ship(fate="sunk")) == "badly"


def test_a_siege_counts_its_whole_years():
    assert siege.years_run(Siege("Siege", days=siege.DAYS_PER_YEAR * 2 + 1)) == 2


def test_a_tractatus_found_is_suggested_at_quality_twelve_at_most():
    assert great_library.suggested_quality_cap(great_library.TRACTATUS, 5) == 12


def test_a_magus_without_the_great_elixir_is_not_transformed():
    assert not tmre_alchemy.transformed(_magus())


def test_a_trace_case_needs_a_real_spell_level_and_time():
    saga = Saga(id="s", name="S")
    assert hermetic_law.case_problem(saga, "", {"trace_level": 0}) == (
        "A spell's level is 1 or more."
    )
    assert hermetic_law.case_problem(saga, "", {"trace_months": -1}) == (
        "Months since the spell ended can't be fewer than none."
    )
    assert hermetic_law.case_problem(saga, "", {"trace_level": 5}) is None


def test_a_revelation_needs_a_name():
    mystic = Character(id="c", name="Brother Anselm", type="companion")
    divine_state.set_path(mystic, mysticism.CONTEMPLATIVE)
    assert mysticism.begin_problem(mystic, " ") == "Choose the Revelation."


def test_the_seasons_panel_asks_for_someone_first():
    assert covenant.season_info_text(_lab_saga(), None, "Click Plan.") == (
        "[dim]Select someone to see their seasons.[/]"
    )


def test_the_planning_panel_reads_each_queued_season():
    saga = _lab_saga()
    lab = saga.laboratories[0]
    assert lab_queue_info(saga, lab, None, plan_hint="Click Plan") == (
        "[dim]Select an activity to see its plan and Lab Total. Click Plan to "
        "plan a free season.[/]"
    )
    assert lab_queue_info(saga, lab, 99, plan_hint="Click Plan") == ""
    assert "Nothing planned. Click Plan to plan lab work." in lab_queue_info(
        saga, lab, 0, plan_hint="Click Plan"
    )
    saga.season_plans.append(
        SeasonPlan(
            "m",
            saga.current_year,
            saga.current_season,
            lab_seasons.EXTRACT,
            lab_id="lab",
        )
    )
    shown = lab_queue_info(saga, lab, 0, plan_hint="Click Plan")
    assert "Vis is extracted only where there is a Magic aura" in shown
    saga.covenants[0].aura = 3
    worked = lab_queue_info(saga, lab, 0, plan_hint="Click Plan").splitlines()
    assert worked[2:5] == ["Lab Total 3: 1 pawn(s) of Vim vis", "  Creo +0", "  Vim +0"]


def _vf(character: Character, *vf_ids: str) -> Character:
    character.virtues_flaws += [VirtueFlawInstance(vf_id, {}) for vf_id in vf_ids]
    return character


def test_a_digestion_runs_one_at_a_time():
    magus = _vf(_magus(), tmre_alchemy.PHILOSOPHIC_MINOR, tmre_alchemy.HERMETIC_ALCHEMY)
    assert tmre_alchemy.digest_problem(magus) == ""
    magus.alchemy = Alchemy(digestion=Digestion())
    assert tmre_alchemy.digest_problem(magus) == (
        "Tiberius already has a digestion running: one at a time."
    )


def test_no_lab_total_yields_no_pawns():
    assert tmre_alchemy.pawns_from(0, Digestion(), _magus()) == 0


def test_the_great_elixir_with_its_two_virtues_has_no_problem():
    magus = _vf(
        _magus(),
        tmre_alchemy.GREAT_ELIXIR,
        tmre_alchemy.UNAGING,
        tmre_alchemy.LESSER_ELIXIR,
    )
    assert tmre_alchemy.great_elixir_problem(magus) == ""


def test_a_failed_horoscope_is_known_to_be_faulty():
    rolled = dice.Roll(modifiers=2, die=dice.DieResult(4, (4,)), ease_factor=9)
    assert tmre_divination.horoscope_outcome(rolled, "horoscope") == (
        "+2 + 4 = 6 against 9: the horoscope is faulty, and they know it."
    )


def test_an_animal_grog_reads_its_aging_schedule():
    horse = Character(id="h", name="Bayard", type="grog")
    assert animal_aging.schedule_text(horse) == ""
    horse.animal = AnimalForm(kind="hoofed", species="Horse", language="Horse")
    assert animal_aging.schedule_text(horse).startswith("aging from ")


def test_the_great_library_names_why_a_magus_searches_better():
    saga = Saga(id="s", name="S")
    magus = _magus()
    assert great_library.bonus_reason(saga, magus) == ""
    magus.hermetic.house = great_library.BONISAGUS
    assert great_library.bonus_reason(saga, magus) == "a Bonisagus"


def test_the_great_library_odds_for_an_ability_summa_and_a_tractatus():
    saga = Saga(id="s", name="S")
    ability = great_library.odds(
        saga, _magus(), great_library.Search(great_library.ABILITY_SUMMA, level=4)
    )
    assert ability[0].startswith("A simple die alone against the level 4")
    tractatus = great_library.odds(
        saga, _magus(), great_library.Search(great_library.TRACTATUS)
    )
    assert tractatus[0].startswith("No roll to find one.")


def test_small_lists_and_counts_the_forms_offer():
    assert "hoofed" in [key for _, key in animal_grogs.kind_options()]
    assert creation_packages.next_time(_magus(), "Soldier") == 1
    assert len(gods_aid.chances(0)) == len(holy_influence.INFLUENCE_TABLE)
    assert baraka.chance(6) == devotion.chance(6)


def test_an_apprentice_season_needs_its_apprentice():
    saga = _lab_saga()
    plan = SeasonPlan("m", 1220, "Spring", "train apprentice", subject_id="m")
    assert apprentice_seasons.work(saga, saga.character("m"), plan) == (
        ["Choose the apprentice or student."],
        None,
    )


def test_a_story_award_reads_its_seasons_and_page():
    award = merchants.STORY_AWARDS[0]
    assert merchants.story_label(award) == (
        "Guide: A subplot of a bigger story the magi deal with (½ season, p. 39)"
    )


def test_a_season_that_cant_be_done_says_so():
    worked = activities.Outcome("m", None, "study", problems=["No book."])
    assert plans.result_text(_lab_saga(), _magus(), worked) == "can't be done"


def test_the_planning_panel_needs_a_laboratory_owner():
    saga = _lab_saga()
    lab = saga.laboratories[0]
    lab.owner_id = ""
    assert lab_queue_info(saga, lab, 0, plan_hint="Click Plan").endswith(
        "Give the laboratory an owner to plan its seasons.[/]"
    )


def test_a_season_ahead_must_be_chosen():
    saga = _lab_saga()
    assert plans.ahead_info(saga, saga.character("m"), None, "Click Plan") == (
        "[dim]Choose a season to see its plan. Click Plan to plan it.[/]"
    )
    free = plans.ahead_info(saga, saga.character("m"), 0, "Click Plan")
    assert "Click Plan to plan it." in free
    assert "Worked out from" not in free


def test_a_projection_goes_back_to_an_earlier_season():
    saga = _lab_saga()
    ahead = projection(saga)
    later = ahead.at(saga.current_season, saga.current_year + 2)
    earlier = ahead.at(saga.current_season, saga.current_year)
    assert (later.current_year, earlier.current_year) == (
        saga.current_year + 2,
        saga.current_year,
    )


def test_being_taught_without_a_teacher_pairs_with_no_one():
    saga = _lab_saga()
    plan = SeasonPlan("m", saga.current_year, saga.current_season, "taught")
    assert pairs.partners(saga, saga.character("m"), plan) == []


def test_a_bride_under_english_custom_hands_over_her_dowry():
    """Lords of Men p. 11: under English custom everything she has is his."""
    marriage = Marriage(bride="Alys", groom="Hugh", custom="england")
    text = marriage_rules.what_follows(marriage, "Alys", "Hugh")
    assert "her dowry: everything she has becomes his (LoM p. 11)" in text
    assert "if they part" not in text


def test_a_tradition_without_parameters_of_its_own_offers_the_hermetic_ones():
    tradition = next(
        t
        for t in catalog.load_tradition_catalog_by_id().values()
        if not t.effect_parameters and t.level_steps != "none"
    )
    assert hedge_effects.parameter_names(tradition, "range") == [
        "Personal",
        "Touch",
        "Eye",
        "Voice",
        "Sight",
        "Arcane Connection",
    ]


def test_gauntlet_points_left_unspent_are_advice():
    saga = Saga(id="s", name="S", current_year=1220)
    magus = Character(id="c", name="C", type="magus", in_creation=True)
    magus.background.year_born = 1185  # Gauntlet at 25, 10 years past it
    found = {
        c.label: (c.status, c.detail) for c in creation.checks(saga, magus, "gauntlet")
    }
    assert found["Points spent"] == ("advice", "300 unspent")


def test_pre_play_aging_rolls_with_the_living_conditions_given():
    saga = Saga(id="s", name="S", current_year=1220)
    elder = Character(id="e", name="Elder", type="companion")
    line = character_effects.age_character(
        saga, elder, 40, random.Random(1), living=2, when=("Winter", 1210)
    )
    assert (line.character_id, line.activity, line.result) == (
        "e",
        "Aging",
        "apparent age +1",
    )


def test_an_effect_naming_no_rule_of_its_tradition_has_no_total():
    tradition = next(iter(catalog.load_tradition_catalog_by_id().values()))
    effect = TraditionEffect(name="Nothing", rule="no such rule")
    assert hedge_effects.effect_total(_magus(), tradition, effect, saga=None) is None
