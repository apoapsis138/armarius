"""What lessons need and what they give, by the book's rules (DE pp. 376-378 and
383), worked out from everyone in them."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest
from conftest import INFO, MAY_CAST
from lesson_kit import (
    AWARENESS,
    LATIN,
    OCCITAN,
    TEACHING_IT,
    XP,
    person,
    scores,
    taught,
    teaching,
    trained,
    training,
)
from season_kit import SPRING

from armarius.catalog import load_definitive_edition
from armarius.records import (
    AbilityXp,
    Activity,
    ArtXp,
    Character,
    Chosen,
    DaysHurt,
    PlanSubject,
    SagaDate,
    TakenEntry,
    Wound,
)
from armarius.rules import (
    NO_AURA,
    NO_TIME_LOST,
    InLesson,
    Lesson,
    RuleContext,
    TimeLost,
    places_in,
    season_gains,
    season_hindrance,
    season_study,
    season_use,
    seasons_until,
    unattended,
)
from armarius.rules.breakdown import Breakdown
from armarius.rules.study import Study, source_quality

IGNEM = PlanSubject(art="ignem")
SMITH = PlanSubject(ability_id="ab_craft", detail="Smith")
ARTES = PlanSubject(ability_id="ab_artes_liberales")
SIGHT = PlanSubject(ability_id="ab_second_sight")
GIFT = (TakenEntry(id="vf_the_gift", copy_id="gift"),)
LOGIC = TakenEntry(
    id="vf_academic_concentration", choices=(Chosen(blank="subject", value="logic"),)
)
PUISSANT_TEACHER = TakenEntry(
    id="vf_puissant_ability", choices=(Chosen(blank="ability", value="ab_teaching"),)
)
TEACHER = person("otto", "Otto", abilities=scores(awareness=6, teaching=2))
ANN = person("ann", "Ann")


def context(who: Character) -> RuleContext:
    return RuleContext(
        saga=INFO, character=who, aura=NO_AURA, catalog=load_definitive_edition()
    )


def others(count: int, **said: Any) -> tuple[Character, ...]:
    return tuple(person(f"o{n}", f"Other {n}", **said) for n in range(count))


def learning(
    student: Character,
    teacher: Character = TEACHER,
    given: Activity | None = None,
    *rest: Character,
    covers: bool = True,
    days_away: int = 0,
) -> RuleContext:
    """`student` in the lesson `teacher`, away for `days_away` of it, gives to them
    and the `rest`."""
    lesson = Lesson(
        season=SPRING,
        teacher=InLesson(context=context(teacher), days_away=days_away),
        activity=given or teaching(),
        parma_covers_students=covers,
        students=tuple(InLesson(context=context(one), days_away=0) for one in rest),
    )
    return replace(context(student), lesson=lesson)


def xp(
    student: Character,
    teacher: Character = TEACHER,
    given: Activity | None = None,
    *rest: Character,
    covers: bool = True,
) -> int:
    """What the lesson gives them; 0 if nothing. AssertionError if they can't."""
    given = given or teaching()
    around = learning(student, teacher, given, *rest, covers=covers)
    takes = taught if given.name == "teaching" else trained
    doing = takes(given.subjects[0])
    assert season_hindrance(around, doing) is None
    return sum(each.xp for each in season_gains(around, doing))


def why_not(
    student: Character,
    teacher: Character = TEACHER,
    given: Activity | None = None,
    *rest: Character,
) -> str:
    given = given or teaching()
    takes = taught if given.name == "teaching" else trained
    stops = season_hindrance(
        learning(student, teacher, given, *rest), takes(given.subjects[0])
    )
    return stops.words if stops else ""


def test_a_class_adds_to_communication_and_teaching_by_its_size():
    """DE p. 378: Communication + Teaching + 3, and +6, +3 or nothing."""
    clear = replace(TEACHER, communication=2)
    assert xp(ANN, clear) == 2 + 2 + 3 + 6
    assert xp(ANN, clear, None, *others(1)) == 2 + 2 + 3 + 3
    assert xp(ANN, clear, None, *others(2)) == 2 + 2 + 3
    # One who can't come, or has nothing to learn from it, is no part of it.
    knows = others(1, abilities=scores(awareness=6))
    assert xp(ANN, clear, None, *knows) == 2 + 2 + 3 + 6


def test_how_many_a_teacher_has_room_for():
    """DE p. 378: Teaching x 5, or one at 0, and one for an Art."""
    none = person("otto", "Otto", abilities=scores(awareness=6))
    assert places_in(context(none), teaching()) == 1
    assert places_in(context(TEACHER), teaching()) == 10
    assert places_in(context(TEACHER), teaching(IGNEM)) == 1
    assert places_in(context(TEACHER), training(SMITH)) == 1
    full = "The lesson has no place left."
    assert why_not(ANN, TEACHER, None, *others(9)) == ""
    assert why_not(ANN, TEACHER, None, *others(10)) == full


def test_a_specialty_in_teaching_makes_room_for_five_more():
    """It adds to the score before that is multiplied (DE pp. 157, 378)."""
    held = [
        replace(each, specialty="children") if each.id == "ab_teaching" else each
        for each in TEACHER.abilities
    ]
    kind = replace(TEACHER, abilities=tuple(held))
    with_it = teaching(with_specialty=True)
    assert places_in(context(kind), with_it) == 15
    assert xp(ANN, kind, with_it) == xp(ANN, kind) + 1
    # Left off again, those who came for the last places find none.
    assert why_not(ANN, kind, with_it, *others(10)) == ""
    assert why_not(ANN, kind, teaching(), *others(10)) != ""
    stops = season_hindrance(context(TEACHER), with_it)
    assert stops and stops.words == "They have no specialty in Teaching."


def test_a_student_isnt_told_which_specialty_their_teacher_has(
    monkeypatch: pytest.MonkeyPatch,
):
    held = [replace(each, specialty="children") for each in TEACHER.abilities]
    kind = replace(TEACHER, abilities=tuple(held))
    asked: list[Study] = []

    def heard(context: RuleContext, study: Study) -> Breakdown:
        asked.append(study)
        return source_quality(context, study)

    monkeypatch.setattr(season_study, "source_quality", heard)
    xp(ANN, kind, teaching(with_specialty=True))
    labels = [line.label for line in asked[0].quality]
    assert "Specialty" in labels
    assert not [each for each in labels if "children" in each]


@pytest.mark.parametrize(
    ("abilities", "subject", "why"),
    [
        (scores(awareness=1), AWARENESS, "They need a score of 2 in it to teach it."),
        (scores(), IGNEM, "They need a score of 5 in it to teach it."),
    ],
)
def test_the_least_a_teacher_needs(
    abilities: tuple[AbilityXp, ...], subject: PlanSubject, why: str
):
    """DE p. 378: a score of 2 in an Ability, or of 5 in an Art."""
    low = person("otto", "Otto", gifted=True, abilities=abilities)
    low = replace(low, arts=(ArtXp(art="ignem", xp=10),))
    stops = season_hindrance(context(low), teaching(subject))
    assert stops and stops.words == why
    if subject.art is None:
        stops = season_hindrance(context(low), training(subject))
        assert stops and stops.words == why


def test_nobody_learns_beyond_their_teacher():
    """DE p. 376: no score above the source's, nor experience towards the next."""
    known = person("ann", "Ann", abilities=scores(awareness=3))
    near = replace(known, abilities=(*scores(), AbilityXp(id="ab_awareness", xp=28)))
    low = person("otto", "Otto", abilities=scores(awareness=3, teaching=2))
    assert (
        why_not(known, low) == "Their teacher needs a higher score in it than theirs."
    )
    assert xp(near, low) == XP[3] - 28


def test_teacher_and_class_need_one_language_between_them():
    """DE p. 378, and the one that exposes the teacher is the one they use."""
    both = scores(awareness=6, teaching=2, dead_language=2)
    scholar = person("otto", "Otto", abilities=both)
    latin = person("bea", "Bea", abilities=scores(living_language=0, dead_language=1))
    bilingual = person("ann", "Ann", abilities=scores(dead_language=1))
    no_language = "The teacher and the whole class need one language."
    assert why_not(ANN, scholar) == why_not(latin, scholar) == ""
    assert why_not(ANN, scholar, None, latin) == no_language
    assert why_not(latin, scholar, None, ANN) == no_language
    assert why_not(bilingual, scholar, None, latin) == ""
    # Exposed to Occitan, alone or with Teaching, they teach in it.
    for exposure in ((OCCITAN,), (TEACHING_IT, OCCITAN)):
        in_occitan = teaching(AWARENESS, *exposure)
        assert why_not(ANN, scholar, in_occitan) == ""
        assert why_not(latin, scholar, in_occitan) == no_language
    stops = season_hindrance(context(scholar), teaching(AWARENESS, OCCITAN, LATIN))
    assert stops and "or the one language they teach in" in stops.words
    # A master trains one who shares none with them (DE p. 377).
    assert why_not(latin, TEACHER, training(AWARENESS)) == ""


@pytest.mark.parametrize(
    ("away", "lost", "left"),
    [
        (29, NO_TIME_LOST, 3),
        (30, NO_TIME_LOST, 2),
        (60, NO_TIME_LOST, 1),
        (30, TimeLost(months=1), 2),
        (30, TimeLost(months=2), 1),
        (60, TimeLost(months=1), 1),
    ],
)
@pytest.mark.parametrize(
    ("given", "thirds"),
    [(teaching(), (0, 4, 8, 11)), (training(AWARENESS), (0, 3, 6, 9))],
)
@pytest.mark.parametrize("wounded", [False, True])
def test_the_most_months_either_lost_come_off_what_a_student_gains(
    given: Activity,
    thirds: tuple[int, ...],
    wounded: bool,
    away: int,
    lost: TimeLost,
    left: int,
):
    """A third each, rounded up (DE p. 379), whether the teacher was away or badly
    wounded. Their lesser wounds halve nothing of a student's (DE p. 405)."""
    doing = (taught if given.name == "teaching" else trained)(AWARENESS)
    around = learning(ANN, TEACHER, given, days_away=away)
    if wounded:
        end = SagaDate(year=1220, month=5, day=31)
        days = DaysHurt(until=end, moderate=31, severe=away)
        around = learning(ANN, replace(TEACHER, days_hurt=days), given)
    (gain,) = season_gains(around, doing, lost)
    assert gain.xp == thirds[left]
    hurt = TimeLost(months=3 - left, halved=True)
    assert season_gains(around, doing, replace(lost, halved=True)) == season_gains(
        learning(ANN, TEACHER, given), doing, hurt
    )
    # How long a score takes is worked out with no months lost in any season.
    assert [
        seasons_until(each, doing, 4, 40)
        for each in (around, learning(ANN, TEACHER, given))
    ] == [-(-XP[4] // thirds[3])] * 2


def test_training_is_the_masters_score_and_three():
    """DE pp. 377-378. What they add when they use it isn't passed on (p. 105)."""
    smith = AbilityXp(id="ab_craft", detail="Smith", xp=XP[4])
    master = person("otto", "Otto", abilities=(smith,))
    assert xp(ANN, master, training(SMITH)) == 4 + 3
    puissant = TakenEntry(
        id="vf_puissant_ability",
        choices=(Chosen(blank="ability", value="ab_craft", detail="Smith"),),
    )
    better = replace(master, virtues_and_flaws=(puissant,))
    assert xp(ANN, better, training(SMITH)) == 4 + 3
    assert season_use(context(master), training(SMITH)) == "work"
    assert season_use(context(ANN), trained(SMITH)) == "free"
    (gain,) = season_gains(context(master), training(SMITH))
    assert (gain.subject, gain.xp) == (SMITH, 2)
    # Used in Teaching, a Puissant Ability counts.
    told = replace(TEACHER, virtues_and_flaws=(PUISSANT_TEACHER,))
    assert xp(ANN, told) == xp(ANN) + 2


def test_a_month_badly_hurt_stops_the_training_of_a_craft_alone():
    """DE pp. 377, 405: a craft's master works at it, and a teacher doesn't."""
    hurt = TimeLost(halved=True, no_labor=True)
    master = context(
        person(
            "otto",
            "Otto",
            abilities=(
                *scores(awareness=6, teaching=2),
                AbilityXp(id="ab_craft", detail="Smith", xp=XP[4]),
            ),
        )
    )
    assert season_hindrance(master, training(SMITH), hurt) is not None
    for given in (teaching(), training(AWARENESS), teaching(SMITH)):
        assert season_hindrance(master, given, hurt) is None


def test_whose_subject_it_is_changes_training_alone():
    """Academic Concentration: +3 or -1 (DE p. 69), for the master who has it."""
    learned = scores(artes_liberales=4, teaching=2)
    master = person("otto", "Otto", abilities=learned, virtues_and_flaws=(LOGIC,))
    asked = season_hindrance(context(master), training(ARTES))
    assert asked and asked.words.startswith("Say whether the lesson is in the subject")
    pupil = person(
        "ann",
        "Ann",
        virtues_and_flaws=(LOGIC, TakenEntry(id="vf_educated", copy_id="school")),
    )
    assert xp(pupil, master, training(ARTES, in_their_subject=True)) == 4 + 3 + 3
    assert xp(pupil, master, training(ARTES, in_their_subject=False)) == 4 + 3 - 1
    plain = replace(master, virtues_and_flaws=())
    assert xp(pupil, plain, training(ARTES)) == 4 + 3
    assert xp(pupil, master, teaching(ARTES)) == xp(pupil, plain, teaching(ARTES))


def test_an_art_is_taught_to_one_alone():
    """DE p. 378."""
    magi: dict[str, Any] = {"gifted": True, "type": "magus"}
    able, arts = scores(parma_magica=1), (ArtXp(art="ignem", xp=15),)
    master = person("otto", "Otto", **magi, abilities=able, arts=arts)
    one, two = (person(who, who.title(), **magi) for who in ("ann", "bea"))
    # Communication 0 + 3 + 6.
    assert xp(one, master, teaching(IGNEM)) == 9
    assert why_not(one, master, teaching(IGNEM), two) == "The lesson has no place left."


@pytest.mark.parametrize(
    ("held", "expected"), [("vf_good_teacher", 11 + 5), ("vf_incomprehensible", 5)]
)
def test_what_a_teacher_holds_reaches_their_students(held: str, expected: int):
    """DE pp. 83 and 134."""
    master = replace(TEACHER, virtues_and_flaws=(TakenEntry(id=held),))
    assert xp(ANN) == 11
    assert xp(ANN, master) == expected


def test_each_unprotected_gift_takes_three():
    """DE p. 270, with Parma Magica for the first of the class by name (p. 169)."""
    magus: dict[str, Any] = {"gifted": True, "type": "magus"}
    gifted = person("ann", "Ann", **magus)
    parma = replace(
        person("otto", "Otto", **magus),
        abilities=scores(awareness=6, teaching=2, parma_magica=1),
    )
    bare = replace(parma, abilities=scores(awareness=6, teaching=2))
    usual = xp(ANN)
    assert xp(gifted) == xp(ANN, bare) == usual - 3
    assert xp(gifted, bare) == usual - 6
    # Their Parma Magica protects them, and one student besides unless it is off.
    assert xp(gifted, parma) == usual
    assert xp(gifted, parma, covers=False) == usual - 3
    bea = person("bea", "Bea")
    assert xp(ANN, parma, None, bea) == usual - 3
    assert xp(bea, parma, None, ANN) == usual - 3 - 3
    # One of their own covenant is used to them, and takes no one's cover.
    home = {"covenant_id": "home"}
    ours = replace(parma, **home)
    assert xp(bea, ours, None, replace(ANN, **home)) == usual - 3


def powers(**by_id: int) -> tuple[AbilityXp, ...]:
    return tuple(AbilityXp(id=f"ab_{i}", xp=XP[n]) for i, n in by_id.items())


def test_what_first_learning_a_supernatural_ability_takes():
    """The book's example needs a Source Quality of 12, and of 27 once their Arts
    are open (DE p. 383)."""
    known = powers(shapeshifter=3, dowsing=4)
    wise = person("ann", "Ann", virtues_and_flaws=GIFT)
    able = replace(wise, abilities=(*scores(), *known))

    def teacher(score: int) -> Character:
        taught_well = AbilityXp(id="ab_teaching", xp=5 * score * (score + 1) // 2)
        sees = AbilityXp(id="ab_second_sight", xp=XP[6])
        return person("otto", "Otto", abilities=(*scores(), sees, taught_well))

    sight = teaching(SIGHT)
    # Teaching 20 + 3 + 6, less 3 for The Gift.
    assert xp(wise, teacher(20), sight) == 26
    # Teaching 6 makes the 12, and gives the 5 that are needed.
    assert xp(able, teacher(6), sight) == 12 - 3 - 4
    assert xp(able, teacher(5), sight) == 0
    magus = replace(able, type="magus", virtues_and_flaws=MAY_CAST)
    assert xp(magus, teacher(21), sight) == 27 - 3 - 4 - 15
    assert xp(magus, teacher(20), sight) == 0
    # Trained in it, by a master whose score is 6: 9, less The Gift.
    assert xp(wise, teacher(1), training(SIGHT)) == 6 + 3 - 3
    # Once it is theirs, it is learned as any other is.
    again = replace(magus, abilities=(*magus.abilities, *powers(second_sight=1)))
    assert xp(again, teacher(20), sight) == 26
    # Arts that come to more than 15 take all they come to.
    arts = (ArtXp(art="ignem", xp=210), ArtXp(art="creo", xp=1))
    assert xp(replace(magus, arts=arts), teacher(35), sight) == 41 - 7 - 21


def test_who_may_first_learn_a_supernatural_ability_and_how():
    sees = person(
        "otto", "Otto", abilities=(*scores(teaching=2), *powers(second_sight=6))
    )
    assert why_not(ANN, sees, teaching(SIGHT)) != ""
    wise = person("ann", "Ann", virtues_and_flaws=GIFT)
    assert why_not(wise, sees, teaching(SIGHT)) == ""
    holy = PlanSubject(ability_id="ab_sense_holiness_and_unholiness")
    saint = replace(
        sees, abilities=(*sees.abilities, AbilityXp(id=str(holy.ability_id), xp=XP[6]))
    )
    assert why_not(wise, saint, teaching(holy)) != ""
    alone = Activity(name="exposure", subjects=(SIGHT,))
    assert season_hindrance(context(wise), alone) is not None


def test_a_teacher_who_cant_come_gives_no_lesson():
    felled = Wound(
        id="w1",
        level="Incapacitating",
        cause="injury",
        day_taken=INFO.date,
        interval_from=INFO.date,
    )
    words = "Their teacher can't teach anyone."
    assert why_not(ANN, replace(TEACHER, wounds=(felled,))) == words
    assert why_not(ANN, replace(TEACHER, play_state="In Creation")) == words
    assert unattended(context(TEACHER), teaching()) is not None
    assert unattended(context(ANN), taught()) is None
    (gain,) = season_gains(context(TEACHER), teaching(), NO_TIME_LOST)
    assert (gain.subject, gain.xp) == (TEACHING_IT, 2)
