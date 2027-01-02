"""The Planning chapter on a character's sheet, and every control of it clicked:
Plan Season, Edit, Drop, Same as Last Season and Default Plan (DE p. 376)."""

from __future__ import annotations

import re
from dataclasses import replace
from html import unescape
from pathlib import Path

import pytest
from conftest import MAY_CAST, KeepAsIs
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    button_of,
    buttons_of,
    click_row,
    listed_in,
    menu_of,
    open_chapter,
    pick,
    pick_in_menu,
    picks_in_a_list,
    press,
    press_on,
    row_menu,
    rows,
    saga,
    sagas_fixture,  # noqa: F401
    typed,
    wait_until,
    window_fixture,  # noqa: F401
    words,
)
from joined_kit import joined
from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QListWidget,
    QMenu,
    QTableView,
    QWidget,
)
from season_kit import STUDY, THEORY, plans
from seat_kit import (
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    saga_path_fixture,  # noqa: F401
    writer_fixture,  # noqa: F401
)

from armarius.calendarium import SeasonYear
from armarius.commands import (
    Applied,
    Desk,
    PlanSeason,
    RecordsRead,
    SeasonRuling,
    SingleWriter,
)
from armarius.gui.form_answers import Foot
from armarius.gui.form_window import FormWindow
from armarius.gui.medallions import Medallion
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.records import (
    SEASONS,
    AbilityXp,
    Activity,
    Aura,
    Book,
    Character,
    Place,
    PlanGain,
    PlanSubject,
    Season,
    SeasonPlan,
    VisLot,
    VisPawns,
)
from armarius.remote.host import RemoteHost
from armarius.remote.identity import HostIdentity
from armarius.store import SagaReader

MARCUS = Character(
    id="marcus",
    name="Marcus",
    type="magus",
    play_state="In Play",
    known=True,
    virtues_and_flaws=MAY_CAST,
    abilities=(
        AbilityXp(id="ab_awareness", xp=5),
        AbilityXp(id="ab_magic_theory", xp=32),
    ),
)
HUGO = replace(MARCUS, id="hugo", name="Hugo", type="grog", virtues_and_flaws=())


def _done(year: int, season: Season, who: str = "marcus") -> SeasonPlan:
    return SeasonPlan(
        id=f"{season}-{year}",
        character_id=who,
        year=year,
        season=season,
        activity=STUDY,
        applied=True,
        gains=(PlanGain(subject=THEORY, xp=2),),
    )


def _opened(
    window: MainWindow, sagas: Path, *done: SeasonPlan, who: Character = MARCUS
) -> Path:
    path = saga(sagas, records=(who, *done))
    window.open_saga(path)
    window.open_character(who.id)
    open_chapter(window, "Planning")
    return path


def _codex(window: MainWindow) -> Codex:
    codex = window.page().findChild(Codex)
    assert codex is not None
    return codex


def _shown(window: MainWindow) -> QWidget:
    shown = _codex(window).pages.currentWidget()
    assert shown is not None
    return shown


def _inspected(window: MainWindow) -> str:
    said = "\n".join(words(_codex(window).inspector))
    return unescape(re.sub(r"<[^>]+>", "", said))


def _save(box: QDialog) -> None:
    assert isinstance(box, FormWindow)
    press(box, "Save")


def _drop(box: QDialog) -> None:
    assert isinstance(box, FormWindow)
    press(box, "Drop")


def _leave(box: QDialog) -> None:
    assert isinstance(box, FormWindow)
    press(box, "Cancel")


def _planned(path: Path, who: str = "marcus") -> list[tuple[str, int]]:
    return [(each.season, each.year) for each in plans(path, who) if not each.applied]


@pytest.mark.shows("tab/character/Planning")
@pytest.mark.shows("tab/character/Planning | Planning > This Season")
@pytest.mark.shows("tab/character/Planning | This Season: season emblem")
@pytest.mark.shows("dialog/plan-season")
@pytest.mark.shows("dialog/plan-season-activity")
def test_this_season_is_planned_changed_and_dropped(window: MainWindow, sagas: Path):
    path = _opened(window, sagas)
    assert not _shown(window).findChildren(Medallion)
    # Two clicks plan a season: the button, and Save.
    titles = answers(window, _save)
    press_on(_shown(window), "Plan", "this_season")
    assert titles == ["Plan Season: Marcus"]
    assert _planned(path) == [("Spring", 1220)]
    assert "Magic Theory +2 xp" in words(_shown(window))
    assert _shown(window).findChildren(Medallion)

    def change(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        picks_in_a_list(window, box, "Activity", "Exposure")
        picks_in_a_list(window, box, "…and in", "Awareness")
        said = words(box)
        assert {"This Season Would Give", "Storyguide's Ruling"} <= set(said)
        assert said.count("+1 xp") == 2
        assert "None: four seasons free" in said
        press(box, "Save")

    answers(window, change)
    press_on(_shown(window), "Edit", "this_season")
    (made,) = plans(path)
    assert len(made.activity.subjects) == 2

    answers(window, _leave, _drop)
    press_on(_shown(window), "Drop", "this_season")
    assert _planned(path)
    press_on(_shown(window), "Drop", "this_season")
    assert not _planned(path)
    assert "Drop" not in buttons_of(_shown(window), "this_season")


def test_a_book_is_picked_to_read_and_marked_among_those_they_have(
    window: MainWindow, sagas: Path
):
    lettered = (
        *MARCUS.abilities,
        AbilityXp(id="ab_dead_language", detail="Latin", xp=50),
        AbilityXp(id="ab_artes_liberales", xp=5),
    )
    who = replace(MARCUS, abilities=lettered)
    book = Book(
        id="owls",
        title="On Owls",
        kind="tractatus",
        subject=THEORY,
        quality=9,
        level=None,
        language="Latin",
        character_id=who.id,
    )
    other = replace(book, id="bats", title="On Bats", kind="summa", level=4)
    path = saga(sagas, records=(who, book, other))
    window.open_saga(path)
    window.open_character(who.id)
    open_chapter(window, "Planning")

    def read(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        picks_in_a_list(window, box, "Activity", "Reading")
        pick(box, "Book", "owls")
        tables = {each.accessibleName(): each for each in box.findChildren(QTableView)}
        (row,) = tables["Books They Can Read"].selectionModel().selectedRows()
        assert row.data() == "On Owls"
        assert "+9 xp" in words(box)
        press(box, "Save")

    answers(window, read)
    press_on(_shown(window), "Plan", "this_season")
    (made,) = plans(path)
    assert (made.activity.name, made.book_id) == ("reading", "owls")
    assert "On Owls" in words(_shown(window))


def test_an_adventure_is_given_its_worth_and_shared_out(
    window: MainWindow, sagas: Path
):
    path = _opened(window, sagas)

    def share(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        picks_in_a_list(window, box, "Activity", "Adventure")
        typed(box, "Source Quality", "8")
        picks_in_a_list(window, box, "Add a subject", "Awareness")
        assert "+5 xp" in words(box)
        press(box, "Save")

    def split(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Awareness", "4")
        picks_in_a_list(window, box, "Add a subject", "Magic Theory")
        assert words(box).count("+4 xp") == 2
        press(box, "Save")

    answers(window, share, split)
    press_on(_shown(window), "Plan", "this_season")
    press_on(_shown(window), "Edit", "this_season")
    (made,) = plans(path)
    assert (made.activity.name, made.source_quality) == ("adventure", 8)
    assert made.activity.shares == (4, 4)
    assert "Awareness +4 xp" in " ".join(words(_shown(window)))


def test_practice_is_added_to_and_its_points_shared_out(
    window: MainWindow, sagas: Path
):
    path = _opened(window, sagas)

    def practice(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        picks_in_a_list(window, box, "Activity", "Practice")
        picks_in_a_list(window, box, "Add a subject", "Awareness")
        assert "+4 xp" in words(box)
        press(box, "Save")

    def split(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Awareness", "3")
        picks_in_a_list(window, box, "Add a subject", "Magic Theory")
        assert "+3 xp" in words(box) and "+1 xp" in words(box)
        press(box, "Save")

    answers(window, practice, split)
    press_on(_shown(window), "Plan", "this_season")
    press_on(_shown(window), "Edit", "this_season")
    (made,) = plans(path)
    assert (made.activity.name, made.source_quality) == ("practice", None)
    assert made.activity.shares == (3, 1)


def test_other_work_and_worship_ask_for_what_they_need(window: MainWindow, sagas: Path):
    chapel = Place(
        id="chapel",
        name="The Chapel",
        known=True,
        auras=(Aura(realm="divine", rating=3),),
    )
    path = saga(sagas, records=(MARCUS, chapel))
    window.open_saga(path)
    window.open_character("marcus")
    open_chapter(window, "Planning")

    def work(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        picks_in_a_list(window, box, "Activity", "Other work")
        typed(box, "What they do", "mending the roof")
        picks_in_a_list(window, box, "Experience in", "Awareness")
        assert "+2 xp" in words(box)
        press(box, "Save")

    def worship(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        picks_in_a_list(window, box, "Activity", "Worship")
        picks_in_a_list(window, box, "Add a subject", "Music")
        assert "+3 xp" in words(box)
        press(box, "Save")

    answers(window, work, worship)
    press_on(_shown(window), "Plan", "this_season")
    (made,) = plans(path)
    assert (made.activity.name, made.activity.what) == ("other", "mending the roof")
    press_on(_shown(window), "Edit", "this_season")
    (made,) = plans(path)
    assert (made.activity.name, made.place_id) == ("worship", "chapel")


@pytest.mark.shows("tab/character/Planning | Planning > Seasons Ahead")
def test_a_season_ahead_is_planned_from_its_row(window: MainWindow, sagas: Path):
    path = _opened(window, sagas, _done(1219, "Winter"))
    for label in ("Edit", "Drop"):
        assert not button_of(_shown(window), label, "seasons_ahead").isEnabled()

    def several(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        pick(box, "For", "several")
        press(box, "Save")

    answers(window, several)
    pick_in_menu(_shown(window), "Autumn 1220", "Plan")
    run = _planned(path)
    assert run[0] == ("Autumn", 1220) and run[1:]

    # Edit asks which of the run first, and leaving it there changes nothing.
    titles = answers(window, _leave)
    click_row(_shown(window), "Autumn 1220")
    press_on(_shown(window), "Edit", "seasons_ahead")
    assert titles == ["Edit Autumn 1220"]
    assert _planned(path) == run

    # The list's Same as Last Season is left out, as the row has its own.
    listed = ["Edit", "Drop", "Same as Last Season", "---", "Plan"]
    assert menu_of(_shown(window), "Autumn 1220") == listed
    menu = row_menu(_shown(window), "Autumn 1220")
    assert menu is not None
    owner = menu.parentWidget()
    menu.close()
    assert owner is not None
    owner.setFocus()
    QTest.keyClick(owner, Qt.Key.Key_Menu)
    opened = QApplication.activePopupWidget()
    assert isinstance(opened, QMenu)
    assert [each.text() for each in opened.actions()][:2] == ["Edit", "Drop"]
    opened.close()

    def rest(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        pick(box, "Drop", "rest")
        press(box, "Drop")

    answers(window, rest)
    QTest.keyClick(owner, Qt.Key.Key_Delete)
    QApplication.processEvents()
    assert not _planned(path)


@pytest.mark.shows("tab/character/Planning | Planning > Calendar")
@pytest.mark.shows(
    "tab/character/Planning | Inspector: season history and season records"
)
def test_a_season_chosen_in_the_calendar_is_explained(window: MainWindow, sagas: Path):
    _opened(window, sagas, _done(1218, "Summer"), _done(1219, "Winter"))
    (table,) = [
        each
        for each in _shown(window).findChildren(QTableView)
        if each.property("calendar")
    ]
    model, down = table.model(), Qt.Orientation.Vertical
    years = [model.headerData(row, down) for row in range(model.rowCount())]
    assert years == ["1220", "1219", "1218"]
    done = model.index(2, SEASONS.index("Summer"))
    said = done.data(Qt.ItemDataRole.AccessibleTextRole)
    assert said == "Summer 1218: Exposure · +2 xp. Done"
    empty = model.index(0, SEASONS.index("Spring"))
    assert not empty.flags() & Qt.ItemFlag.ItemIsSelectable
    table.selectionModel().setCurrentIndex(
        done, QItemSelectionModel.SelectionFlag.ClearAndSelect
    )
    found = _inspected(window)
    for each in ("Summer 1218", "Gave: Magic Theory +2 xp", "DE p. 376: Exposure."):
        assert each in found, each
    # The key names each kind, so that none is told by its colour alone.
    assert {"Laboratory", "Teaching & Writing", "Planned"} <= set(words(_shown(window)))


def test_the_same_again_and_a_default_are_saved_from_their_forms(
    window: MainWindow, sagas: Path
):
    path = _opened(window, sagas, _done(1219, "Winter", "hugo"), who=HUGO)
    answers(window, _leave, _save)
    press_on(_shown(window), "Same as Last Season", "this_season")
    assert not _planned(path, "hugo")
    press_on(_shown(window), "Same as Last Season", "this_season")
    assert _planned(path, "hugo") == [("Spring", 1220)]

    def exposed(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        listed = box.findChild(QListWidget)
        assert listed is not None
        # What the rules suggest is under no kind's heading, and is shown too.
        assert listed.item(0) is listed_in(box)["As the rules suggest"]
        assert "This Season Would Give" in words(box)
        foot = box.findChild(Foot)
        assert foot is not None and foot.verticalScrollBar().maximum() == 0
        listed.setCurrentItem(listed_in(box)["Exposure"])
        press(box, "Save")

    titles = answers(window, exposed, _save)
    press_on(_shown(window), "Default Plan", "this_season")
    assert titles == ["Default Plan: Hugo", "Exposure"]
    with SagaReader.open(path) as read:
        kept = read.get(Character, "hugo").record.default_plan
    assert kept is not None and kept.name == "exposure"


def test_a_player_plans_their_own_with_no_ruling(
    window: MainWindow,
    saga_path: Path,
    writer: SingleWriter,
    host: RemoteHost,
    identity: HostIdentity,
):
    for who in (MARCUS, replace(MARCUS, id="own", name="Una", owner="ana")):
        assert isinstance(writer.submit(KeepAsIs(record=who)).result(5), Applied)
    with SagaReader.open(saga_path) as read:
        version = read.get(Character, "own").version
    away = PlanSeason(
        actor=Desk(),
        read=RecordsRead({"own": version}),
        character_id="own",
        season=SeasonYear("Summer", 1220),
        activity=STUDY,
        ruling=SeasonRuling(days_away=5),
    )
    assert isinstance(writer.submit(away).result(5), Applied)
    joined(window, host, identity)
    window.open_character("marcus")
    assert wait_until(lambda: "Marcus" in " ".join(words(window.page())))
    open_chapter(window, "Planning")
    assert not buttons_of(_shown(window), "this_season")

    window.open_character("own")
    assert wait_until(lambda: "Una" in " ".join(words(window.page())))
    open_chapter(window, "Planning")
    offered = buttons_of(_shown(window), "this_season")
    assert set(offered) == {"Plan", "Same as Last Season"}

    # Their storyguide has said they are away for some of it, so Drop says why
    # it is closed to them, and no way to it opens anything.
    assert "Only their storyguide can drop this plan" not in _inspected(window)
    click_row(_shown(window), "Summer 1220")
    assert "Only their storyguide can drop this plan" in _inspected(window)
    assert not button_of(_shown(window), "Drop", "seasons_ahead").isEnabled()
    menu = row_menu(_shown(window), "Summer 1220")
    assert menu is not None
    owner = menu.parentWidget()
    assert owner is not None
    closed = [each.text() for each in menu.actions() if not each.isEnabled()]
    assert "Drop" in closed and "Edit" not in closed
    menu.close()
    titles = answers(window)
    QTest.keyClick(owner, Qt.Key.Key_Delete)
    assert not titles

    def plan(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert wait_until(lambda: "+2 xp" in words(box))
        assert "Days away" not in rows(box)
        assert "Storyguide's Ruling" not in words(box)
        assert wait_until(box.confirm.isEnabled)
        press(box, "Save")

    both = [("Spring", 1220), ("Summer", 1220)]
    answers(window, plan)
    press_on(_shown(window), "Plan", "this_season")
    assert wait_until(lambda: _planned(saga_path, "own") == both)


def test_four_hundred_past_seasons_cost_no_more_reads_or_widgets(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    asked: list[str] = []

    def count(name: str) -> None:
        reads = getattr(SagaReader, name)

        def counted(*given: object, **said: object) -> object:
            asked.append(name)
            return reads(*given, **said)

        monkeypatch.setattr(SagaReader, name, counted)

    for name in ("get", "find", "season_plans"):
        count(name)
    found: list[tuple[int, int]] = []
    for name, years in (("few", 1), ("many", 100)):
        folder = sagas / name
        folder.mkdir()
        past = [_done(1219 - ago, each) for ago in range(years) for each in SEASONS]
        _opened(window, folder, *past)
        asked.clear()
        window.redraw()
        found.append((len(asked), len(_shown(window).findChildren(QWidget))))
    few, many = found
    assert few == many and few[0]


@pytest.mark.shows("dialog/plan-season")
def test_the_pawns_of_each_lot_are_chosen_to_study(window: MainWindow, sagas: Path):
    lots = (
        VisLot(id="acorns", art="ignem", pawns=3, words="three golden acorns"),
        VisLot(id="coal", art="ignem", pawns=2, words="a lump of coal"),
    )
    path = _opened(window, sagas, who=replace(MARCUS, raw_vis=lots))

    def choose(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        picks_in_a_list(window, box, "Activity", "Vis study")
        typed(box, "Three golden acorns (holds 3)", "0")
        typed(box, "A lump of coal (holds 2)", "1")
        assert "about +6 xp" in words(box)
        press(box, "Save")

    answers(window, choose)
    press_on(_shown(window), "Plan", "this_season")
    (made,) = plans(path)
    assert made.activity == Activity(
        name="vis_study",
        subjects=(PlanSubject(art="ignem"),),
        vis=(VisPawns(lot_id="coal", pawns=1),),
    )
    assert "Ignem about +6 xp" in " ".join(words(_shown(window)))
