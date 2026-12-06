"""An Ability's or Art's value in use: its score with Puissant and the other
fixed bonuses (DE p. 105), the 1 a matching specialty adds (DE p. 157),
and an Ability with no score used at 0 unless it needs experience
(DE p. 157)."""

from __future__ import annotations

import pytest

from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Character,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import scores, study
from ars_magica_manager.rules.breakdown import Line
from ars_magica_manager.rules.xp import ability_xp, art_xp


def _character(*virtues: VirtueFlawInstance, **abilities: int) -> Character:
    character = Character(id="c", name="Clara", type="companion")
    character.abilities = [
        Ability(name.replace("_", " "), xp=ability_xp(level))
        for name, level in abilities.items()
    ]
    character.virtues_flaws = list(virtues)
    return character


def _puissant(ability: str) -> VirtueFlawInstance:
    return VirtueFlawInstance("vf_puissant_ability", {"ability": ability})


def test_a_held_ability_adds_puissant():
    assert (
        scores.effective_ability(_character(_puissant("Bargain"), Bargain=3), "Bargain")
        == 5
    )
    assert scores.effective_ability(_character(Bargain=3), "Bargain") == 3


def test_puissant_in_another_ability_adds_nothing():
    clara = _character(_puissant("Charm"), Bargain=3)
    assert scores.effective_ability(clara, "Bargain") == 3


def test_no_score_in_an_ability_anyone_may_try_is_0_plus_puissant():
    # DE p. 157: used as if its score were 0.
    assert scores.effective_ability(_character(_puissant("Bargain")), "Bargain") == 2
    assert scores.ability_score(_character(_puissant("Bargain")), "Bargain") == (0, 2)


def test_some_xp_at_score_0_counts_puissant():
    clara = _character(_puissant("Bargain"))
    clara.abilities = [Ability("Bargain", xp=2)]
    assert scores.effective_ability(clara, "Bargain") == 2


@pytest.mark.parametrize("ability", ["Magic Theory", "Second Sight"])
def test_no_score_in_an_ability_that_needs_experience_is_0(ability: str):
    # DE p. 157: an asterisked Ability can't be used without a score, nor a
    # Supernatural one without experience.
    clara = _character(_puissant(ability))
    assert scores.effective_ability(clara, ability) == 0
    assert scores.ability_score(clara, ability) == (0, 0)


@pytest.mark.parametrize("ability", ["Magic Theory", "Second Sight"])
def test_experience_in_an_ability_that_needs_it_counts_puissant(ability: str):
    clara = _character(_puissant(ability))
    clara.abilities = [Ability(ability, xp=1)]
    assert scores.effective_ability(clara, ability) == 2


def test_a_held_ability_at_score_0_that_needs_experience_counts_puissant():
    # A Supernatural Virtue grants its Ability at a score of 0, and the
    # character may use it: held, it has a score.
    clara = _character(_puissant("Second Sight"))
    clara.abilities = [Ability("Second Sight", xp=0, specialty="Ghosts")]
    assert scores.effective_ability(clara, "Second Sight") == 2
    assert scores.effective_ability(clara, "Second Sight", specialty="Ghosts") == 3


def test_a_master_trains_with_the_plain_score():
    # DE p. 105: Puissant doesn't count when the character teaches it.
    master = _character(_puissant("Bargain"), Bargain=3)
    assert study.training_quality(master, "Bargain") == 3 + 3


def test_puissant_and_faerie_legacy_add_together():
    goblin = VirtueFlawInstance("vf_faerie_blood", {"blood": "goblin"})
    legacy = VirtueFlawInstance("vf_faerie_legacy")
    clara = _character(goblin, legacy, _puissant("Stealth"), Stealth=2)
    assert scores.effective_ability(clara, "Stealth") == 2 + 1 + 1 + 2


def test_a_matching_specialty_adds_1():
    clara = _character(_puissant("Bargain"), Bargain=3)
    clara.abilities[0].specialty = "Cloth"
    assert scores.effective_ability(clara, "Bargain", specialty="cloth") == 6
    assert scores.effective_ability(clara, "Bargain", specialty="Horses") == 5
    assert scores.effective_ability(clara, "Bargain") == 5


def test_a_specialty_without_a_score_adds_nothing():
    assert scores.effective_ability(_character(), "Bargain", specialty="Cloth") == 0


def _magus(*virtues: VirtueFlawInstance, **arts: int) -> Character:
    magus = Character(id="m", name="Magus", type="magus")
    for art, level in arts.items():
        magus.arts[art] = ArtScore(xp=art_xp(level))
    magus.virtues_flaws = list(virtues)
    return magus


def test_an_art_adds_puissant_even_at_score_0():
    puissant = VirtueFlawInstance("vf_puissant_art", {"art": "ignem"})
    assert scores.effective_art(_magus(puissant, ignem=5), "Ignem") == 8
    assert scores.effective_art(_magus(puissant), "Ignem") == 3
    assert scores.effective_art(_magus(puissant, creo=5), "Creo") == 5


def test_score_words_show_the_bonus_as_the_sheet_does():
    assert scores.score_words(3, 2) == "3+2"
    assert scores.score_words(3, 0) == "3"
    assert scores.score_words(3, -1) == "3-1"


def test_an_ability_line_shows_x_plus_y_and_counts_the_bonus():
    clara = _character(_puissant("Bargain"), Bargain=3)
    assert scores.ability_line(clara, "Bargain", "DE p. 1") == Line(
        "Bargain 3+2", amount=5, source="DE p. 1"
    )
    plain = _character(Bargain=3)
    assert scores.ability_line(plain, "Bargain", "DE p. 1") == Line(
        "Bargain", amount=3, source="DE p. 1"
    )


def test_learned_level_is_the_plain_score():
    clara = _character(_puissant("Bargain"), Bargain=3)
    assert scores.learned_level(clara, "Bargain") == 3
    assert scores.learned_level(clara, "Charm") == 0
    # The old name stays, for the totals still to move.
    assert scores.ability_level(clara, "Bargain") == 3
