"""A botched casting in a fight: the Casting Total is 0 (DE pp. 213, 227),
read against the level as any total for whether the spell is cast and its
Fatigue (DE p. 213), and the storyguide decides what the spell does, as at
the table."""

import random

from ars_magica_manager import catalog, roll_record
from ars_magica_manager.models import (
    ArtScore,
    Character,
    Combatant,
    Fight,
    FightSide,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import casting_virtues
from ars_magica_manager.rules import fight as rules


class Scripted(random.Random):
    """A d10 that throws the faces given, in order (then 5s)."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args, **kwargs):  # type: ignore[override]
        return self.faces.pop(0) if self.faces else 5


#: Initiative 5 and 2; the casting die 0; its one botch die 0.
BOTCHED = (5, 2, 0, 0)


def _spell(name: str) -> str:
    found = catalog.find_spell_by_name(Saga(id="x", name="x"), name)
    assert found is not None
    return found.id


def _in_a_fight() -> tuple[Saga, Fight, Character]:
    """Marcus (Creo and Ignem 10) against a Giant, in no aura."""
    magus = Character(id="m", name="Marcus", type="magus")
    magus.arts = {"creo": ArtScore(xp=55), "ignem": ArtScore(xp=55)}
    fight = Fight(
        "Below the Mäuseturm",
        sides=[
            FightSide(
                "Ours", combatants=[Combatant("Marcus", "character", "m", id="marcus")]
            ),
            FightSide("Theirs", combatants=[Combatant("Giant", id="giant")]),
        ],
    )
    return Saga(id="s", name="S", fights=[fight], characters=[magus]), fight, magus


def test_a_botched_formulaic_spell_more_than_10_short_fails_for_a_fatigue_level() -> (
    None
):
    # Pilum of Fire is level 20: a total of 0 is 20 short, so it fails and
    # the magus still loses a Fatigue level (DE p. 213).
    saga, fight, magus = _in_a_fight()
    blow = rules.Blow(rules.CAST, "giant", spell=_spell("Pilum of Fire"))

    played = rules.play(saga, fight, blow, Scripted(*BOTCHED))

    assert played.text == (f"Marcus fails to cast Pilum of Fire. {roll_record.BOTCHED}")
    assert magus.fatigue_level == "winded"
    assert not any(line.startswith("Penetration") for line in played.lines)


def test_a_botched_formulaic_spell_within_10_still_goes_off_as_the_storyguide_says() -> (
    None
):
    # Palm of Flame is level 5: a total of 0 is 5 short, so the spell goes
    # off for a Fatigue level (DE p. 213), and what it does is the
    # storyguide's: no Penetration or damage is rolled (DE p. 227).
    saga, fight, magus = _in_a_fight()
    blow = rules.Blow(rules.CAST, "giant", spell=_spell("Palm of Flame"))

    played = rules.play(saga, fight, blow, Scripted(*BOTCHED))

    assert played.text == f"Marcus casts Palm of Flame. {roll_record.BOTCHED}"
    assert magus.fatigue_level == "winded"
    assert not any(line.startswith("Penetration") for line in played.lines)
    assert not played.pending and not played.applied


def test_a_formulaic_spell_more_than_10_short_without_a_botch_still_costs_fatigue() -> (
    None
):
    # Creo and Ignem 3 each: score 6 + stress die 2 = 8, 12 short of Pilum
    # of Fire's level 20, so it fails and the magus still loses a Fatigue
    # level (DE p. 213).
    saga, fight, magus = _in_a_fight()
    magus.arts = {"creo": ArtScore(xp=6), "ignem": ArtScore(xp=6)}
    blow = rules.Blow(rules.CAST, "giant", spell=_spell("Pilum of Fire"))

    played = rules.play(saga, fight, blow, Scripted(5, 2, 2))

    assert played.text == "Marcus fails to cast Pilum of Fire."
    assert magus.fatigue_level == "winded"


def test_a_botched_spells_fatigue_takes_the_casters_virtues_and_flaws() -> None:
    # Enfeebled doubles the Fatigue a spell costs (DE p. 127), as at the
    # table: Pilum of Fire botched and failed costs two levels.
    saga, fight, magus = _in_a_fight()
    magus.virtues_flaws.append(VirtueFlawInstance(vf_id="vf_enfeebled"))
    blow = rules.Blow(rules.CAST, "giant", spell=_spell("Pilum of Fire"))

    rules.play(saga, fight, blow, Scripted(*BOTCHED))

    assert magus.fatigue_level == "weary"


def test_a_botched_spell_that_goes_off_still_counts_its_caster_as_an_attacker() -> None:
    saga, fight, _magus = _in_a_fight()
    blow = rules.Blow(rules.CAST, "giant", spell=_spell("Palm of Flame"))

    rules.play(saga, fight, blow, Scripted(*BOTCHED))

    assert fight.attacked_by["giant"] == ["marcus"]


def test_a_life_linked_botch_pays_the_shortfall_and_the_spell_fails() -> None:
    # DE p. 116: with Life-Linked Spontaneous Magic a botch's total of 0
    # still costs a Fatigue level for each 5 short, and the spell fails.
    # Level 20: 1 for casting and 4 for the shortfall, so unconscious.
    saga, fight, magus = _in_a_fight()
    magus.virtues_flaws.append(VirtueFlawInstance(vf_id=casting_virtues.LIFE_LINKED))
    blow = rules.Blow(
        rules.CAST, "giant", spell=rules.SPONTANEOUS, arts="Creo Ignem", level=20
    )

    played = rules.play(saga, fight, blow, Scripted(*BOTCHED))

    assert played.text == (
        f"Marcus's spell falls short of level 20 (0). {roll_record.BOTCHED}"
    )
    assert magus.fatigue_level == "unconscious"


def test_a_botched_fatiguing_spontaneous_spell_spends_its_fatigue_level() -> None:
    # A fatiguing spontaneous spell costs a Fatigue level however it goes
    # (DE p. 214); a total of 0 falls short of level 10, so it fails.
    saga, fight, magus = _in_a_fight()
    blow = rules.Blow(
        rules.CAST, "giant", spell=rules.SPONTANEOUS, arts="Creo Ignem", level=10
    )

    played = rules.play(saga, fight, blow, Scripted(*BOTCHED))

    assert played.text == (
        f"Marcus's spell falls short of level 10 (0). {roll_record.BOTCHED}"
    )
    assert magus.fatigue_level == "winded"
    assert "Casting Total 0; a Fatigue level spent" in played.lines
