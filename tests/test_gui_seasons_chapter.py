"""The saga's Seasons chapter, who went and the plans a season still waits for,
pressed offscreen."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from conftest import MAY_CAST, new_saga
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    button_of,
    menu_of,
    open_chapter,
    pick,
    pick_in_menu,
    press,
    press_on,
    rows,
    sagas_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    tables,
    typed,
    wait_until,
    window_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    words,
)
from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QPushButton
from season_kit import LOST, SPRING, plans
from test_gui_season_turn import end_season

from armarius import settings
from armarius.commands import (
    Applied,
    Command,
    Create,
    DaysAway,
    Desk,
    Put,
    RecordsRead,
    Went,
)
from armarius.gui.act_rows import act_rows
from armarius.gui.form_window import FormWindow
from armarius.gui.window import MainWindow
from armarius.port import (
    Asked,
    Choice,
    Entry,
    FormRequest,
    Given,
    Question,
    SectionView,
)
from armarius.records import Activity, Character, CharacterType, SeasonPlan

MARCUS = Character(
    id="marcus", name="Marcus", type="magus", owner="ana", virtues_and_flaws=MAY_CAST
)
JOCOSA = Character(id="jocosa", name="Jocosa", type="companion", owner="ben")
PELAGIUS = Character(id="pelagius", name="Pelagius", type="grog")
LATER = SeasonPlan(
    id="plan-1", character_id="marcus", season="Spring", year=1220, activity=LOST
)


@pytest.fixture(name="path")
def path_fixture(window: MainWindow, sagas: Path) -> Path:
    path = new_saga(sagas, MARCUS, JOCOSA, PELAGIUS, LATER)
    window.open_saga(path)
    open_chapter(window, "Seasons")
    return path


def headings(window: MainWindow) -> list[str]:
    found = window.page().findChildren(QPushButton, "fold-heading")
    return [each.text() for each in found]


@pytest.mark.shows("tab/saga/Seasons")
@pytest.mark.shows("tab/seasons/Needs You")
@pytest.mark.shows("tab/seasons/Needs You | Needs You > Needs You")
@pytest.mark.shows("tab/seasons/Needs You | Open")
@pytest.mark.usefixtures("path")
def test_each_row_has_what_settles_it_and_its_menu_opens_the_character(
    window: MainWindow,
):
    assert headings(window) == ["▾ No plan (1)", "▾ A plan that can't happen (1)"]
    page = window.page()
    assert button_of(page, "Plan", "no_plan").accessibleName() == (
        "Plan Spring 1220 for Jocosa"
    )
    assert menu_of(page, "Marcus") == ["Edit", "---", "Open Character"]
    titles = answers(window, lambda box: box.reject())
    press_on(page, "Plan", "no_plan")
    assert titles == ["Plan Season: Jocosa"]
    pick_in_menu(page, "Jocosa", "Open Character")
    assert "Jocosa" in words(window.page())


def test_an_adventure_is_given_its_number_from_needs_you(
    window: MainWindow, sagas: Path
):
    """Its points are still to share then, which holds the season up too."""
    plan = replace(LATER, activity=Activity(name="adventure"))
    path = new_saga(sagas, MARCUS, plan)
    window.open_saga(path)
    open_chapter(window, "Seasons")
    assert headings(window) == ["▾ No Source Quality (1)"]

    def give(box: QDialog) -> None:
        typed(box, "Source Quality", "8")
        assert isinstance(box, FormWindow)
        press(box, "Save")

    answers(window, give)
    press_on(window.page(), "Edit", "no_quality")
    assert [each.source_quality for each in plans(path)] == [8]
    assert headings(window) == ["▾ A plan that can't happen (1)"]
    assert "✘ Adventure: 8 points to share." in words(window.page())


@pytest.mark.usefixtures("path")
def test_a_folded_group_stays_folded_here_and_says_so(window: MainWindow):
    page = window.page()
    page.findChildren(QPushButton, "fold-heading")[0].click()
    assert headings(window)[0] == "▸ No plan (1)"
    assert [each.isHidden() for each in tables(page)] == [True, False]
    assert settings.load_settings()["needs_you_no_plan_folded"] is True
    window.redraw()
    open_chapter(window, "Seasons")
    assert headings(window)[0] == "▸ No plan (1)"


def submitted(window: MainWindow, command: Command) -> None:
    assert window.saga is not None
    assert isinstance(window.saga.writer.submit(command).result(10), Applied)


def retyped(window: MainWindow, kind: CharacterType) -> None:
    assert window.saga is not None
    held = window.saga.reader.get(Character, "pelagius")
    turned = replace(held.record, type=kind)
    read = RecordsRead({"pelagius": held.version})
    submitted(window, Put(actor=Desk(), read=read, record=turned, words="Changed."))


def save(box: QDialog) -> None:
    assert isinstance(box, FormWindow)
    press(box, "Save")


@pytest.mark.shows("dialog/advance-season-confirm")
def test_advance_season_has_each_plan_still_missing_made_and_then_goes_on(
    window: MainWindow, sagas: Path
):
    """Each row opens that character's own form, over the list, which keeps to
    what others change."""
    path = new_saga(sagas, MARCUS, replace(PELAGIUS, owner="ben"))
    window.open_saga(path)

    def settle(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        said = words(box)
        assert "One plan is needed before Spring 1220 can end." in said
        assert "Still to Plan (1)" in said
        assert not box.confirm.isEnabled()
        # Somebody else's grog turns into a companion meanwhile, and back.
        for kind, count in (("companion", 2), ("grog", 1)):
            retyped(window, kind)
            listed = f"Still to Plan ({count})"
            assert wait_until(lambda listed=listed: listed in words(box))
        press_on(box, "Plan")
        said = words(box)
        assert "Every plan Spring 1220 needs is made." in said
        assert "Still to Plan (1)" not in said
        # So they may once nobody is left to plan for.
        for kind, left in (("companion", True), ("grog", False)):
            retyped(window, kind)
            assert wait_until(lambda left=left: box.confirm.isEnabled() != left)
            assert ("Still to Plan (1)" in words(box)) == left
        press(box, "Advance")

    titles = answers(window, settle, save)
    end_season(window)
    assert titles == ["Advance Season", "Plan Season: Marcus"]
    assert [each.applied for each in plans(path)] == [True]


def test_what_is_picked_once_nothing_is_to_settle_outlasts_another_look(
    window: MainWindow,
):
    waits = [SectionView(key="waits", title="Still to Plan", columns=(), entries=())]
    choices = tuple(Choice(value=each, label=each) for each in ("roll", "enter"))

    def asks(given: Given) -> Asked:
        if waits:
            return Asked(questions=(), intro="Wait.", to_settle=waits[0])
        now = given.get("dice", "roll")
        dice = Question(key="dice", label="Dice", kind="pick", now=now, choices=choices)
        return Asked(questions=(dice,))

    def request() -> FormRequest:
        return FormRequest(
            title="Advance Season",
            asks=asks,
            build=lambda _: pytest.fail("nothing was agreed to"),
        )

    box = FormWindow(
        request(),
        request,
        lambda _command: pytest.fail("nothing was agreed to"),
        window.palette_,
        window,
        window.ask,
    )
    waits.clear()
    box.look_again()
    pick(box, "Dice", "enter")
    box.look_again()
    assert box.given == {"dice": "enter"}


def test_days_away_ticks_who_went_by_a_click_or_the_space_bar(
    window: MainWindow, path: Path
):
    def went(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        press(box, "Save")
        assert box.isVisible() and box.says.text() == "Tick who went."
        typed(box, "Days away", "20")
        [table] = tables(box)

        def row_of(name: str) -> QModelIndex:
            model = table.model()
            [found] = [
                model.index(row, 1)
                for row in range(model.rowCount())
                if model.index(row, 1).data() == name
            ]
            return found

        def spoken(name: str) -> object:
            tick = row_of(name).siblingAtColumn(0)
            return tick.data(Qt.ItemDataRole.AccessibleTextRole)

        for name in ("Jocosa", "Marcus"):
            QTest.mouseClick(
                table.viewport(),
                Qt.MouseButton.LeftButton,
                pos=table.visualRect(row_of(name)).center(),
            )
        assert spoken("Marcus") == "Marcus, ticked"
        box.activateWindow()
        assert QTest.qWaitForWindowActive(box)  # or its keys do nothing
        table.setFocus()
        QApplication.processEvents()
        QTest.keyClick(table, Qt.Key.Key_Space)
        assert spoken("Marcus") == "Marcus, not ticked"
        assert "Who Went (1)" in rows(box)
        # Other days are entered for them meanwhile, and the list shows those.
        gone = (Went("jocosa", 0),)
        submitted(window, DaysAway(actor=Desk(), season=SPRING, days=7, who=gone))
        # So many more come in that the list scrolls.
        for n in range(8):
            newcomer = Character(id="", name=f"Newcomer {n}", type="grog")
            submitted(window, Create(actor=Desk(), record=newcomer, words="Joined."))
        few = table.height()
        press(box, "Save")
        assert box.isVisible()
        assert table.height() > few
        assert table.verticalScrollBar().maximum() > 0
        assert table.verticalScrollBarPolicy() == (Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        assert row_of("Jocosa").siblingAtColumn(4).data() == "7"
        assert spoken("Jocosa") == "Jocosa, ticked"
        press(box, "Save")

    titles = answers(window, went)
    press_on(window.page(), "Days Away")
    assert titles == ["Days Away: Spring 1220"]
    [jocosa] = plans(path, "jocosa")
    assert (jocosa.days_away, plans(path)[0].days_away) == (20, 0)


def test_a_long_reason_is_shown_whole(window: MainWindow):
    """Its row grows, and the list with it."""
    why = "✘ Exposure: " + "a reason that goes on for a while, " * 9
    entry = Entry(key="marcus", cells=("Marcus", "Magus", why))
    listed = SectionView(
        key="long", title="Long", columns=("Name", "Kind", "Why"), entries=(entry,)
    )
    view = act_rows(listed, window.palette_, lambda _act: None)
    view.resize(600, view.height())
    view.show()
    assert view.sizeHintForRow(0) > 60
    assert wait_until(
        lambda: view.viewport().height() >= view.rowHeight(0) >= view.sizeHintForRow(0)
    )
    view.close()
