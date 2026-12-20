"""Penetration and Magic Resistance, each as its book states it."""

from __future__ import annotations

from typing import Any

from ars_magica_manager.models import (
    Background,
    Character,
    Combatant,
    Creature,
    KnownSpell,
    MasteryAbility,
    Saga,
    Spell,
)
from ars_magica_manager.rules import (
    divine_state,
    magic_combat,
    penetration,
    realms,
    roll_engine,
    table_cast,
    virtue_states,
)
from ars_magica_manager.rules.fight import CREATURE_RESISTANCE, Bearer
from ars_magica_manager.rules.penetration import SYMPATHIES
from ars_magica_manager.rules.roll_engine import RollContext

from .cases import Case, Dice, magus, table, vf

SAGA = Saga(id="s", name="S", current_year=1220)
HOURS = "Hours or days"
HOROSCOPE = "Target's nativity horoscope"
SIGNATURE = "Target's signature"
SYMBOL = "Symbolic representation"


def _sympathy(name: str) -> penetration.Sympathy:
    return next(s for s in SYMPATHIES if s.name == name)


def _bonus(penetration_score: int, terms: dict[str, Any]) -> int:
    caster = magus(abilities={"Penetration": penetration_score})
    return int(penetration.penetration_bonus(caster, **terms).total)


def _person(
    *virtues: str,
    faith: int = 0,
    rank: str = "",
    relic: int = 0,
    year_born: int | None = None,
) -> Character:
    """Someone with no Arts: their resistance is faith, office or might."""
    return Character(
        id="p",
        name="Person",
        type="companion",
        background=Background(
            true_faith_score=faith,
            church_rank=rank,
            relic_faith=relic,
            year_born=year_born,
        ),
        virtues_flaws=[vf(v) for v in virtues],
    )


# -- Penetration --


def test_penetration_total_is_casting_total_plus_bonus_less_level() -> None:
    """DE p. 215: 30 + 4 - 20."""
    assert penetration.penetration_total(30, 4, 20) == 14


PENETRATION_BONUSES = [
    Case(
        "the book's example multiplies Penetration and Mastery",
        "DE p. 220, p. 226",
        (3, {"specialty": True, "mastery": 2, "arcane_connection": HOURS}),
        12,
    ),
    Case("a specialty adds 1", "DE p. 157", (3, {"specialty": True}), 4),
    Case(
        "no Penetration is still none",
        "DE p. 219",
        (0, {"arcane_connection": "Indefinitely"}),
        0,
    ),
    Case(
        "an hours-or-days connection doubles",
        "DE p. 219",
        (1, {"arcane_connection": HOURS}),
        2,
    ),
    Case(
        "a weeks-or-months connection trebles",
        "DE p. 219",
        (1, {"arcane_connection": "Weeks or months"}),
        3,
    ),
    Case(
        "a years-or-decades connection multiplies by 4",
        "DE p. 219",
        (1, {"arcane_connection": "Years or decades"}),
        4,
    ),
    Case(
        "a lasting connection multiplies by 5",
        "DE p. 219",
        (1, {"arcane_connection": "Indefinitely"}),
        5,
    ),
    Case(
        "a sympathy alone multiplies by 1 more",
        "DE p. 219",
        (1, {"sympathies": [_sympathy(HOROSCOPE)]}),
        1,
    ),
    *(
        Case(
            f"{s.name} adds 1 to the multiplier",
            "DE p. 220",
            (1, {"arcane_connection": HOURS, "sympathies": [s]}),
            3,
        )
        for s in SYMPATHIES
        if s.bonus == 1
    ),
    *(
        Case(
            f"{name} adds 2 to the multiplier",
            "DE p. 220",
            (1, {"arcane_connection": HOURS, "sympathies": [_sympathy(name)]}),
            4,
        )
        for name in (HOROSCOPE, SYMBOL)
    ),
    Case(
        "sympathies add together",
        "DE p. 219",
        (
            1,
            {
                "arcane_connection": "Indefinitely",
                "sympathies": [
                    _sympathy(SIGNATURE),
                    _sympathy(HOROSCOPE),
                    _sympathy(SYMBOL),
                ],
            },
        ),
        10,
    ),
    Case(
        "a Secret Name voids the name's sympathy",
        "DE p. 235",
        (
            1,
            {
                "arcane_connection": HOURS,
                "sympathies": [_sympathy(SIGNATURE)],
                "target": _person("vf_secret_name"),
            },
        ),
        2,
    ),
]


@table(PENETRATION_BONUSES)
def test_penetration_bonus(case: Case) -> None:
    score, terms = case.inputs
    assert _bonus(score, terms) == case.expected


def test_penetration_mastery_adds_the_mastery_score() -> None:
    """DE p. 226: Mastery 2 adds 2."""
    known = KnownSpell(
        "s", mastery_score=2, mastery_abilities=[MasteryAbility("Penetration")]
    )
    assert magic_combat.penetration_mastery(known) == 2


WEAK_MAGIC = [
    Case("a positive total is halved", "DE p. 152", (25, 0, 10), 7),
    Case("a negative total is left", "DE p. 152", (5, 0, 10), -5),
]


@table(WEAK_MAGIC)
def test_weak_magic_halves_a_positive_penetration_total(case: Case) -> None:
    casting_total, bonus, level = case.inputs
    caster = magus("vf_weak_magic")
    assert (
        penetration.penetration_total(casting_total, bonus, level, caster)
        == case.expected
    )


PENETRATES = [
    Case("equal is resisted", "DE p. 215", (10, 10), False),
    Case("one more penetrates", "DE p. 215", (11, 10), True),
]


@table(PENETRATES)
def test_penetration_must_beat_resistance(case: Case) -> None:
    assert penetration.penetrates(*case.inputs) is case.expected


OWN_RESISTANCE = [
    Case("a Touch spell is resisted", "DE p. 221", "Touch", False),
    Case("a Personal spell is not", "DE p. 221", "Personal", True),
]


@table(OWN_RESISTANCE)
def test_only_a_personal_spell_skips_its_casters_resistance(case: Case) -> None:
    caster = magus()
    assert penetration.personal_on_caster(case.inputs, caster, caster) is case.expected


def test_a_foreign_spell_inside_an_aegis_loses_half_its_level() -> None:
    """DE pp. 370-371: an Aegis of level 30 takes 15."""
    assert penetration.aegis_penalty(30) == -15


def _at_resistant_foe(*, aimed: bool) -> table_cast.Cast:
    caster = magus(abilities={"Finesse": 3})
    c = table_cast.spontaneous(
        caster,
        "Creo",
        "Ignem",
        4,
        fatiguing=False,
        aura=0,
        aura_realm=realms.HERMETIC,
        target=table_cast.Target("Foe", resistance=50),
        aimed=aimed,
    )
    return table_cast.cast(None, c, Dice())


def test_an_aimed_spell_needs_no_penetration() -> None:
    """DE p. 223; HoH: Societates p. 30: Magic Resistance doesn't stop an
    aimed spell that hits; the same spell unaimed is resisted."""
    assert _at_resistant_foe(aimed=True).took_effect
    assert not _at_resistant_foe(aimed=False).took_effect


# -- a magus's Magic Resistance --

MAGUS_RESISTANCE = [
    Case(
        "the Form counts without Parma",
        "DE p. 221",
        ({"arts": {"ignem": 10}}, {"parma_raised": False}),
        10,
    ),
    Case(
        "Puissant adds to the Form",
        "DE p. 105",
        (
            {"arts": {"ignem": 10}, "virtues": [vf("vf_puissant_art", art="Ignem")]},
            {"parma_raised": False},
        ),
        13,
    ),
    Case(
        "Parma adds 5 a point",
        "DE p. 221",
        ({"arts": {}, "abilities": {"Parma Magica": 3}}, {}),
        15,
    ),
    Case(
        "a shared Parma is halved",
        "DE p. 221",
        ({"arts": {}, "abilities": {"Parma Magica": 5}}, {"sharing": True}),
        10,
    ),
    Case(
        "an apprentice has no Parma",
        "DE p. 169; Apprentices p. 61",
        (
            {
                "arts": {"ignem": 10},
                "abilities": {"Parma Magica": 3},
                "virtues": ["vf_apprentice"],
            },
            {},
        ),
        10,
    ),
    Case(
        "a Divine aura lowers it",
        "DE p. 411",
        (
            {"arts": {"ignem": 12}},
            {"parma_raised": False, "aura": 3, "aura_realm": "Divine"},
        ),
        3,
    ),
    Case(
        "Susceptibility to Infernal Power halves it against the Infernal",
        "DE p. 146",
        (
            {
                "arts": {"ignem": 10},
                "abilities": {"Parma Magica": 3},
                "virtues": ["vf_susceptibility_to_infernal_power"],
            },
            {"effect_realm": "Infernal"},
        ),
        12,
    ),
    Case(
        "Magic Sensitivity takes its score",
        "DE p. 168",
        ({"arts": {"ignem": 10}, "abilities": {"Magic Sensitivity": 3}}, {}),
        7,
    ),
    Case(
        "it never drops below 0",
        "DE p. 221",
        ({"arts": {}}, {"aura": 2, "aura_realm": "Divine"}),
        0,
    ),
    Case(
        "Limited Magic Resistance leaves Parma alone",
        "DE p. 135",
        (
            {
                "arts": {"ignem": 10},
                "abilities": {"Parma Magica": 3},
                "virtues": [vf("vf_limited_magic_resistance", form="Ignem")],
            },
            {},
        ),
        15,
    ),
    Case(
        "a Flawed Parma halves it against its Form",
        "DE p. 130, p. 6",
        (
            {
                "arts": {},
                "abilities": {"Parma Magica": 3},
                "virtues": [vf("vf_flawed_parma_magica", form="Ignem")],
            },
            {},
        ),
        7,
    ),
]


@table(MAGUS_RESISTANCE)
def test_magus_magic_resistance(case: Case) -> None:
    built, terms = case.inputs
    target = magus(
        *built.get("virtues", ()), arts=built["arts"], abilities=built.get("abilities")
    )
    assert penetration.magic_resistance(target, "Ignem", **terms).total == case.expected


def test_a_lowered_parma_leaves_no_resistance() -> None:
    """DE p. 221: lowered, the magus has none; unconscious, they can't
    lower it."""
    target = magus(abilities={"Parma Magica": 3})
    assert (
        penetration.resistance(SAGA, target, "Ignem", 0, realms.HERMETIC, lowered=True)
        is None
    )
    target.fatigue_level = "unconscious"
    assert table_cast.why_not_lowered(target) == table_cast.UNCONSCIOUS_CAN_T_LOWER


def test_resistances_from_different_sources_dont_add() -> None:
    """DE p. 55: Parma and Form 25 with True Faith's 10 is 25."""
    target = magus(
        arts={"ignem": 10},
        abilities={"Parma Magica": 3},
        background=Background(true_faith_score=1),
    )
    assert penetration.resistance(SAGA, target, "Ignem", 0, realms.HERMETIC) == 25


def test_magic_resistance_mastery_doubles_resistance_to_that_spell() -> None:
    """DE p. 225; HoH: Societates p. 26: resistance 20 is 40 against the
    spell mastered with Magic Resistance."""
    spell = Spell("s", "Pilum", "Creo", "Ignem", level=20, range="Voice")
    caster = magus()
    target = magus(
        spells_known=[
            KnownSpell(
                "s",
                mastery_score=1,
                mastery_abilities=[MasteryAbility("Magic Resistance")],
            )
        ]
    )
    foe = table_cast.Target("Foe", resistance=20, character=target)
    assert table_cast.resisted(caster, spell, "Pilum", foe, 40, [])
    assert not table_cast.resisted(caster, spell, "Pilum", foe, 41, [])


# -- resistance from faith, office, relic and might --


def _divine_form(faith: int, warping: int) -> Character:
    person = _person(faith=faith)
    person.aging.warping_score = warping
    divine_state.set_path(person, divine_state.CONTEMPLATIVE)
    divine_state.note_ascent(person)
    return person


def _withdrawn(rank: str) -> Character:
    person = _person(rank=rank)
    divine_state.set_aura_withdrawn(person, True)
    return person


def _with_angel(faith: int = 0) -> Character:
    person = _person("vf_guardian_angel", faith=faith)
    virtue_states.enter(person, "vf_guardian_angel")
    return person


FAITH_RESISTANCE = [
    Case("True Faith gives 10 a point", "DE p. 419", _person(faith=2), 20),
    Case(
        "a Guardian Angel adds 15 while present",
        "DE p. 84",
        _with_angel(faith=1),
        25,
    ),
    Case(
        "a withdrawn Guardian Angel adds nothing",
        "DE p. 84",
        _person("vf_guardian_angel", faith=1),
        10,
    ),
    Case("a divine form adds Warping", "RoP: Divine p. 65", _divine_form(1, 3), 13),
    Case("a relic gives 10 a point", "DE p. 419", _person(relic=2), 20),
    Case(
        "office and relic add",
        "DE p. 420",
        _person(rank="Archbishop", relic=2),
        30,
    ),
    Case(
        "a withdrawn aura leaves none", "DE p. 74, p. 420", _withdrawn("Archbishop"), 0
    ),
    Case(
        "Strong Angelic Heritage grows with age",
        "DE p. 109, p. 6",
        _person("vf_strong_angelic_heritage", year_born=1161),
        2,
    ),
]


@table(FAITH_RESISTANCE)
def test_faith_magic_resistance(case: Case) -> None:
    assert penetration.faith_magic_resistance(case.inputs, SAGA) == case.expected


OFFICES = [
    *(
        Case(rank, "DE p. 420", rank, 10)
        for rank in ("Archbishop", "King (crowned)", "Queen (a crowned king's wife)")
    ),
    Case("Legatus missus", "DE p. 420", "Legatus missus", 15),
    Case(
        "Cardinal or legatus a latere",
        "DE p. 420",
        "Cardinal or legatus a latere",
        20,
    ),
    Case("Pope", "DE p. 420", "Pope", 25),
    *(
        Case(rank, "RoP: Divine p. 43", rank, resistance)
        for rank, resistance in (
            ("Greek patriarch", 20),
            ("Head of another eastern church", 25),
            ("Caliph or Shi'i imam", 25),
            ("Chief qadi or mufti", 20),
            ("Senior qadi or mufti", 10),
            ("Sultan (invested)", 10),
            ("Exilarch", 25),
            ("Chief rabbi", 20),
            ("Senior rabbi", 10),
        )
    ),
]


@table(OFFICES)
def test_office_magic_resistance(case: Case) -> None:
    assert penetration.office_resistance(_person(rank=case.inputs)) == case.expected


def test_the_dominion_option_protects_the_faithful() -> None:
    """DE p. 524: 5 x a Dominion aura of 3."""
    saga = Saga(id="s", name="S", rule_options={"dominion_magic_resistance": True})
    assert penetration.faith_magic_resistance(_person(), saga, dominion_aura=3) == 15


def test_a_blank_religion_counts_as_faithful() -> None:
    """DE p. 524: the book names Christians, Jews and Muslims; a blank
    religion counting with them is the app's reading."""
    assert penetration.faithful(_person())


def test_a_creatures_resistance_is_its_might_with_the_aura() -> None:
    """DE p. 412: Faerie Might 20 in a Divine aura of 2."""
    fae = Creature("f", "Fae", realm="Faerie", might=20)
    context = RollContext[Bearer](roller=Combatant("Fae"), aura=2, aura_realm="Divine")
    assert roll_engine.run(CREATURE_RESISTANCE, context, fae).total == 12
