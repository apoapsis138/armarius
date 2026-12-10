"""A laboratory's own statistics, the magic items installed in it and the
seasons spent working on it, against the books.

Each lab is built of Virtues and Flaws whose catalog entries do nothing
the case doesn't name: Familiar is a Minor Virtue and Diminutive a Minor
Flaw with no other effect, Greater Feature a Major Virtue (+2
Aesthetics)."""

from typing import Any

from ars_magica_manager import catalog
from ars_magica_manager.models import (
    Ability,
    Character,
    EnchantedDevice,
    InstilledEffect,
    LabCharacteristics,
    LabItemBenefit,
    Laboratory,
    LabSpecialtyEntry,
    LabSpecialtyGrant,
    ScoredTrait,
    SeasonPlan,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import lab_items, lab_stats
from ars_magica_manager.rules import laboratory_seasons as ls
from ars_magica_manager.rules.xp import ability_xp

from .cases import MT, Case, Dice, in_a_lab, magus, table, vf

MINOR = "labvf_familiar"
MINOR_FLAW = "labvf_diminutive"
MAJOR = "labvf_greater_feature"
CATALOG = catalog.load_lab_virtue_flaw_catalog_by_id()


def room(*virtues: VirtueFlawInstance | str, **characteristics: int) -> Laboratory:
    """A lab with these Virtues and Flaws and typed Characteristics."""
    return Laboratory(
        id="l",
        covenant_id="c",
        name="Lab",
        characteristics=LabCharacteristics(**characteristics),
        virtues_flaws=[
            v if isinstance(v, VirtueFlawInstance) else vf(v) for v in virtues
        ],
    )


def characteristic(laboratory: Laboratory, name: str) -> int:
    return lab_stats.lab_characteristic_total(laboratory, CATALOG, name, None)[3]


def scores(laboratory: Laboratory) -> dict[str, int]:
    """The lab's Specializations that count, by points."""
    saga, _ = in_a_lab(magus())
    saga.laboratories = [laboratory]
    return {
        s.name: s.points
        for s in lab_stats.specialization_scores(saga, laboratory)
        if s.counts
    }


# -- size, space and Build Points --

SPACE = [
    Case(
        "Occupied Size is Virtue points less Flaw points less Refinement",
        "DE p. 287",
        (
            lab_stats.lab_occupied_size,
            room(MAJOR, MAJOR, MINOR_FLAW, MINOR_FLAW, refinement=1),
        ),
        3,
    ),
    Case(
        "Virtue points less Flaw points are limited by Size plus Refinement",
        "DE p. 287",
        (lab_stats.lab_free_virtues, room(refinement=1)),
        1,
    ),
    Case(
        "Base Safety is Refinement less a positive occupied Size",
        "DE p. 287",
        (lab_stats.lab_base_safety, room(MAJOR, MINOR, MINOR, refinement=2)),
        -1,
    ),
    Case(
        "Base Safety ignores an occupied Size below zero",
        "DE p. 287",
        (lab_stats.lab_base_safety, room(refinement=2)),
        2,
    ),
    Case(
        "a very large Magic Item takes a Minor Virtue's space",
        "Covenants p. 118",
        (
            lab_stats.lab_net_vf_points,
            room(vf("labvf_magic_item", size="very large")),
        ),
        1,
    ),
    Case(
        "a Magic Item of usual size takes no space",
        "Covenants p. 118",
        (lab_stats.lab_net_vf_points, room("labvf_magic_item")),
        0,
    ),
]


@table(SPACE)
def test_space(case: Case) -> None:
    measure, laboratory = case.inputs
    assert measure(laboratory, CATALOG) == case.expected


BUILD_POINTS = [
    Case(
        "Size costs 20 and a Minor Virtue 10",
        "DE p. 291",
        room(MINOR, size=1),
        30,
    ),
    Case("a Major Virtue costs 20", "DE p. 291", room(MAJOR), 20),
    Case(
        "Free Virtues and Flaws cost nothing",
        "DE p. 291",
        room("labvf_superior_tools", MINOR_FLAW),
        0,
    ),
    Case(
        "a very large Magic Item costs as a Minor Virtue",
        "Covenants p. 118",
        room(vf("labvf_magic_item", size="very large")),
        10,
    ),
]


@table(BUILD_POINTS)
def test_build_points(case: Case) -> None:
    assert lab_stats.lab_build_points(case.inputs) == case.expected


# -- Characteristics --

CHARACTERISTICS = [
    Case(
        "Safety is the Base Safety plus the Safety Characteristic",
        "DE p. 287",
        room(MAJOR, MINOR, MINOR, refinement=2, safety=2),
        1,
    ),
    Case(
        "an Illusion's named Virtue is negated completely",
        "DE p. 296",
        room(
            "labvf_extensive_stores",
            vf("labvf_lesser_illusion", illusory="Extensive Stores"),
        ),
        0,
    ),
]


@table(CHARACTERISTICS)
def test_safety(case: Case) -> None:
    assert lab_stats.lab_safety(case.inputs, CATALOG, None) == case.expected


AESTHETICS = [
    Case(
        "Invisible halves Aesthetics, rounding down",
        "Covenants p. 118",
        room("labvf_invisible", aesthetics=3),
        1,
    ),
    Case(
        "Shrouded halves Aesthetics, rounding down",
        "Covenants p. 119",
        room("labvf_shrouded", aesthetics=3),
        1,
    ),
    Case(
        "Lightless holds Aesthetics to -1",
        "DE p. 296",
        room("labvf_lightless", aesthetics=3),
        -1,
    ),
]


@table(AESTHETICS)
def test_aesthetics(case: Case) -> None:
    assert characteristic(case.inputs, "aesthetics") == case.expected


# -- Specializations --


def test_a_specialization_of_0_is_not_counted() -> None:
    """DE p. 291: a Specialization's bonus is its score."""
    laboratory = room()
    laboratory.specialties = [LabSpecialtyEntry("Creo", 0, "typed")]
    assert scores(laboratory) == {}


def test_undecorated_lowers_only_specializations_of_2_or_more() -> None:
    """DE p. 295: "subtract one point from any Specializations with a
    score of 2 or more"."""
    laboratory = room("labvf_undecorated")
    laboratory.specialties = [
        LabSpecialtyEntry("Creo", 3, "typed"),
        LabSpecialtyEntry("Ignem", 1, "typed"),
    ]
    assert scores(laboratory) == {"Creo": 2, "Ignem": 1}


BONUSES = [
    Case("the Teaching bonus is at most 3", "DE p. 291", ("Teaching", 5), 3),
    Case("Texts adds 1 per full 3 points", "DE p. 291", ("Texts", 7), 2),
]


@table(BONUSES)
def test_specialization_bonus(case: Case) -> None:
    name, points = case.inputs
    saga, laboratory = in_a_lab(magus())
    laboratory.specialties = [LabSpecialtyEntry(name, points, "typed")]
    bonus = lab_stats.teaching_bonus if name == "Teaching" else lab_stats.texts_bonus
    assert bonus(saga, laboratory) == case.expected


# -- work the lab's Flaws forbid --

FORBIDDEN = [
    Case(
        "Missing Equipment makes its activity impossible",
        "DE p. 295",
        (vf("labvf_missing_equipment", activity="Items"), "Items"),
        True,
    ),
    Case(
        "Missing Equipment leaves other activities",
        "DE p. 295",
        (vf("labvf_missing_equipment", activity="Items"), "Spells"),
        False,
    ),
    Case(
        "Restriction forbids its activity",
        "DE p. 296",
        (vf("labvf_restriction", forbidden="Texts"), "Texts"),
        True,
    ),
    Case(
        "Elementary allows only its own activity",
        "DE p. 295",
        (vf("labvf_elementary", activity="Spells"), "Items"),
        True,
    ),
    Case(
        "Elementary allows its own activity",
        "DE p. 295",
        (vf("labvf_elementary", activity="Spells"), "Spells"),
        False,
    ),
]


@table(FORBIDDEN)
def test_forbidden_work(case: Case) -> None:
    flaw, category = case.inputs
    assert (lab_stats.forbidden(room(flaw), [category]) is not None) is case.expected


# -- magic items in the lab --

ITEM_LEVELS = [
    Case(
        "a level 30 effect buys 3 Specialization points",
        "DE p. 298",
        (30, 3, 0),
        True,
    ),
    Case(
        "a level 30 effect doesn't buy 4 Specialization points",
        "DE p. 298",
        (30, 4, 0),
        False,
    ),
    Case(
        "a level 40 effect buys 2 Characteristic points",
        "DE p. 298",
        (40, 0, 2),
        True,
    ),
    Case(
        "a level 40 effect doesn't buy 3 Characteristic points",
        "DE p. 298",
        (40, 0, 3),
        False,
    ),
]


@table(ITEM_LEVELS)
def test_what_an_item_effect_buys(case: Case) -> None:
    level, specializations, characteristics = case.inputs
    fits = lab_items.budget_problem(level, specializations, characteristics) == ""
    assert fits is case.expected


def _installed(holder: str = "laboratory", *, grant: bool = False):
    """A saga whose lab has a level 10 item installed, held by `holder`:
    granting Greater Feature (`grant`), else buying a point of Creo."""
    worker = magus()
    saga, laboratory = in_a_lab(worker)
    device = EnchantedDevice(
        id="d",
        name="Brazier",
        holder_kind="laboratory" if holder == "laboratory" else "character",
        holder_id="l" if holder == "laboratory" else "m",
        effects=[InstilledEffect(id="e", level=10)],
    )
    saga.enchanted_devices = [device]
    laboratory.virtues_flaws = [
        VirtueFlawInstance("labvf_magic_item", params={"device": "d"}, id="mi")
    ]
    benefit = LabItemBenefit(id="b", device_id="d", effect_id="e", virtue_id="mi")
    if grant:
        laboratory.virtues_flaws.append(VirtueFlawInstance(MAJOR, id="granted"))
        benefit.granted_id = "granted"
    else:
        benefit.specializations = [LabSpecialtyGrant("Creo", 1)]
    laboratory.item_benefits = [benefit]
    return saga, laboratory, benefit


def test_a_virtue_an_item_grants_takes_no_space() -> None:
    """DE p. 298: an effect duplicating a Virtue is "gained immediately and
    has no space cost"."""
    _, laboratory, _ = _installed(grant=True)
    assert lab_stats.lab_net_vf_points(laboratory, CATALOG) == 0


def test_a_virtue_an_item_grants_must_be_new_to_the_lab() -> None:
    """DE p. 298: the Virtue an effect grants "must also be new to the
    laboratory"."""
    saga, laboratory, benefit = _installed(grant=True)
    laboratory.virtues_flaws.append(VirtueFlawInstance(MAJOR, id="own"))
    assert any("already" in p for p in lab_items.problems(saga, laboratory, benefit))


ITEM_KEPT = [
    Case(
        "an item kept in the lab gives its points",
        "Covenants p. 121",
        "laboratory",
        {"Creo": 1},
    ),
    Case(
        "an item kept elsewhere gives the lab nothing",
        "Covenants p. 121",
        "character",
        {},
    ),
]


@table(ITEM_KEPT)
def test_an_item_gives_only_while_kept_in_the_lab(case: Case) -> None:
    saga, laboratory, _ = _installed(case.inputs)
    assert {
        s.name: s.points
        for s in lab_stats.specialization_scores(saga, laboratory)
        if s.counts
    } == case.expected


# -- seasons of work on the lab --


def plan(activity: str, **kw: Any) -> SeasonPlan:
    return SeasonPlan("m", 1220, "Spring", activity, **kw)


def _work(
    worker: Character, activity: str, laboratory: Laboratory | None = None, **kw: Any
):
    saga, own = in_a_lab(worker)
    if laboratory is not None:
        saga.laboratories = [laboratory]
        own = laboratory
    return saga, ls.work(saga, worker, plan(activity, **kw), own)


def test_setting_up_a_lab_needs_magic_theory_3() -> None:
    """DE p. 250: "A character must have a Magic Theory score of at least 3
    to set up a laboratory"."""
    _, (problems, _) = _work(magus(abilities={MT: 2}), ls.BUILD)
    assert "Magic Theory" in " ".join(problems)


SETTING_UP = [
    Case(
        "the first season leaves the lab Basic",
        "DE p. 250",
        room(),
        False,
    ),
    Case(
        "the second season finishes a Basic lab",
        "DE p. 250",
        room(ls.BASIC),
        True,
    ),
]


@table(SETTING_UP)
def test_setting_up_takes_two_seasons(case: Case) -> None:
    _, (_, work) = _work(magus(abilities={MT: 3}), ls.BUILD, case.inputs)
    assert work is not None and work.second_season is case.expected


def test_a_basic_lab_takes_3_from_general_quality() -> None:
    """DE p. 250: a lab set up for one season "imposes a –3 penalty to all
    Lab Totals"."""
    assert characteristic(room(ls.BASIC), "general_quality") == -3


REFINING = [
    Case(
        "Refinement 2 needs Magic Theory 5",
        "DE p. 287",
        5,
        2,
    ),
    Case(
        "Magic Theory 4 can't raise Refinement to 2",
        "DE p. 287",
        4,
        1,
    ),
]


@table(REFINING)
def test_refining(case: Case) -> None:
    _, (_, work) = _work(
        magus(abilities={MT: case.inputs}), ls.REFINE, room(refinement=1)
    )
    assert work is not None and work.refinement == case.expected


def _rolled(worker: Character, activity: str, faces: list[int], **work_kw: Any):
    """The Virtues and Flaws a rolled season gains and loses."""
    saga, _ = in_a_lab(worker)
    work = ls.LabWork(None, ls.lab.LabTotal(total=0, lines=[]), 0, **work_kw)
    ls.roll(work, worker, plan(activity), Dice(faces), saga)
    return sorted(work.gains_vf), sorted(work.loses_vf)


ORGANIZING = [
    Case(
        "12 or more gains Highly Organized",
        "DE pp. 287-288",
        [5],
        ([ls.HIGHLY_ORGANIZED], []),
    ),
    Case(
        "15 or more also finds a Hidden Defect",
        "DE pp. 287-288",
        [8],
        ([ls.HIGHLY_ORGANIZED], [ls.HIDDEN_DEFECT]),
    ),
    Case(
        "less than 12 gains nothing",
        "DE pp. 287-288",
        [4],
        ([], []),
    ),
    Case(
        "a botch adds a Hidden Defect",
        "DE pp. 287-288",
        [0, 0],
        ([ls.HIDDEN_DEFECT], []),
    ),
]


@table(ORGANIZING)
def test_refining_roll(case: Case) -> None:
    """Intelligence 2 + Magic Theory 5 + the die."""
    worker = magus(intelligence=2, abilities={MT: 5})
    assert _rolled(worker, ls.REFINE, case.inputs) == case.expected


PREDECESSOR = [
    Case(
        "short of 3 times the old Refinement keeps the Predecessor",
        "Covenants p. 118",
        [2, 2],
        [ls.PREDECESSOR],
    ),
    Case(
        "3 times the old Refinement clears the Predecessor",
        "Covenants p. 118",
        [2, 3],
        [],
    ),
]


@table(PREDECESSOR)
def test_taking_over_a_lab(case: Case) -> None:
    """Perception 0 + Magic Theory 3 against 3 x old Refinement 2."""
    gains, _ = _rolled(
        magus(abilities={MT: 3}), ls.TAKE_OVER, case.inputs, old_refinement=2
    )
    assert gains == case.expected


SPOTLESS = [
    Case("Tidy against 9 gains Spotless", "DE p. 288", [2, 6], [ls.SPOTLESS]),
    Case("Tidy short of 9 doesn't", "DE p. 288", [2, 5], []),
]


@table(SPOTLESS)
def test_tidy_roll(case: Case) -> None:
    """Tidy 3 + the die, after the refining roll (2: nothing gained)."""
    worker = magus(personality_traits=[ScoredTrait("Tidy", 3)])
    gains, _ = _rolled(worker, ls.REFINE, case.inputs)
    assert gains == case.expected


MOVING = [
    Case("packing is the first season of 3", "Covenants p. 119", 0, False),
    Case("reassembling takes a second", "Covenants p. 119", 1, False),
    Case("and a third season", "Covenants p. 119", 2, True),
]


@table(MOVING)
def test_moving_by_mundane_means(case: Case) -> None:
    laboratory = room()
    laboratory.move_seasons = case.inputs
    _, (_, work) = _work(magus(), ls.MOVE, laboratory, title="Durenmar")
    assert work is not None and work.finished is case.expected


HELPERS = [
    Case(
        "The Gift and Magic Theory 1 may help",
        "DE p. 264",
        magus(id="a", abilities={MT: 1}),
        True,
    ),
    Case(
        "Magic Theory 0 only serves",
        "DE p. 264",
        magus(id="a"),
        False,
    ),
    Case(
        "no Gift only serves",
        "DE p. 264",
        Character(
            id="g", name="Grog", type="grog", abilities=[Ability(MT, xp=ability_xp(1))]
        ),
        False,
    ),
]


@table(HELPERS)
def test_who_may_assist(case: Case) -> None:
    assert ls.can_assist(case.inputs) is case.expected


SERVANT = [
    Case("a servant adds half Intelligence to Safety", "Covenants p. 116", "safety", 1),
    Case("a servant adds 1 to Aesthetics", "Covenants p. 116", "aesthetics", 1),
]


@table(SERVANT)
def test_a_servant(case: Case) -> None:
    """Intelligence +1: half, rounded up, is 1."""
    grog = Character(id="g", name="Grog", type="grog")
    grog.characteristics.intelligence = 1
    laboratory = room(ls.servant_instance(grog))
    assert characteristic(laboratory, case.inputs) == case.expected


def test_a_servant_adds_1_to_mentem() -> None:
    """Covenants p. 116: a servant gives the lab +1 Mentem."""
    grog = Character(id="g", name="Grog", type="grog")
    assert scores(room(ls.servant_instance(grog))) == {"Mentem": 1}
