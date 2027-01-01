"""What a season teaches, worked out in the book's three steps, and what
Virtues and Flaws change of each (DE p. 376)."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import INFO, MAY_CAST, new_saga, writer_on
from hypothesis import given
from hypothesis import strategies as st
from season_kit import advance, planning, plans

from armarius.catalog import DE_BOOK, Citation, StudySource, load_definitive_edition
from armarius.commands import Applied, Desk
from armarius.records import (
    AbilityXp,
    Activity,
    ArtXp,
    Character,
    Chosen,
    CreationSpend,
    PlanGain,
    PlanSubject,
    TakenEntry,
)
from armarius.rules import (
    NO_AURA,
    NO_TIME_LOST,
    RuleContext,
    TimeLost,
    ability_score,
    art_score,
)
from armarius.rules.breakdown import Line
from armarius.rules.study import (
    Study,
    StudyGain,
    add_experience,
    source_quality,
    study_gain,
)
from armarius.store import SagaReader

AWARENESS = PlanSubject(ability_id="ab_awareness")
CHARM = PlanSubject(ability_id="ab_charm")
FRENCH = PlanSubject(ability_id="ab_living_language", detail="French")
IGNEM = PlanSubject(art="ignem")
PAGE = Citation(book=DE_BOOK, page=376, verified=True)
AFFINITY = TakenEntry(
    id="vf_affinity_with_ability",
    choices=(Chosen(blank="ability", value="ab_awareness"),),
)
FIERY = TakenEntry(
    id="vf_affinity_with_art", choices=(Chosen(blank="art", value="ignem"),)
)
SAVANT = TakenEntry(
    id="vf_savantism",
    choices=(Chosen(blank="favored ability", value="ab_awareness"),),
)


def holding(
    *held: TakenEntry | str,
    abilities: tuple[AbilityXp, ...] = (),
    arts: tuple[ArtXp, ...] = (),
    bought: tuple[CreationSpend, ...] = (),
) -> RuleContext:
    """Someone who holds those, each given whole or by its id alone."""
    entries = tuple(TakenEntry(id=e) if isinstance(e, str) else e for e in held)
    who = Character(
        id="ann",
        name="Ann",
        virtues_and_flaws=entries,
        abilities=abilities,
        arts=arts,
        creation_ledger=bought,
    )
    return RuleContext(
        saga=INFO, character=who, aura=NO_AURA, catalog=load_definitive_edition()
    )


def studied(
    learner: RuleContext,
    source: StudySource,
    quality: int,
    subject: PlanSubject = AWARENESS,
    *,
    limit: int | None = None,
    teacher: RuleContext | None = None,
    lost: TimeLost = NO_TIME_LOST,
) -> StudyGain:
    line = Line(source_id="base", label="Base", amount=quality, citation=PAGE)
    study = Study(source=source, quality=(line,), teacher=teacher)
    share = source_quality(learner, study).total
    return study_gain(learner, study, subject, share, gain_limit=limit, lost=lost)


def steps(gain: StudyGain) -> tuple[int, int, int]:
    [share] = (
        line for line in gain.advancement_total.lines if line.label == "Source Quality"
    )
    return share.amount, gain.advancement_total.total, gain.xp


@pytest.mark.parametrize(
    ("held", "subjects", "gained"),
    [
        ((), (AWARENESS,), (2,)),
        ((AFFINITY,), (AWARENESS,), (3,)),
        # "Calculate an Advancement Total for each ... separately" (DE p. 376).
        ((AFFINITY,), (AWARENESS, IGNEM), (2, 1)),
        ((FIERY,), (IGNEM,), (3,)),
    ],
)
def test_an_affinity_adds_to_what_a_season_gives(
    tmp_path: Path,
    held: tuple[TakenEntry, ...],
    subjects: tuple[PlanSubject, ...],
    gained: tuple[int, ...],
):
    """What was saved before counts for what it did, whatever they hold."""
    had = AbilityXp(id="ab_awareness", xp=10)
    who = Character(
        id="marcus",
        name="Marcus",
        abilities=(had,),
        virtues_and_flaws=(*MAY_CAST, *held),
    )
    path = new_saga(tmp_path, who)
    watching = Activity(name="exposure", subjects=subjects)
    with writer_on(path) as writer:
        asked = planning(path, Desk(), activity=watching)
        assert isinstance(writer.submit(asked).result(10), Applied)
        assert isinstance(advance(writer, path), Applied)
    gains = tuple(
        PlanGain(subject=one, xp=xp) for one, xp in zip(subjects, gained, strict=True)
    )
    [ended] = plans(path)
    assert ended.gains == gains
    with SagaReader.open(path) as saga:
        after = saga.get(Character, "marcus").record
    now = {one.id: one.xp for one in after.abilities}
    now |= {one.art: one.xp for one in after.arts}
    added = {one.subject.art or one.subject.ability_id: one.xp for one in gains}
    assert now == added | {"ab_awareness": 10 + added.get("ab_awareness", 0)}


@pytest.mark.parametrize(
    ("held", "source", "quality", "subject", "expected"),
    [
        # Apt Student, DE p. 70.
        ("vf_apt_student", "teaching", 9, AWARENESS, (14, 14, 14)),
        ("vf_apt_student", "training", 6, AWARENESS, (11, 11, 11)),
        ("vf_apt_student", "reading", 9, AWARENESS, (9, 9, 9)),
        # Book Learner, DE p. 72.
        ("vf_book_learner", "reading", 9, IGNEM, (9, 12, 12)),
        ("vf_book_learner", "teaching", 9, IGNEM, (9, 9, 9)),
        # Independent Study, DE p. 86.
        ("vf_independent_study", "practice", 4, AWARENESS, (6, 6, 6)),
        ("vf_independent_study", "adventure", 5, AWARENESS, (8, 8, 8)),
        ("vf_independent_study", "exposure", 2, AWARENESS, (2, 2, 2)),
        # Free Study, DE p. 82, and Unimaginative Learner, DE p. 148.
        ("vf_free_study", "vis", 7, IGNEM, (10, 10, 10)),
        ("vf_unimaginative_learner", "vis", 7, IGNEM, (4, 4, 4)),
        ("vf_unimaginative_learner", "vis", 1, IGNEM, (-2, -2, 0)),
        # Poor Student, DE p. 141.
        ("vf_poor_student", "teaching", 9, AWARENESS, (9, 6, 6)),
        ("vf_poor_student", "reading", 3, AWARENESS, (3, 1, 1)),
        ("vf_poor_student", "reading", 0, AWARENESS, (0, 0, 0)),
        ("vf_poor_student", "training", 3, AWARENESS, (3, 3, 3)),
        # Affinity, DE p. 69, rounds up, and is for its own subject alone.
        (AFFINITY, "practice", 5, AWARENESS, (5, 5, 8)),
        (AFFINITY, "practice", 5, CHARM, (5, 5, 5)),
        (FIERY, "vis", 5, IGNEM, (5, 5, 8)),
        (FIERY, "vis", 5, PlanSubject(art="creo"), (5, 5, 5)),
        # Linguist, DE p. 91.
        ("vf_linguist", "practice", 5, FRENCH, (5, 5, 7)),
        ("vf_linguist", "practice", 5, AWARENESS, (5, 5, 5)),
        # Savantism, DE p. 143, rounds down, and of an Art too.
        (SAVANT, "practice", 5, CHARM, (5, 2, 2)),
        (SAVANT, "vis", 5, IGNEM, (5, 2, 2)),
        (SAVANT, "practice", 5, AWARENESS, (5, 5, 5)),
        # What a teacher gives is nothing to one who learns.
        ("vf_good_teacher", "teaching", 9, AWARENESS, (9, 9, 9)),
        ("vf_incomprehensible", "teaching", 9, AWARENESS, (9, 9, 9)),
    ],
)
def test_what_a_learner_holds_changes_the_step_the_book_says(
    held: TakenEntry | str,
    source: StudySource,
    quality: int,
    subject: PlanSubject,
    expected: tuple[int, int, int],
):
    assert steps(studied(holding(held), source, quality, subject)) == expected


@pytest.mark.parametrize(
    ("held", "source", "expected"),
    [
        # Good Teacher, DE p. 83, and Incomprehensible, DE p. 134.
        ("vf_good_teacher", "teaching", (14, 14, 14)),
        ("vf_good_teacher", "training", (14, 14, 14)),
        ("vf_good_teacher", "reading", (9, 9, 9)),
        ("vf_incomprehensible", "teaching", (9, 4, 4)),
        ("vf_incomprehensible", "training", (9, 4, 4)),
        ("vf_incomprehensible", "reading", (9, 4, 4)),
        # What helps them learn is nothing to those they teach.
        ("vf_apt_student", "teaching", (9, 9, 9)),
        ("vf_poor_student", "teaching", (9, 9, 9)),
        (AFFINITY, "teaching", (9, 9, 9)),
    ],
)
def test_what_a_teacher_or_author_holds_is_for_whoever_learns(
    held: TakenEntry | str, source: StudySource, expected: tuple[int, int, int]
):
    assert steps(studied(holding(), source, 9, teacher=holding(held))) == expected


def test_what_an_author_holds_is_for_the_quality_of_the_book_they_write():
    """Good Teacher, DE p. 83."""
    made = Study(
        source="writing",
        quality=(Line(source_id="author", label="Author", amount=9, citation=PAGE),),
    )
    assert (
        source_quality(holding("vf_good_teacher", "vf_apt_student"), made).total == 12
    )
    with pytest.raises(ValueError, match="writes alone"):
        Study(source="writing", quality=(), teacher=holding())


def test_a_favored_ability_may_have_an_affinity_too_and_others_are_halved_first():
    other = TakenEntry(
        id="vf_affinity_with_ability",
        copy_id="two",
        choices=(Chosen(blank="ability", value="ab_charm"),),
    )
    who = holding(SAVANT, AFFINITY, other)
    assert steps(studied(who, "practice", 5)) == (5, 5, 8)
    assert steps(studied(who, "practice", 5, CHARM)) == (5, 2, 3)


@pytest.mark.parametrize(
    ("quality", "lost", "left"),
    [
        (4, TimeLost(halved=True), 1),
        (4, TimeLost(months=2), 1),
        (9, TimeLost(months=1), 4),
        (1, TimeLost(halved=True), 0),
        (9, TimeLost(months=3), 0),
    ],
)
def test_a_poor_student_learns_a_bit_of_whatever_time_is_left(
    quality: int, lost: TimeLost, left: int
):
    """ "If you could learn something without this Flaw, you still learn a bit"
    (DE p. 141)."""
    gain = studied(holding("vf_poor_student"), "teaching", quality, lost=lost)
    assert gain.advancement_total.total == left


@pytest.mark.parametrize(
    ("quality", "lost"),
    [(0, NO_TIME_LOST), (1, TimeLost(halved=True)), (9, TimeLost(months=3))],
)
def test_a_poor_student_loses_nothing_of_a_total_that_is_nothing(
    quality: int, lost: TimeLost
):
    gain = studied(holding("vf_poor_student"), "teaching", quality, lost=lost)
    told = [line.source_id for line in gain.advancement_total.lines]
    assert told == ["source_quality"]


@pytest.mark.parametrize(
    "lost", [TimeLost(halved=True), TimeLost(months=1), TimeLost(months=3)]
)
def test_no_time_lost_raises_a_total_below_nothing(lost: TimeLost):
    who = holding("vf_unimaginative_learner", SAVANT)
    gain = studied(who, "vis", 1, IGNEM, lost=lost)
    assert [line.amount for line in gain.advancement_total.terms] == [-2]


def test_an_unanswered_blank_halves_nothing():
    assert steps(studied(holding("vf_savantism"), "practice", 5)) == (5, 5, 5)


def test_what_is_unknown_of_a_teacher_is_not_told_to_whoever_learns():
    teacher = holding("gone:secret", "vf_good_teacher")
    gain = studied(holding("gone:own"), "teaching", 9, teacher=teacher)
    assert gain.xp == 14
    assert gain.advancement_total.unknown == ("gone:own",)


@pytest.mark.parametrize(
    ("source", "teacher"),
    [("writing", None), ("vis", "vf_good_teacher"), ("practice", "vf_good_teacher")],
)
def test_nobody_learns_by_writing_or_is_taught_by_what_has_no_teacher(
    source: StudySource, teacher: str | None
):
    with pytest.raises(ValueError):
        studied(holding(), source, 9, teacher=holding(teacher) if teacher else None)


@pytest.mark.parametrize(
    ("had", "quality", "limit", "gained"),
    [
        (0, 20, 2, 15),  # To 2, and nothing towards 3.
        (0, 15, 2, 15),
        (3, 30, 3, 27),  # Across three scores.
        (15, 9, 2, 0),
        (17, 9, 2, 0),
        (30, 9, 2, 0),
        (0, 9, 0, 0),
        (5, 4, 2, 4),
    ],
)
def test_no_study_takes_them_past_its_gain_limit(
    had: int, quality: int, limit: int, gained: int
):
    """DE p. 376, and what each score of an Ability costs, p. 49."""
    who = holding(abilities=(AbilityXp(id="ab_awareness", xp=had),))
    gain = studied(who, "teaching", quality, limit=limit)
    assert gain.xp == gained
    most = gain.experience_gained.most
    assert (most.amount if most else None) == (gained if gained < quality else None)


def test_an_affinity_takes_an_art_to_its_gain_limit_and_no_further():
    who = holding(FIERY, arts=(ArtXp(art="ignem", xp=10),))
    assert studied(who, "teaching", 8, IGNEM, limit=5).xp == 5
    assert studied(who, "teaching", 8, IGNEM).xp == 12


def test_what_an_affinity_added_in_creation_counts_towards_a_gain_limit():
    """10 bought counts for 15 (DE p. 69), which is a score of 2."""
    spend = CreationSpend(
        budget="stage_later_life", target="ab_awareness", detail="", amount=10
    )
    had = (AbilityXp(id="ab_awareness", xp=10),)
    by_hand = holding(AFFINITY, abilities=had)
    assert studied(by_hand, "teaching", 9, limit=2).xp == 5
    made = holding(AFFINITY, abilities=had, bought=(spend,))
    assert studied(made, "teaching", 9, limit=2).xp == 0


def test_no_experience_leaves_an_ability_held_at_none():
    who = holding(abilities=(AbilityXp(id="ab_awareness", xp=0),)).character
    assert add_experience(who, AWARENESS, 0) == who


SUBJECTS = st.sampled_from((AWARENESS, IGNEM))


def _score(context: RuleContext, subject: PlanSubject) -> int:
    if subject.art is not None:
        return art_score(context, subject.art)
    return max(
        (ability_score(context, a) for a in context.character.abilities), default=0
    )


def _with(context: RuleContext, subject: PlanSubject, xp: int) -> RuleContext:
    who = add_experience(context.character, subject, xp)
    return RuleContext(
        saga=context.saga, character=who, aura=NO_AURA, catalog=context.catalog
    )


@given(SUBJECTS, st.integers(0, 10**30), st.integers(0, 10**30))
def test_more_experience_never_lowers_a_score(
    subject: PlanSubject, had: int, more: int
):
    before = _with(holding(AFFINITY, FIERY), subject, had)
    assert _score(before, subject) <= _score(_with(before, subject, more), subject)


@given(SUBJECTS, st.integers(0, 400), st.integers(-5, 10**30), st.integers(0, 12))
def test_no_gain_passes_its_gain_limit_or_stops_short_of_it(
    subject: PlanSubject, had: int, quality: int, limit: int
):
    who = _with(holding(AFFINITY, FIERY), subject, had)
    free = studied(who, "teaching", quality, subject).xp
    held = studied(who, "teaching", quality, subject, limit=limit).xp
    was, now = _score(who, subject), _score(_with(who, subject, held), subject)
    assert 0 <= held <= free
    assert now <= max(was, limit)
    if held < free and was < limit:
        assert now == limit
        assert _score(_with(who, subject, held - 1), subject) < limit
