"""Reading a book for a season (DE pp. 378, 380 and 116): what it teaches whom,
who has a copy when, and what a seat may learn of a book or a reader hidden from
it."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import assert_refused_unchanged, new_saga, writer_on
from lesson_kit import ANA, AWARENESS, BEN, HALL, HOME, SG, XP, person, scores
from season_kit import SPRING, advance, planning, plans

from armarius.calendarium import SeasonYear
from armarius.catalog import (
    Modifier,
    Studying,
    VirtueOrFlaw,
    load_definitive_edition,
)
from armarius.commands import (
    Applied,
    DeleteBook,
    PlanSeason,
    Put,
    RecordsRead,
    SeasonRuling,
    Seat,
    SingleWriter,
    UndoAdvance,
)
from armarius.port import PlannedSeason, missing_plans, planned_seasons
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
)
from armarius.remote.protocol import (
    PlanSeasonMsg,
    PlanSeasonRuledMsg,
    build_command,
    decode_client_message,
)
from armarius.rules import (
    NO_AURA,
    Reading,
    RuleContext,
    reader_breakdown,
    season_gains,
    season_hindrance,
)
from armarius.seats import Viewer, seat_view
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
SUMMER, AUTUMN = SeasonYear("Summer", 1220), SeasonYear("Autumn", 1220)
PLAYER, OTHERS = Viewer("ana", "player"), Viewer("ben", "player")
NO_SUCH = "There is no such book for them to read."
WATCH = Activity(name="exposure", subjects=(AWARENESS,))
TAKEN = "Somebody else is to read this copy that season."
#: What a seat is told of a book it may not know of.
UNTOLD = "The book can't be read as planned."
ISLAM = PlanSubject(ability_id="ab_theology_islam")
SIGHT = PlanSubject(ability_id="ab_second_sight")
CREO = PlanSubject(art="creo")

LETTERED = scores(dead_language=4, artes_liberales=1)
MARCUS = person("marcus", "Marcus", owner="ana", covenant_id="home", abilities=LETTERED)
JULIA = replace(MARCUS, id="julia", name="Julia", owner="ben")
SUMMA = Book(
    id="summa",
    title="On Watching",
    kind="summa",
    subject=AWARENESS,
    quality=7,
    level=3,
    language="Latin",
    author="Nobody Known",
    covenant_id="home",
)
TRACT = replace(SUMMA, id="tract", title="On Owls", kind="tractatus", level=None)
#: Held by somebody no player knows of.
HERMIT = person("hermit", "Tytalus", storyguide_id="sg")
SECRET = replace(SUMMA, id="secret", covenant_id=None, character_id="hermit")


def reads(subject: PlanSubject = AWARENESS) -> Activity:
    return Activity(name="reading", subjects=(subject,))


def knowing(**by_id: int) -> tuple[AbilityXp, ...]:
    return scores(**({"dead_language": 4, "artes_liberales": 1} | by_id))


def held(vf_id: str) -> tuple[TakenEntry, ...]:
    return (TakenEntry(id=vf_id, copy_id=vf_id),)


def reader(saga_path: Path, who: Character, **reading: Any) -> RuleContext:
    with SagaReader.open(saga_path) as saga:
        info = saga.info()
    found: dict[str, Any] = {"book": SUMMA} | reading
    return RuleContext(
        saga=info,
        character=who,
        aura=NO_AURA,
        catalog=CATALOG,
        reading=Reading(**found),
    )


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(tmp_path, HALL, HOME, MARCUS, JULIA, HERMIT, SUMMA, TRACT, SECRET)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        admit(single)
        yield single


def admit(writer: SingleWriter) -> None:
    for player in ("ana", "ben"):
        writer.admit(player, "player")
    writer.admit("sg", "storyguide")


def reading(path: Path, actor: Any = ANA, book: str | None = "summa", **said: Any):
    asked: dict[str, Any] = {"activity": reads(), "book_id": book} | said
    return planning(path, actor, **asked)


def done(writer: SingleWriter, asked: PlanSeason) -> None:
    result = writer.submit(asked).result(10)
    assert isinstance(result, Applied), result


def shown(path: Path, viewer: Viewer, who: str = "marcus") -> PlannedSeason:
    with SagaReader.open(path) as saga:
        found = planned_seasons(saga, viewer, who, CATALOG)
    assert found
    return found[0]


def put_back(path: Path, *records: Record) -> Path:
    """A saga of `records` in place of the usual ones."""
    path.mkdir(exist_ok=True)
    return new_saga(path, HALL, HOME, *records)


@pytest.mark.parametrize(
    ("who", "book", "said"),
    [
        ({}, {}, ""),
        ({"abilities": knowing(dead_language=3)}, {}, "a score of 4 in Latin"),
        ({"abilities": knowing(artes_liberales=0)}, {}, "a score of 1 in Artes"),
        ({}, {"language": "occitan"}, ""),
        ({"abilities": knowing(awareness=3)}, {}, "already the book's Level of 3"),
        ({"abilities": knowing(awareness=3)}, {"kind": "tractatus", "level": None}, ""),
        ({}, {"corrupted": True}, "corrupted"),
        ({}, {"points": 3}, "isn't finished"),
        ({}, {"subject": CREO}, "about something else"),
        ({"name": "nobody known"}, {}, ""),
        (
            {"name": "nobody known"},
            {"kind": "tractatus", "level": None},
            "a tractatus of their own",
        ),
        (
            {},
            {"kind": "tractatus", "level": None, "author_id": "marcus"},
            "a tractatus of their own",
        ),
        (
            {"name": "Nobody Known"},
            {"kind": "tractatus", "level": None, "author_id": "hermit"},
            "",
        ),
    ],
)
def test_what_keeps_somebody_from_reading_a_book(
    path: Path, who: dict[str, Any], book: dict[str, Any], said: str
):
    context = reader(path, replace(MARCUS, **who), book=replace(SUMMA, **book))
    stops = season_hindrance(context, reads())
    assert stops is None if not said else stops is not None and said in stops.words


def test_a_supernatural_ability_needs_a_score_before_a_book_teaches_it(path: Path):
    book = replace(SUMMA, subject=SIGHT)
    for score, stopped in ((0, True), (1, False)):
        who = replace(MARCUS, abilities=knowing(second_sight=score))
        stops = season_hindrance(reader(path, who, book=book), reads(SIGHT))
        assert (stops is not None) == stopped


@pytest.mark.parametrize(
    ("has", "author", "score", "xp", "lines"),
    [
        ((), (), 0, 7, {"Book's Quality": 7}),
        ((), (), 2, 7, {"Book's Quality": 7}),
        (
            held("vf_book_learner"),
            (),
            0,
            10,
            {"Book's Quality": 7, "Book Learner": 3},
        ),
        (
            (),
            held("vf_incomprehensible"),
            0,
            3,
            {"Book's Quality": 7, "Incomprehensible": -4},
        ),
    ],
)
def test_what_a_season_with_a_book_gives(
    path: Path,
    has: tuple[TakenEntry, ...],
    author: tuple[TakenEntry, ...],
    score: int,
    xp: int,
    lines: dict[str, int],
):
    """Book Learner is on DE p. 72, Incomprehensible on DE p. 134. What its
    author has is named only to who may read them."""
    wrote = reader(path, replace(HERMIT, virtues_and_flaws=author))
    who = replace(MARCUS, virtues_and_flaws=has, abilities=knowing(awareness=score))
    context = reader(path, who, author=wrote)
    assert season_gains(context, reads()) == (PlanGain(subject=AWARENESS, xp=xp),)
    for known, called in ((wrote, "Incomprehensible"), (None, "Hard to learn from")):
        made = reader_breakdown(context, reads(), known)
        assert made and made.total == xp
        told = {each.label: each.amount for each in made.lines}
        named = {"Incomprehensible": called}
        assert told == {named.get(each, each): n for each, n in lines.items()}


def test_what_the_reader_shares_with_a_hidden_author_keeps_its_name(path: Path):
    entry = CATALOG.entries["vf_incomprehensible"]
    assert isinstance(entry, VirtueOrFlaw)
    slow = Modifier(
        total="advancement_total", amount=-1, when=Studying(sources=("reading",))
    )
    both = replace(entry, modifiers=(*entry.modifiers, slow))
    catalog = replace(CATALOG, entries={**CATALOG.entries, both.id: both})
    flawed = held("vf_incomprehensible")
    wrote = reader(path, replace(HERMIT, virtues_and_flaws=flawed))
    who = replace(MARCUS, virtues_and_flaws=flawed)
    context = reader(path, who, author=replace(wrote, catalog=catalog))
    made = reader_breakdown(replace(context, catalog=catalog), reads(), None)
    assert made
    assert [(each.label, each.amount) for each in made.lines] == [
        ("Book's Quality", 7),
        ("Incomprehensible", -1),
        ("Hard to learn from", -3),
    ]


def test_a_summa_takes_nobody_past_its_level(path: Path):
    awareness = AbilityXp(id="ab_awareness", xp=XP[3] - 2)
    who = replace(MARCUS, abilities=(*LETTERED, awareness))
    assert season_gains(reader(path, who), reads())[0].xp == 2
    made = reader_breakdown(reader(path, who), reads(), None)
    assert made and made.total == 2
    assert (made.lines[-1].label, made.lines[-1].amount) == ("Gain Limit of 3", -5)

    # What something they hold keeps them to is its own, and not the book's.
    wisdom = PlanSubject(ability_id="ab_enigmatic_wisdom")
    book = replace(SUMMA, subject=wisdom, level=10)
    knows = AbilityXp(id="ab_enigmatic_wisdom", xp=XP[4] - 2)
    stopped = held("vf_gorgiastic")
    who = replace(who, abilities=(*LETTERED, knows), virtues_and_flaws=stopped)
    made = reader_breakdown(reader(path, who, book=book), reads(wisdom), None)
    assert made and made.total == 2
    last = made.lines[-1]
    assert (last.label, last.amount) == ("Stopped at 4 by Gorgiastic", -5)
    assert last.citation and last.citation.page == 83


def test_wisdom_from_ignorance_learns_only_from_a_book_they_cant_read(path: Path):
    sufi = replace(
        MARCUS, abilities=scores(), virtues_and_flaws=held("vf_wisdom_from_ignorance")
    )
    sufis = PlanSubject(ability_id="ab_organization_lore", detail="Sufis")
    guild = replace(sufis, detail="A guild")

    def stopped(who: Character, subject: PlanSubject, book: Book = SUMMA) -> bool:
        context = reader(path, who, book=book)
        return season_hindrance(context, reads(subject)) is not None

    assert not stopped(sufi, ISLAM) and not stopped(sufi, sufis)
    assert stopped(sufi, AWARENESS) and stopped(sufi, guild)
    assert stopped(MARCUS, ISLAM)
    assert stopped(replace(sufi, abilities=LETTERED), ISLAM)
    assert stopped(sufi, ISLAM, replace(SUMMA, subject=CREO))


def test_a_book_is_read_and_its_season_worked_out(path: Path, writer: SingleWriter):
    done(writer, reading(path, book="tract"))
    assert shown(path, PLAYER).gains == "7 experience in Awareness"
    done(writer, planning(path, BEN, who="julia", activity=WATCH))
    before = plans(path)
    assert isinstance(advance(writer, path), Applied)
    (spent,) = plans(path)
    assert spent.applied and spent.book_id == "tract"
    with SagaReader.open(path) as saga:
        who = saga.get(Character, "marcus").record
    assert AbilityXp(id="ab_awareness", xp=7) in who.abilities
    again = reading(path, book="tract", season=SUMMER)
    assert_refused_unchanged(
        writer, path, again, match="They read this tractatus in another season."
    )
    result = writer.submit(UndoAdvance(actor=SG)).result(10)
    assert isinstance(result, Applied), result
    with SagaReader.open(path) as saga:
        assert saga.get(Character, "marcus").record == MARCUS
    assert plans(path) == before


def test_leave_to_share_a_copy_is_for_the_season_it_was_given_for(
    path: Path, writer: SingleWriter
):
    for season in (SPRING, SUMMER):
        done(writer, reading(path, BEN, who="julia", season=season))
    done(writer, reading(path, SG, ruling=SeasonRuling(shares_book=True)))
    assert_refused_unchanged(
        writer, path, reading(path, book=None, times=2), match=TAKEN
    )
    done(writer, reading(path, book=None, until=2))
    assert [each.book_shared for each in plans(path)] == [True]
    assert isinstance(advance(writer, path), Applied)
    _, then = plans(path)
    assert (then.season, then.book_shared) == ("Autumn", False)


def test_the_rest_of_a_run_goes_on_to_no_score_its_new_book_cant_teach(
    tmp_path: Path,
):
    more = replace(SUMMA, id="more", title="Of Sentries", level=5)
    saga = put_back(tmp_path, MARCUS, SUMMA, more)
    with writer_on(saga) as writer:
        admit(writer)
        excused = SeasonRuling(work_excused=True)
        done(writer, reading(saga, SG, book="more", until=5, ruling=excused))
        last = plans(saga)[-1]
        for season in (SPRING, SeasonYear(last.season, last.year)):
            assert_refused_unchanged(
                writer,
                saga,
                reading(saga, later=True, season=season),
                match="This book teaches no score above 3.",
            )


def test_a_form_opened_before_its_book_was_deleted_plans_nothing(
    path: Path, writer: SingleWriter
):
    done(writer, reading(path))
    for book in ("summa", None):
        asked = reading(path, book=book)
        if book:
            gone = DeleteBook(actor=SG, read=RecordsRead({book: 1}), book_id=book)
            assert isinstance(writer.submit(gone).result(10), Applied)
        assert_refused_unchanged(writer, path, asked, match=NO_SUCH)


def test_whoever_runs_a_character_plans_for_them_with_their_covenants_books(
    tmp_path: Path,
):
    """Another storyguide runs the covenant."""
    home = replace(HOME, storyguide_id="sg")
    saga = new_saga(tmp_path, HALL, home, replace(MARCUS, storyguide_id="two"), SUMMA)
    with writer_on(saga) as writer:
        writer.admit("two", "storyguide")
        done(writer, reading(saga, Seat("two")))


@pytest.mark.parametrize("copied", [False, True])
def test_a_tractatus_is_read_once_in_any_copy(tmp_path: Path, copied: bool):
    theirs = {"covenant_id": None, "character_id": "marcus"}
    copy = replace(TRACT, id="copy", title="ON OWLS", **theirs)
    saga = put_back(tmp_path, MARCUS, TRACT, copy)
    with writer_on(saga) as writer:
        admit(writer)
        many = reading(saga, book="tract", times=2)
        assert_refused_unchanged(
            writer, saga, many, match="A tractatus takes one season to read."
        )
        done(writer, reading(saga, book="tract", season=SUMMER))
        book = "copy" if copied else "tract"
        assert_refused_unchanged(
            writer,
            saga,
            reading(saga, book=book),
            match="They read this tractatus in another season.",
        )


@pytest.mark.parametrize("hidden", [False, True])
def test_the_second_to_ask_for_a_copy_is_refused_and_told_nobodys_name(
    path: Path, writer: SingleWriter, hidden: bool
):
    """One reader for each copy, unless the storyguide lets them share it."""
    if hidden:
        with SagaReader.open(path) as saga:
            stored = saga.get(Character, "julia")
        hide = Put(
            actor=SG,
            read=RecordsRead({"julia": stored.version}),
            record=replace(stored.record, owner="", storyguide_id="sg"),
            words="Hidden.",
        )
        assert isinstance(writer.submit(hide).result(10), Applied)
    done(writer, reading(path, SG if hidden else BEN, who="julia"))
    assert_refused_unchanged(writer, path, reading(path), match=TAKEN)
    shares = SeasonRuling(shares_book=True)
    assert_refused_unchanged(
        writer, path, reading(path, ruling=shares), reason="not permitted"
    )
    done(writer, reading(path, SG, ruling=shares))
    for who, viewer in (("marcus", PLAYER), ("julia", OTHERS)):
        if not (hidden and who == "julia"):
            assert shown(path, viewer, who).problem == ""
    # Their own change of the plan keeps what was ruled of it.
    done(writer, reading(path, book=None))
    assert plans(path)[0].book_shared
    done(writer, reading(path, SG if hidden else BEN, who="julia", season=SUMMER))
    assert_refused_unchanged(writer, path, reading(path, season=SUMMER), match=TAKEN)
    assert isinstance(advance(writer, path), Applied)


@pytest.mark.parametrize("book", ["secret", "gone", "marcus", None])
def test_a_book_that_is_hidden_is_refused_as_one_that_isnt_there_is(
    path: Path, writer: SingleWriter, book: str | None
):
    assert_refused_unchanged(writer, path, reading(path, book=book), match=NO_SUCH)
    # Nor may anyone read a book that isn't theirs or their covenant's.
    assert_refused_unchanged(
        writer, path, reading(path, SG, book="secret"), match=NO_SUCH
    )


def test_a_seat_is_told_nothing_of_a_book_it_cant_read(tmp_path: Path):
    """Their storyguide gave them a book of a covenant their player isn't shown."""
    closed = replace(HOME, known=False, storyguide_id="sg")
    who = replace(MARCUS, covenant_id="home")
    book = replace(SUMMA, title="Ashes of Ignis", level=1)
    saga = new_saga(tmp_path, HALL, closed, who, book)
    with writer_on(saga) as writer:
        admit(writer)
        done(writer, reading(saga, SG))
        with SagaReader.open(saga) as read:
            view = seat_view(read, PLAYER)
        (plan,) = (each for each in view.records if each.kind == "season_plan")
        assert plan.fields["book_id"] is None
        assert "Ashes" not in repr(view)
        # They may still change it, and are refused without a word of the book.
        done(writer, reading(saga, book=None))
        assert plans(saga)[0].book_id == "summa"
        assert_refused_unchanged(
            writer, saga, reading(saga, book=None, until=2), match=UNTOLD
        )
        assert_refused_unchanged(writer, saga, reading(saga), match=NO_SUCH)
        done(writer, reading(saga, book=None, times=2))
        assert [each.book_id for each in plans(saga)] == ["summa", "summa"]


def test_a_run_until_done_stops_where_somebody_else_has_the_book_and_goes_on(
    path: Path, writer: SingleWriter
):
    done(writer, reading(path, BEN, who="julia", season=SUMMER))
    past = reading(path, until=4)
    assert_refused_unchanged(
        writer, path, past, match="This book teaches no score above 3."
    )
    done(writer, reading(path, until=2))
    assert len(plans(path)) == 1
    done(writer, planning(path, BEN, who="julia", activity=WATCH))
    assert isinstance(advance(writer, path), Applied)
    first, then = plans(path)
    assert (first.applied, then.season, then.book_id) == (True, "Autumn", "summa")


def test_a_book_gone_by_the_seasons_end_holds_it_up(tmp_path: Path):
    plan = SeasonPlan(
        id="plan",
        character_id="marcus",
        year=1220,
        season="Spring",
        activity=reads(),
        book_id="secret",
    )
    saga = put_back(tmp_path, MARCUS, HERMIT, SECRET, plan)
    with SagaReader.open(saga) as read:
        (waits,) = missing_plans(read, CATALOG)
    assert waits.problem == UNTOLD == shown(saga, PLAYER).problem


def test_a_seat_plans_and_shares_a_book_over_the_wire(path: Path, writer: SingleWriter):
    said = {
        "request_id": "r1",
        "as_role": "player",
        "character_id": "marcus",
        "read": {"marcus": 1},
        "year": 1220,
        "season": "Spring",
        "activity": {
            "name": "reading",
            "subjects": [{"ability_id": "ab_awareness", "detail": "", "art": None}],
        },
        "book_id": "summa",
    }
    asked = decode_client_message(json.dumps({**said, "type": "plan_season"}).encode())
    assert isinstance(asked, PlanSeasonMsg)
    command = build_command(asked, "ana")
    assert isinstance(command, PlanSeason) and command.book_id == "summa"
    assert command.activity == reads() and command.season == SPRING
    ruled = {"days_away": 0, "work_excused": False, "shares_book": True} | {
        "lifts_limit": True
    }
    asked = decode_client_message(
        json.dumps({**said, **ruled, "type": "plan_season_ruled"}).encode()
    )
    assert isinstance(asked, PlanSeasonRuledMsg)
    command = build_command(asked, "sg")
    assert isinstance(command, PlanSeason) and command.ruling is not None
    assert command.ruling.shares_book is True and command.ruling.lifts_limit is True
    as_player = build_command(asked, "ana")
    assert_refused_unchanged(writer, path, as_player, reason="not permitted")
    # One that says nothing of it leaves what was ruled as it was.
    unsaid = {"days_away": 0, "work_excused": False, "type": "plan_season_ruled"}
    asked = decode_client_message(json.dumps(said | unsaid).encode())
    assert isinstance(asked, PlanSeasonRuledMsg) and asked.shares_book is None
