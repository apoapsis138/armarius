"""Saved values with a rule that must always hold, changed only through
their rules functions: Warping (DE p. 389), Decrepitude and Aging Points
(DE pp. 391-392), Confidence Points (DE p. 29) and Fatigue (DE pp.
403-404). The Errata has nothing on these pages."""

from __future__ import annotations

import json
import random
from dataclasses import asdict

import pytest
from test_character_edit_forms import run

from ars_magica_manager import health_edits, storage
from ars_magica_manager.forms import character as cf
from ars_magica_manager.forms import creature as creature_forms
from ars_magica_manager.models import Character, Covenant, Creature, Laboratory, Saga
from ars_magica_manager.rules import aging as aging_rules
from ars_magica_manager.rules import confidence, fatigue


def _magus() -> tuple[Saga, Character]:
    magus = Character(id="m", name="Terrena", type="magus")
    return Saga(id="s", name="S", characters=[magus]), magus


# -- Warping: the Score follows the points like an Ability (DE p. 389) --


def test_the_aging_form_refuses_warping_points_past_the_next_score():
    saga, magus = _magus()
    aging = cf.description_edits(saga, magus)["Aging"]
    refused = run(aging, {"warping_score": "1", "warping_points": "40"})
    assert refused == (
        "refused",
        "Warping Points at Score 1 must be 0 to 9: 10 more raise the Score "
        "(DE p. 389).",
    )
    assert (magus.aging.warping_score, magus.aging.warping_points) == (0, 0)


def test_the_aging_form_saves_warping_that_stands():
    saga, magus = _magus()
    run(
        cf.description_edits(saga, magus)["Aging"],
        {"warping_score": "2", "warping_points": "14"},
    )
    assert (magus.aging.warping_score, magus.aging.warping_points) == (2, 14)


# -- Decrepitude: 0 to 5, its points behind it (DE p. 392) --


def test_the_aging_form_refuses_a_decrepitude_past_5():
    saga, magus = _magus()
    refused = run(cf.description_edits(saga, magus)["Aging"], {"decrepitude": "6"})
    assert refused == (
        "refused",
        "Decrepitude must be 0 to 5: at 5 the character is bedridden and "
        "dying (DE p. 392).",
    )
    assert magus.aging.decrepitude == 0


def test_the_aging_form_refuses_a_decrepitude_below_none():
    saga, magus = _magus()
    refused = run(cf.description_edits(saga, magus)["Aging"], {"decrepitude": "-1"})
    assert refused[0] == "refused"


def test_saving_aging_without_warping_keeps_the_warping_held():
    saga, magus = _magus()
    magus.aging.warping_score, magus.aging.warping_points = 1, 3
    cf.apply_aging(saga, magus, {"decrepitude": 0}, random.Random(1))
    assert (magus.aging.warping_score, magus.aging.warping_points) == (1, 3)


def test_decrepitude_rises_as_an_ability_on_its_points():
    _, magus = _magus()
    aging_rules.add_decrepitude(magus.aging, 14)
    assert magus.aging.decrepitude == 1
    aging_rules.add_decrepitude(magus.aging, 1)
    assert (magus.aging.decrepitude, magus.aging.decrepitude_points) == (2, 15)


# -- Aging Points: past the score ignoring sign, it falls (DE p. 391) --


def test_aging_points_past_the_score_ignoring_sign_lower_it_and_all_go():
    held: dict[str, int] = {"strength": 1}
    assert aging_rules.put_points(held, "strength", 1, -2, unaging=False) == -2
    assert aging_rules.put_points(held, "strength", 1, -2, unaging=False) == -3
    assert held == {"strength": 0}


def test_purification_never_takes_aging_points_below_none():
    _, magus = _magus()
    magus.aging.aging_points = {"stamina": 2}
    aging_rules.take_points(magus.aging, "stamina", 5)
    assert magus.aging.aging_points == {"stamina": 0}


# -- Confidence Points: never below 0, no upper limit (DE p. 29) --


def test_character_info_refuses_negative_confidence_points():
    saga, magus = _magus()
    refused = run(cf.character_info_form(saga, magus), {"confidence_points": "-1"})
    assert refused == ("refused", "Confidence Points can't be negative (DE p. 29).")
    assert magus.background.confidence_points == 0


def test_character_info_saves_no_confidence_points():
    saga, magus = _magus()
    magus.background.confidence_points = 2
    run(cf.character_info_form(saga, magus), {"confidence_points": "0"})
    assert magus.background.confidence_points == 0


def test_a_creature_with_confidence_refuses_negative_points():
    saga = Saga(id="s", name="S")
    creature = Creature(id="c", name="Boglin", confidence_score=1)
    saga.creatures.append(creature)
    refused = run(
        creature_forms.edit_creature_form(saga, creature), {"confidence_points": "-1"}
    )
    assert refused == ("refused", "Confidence Points can't be negative (DE p. 29).")


def test_an_old_creature_with_negative_confidence_loads_with_none():
    loaded = Creature.from_dict({"id": "c", "name": "B", "confidence_points": -3})
    assert loaded.confidence_points == 0


def test_spending_never_takes_confidence_points_below_none():
    _, magus = _magus()
    magus.background.confidence_points = 1
    assert confidence.spend(magus, 3) == 1
    assert magus.background.confidence_points == 0


# -- Fatigue: long-term levels are among those lost (DE pp. 403-404) --


def test_the_health_chip_brings_long_term_fatigue_back_with_the_level():
    _, magus = _magus()
    magus.fatigue_level, magus.long_term_fatigue = "tired", 3
    health_edits.fatigue_to(magus, "winded")
    assert (magus.fatigue_level, magus.long_term_fatigue) == ("winded", 1)
    health_edits.fatigue_to(magus, "fresh")
    assert magus.long_term_fatigue == 0


def test_long_term_levels_lost_count_up_to_those_lost():
    _, magus = _magus()
    assert fatigue.tire(magus, 2, long_term=True) == 2
    assert (magus.fatigue_level, magus.long_term_fatigue) == ("weary", 2)
    assert fatigue.tire(magus, -1) == -1
    assert (magus.fatigue_level, magus.long_term_fatigue) == ("winded", 1)


def test_tiring_by_no_levels_changes_nothing():
    _, magus = _magus()
    magus.long_term_fatigue = 2  # out of step, as code may leave it
    assert fatigue.tire(magus, 0) == 0
    assert (magus.fatigue_level, magus.long_term_fatigue) == ("fresh", 2)


# -- old saves already out of range load, clamped; never refused --


def test_an_old_save_out_of_range_loads_with_each_value_clamped():
    loaded = Character.from_dict(
        {
            "id": "m",
            "name": "Terrena",
            "type": "magus",
            "fatigue_level": "winded",
            "long_term_fatigue": 3,
            "background": {"confidence_points": -2},
            "aging": {
                "warping_score": 1,
                "warping_points": 40,
                "decrepitude": 7,
                "decrepitude_points": 90,
                "aging_points": {"strength": 9},
            },
        }
    )
    aging = loaded.aging
    # 5 + 40 = 45 Warping Points in all: Score 3 (30), 15 toward 4 (DE p. 389).
    assert (aging.warping_score, aging.warping_points) == (3, 15)
    # The app's Decrepitude stops at 5 (the score of a dying character).
    assert (aging.decrepitude, aging.decrepitude_points) == (5, 90)
    assert aging.aging_points == {"strength": 9}
    assert loaded.background.confidence_points == 0
    assert loaded.long_term_fatigue == 1


def _loaded(aging: dict[str, object] | None = None, **creature: object) -> Saga:
    """A saga with one magus aged `aging` and one creature with `creature`'s
    fields, saved and opened again."""
    saga = Saga(
        id="s",
        name="S",
        characters=[Character(id="m", name="Terrena", type="magus")],
        creatures=[Creature(id="w", name="Wolf")],
    )
    data = json.loads(json.dumps(asdict(saga)))
    data["characters"][0]["aging"].update(aging or {})
    data["creatures"][0].update(creature)
    return storage.saga_from_data(data)


@pytest.mark.parametrize(
    ("score", "points", "loaded"),
    [
        (3, 0, (3, 30)),  # points below the Score's: raised to it
        (-2, -5, (0, 0)),  # neither below none
        (2, 40, (3, 40)),  # the Score worked out from the points
        (0, 105, (5, 105)),  # no higher than the rules' highest score
        (7, 0, (5, 75)),
        (5, 75, (5, 75)),
    ],
)
def test_an_old_saves_decrepitude_loads_on_the_ability_scale(
    score: int, points: int, loaded: tuple[int, int]
):
    """Decrepitude rises from its points as an Ability does (DE p. 392,
    totals DE p. 375), up to the highest score the rules keep, the same
    one the sheet and the Aging form use."""
    aging = (
        _loaded({"decrepitude": score, "decrepitude_points": points})
        .characters[0]
        .aging
    )
    assert (aging.decrepitude, aging.decrepitude_points) == loaded


def test_an_old_saves_aging_points_and_creature_warping_load_never_below_none():
    saga = _loaded({"aging_points": {"strength": -3, "stamina": 2}}, warping_score=-3)
    assert saga.characters[0].aging.aging_points == {"strength": 0, "stamina": 2}
    assert saga.creatures[0].warping_score == 0


def test_an_old_saves_creature_with_no_confidence_points_loads_with_none():
    assert _loaded(confidence_points=None).creatures[0].confidence_points == 0


def test_no_points_below_none_give_a_decrepitude_of_none():
    assert aging_rules.decrepitude_score(-1) == 0


def test_an_old_save_with_vis_below_none_loads_with_none():
    magus = Character.from_dict(
        {"id": "m", "name": "T", "type": "magus", "raw_vis": {"Ignem": -2, "Aquam": 3}}
    )
    assert magus.raw_vis == {"Ignem": 0, "Aquam": 3}
    lab = Laboratory.from_dict(
        {"id": "l", "name": "Lab", "covenant_id": "c", "raw_vis": {"Vim": -1}}
    )
    assert lab.raw_vis == {"Vim": 0}
    covenant = Covenant.from_dict(
        {
            "id": "c",
            "name": "C",
            "saga_id": "s",
            "possessions": [
                {
                    "id": "v",
                    "kind": "vis_store",
                    "name": "Vim",
                    "art": "Vim",
                    "pawns": -4,
                }
            ],
            "vis_stock": {"Corpus": -1},
        }
    )
    assert [p.pawns for p in covenant.possessions] == [0, 0]
