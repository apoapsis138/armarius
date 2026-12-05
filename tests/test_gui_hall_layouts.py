"""Each Tribunal's Hall on the desktop: a custom Tribunal's Edit form
chooses its Hall and the Meeting page draws it, and every Hall paints."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, open_chapter
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication, QScrollArea
from support import everything_saga
from test_theban_meeting import _polity, _to_the_ostrakismos

from ars_magica_manager import commands, hall, meeting, storage
from ars_magica_manager.gui import hall as gui_hall
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.hall import GrandHall
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import HALL_LAYOUTS, Saga, Tribunal


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


@pytest.fixture(autouse=True)
def _forget_the_seats(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gui_hall, "SEEN", {})


def _held(package: str) -> tuple[Saga, Tribunal]:
    saga = everything_saga()
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    rhine.package = package
    opening = meeting.hold(saga, rhine)
    opening.apply({f.key: f.value for f in opening.fields() if f.kind != "info"})
    return saga, rhine


def test_a_custom_tribunals_edit_form_chooses_the_hall_its_meeting_draws(app):
    saga, _tribunal = _held("core")
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(1440, 900)
    window.open_tribunal("rhine")
    page = window.page()
    open_chapter(page, "Meeting")
    drawn = page.findChild(GrandHall)
    assert drawn is not None
    assert not any(d.kind == hall.WALL for d in drawn.seat_layout().details)
    answering(window, {"hall": hall.RING})
    page.edit_tribunal.click()
    tribunal = window.saga.tribunal("rhine")
    assert tribunal is not None and tribunal.hall == hall.RING
    page = window.page()
    open_chapter(page, "Meeting")
    drawn = page.findChild(GrandHall)
    assert drawn is not None
    kinds = {d.kind for d in drawn.seat_layout().details}
    assert {hall.WALL, hall.LABEL} <= kinds
    window.close()


def _sides(saga: Saga, tribunal: Tribunal) -> set[str]:
    assert tribunal.meeting is not None
    benches = hall.benches(saga, tribunal, tribunal.meeting, tribunal.cases[0])
    return {s.side for b in benches for s in b.seats}


def test_a_secret_ballot_chosen_on_the_edit_form_hides_each_seats_side(app: object):
    saga, tribunal = _held("core")
    assert tribunal.meeting is not None
    leaning = {"cov1": meeting.AGAINST, "cov_sketch": meeting.FOR}
    tribunal.meeting.setdefault("votes", {})[tribunal.cases[0].id] = {
        "leanings": leaning
    }
    assert {meeting.FOR, meeting.AGAINST} <= _sides(saga, tribunal)
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(1440, 900)
    window.open_tribunal("rhine")
    open_chapter(window.page(), "Meeting")
    answering(window, {"secret_ballot": True})
    window.page().edit_tribunal.click()
    saved = window.saga
    assert saved is not None
    tribunal = saved.tribunal("rhine")
    assert tribunal is not None and tribunal.secret_ballot
    assert _sides(saved, tribunal) == {meeting.UNDECIDED}
    window.close()


def _sets_sides_by_clicking(secret: bool) -> bool:
    """Whether the Hall of a case in hand sets a side when clicked."""
    saga = everything_saga()
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    rhine.package = "core"
    rhine.secret_ballot = secret
    while meeting.case_in_hand(rhine) is None:
        form = meeting.hold(saga, rhine)
        assert isinstance(form, commands.Form)
        form.apply({f.key: f.value for f in form.fields() if f.kind != "info"})
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_tribunal("rhine")
    open_chapter(window.page(), "Meeting")
    drawn = window.page().findChild(GrandHall)
    assert drawn is not None
    sets = drawn.on_again is not None
    window.close()
    return sets


def test_a_secret_ballots_hall_sets_no_side_by_clicking(app: object):
    # No side shows, so none is set by clicking a seat or a wedge.
    assert _sets_sides_by_clicking(secret=False)
    assert not _sets_sides_by_clicking(secret=True)


def test_the_theban_hall_draws_the_sherd_jar_only_at_the_ostrakismos(app: object):
    saga = everything_saga()
    thebes = _polity(saga)
    drawn = GrandHall(saga, thebes, None, PALETTES[0])
    assert "sherds" not in drawn.calling()
    _to_the_ostrakismos(saga, thebes)
    assert thebes.meeting is not None
    # The jar shows though a case waits on the docket (the page passes it).
    case = saga.tribunals[0].cases[0]
    drawn = GrandHall(saga, thebes, case, PALETTES[0])
    drawn.resize(1100, drawn.heightForWidth(1100))
    assert not drawn.grab().isNull()
    # One sherd from each magus in the hall.
    magi = sum(b.in_person for b in hall.benches(saga, thebes, thebes.meeting, None))
    assert drawn.calling() == f"The ostrakismos · 0 of {magi} sealed sherds in the jar"


@pytest.mark.parametrize("name", HALL_LAYOUTS)
def test_every_hall_and_its_tally_fit_the_page_on_a_small_screen(app, name: str):
    saga, tribunal = _held("stonehenge" if name == hall.TABLES else "core")
    tribunal.hall = name
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(1366, 768)
    window.show()
    window.open_tribunal("rhine")
    page = window.page()
    open_chapter(page, "Meeting")
    QApplication.processEvents()
    drawn = next(g for g in page.findChildren(GrandHall) if g.isVisible())
    area = drawn.parentWidget()
    while not isinstance(area, QScrollArea):
        area = area.parentWidget()
    # Scrolled to the Hall, its foot (the tally) is in view.
    top = drawn.mapTo(area.widget(), QPoint(0, 0)).y()
    area.verticalScrollBar().setValue(top)
    QApplication.processEvents()
    foot = drawn.mapTo(area.viewport(), QPoint(0, drawn.height())).y()
    assert foot <= area.viewport().height(), (name, foot, area.viewport().height())
    window.close()


def test_every_hall_paints_with_its_officers(app):
    for name in HALL_LAYOUTS:
        saga, tribunal = _held("stonehenge" if name == hall.TABLES else "core")
        tribunal.hall = name
        drawn = GrandHall(saga, tribunal, tribunal.cases[0], PALETTES[0])
        drawn.resize(1100, drawn.heightForWidth(1100))
        assert not drawn.grab().isNull(), name
        roles = {f.role for f in drawn.seat_layout().figures}
        assert (hall.QUAESITOR in roles) == (name == hall.TABLES), name
