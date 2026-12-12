"""Lab Totals, the Virtues and Flaws that change them, and help in the
laboratory, against the books.

The magus has no Arts, Intelligence 0 and Magic Theory 0 unless a case
says otherwise, in a lab of no Virtues at a covenant of Magic aura 0, so a
case's total is only what it names."""

from typing import Any

from ars_magica_manager.models import (
    Ability,
    Characteristics,
    Familiar,
    KnownSpell,
    LabCharacteristics,
    LabSpecialtyEntry,
    MasteryAbility,
    Neighbour,
    SeasonPlan,
    Spell,
)
from ars_magica_manager.models.common import AuraRealm
from ars_magica_manager.rules import lab, lab_virtues
from ars_magica_manager.rules.breakdown import Line
from ars_magica_manager.rules.xp import ability_xp

from .cases import MT, Case, in_a_lab, magus, table, vf

NO_ARTS: dict[str, int] = {}


def worker(*virtues: Any, arts: dict[str, int] | None = None, **kw: Any):
    """A magus with no Arts unless given."""
    return magus(*virtues, arts=NO_ARTS if arts is None else arts, **kw)


def lab_total(
    who: Any,
    technique: str = "Creo",
    form: str = "Ignem",
    *,
    aura: int = 0,
    realm: AuraRealm = "Magic",
    room: dict[str, Any] | None = None,
    **terms: Any,
) -> int:
    """`who`'s Lab Total in their own lab, built with the `room` fields."""
    saga, laboratory = in_a_lab(who, aura=aura, realm=realm, **(room or {}))
    return int(lab.lab_total(saga, who, technique, form, laboratory, **terms).total)


def specialties(**points: int) -> dict[str, Any]:
    return {
        "specialties": [
            LabSpecialtyEntry(name, n, "typed") for name, n in points.items()
        ]
    }


def helper(intelligence: int, theory: int):
    return worker(
        id="a",
        name="Assistant",
        intelligence=intelligence,
        abilities={MT: theory},
    )


def familiar(intelligence: int, theory: int) -> Familiar:
    return Familiar(
        id="f",
        name="Corax",
        character_id="m",
        characteristics=Characteristics(intelligence=intelligence),
        abilities=[Ability(MT, xp=ability_xp(theory))],
    )


TOTALS = [
    Case(
        "Intelligence and Magic Theory add",
        "DE p. 249",
        (worker(intelligence=2, abilities={MT: 4}), {}),
        6,
    ),
    Case(
        "Technique and Form add",
        "DE p. 249",
        (worker(arts={"creo": 10, "ignem": 6}), {}),
        16,
    ),
    Case(
        "Puissant adds 3 to its Art",
        "DE p. 105",
        (worker(vf("vf_puissant_art", art="Creo"), arts={"creo": 10}), {}),
        13,
    ),
    Case("a Magic aura adds its level", "DE p. 411", (worker(), {"aura": 3}), 3),
    Case(
        "a Divine aura takes three times its level",
        "DE p. 411",
        (worker(), {"aura": 3, "realm": "Divine"}),
        -9,
    ),
    Case(
        "the lab's own aura modifier adds to its covenant's",
        "DE p. 249",
        (worker(), {"aura": 3, "room": {"aura_modifier": 1}}),
        4,
    ),
    Case(
        "a halving rounds down once, after the sum",
        "DE p. 152, p. 6",
        (
            worker(
                vf("vf_deficient_form", form="Ignem"),
                arts={"creo": 10, "ignem": 6},
                intelligence=3,
                abilities={MT: 5},
            ),
            {"aura": 7},
        ),
        15,
    ),
    Case(
        "General Quality and a Specialization in the Technique add",
        "DE p. 291",
        (
            worker(),
            {
                "room": {
                    "characteristics": LabCharacteristics(general_quality=1),
                    **specialties(Creo=2),
                }
            },
        ),
        3,
    ),
    Case(
        "inventing adds Spells and the Form's Specialization, not Items",
        "DE p. 291",
        (
            worker(),
            {
                "room": specialties(Spells=1, Ignem=2, Items=3),
                "activity": "invent_spells",
            },
        ),
        3,
    ),
    Case(
        "enchanting adds Items",
        "DE p. 291",
        (worker(), {"room": specialties(Items=3), "activity": "enchant_items"}),
        3,
    ),
    Case(
        "vis extraction adds Vis Extraction",
        "DE p. 291",
        (
            worker(),
            {"room": specialties(**{"Vis Extraction": 2}), "activity": "extract_vis"},
        ),
        2,
    ),
    Case(
        "a Longevity Ritual adds Longevity Rituals",
        "DE p. 291",
        (
            worker(),
            {
                "room": specialties(**{"Longevity Rituals": 2}),
                "activity": "longevity_ritual",
            },
        ),
        2,
    ),
    Case(
        "binding a familiar adds Familiar",
        "DE p. 291",
        (worker(), {"room": specialties(Familiar=2), "activity": "bind_familiar"}),
        2,
    ),
    Case(
        "working from a Lab Text adds Texts",
        "DE p. 291",
        (
            worker(),
            {
                "room": specialties(Texts=2, Spells=1),
                "activity": "invent_spells",
                "from_lab_text": True,
            },
        ),
        3,
    ),
    Case(
        "experimenting adds Experimentation",
        "DE p. 291",
        (
            worker(),
            {
                "room": specialties(Experimentation=2),
                "activity": "invent_spells",
                "experimenting": True,
            },
        ),
        2,
    ),
    Case(
        "an assistant adds Intelligence + Magic Theory",
        "DE p. 264",
        (worker(), {"assistants": [helper(1, 3)]}),
        4,
    ),
    Case(
        "a familiar adds Intelligence + Magic Theory",
        "DE p. 267",
        (worker(), {"familiar": familiar(1, 1)}),
        2,
    ),
    Case(
        "ten days away cost nothing",
        "DE p. 265",
        (worker(), {"days_missed": 10}),
        0,
    ),
    Case(
        "eleven days away cost 12",
        "DE p. 265",
        (worker(), {"days_missed": 11}),
        -12,
    ),
    Case(
        "twenty days away cost 30",
        "DE p. 265",
        (worker(), {"days_missed": 20}),
        -30,
    ),
    Case(
        "a similar spell adds its magnitude when inventing",
        "DE p. 260",
        (worker(), {"activity": "invent_spells", "similar_spell_level": 22}),
        5,
    ),
    Case(
        "a similar spell adds its magnitude when enchanting",
        "DE p. 260",
        (worker(), {"activity": "enchant_items", "similar_spell_level": 22}),
        5,
    ),
    Case(
        "a Shape and Material bonus is capped at Magic Theory",
        "DE p. 258",
        (
            worker(abilities={MT: 3}),
            {"activity": "enchant_items", "shape_material": 5},
        ),
        3 + 3,
    ),
    Case(
        "a Shape and Material bonus helps only enchanting",
        "DE p. 258",
        (worker(abilities={MT: 3}), {"activity": "invent_spells", "shape_material": 5}),
        3,
    ),
    Case(
        "Inventive Genius adds 6 experimenting, not 9",
        "DE p. 87",
        (
            worker("vf_inventive_genius"),
            {"activity": "invent_spells", "experimenting": True},
        ),
        6,
    ),
    Case(
        "Inventive Genius adds 3 to vis extraction",
        "DE p. 87",
        (worker("vf_inventive_genius"), {"activity": "extract_vis"}),
        3,
    ),
    Case(
        "Creative Block takes 3 from vis extraction",
        "DE p. 124",
        (worker("vf_creative_block"), {"activity": "extract_vis"}),
        -3,
    ),
    Case(
        "Inventive Genius adds nothing being taught",
        "DE p. 87",
        (worker("vf_inventive_genius"), {"activity": "invent_spells", "taught": True}),
        0,
    ),
    Case(
        "Creative Block takes nothing being taught",
        "DE p. 124",
        (worker("vf_creative_block"), {"activity": "invent_spells", "taught": True}),
        0,
    ),
    Case(
        "Adept Laboratory Student adds 6 from another's Lab Text",
        "DE p. 69",
        (
            worker("vf_adept_laboratory_student"),
            {"activity": "invent_spells", "from_lab_text": True, "others_text": True},
        ),
        6,
    ),
    Case(
        "Adept Laboratory Student adds nothing from one's own text",
        "DE p. 69",
        (
            worker("vf_adept_laboratory_student"),
            {"activity": "invent_spells", "from_lab_text": True},
        ),
        0,
    ),
    Case(
        "Weak Scholar takes 6 from another's Lab Text",
        "DE p. 153",
        (
            worker("vf_weak_scholar"),
            {"activity": "invent_spells", "from_lab_text": True, "others_text": True},
        ),
        -6,
    ),
    Case(
        "a Deficient Form halves a Lab Total with that Form",
        "DE p. 125",
        (worker(vf("vf_deficient_form", form="Ignem"), arts={"creo": 30}), {}),
        15,
    ),
    Case(
        "a Deficient Technique halves a Lab Total with that Technique",
        "DE p. 125",
        (
            worker(vf("vf_deficient_technique", technique="Creo"), arts={"ignem": 30}),
            {},
        ),
        15,
    ),
    Case(
        "Weak Enchanter halves enchanting",
        "DE p. 152",
        (
            worker("vf_weak_enchanter", arts={"creo": 30}),
            {"activity": "enchant_items"},
        ),
        15,
    ),
    Case(
        "Weak Enchanter leaves inventing whole",
        "DE p. 152",
        (
            worker("vf_weak_enchanter", arts={"creo": 30}),
            {"activity": "invent_spells"},
        ),
        30,
    ),
    Case(
        "a holy magus halves a total from a Hermetic Lab Text",
        "RoP: The Divine p. 67",
        (
            worker(
                "vf_holy_magic",
                arts={"creo": 10, "ignem": 10},
                abilities={"Holy Magic": 10},
            ),
            {"from_lab_text": True, "others_text": True},
        ),
        15,
    ),
    Case(
        "Holy Magic stands in for Magic Theory",
        "RoP: The Divine p. 68",
        (worker("vf_holy_magic", abilities={"Holy Magic": 3, MT: 5}), {}),
        3,
    ),
]


@table(TOTALS)
def test_a_lab_total(case: Case) -> None:
    who, terms = case.inputs
    assert lab_total(who, **terms) == case.expected


def test_more_than_twenty_days_away_leave_no_lab_work() -> None:
    """DE p. 265: 21 days."""
    assert lab.distraction_penalty(21) is None


def placed(who: Any, covenant_aura: int = 0, **details: Any) -> tuple[Any, Any]:
    """`who`'s saga and lab, the lab built at a Magic place of its own with
    these details (its aura, alignment, world and boundary)."""
    saga, laboratory = in_a_lab(who, aura=covenant_aura)
    saga.neighbours.append(
        Neighbour(id="p", name="Grove", kind="place", realm="Magic", details=details)
    )
    laboratory.place_id = "p"
    return saga, laboratory


ALIGNED = [
    Case("an aura 3 aligned with Ignem counts twice", "RoP: Magic p. 16", "Ignem", 6),
    Case("an aura 3 aligned with Aquam counts once", "RoP: Magic p. 16", "Aquam", 3),
]


@table(ALIGNED)
def test_an_aligned_aura_counts_twice(case: Case) -> None:
    who = worker()
    saga, laboratory = placed(who, aura=3, alignment="Ignem")
    total = lab.lab_total(saga, who, "Creo", case.inputs, laboratory)
    assert total.total == case.expected


def test_an_aura_aligned_with_the_works_own_art_still_counts() -> None:
    """A requisite standing in for the Form doesn't lose an aura aligned
    with the effect's own Form."""
    who = worker()
    saga, laboratory = placed(who, aura=3, alignment="Aquam")
    total = lab.lab_total(
        saga, who, "Creo", "Ignem", laboratory, own_arts=("Creo", "Aquam")
    )
    assert (
        total.total == lab.lab_total(saga, who, "Creo", "Ignem", laboratory).total + 3
    )


def test_the_labs_own_place_gives_its_aura() -> None:
    """DE p. 249: a lab at a place of aura 5, its covenant's 3, and its
    own aura modifier of 1."""
    who = worker()
    saga, laboratory = placed(who, covenant_aura=3, aura=5)
    laboratory.aura_modifier = 1
    assert lab.lab_total(saga, who, "Creo", "Ignem", laboratory).total == 6


def test_a_boundary_adds_its_level_in_botch_dice() -> None:
    """RoP: Magic p. 22: a boundary of 2 adds 2 botch dice to lab work."""
    who = worker()
    saga, laboratory = placed(who, world="Magic Realm", boundary=2)
    aura, _ = lab.lab_aura(saga, laboratory)
    assert lab.botch_conditions(saga, who, laboratory)[0] - aura == 2


def test_halvings_wait_for_terms_added_later() -> None:
    """DE p. 152: 31 halved is 15; 2 more added later is (31 + 2) / 2."""
    who = worker(vf("vf_deficient_form", form="Ignem"), arts={"creo": 31})
    saga, laboratory = in_a_lab(who)
    total = lab.lab_total(saga, who, "Creo", "Ignem", laboratory)
    more = lab.with_lines(total, [Line("more", amount=2)])
    assert (total.total, more.total) == (15, 16)


def _knowing(level: int, *virtues: Any, mastery: int = 0, lab_mastery: bool = False):
    spell = Spell(id="sim", name="Similar", technique="Creo", form="Ignem", level=level)
    who = worker(
        *virtues,
        spells_known=[
            KnownSpell(
                "sim",
                mastery_score=mastery,
                mastery_abilities=[MasteryAbility("Lab Mastery")]
                if lab_mastery
                else [],
            )
        ],
    )
    saga, _ = in_a_lab(who)
    saga.spells.append(spell)
    return saga, who


def test_a_similar_spell_must_be_known() -> None:
    """DE p. 260: a spell the magus doesn't know gives nothing."""
    saga, who = _knowing(22)
    who.spells_known.clear()
    assert lab.similar_spell_level(saga, who, "sim") is None


def test_disjointed_magic_takes_the_similar_spell_bonus_away() -> None:
    """DE p. 126."""
    saga, who = _knowing(22, "vf_disjointed_magic")
    assert lab.similar_spell_level(saga, who, "sim") is None


def test_lab_mastery_adds_the_mastery_score() -> None:
    """HoH: True Lineages p. 100: Mastery 2."""
    saga, who = _knowing(22, mastery=2, lab_mastery=True)
    assert [line.amount for line in lab.lab_mastery_lines(saga, who, "sim")] == [2]


def test_several_activities_use_the_lowest_lab_total() -> None:
    """DE p. 264: 25 and 31."""
    assert lab.lowest_total([25, 31]) == 25


def _plan(**options: Any) -> SeasonPlan:
    return SeasonPlan("m", 1220, "Spring", "invent_spells", **options)


def _option_lines(who: Any, plan: SeasonPlan, **work: Any) -> list[Line]:
    terms: dict[str, Any] = {
        "enchanting": False,
        "talisman": False,
        "binding": False,
        "horoscope_score": 0,
    }
    lines, _ = lab_virtues.option_lines(who, plan, **(terms | work))
    return lines


OPTIONS = [
    Case(
        "Cyclic Magic adds 3 in its season",
        "DE p. 75",
        ("vf_cyclic_magic_positive", {"cycle_bonus": True}),
        3,
    ),
    Case(
        "Cyclic Magic takes 3 in its bad time",
        "DE p. 124",
        ("vf_cyclic_magic_negative", {"cycle_penalty": True}),
        -3,
    ),
]


@table(OPTIONS)
def test_a_lab_virtue_option(case: Case) -> None:
    virtue, options = case.inputs
    lines = _option_lines(worker(virtue), _plan(**options))
    assert sum(line.amount or 0 for line in lines) == case.expected


HOROSCOPES = [
    Case(
        "a Celestial horoscope helps inventing",
        "TMRE p. 48",
        ("vf_celestial_magic", False),
        True,
    ),
    Case(
        "a Planetary horoscope doesn't help inventing",
        "TMRE p. 30",
        ("vf_planetary_magic", False),
        False,
    ),
    Case(
        "a Planetary horoscope helps enchanting",
        "TMRE p. 30",
        ("vf_planetary_magic", True),
        True,
    ),
]


@table(HOROSCOPES)
def test_which_work_a_horoscope_helps(case: Case) -> None:
    virtue, enchanting = case.inputs
    found = lab_virtues.horoscope_applies(worker(virtue), "invent_spells", enchanting)
    assert found is case.expected


HALVINGS = [
    Case(
        "Environmental Magic Condition halves the total",
        "DE p. 127",
        ("vf_environmental_magic_condition", {"condition": True}, None),
        15,
    ),
    Case(
        "Short-Ranged Magic halves a design at Voice",
        "DE p. 144",
        ("vf_short_ranged_magic", {}, "Voice"),
        15,
    ),
    Case(
        "Short-Ranged Magic leaves a design at Touch whole",
        "DE p. 144",
        ("vf_short_ranged_magic", {}, "Touch"),
        30,
    ),
]


@table(HALVINGS)
def test_a_lab_virtue_halving(case: Case) -> None:
    virtue, options, design_range = case.inputs
    lines = lab_virtues.halving_lines(worker(virtue), _plan(**options), design_range)
    assert lab_virtues.halved(30, lines) == case.expected


def test_faerie_magic_adds_its_score_in_botch_dice() -> None:
    """DE p. 238: Faerie Magic 4."""
    _, notes = lab_virtues.faerie_lines(
        worker("vf_faerie_magic", abilities={"Faerie Magic": 4})
    )
    assert "4 more botch dice" in notes[0]


def test_faerie_magic_raises_the_faerie_vis_limit() -> None:
    """DE p. 238: (Magic Theory 3 + Faerie Magic 2) x 2."""
    who = worker("vf_faerie_magic", abilities={MT: 3, "Faerie Magic": 2})
    assert lab_virtues.faerie_vis_limit(who, saga=None) == 10


WASTE = [
    Case("needing 12 a Waster of Vis spends 16", "DE p. 152", 12, 16),
    Case("needing 10 a Waster of Vis spends 14", "DE p. 152", 10, 14),
]


@table(WASTE)
def test_waster_of_vis_loses_a_quarter_rounded_up(case: Case) -> None:
    assert lab_virtues.with_waste(case.inputs) == case.expected


EXTRACTION = [
    Case(
        "an Extractor takes a tenth of the total",
        "DE p. 78",
        vf("vf_extractor_of_form_vis", form="Ignem"),
        10,
    ),
    Case(
        "Hermetic Alchemy takes a twentieth",
        "TMRE p. 40",
        "vf_hermetic_alchemy",
        20,
    ),
]


@table(EXTRACTION)
def test_form_vis_extraction_s_divisor(case: Case) -> None:
    assert lab_virtues.form_extraction_divisor(worker(case.inputs), "Ignem") == (
        case.expected
    )


def test_hermetic_alchemy_extracts_any_form() -> None:
    """TMRE p. 40."""
    assert "Terram" in lab_virtues.extraction_forms(worker("vf_hermetic_alchemy"))


def test_an_extractor_extracts_only_its_form() -> None:
    """DE p. 78."""
    who = worker(vf("vf_extractor_of_form_vis", form="Ignem"))
    assert lab_virtues.extraction_forms(who) == ["Ignem"]
