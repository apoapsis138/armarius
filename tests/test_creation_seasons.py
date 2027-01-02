"""A character's years before play, planned season by season, at the Command seam.

Books cited:
- Planning so, and what it changes: Ars Magica Fifth Edition: Definitive Edition,
  p. 55
- Experience from a stage of life: the same, pp. 48 and 49
- Training, Teaching and Reading: the same, pp. 377-380
"""

from __future__ import annotations

import tempfile
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    assert_refused_unchanged,
    new_saga,
    writer_on,
)
from hypothesis import given, settings
from hypothesis import strategies as st
from season_kit import advance, planning

from armarius.calendarium import SeasonYear, first_morning, next_season
from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Actor,
    Applied,
    Delete,
    Desk,
    FinishCreation,
    PlanSeasonBefore,
    Put,
    RecordsRead,
    Result,
    SeasonRuling,
    Seat,
    SetSeasonsStartAge,
    SingleWriter,
    SpendCreationXp,
    SwitchRule,
    replay,
)
from armarius.records import (
    AbilityXp,
    Activity,
    Book,
    Character,
    PlanGain,
    PlanSubject,
    Record,
    SeasonPlan,
    TakenEntry,
    TypedBook,
    TypedTeacher,
)
from armarius.rules import (
    NO_AURA,
    RuleContext,
    broken_seasons,
    creation_ability_cap,
    experience_left,
)
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
ANA = Seat("ana")
BEA = Seat("bea")
LATER_LIFE = "stage_later_life"
BRAWL = PlanSubject(ability_id="ab_brawl")
ARTES = PlanSubject(ability_id="ab_artes_liberales")
#: Ten, so that 1215 to 1220 are her twenty seasons of Later Life.
JOCOSA = Character(
    id="ch",
    name="Jocosa",
    owner="ana",
    storyguide_id="bea",
    type="companion",
    play_state="In Creation",
    year_of_birth=1210,
)
FIRST = SeasonYear("Spring", 1215)
OLD_WAT = TypedTeacher(name="Old Wat, miller", score=5)
TRAINED = Activity(name="trained", subjects=(BRAWL,))
READING = Activity(name="reading", subjects=(ARTES,))


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(tmp_path, JOCOSA)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        single.admit("ana", "player")
        single.admit("bea", "storyguide")
        yield single


def _held(path: Path) -> tuple[Character, list[SeasonPlan], RecordsRead]:
    with SagaReader.open(path) as saga:
        who = saga.get(Character, "ch")
        plans = list(saga.season_plans(character_id="ch"))
    read = {"ch": who.version} | {each.record.id: each.version for each in plans}
    return who.record, [each.record for each in plans], RecordsRead(read)


def _switch(path: Path, age: int | None = 5, **said: Any) -> SetSeasonsStartAge:
    return SetSeasonsStartAge(
        actor=ANA, read=_held(path)[2], character_id="ch", start_age=age, **said
    )


def _before(
    path: Path,
    doing: Activity | None,
    season: SeasonYear = FIRST,
    actor: Actor = ANA,
    **said: Any,
) -> PlanSeasonBefore:
    return PlanSeasonBefore(
        actor=actor,
        read=_held(path)[2],
        character_id="ch",
        season=season,
        activity=doing,
        **said,
    )


def _finish(writer: SingleWriter, path: Path) -> Result:
    command = FinishCreation(actor=BEA, read=_held(path)[2], character_id="ch")
    return writer.submit(command).result(10)


def _do(writer: SingleWriter, command: Any) -> None:
    result = writer.submit(command).result(10)
    assert isinstance(result, Applied), result


def _xp(path: Path, ability: str) -> int:
    return sum(each.xp for each in _held(path)[0].abilities if each.id == ability)


def _context(who: Character) -> RuleContext:
    return RuleContext(saga=INFO, character=who, aura=NO_AURA, catalog=CATALOG)


def _gained(plan: SeasonPlan) -> tuple[PlanGain, ...]:
    return tuple(sorted(plan.gains, key=str))


def test_a_typed_teacher_gives_what_training_gives_and_finishing_keeps_it(
    writer: SingleWriter, path: Path
) -> None:
    """A trainer's score + 3 (DE p. 378)."""
    _do(writer, _switch(path))
    _do(writer, _before(path, TRAINED, times=2, typed_teacher=OLD_WAT))
    who, plans, _ = _held(path)
    assert not who.abilities and not any(each.applied for each in plans)
    _do(
        writer,
        FinishCreation(actor=ANA, read=_held(path)[2], character_id="ch"),
    )
    who, plans, _ = _held(path)
    assert who.play_state == "In Play"
    told = [each for each in plans if each.typed_teacher == OLD_WAT]
    assert [_gained(each) for each in told] == [(PlanGain(subject=BRAWL, xp=8),)] * 2
    # Every season before play is kept as one that is over, the eighteen nobody
    # planned as Exposure to what she knows best.
    assert len(plans) == 20 and all(each.applied for each in plans)
    assert _xp(path, "ab_brawl") == 2 * 8 + 18 * 2


def test_a_season_is_refused_where_it_cant_be_planned(
    writer: SingleWriter, path: Path
) -> None:
    def refused(match: str, doing: Activity | None, **said: Any) -> None:
        assert_refused_unchanged(
            writer, path, _before(path, doing, **said), match=match
        )

    by_wat: dict[str, Any] = {"typed_teacher": OLD_WAT}
    refused("season by season", TRAINED, **by_wat)
    _do(writer, _switch(path))
    early, late = SeasonYear("Winter", 1214), SeasonYear("Winter", 1219)
    refused("planned from Spring 1215", TRAINED, season=early, **by_wat)
    refused("end before", TRAINED, season=late, times=2, **by_wat)
    refused("owes 2 seasons of work", TRAINED, times=3, **by_wat)
    refused("Nothing is planned", None)
    gives = Activity(name="training", subjects=(BRAWL,))
    refused("isn't planned for that", gives)
    summa = TypedBook(title="Etymologiae", kind="summa", quality=8, level=3)
    refused("needs a language at 4", READING, typed_book=summa)


def test_what_a_season_was_worth_is_their_storyguides_to_say(
    writer: SingleWriter, path: Path
) -> None:
    _do(writer, _switch(path))
    adventure = Activity(name="adventure", subjects=(BRAWL, ARTES), shares=(5, 3))
    ruling = SeasonRuling(source_quality=8)
    by_ana = _before(path, adventure, ruling=ruling)
    assert_refused_unchanged(writer, path, by_ana, reason="not permitted")
    _do(writer, replace(by_ana, actor=BEA))
    assert isinstance(_finish(writer, path), Applied)
    assert _xp(path, "ab_artes_liberales") == 3


def test_switching_says_what_it_takes_the_place_of(
    writer: SingleWriter, path: Path
) -> None:
    spend = SpendCreationXp(
        actor=ANA,
        read=_held(path)[2],
        character_id="ch",
        budget=LATER_LIFE,
        target="ab_brawl",
        amount=15,
    )
    _do(writer, spend)
    assert_refused_unchanged(writer, path, _switch(path), match="take back experience")
    _do(writer, _switch(path, replaces=True))
    who, _, _ = _held(path)
    assert not who.abilities and not who.creation_ledger

    _do(writer, _before(path, TRAINED, times=2, typed_teacher=OLD_WAT))
    off = _switch(path, None)
    assert_refused_unchanged(writer, path, off, match="drop 2 planned seasons")
    _do(writer, _switch(path, None, replaces=True))
    who, plans, _ = _held(path)
    assert who.seasons_start_age is None and not plans


def test_a_teacher_or_book_their_player_cant_read_is_never_told_of(
    tmp_path: Path,
) -> None:
    """To the player they are as one that isn't there, and what came of a season
    from one would tell of it, so their storyguide can't pick one either."""
    hidden: tuple[Record, ...] = (
        Character(
            id="secret",
            name="Nameless",
            storyguide_id="bea",
            abilities=(AbilityXp(id="ab_brawl", xp=75),),
        ),
        Book(
            id="tome",
            title="Liber Arcanus",
            kind="tractatus",
            subject=ARTES,
            quality=9,
            language="Latin",
            character_id="secret",
        ),
    )
    path = new_saga(tmp_path, JOCOSA, *hidden)
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        writer.admit("bea", "storyguide")
        _do(writer, _switch(path))
        taught, read = (
            _before(path, TRAINED, teacher_id="secret"),
            _before(path, READING, book_id="tome"),
        )
        for asked, absent in (
            (taught, replace(taught, teacher_id="nobody")),
            (read, replace(read, book_id="nobody")),
        ):
            real = assert_refused_unchanged(writer, path, asked)
            assert assert_refused_unchanged(writer, path, absent) == real
            assert "Nameless" not in real.words and "Liber" not in real.words
        for_her = replace(taught, actor=BEA)
        assert_refused_unchanged(writer, path, for_her, match="doesn't know of")


@pytest.mark.parametrize("strict", [True, False])
def test_a_season_an_edit_breaks_is_marked_and_gives_nothing(
    writer: SingleWriter, path: Path, strict: bool
) -> None:
    """A trainer has nothing to teach whoever is as good as they are."""
    _do(writer, SwitchRule(actor=Desk(), key="strict_creation", on=strict))
    _do(writer, _switch(path))
    _do(writer, _before(path, TRAINED, typed_teacher=OLD_WAT, times=2))
    who, plans, _ = _held(path)
    known = replace(who, abilities=(AbilityXp(id="ab_brawl", xp=75),))
    _do(writer, Put(actor=BEA, read=_held(path)[2], record=known, words="Learnt."))
    if strict:
        finishing = FinishCreation(actor=BEA, read=_held(path)[2], character_id="ch")
        result = assert_refused_unchanged(writer, path, finishing)
    else:
        result = _finish(writer, path)
        assert isinstance(result, Applied)
    words = [each.words for each in result.checks if each.stage == LATER_LIFE]
    assert any(each.startswith("1215 Spring: ") for each in words)
    if not strict:
        _, plans, _ = _held(path)
        told = [each for each in plans if each.typed_teacher]
        assert told and all(each.missed and not each.gains for each in told)


TRACTATUS = Book(
    id="book",
    title="De Arte",
    kind="tractatus",
    subject=ARTES,
    quality=9,
    language="English",
    character_id="ch",
)
ENGLISH = AbilityXp(id="ab_living_language", detail="English", xp=75)
#: Nobody reads without it (DE p. 75).
LETTERS = AbilityXp(id="ab_artes_liberales", xp=5)


def test_a_typed_book_teaches_once_and_by_its_title(tmp_path: Path) -> None:
    """A tractatus gives its Quality to a reader once, in whatever copy (DE p. 380),
    and no book in a language they don't read well gives anything."""
    knows = replace(JOCOSA, abilities=(ENGLISH, LETTERS))
    path = new_saga(tmp_path, knows, TRACTATUS)
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        writer.admit("bea", "storyguide")
        _do(writer, _switch(path))
        typed = TypedBook(title="de arte", kind="tractatus", quality=6)
        _do(writer, _before(path, READING, typed_book=typed))
        again = SeasonYear("Spring", 1216)
        copy = _before(path, READING, again, book_id="book")
        assert_refused_unchanged(writer, path, copy)
        assert isinstance(_finish(writer, path), Applied)
        told = [each for each in _held(path)[1] if each.typed_book]
        assert [_gained(each) for each in told] == [(PlanGain(subject=ARTES, xp=6),)]
        in_play = planning(path, BEA, SeasonYear("Spring", 1220), READING, "ch")
        assert_refused_unchanged(writer, path, replace(in_play, book_id="book"))


_DOING = st.sampled_from(
    [
        None,
        READING,
        Activity(name="practice", subjects=(BRAWL,)),
        Activity(name="exposure", subjects=(BRAWL,)),
        Activity(name="exposure", subjects=(BRAWL, ARTES)),
        Activity(name="adventure", subjects=(ARTES, BRAWL), shares=(4, 3)),
    ]
)


@settings(max_examples=12, deadline=None)
@given(doing=st.lists(_DOING, min_size=1, max_size=6))
def test_a_season_before_play_gives_what_it_gives_in_play(
    doing: list[Activity | None],
) -> None:
    """The same plans, for the same character, come to the same experience whether
    they are worked out in creation or lived through (DE p. 55)."""
    seasons = [FIRST]
    while len(seasons) <= len(doing):
        seasons.append(next_season(seasons[-1]))
    # A season waits for a plan from whoever has a player.
    who = replace(JOCOSA, owner="", abilities=(ENGLISH, LETTERS))

    def said(activity: Activity) -> dict[str, Any]:
        worth = 7 if activity.name == "adventure" else None
        ruling = SeasonRuling(work_excused=True, source_quality=worth)
        return {"ruling": ruling, "book_id": "book" if activity == READING else None}

    with tempfile.TemporaryDirectory() as folder:
        lived = new_saga(
            Path(folder),
            replace(who, play_state="In Play"),
            TRACTATUS,
            info=replace(INFO, name="Lived", date=first_morning(FIRST)),
        )
        made = new_saga(
            Path(folder),
            who,
            TRACTATUS,
            info=replace(INFO, name="Made", date=first_morning(seasons[-1])),
        )
        with writer_on(lived) as playing, writer_on(made) as creating:
            playing.admit("bea", "storyguide")
            creating.admit("bea", "storyguide")
            _do(creating, replace(_switch(made), actor=BEA))
            for season, activity in zip(seasons, doing, strict=False):
                if activity is not None:
                    planned = playing.submit(
                        planning(lived, BEA, season, activity, "ch", **said(activity))
                    ).result(10)
                    before = creating.submit(
                        _before(made, activity, season, BEA, **said(activity))
                    ).result(10)
                    assert type(before) is type(planned), (before, planned)
                assert isinstance(advance(playing, lived), Applied)
            assert isinstance(_finish(creating, made), Applied)
            (one, told, _), (other, was, _) = _held(lived), _held(made)
        assert one.abilities == other.abilities
        assert [_gained(each) for each in told if each.applied] == [
            _gained(each) for each in was
        ]


def test_a_ruling_is_for_the_one_season_it_was_made_of(
    writer: SingleWriter, path: Path
) -> None:
    """A run copied from a season their storyguide ruled on takes nothing of it, and
    a limit lifted for one subject isn't lifted for another."""
    _do(writer, _switch(path))
    ruling = SeasonRuling(source_quality=8, lifts_limit=True)
    shared = Activity(name="adventure", subjects=(BRAWL, ARTES), shares=(5, 3))
    _do(writer, _before(path, shared, actor=BEA, ruling=ruling))
    other = PlanSubject(ability_id="ab_awareness")
    changed = Activity(name="adventure", subjects=(BRAWL, other), shares=(5, 3))
    run = _before(path, shared, times=2)
    assert_refused_unchanged(writer, path, run, match="Source Quality")
    _do(writer, _before(path, changed))
    (plan,) = _held(path)[1]
    assert (plan.source_quality, plan.limit_lifted) == (8, False)


def test_seasons_once_lived_are_planned_no_more(
    writer: SingleWriter, path: Path
) -> None:
    """Their storyguide may move them back In Creation. What the seasons gave is
    theirs by then, so nothing takes it back or gives it twice."""
    _do(writer, _switch(path))
    _do(writer, _before(path, TRAINED, typed_teacher=OLD_WAT))
    assert isinstance(_finish(writer, path), Applied)
    who, plans, read = _held(path)
    back = replace(who, play_state="In Creation")
    _do(writer, Put(actor=BEA, read=read, record=back, words="Back."))
    for asked in (
        _switch(path, None, replaces=True),
        _before(path, TRAINED, typed_teacher=OLD_WAT),
        _before(path, None),
    ):
        assert_refused_unchanged(writer, path, asked, match="already lived")
    with SagaReader.open(path) as saga:
        context = RuleContext(
            saga=saga.info(),
            character=saga.get(Character, "ch").record,
            aura=NO_AURA,
            catalog=load_definitive_edition(),
        )
        told = [*replay(saga, context)]
    assert [each.gains for each in told] == [each.gains for each in plans]
    assert not broken_seasons(told)
    assert isinstance(_finish(writer, path), Applied)
    assert _held(path)[0].abilities == who.abilities


def test_someone_made_a_magus_has_no_seasons_to_plan(
    writer: SingleWriter, path: Path
) -> None:
    _do(writer, _switch(path))
    _do(writer, _before(path, TRAINED, typed_teacher=OLD_WAT))
    who, _, read = _held(path)
    _do(
        writer,
        Put(actor=BEA, read=read, record=replace(who, type="magus"), words="Gifted."),
    )
    again = _before(path, TRAINED, typed_teacher=OLD_WAT)
    assert_refused_unchanged(writer, path, again, match="magus's life")
    _do(writer, _switch(path, None, replaces=True))
    assert not _held(path)[1]


def test_a_plan_made_since_they_were_read_makes_finishing_stale(
    writer: SingleWriter, path: Path
) -> None:
    _do(writer, _switch(path))
    finish = FinishCreation(actor=ANA, read=_held(path)[2], character_id="ch")
    _do(writer, _before(path, TRAINED, typed_teacher=OLD_WAT))
    assert_refused_unchanged(writer, path, finish, reason="stale")


@pytest.mark.parametrize("known", [True, False])
def test_what_a_hidden_teacher_gave_one_nobody_plays_is_told_to_nobody(
    tmp_path: Path, known: bool
) -> None:
    """Whoever may read the learner would be told of the teacher by what the season
    gave. One who is private too is read by their storyguide alone."""
    learner = replace(JOCOSA, owner="", known=known)
    secret = Character(
        id="secret",
        name="Nameless",
        storyguide_id="bea",
        abilities=(AbilityXp(id="ab_brawl", xp=75),),
    )
    path = new_saga(tmp_path, learner, secret)
    with writer_on(path) as writer:
        writer.admit("bea", "storyguide")
        _do(writer, replace(_switch(path), actor=BEA))
        taught = _before(path, TRAINED, actor=BEA, teacher_id="secret")
        if known:
            assert_refused_unchanged(writer, path, taught, match="don't know of")
            return
        _do(writer, taught)
        result = _finish(writer, path)
        assert isinstance(result, Applied)
        assert not [each for each in result.checks if "1215" in each.words]
        assert any(each.teacher_id and each.gains for each in _held(path)[1])


def test_a_typed_teacher_of_teaching_has_one_score_in_it(tmp_path: Path) -> None:
    """Communication + Teaching + 3, and 6 for a class of one (DE p. 378), where
    Great Communication counts as it does for any other subject."""
    teaching = PlanSubject(ability_id="ab_teaching")
    taught = Activity(name="taught", subjects=(teaching,))
    master = TypedTeacher(name="Master Hugh", score=4, communication=5, teaching=6)
    path = new_saga(tmp_path, replace(JOCOSA, abilities=(ENGLISH,)))
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        writer.admit("bea", "storyguide")
        _do(writer, _switch(path))
        odd = _before(path, taught, typed_teacher=master)
        assert_refused_unchanged(writer, path, odd, match="are the same")
        _do(writer, _before(path, taught, typed_teacher=replace(master, score=6)))
        assert isinstance(_finish(writer, path), Applied)
        (told,) = (each for each in _held(path)[1] if each.typed_teacher)
        assert [each.xp for each in told.gains] == [5 + 6 + 3 + 6]


def test_a_season_whose_teacher_is_gone_names_nobody(tmp_path: Path) -> None:
    who = Character(
        id="ch",
        name="Jocosa",
        type="companion",
        play_state="In Creation",
        year_of_birth=1214,
        seasons_start_age=5,
    )
    wat = Character(
        id="wat", name="Wat", known=True, abilities=(AbilityXp(id="ab_brawl", xp=75),)
    )
    subject = PlanSubject(ability_id="ab_brawl")
    plan = SeasonPlan(
        id="plan",
        character_id="ch",
        year=1219,
        season="Spring",
        activity=Activity(name="trained", subjects=(subject,)),
        teacher_id="wat",
    )
    path = new_saga(tmp_path, who, wat, plan)
    with SagaReader.open(path) as saga:
        assert not broken_seasons(replay(saga, _context(who)))
        version = saga.get(Character, "wat").version
    with writer_on(path) as writer:
        gone = Delete(
            actor=Desk(), read=RecordsRead({"wat": version}), character_id="wat"
        )
        assert isinstance(writer.submit(gone).result(10), Applied)
    with SagaReader.open(path) as saga:
        (broken,) = broken_seasons(replay(saga, _context(who)))
    assert broken.words and "Wat" not in broken.words


def test_a_step_planned_by_seasons_gives_no_experience_to_spend() -> None:
    """Later Life's 15 a year are the seasons' own then. What Educated gives to
    spend stays beside them, and no age limits an Ability (DE pp. 49 and 55)."""
    who = Character(
        id="ch",
        name="Jocosa",
        type="companion",
        year_of_birth=1200,
        virtues_and_flaws=(TakenEntry(id="vf_educated"),),
    )
    later = CATALOG.budget("stage_later_life")
    educated = CATALOG.budget("vf_educated")
    assert later and educated
    budgets = (later, educated)

    def given_from(start: int | None) -> tuple[int, int, bool]:
        context = _context(replace(who, seasons_start_age=start))
        cap = creation_ability_cap(context, "ab_brawl")
        stage, gift = (experience_left(context, each).total for each in budgets)
        return stage, gift, cap is not None

    assert given_from(None) == (15 * 15, 50, True)
    assert given_from(5) == (0, 50, False)
