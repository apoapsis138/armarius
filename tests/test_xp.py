"""Scores derived from xp: the Advancement Table and the
migration of saves that typed a score beside the xp."""

import json
from dataclasses import asdict

import pytest
from support import everything_saga

from ars_magica_manager import storage
from ars_magica_manager.models import Ability, ArtScore, Character, ScoredTrait
from ars_magica_manager.rules import clergy, derived, tme_books, warping, xp
from ars_magica_manager.rules.season_work import city_guild


@pytest.mark.parametrize(
    ("score", "art_total", "ability_total"),
    [(0, 0, 0), (1, 1, 5), (2, 3, 15), (5, 15, 75), (10, 55, 275), (20, 210, 1050)],
)
def test_totals_match_the_advancement_table(score, art_total, ability_total):
    assert xp.art_xp(score) == art_total
    assert xp.ability_xp(score) == ability_total


@pytest.mark.parametrize(
    ("total", "factor", "score"),
    [(0, 1, 0), (1, 1, 1), (2, 1, 1), (14, 1, 4), (15, 1, 5), (74, 5, 4), (75, 5, 5)],
)
def test_score_is_the_highest_the_xp_pays_for(total, factor, score):
    assert xp.score_from_xp(total, factor) == score


def test_xp_gained_then_taken_back_counts_up_and_down():
    art = ArtScore(xp=10)
    xp.add_xp(art, 5)
    assert art.xp == 15
    xp.add_xp(art, -5)
    assert art.xp == 10


def test_xp_taken_back_stops_at_none_and_can_be_set_outright():
    art = ArtScore(xp=10)
    assert xp.add_xp(art, -25) == -10
    assert art.xp == 0
    xp.set_xp(art, 30)
    assert art.xp == 30
    xp.add_xp(art, -5)
    assert art.xp == 25


def test_progress_keeps_the_total():
    # Magic Theory with 85 xp: score 5, and the total keeps counting (it
    # doesn't reset at 75); score 6 needs 105 in total.
    progress = xp.progress(85, xp.ABILITY_FACTOR)
    assert (progress.score, progress.total, progress.next_total) == (5, 85, 105)


def test_negative_xp_scores_zero():
    assert xp.score_from_xp(-3, xp.ART_FACTOR) == 0
    assert xp.score_from_xp(-(10**24), xp.ABILITY_FACTOR) == 0
    assert xp.progress(-3, xp.ART_FACTOR).total == 0


def _counted_up(total: int, factor: int) -> int:
    """The score found the old way, one step at a time."""
    score = 0
    while xp.xp_for_score(score + 1, factor) <= total:
        score += 1
    return score


@pytest.mark.parametrize("factor", [xp.ART_FACTOR, xp.ABILITY_FACTOR])
def test_the_score_is_the_one_counting_up_finds_for_every_total(factor: int):
    for total in range(-5, 5001):
        assert xp.score_from_xp(total, factor) == _counted_up(total, factor), total


def test_warping_points_give_the_score_counting_up_finds():
    for total in range(-5, 5001):
        assert warping.score_for(total) == _counted_up(total, xp.ABILITY_FACTOR)


@pytest.mark.timeout(5)
@pytest.mark.parametrize("factor", [xp.ART_FACTOR, xp.ABILITY_FACTOR])
def test_each_threshold_and_the_total_just_below_it(factor: int):
    for score in (1, 2, 10, 10**6, 10**12):
        at = xp.xp_for_score(score, factor)
        assert xp.score_from_xp(at, factor) == score
        assert xp.score_from_xp(at - 1, factor) == score - 1


@pytest.mark.timeout(5)
def test_a_saga_with_an_enormous_warping_total_or_art_xp_opens_at_once():
    data = json.loads(json.dumps(asdict(everything_saga())))
    magus = data["characters"][0]
    magus["aging"]["warping_points"] = 10**24
    magus["arts"]["creo"] = {"xp": 10**24}
    loaded = storage.saga_from_data(data, strict=True).characters[0]
    # 1414213562372 x 1414213562373 / 2 <= 10**24 < the next score's total.
    assert loaded.arts["creo"].level == 1414213562372
    assert loaded.aging.warping_score == 632455532033
    assert loaded.aging.warping_points == 556138387195


def test_a_total_held_as_a_float_scores_as_the_count_did():
    assert xp.score_from_xp(12.0, xp.ART_FACTOR) == 4  # pyright: ignore[reportArgumentType]
    assert xp.score_from_xp(74.5, xp.ABILITY_FACTOR) == 4  # pyright: ignore[reportArgumentType]


def test_a_negative_warping_score_s_points_are_as_before():
    assert warping.points_for(-3) == 15


@pytest.mark.timeout(5)
def test_other_scores_on_the_same_table_work_out_at_once():
    assert tme_books.art_score(10**24) == 1414213562372
    assert derived.burden(10**24) == 1414213562372
    assert tme_books.art_score(14) == 4
    assert derived.burden(15) == 5


@pytest.mark.timeout(5)
def test_an_enormous_reputation_changes_at_once():
    character = Character(id="c", name="Corvinus", type="magus")
    character.reputations.append(
        ScoredTrait(clergy.reputation_name("Latin"), 10**12, type="Ecclesiastical")
    )
    found = clergy.shift_reputation(character, "Latin", 1)
    assert (found.score, found.deeds) == (10**12, 1)
    trade = ScoredTrait("Weaver", 10**12, type=city_guild.LOCAL)
    character.reputations.append(trade)
    city_guild.add_trade_reputation(character, "Weaver", -1)
    assert trade.score == 10**12 - 1
    assert trade.deeds == 5 * 10**12 - 1


@pytest.mark.parametrize(
    ("level", "saved_xp", "factor", "total", "ambiguous"),
    [
        (5, 75, 5, 75, False),  # a total that buys the level: kept
        (0, 0, 1, 0, False),
        (4, 0, 5, 50, False),  # no xp typed: the level's cost
        (5, 5, 1, 20, False),  # progress toward the next (5(5)): added
        (1, 1, 5, 6, False),  # Area Lore 1(1)
        (1, 20, 1, 1, True),  # neither: the typed score is kept
        (10, 12, 1, 55, True),
    ],
)
def test_migrating_a_typed_level(level, saved_xp, factor, total, ambiguous):
    assert xp.migrate_level_xp(level, saved_xp, factor) == (total, ambiguous)


def test_old_saves_migrate_on_load():
    character = Character.from_dict(
        {
            "id": "c",
            "name": "Corvinus",
            "type": "magus",
            "arts": {
                "intellego": {"level": 5, "xp": 5},
                "creo": {"level": 1, "xp": 20},
            },
            "abilities": [
                {"name": "Magic Theory", "level": 5, "xp": 75, "xp_to_next": 0},
                {"name": "Charm", "score": 2},
            ],
        }
    )
    assert character.arts["intellego"] == ArtScore(xp=20)
    assert character.arts["intellego"].level == 5
    assert character.arts["creo"].level == 1  # ambiguous: typed score kept
    assert [(a.name, a.xp, a.level) for a in character.abilities] == [
        ("Magic Theory", 75, 5),
        ("Charm", 15, 2),
    ]


def test_new_saves_store_only_xp():
    from dataclasses import asdict

    ability = Ability(name="Latin", xp=50)
    assert ability.level == 4
    assert "level" not in asdict(ability)
    assert asdict(ArtScore(xp=15)) == {"xp": 15}
