"""Warping by realm: effects by the main source, the realms' answers to 2
or more points at once, leaving Faerie and instant travel."""

import random
from dataclasses import asdict

import pytest

from ars_magica_manager import commands, seasons, storage, viewing
from ars_magica_manager.actions import NodeKind
from ars_magica_manager.forms import character as character_forms
from ars_magica_manager.forms import menu
from ars_magica_manager.forms.page import Page
from ars_magica_manager.models import (
    Ability,
    Aging,
    ArtScore,
    Character,
    Characteristics,
    Covenant,
    Player,
    Saga,
    ScoredTrait,
    VirtueFlawInstance,
    VituperationAward,
)
from ars_magica_manager.rules import (
    divine_state,
    hybrid_magic,
    options,
    realm_warping,
    warping,
)
from ars_magica_manager.rules.xp import ability_xp
from ars_magica_manager.sheets.character import aging_text


class _Dice(random.Random):
    """Faces in order (0-9 each), then 5s."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args, **kwargs):
        return self.faces.pop(0) if self.faces else 5


def _saga(kind: str = "companion", realm: str = "Magic", aura: int = 3) -> Saga:
    covenant = Covenant(id="cov", saga_id="s", name="Keep", aura_realm=realm)
    covenant.aura = aura
    person = Character(id="p", name="Brother Anselm", type=kind, covenant_id="cov")
    person.characteristics = Characteristics(
        stamina=1, presence=2, perception=1, intelligence=1
    )
    person.background.year_born = 1180
    person.aging = Aging()
    saga = Saga(id="s", name="S", covenants=[covenant], characters=[person])
    saga.current_season = "Spring"
    saga.current_year = 1220
    return saga


def _holy_power() -> str:
    _, powers = hybrid_magic.methods_and_powers("Divine")
    return min(powers)


# --- counting by realm, and effects by the main source ---------------------


def test_points_are_counted_by_realm_and_the_most_is_the_main_source():
    saga = _saga(realm="Faerie")
    person = saga.characters[0]
    assert realm_warping.main_realm(saga, person) == "Faerie"  # nothing counted
    realm_warping.record(person, "Divine", 3)
    realm_warping.record(person, "Infernal", 2)
    realm_warping.record(person, "Divine", 1)
    assert person.aging.warping_realms == {"Divine": 4, "Infernal": 2}
    assert realm_warping.main_realm(saga, person) == "Divine"
    realm_warping.record(person, "Faerie", 4)  # a tie goes to the home aura
    assert realm_warping.main_realm(saga, person) == "Faerie"


def test_each_realm_colours_the_effects_of_warping():
    infernal = realm_warping.effects(0, 6, "Infernal")
    assert [line.split(" (")[0] for line in infernal] == [
        "Warping Score 1",
        "Warping Score 3",
        "Warping Score 5",
        "Warping Score 6",
    ]
    assert "Aptitude for (Sin)" in infernal[2]  # the Errata's name
    assert "Tainted with Evil" in infernal[1]
    divine = realm_warping.effects(4, 6, "Divine")
    assert "no more Warping from Divine auras" in divine[0]
    assert "Pious (Major)" in divine[1]
    faerie = realm_warping.effects(0, 1, "Faerie")
    assert "glamour" in faerie[0] and "Reputation" in faerie[0]
    # The glamour's Sympathy points alternate from 6.
    assert "-1 Sympathy Trait" in realm_warping.effects(5, 6, "Faerie")[0]
    assert "+1 Sympathy point" in realm_warping.effects(6, 7, "Faerie")[0]
    assert "-1 Sympathy point" in realm_warping.effects(7, 8, "Faerie")[0]
    assert "Minor Flaw from the main source" in realm_warping.effects(0, 1, "Magic")[0]


def test_an_event_s_warping_takes_its_realm_s_effects_for_a_non_magus():
    saga = _saga()
    person = saga.characters[0]
    notes = seasons.gain_warping(saga, person, 3, _Dice(), realm="Infernal")
    assert notes == ["+3 Warping Points; Warping Score 0."]
    assert person.aging.warping_realms == {"Infernal": 3}
    notes = seasons.gain_warping(saga, person, 2, _Dice(), realm="Infernal")
    assert any("Warping Score 1 (Infernal Warping)" in line for line in notes)
    assert person.diary[-1].name == "Warping +2"
    assert "Realm: Infernal" in person.diary[-1].details


def test_the_attuned_virtue_stops_only_its_own_realm_s_aura():
    saga = _saga(realm="Divine", aura=8)
    person = saga.characters[0]
    warping.set_total(person, warping.points_for(5))
    realm_warping.record(person, "Infernal", 75)
    note = seasons.character_effects._yearly_warping(saga, person)
    assert "Divine aura 8: 2" in note  # Infernal is the main source
    person.aging.warping_realms = {"Divine": 75}
    assert seasons.character_effects._yearly_warping(saga, person) == ""


def test_yearly_warping_is_counted_by_its_realm():
    saga = _saga(realm="Faerie", aura=8)
    person = saga.characters[0]
    person.aging.longevity_modifier = 2
    seasons.character_effects._yearly_warping(saga, person)
    assert person.aging.warping_realms == {"Magic": 1, "Faerie": 2}


def test_the_sheet_shows_the_count_and_the_main_source():
    saga = _saga()
    person = saga.characters[0]
    assert "Warping by realm" not in aging_text(person, saga)
    realm_warping.record(person, "Divine", 2)
    assert "Warping by realm: Divine 2 (main source: Divine)" in aging_text(
        person, saga
    )


def test_a_saved_count_is_checked_on_load():
    assert Aging.from_dict({"warping_realms": {"Faerie": 4}}).warping_realms == {
        "Faerie": 4
    }
    assert Aging.from_dict({}).warping_realms == {}
    data = asdict(
        Saga(id="s", name="S", characters=[Character(id="m", name="M", type="magus")])
    )
    data["characters"][0]["aging"]["warping_realms"] = {"Faerie": "four"}
    with pytest.raises(ValueError) as refused:
        storage.saga_from_data(data)
    assert str(refused.value) == (
        "characters[m].aging.warping_realms[Faerie]: expected int, not str"
    )


# --- the answer to 2 or more points at once --------------------------------


def test_who_answers_with_what():
    """Another realm's magical tradition takes precedence over Faerie (RoP: Faerie p. 120)."""
    saga = _saga()
    person = saga.characters[0]
    assert realm_warping.response_realm(person, saga=saga) is None
    person.traditions = ["trad_wise_folk"]
    assert realm_warping.response_realm(person, saga=saga) is None
    person.personality_traits = [ScoredTrait("Winter", 1, type="Sympathy")]
    assert realm_warping.response_realm(person, saga=saga) == "Faerie"
    person.personality_traits.append(ScoredTrait("Summer", -1, type="Sympathy"))
    assert realm_warping.response_realm(person, saga=saga) == "Faerie"
    person.traditions = ["trad_wise_folk", "trad_folk_witches"]
    assert realm_warping.response_realm(person, saga=saga) is None
    person.traditions = ["trad_wise_folk", "trad_strigae"]
    assert (
        realm_warping.response_realm(person, saga=saga) == "Infernal"
    )  # before Faerie
    person.traditions = []
    person.abilities.append(Ability(_holy_power(), xp=5))
    assert realm_warping.response_realm(person, saga=saga) == "Divine"
    person.type = "magus"  # a magus goes into Twilight, True Faith or not
    assert realm_warping.response_realm(person, saga=saga) == "Magic"


def test_a_magus_goes_into_twilight_unless_something_takes_its_place():
    saga = _saga(kind="magus")
    magus = saga.characters[0]
    assert realm_warping.response_realm(magus, saga=saga) == "Magic"
    assert not realm_warping.may_seek_ascent(magus)
    magus.aging.seeks_ascent = True  # no Miraculous Abilities: still Twilight
    assert realm_warping.response_realm(magus, saga=saga) == "Magic"
    magus.abilities.append(Ability(_holy_power(), xp=5))
    assert realm_warping.may_seek_ascent(magus)
    assert (
        realm_warping.response_realm(magus, saga=saga) == "Divine"
    )  # the troupe's choice
    magus.aging.seeks_ascent = False
    assert realm_warping.response_realm(magus, saga=saga) == "Magic"
    # An infernalist (the False Gift, RoP: The Infernal p. 124).
    magus.virtues_flaws.append(VirtueFlawInstance(vf_id="vf_the_false_gift"))
    assert realm_warping.response_realm(magus, saga=saga) == "Infernal"
    magus.virtues_flaws.clear()
    magus.traditions = ["trad_strigae"]
    assert realm_warping.response_realm(magus, saga=saga) == "Infernal"
    magus.traditions = ["trad_wise_folk"]  # a Faerie tradition alone: Twilight
    assert realm_warping.response_realm(magus, saga=saga) == "Magic"
    # A homunculus wizard (RoP: Faerie p. 118).
    magus.virtues_flaws.append(VirtueFlawInstance(vf_id="vf_homunculus_wizard"))
    assert realm_warping.response_realm(magus, saga=saga) == "Faerie"


@pytest.mark.parametrize(
    "kind, traditions", [("magus", []), ("companion", ["trad_folk_witches"])]
)
def test_the_form_offers_ascent_to_magical_characters_with_miraculous_abilities(
    kind, traditions
):
    """The troupe chooses the response for Hermetic and hedge magic (RoP: The Divine p. 63)."""
    saga = _saga(kind=kind)
    magus = saga.characters[0]
    magus.traditions = traditions
    names = [f.key for f in character_forms.aging_fields(magus.aging, saga, magus)]
    assert "seeks_ascent" not in names
    magus.abilities.append(Ability(_holy_power(), xp=5))
    fields = character_forms.aging_fields(magus.aging, saga, magus)
    ascent = next(f for f in fields if f.key == "seeks_ascent")
    assert ascent.label.startswith("Seeks Divine Ascent")
    if traditions:
        assert realm_warping.response_realm(magus, saga=saga) is None
    values = {f.key: f.value for f in fields}
    values["seeks_ascent"] = True
    character_forms.apply_aging(saga, magus, values, _Dice())
    assert magus.aging.seeks_ascent
    assert realm_warping.response_realm(magus, saga=saga) == "Divine"
    assert Aging.from_dict({"seeks_ascent": True}).seeks_ascent
    assert not Aging.from_dict({}).seeks_ascent


def test_ascent_and_calling_need_their_books_in_play():
    """Realms of Power: The Divine p. 63 and Realms of Power: Faerie p. 120."""
    saga = _saga(kind="magus")
    magus = saga.characters[0]
    magus.abilities.append(Ability("Holy Magic", xp=5))
    magus.aging.seeks_ascent = True
    assert realm_warping.response_realm(magus, saga=saga) == "Divine"
    saga.rule_options[options.DIVINE_ASCENT] = False
    assert realm_warping.response_realm(magus, saga=saga) == "Magic"
    saga.rule_options.clear()
    saga.books_in_play = []
    assert realm_warping.response_realm(magus, saga=saga) == "Magic"
    assert not any(
        f.key == "seeks_ascent"
        for f in character_forms.aging_fields(magus.aging, saga, magus)
    )

    person = Character(id="p", name="P", type="companion")
    person.personality_traits = [ScoredTrait("Winter", 1, type="Sympathy")]
    assert realm_warping.response_realm(person, saga=saga) is None
    saga.books_in_play = ["RoP:F"]
    assert realm_warping.response_realm(person, saga=saga) == "Faerie"
    saga.rule_options[options.FAERIE_CALLING] = False
    assert realm_warping.response_realm(person, saga=saga) is None


def test_ascent_time_counts_days_then_months():
    # Dominia: Score 0, 13 points in all, True Faith 1 (RoP: The Divine p. 63).
    assert realm_warping.ascent_time(0, 13, 1) == (12, "days", 0)
    assert realm_warping.ascent_time(0, 1, 3) == (1, "days", 0)
    assert realm_warping.ascent_time(6, 3, 0) == (9, "months", 3)


def test_a_holy_character_fails_the_ascension_and_ascends():
    saga = _saga(realm="Divine", aura=5)
    person = saga.characters[0]
    person.traditions = ["trad_ascetics"]
    person.background.true_faith_score = 1
    # His die 5: 2 + 5 = 7; theirs 8: 0 + 3 + 1 + 5 + 8 = 17; margin 10.
    notes = seasons.gain_warping(saga, person, 3, _Dice(5, 8), realm="Divine")
    assert warping.total_points(person) == 13
    assert any("ascend for 12 days, +10 more" in line for line in notes)
    assert person.diary[-1].name == "Divine Ascent"
    assert "Realms of Power: The Divine" in person.diary[-1].details
    assert person.aging.warping_realms == {"Divine": 13}
    assert not person.aging.twilight_until  # days: less than a season


def test_a_holy_character_who_resists_stays():
    saga = _saga()
    person = saga.characters[0]
    person.traditions = ["trad_ascetics"]
    notes = seasons.gain_warping(saga, person, 2, _Dice(9, 2))
    assert any("don't ascend" in line for line in notes)
    assert person.diary[-1].name == "Warping +2"


@pytest.mark.parametrize("enter", [False, True])
def test_a_botched_ascension_roll_totals_no_more_than_zero(enter):
    """Presence + Concentration (or Meditation) + stress die against the
    Warping's side (RoP: The Divine p. 63); a botch keeps the roll's total
    no higher than zero (DE p. 7), so the holy character ascends."""
    person = _saga().characters[0]
    person.abilities = [Ability("Meditation", xp=ability_xp(4))]
    zero, botch, theirs = 0, 0, 4
    result = realm_warping.divine_ascent(
        person, 2, 0, _Dice(zero, botch, theirs), None, enter
    )
    assert result.entered
    assert result.extra_points == 6


def test_an_infernalist_s_vituperation_hardens_his_confidence_once_over():
    """Warps first, then awards Confidence after the Aging roll (RoP: The Infernal p. 95)."""
    saga = _saga(realm="Infernal", aura=4)
    saga.books_in_play = ["RoP:I"]
    person = saga.characters[0]
    page = Page(saga, NodeKind.CHARACTER, character=person)
    action = "complete_vituperation"
    assert action not in {item.action for item in menu.placed(page, "Aging")}
    person.traditions = ["trad_strigae"]
    warping.set_total(person, warping.points_for(3))
    # His die 2: 1 + 0 + 0 + 2 = 3, far below the Warping's side.
    notes = seasons.gain_warping(saga, person, 2, _Dice(2, 5), realm="Infernal")
    assert person.diary[-1].name == "Vituperation"
    assert any("Aging roll adding their Warping Score (3)" in line for line in notes)
    due = next(line for line in notes if "Confidence Points" in line)
    assert "+2 Confidence Points once the ordeal and that Aging roll are over" in due
    assert "rises from 0 to 1 (below their Warping Score 3)" in due
    assert person.background.confidence_score == 0
    assert person.background.confidence_points == 0

    saga = storage.saga_from_data(asdict(saga))
    person = saga.characters[0]
    page = Page(saga, NodeKind.CHARACTER, character=person)
    owner = Player("owner", "Owner")
    saga.players.append(owner)
    person.background.player_ids = [owner.id]
    for viewer in (
        viewing.Viewer(viewing.PLAYER, owner),
        viewing.Viewer(viewing.TABLE),
    ):
        with viewing.reading_as(viewer, saga):
            assert action not in {item.action for item in menu.placed(page, "Aging")}
            assert isinstance(menu.command(page, action), commands.Refuse)
    saga.books_in_play = []
    assert action in {item.action for item in menu.placed(page, "Aging")}
    confirm = menu.command(page, action)
    assert isinstance(confirm, commands.Confirm)
    assert "made the Aging roll?" in confirm.question
    assert confirm.yes_label == "Award Confidence"
    assert commands.drive(confirm, lambda _: commands.CANCELLED) == commands.CANCELLED
    assert person.background.confidence_points == 0
    assert action in {item.action for item in menu.placed(page, "Aging")}
    confirm.apply()
    confirm.apply()
    assert person.background.confidence_score == 1
    assert person.background.confidence_points == 2
    assert action not in {item.action for item in menu.placed(page, "Aging")}
    assert [entry.name for entry in person.diary].count("Vituperation completed") == 1


def test_queued_vituperation_awards_show_and_complete_in_sequence():
    """Pending Vituperations show on Aging and complete one at a time (RoP: The Infernal p. 95)."""
    from ars_magica_manager.sheets.character import aging_facts

    saga = _saga(realm="Infernal", aura=4)
    saga.books_in_play = ["RoP:I"]
    person = saga.characters[0]
    person.traditions = ["trad_strigae"]
    warping.set_total(person, warping.points_for(3))
    seasons.gain_warping(saga, person, 2, _Dice(2, 5), realm="Infernal")
    seasons.gain_warping(saga, person, 2, _Dice(2, 5), realm="Infernal")
    assert any(fact.label == "Vituperation" for fact in aging_facts(person))
    page = Page(saga, NodeKind.CHARACTER, character=person)
    first = menu.command(page, "complete_vituperation")
    assert isinstance(first, commands.Confirm)
    first.apply()
    assert len(person.aging.vituperation_awards) == 1
    second = menu.command(page, "complete_vituperation")
    assert isinstance(second, commands.Confirm)
    second.apply()
    assert person.aging.vituperation_awards == []
    assert person.background.confidence_points == 4


def test_vituperation_s_confidence_rise_may_wait_on_decrepitude():
    saga = _saga()
    person = saga.characters[0]
    person.background.confidence_score = 2
    person.aging.decrepitude = 1
    due = realm_warping.confidence_due(person, 3, botched=False)
    assert "+3 Confidence Points" in due
    assert "rises by 1 only if that Aging roll leaves their Decrepitude" in due


def test_a_botched_vituperation_gives_no_confidence_points():
    """The botch bars the points, while post-Aging Decrepitude can still raise the score."""
    saga = _saga()
    saga.books_in_play = ["RoP:I"]
    person = saga.characters[0]
    person.traditions = ["trad_strigae"]
    person.background.confidence_score = 1
    notes = seasons.gain_warping(saga, person, 2, _Dice(0, 0, 5))  # a 0, then a botch
    assert any("No Confidence Points (the avoidance roll botched)" in n for n in notes)
    assert person.background.confidence_points == 0
    assert person.background.confidence_score == 1

    person.aging.decrepitude = 2
    page = Page(saga, NodeKind.CHARACTER, character=person)
    confirm = menu.command(page, "complete_vituperation")
    assert isinstance(confirm, commands.Confirm)
    assert "Raise Confidence Score from 1 to 2." in confirm.question
    confirm.apply()
    assert person.background.confidence_score == 2
    assert person.background.confidence_points == 0


def test_the_vituperation_question_requires_the_infernal_rules():
    """Vituperation is the Infernal supplement's response (RoP: The Infernal p. 95)."""
    saga = _saga(kind="magus")
    person = saga.characters[0]
    person.traditions = ["trad_strigae"]
    saga.books_in_play = ["RoP:I"]
    assert seasons.add_warping(saga, person, 2).answer == "Infernal"
    saga.rule_options[options.VITUPERATION] = False
    assert seasons.add_warping(saga, person, 2).answer == "Magic"
    saga.rule_options.clear()
    saga.books_in_play = []
    assert seasons.add_warping(saga, person, 2).answer == "Magic"


def test_a_faerie_calling_says_from_which_rank_it_is_good():
    saga = _saga()
    person = saga.characters[0]
    person.traditions = ["trad_wise_folk"]
    person.personality_traits = [ScoredTrait("Winter", 1, type="Sympathy")]
    warping.set_total(person, warping.points_for(2))
    # Perception 1 + Concentration 0 + die 5 = 6 against 3 x (2 - Rank):
    # good from Rank 1 (6 > 3).
    notes = seasons.gain_warping(saga, person, 2, _Dice(5), realm="Faerie")
    assert person.diary[-1].name == "Faerie Calling"
    assert any("against 12" in line for line in notes)  # 3 x (2 + 2)
    assert any("Faerie Rank of 1 or more" in line for line in notes)
    assert realm_warping.good_calling_rank(2, 6) == 1
    assert realm_warping.good_calling_rank(2, 5) == 1
    assert realm_warping.good_calling_rank(2, 3) == 2  # 3 > 3 x 0 needs Rank 2


def test_a_faerie_calling_s_resolving_die_may_botch():
    """Perception + Concentration + stress die resolves the Calling (RoP:
    Faerie p. 120); a botch totals no more than zero (DE p. 7)."""
    saga = _saga()
    person = saga.characters[0]
    person.traditions = ["trad_wise_folk"]
    person.personality_traits = [ScoredTrait("Winter", 1, type="Sympathy")]
    person.characteristics.perception = 3
    notes = seasons.gain_warping(saga, person, 2, _Dice(0, 0), realm="Faerie")
    assert any("stress die 0 (botched)" in line for line in notes)


def test_a_non_magus_outside_any_tradition_has_no_episode():
    saga = _saga()
    person = saga.characters[0]
    seasons.gain_warping(saga, person, 5, _Dice())
    assert person.diary[-1].name == "Warping +5"


def test_points_that_come_apart_bring_no_twilight():
    saga = _saga(kind="magus")
    magus = saga.characters[0]
    seasons.gain_warping(saga, magus, 6, _Dice(), at_once=False)
    assert magus.diary[-1].name == "Warping +6"
    assert warping.total_points(magus) == 6


# --- leaving Faerie ---------------------------------------------------------


def test_leaving_faerie_by_fable_score_and_warping_taken():
    # Branoic: three days at fable score 2, takes 2 points (RoP: Faerie p. 30).
    back = realm_warping.leaving_faerie(3, 2, 2)
    assert (back.effective, back.each_day, back.passed) == (0, "an hour", "3 hours")
    # Four days at fable score 5: four months, or four days taking 3.
    assert realm_warping.leaving_faerie(4, 5).passed == "4 months"
    assert realm_warping.leaving_faerie(4, 5, 3).passed == "4 days"
    # Aethelbald: 140 days at fable score 8, a year a day.
    assert realm_warping.leaving_faerie(140, 8).passed == "140 years"
    assert realm_warping.matching_points(5, 2) == 3
    assert realm_warping.matching_points(1, 2) == 0


def test_the_form_s_leaving_faerie_brings_no_twilight():
    saga = _saga(kind="magus")
    magus = saga.characters[0]
    values = {
        "decrepitude": 0,
        "effects": "",
        "warping_score": 0,
        "warping_points": 0,
        "aura_time": "always",
        "gain_warping": 3,
        "warping_cause": character_forms.LEAVING_FAERIE,
        "faerie_days": 4,
        "fable_score": 5,
        "warping_realm": "Magic",
    }
    notes = character_forms.apply_aging(saga, magus, values, _Dice())
    assert "each day lasted a day, 4 days in the mundane world" in notes[0]
    assert magus.diary[-1].name == "Warping +3"
    assert "Realm: Faerie" in magus.diary[-1].details
    assert magus.aging.warping_realms == {"Faerie": 3}


# --- instant travel ---------------------------------------------------------


def test_instant_transport_warps_unless_made_for_them_or_a_portal():
    assert realm_warping.transit_points(40) == 1
    assert realm_warping.transit_points(25) == 0
    assert realm_warping.transit_points(40, designed_for=True) == 0
    assert realm_warping.transit_points(40, cast_by_target=True) == 0
    assert realm_warping.transit_points(75, portal=True) == 0


def test_the_form_s_transits_are_points_apart_with_travel_flaws():
    """Instant transport Warping traits require Transforming Mythic Europe in
    play and enabled (Transforming Mythic Europe p. 114)."""
    saga = _saga(kind="magus")
    magus = saga.characters[0]
    values = {
        "decrepitude": 0,
        "effects": "",
        "warping_score": 0,
        "warping_points": 0,
        "aura_time": "always",
        "gain_warping": 5,
        "warping_cause": character_forms.TRANSITS,
    }
    notes = character_forms.apply_aging(saga, magus, values, _Dice())
    assert notes[0].startswith("5 instant transit(s)")
    assert any("Motion Sickness" in line for line in notes)
    assert magus.diary[-1].name == "Warping +5"  # no Twilight
    assert magus.aging.warping_score == 1
    assert realm_warping.travel_effects(saga, 1, 3) == [
        "Instant transport (TME p. 114): the second Flaw may be another of those."
    ]

    saga.rule_options[options.INSTANT_TRANSPORT_TRAITS] = False
    assert realm_warping.travel_effects(saga, 0, 1) == []
    saga.rule_options.clear()

    saga.books_in_play = []
    notes = character_forms.apply_aging(saga, magus, values, _Dice())
    assert not any("Motion Sickness" in line for line in notes)
    assert magus.aging.warping_score == 1


def test_travel_effects_stop_at_the_score_reached():
    saga = _saga()
    assert len(realm_warping.travel_effects(saga, 0, 2)) == 1


# --- seams' contracts --------------------------------------------------------


def test_points_with_no_realm_count_as_magic_and_none_count_nothing():
    person = _saga().characters[0]
    realm_warping.record(person, "", 2)
    realm_warping.record(person, "Divine", 0)
    assert person.aging.warping_realms == {"Magic": 2}


def test_with_no_home_and_nothing_counted_the_main_source_is_magic():
    saga = _saga()
    person = saga.characters[0]
    person.covenant_id = ""
    assert realm_warping.main_realm(saga, person) == "Magic"


def test_holy_needs_a_holy_ability_held_at_one_or_more():
    person = _saga().characters[0]
    person.abilities = [Ability("Brawl", xp=5), Ability(_holy_power(), xp=0)]
    assert not realm_warping.holy(person)
    person.abilities.append(Ability(_holy_power(), xp=5))
    assert realm_warping.holy(person)


def test_a_holy_tradition_of_the_divine_offers_no_choice_of_ascent():
    person = _saga().characters[0]
    person.traditions = ["trad_ascetics"]
    person.abilities = [Ability(_holy_power(), xp=5)]
    assert not realm_warping.may_seek_ascent(person)


def test_opened_asks_about_the_arts_not_the_character_type():
    saga = _saga()
    person = saga.characters[0]
    person.arts = {"creo": ArtScore(xp=5)}
    assert realm_warping.response_realm(person, saga=saga, opened=True) == "Magic"
    assert realm_warping.response_realm(person, saga=saga) is None


def test_a_non_mystic_s_ascent_names_the_forms_with_every_point():
    person = _saga().characters[0]
    # Presence 2 + die 2 = 4 against 2 + die 9 = 11: 7 more points.
    result = realm_warping.divine_ascent(person, 2, 0, _Dice(2, 9), None, False)
    assert "Divine Gloom (9 xp among Dominion Lore" in result.notes[-1]


def test_a_monist_s_gloom_counts_every_point_first_and_the_ascent_s_after():
    person = _saga().characters[0]
    divine_state.set_path(person, divine_state.MONISTIC)
    # Presence 2 + die 2 = 4 against 2 + die 5 = 7: 3 more points.
    first = realm_warping.divine_ascent(person, 2, 0, _Dice(2, 5), None, False)
    assert any("Divine Gloom: 5 experience points" in n for n in first.notes)
    again = realm_warping.divine_ascent(person, 2, 0, _Dice(2, 5), None, False)
    assert any("Divine Gloom: 3 experience points" in n for n in again.notes)
    assert divine_state.ascents(person) == 2


def test_confidence_rises_at_once_only_below_the_warping_score():
    person = _saga().characters[0]
    person.background.confidence_score = 3
    warping.set_total(person, warping.points_for(3))
    due = realm_warping.confidence_due(person, 2, botched=False)
    assert "rises by 1 only if that Aging roll" in due
    award = VituperationAward(3, 2)
    assert realm_warping.vituperation_award_due(person, award) == (0, 2)


def test_completing_vituperation_returns_the_rise_then_the_points():
    person = _saga().characters[0]
    award = VituperationAward(3, 2)
    person.aging.vituperation_awards = [award]
    assert realm_warping.complete_vituperation(person, award.id) == (1, 2)


@pytest.mark.parametrize(
    ("days", "fable", "passed"),
    [
        (0, 2, "no time"),
        (1, 2, "1 day"),
        (2, 2, "2 days"),
        (3, 1, "about 1 day"),
    ],
)
def test_time_passed_outside_faerie_reads_in_whole_units(
    days: int, fable: int, passed: str
):
    assert realm_warping.leaving_faerie(days, fable).passed == passed
