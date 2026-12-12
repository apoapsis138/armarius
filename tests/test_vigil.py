"""Wizard's Vigil's rules: magi casting a Ritual together (DE pp. 98, 263,
369, 370, 390; Errata p. 36)."""

from __future__ import annotations

import random

from ars_magica_manager.models import (
    ArtScore,
    Character,
    Characteristics,
    Familiar,
    KnownSpell,
    Saga,
    Spell,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import realms, rituals, vigil
from ars_magica_manager.rules.casting_virtues import MERCURIAN
from ars_magica_manager.rules.xp import art_xp


class _Dice(random.Random):
    """A Random whose d10s come out as given."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        return self.faces.pop(0) if self.faces else 5


VIGIL = Spell("vigil20", "Wizard's Vigil (20)", "Muto", "Vim", level=20)
VIGIL_UNSET = Spell("spell_wizard_s_vigil", "Wizard's Vigil", "Muto", "Vim")
WALL = Spell("wall", "The Stone Wall", "Creo", "Terram", level=30, ritual=True)


def _magus(id_: str, *, vigil_id: str = "vigil20", mastery: int = 0) -> Character:
    return Character(
        id=id_,
        name=id_.title(),
        type="magus",
        characteristics=Characteristics(stamina=1),
        arts={"muto": ArtScore(xp=art_xp(10)), "vim": ArtScore(xp=art_xp(10))},
        spells_known=[KnownSpell(vigil_id, mastery_score=mastery)],
    )


def _saga(*magi: Character) -> Saga:
    return Saga(
        id="s", name="S", characters=list(magi), spells=[VIGIL, VIGIL_UNSET, WALL]
    )


def test_a_magus_knows_wizard_s_vigil_by_its_name_whatever_its_level():
    ada, bero = _magus("ada"), _magus("bero", vigil_id="spell_wizard_s_vigil")
    saga = _saga(ada, bero)
    found = vigil.vigil_known(saga, ada)
    assert found is not None and found[1].level == 20
    unset = vigil.vigil_known(saga, bero)
    assert unset is not None and unset[1].level is None
    assert vigil.vigil_known(saga, Character(id="x", name="X", type="magus")) is None


def test_a_vigil_known_at_a_level_wins_over_one_with_none():
    ada = _magus("ada", vigil_id="spell_wizard_s_vigil")
    ada.spells_known.append(KnownSpell("vigil20"))
    found = vigil.vigil_known(_saga(ada), ada)
    assert found is not None and found[1].level == 20


def test_twice_the_ritual_s_level_is_what_the_vigils_need():
    assert vigil.needed(30) == 60


def test_a_tablet_vigil_short_of_its_target_warps_by_the_spell_s_magnitude():
    # Level 100 shared by two: a target of 50. A total of 6 fails it far
    # short, and the tablet's Warping is the spell's magnitude, 20, not the
    # target's (DE p. 263).
    ada = _magus("ada")
    deep = Spell("deep", "Deep Ritual", "Creo", "Terram", level=100, ritual=True)
    done = rituals.cast_tablet(
        None, ada, deep, paid_pawns=10, rng=_Dice(5), level=50, members=2
    )
    assert not done.outcome.cast and done.warping == 20


def test_one_more_magus_for_every_five_levels():
    assert vigil.most_members(30) == 7
    assert vigil.most_members(34) == 7
    assert vigil.most_members(4) == 1


def test_the_target_is_the_level_shared_by_the_members_rounded_up():
    assert vigil.target(50, 5) == 10
    assert vigil.target(30, 4) == 8
    assert vigil.target(30, 1) == 30


def test_a_vigil_cast_calmly_rolls_a_simple_die_and_can_t_botch():
    ada = _magus("ada")
    saga = _saga(ada)
    known, spell = vigil.vigil_known(saga, ada) or (None, None)
    assert known is not None and spell is not None
    # Muto 10 + Vim 10 + Stamina 1 = 21; a 0 on a simple die reads as 10.
    rolled = vigil.roll(saga, ada, known, spell, rng=_Dice(0), calm=True)
    assert (rolled.total, rolled.botched, rolled.cast, rolled.fatigue) == (
        31,
        False,
        True,
        0,
    )


def test_a_mastered_vigil_cast_calmly_rolls_a_stress_die_with_no_botch_dice():
    ada = _magus("ada", mastery=1)
    saga = _saga(ada)
    known, spell = vigil.vigil_known(saga, ada) or (None, None)
    assert known is not None and spell is not None
    rolled = vigil.roll(
        saga,
        ada,
        known,
        spell,
        rng=_Dice(0, 0, 0, 0),
        calm=True,
        aura=3,
        aura_realm=realms.FAERIE,
    )
    assert rolled.die.stress and rolled.die.botch_faces == ()
    assert (rolled.total, rolled.botched) == (rolled.score, False)


def test_a_mastered_vigil_under_stress_keeps_its_botch_dice():
    ada = _magus("ada", mastery=1)
    saga = _saga(ada)
    known, spell = vigil.vigil_known(saga, ada) or (None, None)
    assert known is not None and spell is not None
    rolled = vigil.roll(
        saga,
        ada,
        known,
        spell,
        rng=_Dice(0, 0, 0, 0),
        calm=False,
        aura=3,
        aura_realm=realms.FAERIE,
    )
    assert rolled.botched and len(rolled.die.botch_faces) == 3


def test_the_familiar_s_golden_cord_takes_botch_dice_off_a_vigil():
    ada = _magus("ada")
    saga = _saga(ada)
    saga.familiars = [Familiar(id="f", name="Cat", character_id="ada", golden_cord=2)]
    known, spell = vigil.vigil_known(saga, ada) or (None, None)
    assert known is not None and spell is not None
    rolled = vigil.roll(
        saga,
        ada,
        known,
        spell,
        rng=_Dice(0, 0, 0, 0, 0),
        calm=False,
        aura=3,
        aura_realm=realms.FAERIE,
    )
    assert len(rolled.die.botch_faces) == 4 - 2


def test_a_vigil_under_stress_can_botch_and_is_not_cast():
    ada = _magus("ada")
    saga = _saga(ada)
    known, spell = vigil.vigil_known(saga, ada) or (None, None)
    assert known is not None and spell is not None
    rolled = vigil.roll(saga, ada, known, spell, rng=_Dice(0, 0), calm=False)
    assert rolled.botched and rolled.die.botches == 1 and not rolled.cast


def test_a_vigil_short_of_its_level_by_ten_or_less_is_cast_for_fatigue():
    ada = _magus("ada")
    ada.arts = {"muto": ArtScore(xp=art_xp(5)), "vim": ArtScore(xp=art_xp(5))}
    saga = _saga(ada)
    known, spell = vigil.vigil_known(saga, ada) or (None, None)
    assert known is not None and spell is not None
    # 5 + 5 + 1 + 2 = 13, seven short of 20.
    rolled = vigil.roll(saga, ada, known, spell, rng=_Dice(2), calm=True)
    assert (rolled.total, rolled.cast, rolled.fatigue) == (13, True, 1)
    # 3 + 3 + 1 + 1 = 8, twelve short: not cast, and Fatigue all the same.
    ada.arts = {"muto": ArtScore(xp=art_xp(3)), "vim": ArtScore(xp=art_xp(3))}
    worse = vigil.roll(saga, ada, known, spell, rng=_Dice(1), calm=True)
    assert (worse.cast, worse.fatigue) == (False, 1)


def test_each_vigil_cast_counts_two_magnitudes_lower_and_they_add_up():
    ada, bero = _magus("ada"), _magus("bero")
    saga = _saga(ada, bero)
    rolls = [
        vigil.roll(saga, m, *vigil.vigil_known(saga, m) or (), rng=_Dice(5), calm=True)  # type: ignore[misc]
        for m in (ada, bero)
    ]
    assert vigil.effective_level(rolls, WALL) == 20  # (20 - 10) * 2


def test_a_failed_vigil_adds_nothing():
    ada, bero = _magus("ada"), _magus("bero")
    bero.arts = {}
    saga = _saga(ada, bero)
    rolls = [
        vigil.roll(saga, m, *vigil.vigil_known(saga, m) or (), rng=_Dice(1), calm=True)  # type: ignore[misc]
        for m in (ada, bero)
    ]
    assert vigil.effective_level(rolls, WALL) == 10


def test_mercurian_magic_adds_mastery_in_the_vigil_and_in_the_ritual():
    ada = _magus("ada", mastery=2)
    ada.spells_known.append(KnownSpell("wall", mastery_score=3))
    ada.virtues_flaws = [VirtueFlawInstance(MERCURIAN)]
    bero = _magus("bero", mastery=4)  # no Virtue: Mastery adds nothing
    saga = _saga(ada, bero)
    rolls = [
        vigil.roll(saga, m, *vigil.vigil_known(saga, m) or (), rng=_Dice(9), calm=True)  # type: ignore[misc]
        for m in (ada, bero)
    ]
    assert vigil.effective_level(rolls, WALL) == 10 + 2 + 3 + 10
    assert vigil.most_effective_level(saga, [ada, bero], WALL) == 25


def test_mercurian_magic_halves_the_vis_only_when_every_member_has_it():
    ada, bero = _magus("ada"), _magus("bero")
    ada.virtues_flaws = [VirtueFlawInstance(MERCURIAN)]
    assert rituals.ritual_pawns(ada, 30) == 3
    assert rituals.ritual_pawns(ada, 30, halved=vigil.all_mercurian([ada, bero])) == 6
    bero.virtues_flaws = [VirtueFlawInstance(MERCURIAN)]
    assert rituals.ritual_pawns(ada, 30, halved=vigil.all_mercurian([ada, bero])) == 3


def test_a_botch_die_more_for_each_member_even_mastered_and_calm():
    ada = _magus("ada")
    assert rituals.botch_dice(None, ada, vis_pawns=6, mastery=2, calm=True) == 0
    assert (
        rituals.botch_dice(None, ada, vis_pawns=6, mastery=2, calm=True, members=3) == 3
    )
    alone = rituals.botch_dice(None, ada, vis_pawns=6)
    assert rituals.botch_dice(None, ada, vis_pawns=6, members=3) == alone + 3
