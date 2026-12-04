"""The roll call in the Meeting page's Hall: it plays covenant by covenant
(Skip ends it, and with movement off it is over at once), a click on a seat
marks its magus absent, and the inspector shows a wedge's proxies, the
Presiding Quaesitor's ruling and its credential to set, or with nothing
chosen what is in hand."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import open_chapter
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox, QSpinBox
from support import everything_saga

from ars_magica_manager import hall, meeting, seat, storage, world
from ars_magica_manager.commands import Form, Then
from ars_magica_manager.gui import hall as gui_hall
from ars_magica_manager.gui import motion, pictures
from ars_magica_manager.gui import tribunal as gui_tribunal
from ars_magica_manager.gui.hall import GrandHall, OpeningCard
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.gui.widgets import ToggleSwitch
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.markup import plain
from ars_magica_manager.models import Saga, Tribunal
from ars_magica_manager.sections import BUSINESS_SECTION, VOTE_SECTION
from ars_magica_manager.tribunal_packages import hibernia


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


@pytest.fixture(autouse=True)
def _a_fresh_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gui_hall, "SEEN", {})
    monkeypatch.setattr(gui_hall, "ROLLED", set())
    monkeypatch.setattr(gui_hall, "CHOSEN", {})


def _rhine() -> tuple[Saga, Tribunal]:
    saga = everything_saga()
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    return saga, rhine


def _meeting_page(saga: Saga) -> tuple[MainWindow, GrandHall]:
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(1440, 900)
    window.open_tribunal("rhine")
    open_chapter(window.page(), "Meeting")
    return window, _drawn(window)


def _drawn(window: MainWindow) -> GrandHall:
    drawn = window.page().findChild(GrandHall)
    assert drawn is not None
    drawn.resize(840, drawn.heightForWidth(840))
    return drawn


def _kept(window: MainWindow) -> Tribunal:
    assert window.saga is not None
    found = window.saga.tribunal("rhine")
    assert found is not None
    return found


def _click(drawn: GrandHall, point: hall.Point) -> None:
    QTest.mouseClick(drawn, Qt.MouseButton.LeftButton, pos=drawn.at(point).toPoint())


def _between_seats(layout: hall.Layout, group: int) -> hall.Point:
    """A point in `group`'s wedge on no seat."""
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


def _keep_wedge(window: MainWindow, drawn: GrandHall) -> None:
    """Choose Keep's wedge (the first called)."""
    _click(drawn, _between_seats(drawn.seat_layout(), 0))


def test_a_click_on_a_seat_marks_its_magus_absent_and_again_present(app) -> None:
    saga, _ = _rhine()
    window, drawn = _meeting_page(saga)
    assert drawn.rolling and drawn.case is None
    first = drawn.seat_layout().seats[0]
    magus = drawn.benches()[first.group].seats[first.seat]
    assert magus.magus_id and magus.out == ""
    _click(drawn, first.point)
    rhine = _kept(window)
    # The meeting opens at its roll call, the magus marked absent.
    assert rhine.meeting is not None and meeting.at_roll_call(rhine)
    keep = window.saga.covenant("cov1") if window.saga else None
    assert keep is not None
    assert magus.magus_id not in [
        m.id for m in meeting.named_present(window.saga, rhine.meeting, keep)
    ]
    drawn = _drawn(window)
    faded = drawn.benches()[first.group].seats[first.seat]
    assert faded.out == meeting.ABSENT
    # The seat clicked shows in the inspector, with why it has no vote.
    inspector = window.page().codex.inspector
    assert inspector.title.text() == magus.who
    assert "absent" in plain(inspector.body.text())
    _click(drawn, first.point)
    assert _drawn(window).benches()[first.group].seats[first.seat].out == ""
    window.close()


def test_a_click_on_the_praecos_disc_marks_them_absent_and_again_present(
    app,
) -> None:
    saga, rhine = _rhine()
    keep = saga.covenant("cov1")
    assert keep is not None
    praeco = world.covenant_magi(saga, keep)[0]
    rhine.praeco_id = praeco.id
    window, drawn = _meeting_page(saga)

    def disc() -> hall.Point:
        found = next(f for f in drawn.seat_layout().figures if f.role == hall.PRAECO)
        return found.point

    _click(drawn, disc())
    kept = _kept(window)
    assert kept.meeting is not None and meeting.at_roll_call(kept)
    assert meeting.officer_absent(window.saga, kept, kept.meeting, praeco.id)
    drawn = _drawn(window)
    _click(drawn, disc())
    kept = _kept(window)
    assert kept.meeting is not None
    assert not meeting.officer_absent(window.saga, kept, kept.meeting, praeco.id)
    window.close()


def test_a_read_only_seat_marks_no_one_absent(
    app, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(seat, "read_only", lambda _part="": True)
    saga, _ = _rhine()
    window, drawn = _meeting_page(saga)
    first = drawn.seat_layout().seats[0]
    _click(drawn, first.point)
    assert _kept(window).meeting is None
    _keep_wedge(window, drawn)
    assert window.page().codex.inspector.extra is None
    window.close()


def test_the_roll_call_plays_covenant_by_covenant_and_skip_ends_it(
    app, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(motion, "_player", motion.Moving())
    saga, rhine = _rhine()
    drawn = GrandHall(saga, rhine, None, PALETTES[0], rolling=True)
    drawn.resize(840, drawn.heightForWidth(840))
    drawn.show()
    assert drawn.rolled == 0, "the first covenant answers"
    assert not drawn.skip.isHidden()
    assert drawn.caption() == hall.roll_caption(drawn.benches(), 0)
    QTest.mouseClick(drawn.skip, Qt.MouseButton.LeftButton)
    assert drawn.rolled is None
    assert drawn.skip.isHidden()
    last = len(drawn.benches()) - 1
    assert drawn.caption() == hall.roll_caption(drawn.benches(), last)
    # Drawn again (after a change), the roll isn't called over again.
    again = GrandHall(saga, rhine, None, PALETTES[0], rolling=True)
    again.show()
    assert again.rolled is None


def test_each_covenant_answers_in_about_half_a_second_of_short_movements() -> None:
    assert gui_hall.FILL_MS <= motion.SLOW
    assert gui_hall.PULSE_MS <= motion.SLOW
    assert 400 <= gui_hall.FILL_MS + gui_hall.PULSE_MS <= 600


def test_the_roll_call_is_over_at_once_with_movement_off(
    app, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(motion, "_player", motion.Still())
    saga, rhine = _rhine()
    drawn = GrandHall(saga, rhine, None, PALETTES[0], rolling=True)
    drawn.show()
    assert drawn.rolled is None
    assert drawn.skip.isHidden()
    assert drawn.caption() is not None


def test_a_wedge_chosen_at_the_roll_call_sets_its_proxies_and_ruling(app) -> None:
    saga, _ = _rhine()
    keep = saga.covenant("cov1")
    assert keep is not None
    keep.summary = "A long account of the covenant's founding."
    window, drawn = _meeting_page(saga)
    _keep_wedge(window, drawn)
    inspector = window.page().codex.inspector
    assert inspector.title.text() == "Keep"
    assert inspector.extra is not None
    # The controls come first: the covenant's account waits till the roll
    # is called, so they aren't pushed out of sight.
    assert "founding" not in plain(inspector.body.text())
    stepper = inspector.extra.findChild(QSpinBox)
    assert stepper is not None
    # Stepped up twice as an arrow held down does, it is kept once.
    stepper.stepUp()
    stepper.stepUp()
    assert _kept(window).meeting is None
    QTest.qWait(gui_tribunal.PROXIES_SETTLE_MS + 100)
    rhine = _kept(window)
    keep = window.saga.covenant("cov1") if window.saga else None
    assert keep is not None and rhine.meeting is not None
    assert meeting.carried(rhine, rhine.meeting, keep) == 2
    # The wedge stays chosen, its two proxies allowed.
    inspector = window.page().codex.inspector
    assert inspector.title.text() == "Keep"
    assert inspector.extra is not None
    ruling = inspector.extra.findChild(QComboBox)
    assert ruling is not None and ruling.currentText() == meeting.ALLOWED
    ruling.setCurrentText(meeting.SET_ASIDE)
    assert meeting.ruling(rhine.meeting, keep) == meeting.SET_ASIDE
    proxies = [s for s in _drawn(window).benches()[0].seats if s.proxy]
    assert [s.out for s in proxies] == [meeting.PROXY_SET_ASIDE] * 2
    window.close()


def test_proxies_stepped_then_left_for_another_wedge_are_still_kept(app) -> None:
    saga, _ = _rhine()
    window, drawn = _meeting_page(saga)
    _keep_wedge(window, drawn)
    extra = window.page().codex.inspector.extra
    assert extra is not None
    stepper = extra.findChild(QSpinBox)
    assert stepper is not None
    stepper.stepUp()
    # Another wedge chosen before the stepper rests takes its controls away.
    _click(drawn, _between_seats(drawn.seat_layout(), 1))
    QTest.qWait(gui_tribunal.PROXIES_SETTLE_MS + 100)
    rhine = _kept(window)
    keep = window.saga.covenant("cov1") if window.saga else None
    assert keep is not None and rhine.meeting is not None
    assert meeting.carried(rhine, rhine.meeting, keep) == 1
    window.close()


def test_a_covenant_without_its_cathach_is_switched_out_of_the_vote(app) -> None:
    saga, rhine = _rhine()
    rhine.package = hibernia.KEY
    window, drawn = _meeting_page(saga)
    _keep_wedge(window, drawn)
    extra = window.page().codex.inspector.extra
    assert extra is not None
    switch = extra.findChild(ToggleSwitch)
    assert switch is not None and switch.isChecked()
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton, pos=QPoint(17, 9))
    kept = _kept(window)
    keep = window.saga.covenant("cov1") if window.saga else None
    assert keep is not None and kept.meeting is not None
    assert not meeting.shows(window.saga, kept, kept.meeting, keep)
    assert all(s.out for s in _drawn(window).benches()[0].seats)
    window.close()


def test_with_nothing_chosen_the_inspector_shows_what_is_in_hand(app) -> None:
    saga, rhine = _rhine()
    window, drawn = _meeting_page(saga)
    inspector = window.page().codex.inspector
    assert "The roll call" in plain(inspector.body.text())
    window.close()
    # Once the roll is called, the case being heard.
    while meeting.case_in_hand(rhine) is None:
        form = meeting.hold(saga, rhine)
        assert isinstance(form, Form)
        form.apply({f.key: f.value for f in form.fields() if f.kind != "info"})
    case = meeting.case_in_hand(rhine)
    assert case is not None
    window, drawn = _meeting_page(saga)
    assert not drawn.rolling
    assert window.page().codex.inspector.title.text() == case.title
    # A click on the floor, choosing nothing, shows it again.
    _click(drawn, _between_seats(drawn.seat_layout(), 0))
    assert window.page().codex.inspector.title.text() != case.title
    QTest.mouseClick(drawn, Qt.MouseButton.LeftButton, pos=QPoint(2, 2))
    assert window.page().codex.inspector.title.text() == case.title
    window.close()


def test_a_seat_not_yet_called_marks_no_one(
    app, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(motion, "_player", motion.Moving())
    saga, rhine = _rhine()
    drawn = GrandHall(saga, rhine, None, PALETTES[0], rolling=True)
    drawn.resize(840, drawn.heightForWidth(840))
    marked: list[hall.Seat] = []
    chosen: list[object] = []
    drawn.on_mark = lambda _bench, seat_: marked.append(seat_)
    drawn.on_choose = lambda bench, _seat: chosen.append(bench)
    drawn.show()
    assert drawn.rolled == 0
    last = len(drawn.benches()) - 1
    unseen = next(s for s in drawn.seat_layout().seats if s.group == last)
    _click(drawn, unseen.point)
    # Its seats aren't drawn yet: the click lands on the floor.
    assert marked == [] and chosen == [None]
    drawn.skip_roll_call()


def test_a_covenant_not_yet_called_is_not_named_by_its_tooltip(
    app, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(motion, "_player", motion.Moving())
    saga, rhine = _rhine()
    drawn = GrandHall(saga, rhine, None, PALETTES[0], rolling=True)
    drawn.resize(840, drawn.heightForWidth(840))
    drawn.show()
    assert drawn.rolled == 0
    last = len(drawn.benches()) - 1
    unseen = next(s for s in drawn.seat_layout().seats if s.group == last)
    QTest.mouseMove(drawn, drawn.at(unseen.point).toPoint())
    assert drawn.toolTip() == ""
    called = next(s for s in drawn.seat_layout().seats if s.group == 0)
    QTest.mouseMove(drawn, drawn.at(called.point).toPoint())
    assert drawn.toolTip() == drawn.benches()[0].covenant.name
    drawn.skip_roll_call()


def test_an_unnamed_seat_clicked_shows_the_seat_that_went(app) -> None:
    saga, _ = _rhine()
    window, drawn = _meeting_page(saga)
    group, bench = next(
        (i, b) for i, b in enumerate(drawn.benches()) if b.covenant.id == "cov_sketch"
    )
    first = next(i for i, s in enumerate(bench.seats) if not s.magus_id and not s.proxy)
    placed = next(
        s for s in drawn.seat_layout().seats if (s.group, s.seat) == (group, first)
    )
    _click(drawn, placed.point)
    # Unnamed magi are alike: the inspector shows the seat that faded.
    shown = _drawn(window).chosen()
    assert shown is not None and shown[1] is not None
    assert shown[1].out == meeting.ABSENT
    assert "absent" in plain(window.page().codex.inspector.body.text())
    window.close()


def test_holding_the_roll_from_the_vote_plays_the_opening_card(app) -> None:
    saga, _ = _rhine()
    window, _ = _meeting_page(saga)
    step = window.page().ops[VOTE_SECTION].edit(0)
    assert isinstance(step, Form)
    step.apply({f.key: f.value for f in step.fields() if f.kind != "info"})
    for _ in range(5):
        QApplication.processEvents()
    card = window.findChild(OpeningCard)
    assert card is not None and not card.isHidden()
    window.close()


def test_a_later_step_held_before_the_roll_call_opens_the_next(app) -> None:
    saga, rhine = _rhine()
    keep = saga.covenant("cov1")
    assert keep is not None
    meeting.mark_absent(saga, rhine, keep, world.covenant_magi(saga, keep)[0].id)
    window, _ = _meeting_page(saga)
    step = window.page().ops[BUSINESS_SECTION].edit(1)
    assert isinstance(step, Form)
    ended = step.apply({f.key: f.value for f in step.fields() if f.kind != "info"})
    # The roll call still in hand, no card plays: the next step follows.
    assert isinstance(ended, Then)
    window.close()
