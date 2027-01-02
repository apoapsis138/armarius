"""What single Virtues and Flaws give to a season's study, and where they stop it
(DE pp. 75-146)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    MAY_CAST,
    Falls,
    assert_refused_unchanged,
    diary_read,
    new_saga,
    writer_on,
)
from lesson_kit import (
    AWARENESS,
    HALL,
    HOME,
    LATIN,
    OTTO,
    person,
    scores,
    taught,
    teaching,
    training,
)
from season_kit import LOST, SPRING, THEORY, advance, planning, plans

from armarius.calendarium import SeasonYear
from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Applied,
    Command,
    ConfirmDecidedRoll,
    Desk,
    RecordsRead,
    Refused,
    RollAbility,
    SeasonRuling,
    Seat,
    SingleWriter,
    SpendConfidence,
    UndoAdvance,
)
from armarius.port import character_sheet, planned_seasons
from armarius.port.forms import Answer, Asked, Question
from armarius.port.plan_season import PlanSeasonForm
from armarius.port.season_questions import subject_key
from armarius.records import (
    AbilityXp,
    Activity,
    ActivityName,
    Art,
    ArtXp,
    Book,
    BookWork,
    Character,
    Chosen,
    Grant,
    PlanSubject,
    Season,
    SeasonPlan,
    TakenEntry,
)
from armarius.rules import NO_AURA
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader, SagaStore

SUMMER, AUTUMN, WINTER = (
    SeasonYear("Summer", 1220),
    SeasonYear("Autumn", 1220),
    SeasonYear("Winter", 1220),
)
NEXT_SPRING = SeasonYear("Spring", 1221)
FOUR_FORMS: tuple[Art, ...] = ("animal", "corpus", "herbam", "vim")


def taken(vf_id: str, **choices: str) -> TakenEntry:
    return TakenEntry(
        id=vf_id,
        copy_id=vf_id,
        choices=tuple(
            Chosen(blank=blank.replace("_", " "), value=value)
            for blank, value in choices.items()
        ),
    )


VEILED = replace(HOME, id="veiled", name="Val-Negra", known=False)
ELEMENTAL = taken("vf_elemental_magic")
INSIGHT = taken("vf_secondary_insight")
ONCE = taken("vf_master_of_none")


def magus(*held: TakenEntry, **said: Any) -> Character:
    """One who can read a Latin book and learn an Art."""
    usual: dict[str, Any] = {
        "type": "magus",
        "abilities": scores(dead_language=4, artes_liberales=1, magic_theory=3),
        "covenant_id": "home",
    }
    return person(
        "marcus", "Marcus", virtues_and_flaws=(*MAY_CAST, *held), **(usual | said)
    )


def about(subject: PlanSubject, quality: int = 13) -> Book:
    return Book(
        id="summa",
        title="On One Thing",
        kind="summa",
        subject=subject,
        quality=quality,
        level=20,
        language="Latin",
        covenant_id="home",
    )


def art(name: Art) -> PlanSubject:
    return PlanSubject(art=name)


def reads(subject: PlanSubject, **said: Any) -> dict[str, Any]:
    """What to ask of a season with the one book there is."""
    activity = Activity(name="reading", subjects=(subject,), **said)
    return {"activity": activity, "book_id": "summa"}


def watches(*subjects: PlanSubject) -> dict[str, Any]:
    return {"activity": Activity(name="exposure", subjects=subjects)}


def copies(subject: PlanSubject) -> dict[str, Any]:
    """What to ask of a season copying it, with Exposure to `subject`."""
    work = BookWork(exposure=(subject,))
    activity = Activity(name="copying")
    return {"activity": activity, "work": work, "source_ids": ("summa",)}


def now_is(path: Path, who: Character) -> None:
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(who)


def done(writer: SingleWriter, asked: Command | UndoAdvance) -> None:
    result = writer.submit(asked).result(10)
    assert isinstance(result, Applied), result


def gained(path: Path, season: SeasonYear = SPRING) -> dict[str, int]:
    """What that season gave, by the Art or the Ability's id."""
    (plan,) = (
        each for each in plans(path) if SeasonYear(each.season, each.year) == season
    )
    return {g.subject.art or g.subject.ability_id or "": g.xp for g in plan.gains}


def spent(
    tmp_path: Path, who: Character, asked: dict[str, Any], *books: Book
) -> dict[str, int]:
    """What Spring gave them, spent so."""
    path = new_saga(tmp_path, HALL, HOME, who, *books)
    with writer_on(path) as writer:
        done(writer, planning(path, Desk(), **asked))
        assert isinstance(advance(writer, path), Applied)
    return gained(path)


def the_same(arts: Iterable[Art], xp: int) -> dict[str, int]:
    return dict.fromkeys(arts, xp)


def test_elemental_magic_shares_half_the_source_quality_and_undo_takes_it_back(
    tmp_path: Path,
):
    """The book's own example: 13 gives 7 (DE p. 77). "If a source directly grants
    experience points, nothing modifies the number" (DE p. 376), so an Affinity
    raises only what is studied."""
    who = magus(ELEMENTAL, taken("vf_affinity_with_art", art="auram"))
    path = new_saga(tmp_path, HALL, HOME, who, about(art("ignem")))
    with writer_on(path) as writer:
        done(writer, planning(path, Desk(), **reads(art("ignem"))))
        assert isinstance(advance(writer, path), Applied)
        assert gained(path) == {"ignem": 13} | the_same(("aquam", "auram", "terram"), 7)
        with SagaReader.open(path) as saga:
            arts = saga.get(Character, "marcus").record.arts
            told = diary_read(saga, Viewer("other", "storyguide"))
        assert {each.art: each.xp for each in arts}["terram"] == 7
        assert (
            "Marcus spent Spring 1220 in Reading about Ignem. They gained 34 experience "
            "in all: 13 in Ignem, 7 in Aquam, 7 in Auram and 7 in Terram."
        ) in [entry.words for entry in told]
        done(writer, UndoAdvance(actor=Desk()))
    with SagaReader.open(path) as saga:
        assert saga.get(Character, "marcus").record == who
    (again,) = plans(path)
    assert (again.applied, again.gains) == (False, ())


@pytest.mark.parametrize(
    ("asked", "gave"),
    [
        (watches(art("ignem")), {"ignem": 2, "aquam": 1, "auram": 1, "terram": 1}),
        # Split between two, it is dedicated to neither.
        (watches(art("ignem"), THEORY), {"ignem": 1, "ab_magic_theory": 1}),
        (watches(art("corpus")), {"corpus": 2}),
    ],
)
def test_what_exposure_gives_one_with_elemental_magic(
    tmp_path: Path, asked: dict[str, Any], gave: dict[str, int]
):
    assert spent(tmp_path, magus(ELEMENTAL), asked) == gave


def test_magian_lineage_shares_with_its_other_abilities_but_none_they_cant_use(
    tmp_path: Path,
):
    """DE p. 92: experience for a Supernatural Ability they have no access to is
    lost."""
    lineage = taken(
        "vf_major_magian_lineage",
        first_ability="ab_magic_theory",
        second_ability="ab_magic_lore",
        third_ability="ab_second_sight",
    )
    gave = spent(tmp_path, magus(lineage), reads(THEORY), about(THEORY))
    assert gave == {"ab_magic_theory": 13, "ab_magic_lore": 7}


@pytest.mark.parametrize(
    ("studied", "picks", "gave"),
    [
        ("creo", FOUR_FORMS, {"creo": 13} | the_same(FOUR_FORMS, 1)),
        ("creo", FOUR_FORMS[:3], None),
        ("creo", (*FOUR_FORMS, "mentem"), None),
        ("vim", ("creo", "rego"), {"vim": 13, "creo": 1, "rego": 1}),
        ("vim", ("creo",), None),
        ("vim", (), None),
    ],
)
def test_secondary_insight_gives_one_in_each_art_picked_and_wants_them_all(
    tmp_path: Path, studied: Art, picks: tuple[Art, ...], gave: dict[str, int] | None
):
    """DE pp. 106-107. An Affinity doesn't raise the one."""
    who = magus(INSIGHT, taken("vf_affinity_with_art", art="corpus"))
    asked = reads(art(studied), secondary_insight_arts=picks)
    if gave is not None:
        assert spent(tmp_path, who, asked, about(art(studied))) == gave
        return
    path = new_saga(tmp_path, HALL, HOME, who, about(art(studied)))
    with writer_on(path) as writer:
        refused = planning(path, Desk(), **asked)
        assert_refused_unchanged(writer, path, refused, match="Secondary Insight")


def test_secondary_insight_is_only_for_who_has_it_and_an_art_they_are_taught(
    tmp_path: Path,
):
    odd: tuple[tuple[ActivityName, PlanSubject, tuple[Art, ...]], ...] = (
        ("exposure", art("creo"), FOUR_FORMS),
        ("reading", AWARENESS, FOUR_FORMS),
        ("reading", art("creo"), ("vim", "vim", "corpus", "animal")),
        ("reading", art("creo"), ("rego", "vim", "corpus", "animal")),
    )
    for name, subject, picks in odd:
        with pytest.raises(ValueError):
            Activity(name=name, subjects=(subject,), secondary_insight_arts=picks)
    path = new_saga(tmp_path, HALL, HOME, magus(), about(art("creo")))
    with writer_on(path) as writer:
        asked = reads(art("creo"), secondary_insight_arts=FOUR_FORMS)
        refused = planning(path, Desk(), **asked)
        assert_refused_unchanged(writer, path, refused, match="pick other Arts")


def test_secondary_insight_lost_before_the_season_ends_gives_nothing_more(
    tmp_path: Path,
):
    path = new_saga(tmp_path, HALL, HOME, magus(INSIGHT), about(art("creo")))
    asked = reads(art("creo"), secondary_insight_arts=FOUR_FORMS)
    with writer_on(path) as writer:
        done(writer, planning(path, Desk(), **asked))
    now_is(path, magus())
    with writer_on(path) as writer:
        assert isinstance(advance(writer, path), Applied)
    assert gained(path) == {"creo": 13}


def test_what_work_on_a_book_teaches_is_improved_by_study_too(tmp_path: Path):
    """DE pp. 136-137 and 376."""
    path = new_saga(tmp_path, HALL, HOME, magus(ONCE), about(THEORY))
    with writer_on(path) as writer:
        done(writer, planning(path, Desk(), **copies(THEORY)))
        for _ in range(2):
            again = planning(path, Desk(), SUMMER, **reads(THEORY))
            assert_refused_unchanged(writer, path, again, match="Master of None")
            if not plans(path)[0].applied:
                assert isinstance(advance(writer, path), Applied)


def test_master_of_none_improves_each_thing_by_study_once_a_year(tmp_path: Path):
    """DE pp. 136-137."""
    path = new_saga(tmp_path, HALL, HOME, magus(ONCE), about(THEORY))
    says = "Master of None"
    with writer_on(path) as writer:
        run = planning(path, Desk(), times=2, **watches(THEORY))
        assert_refused_unchanged(writer, path, run, match=says)
        done(writer, planning(path, Desk(), SUMMER, **watches(THEORY, AWARENESS)))
        early = planning(path, Desk(), **reads(THEORY))
        assert_refused_unchanged(writer, path, early, match=says)
        done(writer, planning(path, Desk(), **watches(LATIN)))
        for _ in range(3):
            assert isinstance(advance(writer, path), Applied)
        assert gained(path, SUMMER) == {"ab_magic_theory": 1, "ab_awareness": 1}
        # A magus with no plan goes on with what is still to be improved.
        assert gained(path, AUTUMN) == {"ab_artes_liberales": 2}
        late = planning(path, Desk(), WINTER, **watches(AWARENESS))
        assert_refused_unchanged(writer, path, late, match=says)
        done(writer, planning(path, Desk(), NEXT_SPRING, **watches(THEORY)))


def test_master_of_none_goes_on_until_done_a_year_later(tmp_path: Path):
    nearly = AbilityXp(id="ab_awareness", xp=2)
    who = magus(ONCE, abilities=(*magus().abilities, nearly))
    path = new_saga(tmp_path, HALL, HOME, who)
    with writer_on(path) as writer:
        done(writer, planning(path, Desk(), until=1, **watches(AWARENESS)))
        assert len(plans(path)) == 1
        assert isinstance(advance(writer, path), Applied)
    more = [SeasonYear(p.season, p.year) for p in plans(path) if not p.applied]
    assert more == [NEXT_SPRING]


@pytest.mark.parametrize("level", [1, 20])
def test_the_arts_to_pick_are_asked_for_before_anything_of_the_book(
    tmp_path: Path, level: int
):
    """Else a wrong pick would tell of a book its reader can't see whether another
    is to read it or something else keeps them from it."""
    theirs: dict[str, Any] = {"owner": "ana", "covenant_id": "veiled"}
    who = magus(**theirs)
    other = replace(who, id="julia", name="Julia", owner="")
    book = replace(about(art("creo")), covenant_id="veiled")
    path = new_saga(tmp_path, HALL, VEILED, who, other, book)
    with writer_on(path) as writer:
        done(writer, planning(path, Desk(), **reads(art("creo"))))
    now_is(path, magus(INSIGHT, arts=(ArtXp(art="creo", xp=15),), **theirs))
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(replace(book, level=level))
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        if level == 20:
            shares = SeasonRuling(shares_book=True)
            asked = reads(art("creo")) | {"who": "julia", "ruling": shares}
            done(writer, planning(path, Desk(), **asked))
        keeps = {"activity": reads(art("creo"))["activity"]}
        refused = planning(path, Seat("ana"), **keeps)
        assert_refused_unchanged(writer, path, refused, match="for Secondary Insight")


def test_a_run_goes_on_without_arts_they_may_no_longer_pick(tmp_path: Path):
    who = magus(INSIGHT, ONCE)
    path = new_saga(tmp_path, HALL, HOME, who, about(art("creo")))
    asked = reads(art("creo"), secondary_insight_arts=FOUR_FORMS)
    with writer_on(path) as writer:
        done(writer, planning(path, Desk(), until=5, **asked))
    now_is(path, magus(ONCE))
    with writer_on(path) as writer:
        assert isinstance(advance(writer, path), Applied)
    first, then = plans(path)
    assert first.activity and first.activity.secondary_insight_arts == FOUR_FORMS
    assert then.activity and then.activity.secondary_insight_arts == ()


def test_one_who_cant_improve_it_again_isnt_counted_in_the_class(tmp_path: Path):
    def plan(who: str, season: Season, doing: Activity, **said: Any) -> SeasonPlan:
        return SeasonPlan(
            id=f"{who}-{season}",
            character_id=who,
            year=1220,
            season=season,
            activity=doing,
            **said,
        )

    lesson: dict[str, Any] = {"teacher_id": "otto", "place_id": "hall"}
    path = new_saga(
        tmp_path,
        HALL,
        HOME,
        person("otto", "Otto", known=True, abilities=scores(awareness=5, teaching=1)),
        person("marcus", "Marcus", owner="ana"),
        person("julia", "Julia", virtues_and_flaws=(ONCE,)),
        plan("otto", "Summer", teaching(), place_id="hall"),
        plan("marcus", "Summer", taught(), **lesson),
        plan("julia", "Summer", taught(), **lesson),
        plan("julia", "Spring", Activity(name="exposure", subjects=(AWARENESS,))),
    )
    with SagaReader.open(path) as saga:
        viewer = Viewer("ana", "player")
        found = planned_seasons(saga, viewer, "marcus", load_definitive_edition())
    assert found is not None
    # Communication 0 + Teaching 1 + 3, and 6 for an only student.
    assert found[0].gains == "10 experience in Awareness"


STUDY_BONUS, STUDY_REQUIREMENT = taken("vf_study_bonus"), taken("vf_study_requirement")
IGNEM, GUILE = art("ignem"), PlanSubject(ability_id="ab_guile")


@pytest.mark.parametrize(
    ("held", "present", "gave"),
    [
        ((STUDY_BONUS,), True, 15),
        ((STUDY_BONUS,), False, 13),
        ((), True, 13),
        ((STUDY_REQUIREMENT,), True, 13),
        ((STUDY_REQUIREMENT,), False, None),
        # "You may take both Study Bonus and Study Requirement" (DE p. 145).
        ((STUDY_BONUS, STUDY_REQUIREMENT), True, 15),
        ((STUDY_BONUS, STUDY_REQUIREMENT), False, None),
    ],
)
def test_what_an_arts_presence_gives_one_who_reads_of_it(
    tmp_path: Path, held: tuple[TakenEntry, ...], present: bool, gave: int | None
):
    """DE pp. 110 and 145."""
    who, asked = magus(*held), reads(IGNEM, in_presence_of_art=present)
    if gave is not None:
        assert spent(tmp_path, who, asked, about(IGNEM)) == {"ignem": gave}
        return
    path = new_saga(tmp_path, HALL, HOME, who, about(IGNEM))
    with writer_on(path) as writer:
        refused = planning(path, Desk(), **asked)
        assert_refused_unchanged(writer, path, refused, match="Study Requirement")


def test_only_one_who_reads_of_an_art_can_be_in_its_presence():
    odd: tuple[tuple[ActivityName, PlanSubject], ...] = (
        ("reading", AWARENESS),
        ("exposure", IGNEM),
    )
    for name, subject in odd:
        with pytest.raises(ValueError, match="presence"):
            Activity(name=name, subjects=(subject,), in_presence_of_art=True)


@pytest.mark.parametrize(
    ("held", "subject", "language", "why"),
    [
        (taken("vf_custos", abilities="academic"), AWARENESS, "Latin", ""),
        (taken("vf_custos", abilities="martial"), AWARENESS, "Latin", "Custos"),
        (taken("vf_custos", abilities="arcane"), AWARENESS, "Latin", "Custos"),
        (taken("vf_custos", abilities="arcane"), AWARENESS, "Occitan", ""),
        (taken("vf_suppressed_gift"), IGNEM, "Latin", "Suppressed Gift"),
        (taken("vf_suppressed_gift"), THEORY, "Latin", ""),
    ],
)
def test_what_a_virtue_or_flaw_keeps_them_from_reading(
    tmp_path: Path, held: TakenEntry, subject: PlanSubject, language: str, why: str
):
    """DE pp. 75 and 146."""
    book = replace(about(subject), language=language)
    path = new_saga(tmp_path, HALL, HOME, magus(held), book)
    with writer_on(path) as writer:
        asked = planning(path, Desk(), **reads(subject))
        if why:
            assert_refused_unchanged(writer, path, asked, match=why)
        else:
            done(writer, asked)


FIVE = TakenEntry(
    id="vf_restricted_learning",
    copy_id="five",
    choices=tuple(
        Chosen(blank="five abilities", value=f"ab_{name}")
        for name in ("awareness", "brawl", "charm", "stealth", "swim")
    ),
)


@pytest.mark.parametrize("way", ["exposure", "reading", "taught", "trained"])
def test_restricted_learning_leaves_all_but_five_to_a_teacher(
    tmp_path: Path, way: ActivityName
):
    """DE p. 143. It closes no Art, and no Ability that a Virtue gave them."""
    otto = person(
        "otto", "Otto", known=True, abilities=scores(guile=5, awareness=5, teaching=1)
    )
    given = Grant(
        by="vf_second_sight",
        by_copy="vf_second_sight",
        reason="Second Sight",
        book="Core",
    )
    who = magus(
        FIVE,
        taken("vf_second_sight"),
        abilities=(
            *magus().abilities,
            AbilityXp(id="ab_teaching", xp=5),
            AbilityXp(id="ab_second_sight", xp=5, granted_xp=5, grants=(given,)),
        ),
    )
    path = new_saga(tmp_path, HALL, HOME, otto, who, about(GUILE))
    with writer_on(path) as writer:
        if way == "exposure":
            refused = planning(path, Desk(), **watches(GUILE))
            assert_refused_unchanged(writer, path, refused, match="Restricted Learning")
            done(writer, planning(path, Desk(), **watches(AWARENESS, IGNEM)))
            sight = PlanSubject(ability_id="ab_second_sight")
            done(writer, planning(path, Desk(), **watches(sight)))
        elif way == "reading":
            refused = planning(path, Desk(), **reads(GUILE))
            assert_refused_unchanged(writer, path, refused, match="Restricted Learning")
        else:
            gives = teaching(GUILE) if way == "taught" else training(GUILE)
            gives_it = planning(
                path, Desk(), who="otto", activity=gives, place_id="hall"
            )
            done(writer, gives_it)
            takes = Activity(name=way, subjects=(GUILE,))
            done(writer, planning(path, Desk(), activity=takes, teacher_id="otto"))
            assert isinstance(advance(writer, path), Applied)
            assert gained(path)["ab_guile"] > 1


GORGIASTIC = taken("vf_gorgiastic")
WISDOM = PlanSubject(ability_id="ab_enigmatic_wisdom")


def wise(xp: int, *held: TakenEntry) -> Character:
    known = AbilityXp(id="ab_enigmatic_wisdom", xp=xp)
    return magus(*held, abilities=(*magus().abilities, known))


@pytest.mark.parametrize("allowed", [False, True])
@pytest.mark.parametrize(
    ("xp", "asked", "stopped", "gives"),
    [
        (45, reads(WISDOM), {"ab_enigmatic_wisdom": 5}, {"ab_enigmatic_wisdom": 13}),
        (50, reads(WISDOM), {}, {"ab_enigmatic_wisdom": 13}),
        (
            50,
            watches(WISDOM, THEORY),
            {"ab_magic_theory": 1},
            {"ab_enigmatic_wisdom": 1, "ab_magic_theory": 1},
        ),
        # What comes beside another study is stopped too.
        (
            48,
            reads(THEORY),
            {"ab_magic_theory": 13, "ab_enigmatic_wisdom": 2},
            {"ab_magic_theory": 13, "ab_enigmatic_wisdom": 7},
        ),
    ],
)
def test_gorgiastic_stops_enigmatic_wisdom_at_four_unless_the_storyguide_allows_it(
    tmp_path: Path,
    allowed: bool,
    xp: int,
    asked: dict[str, Any],
    stopped: dict[str, int],
    gives: dict[str, int],
):
    """DE p. 83. A score of 4 takes 50 experience."""
    lineage = taken(
        "vf_major_magian_lineage",
        first_ability="ab_magic_theory",
        second_ability="ab_enigmatic_wisdom",
        third_ability="ab_magic_lore",
    )
    held = (GORGIASTIC, lineage) if asked == reads(THEORY) else (GORGIASTIC,)
    ruling = SeasonRuling(lifts_limit=True) if allowed else None
    book = about(asked["activity"].subjects[0])
    gave = spent(tmp_path, wise(xp, *held), asked | {"ruling": ruling}, book)
    gave.pop("ab_magic_lore", None)
    assert gave == (gives if allowed else stopped)


def test_what_the_storyguide_allows_past_four_holds_until_they_do_something_else(
    tmp_path: Path,
):
    path = new_saga(tmp_path, HALL, HOME, wise(50, GORGIASTIC))

    def lifted() -> list[bool]:
        return [each.limit_lifted for each in plans(path)]

    with writer_on(path) as writer:
        allows = SeasonRuling(lifts_limit=True)
        asked = planning(path, Desk(), **watches(WISDOM), times=2, ruling=allows)
        done(writer, asked)
        assert lifted() == [True, True]
        done(writer, planning(path, Desk(), **watches(WISDOM)))
        assert lifted() == [True, True]
        done(writer, planning(path, Desk(), **watches(THEORY)))
        assert lifted() == [False, True]


def test_what_is_allowed_of_work_on_a_book_is_for_what_it_teaches(tmp_path: Path):
    who = wise(50, GORGIASTIC)
    path = new_saga(tmp_path, HALL, HOME, who, about(THEORY))
    allows = SeasonRuling(lifts_limit=True)
    with writer_on(path) as writer:
        done(writer, planning(path, Desk(), **copies(WISDOM), ruling=allows))
        for teaches, lifted in ((WISDOM, True), (THEORY, False), (WISDOM, False)):
            done(writer, planning(path, Desk(), **copies(teaches)))
            assert plans(path)[0].limit_lifted is lifted


def test_what_is_allowed_of_a_plan_isnt_of_what_they_do_instead(tmp_path: Path):
    who = replace(wise(50, GORGIASTIC), default_plan=watches(WISDOM)["activity"])
    plan = SeasonPlan(
        id="lost",
        character_id="marcus",
        year=1220,
        season="Spring",
        activity=LOST,
        limit_lifted=True,
    )
    path = new_saga(tmp_path, HALL, HOME, who, plan)
    with writer_on(path) as writer:
        assert isinstance(advance(writer, path), Applied)
    assert gained(path) == {}


def test_one_custos_keeps_from_latin_writes_in_another_language(tmp_path: Path):
    """DE p. 75."""
    lettered = scores(dead_language=5, artes_liberales=1, magic_theory=3)
    who = magus(taken("vf_custos", abilities="arcane"), abilities=lettered)
    path = new_saga(tmp_path, HALL, HOME, who)
    given: dict[str, Answer] = {"activity": "writing", "about": subject_key(LATIN)}
    asked = form(path).asked(given | {"title": "On Words", "kind": "tractatus"})
    assert "☞ It will be written in Occitan." in asked.advice
    assert not asked.problem


SIN, GOOD = "selfish_or_sinful_action", "neutral_or_selfless_action"
CORRUPTED = taken("vf_corrupted_abilities", abilities="ab_guile")


def uses(actor: Seat, claimed: str, target: int | None) -> RollAbility:
    return RollAbility(
        actor=actor,
        read=RecordsRead({"marcus": 1}),
        character_id="marcus",
        place=NO_AURA,
        mode="simple",
        ability_id="ab_guile",
        characteristic="communication",
        ease_factor=target,
        claimed_circumstances=(claimed,),
    )


@pytest.mark.parametrize(
    ("claimed", "target", "xp", "left"),
    [
        # Guile 1 and a die of 5, with 3 more or less: a total of 9 or of 3.
        (SIN, 9, 5, 10),
        (SIN, 7, 5, 10),
        (SIN, 6, 5, None),
        (SIN, 10, 5, None),
        (GOOD, 6, 5, 0),
        (GOOD, 4, 7, 2),
        (GOOD, 5, 3, 0),
        (GOOD, 3, 5, None),
        (GOOD, 7, 5, None),
        (SIN, None, 5, None),
    ],
)
def test_a_corrupted_ability_learns_or_forgets_by_a_roll_it_alone_decided(
    tmp_path: Path, claimed: str, target: int | None, xp: int, left: int | None
):
    """DE p. 123: 5 experience at once if the roll succeeds for the +3, and 5 lost
    if it fails for the -3."""
    who = person(
        "marcus",
        "Marcus",
        owner="ana",
        storyguide_id="sg",
        known=True,
        virtues_and_flaws=(CORRUPTED,),
        abilities=(AbilityXp(id="ab_guile", xp=xp),),
    )
    julia = replace(who, id="julia", name="Julia", virtues_and_flaws=())
    path = new_saga(tmp_path, who, julia)
    with writer_on(path, dice=Falls(5, 5, 5)) as writer:
        writer.admit("ana", "player")
        for storyguide in ("sg", "other"):
            writer.admit(storyguide, "storyguide")
        made = writer.submit(uses(Seat("ana"), claimed, target)).result(10)
        assert isinstance(made, Applied)
        (roll_id,) = made.roll_ids

        def confirms(actor: str, which: str = roll_id) -> ConfirmDecidedRoll:
            with SagaReader.open(path) as saga:
                read = RecordsRead(saga.versions(["marcus"]))
            return ConfirmDecidedRoll(
                actor=Seat(actor), read=read, character_id="marcus", roll_id=which
            )

        for actor in ("ana", "other"):
            asked = confirms(actor)
            assert_refused_unchanged(writer, path, asked, reason="not permitted")
        # One of another's, or of no Ability, is refused as one that isn't there.
        asked = uses(Seat("sg"), claimed, target)
        read = RecordsRead({"julia": 1})
        hers = replace(asked, character_id="julia", read=read, claimed_circumstances=())
        bare = replace(asked, ability_id=None, claimed_circumstances=())
        others = ["no-such-roll"]
        for odd in (hers, bare):
            other = writer.submit(odd).result(10)
            assert isinstance(other, Applied)
            others += other.roll_ids
        refused = {
            refusal_of(writer.submit(confirms("sg", each)).result(10))
            for each in others
        }
        assert refused == {"There is no such roll with an Ability to settle."}
        if left is None:
            asked = confirms("sg")
            assert_refused_unchanged(writer, path, asked, match="decided that roll")
            return
        settled = writer.submit(confirms("sg")).result(10)
        # Whoever confirms it isn't handed a roll another made.
        assert isinstance(settled, Applied) and not settled.rolls
        with SagaReader.open(path) as saga:
            held = saga.get(Character, "marcus").record.abilities
        assert sum(each.xp for each in held) == left
        asked = confirms("sg")
        assert_refused_unchanged(writer, path, asked, match="no such roll")
        spend = SpendConfidence(
            actor=Seat("ana"),
            read=asked.read,
            character_id="marcus",
            roll_id=roll_id,
            points=1,
        )
        assert_refused_unchanged(writer, path, spend, match="no longer")


def refusal_of(result: object) -> str:
    assert isinstance(result, Refused)
    return result.words


@pytest.mark.parametrize(
    ("xp", "left"), [(5, None), (7, (2, 2)), (12, (7, 5))], ids=["all", "most", "own"]
)
def test_what_was_given_for_free_can_be_forgotten_too(
    tmp_path: Path, xp: int, left: tuple[int, int] | None
):
    """DE p. 123."""
    given = Grant(reason="Given.", book="Core")
    knows = AbilityXp(
        id="ab_guile", xp=xp, granted_xp=5, grants=(given,), specialty="lies"
    )
    who = person("marcus", "Marcus", virtues_and_flaws=(CORRUPTED,), abilities=(knows,))
    path = new_saga(tmp_path, who)
    with writer_on(path, dice=Falls(5)) as writer:
        made = writer.submit(uses(Desk(), GOOD, 6)).result(10)
        assert isinstance(made, Applied)
        read = RecordsRead({"marcus": 1})
        (roll_id,) = made.roll_ids
        done(
            writer,
            ConfirmDecidedRoll(
                actor=Desk(), read=read, character_id="marcus", roll_id=roll_id
            ),
        )
    with SagaReader.open(path) as saga:
        held = saga.get(Character, "marcus").record.abilities
    assert [(e.xp, e.granted_xp) for e in held] == ([left] if left else [])


def test_a_botch_costs_nothing_and_neither_does_what_they_dont_have(tmp_path: Path):
    for xp, mode, faces, said in (
        (5, "stress", (0, 0), "Nothing they hold decided"),
        (0, "simple", (5,), "no experience in it to lose"),
    ):
        knows = (AbilityXp(id="ab_guile", xp=xp),) if xp else ()
        who = person("marcus", "Marcus", virtues_and_flaws=(CORRUPTED,))
        folder = tmp_path / mode
        folder.mkdir()
        path = new_saga(folder, replace(who, abilities=knows))
        with writer_on(path, dice=Falls(*faces)) as writer:
            target = 5 if not xp else -2
            asked = replace(uses(Desk(), GOOD, target), mode=mode)
            made = writer.submit(asked).result(10)
            assert isinstance(made, Applied)
            settles = ConfirmDecidedRoll(
                actor=Desk(),
                read=RecordsRead({"marcus": 1}),
                character_id="marcus",
                roll_id=made.roll_ids[0],
            )
            assert_refused_unchanged(writer, path, settles, match=said)


ANA = Viewer(id="ana", role="player")


def form(path: Path, who: str = "marcus", viewer: Viewer = DESKTOP, **said: Any) -> Any:
    with SagaReader.open(path) as saga:
        return PlanSeasonForm(character_id=who, **said).request(
            saga, viewer, load_definitive_edition()
        )


def labels(asked: Asked) -> list[str]:
    return [each.label for each in asked.questions]


def told(asked: Asked, key: str) -> Question:
    return next(each for each in asked.questions if each.key == key)


def gives(asked: Asked) -> tuple[dict[str, str], tuple[str, ...]]:
    """What the form says the season would give, and what it says of that."""
    table = next(each for each in asked.tables if each.key == "would_give")
    return {each.cells[0]: each.cells[1] for each in table.entries}, table.notes


def saves(writer: SingleWriter, asked: Any, **given: Answer) -> None:
    """Save the form, every question not `given` left as it starts."""
    now = {each.key: each.now for each in asked.asked(given).questions}
    done(writer, asked.command(now | given))


def insight(*arts: str) -> dict[str, Answer]:
    return {f"insight_{nth}": each for nth, each in enumerate(arts)}


def test_the_arts_for_secondary_insight_are_picked_on_the_form(tmp_path: Path):
    path = new_saga(tmp_path, HALL, HOME, magus(INSIGHT), about(art("creo")))
    given: dict[str, Answer] = {"activity": "reading", "book": "summa"}
    with writer_on(path) as writer:
        asked = form(path).asked(given)
        assert labels(asked)[2:7] == [
            "Book",
            "Secondary Insight",
            "…and",
            "…and",
            "…and",
        ]
        assert "In the presence of the Art" not in labels(asked)
        twice = given | insight("animal", "animal", "vim", "corpus")
        said = form(path).asked(twice).problem
        assert said == "Pick 4 different Forms for Secondary Insight."
        given |= insight(*FOUR_FORMS)
        assert gives(form(path).asked(given))[0] == {
            "Creo": "+13 xp",
            **dict.fromkeys(("Animal", "Corpus", "Herbam", "Vim"), "+1 xp"),
        }
        saves(writer, form(path), **given)
        assert plans(path)[0].activity.secondary_insight_arts == FOUR_FORMS
        again = form(path, season=SPRING).asked({})
        assert [told(again, key).now for key in insight(*FOUR_FORMS)] == [*FOUR_FORMS]


@pytest.mark.parametrize("by", ["marcus", "otto"])
def test_the_arts_are_picked_for_a_student_whoever_plans_the_lesson(
    tmp_path: Path, by: str
):
    """DE pp. 106-107."""
    otto = person(
        "otto",
        "Otto",
        type="magus",
        virtues_and_flaws=MAY_CAST,
        abilities=scores(teaching=3, dead_language=4),
        arts=(ArtXp(art="ignem", xp=55),),
        covenant_id="home",
    )
    path = new_saga(tmp_path, HALL, HOME, otto, magus(INSIGHT))
    given: dict[str, Answer] = insight("creo", "rego")
    if by == "marcus":
        given["activity"] = "taught"
        asked = form(path).asked(given)
        given["lesson"] = next(
            each.value
            for each in told(asked, "lesson").choices
            if "Ignem" in each.label
        )
    else:
        given |= {"activity": "teaching", "subject": "ignem", "student": "marcus"}
    with writer_on(path) as writer:
        assert "Secondary Insight" in labels(form(path, by).asked(given))
        saves(writer, form(path, by), **given)
    (theirs,) = plans(path)
    assert theirs.activity
    assert theirs.activity.secondary_insight_arts == ("creo", "rego")


@pytest.mark.parametrize(
    ("held", "note"),
    [
        ((STUDY_BONUS,), "Study Bonus (DE p. 110)."),
        ((STUDY_REQUIREMENT,), "Study Requirement (DE p. 145)."),
        (
            (STUDY_BONUS, STUDY_REQUIREMENT),
            "Study Bonus (DE p. 110). Study Requirement (DE p. 145).",
        ),
    ],
)
def test_an_arts_presence_is_asked_of_whoever_it_matters_to(
    tmp_path: Path, held: tuple[TakenEntry, ...], note: str
):
    other = replace(about(art("creo")), id="other", title="On Another")
    path = new_saga(tmp_path, HALL, HOME, magus(*held), about(IGNEM), other)
    given: dict[str, Answer] = {"activity": "reading", "book": "summa"}
    tick = told(form(path).asked(given), "presence_ignem")
    assert (tick.label, tick.note, tick.now) == (
        "In the presence of the Art",
        note,
        False,
    )
    with writer_on(path) as writer:
        saves(writer, form(path), **given, presence_ignem=True)
    assert plans(path)[0].activity.in_presence_of_art
    again = form(path, season=SPRING)
    assert told(again.asked({}), "presence_ignem").now is True
    # That Ignem was there says nothing of another Art.
    assert told(again.asked({"book": "other"}), "presence_creo").now is False


@pytest.mark.parametrize("way", ["reading", "taught"])
def test_what_they_keep_unseen_is_still_asked_about_once_they_change(
    tmp_path: Path, way: str
):
    """Else their player could change nothing of a season with a book or a teacher
    they can't read."""
    theirs: dict[str, Any] = {"owner": "ana", "covenant_id": "veiled"}
    otto = replace(
        OTTO,
        type="magus",
        known=False,
        virtues_and_flaws=MAY_CAST,
        arts=(ArtXp(art="creo", xp=55),),
    )
    book = replace(about(art("creo")), covenant_id="veiled")
    path = new_saga(tmp_path, HALL, VEILED, magus(**theirs), otto, book)
    with writer_on(path) as writer:
        asked = reads(art("creo"))
        if way == "taught":
            gives = teaching(art("creo"))
            lesson = planning(path, Desk(), who="otto", activity=gives, place_id="hall")
            done(writer, lesson)
            takes = Activity(name="taught", subjects=(art("creo"),))
            asked = {"activity": takes, "teacher_id": "otto"}
        done(writer, planning(path, Desk(), **asked))
    now_is(path, magus(INSIGHT, STUDY_REQUIREMENT, **theirs))
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        edits = form(path, viewer=ANA, season=SPRING)
        now = edits.asked({})
        assert "Secondary Insight" in labels(now)
        assert ("In the presence of the Art" in labels(now)) is (way == "reading")
        given = insight(*FOUR_FORMS)
        if way == "reading":
            given["presence_creo"] = True
        saves(writer, edits, **given)
    (plan,) = plans(path)
    assert plan.activity and plan.activity.secondary_insight_arts == FOUR_FORMS
    assert (plan.book_id, plan.teacher_id).count(None) == 1


def test_a_storyguide_is_asked_about_a_score_the_season_would_stop_at(tmp_path: Path):
    """DE p. 83."""
    who = replace(wise(74, GORGIASTIC), owner="ana")
    path = new_saga(tmp_path, HALL, HOME, who)
    subject = "ab_enigmatic_wisdom"
    given: dict[str, Answer] = {"activity": "exposure", "first": subject}
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        asked = form(path).asked(given)
        said = (
            "Enigmatic Wisdom stops at 4 (Gorgiastic, DE p. 83). Allow more if Criamon "
            "magi help them, or after a magical breakthrough."
        )
        tick = told(asked, "lifted")
        assert (tick.label, tick.note) == (
            "Allow Enigmatic Wisdom above 4",
            f"✘ {said}",
        )
        assert gives(asked) == (
            {"Enigmatic Wisdom": "+0 xp"},
            ("Stopped at 4 by Gorgiastic.",),
        )
        asked = form(path).asked(given | {"lifted": True})
        assert told(asked, "lifted").note == f"☞ {said}"
        assert gives(asked) == ({"Enigmatic Wisdom": "+2 xp"}, ())
        # Their player is told of it and asked nothing.
        asked = form(path, viewer=ANA).asked(given)
        assert "Allow Enigmatic Wisdom above 4" not in labels(asked)
        assert gives(asked)[1] == ("Stopped at 4 by Gorgiastic.",)
        # Nothing is asked of a season it wouldn't stop.
        other = given | {"first": "ab_magic_theory"}
        assert "lifted" not in [e.key for e in form(path).asked(other).questions]
        saves(writer, form(path), **given, lifted=True)
        again = form(path, season=SPRING)
        assert told(again.asked({}), "lifted").now is True
        saves(writer, again, days_away=3)
        assert [each.limit_lifted for each in plans(path)] == [True]
        # Seasons added to it are allowed what is ticked too.
        again = form(path, season=SPRING)
        until: dict[str, Answer] = {"for": "until", "until": 5}
        note = told(again.asked(until), "until").note
        assert note == "1 season to a score of 5."
        note = told(again.asked(until | {"lifted": False}), "until").note
        assert note.startswith("They won't come to a score of 5")
        saves(writer, again, **{"for": "several"}, times=2)
        assert [each.limit_lifted for each in plans(path)] == [True, True]


def test_what_only_a_teacher_may_teach_them_isnt_offered(tmp_path: Path):
    """DE p. 143."""
    path = new_saga(tmp_path, HALL, HOME, magus(FIVE))
    listing = told(form(path).asked({"activity": "exposure"}), "first").listing
    assert listing
    offered = {each.key for each in listing.entries}
    assert {"ab_awareness", "ab_swim", "ignem"} <= offered
    assert not {"ab_guile", "ab_magic_lore"} & offered


def test_a_season_after_one_that_improved_it_says_so(tmp_path: Path):
    """DE pp. 136-137. What nobody planned goes to something else as well."""
    path = new_saga(tmp_path, HALL, HOME, magus(ONCE), about(THEORY))
    with writer_on(path) as writer:
        done(writer, planning(path, Desk(), **reads(THEORY)))
        given: dict[str, Answer] = {"activity": "reading", "book": "summa"}
        asked = form(path, season=SUMMER).asked(given)
        assert "only once a year" in asked.problem
        assert not asked.tables[1:]
    with SagaReader.open(path) as saga:
        sheet = character_sheet(saga, DESKTOP, "marcus", load_definitive_edition())
    assert sheet
    ahead = next(each for each in sheet.sections if each.key == "seasons_ahead")
    assert "Magic Theory" not in " ".join(ahead.entries[0].cells)
