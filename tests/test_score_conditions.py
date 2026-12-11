"""A Condition that changes an Art or Ability counts in every roll that
uses that score while it lasts (ADR 0002's Condition amendment): the score
layer (rules.scores) carries it, so a fight, Twilight, a covenant season
and the town court count it as casting does. Season work counts only the
Conditions that last the season."""

from __future__ import annotations

import random
import re

from ars_magica_manager import casting_text, lab_texts, town_court
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Book,
    Character,
    Characteristics,
    Condition,
    Modifier,
    Possession,
    Saga,
    SeasonPlan,
    VirtueFlawInstance,
    XpAllocation,
)
from ars_magica_manager.rules import (
    activities,
    casting,
    combat,
    penetration,
    scholarship,
    scores,
    warping,
)
from ars_magica_manager.rules.xp import ability_xp, art_xp


def _on_ability(name: str, amount: int, *, duration: str = "") -> Condition:
    return Condition(
        f"{name} {amount:+d}",
        modifiers=[Modifier("ability_score_effective", amount=amount, target=name)],
        duration=duration,
    )


def _on_art(art: str, amount: int, *, duration: str = "") -> Condition:
    return Condition(
        f"{art} {amount:+d}",
        modifiers=[Modifier("art_score_effective", amount=amount, target=art)],
        duration=duration,
    )


def _magus(*abilities: Ability) -> Character:
    return Character(
        id="m",
        name="Mira",
        type="magus",
        characteristics=Characteristics(stamina=1, intelligence=2),
        arts={"creo": ArtScore(xp=art_xp(8)), "ignem": ArtScore(xp=art_xp(6))},
        abilities=list(abilities),
    )


# -- the score layer --


def test_a_held_condition_counts_in_an_arts_score() -> None:
    magus = _magus()
    assert scores.effective_art(magus, "Creo") == 8
    magus.conditions.append(_on_art("Creo", -2))
    assert scores.effective_art(magus, "Creo") == 6


def test_a_held_condition_counts_in_an_abilitys_score() -> None:
    magus = _magus(Ability("Concentration", xp=ability_xp(3)))
    magus.conditions.append(_on_ability("Concentration", 2))
    assert scores.effective_ability(magus, "Concentration") == 5


def test_a_condition_on_an_ability_that_needs_experience_and_isnt_held() -> None:
    # Magic Theory can't be used without experience (DE p. 157): a
    # Condition doesn't make it usable.
    magus = _magus()
    magus.conditions.append(_on_ability("Magic Theory", 3))
    assert scores.effective_ability(magus, "Magic Theory") == 0


def test_season_work_counts_only_conditions_that_last_the_season() -> None:
    magus = _magus()
    magus.conditions += [
        _on_art("Creo", 2, duration="Year"),
        _on_art("Creo", 5, duration="Diameter"),
    ]
    assert scores.effective_art(magus, "Creo") == 8 + 2 + 5
    assert scores.effective_art(magus, "Creo", season=True) == 8 + 2


def test_a_rolls_words_show_how_a_condition_made_its_number() -> None:
    magus = _magus(Ability("Charm", xp=ability_xp(3)))
    assert scores.ability_words(magus, "Charm") == "3"
    magus.conditions.append(_on_ability("Charm", 2))
    assert scores.ability_words(magus, "Charm") == "3 (+2 Condition)"
    magus.conditions.append(_on_ability("Charm", -3))
    assert scores.ability_words(magus, "Charm") == "3 (-1 Conditions)"


def test_a_rolls_line_names_the_condition_and_counts_it() -> None:
    magus = _magus(Ability("Charm", xp=ability_xp(3)))
    magus.virtues_flaws.append(
        VirtueFlawInstance("vf_puissant_ability", {"ability": "Charm"})
    )
    magus.conditions.append(_on_ability("Charm", 2))
    line = scores.ability_line(magus, "Charm", "DE p. 1")
    assert (line.label, line.amount) == ("Charm 3+2 (+2 Condition)", 3 + 2 + 2)


def test_a_condition_on_an_ability_without_experience_shows_nothing() -> None:
    magus = _magus()
    magus.conditions.append(_on_ability("Magic Theory", 3))
    assert scores.ability_words(magus, "Magic Theory") == "0"


# -- casting counts a Condition once --


def test_the_casting_score_counts_a_condition_once() -> None:
    magus = _magus()
    magus.conditions.append(_on_art("Ignem", 2))
    breakdown = casting.casting_score(magus, "Creo", "Ignem")
    assert int(breakdown.total) == 8 + 6 + 2 + 1
    assert [(line.label, line.amount) for line in breakdown.lines][:3] == [
        ("Creo", 8),
        ("Ignem", 6),
        ("Ignem +2", 2),
    ]


def test_learning_teaching_and_writing_read_the_level_without_a_condition() -> None:
    # They read the level the xp buys (DE p. 105), not the score in use.
    magus = _magus(Ability("Latin", xp=ability_xp(4)))
    magus.conditions.append(_on_ability("Latin", 2))
    assert scores.effective_ability(magus, "Latin") == 4 + 2
    assert scores.learned_level(magus, "Latin") == 4


def test_the_casting_grid_counts_a_condition_once_and_not_as_shared() -> None:
    magus = _magus()
    magus.conditions.append(_on_art("Creo", 2))
    text = casting_text.casting_scores_text(Saga(id="s", name="S"), magus)
    creo = next(row for row in text.splitlines() if row.startswith("Creo"))
    ignem = casting_text.FORMS.index("Ignem")
    assert int(creo[12:].split()[ignem]) == 8 + 2 + 6 + 1
    # The note on terms every cell shares leaves out the sample cell's Arts.
    assert "Creo +2" not in text
    assert "Animal +" not in text


def test_puissant_and_a_condition_on_one_art_each_count_once() -> None:
    # Puissant Art's +3 (DE p. 105) stays in the Art's line; the Condition
    # keeps a line of its own.
    magus = _magus()
    magus.virtues_flaws.append(VirtueFlawInstance("vf_puissant_art", {"art": "Ignem"}))
    magus.conditions.append(_on_art("Ignem", 2))
    breakdown = casting.casting_score(magus, "Creo", "Ignem")
    assert int(breakdown.total) == 8 + 6 + 3 + 2 + 1
    assert [(line.label, line.amount) for line in breakdown.lines][1:3] == [
        ("Ignem", 6 + 3),
        ("Ignem +2", 2),
    ]


def test_a_season_focus_line_counts_only_season_lasting_conditions() -> None:
    magus = _magus()
    magus.conditions.append(_on_art("Ignem", -3, duration="Momentary"))
    assert casting.focus_line(magus, "Creo", "Ignem", ()).amount == 6 - 3
    assert casting.focus_line(magus, "Creo", "Ignem", (), season=True).amount == 6


def test_a_condition_on_a_requisite_counts_once_in_the_lowest_art() -> None:
    magus = _magus()
    magus.arts["corpus"] = ArtScore(xp=art_xp(7))
    magus.conditions.append(_on_art("Corpus", -3))
    breakdown = casting.casting_score(magus, "Creo", "Ignem", requisites=("Corpus",))
    # Corpus 7 - 3 = 4 is lower than Ignem 6, so it stands for the Form.
    assert int(breakdown.total) == 8 + 4 + 1


# -- every roll that uses the score --


AXE = Possession(
    id="axe",
    kind="weapon",
    name="Axe",
    gear_id="weapon_axe",
    weapon_init=1,
    weapon_attack=4,
    weapon_defense=0,
    weapon_damage=6,
)


def _attack(grog: Character) -> int:
    attack = combat.combat_totals(grog, AXE).attack
    assert attack is not None
    return int(attack.total)


def test_a_fight_counts_a_condition_on_the_combat_ability() -> None:
    grog = Character(
        id="g",
        name="Grog",
        type="grog",
        characteristics=Characteristics(dexterity=2),
        abilities=[Ability("Single Weapon", xp=ability_xp(4))],
        inventory=[AXE],
    )
    before = _attack(grog)
    grog.conditions.append(_on_ability("Single Weapon", 2, duration="Diameter"))
    assert _attack(grog) == before + 2


def _resist(character: Character) -> int:
    result = warping.twilight(character, 1, 0, random.Random(7))
    note = next(n for n in result.notes if n.startswith("Avoiding Twilight"))
    found = re.match(r"Avoiding Twilight: (-?\d+)", note)
    assert found is not None
    return int(found.group(1))


def test_twilight_counts_a_condition_on_concentration() -> None:
    magus = _magus(Ability("Concentration", xp=ability_xp(2)))
    before = _resist(magus)
    magus.conditions.append(_on_ability("Concentration", 3))
    assert _resist(magus) == before + 3


def test_the_town_court_counts_a_condition_on_the_law() -> None:
    law = "Civil and Canon Law"
    arguer = Character(
        id="a",
        name="Arnau",
        type="companion",
        abilities=[Ability(law, xp=ability_xp(3))],
    )
    saga = Saga(id="s", name="S", characters=[arguer])
    before = town_court.plea(saga, {"arguer": "a", "law": "civil"}).total
    arguer.conditions.append(_on_ability(law, 2))
    assert town_court.plea(saga, {"arguer": "a", "law": "civil"}).total == before + 2


def test_magic_resistance_counts_a_condition_on_the_form_and_on_parma() -> None:
    magus = _magus(Ability("Parma Magica", xp=ability_xp(2)))
    assert penetration.magic_resistance(magus, "Ignem").total == 6 + 10
    magus.conditions += [_on_art("Ignem", 2), _on_ability("Parma Magica", 1)]
    assert penetration.magic_resistance(magus, "Ignem").total == 8 + 15


def test_an_academic_posts_season_roll_counts_a_season_lasting_condition_only() -> None:
    scholar = Character(
        id="s",
        name="Sigrid",
        type="companion",
        abilities=[Ability("Artes Liberales", xp=ability_xp(3))],
    )
    before = scholarship.post_total(scholar, "Artes Liberales", 0)
    scholar.conditions.append(_on_ability("Artes Liberales", 2, duration="Sun"))
    assert scholarship.post_total(scholar, "Artes Liberales", 0) == before
    scholar.conditions.append(_on_ability("Artes Liberales", 1, duration="Year"))
    assert scholarship.post_total(scholar, "Artes Liberales", 0) == before + 1


def test_the_lab_texts_copy_column_counts_what_the_season_counts() -> None:
    reader = Character(
        id="r",
        name="Rolf",
        type="companion",
        abilities=[Ability("Profession: Scribe", xp=ability_xp(3))],
    )
    book = Book(id="b", name="Notes", type="Lab Text", level=150)
    saga = Saga(id="s", name="S", characters=[reader], books=[book])
    before = lab_texts.copy_text(saga, reader, book)
    reader.conditions.append(
        _on_ability("Profession: Scribe", 2, duration="Concentration")
    )
    assert lab_texts.copy_text(saga, reader, book) == before


def _research_note(saga: Saga, ana: Character) -> str:
    plan = SeasonPlan(
        "ana",
        1220,
        "Spring",
        "library_research",
        allocations=[XpAllocation("ability:Philosophiae")],
    )
    notes = activities.outcome(ana, plan, saga).notes
    return next(n for n in notes if n.startswith("Research roll"))


def test_a_covenant_season_counts_a_season_lasting_condition_only() -> None:
    ana = Character(id="ana", name="Ana", type="companion")
    ana.characteristics.intelligence = 2
    ana.abilities = [Ability("Philosophiae", xp=ability_xp(3))]
    saga = Saga(id="s", name="S", characters=[ana])
    assert "= 5 + a die" in _research_note(saga, ana)
    ana.conditions.append(_on_ability("Philosophiae", 4, duration="Diameter"))
    assert "= 5 + a die" in _research_note(saga, ana)
    ana.conditions.append(_on_ability("Philosophiae", 1, duration="Year"))
    assert "= 6 + a die" in _research_note(saga, ana)
