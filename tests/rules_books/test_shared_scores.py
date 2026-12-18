"""The scores every rule reads, as the books state them: a score from its
experience (DE pp. 30, 49), Reputations grown and replaced by deeds (DE
pp. 386-387) and what they do to a covenant's Loyalty (Covenants p. 40),
the scores a Virtue changes (DE pp. 73, 105, 122, 436) and a workshop's
Labor Point multiplier (City & Guild p. 38)."""

from __future__ import annotations

from typing import Any

from ars_magica_manager.models import (
    Character,
    Characteristics,
    Condition,
    Modifier,
    Progress,
    ScoredTrait,
    SeasonPlan,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import (
    characteristics,
    confidence,
    reputations,
    scores,
    xp,
)
from ars_magica_manager.rules.season_work import base

from .cases import Case, magus, table

A, AB = xp.ART_FACTOR, xp.ABILITY_FACTOR

XP_COSTS = [
    Case("an Art's score 3 costs 6 xp", "DE p. 49", (3, A), 6),
    Case("an Ability's score 2 costs 15 xp", "DE p. 49", (2, AB), 15),
    Case("an Ability's score 5 costs 75 xp", "DE p. 49", (5, AB), 75),
    Case("a score of 0 costs nothing", "DE p. 49", (0, AB), 0),
    Case("a score below 0 costs nothing", "DE p. 49", (-1, AB), 0),
]


@table(XP_COSTS)
def test_what_a_score_costs(case: Case) -> None:
    assert xp.xp_for_score(*case.inputs) == case.expected


SCORES_FROM_XP = [
    Case("an Art with no xp is 0", "DE p. 49", (0, A), 0),
    Case("5 xp buy an Art 2, short of 3 at 6", "DE p. 49", (5, A), 2),
    Case("14 xp buy an Ability 1, short of 2", "DE p. 49", (14, AB), 1),
    Case("15 xp buy an Ability 2", "DE p. 49", (15, AB), 2),
    Case("less than no xp buys 0", "DE p. 49", (-3, A), 0),
]


@table(SCORES_FROM_XP)
def test_the_score_xp_buys(case: Case) -> None:
    assert xp.score_from_xp(*case.inputs) == case.expected


TYPED_PAIRS = [
    Case(
        "0 with no xp is 0", "DE p. 49", {"level": 0, "xp": 0, "factor": AB}, (0, False)
    ),
    Case(
        "2 with its own total keeps it",
        "DE p. 49",
        {"level": 2, "xp": 15, "factor": AB},
        (15, False),
    ),
    Case(
        "1 (3) is 3 xp toward 2",
        "DE p. 30",
        {"level": 1, "xp": 3, "factor": AB},
        (8, False),
    ),
    Case(
        "1 with no xp toward 2 is 1",
        "DE p. 30",
        {"level": 1, "xp": 0, "factor": AB},
        (5, False),
    ),
    Case(
        "2 (10) is 10 xp toward 3",
        "DE p. 30",
        {"level": 2, "xp": 10, "factor": AB},
        (25, False),
    ),
]


@table(TYPED_PAIRS)
def test_a_score_and_xp_typed_apart(case: Case) -> None:
    assert xp.migrate_level_xp(**case.inputs) == case.expected


def test_a_pair_the_book_cant_read_keeps_the_score_and_is_reported() -> None:
    assert xp.migrate_level_xp(0, 5, AB) == (0, True)
    assert xp.migrate_level_xp(0, 7, AB) == (0, True)
    assert xp.migrate_level_xp(1, -1, AB) == (5, True)


def _rep(score: int, deeds: int = 0, *, name: str = "Brave", **kw: Any) -> ScoredTrait:
    return ScoredTrait(name=name, score=score, deeds=deeds, **kw)


DEEDS = [
    Case(
        "ten deeds raise 1 to 2",
        "DE p. 386",
        {"score": 1, "held": 0, "added": 10},
        (1, 2, 0),
    ),
    Case(
        "nine deeds leave 1 short of 2",
        "DE p. 386",
        {"score": 1, "held": 0, "added": 9},
        (0, 1, 9),
    ),
    Case(
        "no deed adds nothing",
        "DE p. 386",
        {"score": 1, "held": 9, "added": 0},
        (0, 1, 9),
    ),
    Case(
        "fewer than none add nothing",
        "DE p. 386",
        {"score": 1, "held": 9, "added": -3},
        (0, 1, 9),
    ),
    Case(
        "a bad one grows worse",
        "DE p. 386",
        {"score": -1, "held": 0, "added": 10},
        (1, -2, 0),
    ),
    Case(
        "five deeds bring 0 to 1",
        "DE p. 386",
        {"score": 0, "held": 0, "added": 5},
        (1, 1, 0),
    ),
]


@table(DEEDS)
def test_deeds_grow_a_reputation(case: Case) -> None:
    asked = case.inputs
    reputation = _rep(asked["score"], asked["held"])
    gained = confidence.add_deeds(reputation, asked["added"])
    assert (gained, reputation.score, reputation.deeds) == case.expected


def _known_for(*held: ScoredTrait) -> Character:
    return Character(id="c", name="C", type="companion", reputations=list(held))


def test_a_deed_counts_toward_the_reputation_already_held() -> None:
    character = _known_for(_rep(1, 9))
    found = confidence.deed_toward(character, "Brave")
    assert (len(character.reputations), found.score, found.deeds) == (1, 2, 0)


def test_a_first_deed_starts_a_reputation_of_its_name() -> None:
    character = _known_for(_rep(1, 9))
    found = confidence.deed_toward(character, "Cruel", bad=True)
    assert character.reputations[-1] is found
    assert (found.name, found.score, found.deeds, found.bad) == ("Cruel", 0, 1, True)


def _new_and_old(
    new: tuple[int, int], old: tuple[int, int], **kw: Any
) -> tuple[ScoredTrait, ScoredTrait]:
    return _rep(*new, name="Kind", replaces="Cruel"), _rep(*old, name="Cruel", **kw)


REPLACING = [
    Case(
        "a supporting deed counts toward the new one",
        "DE p. 387",
        {
            "new": (1, 9),
            "old": (-2, 0),
            "supporting": 1,
            "general": 0,
            "lower_old": False,
        },
        (confidence.Replacing(1, 0, 0), (2, 0), (-2, 0)),
    ),
    Case(
        "a general deed counts toward the old one while it leads",
        "DE p. 387",
        {
            "new": (1, 0),
            "old": (-2, 14),
            "supporting": 0,
            "general": 1,
            "lower_old": False,
        },
        (confidence.Replacing(0, 1, 0), (1, 0), (-3, 0)),
    ),
    Case(
        "a general deed counts toward the new one once it passes",
        "DE p. 387",
        {
            "new": (3, 19),
            "old": (-2, 0),
            "supporting": 0,
            "general": 1,
            "lower_old": False,
        },
        (confidence.Replacing(1, 0, 0), (4, 0), (-2, 0)),
    ),
    Case(
        "a general deed counts toward the new one when the old is 0",
        "DE p. 387",
        {
            "new": (0, 4),
            "old": (0, 0),
            "supporting": 0,
            "general": 1,
            "lower_old": False,
        },
        (confidence.Replacing(1, 0, 0), (1, 0), (0, 0)),
    ),
    Case(
        "a rise once ahead may lower the old one instead",
        "DE p. 387",
        {
            "new": (3, 19),
            "old": (-2, 0),
            "supporting": 1,
            "general": 0,
            "lower_old": True,
        },
        (confidence.Replacing(0, 0, 1), (3, 0), (-1, 0)),
    ),
    Case(
        "a general deed once ahead may lower the old one",
        "DE p. 387",
        {
            "new": (3, 19),
            "old": (-2, 0),
            "supporting": 0,
            "general": 1,
            "lower_old": True,
        },
        (confidence.Replacing(0, 0, 1), (3, 0), (-1, 0)),
    ),
    Case(
        "a deed short of a rise lowers nothing",
        "DE p. 387",
        {
            "new": (3, 10),
            "old": (-2, 0),
            "supporting": 1,
            "general": 0,
            "lower_old": True,
        },
        (confidence.Replacing(0, 0, 0), (3, 11), (-2, 0)),
    ),
    Case(
        "a deed one short of a rise lowers nothing",
        "DE p. 387",
        {
            "new": (3, 18),
            "old": (-2, 0),
            "supporting": 1,
            "general": 0,
            "lower_old": True,
        },
        (confidence.Replacing(0, 0, 0), (3, 19), (-2, 0)),
    ),
    Case(
        "an old one at 0 is lowered no further",
        "DE p. 387",
        {
            "new": (3, 19),
            "old": (0, 0),
            "supporting": 1,
            "general": 0,
            "lower_old": True,
        },
        (confidence.Replacing(1, 0, 0), (4, 0), (0, 0)),
    ),
]


@table(REPLACING)
def test_a_new_reputation_replaces_a_bad_one(case: Case) -> None:
    asked = dict(case.inputs)
    new, old = _new_and_old(asked.pop("new"), asked.pop("old"))
    done = confidence.count_replacing(new, old, **asked)
    assert (done, (new.score, new.deeds), (old.score, old.deeds)) == case.expected


def test_a_bad_reputation_kept_positive_is_lowered_toward_0() -> None:
    """An Academic Bad Reputation keeps a positive score (Art & Academe p.
    103), and lowering it takes it toward 0 too (DE p. 387)."""
    new, old = _new_and_old((3, 19), (1, 0), bad=True)
    done = confidence.count_replacing(new, old, 1, 0, lower_old=True)
    assert (done, old.score) == (confidence.Replacing(0, 0, 1), 0)


def test_nothing_is_replaced_without_the_named_reputation() -> None:
    new = _rep(1, name="Kind", replaces="Cruel")
    assert confidence.replaced([_rep(2, name="Brave"), new], new) is None


def test_an_old_reputation_lowered_to_0_is_gone_and_no_other() -> None:
    """DE p. 387: only the replaced one at 0 goes; a Reputation at 0 that
    replaces nothing stays."""
    new, old = _new_and_old((2, 0), (0, 0))
    fresh = _rep(0, 3, name="Fresh")
    held = [new, old, fresh]
    assert confidence.drop_spent(held) == ["Cruel"]
    assert held == [new, fresh]
    assert new.replaces == ""


def test_spending_no_confidence_takes_none() -> None:
    character = magus()
    confidence.award(character, 3)
    assert confidence.spend(character, 0) == 0
    assert character.background.confidence_points == 3


def test_confidence_typed_is_kept() -> None:
    character = magus()
    confidence.set_points(character, 4)
    assert character.background.confidence_points == 4


GOOD_OR_BAD = [
    Case("a positive score is good", "DE p. 28", _rep(1), (True, False)),
    Case("a score of 0 is neither", "DE p. 386", _rep(0), (False, False)),
    Case("a negative score is bad", "DE p. 28", _rep(-2), (False, True)),
    Case(
        "a Bad Academic Reputation is bad though positive",
        "Art & Academe p. 103",
        _rep(3, bad=True),
        (False, True),
    ),
]


@table(GOOD_OR_BAD)
def test_a_good_or_bad_reputation(case: Case) -> None:
    held = [case.inputs]
    assert (bool(reputations.good(held)), reputations.is_bad(case.inputs)) == (
        case.expected
    )


def test_no_good_reputation_is_a_highest_of_0() -> None:
    assert reputations.highest_good([_rep(-2)]) == 0


LOYALTY = [
    Case("each point of a bad one loses five", "Covenants p. 40", [_rep(-2)], -10),
    Case(
        "each point of a good local one gains five",
        "Covenants p. 40",
        [_rep(3, type="Local")],
        15,
    ),
    Case("an untyped one counts as local", "Covenants p. 40", [_rep(1)], 5),
    Case(
        "a good Hermetic one gains nothing",
        "Covenants p. 40",
        [_rep(3, type="Hermetic")],
        0,
    ),
    Case(
        "a bad one they don't know of loses nothing",
        "Covenants p. 40",
        [_rep(-2, known=False)],
        0,
    ),
    Case(
        "good and bad are netted",
        "Covenants p. 40",
        [_rep(3, type="Local"), _rep(-1, name="Cruel")],
        10,
    ),
]


@table(LOYALTY)
def test_reputations_and_loyalty(case: Case) -> None:
    assert reputations.loyalty_points(case.inputs) == case.expected


BOTCH_CHANGES = [
    Case("Careless adds two", "DE p. 122", {"count": 1, "change": 2}, 3),
    Case(
        "no botch dice stay none with Careless",
        "DE p. 122",
        {"count": 0, "change": 2},
        0,
    ),
    Case(
        "no botch dice stay none with Cautious",
        "DE p. 73",
        {"count": 0, "change": -3},
        0,
    ),
    Case(
        "Cautious never leaves fewer than one",
        "DE p. 73",
        {"count": 3, "change": -3},
        1,
    ),
    Case("no change leaves them", "DE p. 73", {"count": 3, "change": 0}, 3),
]


@table(BOTCH_CHANGES)
def test_a_virtue_changes_the_botch_dice(case: Case) -> None:
    assert scores.with_botch_change(**case.inputs) == case.expected


def _on(target: str, amount: float) -> Condition:
    return Condition(
        "Aid",
        modifiers=[Modifier("ability_score_effective", amount=amount, target=target)],
    )


def test_a_conditions_fraction_rounds_down() -> None:
    """DE p. 6: a fraction rounds down."""
    holder = magus(abilities={"Brawl": 2}, conditions=[_on("Brawl", 1.5)])
    assert scores.condition_parts(holder, "ability_score_effective", "Brawl") == [
        ("Aid", 1)
    ]


def test_a_conditions_negative_fraction_rounds_down_too() -> None:
    """DE p. 6: down, so -1.5 is -2."""
    holder = magus(abilities={"Brawl": 2}, conditions=[_on("Brawl", -1.5)])
    assert scores.condition_parts(holder, "ability_score_effective", "Brawl") == [
        ("Aid", -2)
    ]


def test_a_condition_that_changes_nothing_has_no_line() -> None:
    holder = magus(abilities={"Brawl": 2}, conditions=[_on("Brawl", 0)])
    assert scores.condition_parts(holder, "ability_score_effective", "Brawl") == []


def test_an_unstudied_art_is_0_to_a_threshold() -> None:
    """DE p. 105: Puissant adds to the Art at 0; without it, 0."""
    assert scores.prerequisite_art(magus(arts={}), "Vim") == 0


def test_no_names_is_no_prerequisite() -> None:
    """Errata p. 54: the best of an Ability's names, none for none."""
    assert scores.best_prerequisite(magus(), []) == 0


def test_an_ability_named_in_a_family_reads_its_entry() -> None:
    """DE p. 30: an Ability written with its subject, "Area Lore: Rhine"."""
    entry = scores.ability_def("Area Lore: Rhine")
    assert entry is not None and entry.name == "Area Lore: {region}"


CUNNING = [
    Case(
        "an animal's Intelligence is Cunning",
        "DE p. 436",
        ("intelligence", True),
        "cunning",
    ),
    Case(
        "an animal's Strength is Strength", "DE p. 436", ("strength", True), "strength"
    ),
    Case(
        "a person's Intelligence is Intelligence",
        "DE p. 436",
        ("intelligence", False),
        "intelligence",
    ),
]


@table(CUNNING)
def test_an_animals_cunning(case: Case) -> None:
    assert characteristics.shown_name(*case.inputs) == case.expected


def _crafter(*vf_ids: str) -> Character:
    return Character(
        id="w",
        name="W",
        type="companion",
        characteristics=Characteristics(intelligence=2, dexterity=3),
        virtues_flaws=[VirtueFlawInstance(vf_id, {}) for vf_id in vf_ids],
    )


LABOR_MULTIPLIER = [
    Case(
        "a Wealthy craftsman multiplies by six",
        "City & Guild p. 38",
        ("vf_wealthy",),
        6,
    ),
    Case("a Poor craftsman multiplies by two", "City & Guild p. 38", ("vf_poor",), 2),
    Case("an average craftsman multiplies by three", "City & Guild p. 38", (), 3),
]


@table(LABOR_MULTIPLIER)
def test_a_craftsmans_labor_multiplier(case: Case) -> None:
    assert base.multiplier(_crafter(*case.inputs)) == case.expected


def _plan(characteristic: Any) -> SeasonPlan:
    return SeasonPlan(
        character_id="w",
        year=1220,
        season="Spring",
        activity="exposure",
        characteristic=characteristic,
    )


def test_a_season_reads_its_own_characteristic_else_the_default() -> None:
    crafter = _crafter()
    assert base.characteristic(crafter, _plan("Dexterity"), "intelligence") == 3
    assert base.characteristic(crafter, _plan(""), "intelligence") == 2
    assert base.characteristic(crafter, _plan("Nonsense"), "intelligence") == 0


def test_progress_is_found_by_its_kind_and_name() -> None:
    crafter = _crafter()
    wanted = Progress("pilgrimage", "Rome")
    crafter.progress = [
        Progress("pilgrimage", "Compostela"),
        Progress("work", "Rome"),
        wanted,
    ]
    assert base.progress_of(crafter, "pilgrimage", "Rome") is wanted
    assert base.progress_of(crafter, "work", "Compostela") is None
