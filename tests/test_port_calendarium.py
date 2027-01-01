"""The Calendarium at the port: what a month shows each viewer, and the forms
that move the date and change a Calendar entry."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import cast

import pytest
from conftest import (
    assert_refused_unchanged,
    made_up_pack,
    new_saga,
    taken_as,
    writer_on,
)
from rules_kit import wound
from test_vis_hunger import HUNGRY

from armarius.calendarium import last_night, next_after, season_of
from armarius.catalog import Catalog, load_definitive_edition
from armarius.commands import (
    AddCalendarEntry,
    AddPlace,
    Applied,
    Desk,
    Result,
    RevealCalendarEntry,
    UndoAdvance,
)
from armarius.commands.dates import DUE_SOURCES
from armarius.commands.writer import Request
from armarius.port import (
    Act,
    ActForm,
    AddEntryForm,
    Answer,
    DatePanel,
    DayView,
    DeleteCharacterForm,
    DeleteEntryForm,
    DeletePlaceForm,
    EditEntryForm,
    FormRequest,
    HideEntryForm,
    MonthGridView,
    RevealEntryForm,
    SagaView,
    saga_view,
)
from armarius.port.almanac import typed_date
from armarius.port.pages import Page, PageAsk
from armarius.records import (
    TROUPE,
    CalendarEntry,
    Character,
    Condition,
    Covenant,
    Place,
    Recurrence,
    SagaDate,
    SagaInfo,
    SeasonYear,
    VisHunger,
)
from armarius.remote.seat_pages import Look, SeatPages
from armarius.seats import DESKTOP, TABLE, Viewer
from armarius.store import SagaReader

ANA = Viewer("ana", "player")
SG = Viewer("sg", "storyguide")
#: A Wednesday.
NOW = SagaDate(year=1220, month=6, day=10)
INFO = SagaInfo(name="Matrix", date=NOW)
JUNE = 1220 * 12 + 5

COUNCIL = CalendarEntry(
    id="council",
    name="Council at Fengheld",
    recurrence=Recurrence(recurs="once", year=1220, month=6, day=18),
    day_kind="neither",
)
BELL = CalendarEntry(
    id="bell",
    name="The drowned bell tolls",
    recurrence=Recurrence(recurs="once", year=1220, month=6, day=13),
    day_kind="evil_day",
    known=True,
)
MARKET = CalendarEntry(
    id="market",
    name="Market at the ford",
    recurrence=Recurrence(
        recurs="monthly_weekday",
        weekday="thursday",
        which=3,
        first_year=1220,
        last_year=1240,
    ),
    day_kind="neither",
)
GUNNAR = Character(
    id="gunnar",
    name="Gunnar",
    type="grog",
    play_state="In Play",
    wounds=(
        replace(wound("Light"), interval_from=SagaDate(year=1220, month=6, day=8)),
    ),
)


NATIVITY = {
    "id": "nativity",
    "name": "Nativity of Saint John",
    "kind": "event",
    "day_kind": "holy_day",
    "recurs": "yearly",
    "month": 6,
    "day": 24,
}


@pytest.fixture(name="catalog", scope="module")
def catalog_fixture(tmp_path_factory: pytest.TempPathFactory) -> Catalog:
    """With one holy day that two sources both name."""
    again = {**NATIVITY, "id": "nativity-2", "name": "nativity of saint john"}
    folder = tmp_path_factory.mktemp("pack") / "events"
    return made_up_pack(folder, NATIVITY, again, base=load_definitive_edition())


def grid(
    path: Path, catalog: Catalog, viewer: Viewer = DESKTOP, month: int | None = None
) -> MonthGridView:
    with SagaReader.open(path) as reader:
        return saga_view(reader, viewer, catalog, month=month).calendarium


def on(view: MonthGridView, day: int) -> DayView:
    return view.days[day - 1]


def form(
    path: Path, catalog: Catalog, asks: ActForm, viewer: Viewer = DESKTOP
) -> FormRequest | None:
    with SagaReader.open(path) as reader:
        found = asks.request(reader, viewer, catalog)
    return cast("FormRequest | None", found)


def asked(of: FormRequest, **given: Answer) -> dict[str, Answer]:
    """What each question holds once `given` is answered."""
    return {each.key: each.now for each in of.asked(given).questions}


def names(view: MonthGridView, day: int) -> list[tuple[str, str]]:
    return [(each.name, each.mark) for each in on(view, day).events]


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(tmp_path, COUNCIL, BELL, MARKET, GUNNAR, info=INFO)


def test_a_month_shows_a_storyguide_every_day_and_what_lies_on_the_way(
    path: Path, catalog: Catalog
) -> None:
    view = grid(path, catalog)
    assert (view.title, view.month, view.blanks) == ("June 1220", JUNE, 1)
    assert (view.season, view.year) == ("Summer", 1220)
    assert len(view.days) == 30
    assert [d.number for d in view.days if d.is_today] == [10]
    assert [d.number for d in view.days if d.is_sunday] == [7, 14, 21, 28]
    assert names(view, 13) == [("The drowned bell tolls", "evil_day")]
    assert names(view, 15) == [("Recovery roll: Gunnar", "due")]
    # A Calendar entry each, but what two imports both name once.
    assert names(view, 18) == [
        ("Council at Fengheld", "entry"),
        ("Market at the ford", "entry"),
    ]
    assert names(view, 24) == [("Nativity of Saint John", "holy_day")]
    chosen = on(view, 18)
    assert (chosen.title, chosen.subtitle) == ("18 June 1220", "Thursday, in Summer")
    council, market = chosen.events
    assert [(f.label, f.value) for f in council.facts] == [("Recurs", "once")]
    assert [(f.label, f.value) for f in market.facts] == [
        ("Recurs", "every month, third Thursday"),
        ("Years", "1220 to 1240"),
    ]
    assert (council.kind, council.note) == (
        "Calendar entry",
        "Only the storyguide sees it.",
    )
    assert chosen.away == "8 days"
    assert chosen.on_the_way == (
        "13 June, The drowned bell tolls",
        "15 June, Recovery roll: Gunnar",
    )
    # A move goes only forward, and no further than this season.
    assert [d.number for d in view.days if d.advance] == [*range(11, 31)]
    assert view.after is not None
    assert not [d for d in grid(path, catalog, month=1220 * 12 + 8).days if d.advance]


def test_a_player_reads_no_closed_entry_due_roll_or_sign_of_either(
    path: Path, catalog: Catalog
) -> None:
    view = grid(path, catalog, ANA)
    assert names(view, 13) == [("The drowned bell tolls", "evil_day")]
    assert names(view, 15) == names(view, 18) == []
    assert names(view, 24) == [("Nativity of Saint John", "holy_day")]
    assert not view.acts and not view.until
    for day in view.days:
        assert day.advance is None and day.add is None and not day.on_the_way
        assert not any(each.acts or each.note for each in day.events)
    said = repr(view)
    assert not any(word in said for word in ("Fengheld", "Gunnar", "ford"))


def test_advance_until_offers_each_event_once_by_the_seasons_end(
    path: Path, catalog: Catalog
) -> None:
    said = [(u.group, u.name, u.date, u.away) for u in grid(path, catalog, SG).until]
    assert said == [
        ("next", "Nightfall", "Wed 10 June", "tonight"),
        ("next", "Next thing due: Recovery roll, Gunnar", "Mon 15 June", "5 days"),
        ("events", "The drowned bell tolls", "Sat 13 June", "3 days"),
        ("events", "Council at Fengheld", "Thu 18 June", "8 days"),
        ("events", "Market at the ford", "Thu 18 June", "8 days"),
        ("events", "Nativity of Saint John", "Wed 24 June", "14 days"),
        ("end", "Season's end", "Mon 31 August", "82 days"),
    ]


def test_the_calendar_marks_what_each_due_source_has_next(
    tmp_path: Path, catalog: Catalog
) -> None:
    """Short-Term Fatigue is left out: any move at all ends it. A hunger for vis
    comes due only with the season's end."""
    now = replace(NOW, month=8)
    cold = Condition(id="cold", name="Chill", last_day=replace(now, day=19))
    rider = replace(
        GUNNAR,
        wounds=(replace(wound("Light"), interval_from=replace(now, day=8)),),
        conditions=(cold,),
        travelling_hard=True,
        fatigue_counts_from=now,
        covenant_id="home",
        virtues_and_flaws=(taken_as("vf_bound_to_realm", "faerie"),),
    )
    home = Covenant(id="home", name="Durenmar", place_id="keep")
    keep = Place(id="keep", name="Keep")
    path = new_saga(tmp_path, keep, home, rider, info=replace(INFO, date=now))
    last = last_night(season_of(now))
    view = grid(path, catalog, SG)
    marked = {
        day.number: [each.name for each in day.events if each.mark == "due"]
        for day in view.days
    }
    with SagaReader.open(path) as saga:
        found = [source(saga, last, catalog) for source in DUE_SOURCES]
    days = [due.when.day for due in found if due]
    assert len(days) == len(DUE_SOURCES) - 2
    assert sorted(days) == [day for day, names in marked.items() if names]
    assert marked[10] == ["Hard travel: Gunnar"]
    assert marked[31] == ["Stamina roll: Gunnar"]
    assert view.until[1].name == "Next thing due: Hard travel, Gunnar"


def test_a_hunger_for_vis_is_marked_for_its_own_player_and_storyguide_alone(
    tmp_path: Path, catalog: Catalog
) -> None:
    """On its season's last day until the season has had its pawn. Everyone may
    read who these characters are, and the troupe's has no player of their own."""
    bob = replace(HUNGRY, name="Bob", wounds=GUNNAR.wounds)
    shared = replace(HUNGRY, id="shared", name="Una", owner=TROUPE)
    marked = ("Hunger for Ignem vis: Bob", "due")
    path = new_saga(tmp_path, bob, shared, info=INFO)

    def sent(viewer: Viewer, month: int | None = None) -> MonthGridView:
        """As a seat's host makes the page, which the desktop is given too."""
        with SagaReader.open(path) as saga:
            asked = PageAsk(month=month)
            page = SeatPages(viewer).answer(Look(saga, viewer, catalog), asked)
        assert isinstance(page, Page) and isinstance(page.view, SagaView)
        assert page.view.calendarium == grid(path, catalog, viewer, month)
        return page.view.calendarium

    august = JUNE + 2
    assert marked in names(sent(SG, august), 31)
    assert ("Hunger for Ignem vis: Una", "due") in names(sent(SG, august), 31)
    ben = sent(Viewer("ben", "player"), august)
    assert names(ben, 31) == [marked]
    assert not ben.until and not any(day.on_the_way for day in ben.days)
    # Their own Recovery roll is still the storyguide's to know of.
    assert not any(day.events for day in sent(Viewer("ben", "player")).days[:20])
    for other in (ANA, TABLE, Viewer("other", "storyguide")):
        assert "Hunger" not in repr(sent(other, august))

    fed = VisHunger(form="ignem", last_season_covered=SeasonYear("Summer", 1220))
    (tmp_path / "fed").mkdir()
    path = new_saga(tmp_path / "fed", replace(bob, vis_hungers=(fed,)), info=INFO)
    for viewer in (SG, Viewer("ben", "player")):
        assert names(sent(viewer, august), 31) == []


def test_an_entry_is_edited_from_the_days_it_has(
    tmp_path: Path, catalog: Catalog
) -> None:
    once = replace(COUNCIL, recurrence=replace(COUNCIL.recurrence, day=5))
    brief = Recurrence(
        recurs="yearly", month=6, day=10, first_year=1221, last_year=1221
    )
    ended = replace(MARKET, recurrence=brief)
    late = replace(INFO, date=SagaDate(year=1226, month=12, day=28))
    path = new_saga(tmp_path, once, ended, info=late)
    edit = form(path, catalog, EditEntryForm(entry_id=once.id))
    assert edit is not None
    assert asked(edit)["date"] == "5 June 1220"
    edit = form(path, catalog, EditEntryForm(entry_id=ended.id))
    assert edit is not None
    # No Monday on or after 28 December falls in 1221.
    shown = edit.asked({"recurs": "weekday_from"})
    years = [q.now for q in shown.questions if q.key in ("first_year", "last_year")]
    assert years == ["1221", "1221"]
    assert shown.problem == "It never falls in the years it has."


def test_each_way_of_recurring_starts_from_the_day_clicked(
    path: Path, catalog: Catalog
) -> None:
    """18 June 1220 is the third Thursday of June, 81 days after Easter."""
    day = SagaDate(year=1220, month=6, day=18)
    add = form(path, catalog, AddEntryForm(day=day))
    assert add is not None
    assert add.asked().problem.startswith("Name:")
    years: dict[str, Answer] = {"first_year": "", "last_year": ""}
    ways: dict[str, dict[str, Answer]] = {
        "once": {"date": "18 June 1220"},
        "yearly": {"month": "6", "day": 18, **years},
        "easter": {"easter_offset": 81, **years},
        "yearly_weekday": {"month": "6", "which": "3", "weekday": "thursday", **years},
        "monthly_weekday": {"which": "3", "weekday": "thursday", **years},
        "weekday_from": {"month": "6", "day": 18, "weekday": "thursday", **years},
    }
    for recurs, fills in ways.items():
        answers = asked(add, name="Council", recurs=recurs)
        assert answers == {
            "name": "Council",
            "recurs": recurs,
            "day_kind": "neither",
            **fills,
        }
        made = add.command(answers)
        assert isinstance(made, AddCalendarEntry)
        assert next_after(made.recurrence, NOW) == day, recurs
    late = form(path, catalog, AddEntryForm(day=replace(day, day=30)))
    assert late is not None
    assert asked(late, recurs="monthly_weekday")["which"] == "last"


@pytest.mark.parametrize(
    ("given", "problem"),
    [
        ({"date": "31 June 1220"}, "Date: Type a day"),
        ({"recurs": "yearly", "month": "2", "day": 30}, "Day: February has days from"),
        ({"recurs": "easter", "easter_offset": 300}, "Days from Easter: from -80"),
        ({"recurs": "yearly", "first_year": "soon"}, "First year: a year from 1"),
        (
            {"recurs": "yearly", "first_year": "1230", "last_year": "1220"},
            "Last year: it is before the first.",
        ),
        ({"name": "x" * 121}, "Name: no more than 120"),
    ],
)
def test_an_entry_that_cant_be_is_said_before_it_is_sent(
    path: Path, catalog: Catalog, given: dict[str, Answer], problem: str
) -> None:
    add = form(path, catalog, AddEntryForm())
    assert add is not None
    assert add.asked({"name": "Fair", **given}).problem.startswith(problem)


def test_an_entrys_forms_are_its_storyguides_alone(
    path: Path, catalog: Catalog
) -> None:
    edit = form(path, catalog, EditEntryForm(entry_id="market"))
    assert edit is not None
    assert asked(edit) == {
        "name": "Market at the ford",
        "recurs": "monthly_weekday",
        "which": "3",
        "weekday": "thursday",
        "first_year": "1220",
        "last_year": "1240",
        "day_kind": "neither",
    }
    acts = [act.label for act in on(grid(path, catalog), 13).events[0].acts]
    assert acts == ["Hide", "Edit", "Delete"]
    forms = (EditEntryForm, DeleteEntryForm, RevealEntryForm, HideEntryForm)
    for made in forms:
        assert form(path, catalog, made(entry_id="bell"), ANA) is None
    assert form(path, catalog, AddEntryForm(), ANA) is None


def test_reveal_offers_each_covenant_unticked(tmp_path: Path, catalog: Catalog) -> None:
    other = Covenant(id="far", name="Val-Negra", storyguide_id="other", known=True)
    home = Covenant(id="cov", name="Durenmar")
    path = new_saga(tmp_path, COUNCIL, home, other, info=INFO)
    reveal = form(path, catalog, RevealEntryForm(entry_id="council"))
    assert reveal is not None
    shown = reveal.asked()
    assert [(q.label, q.now) for q in shown.questions] == [("Durenmar", False)]
    assert shown.says.startswith("The players will see Council at Fengheld")
    (box,) = shown.questions
    for ticked, told in ((False, ()), (True, ("cov",))):
        made = reveal.command({box.key: ticked})
        assert isinstance(made, RevealCalendarEntry)
        assert made.covenant_ids == told
    alone = new_saga(tmp_path, COUNCIL, info=replace(INFO, name="Alone"))
    bare = form(alone, catalog, RevealEntryForm(entry_id="council"))
    assert bare is not None
    assert (
        bare.asked().says == "The players will see Council at Fengheld on the calendar."
    )
    many = [Covenant(id=f"cov-{at}", name=f"Covenant {at}") for at in range(201)]
    path = new_saga(tmp_path, COUNCIL, *many, info=replace(INFO, name="Many"))
    full = form(path, catalog, RevealEntryForm(entry_id="council"))
    assert full is not None
    every = dict.fromkeys((each.key for each in full.asked().questions), True)
    assert full.asked(every).problem == "Tick no more than 200 covenants."
    assert not full.asked({**every, "told:cov-0": False}).problem


@pytest.mark.parametrize(
    ("words", "day"),
    [
        ("18 June 1220", (1220, 6, 18)),
        (" 18 jun 1220 ", (1220, 6, 18)),
        ("June 18, 1220", (1220, 6, 18)),
        ("29 February 1220", (1220, 2, 29)),
        ("29 February 1221", None),
        ("18 Ju 1220", None),
        ("18 F.. 1220", None),
        ("18 June", None),
        ("18 June 99999", None),
        ("", None),
    ],
)
def test_a_typed_day_is_read_or_refused(
    words: str, day: tuple[int, int, int] | None
) -> None:
    found = typed_date(words)
    assert (found and (found.year, found.month, found.day)) == day


def test_a_night_passes_the_day_before_it_and_one_name_keeps_both_kinds(
    tmp_path: Path, catalog: Catalog
) -> None:
    ends = replace(COUNCIL, recurrence=Recurrence(recurs="yearly", month=8, day=31))
    twice = made_up_pack(
        tmp_path / "events",
        {**NATIVITY, "id": "unholy", "day_kind": "evil_day"},
        base=catalog,
    )
    path = new_saga(tmp_path, ends, info=INFO)
    last = form(path, twice, grid(path, twice).until[-1].act.form)
    assert last is not None
    way = last.asked().says.partition("On the way:\n")[2]
    assert way == "24 June, Nativity of Saint John\n31 August, Council at Fengheld"
    (feast,) = on(grid(path, twice), 24).events
    assert (feast.mark, feast.also) == ("holy_day", "evil_day")
    assert feast.kind == "Holy day, evil day"


def test_a_press_on_an_old_page_moves_nothing(path: Path, catalog: Catalog) -> None:
    """Another storyguide moved the date after the page was drawn."""
    with writer_on(path) as writer, SagaReader.open(path) as saga:

        def panel() -> DatePanel:
            return saga_view(saga, SG, catalog).panel

        def press(act: Act | None) -> Result | None:
            assert act is not None
            request = act.form.request(saga, DESKTOP, catalog)
            return request and writer.submit(
                cast("Request", request.command({}))
            ).result(10)

        summer = panel()
        assert isinstance(press(summer.advance_season), Applied)
        autumn = panel()
        assert press(summer.advance_season) is None
        assert saga.info().date == SagaDate(year=1220, month=9, day=1)
        assert autumn.undo is not None
        opened = autumn.undo.form.request(saga, DESKTOP, catalog)
        assert opened is not None
        assert isinstance(press(autumn.turn), Applied)
        assert press(autumn.undo) is None
        undone = cast("UndoAdvance", opened.command({}))
        assert_refused_unchanged(writer, saga.path, undone, reason="stale")
        assert saga.info().date.night


def test_a_delete_says_whether_undo_advance_would_bring_it_back(
    path: Path, catalog: Catalog
) -> None:
    def ends(asks: ActForm) -> str:
        request = form(path, catalog, asks)
        assert request is not None
        return request.asked().says.splitlines()[-1]

    for_good = "This cannot be undone."
    brought_back = (
        "Only Undo Advance brings them back, and it undoes everything else done "
        "since the date was last moved (see Help)."
    )
    gunnar = DeleteCharacterForm(character_id=GUNNAR.id)
    council = DeleteEntryForm(entry_id=COUNCIL.id)
    assert ends(gunnar) == ends(council) == for_good
    with writer_on(path) as writer, SagaReader.open(path) as saga:
        turn = saga_view(saga, DESKTOP, catalog).panel.turn
        assert turn is not None
        tonight = turn.form.request(saga, DESKTOP, catalog)
        assert tonight is not None
        move = cast("Request", tonight.command({}))
        assert isinstance(writer.submit(move).result(10), Applied)
        made = writer.submit(AddPlace(actor=Desk(), name="The ford")).result(10)
        assert isinstance(made, Applied)
    assert ends(gunnar) == ends(council) == brought_back
    assert made.created_id is not None
    assert ends(DeletePlaceForm(place_id=made.created_id)) == for_good
