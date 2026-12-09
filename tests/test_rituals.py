"""The shared Ritual rules (DE pp. 213, 216): the vis a Ritual draws, its
Casting Total and outcome, and the long-term Fatigue and wounds it costs."""

from __future__ import annotations

import random

import pytest

from ars_magica_manager.models import Ability, ArtScore, Character, Characteristics
from ars_magica_manager.rules import rituals
from ars_magica_manager.rules.xp import ability_xp, art_xp


class _Dice(random.Random):
    """A Random whose d10s come out as given (a stress die reads 0 as 10
    unless it's the first face)."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        return self.faces.pop(0) if self.faces else 5


def _magus(creo: int = 10, terram: int = 5) -> Character:
    magus = Character(id="m", name="Terrena", type="magus")
    magus.characteristics = Characteristics(stamina=2)
    magus.arts = {
        "creo": ArtScore(xp=art_xp(creo)),
        "terram": ArtScore(xp=art_xp(terram)),
    }
    return magus


# -- vis (DE pp. 213, 216) ------------------------------------------------------


def test_vis_is_drawn_form_first_then_technique_capped_by_each_art() -> None:
    # A level 40 Ritual: 8 pawns; Terram 5 caps the Form's share.
    taken = rituals.draw_vis(
        _magus(), "Creo", "Terram", 40, {"terram": 20, "creo": 20}, saga=None
    )
    assert taken == {"Terram": 5, "Creo": 3}


def test_too_little_vis_or_art_draws_nothing() -> None:
    pool = {"terram": 2}
    assert rituals.draw_vis(_magus(), "Creo", "Terram", 40, pool, saga=None) is None
    # Creo 2 and Terram 2 can hold only 4 of the 8 pawns.
    weak = _magus(creo=2, terram=2)
    plenty = {"terram": 9, "creo": 9}
    assert rituals.draw_vis(weak, "Creo", "Terram", 40, plenty, saga=None) is None


# -- the casting (DE p. 213) ----------------------------------------------------


def test_the_casting_total_adds_artes_liberales_and_philosophiae() -> None:
    magus = _magus()
    plain = int(rituals.ritual_score(magus, "Creo", "Terram").total)
    magus.abilities = [
        Ability("Artes Liberales", xp=ability_xp(2)),
        Ability("Philosophiae", xp=ability_xp(3)),
    ]
    assert int(rituals.ritual_score(magus, "Creo", "Terram").total) == plain + 5


def test_a_casting_rolls_a_stress_die_and_reads_the_ritual_table() -> None:
    magus = _magus()  # Creo 10 + Terram 5 + Stamina 2 = 17
    done = rituals.cast(None, magus, "Creo", "Terram", 30, paid_pawns=6, rng=_Dice(8))
    assert (done.score, done.total) == (17, 25)
    # 5 short: cast, two long-term Fatigue levels.
    assert done.outcome.cast and done.fatigue == 2
    assert not done.botched


def test_a_botch_counts_as_zero_and_has_a_die_a_pawn() -> None:
    magus = _magus()
    # The first face 0, then the botch dice: one, and one a pawn (DE p. 216).
    done = rituals.cast(
        None,
        magus,
        "Creo",
        "Terram",
        30,
        paid_pawns=6,
        rng=_Dice(0, 0, 3, 3, 3, 3, 3, 3),
    )
    assert done.botch_dice == 7
    assert done.botched and done.total == 0
    # A botched Ritual still fails for five long-term levels.
    assert not done.outcome.cast and done.fatigue == 5


def test_a_botch_never_casts_even_a_low_ritual() -> None:
    # A total of 0 against level 10 would read as cast on the table.
    done = rituals.cast(
        None, _magus(), "Creo", "Terram", 10, paid_pawns=2, rng=_Dice(0, 0, 3, 3)
    )
    assert done.botched and not done.outcome.cast
    # Its Fatigue is the table's for a total of 0: three levels.
    assert done.fatigue == 3


def test_a_mastered_ritual_cast_calmly_has_no_botch_dice() -> None:
    done = rituals.cast(
        None,
        _magus(),
        "Creo",
        "Terram",
        30,
        paid_pawns=6,
        rng=_Dice(0),
        mastery=1,
        calm=True,
    )
    assert done.botch_dice == 0 and not done.botched


# -- the cost (DE p. 213) -------------------------------------------------------


@pytest.mark.parametrize(
    ("start", "levels", "after", "wound"),
    [
        ("fresh", 1, "winded", None),
        ("fresh", 5, "unconscious", None),
        # The book's example: two levels left, three lost: a Light wound.
        ("tired", 3, "unconscious", "light"),
        ("dazed", 3, "unconscious", "medium"),
        ("dazed", 4, "unconscious", "heavy"),
        ("dazed", 5, "unconscious", "incapacitating"),
        # Already unconscious: five more is past the table, still Incapacitating.
        ("unconscious", 5, "unconscious", "incapacitating"),
    ],
)
def test_fatigue_past_unconsciousness_is_a_wound(
    start: str, levels: int, after: str, wound: str | None
) -> None:
    magus = _magus()
    magus.fatigue_level = start  # type: ignore[assignment]
    cost = rituals.take_cost(magus, levels)
    assert magus.fatigue_level == after
    assert cost.wound == wound
    if wound is None:
        assert magus.wounds.light == magus.wounds.medium == 0
    else:
        assert cost.lost < levels


def test_the_fatigue_is_long_term() -> None:
    magus = _magus()
    rituals.take_cost(magus, 2)
    assert magus.long_term_fatigue == 2


def test_the_magus_rests_before_each_later_ritual_of_a_season() -> None:
    magus = _magus()
    magus.fatigue_level = "tired"
    # Tired, three lost: a Light wound; rested, the second's two stand.
    rituals.take_season_cost(magus, [3, 2])
    assert (magus.fatigue_level, magus.long_term_fatigue) == ("weary", 2)
    assert magus.wounds.light == 1


def test_fatigue_cost_says_what_take_cost_will_do() -> None:
    cost = rituals.fatigue_cost("tired", 3)
    assert (cost.lost, cost.wound) == (2, "light")
