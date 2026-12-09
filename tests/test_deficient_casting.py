"""A Deficient Art halves the Casting Total after the die, wherever it is
rolled or foretold (DE p. 125: all totals including the Art are halved;
Through the Aegis p. 78: the halving comes after the die roll)."""

import random

from ars_magica_manager.casting_text import (
    known_spell_casting_lines,
    tablet_casting_line,
)
from ars_magica_manager.fights import casting_odds_line
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Character,
    Characteristics,
    Combatant,
    Covenant,
    Fight,
    FightSide,
    KnownSpell,
    Saga,
    Spell,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import casting
from ars_magica_manager.rules import fight as rules
from ars_magica_manager.rules.xp import art_xp


class Scripted(random.Random):
    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args, **kwargs):  # type: ignore[override]
        return self.faces.pop(0) if self.faces else 5


def _deficient_perdo() -> Character:
    """Perdo 4, Corpus 10, Stamina +1, Deficient Perdo: PeCo score 15."""
    return Character(
        id="m",
        name="Marcus",
        type="magus",
        covenant_id="c",
        characteristics=Characteristics(stamina=1),
        arts={"perdo": ArtScore(xp=art_xp(4)), "corpus": ArtScore(xp=art_xp(10))},
        virtues_flaws=[
            VirtueFlawInstance("vf_deficient_technique", params={"technique": "Perdo"})
        ],
        spells_known=[KnownSpell("wound")],
    )


WOUND = Spell("wound", "The Wound That Weeps", "Perdo", "Corpus", level=15)


def _saga(magus: Character) -> Saga:
    fight = Fight(
        "Test",
        sides=[
            FightSide(
                "Ours",
                combatants=[Combatant("Marcus", "character", "m", id="marcus")],
            ),
            FightSide(
                "Theirs", combatants=[Combatant("Brigand", id="brigand", soak=0)]
            ),
        ],
    )
    return Saga(
        id="s",
        name="S",
        covenants=[Covenant(id="c", saga_id="s", name="Keep")],
        characters=[magus],
        spells=[WOUND],
        fights=[fight],
    )


def test_the_die_needed_is_found_through_the_casting_total():
    score = casting.spell_casting_score(_deficient_perdo(), WOUND)
    assert score.total == 15
    assert casting.die_needed(score, 15) == 15  # (15 + 15) / 2
    assert casting.die_needed(score, 5) == 0  # already there
    plain = casting.spell_casting_score(
        Character(id="p", name="P", type="magus"), WOUND
    )
    assert casting.die_needed(plain, 15) == 15 - int(plain.total)


def test_a_formulaic_spell_cast_in_a_fight_is_halved_after_the_die():
    magus = _deficient_perdo()
    saga = _saga(magus)
    blow = rules.Blow(rules.CAST, "brigand", spell="wound")
    # Marcus's Initiative die 7 against the Brigand's 6: no tie to re-roll.
    played = rules.play(saga, saga.fights[0], blow, Scripted(7, *[6] * 9))
    line = next(x for x in played.lines if x.startswith("Casting Total"))
    # (15 + 6) / 2, rounded down.
    assert line == "Casting Total (15 + stress die 6) × 1/2 = 10"


def _spontaneous(*, fatiguing: bool) -> rules.Blow:
    return rules.Blow(
        rules.CAST,
        "brigand",
        spell=rules.SPONTANEOUS,
        arts="Perdo Corpus",
        level=10,
        fatiguing=fatiguing,
    )


def test_a_spontaneous_spell_cast_in_a_fight_shows_its_halving():
    magus = _deficient_perdo()
    saga = _saga(magus)
    played = rules.play(
        saga, saga.fights[0], _spontaneous(fatiguing=True), Scripted(7, *[6] * 9)
    )
    line = next(x for x in played.lines if x.startswith("Casting Total"))
    # (15 + 6) / 2 × 1/2 = 5.25, rounded down.
    assert (
        line == "Casting Total (15 + stress die 6) / 2 × 1/2 = 5; a Fatigue level spent"
    )
    saga = _saga(_deficient_perdo())
    played = rules.play(
        saga, saga.fights[0], _spontaneous(fatiguing=False), Scripted(7, *[6] * 9)
    )
    line = next(x for x in played.lines if x.startswith("Casting Total"))
    assert line == "Casting Total 15 / 5 × 1/2 = 1"


def test_the_fight_panel_names_the_halved_die_a_cast_needs():
    magus = _deficient_perdo()
    saga = _saga(magus)
    fight = saga.fights[0]
    every = rules.units(saga, fight)
    blow = rules.Blow(rules.CAST, "brigand", spell="wound")
    odds = rules.spell_odds(saga, fight, every["marcus"], every["brigand"], blow)
    assert odds is not None
    assert casting_odds_line(odds) == (
        "(Casting Score +15 (aura included) + stress die) × 1/2 against level 15: "
        "a die of 15+ casts it."
    )
    spont = _spontaneous(fatiguing=True)
    odds = rules.spell_odds(saga, fight, every["marcus"], every["brigand"], spont)
    assert odds is not None
    # Without Fatigue 15 / 5 × 1/2 = 1; with it (15 + d) / 2 × 1/2 >= 10: d = 25.
    assert casting_odds_line(odds) == (
        "Casting Score +15: with Fatigue, (score + stress die) / 2 × 1/2 must "
        "reach 10, a die of 25+; without, 1."
    ), casting_odds_line(odds)


def test_a_casting_tablet_needs_the_halved_die():
    magus = _deficient_perdo()
    magus.abilities = [
        Ability(name="Artes Liberales", category="Academic", xp=5),
        Ability(name="Latin", category="Academic", xp=75),
    ]
    line = tablet_casting_line(_saga(magus), magus, WOUND)
    first = line.split("; ")[1]
    # A tablet's score differs from the spell's, so check through the rule.
    found = casting.tablet_casting_score(magus, WOUND, aura=0, aura_realm="Magic")
    need = casting.die_needed(found, 15 + casting.TABLET_BANDS[0][0])
    assert need > 15 + casting.TABLET_BANDS[0][0] - int(found.total)
    assert first.startswith(f"{need}+ "), line


def test_the_details_panel_needs_the_halved_die():
    magus = _deficient_perdo()
    lines = known_spell_casting_lines(_saga(magus), magus, magus.spells_known[0], WOUND)
    formulaic = next(x for x in lines if x.startswith("Formulaic"))
    # (15 + 15) / 2 reaches 15; 10 short, level 5, is reached on any die.
    assert formulaic.startswith(
        "Formulaic: a die of 15+ casts it without Fatigue; less still casts it"
    ), formulaic


def test_a_harder_deficient_spell_needs_a_die_for_its_fatigue_too():
    magus = _deficient_perdo()
    hard = Spell("hard", "Hard", "Perdo", "Corpus", level=25)
    saga = _saga(magus)
    saga.spells.append(hard)
    lines = known_spell_casting_lines(saga, magus, KnownSpell("hard"), hard)
    formulaic = next(x for x in lines if x.startswith("Formulaic"))
    # 2 x 25 - 15 = 35 to cast it; 2 x 15 - 15 = 15 for a Fatigue level.
    assert formulaic.startswith("Formulaic: a die of 35+ casts it; 15+ casts it"), (
        formulaic
    )


def test_a_deficient_ritual_steps_down_by_the_halved_die():
    magus = _deficient_perdo()
    ritual = Spell("rite", "Rite", "Perdo", "Corpus", level=25, ritual=True)
    saga = _saga(magus)
    saga.spells.append(ritual)
    lines = known_spell_casting_lines(saga, magus, KnownSpell("rite"), ritual)
    step = next(x for x in lines if x.startswith("Ritual"))
    # Level 25: 2 x 25 - 15 = 35; 20: 25; 15: 15.
    assert step.startswith("Ritual, stress die: 35+ for 1, 25+ for 2, 15+ for 3"), step
