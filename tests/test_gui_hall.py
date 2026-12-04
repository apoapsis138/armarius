"""The Meeting page's Hall on the desktop: a click on a seat or a wedge
shows it in the inspector, the pointer over a wedge names its covenant, a
shield flips when its vote changes (at once with no motion), the tally bar
counts the vote, and the Hall is no taller than it is wide."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import open_chapter
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QFontMetricsF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from support import everything_saga

from ars_magica_manager import artwork, catalog, hall, meeting, storage
from ars_magica_manager.gui import hall as gui_hall
from ars_magica_manager.gui import motion, pictures
from ars_magica_manager.gui.hall import GrandHall
from ars_magica_manager.gui.style.tokens import HINT
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.gui.widgets import serif
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.markup import plain
from ars_magica_manager.models import Saga, Tribunal


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


@pytest.fixture(autouse=True)
def _forget_the_seats(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gui_hall, "SEEN", {})


def _held() -> tuple[Saga, Tribunal]:
    saga = everything_saga()
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    opening = meeting.hold(saga, rhine)
    opening.apply({f.key: f.value for f in opening.fields() if f.kind != "info"})
    return saga, rhine


def _point(drawn: GrandHall, x: float, y: float) -> QPoint:
    return drawn.at((x, y)).toPoint()


def _between_seats(layout: hall.Layout, group: int) -> tuple[float, float]:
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


def test_a_click_on_a_seat_or_a_wedge_shows_it_in_the_inspector(app) -> None:
    saga, _rhine = _held()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(1440, 900)
    window.open_tribunal("rhine")
    page = window.page()
    open_chapter(page, "Meeting")
    drawn = page.findChild(GrandHall)
    assert drawn is not None
    drawn.resize(840, drawn.heightForWidth(840))
    layout = drawn.seat_layout()
    first = layout.seats[0]
    bench = drawn.benches()[first.group]
    seat = bench.seats[first.seat]
    QTest.mouseClick(drawn, Qt.MouseButton.LeftButton, pos=_point(drawn, *first.point))
    inspector = page.codex.inspector
    assert inspector.title.text() == seat.who
    assert "Vote" in plain(inspector.body.text())
    last = len(drawn.benches()) - 1
    QTest.mouseClick(
        drawn,
        Qt.MouseButton.LeftButton,
        pos=_point(drawn, *_between_seats(layout, last)),
    )
    assert inspector.title.text() == drawn.benches()[last].covenant.name
    assert "Undecided" in plain(inspector.body.text())
    window.close()


def test_a_click_on_a_faded_seat_says_why_it_casts_no_vote(app) -> None:
    saga, rhine = _held()
    keep = saga.covenant("cov1")
    assert keep is not None
    leandro = next(c for c in saga.characters if c.name == "Leandro")
    meeting.mark_absent(saga, rhine, keep, leandro.id)
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(1440, 900)
    window.open_tribunal("rhine")
    page = window.page()
    open_chapter(page, "Meeting")
    drawn = page.findChild(GrandHall)
    assert drawn is not None
    drawn.resize(840, drawn.heightForWidth(840))
    [faded] = [
        p
        for p in drawn.seat_layout().seats
        if drawn.benches()[p.group].seats[p.seat].magus_id == leandro.id
    ]
    QTest.mouseClick(drawn, Qt.MouseButton.LeftButton, pos=_point(drawn, *faded.point))
    inspector = page.codex.inspector
    assert inspector.title.text() == "Leandro"
    assert "None: absent" in plain(inspector.body.text())
    window.close()


def test_the_pointer_over_a_wedge_names_its_covenant(app) -> None:
    saga, rhine = _held()
    drawn = GrandHall(saga, rhine, rhine.cases[0], PALETTES[0])
    drawn.resize(840, drawn.heightForWidth(840))
    drawn.show()
    placed = drawn.seat_layout().seats[-1]
    QTest.mouseMove(drawn, _point(drawn, *placed.point))
    assert drawn.toolTip() == drawn.benches()[placed.group].covenant.name
    QTest.mouseMove(drawn, QPoint(2, 2))
    assert drawn.toolTip() == ""


def test_the_hall_is_no_taller_than_wide_with_its_tally_bar(app) -> None:
    saga, rhine = _held()
    drawn = GrandHall(saga, rhine, rhine.cases[0], PALETTES[0])
    assert drawn.heightForWidth(840) < 700
    assert drawn.heightForWidth(840) > 840 * drawn.seat_layout().height


def _sway(saga: Saga, rhine: Tribunal) -> None:
    case = rhine.cases[0]
    # Each covenant leans the other way from how its vote first went.
    leaning = {"cov1": meeting.FOR, "cov_sketch": meeting.AGAINST}
    rhine.meeting.setdefault("votes", {})[case.id] = {"leanings": leaning}


def test_a_swayed_shield_flips_with_movement_on(
    app, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(motion, "_player", motion.Moving())
    saga, rhine = _held()
    before = GrandHall(saga, rhine, rhine.cases[0], PALETTES[0])
    assert before.flipping == {}
    _sway(saga, rhine)
    after = GrandHall(saga, rhine, rhine.cases[0], PALETTES[0])
    assert after.flipping, "the swayed seats turn over"
    assert after.flip < 1.0
    # As short as the desktop's other movements.
    assert gui_hall.FLIP_MS <= motion.SLOW


def test_calling_the_vote_turns_no_shield_over(
    app, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The roll call shows each covenant as it is called; only a vote that
    # has changed since the Hall was last drawn turns a shield over.
    monkeypatch.setattr(motion, "_player", motion.Moving())
    saga, rhine = _held()
    drawn = GrandHall(saga, rhine, rhine.cases[0], PALETTES[0])
    drawn.call_the_vote()
    drawn.timer.stop()
    assert drawn.flipping == {}
    for _ in drawn.benches():
        drawn._call_next()
        assert drawn.flipping == {}
    drawn._call_next()
    assert drawn.called is None
    assert drawn.flipping == {}


def test_a_shield_turns_over_for_its_covenants_vote_not_its_place(
    app, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The roll in another order moves each covenant's wedge, but no vote
    # has changed: nothing turns over.
    monkeypatch.setattr(motion, "_player", motion.Moving())
    saga, rhine = _held()
    GrandHall(saga, rhine, rhine.cases[0], PALETTES[0])
    benches = hall.benches
    monkeypatch.setattr(
        hall, "benches", lambda *a, **k: list(reversed(benches(*a, **k)))
    )
    assert GrandHall(saga, rhine, rhine.cases[0], PALETTES[0]).flipping == {}


def test_a_house_symbol_is_drawn_again_at_a_new_pixel_ratio(app) -> None:
    saga, rhine = _held()
    drawn = GrandHall(saga, rhine, rhine.cases[0], PALETTES[0])
    house = next(
        h for h in catalog.load_house_catalog_by_id() if artwork.house_symbol(h)
    )
    first = drawn._symbol(house, "#000000", 20)
    assert first is not None
    drawn.devicePixelRatioF = lambda: 2.0  # type: ignore[method-assign]
    second = drawn._symbol(house, "#000000", 20)
    assert second is not None
    assert second.devicePixelRatio() == 2.0


def test_a_swayed_shield_changes_at_once_with_movement_off(
    app, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(motion, "_player", motion.Still())
    saga, rhine = _held()
    GrandHall(saga, rhine, rhine.cases[0], PALETTES[0])
    _sway(saga, rhine)
    after = GrandHall(saga, rhine, rhine.cases[0], PALETTES[0])
    assert after.flipping == {}
    assert after.flip == 1.0


def test_the_tally_bar_counts_the_vote(app) -> None:
    saga, rhine = _held()
    case = rhine.cases[0]
    drawn = GrandHall(saga, rhine, case, PALETTES[0])
    votes = hall.tally_so_far(drawn.benches())
    assert drawn.calling() == hall.tally_words(votes)
    drawn.call_the_vote()
    drawn.timer.stop()
    assert drawn.calling().startswith("Calling Keep")
    alone = GrandHall(saga, rhine, None, PALETTES[0])
    assert alone.calling().endswith("votes in the hall")


def test_a_narrow_hall_still_has_room_for_the_tallys_words(app) -> None:
    saga, rhine = _held()
    drawn = GrandHall(saga, rhine, rhine.cases[0], PALETTES[0])
    words = "120 undecided · 66 wins outright"
    font = serif(HINT, italic=True)
    for width in (470, 1100):
        drawn.resize(width, drawn.heightForWidth(width))
        room = drawn.tally_words_box().width()
        assert QFontMetricsF(font).horizontalAdvance(words) <= room, width
