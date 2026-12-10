"""Casting Scores, the Magical Focus, Deficient Arts and the casting
reminders, against the books.

The magus is Creo 10, Ignem 8, Stamina 2 unless a case says otherwise: a
Creo Ignem Casting Score of 20 before anything else."""

from ars_magica_manager.casting_text import casting_virtue_lines
from ars_magica_manager.models import (
    EnchantedDevice,
    Possession,
    Saga,
    ShapeMaterialBonus,
    Spell,
    Wounds,
)
from ars_magica_manager.rules import casting, casting_virtues, hybrid_magic, realms

from .cases import Case, creo_ignem, magus, table, vf

DOMINION_LORE = "Dominion Lore"

SCORES = [
    Case("the aura adds", "DE p. 213", (magus(), {"aura": 3}), 23),
    Case(
        "a requisite lower than the Form counts instead",
        "DE p. 312",
        (
            magus(arts={"creo": 10, "ignem": 15, "terram": 5}),
            {"requisites": ["Terram"]},
        ),
        17,
    ),
    Case(
        "Puissant adds to an Art of 0",
        "DE p. 105",
        (magus(vf("vf_puissant_art", art="Ignem"), arts={"creo": 10, "ignem": 0}), {}),
        15,
    ),
    Case(
        "Puissant adds 3 to its Art",
        "DE p. 105",
        (magus(vf("vf_puissant_art", art="Creo")), {}),
        23,
    ),
    Case(
        "armour's Encumbrance takes from it",
        "DE p. 213, p. 403",
        (
            magus(inventory=[Possession(id="a", kind="armor", name="Leather", load=3)]),
            {},
        ),
        18,
    ),
    Case(
        "a Medium Wound takes 3", "DE p. 404", (magus(wounds=Wounds(medium=1)), {}), 17
    ),
    Case("Weary takes 1", "DE p. 404", (magus(fatigue_level="weary"), {}), 19),
    Case("loud words add 1", "DE p. 217", (magus(), {"words": "Loud"}), 21),
    Case("firm words add nothing", "DE p. 217", (magus(), {"words": "Firm"}), 20),
    Case("quiet words take 5", "DE p. 217", (magus(), {"words": "Quiet"}), 15),
    Case("no words take 10", "DE p. 217", (magus(), {"words": "None"}), 10),
    Case(
        "exaggerated gestures add 1",
        "DE p. 217",
        (magus(), {"gestures": "Exaggerated"}),
        21,
    ),
    Case("bold gestures add nothing", "DE p. 217", (magus(), {"gestures": "Bold"}), 20),
    Case("subtle gestures take 2", "DE p. 217", (magus(), {"gestures": "Subtle"}), 18),
    Case("no gestures take 5", "DE p. 217", (magus(), {"gestures": "None"}), 15),
    Case(
        "Mute's penalty replaces quiet words'",
        "DE p. 138",
        (magus("vf_mute"), {"words": "Quiet"}),
        10,
    ),
    Case(
        "Mute with Quiet Magic",
        "DE p. 138, p. 105",
        (magus("vf_mute", "vf_quiet_magic"), {}),
        15,
    ),
    Case(
        "Quiet Magic cancels quiet words' penalty",
        "DE p. 105",
        (magus("vf_quiet_magic"), {"words": "Quiet"}),
        20,
    ),
    Case(
        "Quiet Magic leaves loud words' bonus",
        "DE p. 105",
        (magus("vf_quiet_magic"), {"words": "Loud"}),
        21,
    ),
    Case(
        "Quiet Magic halves no words' penalty",
        "DE p. 105",
        (magus("vf_quiet_magic"), {"words": "None"}),
        15,
    ),
    Case(
        "Subtle Magic cancels no gestures' penalty",
        "DE p. 110",
        (magus("vf_subtle_magic"), {"gestures": "None"}),
        20,
    ),
    Case(
        "Deft Form cancels both penalties",
        "DE p. 75",
        (
            magus(vf("vf_deft_form", form="Ignem")),
            {"words": "None", "gestures": "None"},
        ),
        20,
    ),
    Case(
        "Quiet Casting Mastery cancels no words' penalty",
        "DE p. 226",
        (magus(), {"words": "None", "mastery_abilities": {casting.QUIET_CASTING: 2}}),
        20,
    ),
    Case(
        "Still Casting Mastery cancels no gestures' penalty",
        "DE p. 226",
        (
            magus(),
            {"gestures": "None", "mastery_abilities": {casting.STILL_CASTING: 1}},
        ),
        20,
    ),
    Case(
        "Afflicted Tongue takes 2 with words",
        "DE p. 119",
        (magus("vf_afflicted_tongue"), {}),
        18,
    ),
    Case(
        "Afflicted Tongue takes 2 from a Ritual",
        "DE p. 119",
        (magus("vf_afflicted_tongue"), {"ritual": True}),
        18,
    ),
    Case(
        "Afflicted Tongue takes nothing without words",
        "DE p. 119",
        (magus("vf_afflicted_tongue"), {"words": "None"}),
        10,
    ),
    Case(
        "Method Caster adds 3 with firm words and bold gestures",
        "DE p. 98",
        (magus("vf_method_caster"), {}),
        23,
    ),
    Case(
        "Method Caster loses its bonus with loud words",
        "DE p. 98",
        (magus("vf_method_caster"), {"words": "Loud"}),
        21,
    ),
    Case(
        "Method Caster keeps its bonus in a Ritual",
        "DE p. 98",
        (magus("vf_method_caster"), {"ritual": True}),
        23,
    ),
    Case(
        "Method Caster keeps its bonus cast ceremonially",
        "DE p. 98",
        (magus("vf_method_caster"), {"ceremonial": True}),
        23,
    ),
    Case(
        "Poor Formulaic Magic takes 5 from a Formulaic spell",
        "DE p. 141",
        (magus("vf_poor_formulaic_magic"), {}),
        15,
    ),
    Case(
        "Poor Formulaic Magic spares a Ritual",
        "DE p. 141",
        (magus("vf_poor_formulaic_magic"), {"ritual": True}),
        20,
    ),
    Case(
        "Poor Formulaic Magic spares a Spontaneous spell",
        "DE p. 141",
        (magus("vf_poor_formulaic_magic"), {"spontaneous": True}),
        20,
    ),
    Case("Mastery adds its score", "DE p. 225", (magus(), {"mastery": 2}), 22),
    Case("each pawn of vis adds 2", "DE p. 216", (magus(), {"vis_pawns": 3}), 26),
    Case(
        "fast casting takes 10 and its vis",
        "DE p. 217",
        (magus(), {"fast": True, "vis_pawns": 3}),
        10,
    ),
    Case("a talisman attunement adds", "DE p. 260", (magus(), {"talisman": 4}), 24),
    Case(
        "an aura aligned with the Form adds again",
        "RoP: Magic p. 16",
        (magus(), {"aura": 4, "aura_kind": "Ignem"}),
        28,
    ),
    Case(
        "Susceptibility to Divine Power doubles the aura's penalty",
        "DE p. 146",
        (
            magus("vf_susceptibility_to_divine_power"),
            {"aura": 2, "aura_realm": "Divine"},
        ),
        8,
    ),
    Case(
        "dedicated vis adds 3 a pawn",
        "RoP: Magic p. 122",
        (magus(), {"vis_pawns": 2, "dedicated_pawns": 2}),
        28,
    ),
    Case(
        "vis sordida adds 3 a pawn",
        "RoP: Infernal p. 19",
        (magus(), {"vis_pawns": 2, "sordida_pawns": 2}),
        30,
    ),
    Case(
        "a Focus counts the lower Art again",
        "DE p. 94, p. 99",
        (magus("vf_minor_magical_focus"), {"focus": True}),
        28,
    ),
    Case(
        "a Focus counts the lowest Art with a requisite",
        "DE p. 94",
        (
            magus("vf_minor_magical_focus", arts={"creo": 10, "ignem": 15, "auram": 4}),
            {"focus": True, "requisites": ["Auram"]},
        ),
        20,
    ),
    Case(
        "a Focus counts Puissant with its Art",
        "DE p. 94, p. 105",
        (
            magus("vf_minor_magical_focus", vf("vf_puissant_art", art="Ignem")),
            {"focus": True},
        ),
        33,
    ),
]


@table(SCORES)
def test_a_creo_ignem_casting_score(case: Case) -> None:
    caster, terms = case.inputs
    assert creo_ignem(caster, **terms) == case.expected


def test_casting_requisites_chosen_count_as_the_spell_s_own() -> None:
    """DE p. 312: casting requisite Auram 4 on Cr 10 Ig 15."""
    spell = Spell(id="s", name="Spell", technique="Creo", form="Ignem", level=10)
    caster = magus(arts={"creo": 10, "ignem": 15, "auram": 4})
    score = casting.spell_casting_score(caster, spell, casting_requisites=["Auram"])
    assert score.total == 16


def test_vis_is_limited_by_the_art_score() -> None:
    """DE p. 216: Ignem 4, at most 4 pawns of Ignem vis."""
    assert casting.vis_limit(magus(arts={"ignem": 4}), "Ignem", saga=None) == 4


def test_only_the_best_talisman_attunement_adds() -> None:
    """DE p. 260: attunements of +4 and +2 that both apply give +4."""
    caster = magus()
    saga = Saga(
        id="s",
        name="S",
        characters=[caster],
        enchanted_devices=[
            EnchantedDevice(
                "staff",
                "Staff",
                talisman=True,
                maker_id=caster.id,
                attunements=[
                    ShapeMaterialBonus(2, "fire", "Ash"),
                    ShapeMaterialBonus(4, "fire at a distance", "Staff"),
                ],
            )
        ],
    )
    best, _ = casting.talisman_attunements(saga, caster)[0]
    assert creo_ignem(caster, talisman=best) == 24


MAGIC_IN_AURAS = [
    Case("a Magic aura adds its level", "DE p. 411", ("Magic", 3), 3),
    Case("a Divine aura takes three times its level", "DE p. 411", ("Divine", 3), -9),
    Case(
        "a Faerie aura takes half its level, rounded up",
        "DE p. 411, p. 6",
        ("Faerie", 5),
        2,
    ),
    Case("an Infernal aura takes its level", "DE p. 411", ("Infernal", 4), -4),
]


@table(MAGIC_IN_AURAS)
def test_magic_power_in_each_realm_s_aura(case: Case) -> None:
    aura_realm, aura = case.inputs
    assert realms.aura_modifier("Magic", aura_realm, aura) == case.expected


def test_true_understanding_of_the_realms_lowers_a_foreign_aura() -> None:
    """Legends of Hermes p. 15: Divine 4, Dominion Lore 2."""
    caster = magus("vf_true_understanding_of_the_realms", abilities={DOMINION_LORE: 2})
    assert hybrid_magic.aura_modifier(caster, "Divine", 4, casting=True)[0] == -6


def test_mythic_blood_brings_a_magical_focus() -> None:
    """DE p. 94, p. 99."""
    assert casting_virtues.has_focus(magus("vf_mythic_blood"))


def test_the_focus_counts_before_a_spontaneous_division() -> None:
    """DE p. 94, p. 214: (26 + 8) / 5."""
    caster = magus("vf_minor_magical_focus", arts={"creo": 16, "ignem": 8})
    score = casting.casting_score(caster, "Creo", "Ignem", spontaneous=True, focus=True)
    assert casting.spontaneous_total(score) == 6


DEFICIENT = [
    Case(
        "a Deficient Form halves the total",
        "DE p. 125",
        (magus(vf("vf_deficient_form", form="Ignem")), {}, 1),
        10,
    ),
    Case(
        "a Deficient Technique halves the total",
        "DE p. 125",
        (magus(vf("vf_deficient_technique", technique="Creo")), {}, 1),
        10,
    ),
    Case(
        "a Deficient requisite halves the total",
        "DE p. 312",
        (
            magus(
                vf("vf_deficient_form", form="Terram"),
                arts={"creo": 10, "ignem": 8, "terram": 10},
            ),
            {"requisites": ["Terram"]},
            1,
        ),
        10,
    ),
    Case(
        "the halving rounds down",
        "Through the Aegis p. 78",
        (
            magus(vf("vf_deficient_form", form="Ignem"), arts={"creo": 10, "ignem": 6}),
            {},
            5,
        ),
        11,
    ),
    Case(
        "two Deficiencies divide by 4",
        "DE p. 125",
        (
            magus(
                vf("vf_deficient_form", form="Ignem"),
                vf("vf_deficient_technique", technique="Creo"),
                arts={"creo": 20, "ignem": 18},
            ),
            {},
            0,
        ),
        10,
    ),
]


@table(DEFICIENT)
def test_a_deficiency_halves_the_casting_total(case: Case) -> None:
    caster, terms, die = case.inputs
    score = casting.casting_score(caster, "Creo", "Ignem", **terms)
    assert casting.casting_total(score, die) == case.expected


def test_a_deficient_spontaneous_total_is_rounded_down_once() -> None:
    """DE p. 214, p. 125, p. 6: (23 + 4) / 2 / 2."""
    caster = magus(vf("vf_deficient_form", form="Ignem"))
    score = casting.casting_score(caster, "Creo", "Ignem", aura=3, spontaneous=True)
    assert casting.spontaneous_total(score, 4) == 6


REMINDERS = [
    Case(
        "Deleterious Circumstances",
        "DE p. 125",
        "vf_deleterious_circumstances",
        "every magic total but Magic Resistance halved",
    ),
    Case(
        "Special Circumstances",
        "DE p. 109",
        "vf_special_circumstances",
        "+3 to Casting Scores and Magic Resistance",
    ),
    Case(
        "Major Potent Magic",
        "DE p. 104",
        "vf_potent_magic_major",
        "+6 to a spell in its field",
    ),
    Case(
        "Minor Potent Magic",
        "DE p. 104",
        "vf_potent_magic",
        "+3 to a spell in its field",
    ),
    Case(
        "Cyclic Magic, the Virtue",
        "DE p. 75",
        "vf_cyclic_magic_positive",
        "+3 in its time",
    ),
    Case(
        "Cyclic Magic, the Flaw",
        "DE p. 124",
        "vf_cyclic_magic_negative",
        "-3 in its time",
    ),
    Case(
        "Corrupted Arts",
        "DE p. 123",
        "vf_corrupted_arts",
        "+3 for a selfish or sinful casting, -3",
    ),
    Case(
        "Blood Haze",
        "The Lion and the Lily p. 121",
        "vf_blood_haze",
        "-10 to Formulaic magic in a fight",
    ),
    Case(
        "Environmental Magic Condition",
        "DE p. 127",
        "vf_environmental_magic_condition",
        "Casting Totals halved while it holds",
    ),
    Case(
        "Short-Ranged Magic",
        "DE p. 144",
        "vf_short_ranged_magic",
        "halved unless touching the target",
    ),
    Case(
        "Life Boost",
        "DE p. 91",
        "vf_life_boost",
        "+5 to a Formulaic or Ritual Casting Total",
    ),
    Case(
        "Spell Improvisation",
        "DE p. 109",
        "vf_spell_improvisation",
        "adds that spell's magnitude",
    ),
    Case(
        "Hermetic Geometry",
        "The Mysteries Revised p. 94",
        "vf_hermetic_geometry",
        "+3 more cast ceremonially",
    ),
]


@table(REMINDERS)
def test_a_casting_reminder_states_the_book_s_number(case: Case) -> None:
    found = " ".join(casting_virtues.reminders(magus(case.inputs)))
    assert case.expected in found


def test_diedne_magic_reminds_that_exerting_doubles_the_lower_art() -> None:
    """DE p. 76: cast with Fatigue, the lower Art counts twice."""
    found = " ".join(casting_virtue_lines(magus("vf_diedne_magic")))
    assert "with Fatigue, the lower Art counts twice" in found
