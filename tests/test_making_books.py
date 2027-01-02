"""Writing and copying books (DE pp. 379-381): what each season puts toward one,
what becomes of it at the season's end, and what a seat may learn of one that
isn't finished."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, assert_refused_unchanged, new_saga, writer_on
from lesson_kit import ANA, AWARENESS, BEN, HALL, HOME, SG, XP, person, scores
from older_saga_kit import set_user_version
from season_kit import SPRING, advance, planning, plans

import armarius.commands.books as book_commands
from armarius.calendarium import SeasonYear
from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Applied,
    DeleteBook,
    Desk,
    EditBook,
    NeedsConfirmation,
    PlanSeason,
    Put,
    RecordsRead,
    RunDowntime,
    SeasonRuling,
    SingleWriter,
    UndoAdvance,
    WholeSaga,
)
from armarius.port import planned_seasons
from armarius.port.diary import DiaryAsk, diary_page
from armarius.port.seasons_page import seasons_view
from armarius.records import (
    AbilityXp,
    Activity,
    ArtXp,
    Book,
    BookWork,
    Character,
    Chosen,
    NewBook,
    PlanSubject,
    Record,
    SeasonPlan,
    TakenEntry,
)
from armarius.remote.protocol import PlanSeasonMsg, build_command, decode_client_message
from armarius.rules import (
    NO_AURA,
    Making,
    RuleContext,
    books_made,
    copyist_lacks,
    most_level,
    most_tractatus,
    season_hindrance,
    season_points,
    seasons_to_finish,
    time_lost,
    written_quality,
)
from armarius.seats import (
    DESKTOP,
    TABLE,
    Viewer,
    readable,
    reads,
    seat_view,
    seen_entries,
)
from armarius.store import SagaReader, SagaStore

CATALOG = load_definitive_edition()
SUMMER, AUTUMN = SeasonYear("Summer", 1220), SeasonYear("Autumn", 1220)
IGNEM, CREO = PlanSubject(art="ignem"), PlanSubject(art="creo")
LATIN = PlanSubject(ability_id="ab_dead_language", detail="Latin")
WRITES, COPIES = Activity(name="writing"), Activity(name="copying")
OTHERS = Viewer("ben", "player")


def knowing(**by_id: int) -> tuple[AbilityXp, ...]:
    return scores(**({"dead_language": 5, "artes_liberales": 1} | by_id))


#: The book's own example, with a score of 24 in Ignem (DE p. 380).
QUINTUS = person(
    "quintus",
    "Quintus",
    type="magus",
    gifted=True,
    owner="ana",
    covenant_id="home",
    communication=-1,
    abilities=knowing(),
    arts=(ArtXp(art="ignem", xp=300),),
)
#: One who may speak Latin, and neither read nor write it (DE p. 75).
CUSTOS = TakenEntry(
    id="vf_custos",
    copy_id="c",
    choices=(Chosen(blank="abilities", value="martial"),),
)
SCRIBE = person(
    "scribe",
    "Hugo",
    owner="ana",
    covenant_id="home",
    abilities=knowing(dead_language=3, magic_theory=1),
)
JULIA = person(
    "julia", "Julia", owner="ben", covenant_id="home", abilities=knowing(awareness=1)
)
HERMIT = person("hermit", "Tytalus", storyguide_id="sg")
FIRE = NewBook(title="On Fire", kind="summa", subject=IGNEM, level=12, language="Latin")
TRACT = replace(FIRE, title="On Embers", kind="tractatus", level=None)
SUMMA = Book(
    id="summa",
    title="Sparks",
    kind="summa",
    subject=CREO,
    quality=9,
    level=10,
    language="Latin",
    author="Nobody Known",
    covenant_id="home",
)
OWLS = replace(SUMMA, id="owls", title="On Owls", kind="tractatus", level=None)
CROWS = replace(OWLS, id="crows", title="On Crows")
SECRET = replace(
    SUMMA, id="secret", title="Hidden", covenant_id=None, character_id="hermit"
)
#: Julia's own, which every seat may read, and a copy she is part way through.
HERS = replace(SUMMA, id="hers", title="Dreams", author="Julia", author_id="julia")
BEGUN = replace(
    SUMMA,
    id="begun",
    title="Secret Work",
    covenant_id=None,
    character_id="julia",
    points=3,
    maker_id="julia",
)


def work(begins: NewBook | None = None, **said: Any) -> BookWork:
    asked: dict[str, Any] = {"exposure": (LATIN,), "begins": begins}
    return BookWork(**(asked | said))


def maker(who: Character, doing: BookWork, **making: Any) -> RuleContext:
    return RuleContext(
        saga=INFO,
        character=who,
        aura=NO_AURA,
        catalog=CATALOG,
        making=Making(work=doing, **making),
    )


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    people = (QUINTUS, SCRIBE, JULIA, HERMIT)
    kept = (SUMMA, OWLS, CROWS, SECRET, HERS, BEGUN)
    return new_saga(tmp_path, HALL, HOME, *people, *kept)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        for player in ("ana", "ben"):
            single.admit(player, "player")
        single.admit("sg", "storyguide")
        yield single


def writing(path: Path, begins: NewBook = FIRE, **said: Any) -> PlanSeason:
    told: dict[str, Any] = {"who": "quintus", "work": work(begins)} | said
    return planning(path, told.pop("actor", ANA), activity=WRITES, **told)


def copying(path: Path, *sources: str, **said: Any) -> PlanSeason:
    told: dict[str, Any] = {"who": "scribe", "work": work()} | said
    told["source_ids"] = sources or ("summa",)
    return planning(path, told.pop("actor", ANA), activity=COPIES, **told)


def done(writer: SingleWriter, asked: Any) -> Applied:
    result = writer.submit(asked).result(10)
    assert isinstance(result, Applied), result
    return result


def put(writer: SingleWriter, path: Path, record: Record) -> None:
    read = _read(path, record.id)
    done(writer, Put(actor=Desk(), read=read, record=record, words="Changed it."))


def edit_book(writer: SingleWriter, path: Path, book: Book, **to: Any) -> None:
    now = replace(book, **to)
    asked = EditBook(
        actor=SG,
        read=_read(path, book.id),
        book_id=book.id,
        holder_id=now.holder_id,
        title=now.title,
        kind=now.kind,
        subject=now.subject,
        quality=now.quality,
        level=now.level,
        language=now.language,
        author=now.author,
    )
    done(writer, asked)


def idle(writer: SingleWriter, path: Path, *who: str) -> None:
    """Give everyone else a plan, so that no season waits for theirs."""
    for each in who:
        actor = BEN if each == "julia" else ANA
        watch = Activity(name="exposure", subjects=(AWARENESS,))
        done(writer, planning(path, actor, activity=watch, who=each, times=4))


def books(path: Path, holder: str) -> list[Book]:
    with SagaReader.open(path) as saga:
        return [each.record for each in saga.books(character_id=holder)]


def diary(path: Path) -> str:
    with SagaReader.open(path) as saga:
        return "\n".join(each.words for each in saga.diary_since(0, None))


@pytest.mark.parametrize(
    ("level", "seasons", "quality"), [(12, 3, 5), (6, 2, 10), (1, 1, 10)]
)
def test_a_summa_takes_as_long_and_is_as_good_as_the_books_own(
    level: int, seasons: int, quality: int
):
    new = replace(FIRE, level=level)
    context = maker(QUINTUS, work(new))
    assert season_hindrance(context, WRITES) is None
    assert season_points(context).total == 4
    assert seasons_to_finish(context) == seasons
    assert written_quality(context, new).total == quality


def test_each_level_under_half_their_score_in_an_ability_adds_3():
    who = replace(QUINTUS, communication=3, abilities=knowing(magic_theory=6))
    theory = PlanSubject(ability_id="ab_magic_theory")
    new = replace(FIRE, subject=theory, level=2)
    context = maker(who, work(new))
    assert written_quality(context, new).total == 3 + 6 + 3
    # Ten points at eight a season.
    assert seasons_to_finish(context) == 2
    teacher = (TakenEntry(id="vf_good_teacher", copy_id="t"),)
    better = replace(context, character=replace(who, virtues_and_flaws=teacher))
    assert written_quality(better, new).total == 3 + 6 + 3 + 3


@pytest.mark.parametrize(
    ("who", "new", "why"),
    [
        ({}, {"level": 13}, "a summa of Level 12 at most"),
        (
            {"arts": (ArtXp(art="ignem", xp=10),)},
            {"level": 1},
            "a score of 5 in Ignem",
        ),
        ({"abilities": knowing(dead_language=4)}, {}, "a score of 5 in Latin"),
        ({"abilities": knowing(artes_liberales=0)}, {}, "a score of 1 in Artes"),
        ({}, {"subject": AWARENESS, "level": 1}, "a score of 2 in Awareness"),
        ({"virtues_and_flaws": (CUSTOS,)}, {}, "writing Latin"),
    ],
)
def test_who_cant_write_it_is_told_why(
    who: dict[str, Any], new: dict[str, Any], why: str
):
    context = maker(replace(QUINTUS, **who), work(replace(FIRE, **new)))
    stops = season_hindrance(context, WRITES)
    assert stops is not None and why in stops.words
    # Nobody who may not read the book learns anything of it.
    assert stops.told(knows_source=False) == "The book can't be written as planned."


def test_a_score_lets_them_write_so_many_tractatus():
    """A fifth of a score of 24 in an Art, rounded up, and none of them twice."""
    titles = ["a", "b", "c", "d"]
    context = maker(QUINTUS, work(TRACT), written=frozenset(titles))
    assert season_hindrance(context, WRITES) is None
    full = maker(QUINTUS, work(TRACT), written=frozenset([*titles, "e"]))
    stops = season_hindrance(full, WRITES)
    assert stops is not None and "at most 5 tractatus" in stops.words
    again = maker(QUINTUS, work(TRACT), written=frozenset(["on embers"]))
    stops = season_hindrance(again, WRITES)
    assert stops is not None and "this title already" in stops.words
    assert [most_tractatus(each, AWARENESS) for each in (2, 3, 4)] == [1, 2, 2]
    assert [most_level(each) for each in (9, 10, 11)] == [4, 5, 5]


def test_academic_concentration_asks_whose_subject_the_book_is_on():
    logic = TakenEntry(
        id="vf_academic_concentration",
        copy_id="a",
        choices=(Chosen(blank="subject", value="logic"),),
    )
    learned = knowing(artes_liberales=3)
    who = replace(QUINTUS, virtues_and_flaws=(logic,), abilities=learned)
    artes = PlanSubject(ability_id="ab_artes_liberales")
    new = replace(FIRE, subject=artes, level=2)
    unsaid = season_hindrance(maker(who, work(new)), WRITES)
    assert unsaid is not None and "concentrate on" in unsaid.words
    own = maker(who, work(replace(new, in_their_subject=True)))
    assert season_hindrance(own, WRITES) is None
    other = maker(who, work(replace(new, in_their_subject=False)))
    stops = season_hindrance(other, WRITES)
    assert stops is not None and "a score of 2 they" in stops.words


@pytest.mark.parametrize(
    ("quickly", "scribe", "points", "quality"),
    [(False, 0, 6, 9), (False, 4, 10, 9), (True, 0, 18, 8), (True, 2, 24, 8)],
)
def test_a_copyist_puts_their_points_toward_a_copy(
    quickly: bool, scribe: int, points: int, quality: int
):
    job = AbilityXp(id="ab_profession", detail="Scribe", xp=XP[scribe])
    who = replace(SCRIBE, abilities=(*SCRIBE.abilities, *([job] if scribe else ())))
    source = replace(SUMMA, level=40)
    context = maker(who, work(quickly=quickly), sources=(source,))
    assert season_points(context).total == points
    (made,) = books_made(context)
    assert (made.points, made.quality, made.corrupted) == (points, quality, False)
    assert (made.author, made.character_id, made.maker_id) == (
        "Nobody Known",
        "scribe",
        "scribe",
    )


@pytest.mark.parametrize(
    ("subject", "skills", "lacks"),
    [
        (CREO, {}, ()),
        (CREO, {"magic_theory": 0}, ("1 in Magic Theory",)),
        (CREO, {"dead_language": 2}, ("3 in Latin",)),
        (CREO, {"artes_liberales": 0}, ("1 in Artes Liberales",)),
        (PlanSubject(ability_id="ab_parma_magica"), {"magic_theory": 0}, None),
        (AWARENESS, {"magic_theory": 0}, ()),
        (PlanSubject(ability_id="ab_second_sight"), {}, None),
        (PlanSubject(ability_id="ab_second_sight"), {"magic_lore": 1}, ()),
        (PlanSubject(ability_id="ab_second_sight"), {"second_sight": 1}, ()),
    ],
)
def test_an_unskilled_scribe_corrupts_the_copy(
    subject: PlanSubject,
    skills: dict[str, int],
    lacks: tuple[str, ...] | None,
):
    """They may copy it all the same."""
    usual = {"dead_language": 3, "magic_theory": 1}
    who = replace(SCRIBE, abilities=knowing(**(usual | skills)))
    source = replace(SUMMA, subject=subject)
    context = maker(who, work(), sources=(source,))
    found = copyist_lacks(context, source)
    assert found if lacks is None else found == lacks
    assert season_hindrance(context, COPIES) is None
    assert books_made(context)[0].corrupted is bool(found)
    spoiled = replace(context, making=Making(work=work(), sources=(_spoiled(source),)))
    assert books_made(spoiled)[0].corrupted
    unread = replace(who, virtues_and_flaws=(CUSTOS,))
    assert books_made(replace(context, character=unread))[0].corrupted


def _spoiled(book: Book) -> Book:
    return replace(book, corrupted=True)


def test_months_lost_take_a_third_each_of_a_seasons_points():
    """Rounded up, and all three leave nothing to work in (DE p. 379)."""
    context = maker(SCRIBE, work(), sources=(replace(SUMMA, level=40),))
    found = [
        season_points(context, time_lost(SCRIBE, SPRING, days)).total
        for days in (0, 30, 60)
    ]
    assert found == [6, 4, 2]
    author = maker(QUINTUS, work(FIRE))
    assert season_points(author, time_lost(QUINTUS, SPRING, 30)).total == 3
    gone = time_lost(SCRIBE, SPRING, 90)
    stops = season_hindrance(context, COPIES, gone)
    assert stops is not None and "all three months" in stops.words
    three = maker(SCRIBE, work(quickly=True), sources=(OWLS, OWLS, OWLS))
    made = [
        len(books_made(three, time_lost(SCRIBE, SPRING, days))) for days in (0, 30, 60)
    ]
    assert made == [3, 2, 1]
    for about in (maker(QUINTUS, work(TRACT)), maker(SCRIBE, work(), sources=(OWLS,))):
        found = []
        for days in (0, 30, 60):
            less = time_lost(about.character, SPRING, days)
            (book,) = books_made(about, less)
            found.append((book.points, seasons_to_finish(about, less)))
        assert found == [(None, 1), (2, 2), (1, 2)]
    one = maker(SCRIBE, work(quickly=True), sources=(OWLS,))
    assert books_made(one, time_lost(SCRIBE, SPRING, 60))[0].points is None
    two = maker(SCRIBE, work(quickly=True), sources=(OWLS, OWLS))
    made = [
        len(books_made(two, time_lost(SCRIBE, SPRING, days))) for days in (0, 30, 60)
    ]
    assert made == [2, 2, 1]


def test_a_summa_is_written_season_by_season_until_it_is_finished(
    writer: SingleWriter, path: Path
):
    idle(writer, path, "scribe", "julia")
    done(writer, writing(path, work=work(FIRE, until_done=True)))
    assert [each.season for each in plans(path, "quintus")] == [
        "Spring",
        "Summer",
        "Autumn",
    ]
    for points in (4, 8):
        advance(writer, path)
        (draft,) = books(path, "quintus")
        assert (draft.points, draft.maker_id, draft.quality) == (points, "quintus", 5)
    advance(writer, path)
    (book,) = books(path, "quintus")
    assert (book.points, book.maker_id, book.level) == (None, None, 12)
    assert (book.author, book.author_id) == ("Quintus", "quintus")
    spent = plans(path, "quintus")
    assert all(each.applied and each.making_id == book.id for each in spent)
    told = diary(path)
    assert "On Fire has 4 of the 12 points it takes." in told
    assert "They finished On Fire." in told
    with SagaReader.open(path) as saga:
        who = saga.get(Character, "quintus").record
    assert next(each.xp for each in who.abilities if each.id == "ab_dead_language") > 75


def test_a_run_until_done_goes_on_past_time_lost_and_stops_once_it_is(
    writer: SingleWriter, path: Path
):
    idle(writer, path, "scribe", "julia")
    short = replace(FIRE, level=4)
    doing = work(short, until_done=True)
    lost = SeasonRuling(days_away=60)
    done(writer, writing(path, short, work=doing, ruling=lost, actor=SG))
    assert len(plans(path, "quintus")) == 1
    advance(writer, path)
    more = plans(path, "quintus")[1]
    assert more.season == "Summer" and more.work is not None
    assert more.work.goes_on and more.work.begins is None
    assert more.making_id == books(path, "quintus")[0].id
    advance(writer, path)
    assert books(path, "quintus")[0].points is None
    assert len(plans(path, "quintus")) == 2


def test_a_book_finished_early_leaves_the_rest_of_its_run_nothing(
    writer: SingleWriter, path: Path
):
    """Neither another season of the run nor one planned apart for the same book."""
    idle(writer, path, "scribe", "julia")
    short = replace(FIRE, level=8)
    lost = SeasonRuling(days_away=60)
    done(
        writer,
        writing(path, work=work(short, until_done=True), ruling=lost, actor=SG),
    )
    held = plans(path, "quintus")
    for each in held[1:]:
        season = SeasonYear(each.season, each.year)
        done(writer, planning(path, ANA, season, None, "quintus"))
    done(writer, writing(path, short, season=SUMMER, times=3))
    advance(writer, path)
    # Two points, and then four a season.
    assert [each.making_id for each in plans(path, "quintus")] == [
        books(path, "quintus")[0].id
    ] * 4
    advance(writer, path)
    advance(writer, path)
    (book,) = books(path, "quintus")
    assert book.points is None
    assert [each.applied for each in plans(path, "quintus")] == [True] * 3


@pytest.mark.parametrize(
    ("first", "then"),
    [
        ({"times": 3}, {"later": True}),
        ({"times": 2}, {"times": 2}),
        ({"work": work(until_done=True)}, {"work": work()}),
    ],
)
def test_the_end_of_a_run_changed_before_it_begins_goes_on_with_its_book(
    writer: SingleWriter, path: Path, first: dict[str, Any], then: dict[str, Any]
):
    """However it is changed, the copy the first season begins is the only one."""
    idle(writer, path, "scribe", "julia")
    seasons = 2 if "work" in first else 3
    edit_book(writer, path, SUMMA, level=6 * seasons)
    done(writer, copying(path, who="quintus", **first))
    brawling = (LATIN, PlanSubject(ability_id="ab_brawl"))
    other = replace(then.get("work") or work(), exposure=brawling)
    asked = planning(path, ANA, SUMMER, COPIES, "quintus", **(then | {"work": other}))
    done(writer, asked)
    for _ in range(seasons):
        advance(writer, path)
    (copy,) = books(path, "quintus")
    assert copy.points is None
    spent = plans(path, "quintus")
    assert [(each.applied, each.making_id) for each in spent] == [
        (True, copy.id)
    ] * seasons


def test_a_copy_goes_on_only_from_what_it_was_copied_from(
    writer: SingleWriter, path: Path
):
    """Called something else since, it is still that book. Another on the same
    subject and to the same Level isn't."""
    idle(writer, path, "quintus", "julia")
    done(writer, copying(path))
    advance(writer, path)
    (copy,) = books(path, "scribe")
    on = {"work": work(goes_on=True), "making_id": copy.id, "season": SUMMER}
    asked = copying(path, "hers", **on)
    assert_refused_unchanged(writer, path, asked, match="is of another book")
    edit_book(writer, path, HERS, title="Embers", author=SUMMA.author)
    edit_book(writer, path, copy, title="Embers")
    assert_refused_unchanged(writer, path, asked, match="is of another book")
    edit_book(writer, path, copy)
    edit_book(writer, path, SUMMA, title="Embers and Sparks")
    done(writer, copying(path, **on))
    read = _read(path, "summa")
    done(writer, DeleteBook(actor=SG, read=read, book_id="summa"))
    waits = advance(writer, path)
    assert not isinstance(waits, Applied)
    assert books(path, "scribe") == [copy]


def test_nothing_is_left_planned_for_a_book_that_is_finished(
    writer: SingleWriter, path: Path
):
    """Gone on with from another of the same book, or planned a season at a time."""
    idle(writer, path, "scribe", "julia")
    edit_book(writer, path, HERS, title=SUMMA.title, author=SUMMA.author)
    done(writer, copying(path, who="quintus", times=3))
    advance(writer, path)
    (copy,) = books(path, "quintus")
    on = {"work": work(goes_on=True), "making_id": copy.id, "season": AUTUMN}
    done(writer, copying(path, "hers", who="quintus", **on))
    advance(writer, path)
    (copy,) = books(path, "quintus")
    assert copy.points is None and len(plans(path, "quintus")) == 2
    short = replace(FIRE, level=8)
    for season in (AUTUMN, SeasonYear("Winter", 1220), SeasonYear("Spring", 1221)):
        done(writer, writing(path, short, season=season))
    advance(writer, path)
    advance(writer, path)
    assert all(each.points is None for each in books(path, "quintus"))
    assert [each.applied for each in plans(path, "quintus")] == [True] * 4


def test_downtime_finishes_one_book_and_one_undo_takes_it_back(
    writer: SingleWriter, path: Path
):
    idle(writer, path, "quintus", "julia")
    done(writer, copying(path, work=work(until_done=True)))
    watch = Activity(name="exposure", subjects=(AWARENESS,))
    done(writer, planning(path, ANA, AUTUMN, watch, "scribe"))
    before = plans(path, "scribe")
    with SagaReader.open(path) as saga:
        read = WholeSaga(saga.change_counter)
    until = SeasonYear("Winter", 1220)
    done(writer, RunDowntime(actor=Desk(), read=read, until=until))
    (copy,) = books(path, "scribe")
    assert (copy.title, copy.points, copy.maker_id) == ("Sparks", None, None)
    assert [each.making_id for each in plans(path, "scribe")] == [copy.id] * 2 + [None]
    done(writer, UndoAdvance(actor=Desk()))
    assert books(path, "scribe") == []
    assert plans(path, "scribe") == before


def test_one_who_holds_the_most_books_begins_no_other(
    writer: SingleWriter, path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(book_commands, "MOST_BOOKS", 1)
    done(writer, writing(path))
    edit_book(writer, path, OWLS, covenant_id=None, character_id="quintus")
    full = "Nobody holds more than 1 books."
    asked = writing(path, TRACT, season=SUMMER)
    assert_refused_unchanged(writer, path, asked, match=full)


@pytest.mark.parametrize("until_done", [False, True])
@pytest.mark.parametrize("changed", [SPRING, SUMMER])
@pytest.mark.parametrize("who", ["quintus", "scribe"])
def test_one_season_of_a_run_changed_alone_is_still_work_on_its_book(
    writer: SingleWriter, path: Path, who: str, changed: SeasonYear, until_done: bool
):
    """The rest neither begins another nor is left behind when it is finished."""
    idle(writer, path, "julia", *({"quintus", "scribe"} - {who}))
    times = 1 if until_done else 2
    short = replace(FIRE, level=8)
    if who == "quintus":
        doing = work(short, until_done=until_done)
        asked = writing(path, work=doing, times=times)
    else:
        doing = work(until_done=until_done)
        asked = copying(path, work=doing, times=times)
    done(writer, asked)
    if changed == SUMMER:
        advance(writer, path)
    held = next(each for each in plans(path, who) if not each.applied)
    assert held.work is not None
    other = replace(held.work, exposure=(LATIN, PlanSubject(ability_id="ab_brawl")))
    activity = WRITES if who == "quintus" else COPIES
    asked = planning(path, ANA, changed, activity, who, work=other)
    done(writer, asked)
    for _ in range(1 if changed == SUMMER else 2):
        assert isinstance(advance(writer, path), Applied)
    (book,) = books(path, who)
    assert book.points is None
    spent = plans(path, who)
    assert [(each.applied, each.making_id) for each in spent] == [(True, book.id)] * 2


def test_the_rest_of_a_run_until_done_changes_together(
    writer: SingleWriter, path: Path
):
    done(writer, writing(path, work=work(FIRE, until_done=True)))
    other = work(FIRE, until_done=True, exposure=(LATIN, IGNEM))
    done(writer, writing(path, work=other, later=True))
    found = plans(path, "quintus")
    assert [each.work for each in found] == [other] * 3
    alone = writing(path, work=work(FIRE))
    why = "How long a run lasts is changed for all that is left of it."
    assert_refused_unchanged(writer, path, alone, match=why)


def test_writing_and_copying_dont_go_on_with_each_others_books(
    writer: SingleWriter, path: Path
):
    """A copy takes its source to the end, and a summa its author's own pace."""
    idle(writer, path, "julia")
    done(writer, writing(path))
    done(writer, copying(path))
    advance(writer, path)
    (draft,), (copy,) = books(path, "quintus"), books(path, "scribe")
    assert (draft.is_copy, copy.is_copy) == (False, True)
    on = work(goes_on=True)
    none = "There is no such book for them to go on with."
    asked = writing(path, who="scribe", work=on, making_id=copy.id, season=SUMMER)
    assert_refused_unchanged(writer, path, asked, match=none)
    asked = copying(path, who="quintus", work=on, making_id=draft.id, season=SUMMER)
    assert_refused_unchanged(writer, path, asked, match=none)


def test_what_is_copied_from_a_hidden_library_tells_nothing_of_it(
    writer: SingleWriter, path: Path
):
    """Its title is only in its storyguide's Diary until it is known of, nor can their
    player ask how long it takes."""
    put(writer, path, replace(HOME, known=False))

    def told(who: Viewer) -> str:
        with SagaReader.open(path) as saga:
            page = diary_page(saga, who, DiaryAsk(character_id="scribe", show_all=True))
        return page.entries[0].words

    player, storyguide = Viewer("ana", "player"), Viewer("sg", "storyguide")
    for source, title in (("summa", "Sparks"), ("owls", "On Owls")):
        done(writer, copying(path, source, actor=SG))
        assert "in Copying a book." in told(player)
        assert title in told(storyguide)
        for more in ({"times": 2}, {"work": work(until_done=True)}):
            asked = planning(path, ANA, SPRING, COPIES, "scribe", **more)
            why = "Only their storyguide can say how long this work lasts."
            assert_refused_unchanged(writer, path, asked, match=why)
    put(writer, path, HOME)
    assert "On Owls" in told(player)


def test_the_diary_names_a_copy_only_to_who_may_read_it(tmp_path: Path):
    """Whoever runs the copyist may know nothing of what it was copied from."""
    plan = SeasonPlan(
        id="p",
        character_id="scribe",
        year=1220,
        season="Spring",
        activity=COPIES,
        work=work(),
        source_ids=("owls",),
    )
    library = replace(HOME, known=False, storyguide_id="other")
    path = new_saga(tmp_path, HALL, library, SCRIBE, OWLS, plan)
    with writer_on(path) as writer:
        writer.admit("sg", "storyguide")
        advance(writer, path)
    (copy,) = books(path, "scribe")
    runs = Viewer("sg", "storyguide")
    with SagaReader.open(path) as saga:
        assert not reads(runs, saga, OWLS) and reads(runs, saga, copy)
        seen = str([*seen_entries(saga, runs, saga.diary_since(0))])
        assert "a copy of On Owls" in seen


def test_an_older_sagas_books_and_plans_are_as_they_were(tmp_path: Path):
    """Nobody is at work on a book of theirs, finished or not."""
    book = replace(SUMMA, covenant_id=None, character_id="hermit", points=1)
    plan = SeasonPlan(
        id="p",
        character_id="hermit",
        year=1220,
        season="Spring",
        activity=Activity(name="reading", subjects=(CREO,)),
        book_id=book.id,
    )
    path = new_saga(tmp_path, HERMIT, book, plan)
    set_user_version(path, 40)
    with SagaStore.open(path) as saga:
        assert saga.get(Book, book.id).record == book
        assert saga.get(SeasonPlan, "p").record == plan


def test_a_reader_of_a_finished_book_has_no_book_once_it_is_undone(
    writer: SingleWriter, path: Path
):
    """Undo puts back the whole saga, a plan made since for the new book too."""
    idle(writer, path, "scribe", "julia")
    done(writer, writing(path, replace(TRACT, subject=LATIN)))
    before = plans(path, "quintus")
    advance(writer, path)
    (book,) = books(path, "quintus")
    reads = Activity(name="reading", subjects=(LATIN,))
    given = EditBook(
        actor=SG,
        read=_read(path, book.id),
        book_id=book.id,
        holder_id="julia",
        title=book.title,
        kind=book.kind,
        subject=book.subject,
        quality=book.quality,
        language=book.language,
        author=book.author,
    )
    done(writer, given)
    followed = planning(
        path,
        SG,
        season=SUMMER,
        who="julia",
        activity=reads,
        book_id=book.id,
    )
    done(writer, followed)
    assert book.id in {each.book_id for each in plans(path, "julia")}
    warned = writer.submit(UndoAdvance(actor=Desk())).result(10)
    assert isinstance(warned, NeedsConfirmation)
    done(writer, UndoAdvance(actor=Desk(), confirm_at=warned.change_counter))
    assert books(path, "quintus") == []
    assert books(path, "julia") == [BEGUN]
    assert plans(path, "quintus") == before
    assert not any(each.book_id for each in plans(path, "julia"))


def test_three_tractatus_are_copied_quickly_in_a_season(
    writer: SingleWriter, path: Path
):
    idle(writer, path, "quintus", "julia")
    asked = copying(path, "owls", "owls", "owls", work=work(quickly=True))
    done(writer, asked)
    result = advance(writer, path)
    assert isinstance(result, Applied) and result.created_id is None
    made = books(path, "scribe")
    assert [(each.title, each.quality) for each in made] == [("On Owls", 8)] * 3
    assert "They finished 3 copies of On Owls." in diary(path)


def test_different_tractatus_copied_together_are_all_named_afterwards(
    writer: SingleWriter, path: Path
):
    """Only those there was time for (DE p. 379)."""
    idle(writer, path, "quintus", "julia")
    lost = SeasonRuling(days_away=30)
    quick = work(quickly=True)
    done(
        writer,
        copying(path, "owls", "crows", "owls", work=quick, ruling=lost, actor=SG),
    )
    advance(writer, path)
    with SagaReader.open(path) as saga:
        (spent,) = planned_seasons(saga, DESKTOP, "scribe", CATALOG) or ()
        page = str(seasons_view(saga, DESKTOP, CATALOG).seasons)
    assert spent.book == "On Owls, On Crows"
    assert "Copying: On Owls, On Crows" in page
    (plan,) = plans(path, "scribe")
    assert plan.source_ids == ("owls", "crows")


def test_no_seat_but_its_makers_and_the_storyguides_learns_of_an_unfinished_book(
    writer: SingleWriter, path: Path
):
    """Nothing says what it is, what it is copied from or that it is corrupted,
    wherever the other seat looks."""
    idle(writer, path, "julia")
    put(writer, path, replace(SCRIBE, abilities=scores(), known=True))
    put(writer, path, replace(QUINTUS, known=True))
    done(writer, writing(path, work=work(FIRE, until_done=True)))
    done(writer, copying(path, times=2))
    assert "Writing On Fire, until it is finished." in diary(path)
    advance(writer, path)
    (draft,), (copy,) = books(path, "quintus"), books(path, "scribe")
    assert draft.points == 4 and copy.points == 6 and copy.corrupted
    made = {draft.id, copy.id}
    with SagaReader.open(path) as saga:
        for other in (OTHERS, TABLE):
            sent = str(seat_view(saga, other))
            page = str(seasons_view(saga, other, CATALOG).seasons)
            told = str([*seen_entries(saga, other, saga.diary_since(0))])
            listed = {
                who: planned_seasons(saga, other, who, CATALOG) or ()
                for who in ("quintus", "scribe")
            }
            for said in (sent, page, told, str(listed)):
                assert "On Fire" not in said
                assert not any(each in said for each in made)
            assert "'Writing'" in page and "'Copying'" in page
            for said in (page, told, str(listed)):
                assert "Sparks" not in said
            assert {each.doing for each in listed["scribe"]} == {"Copying"}
            assert not {each.book for of in listed.values() for each in of} - {""}
        for maker in (Viewer("ana", "player"), DESKTOP):
            assert made <= {each.id for each in readable(saga, Book, maker)}
            page = str(seasons_view(saga, maker, CATALOG).seasons)
            assert "Writing: On Fire" in page and "Copying: Sparks" in page


def _read(path: Path, *ids: str) -> RecordsRead:
    with SagaReader.open(path) as saga:
        return RecordsRead(dict(saga.versions(list(ids))))


def test_a_copy_is_its_copiers_and_not_its_authors_to_read_until_finished(
    writer: SingleWriter, path: Path
):
    """Julia wrote the book, and her player learns nothing of the copy."""
    idle(writer, path, "quintus", "julia")
    put(writer, path, replace(SCRIBE, known=True))
    done(writer, copying(path, "hers", times=2))
    advance(writer, path)
    (copy,) = books(path, "scribe")
    assert (copy.points, copy.author_id, copy.maker_id) == (6, "julia", "scribe")
    with SagaReader.open(path) as saga:
        assert copy not in readable(saga, Book, OTHERS)
        assert copy in readable(saga, Book, Viewer("ana", "player"))
    advance(writer, path)
    (copy,) = books(path, "scribe")
    assert copy.points is None
    with SagaReader.open(path) as saga:
        assert copy in readable(saga, Book, OTHERS)


def test_a_hidden_book_is_refused_as_one_that_isnt_there(
    writer: SingleWriter, path: Path
):
    """Nor is one they can't read told from one that isn't theirs to copy, or an
    unfinished one from any other."""
    for source in ("secret", "nothing", "begun"):
        asked = copying(path, source)
        none = "There is no such book for them to copy."
        assert_refused_unchanged(writer, path, asked, match=none)
    for book in ("begun", "nothing", "summa"):
        asked = writing(path, work=work(goes_on=True), making_id=book)
        none = "There is no such book for them to go on with."
        assert_refused_unchanged(writer, path, asked, match=none)


def test_a_book_deleted_part_way_is_not_begun_again(writer: SingleWriter, path: Path):
    idle(writer, path, "scribe", "julia")
    done(writer, writing(path, times=3))
    advance(writer, path)
    (draft,) = books(path, "quintus")
    read = _read(path, draft.id)
    done(writer, DeleteBook(actor=ANA, read=read, book_id=draft.id))
    with SagaReader.open(path) as saga:
        shown = planned_seasons(saga, DESKTOP, "quintus", CATALOG) or ()
    assert [each.problem for each in shown[1:]] == [
        "They have no such book to go on with."
    ] * 2
    advance(writer, path)
    assert books(path, "quintus") == []


@pytest.mark.parametrize(
    ("said", "why"),
    [
        ({"until": 5}, "until it is finished, not to a score"),
        ({"source_ids": ("summa",)}, "Only one who copies"),
        ({"work": work(FIRE, until_done=True), "times": 2}, "A run is of so many"),
        ({"work": work(TRACT), "times": 2}, "A tractatus takes one season"),
        ({"work": work(TRACT, until_done=True)}, "A tractatus takes one season"),
        ({"work": None}, "Say what they are to write or copy"),
        ({"making_id": "summa"}, "go on with the book they have begun"),
        (
            {"work": work(FIRE, exposure=(PlanSubject(ability_id="ab_nothing"),))},
            "no such",
        ),
    ],
)
def test_odd_work_on_a_book_is_refused(
    writer: SingleWriter, path: Path, said: dict[str, Any], why: str
):
    assert_refused_unchanged(writer, path, writing(path, **said), match=why)


def test_a_seat_asks_for_the_same_work_as_the_desktop():
    asked = {
        "type": "plan_season",
        "request_id": "r",
        "as_role": "player",
        "character_id": "scribe",
        "read": {"scribe": 1},
        "year": 1220,
        "season": "Spring",
        "activity": {"name": "copying"},
        "work": {"exposure": [{"art": "creo"}], "quickly": True},
        "source_ids": ["owls", "owls"],
    }
    message = decode_client_message(json.dumps(asked).encode())
    assert isinstance(message, PlanSeasonMsg)
    built = build_command(message, "ana")
    assert isinstance(built, PlanSeason)
    assert built.work == BookWork(exposure=(CREO,), quickly=True)
    assert built.source_ids == ("owls", "owls")
    with pytest.raises(Exception, match="source_ids"):
        many = asked | {"source_ids": ["owls"] * 4}
        decode_client_message(json.dumps(many).encode())


def test_an_unfinished_book_keeps_what_its_points_were_counted_for(
    writer: SingleWriter, path: Path
):
    asked = EditBook(
        actor=BEN,
        read=_read(path, "begun"),
        book_id="begun",
        holder_id="julia",
        title="Renamed",
        kind="summa",
        subject=CREO,
        quality=9,
        level=10,
        language="Latin",
        author=BEGUN.author,
    )
    lower = replace(asked, level=2)
    assert_refused_unchanged(writer, path, lower, match="keeps its kind")
    done(writer, asked)
    assert books(path, "julia") == [replace(BEGUN, title="Renamed")]


def test_a_plan_for_nothing_else_has_work_on_a_book():
    with pytest.raises(ValueError, match="writes or copies"):
        SeasonPlan(
            id="p",
            character_id="c",
            year=1220,
            season="Spring",
            activity=Activity(name="exposure", subjects=(CREO,)),
            work=work(FIRE),
        )
