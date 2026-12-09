"""Social, agent and political rolls and totals count Puissant: +2 to the
Ability whenever it is used (DE p. 105), and the line shows the score and
the bonus as "3+2"."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from ars_magica_manager import labor, selling, town_court
from ars_magica_manager.forms import acclaim, covers
from ars_magica_manager.forms import agents as agent_forms
from ars_magica_manager.models import (
    Ability,
    Agent,
    Character,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import (
    agents,
    apothecary,
    baraka,
    clergy,
    devotion,
    holy_influence,
    house_magic,
    merchants,
    sin,
    theban_customs,
)
from ars_magica_manager.rules import selling as sl
from ars_magica_manager.rules.season_work import base as sw
from ars_magica_manager.rules.xp import ability_xp


def _character(*abilities: tuple[str, int], puissant: str = "") -> Character:
    clara = Character(id="clara", name="Clara", type="companion")
    clara.abilities = [Ability(name, xp=ability_xp(level)) for name, level in abilities]
    if puissant:
        clara.virtues_flaws = [
            VirtueFlawInstance("vf_puissant_ability", {"ability": puissant})
        ]
    return clara


Total = Callable[[Character], float]

#: (the Ability, the total, how many times Puissant's 2 counts in it).
TOTALS: list[tuple[str, Total, int]] = [
    ("Leadership", sin.influence_total, 1),
    ("Leadership", lambda c: apothecary.most_assistants(c, saga=None), 1),
    ("Leadership", lambda c: sum(n for _, n in devotion.threat_parts(c, ())), 1),
    ("Leadership", lambda c: agents.character_max_agents(c, saga=None), 2),
    ("Leadership", lambda c: acclaim.folio_bonus(c, {}), 1),
    ("Leadership", merchants.talent_points, 0),
    ("Intrigue", merchants.smuggling_season, 0),
    ("Intrigue", merchants.government_points, 0),
    (
        "Craft: Smith",
        lambda c: merchants.season_labor(c, "Craft: Smith", "dexterity"),
        0,
    ),
    ("Bargain", sl.bargain_total, 1),
    ("Charm", lambda c: baraka.asking(c).total, 1),
    (
        "Charm",
        lambda c: devotion.petition(c, "Saint Jude", devotion.Situation()).total,
        1,
    ),
    ("Charm", lambda c: theban_customs.oath_total(c, False)[0], 1),
    ("Concentration", theban_customs.emergency_total, 1),
    ("Dominion Lore", holy_influence.aid_total, 1),
    (
        "Dominion Lore",
        lambda c: (
            theban_customs.letter(c, theban_customs.READ, "Dominion Lore", 0).total
        ),
        1,
    ),
    ("Guile", lambda c: house_magic.disguise_total(c).total, 1),
    ("Guile", lambda c: house_magic.deceive_total(c).total, 1),
    ("Folk Ken", lambda c: house_magic.see_through_total(c).total, 1),
    ("Persona", lambda c: house_magic.persona_total(c).total, 1),
    ("Church Lore", clergy.church_lore, 1),
    ("Civil and Canon Law", lambda c: clergy.score_in(c, "Civil and Canon Law"), 1),
    (
        "Civil and Canon Law",
        lambda c: sum(n for _, n in clergy.argument_terms(c, "Civil and Canon Law")),
        1,
    ),
    (
        "Artes Liberales",
        lambda c: acclaim.folio_bonus(c, {"style": acclaim.CRAFTY}),
        1,
    ),
]


@pytest.mark.parametrize(("ability", "total", "times"), TOTALS)
def test_each_total_counts_puissant(ability: str, total: Total, times: int):
    plain = _character((ability, 3))
    puissant = _character((ability, 3), puissant=ability)
    # 0 marks a total the Wealth Multiplier multiplies.
    times = times or sw.multiplier(puissant)
    assert total(puissant) - total(plain) == 2 * times


def test_puissant_in_another_ability_adds_nothing():
    clara = _character(("Charm", 3), puissant="Leadership")
    assert theban_customs.oath_total(clara, False)[0] == 3


# -- best-of picks: the effective value chooses --


def test_a_persuasion_picks_the_best_ability_with_puissant():
    clara = _character(("Charm", 3), ("Intrigue", 4), puissant="Charm")
    total, words = agent_forms.persuasion(clara, Agent(name="Hugo"))
    assert total == 5 and "Charm 3+2" in words
    asked = agent_forms.task_fields(clara, Agent(name="Hugo"))[0]
    assert asked.value == "Charm"
    assert ("Charm 3+2", "Charm") in (asked.options or [])


def test_the_agent_limit_takes_the_better_of_intrigue_and_leadership_with_puissant():
    clara = _character(("Intrigue", 3), ("Leadership", 4), puissant="Intrigue")
    assert agents.character_max_agents(clara, saga=None) == 2 * 5
    assert "Intrigue 3+2 - Gift" in agent_forms.header(clara, saga=None)


def test_the_agent_limit_shows_both_abilities_on_a_tie():
    clara = _character(("Intrigue", 3), ("Leadership", 5), puissant="Intrigue")
    assert "Intrigue 3+2 or Leadership 5 - Gift" in agent_forms.header(clara, saga=None)


def test_the_folio_argument_counts_puissant_only_in_its_own_style():
    clara = _character(("Leadership", 3), ("Artes Liberales", 3), puissant="Leadership")
    plain = _character(("Leadership", 3), ("Artes Liberales", 3))
    crafty = {"style": acclaim.CRAFTY}
    assert acclaim.folio_bonus(clara, crafty) == acclaim.folio_bonus(plain, crafty)


def test_church_exam_terms_write_the_score_and_the_bonus():
    clara = _character((clergy.CANON_LAW, 3), puissant=clergy.CANON_LAW)
    terms = clergy.exam_terms(clara, clergy.BY_NAME["Deacon"])
    assert (terms.score, terms.shown) == (5, "3+2")


def test_church_exam_words_follow_the_church_lore_name_that_counts():
    clara = _character(
        ("Organization Lore: Church", 4),
        ("Church Lore", 3),
        puissant="Church Lore",
    )
    terms = clergy.exam_terms(clara, clergy.BY_NAME["Priest"])
    assert (terms.score, terms.shown) == (5, "3+2")


def test_church_lore_under_either_name_counts_puissant():
    clara = _character(
        ("Organization Lore: Church", 4), ("Church Lore", 3), puissant="Church Lore"
    )
    assert clergy.church_lore(clara) == 5


def test_puissant_with_no_score_counts_in_a_social_roll():
    # DE p. 157: Charm can be tried with no score, as if 0.
    clara = _character(puissant="Charm")
    assert theban_customs.oath_total(clara, False)[0] == 2


# -- the lines show "X+Y" --


def test_the_lines_show_the_score_and_the_bonus():
    clara = _character(("Charm", 3), ("Bargain", 3), puissant="Charm")
    assert "+ Charm 3+2" in baraka.asking(clara).terms
    assert "+ Charm 3+2" in theban_customs.oath_total(clara, False)[1]
    petition = devotion.petition(clara, "Saint Jude", devotion.Situation())
    assert "+ Charm 3+2" in petition.terms
    plain = selling.sell_fields(clara)[0].value
    assert "Bargain 3 =" in str(plain)


def test_selling_shows_bargain_with_puissant():
    clara = _character(("Bargain", 3), puissant="Bargain")
    assert "Bargain 3+2 = 5" in str(selling.sell_fields(clara)[0].value)


def test_the_court_plea_counts_puissant_in_the_law():
    clara = _character(
        ("Civil and Canon Law", 3),
        ("Artes Liberales", 2),
        puissant="Civil and Canon Law",
    )
    saga = Saga(id="t", name="T", characters=[clara], current_year=1220)
    plea = town_court.plea(saga, {"arguer": "clara", "law": "civil"})
    assert plea.total == 5
    assert "+ Civil and Canon Law 3+2" in plea.terms
    assert plea.logic == "2"


def test_the_court_weighs_logic_with_puissant_artes_liberales():
    clara = _character(
        ("Civil and Canon Law", 3), ("Artes Liberales", 2), puissant="Artes Liberales"
    )
    saga = Saga(id="t", name="T", characters=[clara], current_year=1220)
    assert town_court.plea(saga, {"arguer": "clara", "law": "civil"}).logic == "2+2"


def test_a_party_caps_pounds_at_intrigue_with_puissant():
    clara = _character(("Intrigue", 3), ("Carousing", 2), puissant="Intrigue")
    clara.silver = 10
    saga = Saga(id="t", name="T", characters=[clara], current_year=1220)
    values = {"kind": "party", "party_trait": "communication", "theme": "Carousing"}
    found = labor.outcome(saga, clara, {**values, "pounds": 6}, (5, False, "5"))
    # 5 + 0 + 2 + 5 pounds counted (at most Intrigue 3+2) = 12.
    assert "Intrigue 3+2" in found.lines[0]
    assert "= 12" in found.lines[0]


def test_the_personae_line_counts_puissant():
    clara = _character(("Persona", 2), puissant="Persona")
    assert covers.personae_line(clara, saga=None).startswith("Persona 2+2:")
