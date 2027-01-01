"""The Seasons page, pressed offscreen: its years and bookcases, what its rows
and lines open, and the way there and back after Advance Season."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from conftest import INFO, new_saga
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    click_rail,
    click_row,
    menu_of,
    open_chapter,
    pick_in_menu,
    sagas_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    tables,
    wait_until,
    window_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    words,
)
from joined_kit import joined
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget
from season_kit import LOST, STUDY, advance
from seat_kit import (
    host_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    identity_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    writer_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
)
from test_gui_season_turn import dials, end_season
from test_seasons_page import GUNTER, HURT, JOCOSA, MARCUS, by_default, gain, played

from armarius.commands import (
    Applied,
    Delete,
    Desk,
    RecordsRead,
    SingleWriter,
    UndoAdvance,
)
from armarius.gui import motion
from armarius.gui.bookcase import Bookcase, Volume
from armarius.gui.cards import ClickableCard
from armarius.gui.note import NoteStrip
from armarius.gui.seasons_page import SeasonsPage
from armarius.gui.widgets import Codex, chapter_of, codex_of
from armarius.gui.window import MainWindow
from armarius.port.seasons_page import SeasonsView
from armarius.records import Character, Record, SeasonPlan
from armarius.remote.host import RemoteHost
from armarius.remote.identity import HostIdentity
from armarius.store import SagaReader

UNREAD = "This year can't be read now."
OTHERS = "1 other followed their default plan"
#: Eleven finished years and the last, so that ten of them are in a bookcase.
YEARS = (*range(1208, 1220),)
PLANNED = SeasonPlan(
    id="next", character_id="marcus", year=1220, season="Spring", activity=STUDY
)


@pytest.fixture(name="saga_path")
def saga_path_fixture(tmp_path: Path) -> Path:
    """The saga a host has open."""
    return new_saga(tmp_path, MARCUS, played(MARCUS, 1218), played(MARCUS), PLANNED)


def opened(window: MainWindow, sagas: Path, *records: Record) -> Path:
    path = new_saga(sagas, *records)
    window.open_saga(path)
    open_chapter(window, "Seasons")
    return path


def page(window: MainWindow) -> SeasonsPage:
    found = window.page()
    assert isinstance(found, SeasonsPage)
    return found


def codex(window: MainWindow) -> Codex:
    found = codex_of(page(window))
    assert found is not None
    return found


def card(window: MainWindow) -> ClickableCard:
    cards = window.page().findChildren(ClickableCard)
    (found,) = [each for each in cards if "Seasons Played" in each.accessibleName()]
    return found


def to_page(window: MainWindow) -> None:
    QTest.mouseClick(card(window), Qt.MouseButton.LeftButton)
    QApplication.processEvents()


def fold_line(window: MainWindow) -> QPushButton:
    (found,) = page(window).findChildren(QPushButton, "fold-line")
    return found


def case(window: MainWindow) -> dict[str, Volume]:
    found = page(window).findChild(Bookcase)
    assert found is not None
    return found.volumes


def open_years(window: MainWindow) -> list[str]:
    return [key for key, each in case(window).items() if each.is_open]


@pytest.mark.shows("page/seasons")
@pytest.mark.shows("page/seasons | Header with the season medallion")
@pytest.mark.shows("tab/saga/Seasons | Seasons Recorded > Seasons Recorded")
@pytest.mark.shows("tab/saga/Seasons | The Seasons Played card")
def test_the_card_opens_the_last_year_and_each_chapter_its_own(
    window: MainWindow, sagas: Path
):
    given = [played(MARCUS, year, gains=gain(year - 1200)) for year in YEARS]
    opened(window, sagas, MARCUS, *given)
    card(window).setFocus()
    QTest.keyClick(card(window), Qt.Key.Key_Return)
    QApplication.processEvents()
    assert window.crumb_names() == ["Sagas", INFO.name, "Seasons"]
    assert codex(window).chapters() == ["1219", "1218", "1208\u20131217"]
    said = words(page(window))
    assert f"{INFO.name}  ·  Spring 1220" in said and "Magic Theory +19 xp" in said

    # A year is read as it is turned to, and is still on show once drawn again.
    click_rail(codex(window), "1218")
    assert "Magic Theory +18 xp" in words(page(window))
    window.redraw_in_place()
    assert "Magic Theory +18 xp" in words(page(window))
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert window.crumb_names() == ["Sagas", INFO.name]
    # Opened again, it is at the last year, whatever was on show before.
    to_page(window)
    assert chapter_of(page(window)) == "1219"


@pytest.mark.shows("tab/seasons/*")
def test_a_volume_opens_its_year_by_mouse_and_by_keyboard(
    window: MainWindow, sagas: Path
):
    given = [played(MARCUS, year, gains=gain(year - 1200)) for year in YEARS]
    opened(window, sagas, MARCUS, *given)
    to_page(window)
    click_rail(codex(window), "1208\u20131217")
    assert list(case(window)) == [str(year) for year in range(1208, 1218)]
    assert open_years(window) == []
    QTest.mouseClick(case(window)["1211"], Qt.MouseButton.LeftButton)
    assert open_years(window) == ["1211"]
    assert "Winter 1211" in words(page(window))

    for key, lands in (
        (Qt.Key.Key_Right, "1212"),
        (Qt.Key.Key_End, "1217"),
        (Qt.Key.Key_Right, "1217"),
        (Qt.Key.Key_Left, "1216"),
        (Qt.Key.Key_Home, "1208"),
    ):
        (held,) = [each for each in case(window).values() if each.hasFocus()]
        QTest.keyClick(held, key)
        assert case(window)[lands].hasFocus()
    assert open_years(window) == ["1211"]
    for key, year in ((Qt.Key.Key_Return, "1208"), (Qt.Key.Key_Space, "1216")):
        case(window)[year].setFocus()
        QTest.keyClick(case(window)[year], key)
        assert open_years(window) == [year]
        assert case(window)[year].accessibleName() == f"{year}, open"
        shown = [each.text() for each in page(window).findChildren(QLabel)]
        QApplication.processEvents()
        assert f"Winter {year}" in shown
    # A choice goes with the volume it was made in.
    (volume,) = [each for each in tables(page(window)) if each.isVisible()]
    click_row(volume.parentWidget(), "Marcus")
    assert "Winter 1216" in words(codex(window).inspector)
    QTest.mouseClick(case(window)["1211"], Qt.MouseButton.LeftButton)
    assert "Winter 1216" not in words(codex(window).inspector)
    QTest.mouseClick(case(window)["1216"], Qt.MouseButton.LeftButton)
    # What is open stays open when the page is drawn again.
    window.redraw_in_place()
    assert open_years(window) == ["1216"]
    assert "Magic Theory +16 xp" in words(page(window))
    # A choice made before that is made again once, not each time.
    (volume,) = [each for each in tables(page(window)) if each.isVisible()]
    click_row(volume.parentWidget(), "Marcus")
    window.redraw_in_place()
    assert "Winter 1216" in words(codex(window).inspector)
    for year in ("1211", "1216"):
        QTest.mouseClick(case(window)[year], Qt.MouseButton.LeftButton)
        assert "Winter 1216" not in words(codex(window).inspector)


def test_only_the_year_on_show_is_read_and_one_unread_is_asked_for_again(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    given = [played(MARCUS, year, gains=gain(year - 1200)) for year in YEARS]
    opened(window, sagas, MARCUS, *given)
    visit, asked = window.changes.seasons, list[int]()
    turned, is_lost = visit.turned_to, [False]

    def turn(year: int) -> SeasonsView | None:
        asked.append(year)
        return None if is_lost[0] else turned(year)

    monkeypatch.setattr(visit, "turned_to", turn)
    to_page(window)
    is_lost[0] = True
    click_rail(codex(window), "1218")
    assert UNREAD in words(page(window))
    is_lost[0] = False
    click_rail(codex(window), "1219")
    click_rail(codex(window), "1218")
    assert "Magic Theory +18 xp" in words(page(window))
    assert asked == [1218, 1218]

    # Drawn again or opened again, it reads the year it shows and no other.
    window.redraw_in_place()
    click_rail(codex(window), "1219")
    window.redraw_in_place()
    click_rail(codex(window), "1218")
    window.back()
    to_page(window)
    assert "Magic Theory +19 xp" in words(page(window))
    assert asked == [1218, 1218, 1219, 1218]


@pytest.mark.parametrize("by_key", [False, True])
def test_the_line_of_others_opens_to_their_names_and_stays_open(
    window: MainWindow, sagas: Path, by_key: bool
):
    opened(window, sagas, MARCUS, GUNTER, played(MARCUS), by_default(GUNTER))
    to_page(window)
    line = fold_line(window)
    assert line.text() == f"▸ {OTHERS}"
    assert "Gunter" not in words(page(window))
    line.setFocus()
    if by_key:
        QTest.keyClick(line, Qt.Key.Key_Space)
    else:
        QTest.mouseClick(line, Qt.MouseButton.LeftButton)
    assert line.text() == f"▾ {OTHERS}"
    assert line.accessibleName() == f"{OTHERS}, open"
    assert "Gunter" in words(page(window))
    window.redraw_in_place()
    assert "Gunter" in words(page(window))
    click_row(page(window), "Gunter")
    fold_line(window).click()
    assert [each.isHidden() for each in tables(page(window))] == [False, True]
    assert "Gunter" not in words(codex(window).inspector)


def test_a_row_is_read_in_the_inspector_and_its_menu_opens_the_character(
    window: MainWindow, sagas: Path
):
    given = played(MARCUS, gains=gain(2))
    opened(window, sagas, MARCUS, GUNTER, given, by_default(GUNTER))
    to_page(window)
    fold_line(window).click()
    click_row(page(window), "Marcus")
    inspector = codex(window).inspector
    assert {"Marcus", "Winter 1219"} <= set(words(inspector))
    # Choosing in one list lets go of what was chosen in the other.
    click_row(page(window), "Gunter")
    assert "Gunter" in words(inspector)
    first, _ = tables(page(window))
    assert not first.selectionModel().hasSelection()
    window.redraw_in_place()
    assert "Gunter" in words(codex(window).inspector)
    assert menu_of(page(window), "Marcus") == ["Open Character"]
    pick_in_menu(page(window), "Gunter", "Open Character")
    assert window.character_id == GUNTER.id


def test_a_choice_made_before_the_page_was_drawn_again_gives_way_to_a_newer_one(
    window: MainWindow, sagas: Path
):
    opened(window, sagas, MARCUS, played(MARCUS, 1218), played(MARCUS))
    to_page(window)
    click_row(page(window), "Marcus")
    click_rail(codex(window), "1218")
    window.redraw_in_place()
    click_row(page(window), "Marcus")
    click_rail(codex(window), "1219")
    assert "Winter 1218" in words(codex(window).inspector)


def test_a_rows_menu_opens_from_the_keyboard(window: MainWindow, sagas: Path):
    opened(window, sagas, MARCUS, played(MARCUS))
    to_page(window)
    (view,) = tables(page(window))
    view.setFocus()
    view.setCurrentIndex(view.model().index(0, 0))
    QTest.keyClick(view, Qt.Key.Key_F10, Qt.KeyboardModifier.ShiftModifier)
    menu = QApplication.activePopupWidget()
    assert menu is not None
    (action,) = menu.actions()
    menu.close()
    action.trigger()
    assert window.character_id == MARCUS.id


def test_to_settle_opens_the_roll_and_cancelling_it_changes_nothing(
    window: MainWindow, sagas: Path
):
    hurt = replace(JOCOSA, wounds=(HURT,))
    path = opened(window, sagas, hurt, played(JOCOSA))
    to_page(window)
    links = [
        each
        for each in page(window).findChildren(QLabel)
        if "Recovery roll waiting" in each.text()
    ]
    (link,) = links
    before = path.read_bytes()
    titles = answers(window, lambda box: box.reject(), lambda box: box.reject())
    link.linkActivated.emit("go")
    assert len(titles) == 1 and "Recovery" in titles[0]
    # The keyboard reaches the link too.
    link.setFocus()
    QTest.keyClick(link, Qt.Key.Key_Tab)
    QTest.keyClick(link, Qt.Key.Key_Return)
    assert len(titles) == 2
    assert path.read_bytes() == before
    assert isinstance(window.page(), SeasonsPage)


def test_a_saga_with_nothing_played_says_so_once(window: MainWindow, sagas: Path):
    opened(window, sagas, MARCUS)
    to_page(window)
    assert words(page(window)).count("No seasons have been played.") == 1


@pytest.mark.shows("tab/seasons/What changed")
def test_advance_season_opens_the_season_just_played_and_back_returns(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.delenv(motion.ENV_VAR)
    monkeypatch.setattr(motion, "windows_animates", lambda: True)
    monkeypatch.setattr(motion, "_player", None)
    path = new_saga(sagas, MARCUS, GUNTER, played(MARCUS), PLANNED)
    window.open_saga(path)
    window.open_character(GUNTER.id)
    end_season(window)
    assert codex(window).chapters()[0] == "1220"
    said = words(page(window))
    assert "Spring 1220" in said and "Magic Theory +2 xp" in said
    assert len(dials(window)) == 1
    QTest.keyClick(dials(window)[0], Qt.Key.Key_Escape)
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert window.character_id == GUNTER.id

    # Opened from its card, it has only the saga's page to go back to.
    QTest.keyClick(window, Qt.Key.Key_Escape)
    open_chapter(window, "Seasons")
    to_page(window)
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert window.crumb_names() == ["Sagas", INFO.name]


def test_back_from_the_page_of_someone_deleted_since_is_to_the_saga(
    window: MainWindow, sagas: Path
):
    path = new_saga(sagas, MARCUS, GUNTER, PLANNED)
    window.open_saga(path)
    window.open_character(GUNTER.id)
    end_season(window)
    assert isinstance(window.page(), SeasonsPage) and window.saga is not None
    held = window.saga.reader.get(Character, GUNTER.id)
    with SagaReader.open(path) as saga:
        read = RecordsRead(
            {GUNTER.id: held.version}
            | {
                each.record.id: each.version
                for each in saga.season_plans(character_id=GUNTER.id)
            }
        )
    gone = window.saga.writer.submit(
        Delete(actor=Desk(), read=read, character_id=GUNTER.id)
    ).result(10)
    assert isinstance(gone, Applied)
    QApplication.processEvents()
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert window.crumb_names() == ["Sagas", INFO.name]


def test_an_advance_that_ends_nobodys_season_leaves_the_page_on_show(
    window: MainWindow, sagas: Path
):
    """No page opens when the move is cancelled, or nobody did anything."""
    idle = replace(MARCUS, play_state="In Creation")
    unable = replace(PLANNED, activity=LOST)
    path = new_saga(sagas, MARCUS, unable)
    window.open_saga(path)
    answers(window, lambda box: box.reject())
    end_season(window)
    assert window.crumb_names() == ["Sagas", INFO.name]
    with SagaReader.open(path) as saga:
        assert saga.info().date == INFO.date
    window.close_saga()

    other = sagas / "other"
    other.mkdir()
    window.open_saga(new_saga(other, idle))
    end_season(window)
    assert window.crumb_names() == ["Sagas", INFO.name]


def test_undo_advance_unfolds_the_years_on_show(window: MainWindow, sagas: Path):
    given = [played(MARCUS, year) for year in range(1210, 1220)]
    opened(window, sagas, MARCUS, *given, PLANNED)
    end_season(window)
    assert codex(window).chapters() == ["1220", "1210\u20131219"]
    assert window.saga is not None
    undone = window.saga.writer.submit(UndoAdvance(actor=Desk())).result(10)
    assert isinstance(undone, Applied)
    QApplication.processEvents()
    assert codex(window).chapters() == [str(year) for year in range(1219, 1209, -1)]


def test_a_joined_seat_reads_the_page_and_stays_where_it_is_as_the_host_advances(
    window: MainWindow,
    host: RemoteHost,
    writer: SingleWriter,
    identity: HostIdentity,
    saga_path: Path,
):
    line = joined(window, host, identity)
    open_chapter(window, "Seasons")
    to_page(window)
    assert "Winter 1219" in words(page(window))
    window.back()
    trail, before = window.crumb_names(), window.page()
    assert isinstance(advance(writer, saga_path), Applied)

    def drawn_again() -> bool:
        return window.page() is not before

    assert wait_until(drawn_again)
    assert window.crumb_names() == trail
    open_chapter(window, "Seasons")
    to_page(window)
    assert codex(window).chapters() == ["1220", "1219", "1218"]
    # A year its host can't be asked for says so, and the page stays.
    line.cut()
    lost = window.findChild(NoteStrip)
    assert lost is not None and wait_until(lost.isVisible)
    here: QWidget = window.page()
    click_rail(codex(window), "1218")
    assert UNREAD in words(here)
