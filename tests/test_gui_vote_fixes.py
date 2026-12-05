"""The storyguide's hand on the vote, on the Tribunal page: a seat clicked
again turns the other way, a wedge clicked again drops a menu of sides,
the case panel sets a bloc's stance or a covenant's counts, the seat
inspector marks a proxy's holder a betrayer, and the Diary disowns a free
proxy's vote."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import open_chapter, section_buttons
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QTableView, QWidget
from support import everything_saga
from test_tribunal_proxies import proxied_saga

from ars_magica_manager import commands, hall, meeting, viewing, vote_fixes
from ars_magica_manager.forms import proxy
from ars_magica_manager.gui import hall as gui_hall
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.hall import GrandHall
from ars_magica_manager.gui.themes import SCRIPTORUM
from ars_magica_manager.gui.tribunal import TribunalPage
from ars_magica_manager.gui.widgets import ToggleSwitch
from ars_magica_manager.models import Character, Player, Saga, Tribunal
from ars_magica_manager.tribunal_proxies import FOR as DIRECT_FOR


@pytest.fixture(scope="module", autouse=True)
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


@pytest.fixture(autouse=True)
def _a_fresh_run(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(gui_hall, "SEEN", {})
    monkeypatch.setattr(gui_hall, "ROLLED", set())
    monkeypatch.setattr(gui_hall, "CHOSEN", {})
    before = viewing.current()
    viewing.use(viewing.STORYGUIDE_VIEWER, None)
    yield
    viewing.use(before, None)


def _in_hand(saga: Saga) -> Tribunal:
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    while meeting.case_in_hand(rhine) is None:
        form = meeting.hold(saga, rhine)
        assert isinstance(form, commands.Form)
        form.apply({f.key: f.value for f in form.fields() if f.kind != "info"})
    return rhine


def _page(
    saga: Saga, tribunal: Tribunal, chapter: str = "Meeting"
) -> tuple[TribunalPage, list[commands.Command]]:
    ran: list[commands.Command] = []
    page = TribunalPage(saga, tribunal, SCRIPTORUM, run=ran.append)
    page.resize(1440, 900)
    open_chapter(page, chapter)
    return page, ran


def _hall(page: TribunalPage) -> GrandHall:
    drawn = page.findChild(GrandHall)
    assert drawn is not None
    drawn.resize(840, drawn.heightForWidth(840))
    return drawn


def _click(drawn: GrandHall, point: hall.Point) -> None:
    QTest.mouseClick(drawn, Qt.MouseButton.LeftButton, pos=drawn.at(point).toPoint())


def _seat_of(drawn: GrandHall, key: str) -> hall.Point:
    for placed in drawn.seat_layout().seats:
        found = drawn.benches()[placed.group].seats[placed.seat]
        if found.cast is not None and found.cast.key == key:
            return placed.point
    raise AssertionError(f"no seat {key}")


def _table_by(button: QWidget) -> QTableView:
    """The table of the section whose button `button` is."""
    bar = button.parentWidget()
    section = bar.parentWidget() if bar is not None else None
    view = section.findChild(QTableView) if section is not None else None
    assert view is not None
    return view


def _between_seats(layout: hall.Layout, group: int) -> hall.Point:
    for placed in layout.seats:
        if placed.group != group:
            continue
        x, y = placed.point
        for dx, dy in ((0.6, 0), (-0.6, 0), (0, 0.75), (0, -0.75)):
            here = (x + dx * placed.size, y + dy * placed.size)
            if (
                hall.seat_at(layout, *here) is None
                and hall.group_at(layout, *here) == group
            ):
                return here
    raise AssertionError("no room between the seats")


def test_a_seat_clicked_again_turns_the_other_way_and_stays_chosen() -> None:
    saga = everything_saga()
    rhine = _in_hand(saga)
    page, ran = _page(saga, rhine)
    drawn = _hall(page)
    point = _seat_of(drawn, "mag1")
    _click(drawn, point)
    assert ran == []
    _click(drawn, point)
    [flip] = ran
    assert isinstance(flip, commands.Act)
    flip.apply()
    case = meeting.case_in_hand(rhine)
    assert case is not None and rhine.meeting is not None
    assert rhine.meeting.get("fixes") == {case.id: {"mag1": vote_fixes.FOR}}
    covenant_id, place = gui_hall.CHOSEN[(saga.id, rhine.id)]
    assert covenant_id == "cov1" and place is not None


def test_a_wedge_clicked_again_drops_a_menu_of_sides() -> None:
    saga = everything_saga()
    rhine = _in_hand(saga)
    page, ran = _page(saga, rhine)
    drawn = _hall(page)
    here = _between_seats(drawn.seat_layout(), 1)
    _click(drawn, here)
    # The wedge's inspector has Set votes, which the menu drops from.
    button = next(
        b for b in page.findChildren(QPushButton) if b.text().strip() == "Set votes"
    )
    assert button.property("menu-anchor") == vote_fixes.WEDGE_ANCHOR
    _click(drawn, here)
    button.click()
    first, second = ran
    for menu in (first, second):
        assert isinstance(menu, commands.Choose)
        assert menu.anchor == vote_fixes.WEDGE_ANCHOR
        assert menu.title == "Fengheld votes"


def test_the_case_panel_sets_bloc_stances_and_a_covenant_s_counts() -> None:
    saga = everything_saga()
    rhine = _in_hand(saga)
    case = meeting.case_in_hand(rhine)
    assert case is not None
    page, ran = _page(saga, rhine)
    buttons = section_buttons(page, f"The Case: {case.title}")
    buttons["Blocs"].click()
    _table_by(buttons["Set counts"]).selectRow(1)
    buttons["Set counts"].click()
    blocs_form, counts = ran
    assert isinstance(blocs_form, commands.Form) and blocs_form.title == "Bloc stances"
    assert isinstance(counts, commands.Form) and counts.title == "Set counts: Fengheld"


def test_a_player_has_no_hand_on_the_vote() -> None:
    saga = everything_saga()
    rhine = _in_hand(saga)
    case = meeting.case_in_hand(rhine)
    assert case is not None
    player = Player(id="pia", name="Pia")
    saga.players.append(player)
    viewing.use(viewing.viewer_for(player), saga)
    page, ran = _page(saga, rhine)
    drawn = _hall(page)
    point = _seat_of(drawn, "mag1")
    _click(drawn, point)
    _click(drawn, point)
    assert ran == []
    assert "Set counts" not in section_buttons(page, f"The Case: {case.title}")


def test_the_seat_inspector_marks_a_directed_holder_a_betrayer() -> None:
    saga = everything_saga()
    rhine = _in_hand(saga)
    case = meeting.case_in_hand(rhine)
    assert case is not None
    owner = Character(id="mag2", name="Bertha", type="magus", covenant_id="cov1")
    owner.hermetic.sigil_holder = "mag1"
    owner.hermetic.proxy_directions = {case.id: DIRECT_FOR}
    saga.characters.append(owner)
    page, ran = _page(saga, rhine)
    drawn = _hall(page)
    held = next(
        placed.point
        for placed in drawn.seat_layout().seats
        if (c := drawn.benches()[placed.group].seats[placed.seat].cast) is not None
        and c.owner_id == "mag2"
    )
    _click(drawn, held)
    switch = page.findChild(ToggleSwitch, "betrays")
    assert switch is not None
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton)
    [betray] = ran
    assert isinstance(betray, commands.Act)
    betray.apply()
    assert vote_fixes.betrays(rhine, "mag2")
    # Their own seat has no such switch.
    _click(drawn, _seat_of(drawn, "mag1"))
    assert page.findChild(ToggleSwitch, "betrays") is None


def test_the_diary_disowns_a_free_proxy_s_vote() -> None:
    saga = proxied_saga()
    tribunal = saga.tribunals[0]
    page, ran = _page(saga, tribunal, "Diary")
    buttons = section_buttons(page, "Diary")
    disown = buttons["Disown"]
    _table_by(disown).selectRow(0)
    disown.click()
    [asked] = ran
    assert isinstance(asked, commands.Confirm)
    assert asked.yes_label == "Disown"
    assert disown.property("menu-anchor") == proxy.DISOWN_ANCHOR
