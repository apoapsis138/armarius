"""What the body lets a character do now (DE pp. 392, 404)."""

import pytest

from ars_magica_manager import table_rules
from ars_magica_manager.models import Character, Disease, Saga, VirtueFlawInstance
from ars_magica_manager.rules import body_state, options


def _magus(decrepitude: int = 0, *virtues: str) -> Character:
    magus = Character(id="m", name="Tiberius", type="magus")
    magus.aging.decrepitude = decrepitude
    magus.virtues_flaws = [VirtueFlawInstance(v) for v in virtues]
    return magus


def test_a_hale_character_may_act_freely():
    assert body_state.may_act(_magus()) == body_state.MayAct("free", ())


def test_decrepitude_3_is_not_yet_frail():
    # DE p. 392: the Crisis roll for stress starts at Decrepitude 4.
    assert body_state.may_act(_magus(3)) == body_state.MayAct("free", ())


def test_decrepitude_4_costs_a_crisis_roll_in_a_fight():
    # DE p. 392: at 4, stressful activity means a roll on the Crisis Table.
    found = body_state.may_act(_magus(4), "fight")
    assert found.level == "cost"
    [reason] = found.reasons
    assert reason.line == (
        "Decrepitude 4: this fight means a roll on the Crisis Table for them "
        "(DE p. 392)."
    )
    assert not reason.problem


@pytest.mark.parametrize("score", [5, 6, 9])
def test_decrepitude_5_and_more_warns_and_never_bars(score: int):
    # DE p. 392: 5 is bedridden and dying within months; the book prints no
    # cap, and bedridden isn't barred from acting.
    found = body_state.may_act(_magus(score))
    assert found.level == "cost"
    [reason] = found.reasons
    assert reason.problem
    assert reason.text.startswith(f"Decrepitude {score}: bedridden")


@pytest.mark.parametrize("score", [5, 6])
def test_unnatural_vitality_at_5_neither_dies_nor_rolls_for_stress(score: int):
    # Lands of the Nile p. 100; Errata p. 87.
    assert body_state.may_act(_magus(score, "vf_unnatural_vitality")).level == "free"


def test_unnatural_vitality_at_4_still_rolls_for_stress():
    # Lands of the Nile p. 100: Unnatural Vitality changes 5, not 4.
    assert body_state.may_act(_magus(4, "vf_unnatural_vitality")).level == "cost"


def test_the_unaging_roll_no_crisis_at_4_but_die_at_5():
    # DE p. 114: the Unaging die as normal at 5.
    assert body_state.may_act(_magus(4, "vf_unaging")).level == "free"
    assert body_state.may_act(_magus(5, "vf_unaging")).level == "cost"


def test_the_incapacitated_may_not_act_and_the_worst_reason_wins():
    # DE p. 404: no actions while Incapacitated.
    magus = _magus(4)
    magus.wounds.incapacitated = True
    found = body_state.may_act(magus)
    assert found.level == "none"
    assert [r.level for r in found.reasons] == ["none", "cost"]


def test_a_critical_disease_bars_acting():
    # Art & Academe p. 46: Critical, "May not take any action".
    magus = _magus()
    magus.wounds.diseases = [Disease(name="Fever", level="Critical")]
    assert body_state.may_act(magus).level == "none"


def test_a_critical_disease_stops_barring_when_art_academe_medicine_is_off():
    # Art & Academe p. 46 applies only while Art & Academe medicine is on.
    magus = _magus()
    magus.wounds.diseases = [Disease(name="Fever", level="Critical")]
    on_saga = Saga(id="on", name="On", books_in_play=["A&A"])
    off_saga = Saga(
        id="off",
        name="Off",
        books_in_play=["A&A"],
        rule_options={options.ART_ACADEME_MEDICINE: False},
    )
    book_out_saga = Saga(id="out", name="Out", books_in_play=[])
    assert body_state.may_act(magus, saga=on_saga).level == "none"
    assert body_state.may_act(magus, saga=off_saga).level == "free"
    assert body_state.may_act(magus, saga=book_out_saga).level == "free"
    assert table_rules.why_not_act(magus, off_saga) is None


def test_the_unconscious_may_not_act():
    # DE p. 403: Unconscious is the last Fatigue level.
    magus = _magus()
    magus.fatigue_level = "unconscious"
    assert body_state.may_act(magus).level == "none"


def test_an_incapacitating_bruise_knocks_out():
    # Lords of Men p. 131: an Incapacitating Bruise leaves its bearer Unconscious.
    magus = _magus()
    magus.wounds.bruises = {"incapacitating": 1}
    [reason] = body_state.may_act(magus).reasons
    assert reason == body_state.Reason(
        "none",
        "Tiberius is Unconscious (an Incapacitating Bruise)",
        "Lords of Men p. 131",
    )


def test_a_knockout_bruise_stops_barring_when_bruises_is_off():
    # Lords of Men p. 131 applies only while Bruises is on.
    magus = _magus()
    magus.wounds.bruises = {"incapacitating": 1}
    on_saga = Saga(id="on", name="On", books_in_play=["LoM"])
    off_saga = Saga(
        id="off",
        name="Off",
        books_in_play=["LoM"],
        rule_options={options.BRUISES: False},
    )
    book_out_saga = Saga(id="out", name="Out", books_in_play=[])
    assert body_state.may_act(magus, saga=on_saga).level == "none"
    assert body_state.may_act(magus, saga=off_saga).level == "free"
    assert body_state.may_act(magus, saga=book_out_saga).level == "free"
    assert table_rules.why_not_act(magus, off_saga) is None


def test_the_dead_have_no_frailty_line():
    # DE p. 404: death ends every other reason; no Decrepitude line for the dead.
    magus = _magus(5)
    magus.wounds.dead = True
    assert [r.text for r in body_state.may_act(magus).reasons] == ["Tiberius is dead"]


def test_why_not_act_gives_the_first_bar_and_ignores_a_cost():
    magus = _magus(5)
    assert table_rules.why_not_act(magus) is None
    magus.wounds.incapacitated = True
    assert table_rules.why_not_act(magus) == "Tiberius is Incapacitated: no actions."


def test_the_bars_come_in_a_fixed_order_death_first():
    """why_not_act gives the first bar, so the order is the contract."""
    magus = _magus()
    magus.wounds.incapacitated = True
    magus.wounds.diseases = [Disease(name="Fever", level="Critical")]
    magus.fatigue_level = "unconscious"
    texts = [r.text for r in body_state.may_act(magus).reasons]
    assert texts == [
        "Tiberius is Incapacitated: no actions",
        "Tiberius has a Critical disease (Fever): no actions",
        "Tiberius is Unconscious",
    ]
    magus.wounds.dead = True
    assert body_state.may_act(magus).reasons[0].text == "Tiberius is dead"


def test_unconsciousness_comes_before_frailty():
    magus = _magus(4)
    magus.fatigue_level = "unconscious"
    found = body_state.may_act(magus)
    assert [r.level for r in found.reasons] == ["none", "cost"]
    assert found.costs == (found.reasons[1],)
    assert found.bars == (found.reasons[0],)


def test_a_reason_is_marked_as_a_problem_or_as_advice():
    bar = body_state.Reason("none", "Dead", "DE p. 404")
    advice = body_state.Reason("cost", "Frail", "DE p. 392", problem=False)
    assert bar.marked.startswith("[$text-error]")
    assert advice.marked.startswith("[$text-warning]")
