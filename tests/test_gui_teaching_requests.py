"""Requests to be taught, answered and taken back by their buttons and menus."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    buttons_of,
    menu_of,
    open_chapter,
    picks_in_a_list,
    press,
    press_on,
    rows,
    sagas_fixture,  # noqa: F401
    tables,
    wait_until,
    window_fixture,  # noqa: F401
    words,
)
from lesson_kit import MARCUS, OTTO, VEILED, a_saga, scores, taught, teaching
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QPushButton, QTableView, QWidget
from season_kit import plans

from armarius.gui.form_window import FormWindow
from armarius.gui.window import MainWindow
from armarius.records import (
    Activity,
    RequestStatus,
    Season,
    SeasonPlan,
    TeachingRequest,
)
from armarius.store import SagaReader


def asking(
    who: str, season: Season = "Spring", status: RequestStatus = "waiting"
) -> TeachingRequest:
    return TeachingRequest(
        id=f"{who}-{season}",
        student_id=who,
        teacher_id="otto",
        year=1220,
        season=season,
        activity=taught(),
        status=status,
    )


def planned(who: str, activity: Activity, teacher_id: str | None = None) -> SeasonPlan:
    return SeasonPlan(
        id=f"plan-{who}",
        character_id=who,
        year=1220,
        season="Spring",
        activity=activity,
        teacher_id=teacher_id,
    )


@pytest.fixture(name="opened")
def opened_fixture(window: MainWindow, sagas: Path) -> Callable[..., Path]:
    def opens(*records: TeachingRequest | SeasonPlan) -> Path:
        piers = replace(MARCUS, id="piers", name="Piers")
        veiled = replace(VEILED, abilities=scores(), storyguide_id="")
        path = a_saga(sagas, MARCUS, piers, OTTO, veiled, *records)
        window.open_saga(path)
        return path

    return opens


def press_in_full(page: QWidget, name: str) -> None:
    (button,) = [
        x for x in page.findChildren(QPushButton) if x.accessibleName() == name
    ]
    button.click()


def statuses(path: Path) -> dict[str, str]:
    with SagaReader.open(path) as saga:
        return {x.record.id: x.record.status for x in saga.teaching_requests()}


def test_a_teacher_is_asked_by_a_button_and_plan_season_stays_open(
    window: MainWindow, sagas: Path
):
    otto = replace(OTTO, storyguide_id="other")
    path = a_saga(sagas, MARCUS, otto, replace(otto, id="julia", name="Julia"))
    window.open_saga(path)
    window.open_character("marcus")
    open_chapter(window, "Planning")

    def asks(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        picks_in_a_list(window, box, "Activity", "Taught")
        assert menu_of(box, "Julia") == ["Ask"]
        press_in_full(box, "Ask: Julia, Awareness")
        assert box.isVisible()
        assert menu_of(box, "Julia") == []
        (left,) = buttons_of(box, "could_teach")["Ask"]
        rows(box)["Subject"].setFocus(Qt.FocusReason.TabFocusReason)
        for _ in range(20):
            if left.hasFocus():
                break
            QTest.keyClick(box.focusWidget(), Qt.Key.Key_Tab)
        QTest.keyClick(left, Qt.Key.Key_Space)
        assert buttons_of(box, "could_teach") == {}
        (could,) = [
            x
            for x in box.findChildren(QTableView)
            if x.accessibleName() == "Could teach you"
        ]
        assert [could.model().index(x, 4).data() for x in (0, 1)] == ["Waiting"] * 2
        press(box, "Cancel")

    titles = answers(window, asks)
    press_on(window.page(), "Plan", "this_season")
    assert sorted(statuses(path).values()) == ["waiting"] * 2 and plans(path) == []
    assert titles == ["Plan Season: Marcus"]


@pytest.mark.shows("tab/seasons/Needs You | Teaching requests: Accept and Decline")
def test_a_request_is_answered_from_needs_you(
    window: MainWindow, opened: Callable[..., Path]
):
    path = opened(asking("marcus"), asking("piers"), asking("piers", "Summer"))
    open_chapter(window, "Seasons")
    page = window.page()
    (table,) = [x for x in tables(page) if x.accessibleName() == "Teaching requests"]
    menu = ["Accept", "Decline", "---", "Open Character"]
    assert menu_of(table.parentWidget(), "Marcus") == menu
    table.setFocus()
    table.selectRow(0)
    QTest.keyClick(table, Qt.Key.Key_Delete)
    assert set(statuses(path).values()) == {"waiting"}
    titles = answers(window)
    press_in_full(page, "Accept: Marcus, Awareness, Spring 1220, Otto")
    assert wait_until(lambda: statuses(path)["marcus-Spring"] == "accepted")
    assert [each.teacher_id for each in plans(path)] == ["otto"]
    press_in_full(window.page(), "Decline: Piers, Awareness, Summer 1220, Otto")
    assert wait_until(lambda: statuses(path)["piers-Summer"] == "declined")
    assert titles == []


def test_accepting_says_whose_name_it_tells_and_may_be_left(
    window: MainWindow, opened: Callable[..., Path]
):
    joins = planned("veiled", taught(), "otto")
    path = opened(asking("marcus"), planned("otto", teaching()), joins)
    open_chapter(window, "Seasons")

    def leaves(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert any("will know Tytalus by name" in each for each in words(box))
        press(box, "Cancel")

    def agrees(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        press(box, "Accept and Reveal")

    titles = answers(window, leaves, agrees)
    press_on(window.page(), "Accept", "teaching_requests")
    assert statuses(path) == {"marcus-Spring": "waiting"}
    press_on(window.page(), "Accept", "teaching_requests")
    assert wait_until(lambda: statuses(path) == {"marcus-Spring": "accepted"})
    assert titles == ["Accept a Teaching Request"] * 2


@pytest.mark.shows(
    "tab/character/Planning | Planning > This Season: teaching_requests (More action)"
)
def test_a_request_is_followed_and_withdrawn_on_planning(
    window: MainWindow, opened: Callable[..., Path]
):
    path = opened(asking("marcus"), asking("marcus", "Summer", "declined"))
    window.open_character("marcus")
    open_chapter(window, "Planning")
    said = words(window.page())
    for each in ("Your Teaching Requests (2)", "No plan yet", "✘ Declined"):
        assert any(each in one for one in said), each
    assert menu_of(window.page(), "Spring 1220") == ["Withdraw"]
    press_on(window.page(), "Withdraw", "teaching_requests")
    assert wait_until(lambda: statuses(path)["marcus-Spring"] == "withdrawn")
    assert any("Your Teaching Requests (1)" in one for one in words(window.page()))
