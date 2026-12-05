"""The grand hall: the seats of a meeting, covenant by covenant, each
seat's side as the vote goes, where the seats sit in the hemicycle, and
the opening card; and the desktop drawing them."""

from __future__ import annotations

import itertools
import math
import os

import pytest
from support import everything_saga

from ars_magica_manager import blocs, hall, meeting
from ars_magica_manager.arms import Arms
from ars_magica_manager.models import Bloc


def _held(saga):
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    opening = meeting.hold(saga, rhine)
    opening.apply({f.key: f.value for f in opening.fields() if f.kind != "info"})
    return rhine


def test_every_vote_in_the_hall_has_a_seat():
    saga = everything_saga()
    rhine = _held(saga)
    benches = hall.benches(saga, rhine, rhine.meeting, None)
    assert [b.covenant.name for b in benches] == ["Keep", "Fengheld"]
    seats = sum(len(b.seats) for b in benches)
    assert seats == meeting.hall(saga, rhine, rhine.meeting)[0]
    # A proxy's seat is marked, and every seat is undecided with no case.
    assert any(s.proxy for b in benches for s in b.seats)
    assert {s.side for b in benches for s in b.seats} == {meeting.UNDECIDED}


def test_seats_take_the_side_their_votes_went():
    saga = everything_saga()
    rhine = _held(saga)
    case = rhine.cases[0]
    leaning = {"cov1": meeting.AGAINST, "cov_sketch": meeting.FOR}
    rhine.meeting.setdefault("votes", {})[case.id] = {"leanings": leaning}
    benches = hall.benches(saga, rhine, rhine.meeting, case)
    expected = meeting.tally(saga, rhine, rhine.meeting, case)
    assert hall.tally_so_far(benches) == expected
    # Calling the vote: before the first covenant is called, nothing is
    # decided; after it, its seats are.
    none_yet = hall.benches(saga, rhine, rhine.meeting, case, called=0)
    assert not any(b.called for b in none_yet)
    assert hall.tally_so_far(none_yet)[:2] == (0, 0)
    first = hall.benches(saga, rhine, rhine.meeting, case, called=1)
    assert first[0].called and not first[1].called
    assert hall.tally_so_far(first)[1] == len(first[0].seats)


def test_a_covenants_seats_go_for_then_undecided_then_against(
    monkeypatch: pytest.MonkeyPatch,
):
    # The debate's victor (Against) sways some of the undecided votes:
    # Fengheld's seats are then split, and go undecided before Against, so
    # its wedge fills in the order For, undecided, Against from the left.
    saga = everything_saga()
    rhine = _held(saga)
    case = rhine.cases[0]
    leaning = {"cov1": meeting.UNDECIDED, "cov_sketch": meeting.UNDECIDED}
    rhine.meeting.setdefault("votes", {})[case.id] = {"leanings": leaning}
    monkeypatch.setattr(meeting, "strength", lambda _m, _c: (meeting.AGAINST, 1))
    # Keep's one vote and one of Fengheld's.
    monkeypatch.setattr(meeting.debate, "swayed", lambda *_a: (2, 0))
    fengheld = hall.benches(saga, rhine, rhine.meeting, case)[1]
    sides = [s.side for s in fengheld.seats]
    assert sides[-1] == meeting.AGAINST and meeting.UNDECIDED in sides
    rank = {meeting.FOR: 0, meeting.UNDECIDED: 1, meeting.AGAINST: 2}
    assert [rank[s] for s in sides] == sorted(rank[s] for s in sides)


def test_a_seat_keeps_its_magus_and_shows_their_bloc_and_rebellion():
    saga = everything_saga()
    rhine = _held(saga)
    case = rhine.cases[0]
    fengheld = hall.benches(saga, rhine, rhine.meeting, case)[1]
    voting = [s for s in hall.votes_in(fengheld) if s.cast is not None]
    first, last = voting[0], voting[-1]
    assert first.cast is not None and last.cast is not None
    bloc = Bloc("Oak Gild", covenants=["cov_sketch"], id="oak")
    rhine.blocs.append(bloc)
    blocs.set_stance(rhine.meeting, case, bloc, meeting.FOR)
    # The last seat abstains and the first votes against the gild.
    rhine.meeting["fixes"] = {
        case.id: {last.cast.key: blocs.ABSTAIN, first.cast.key: blocs.AGAINST}
    }
    fengheld = hall.benches(saga, rhine, rhine.meeting, case)[1]
    by_key = {s.cast.key: s for s in hall.votes_in(fengheld) if s.cast is not None}
    abstains, against = by_key[last.cast.key], by_key[first.cast.key]
    assert abstains.side == blocs.ABSTAIN and abstains.who == last.who
    # Against fills last, abstaining between For and Against.
    assert hall.votes_in(fengheld)[-1] is against
    assert hall.tally_so_far([fengheld])[2] >= 1
    facts = dict(hall.seat_card(fengheld, against).facts)
    assert facts["Bloc"] == "Oak Gild asks: For"
    assert ("Rebel" in facts) == ("#" not in first.cast.key)
    card = dict(hall.bench_card(fengheld).facts)
    assert card["Abstain"] == "1"


#: Halls to lay out: the Rhine's covenants, a small hall, one with a lone
#: envoy among large covenants, and one with a covenant of no one present.
HALLS = (
    [14, 22, 9, 17, 11, 6, 19, 8, 12, 7],
    [3, 2],
    [1, 30, 1, 25, 1],
    [5, 0, 4],
    [40],
)


def _angle(placed: hall.Placed) -> float:
    """Where `placed` sits round the hall's centre, pi (left) to 0."""
    x, y = placed.point
    return math.atan2(hall.CENTRE[1] - y, x - hall.CENTRE[0])


def _box(placed: hall.Placed) -> tuple[float, float, float, float]:
    x, y = placed.point
    return hall.seat_box(x, y, placed.size)


def _touch(a: tuple[float, ...], b: tuple[float, ...]) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah


def test_each_group_sits_in_one_wedge_sized_to_its_count():
    for counts in HALLS:
        layout = hall.amphitheatre(counts)
        for group, count in enumerate(counts):
            seats = [s for s in layout.seats if s.group == group]
            assert sorted(s.seat for s in seats) == list(range(count))
        # One block each, in the order of the roll from left to right: a
        # group's seats all sit left of the next group's.
        ranges = [
            (min(map(_angle, mine)), max(map(_angle, mine)))
            for group in range(len(counts))
            if (mine := [s for s in layout.seats if s.group == group])
        ]
        for (low, _high), (_low, high) in itertools.pairwise(ranges):
            assert high < low
        assert all(0 < _angle(s) < math.pi for s in layout.seats)


def test_a_wedge_fills_from_its_left_so_its_seats_go_for_undecided_against():
    # The seats of a group are in the side order (benches gives them For,
    # undecided, Against), so seat by seat a wedge must go left to right.
    layout = hall.amphitheatre([14, 22, 9])
    for group in range(3):
        mine = sorted(
            (s for s in layout.seats if s.group == group), key=lambda s: s.seat
        )
        angles = [_angle(s) for s in mine]
        assert all(a >= b - 1e-9 for a, b in itertools.pairwise(angles))


def test_no_seat_or_floor_label_touches_another():
    for counts in HALLS:
        layout = hall.amphitheatre(counts)
        boxes = [_box(s) for s in layout.seats]
        for a, b in itertools.combinations(layout.seats, 2):
            ax, ay = a.point
            bx, by = b.point
            # Shields whose corners can't meet: their centres at least a
            # shield's diagonal apart.
            reach = math.hypot(1, hall.SHIELD_HEIGHT) * max(a.size, b.size)
            assert math.hypot(ax - bx, ay - by) >= reach * 0.99
        floor = [f.label for f in layout.figures] + [f.disc for f in layout.figures]
        for box in boxes:
            assert not any(_touch(box, other) for other in floor)
        labels = [f.label for f in layout.figures]
        for a, b in itertools.combinations(labels, 2):
            assert not _touch(a, b)
        # Everything is inside the hall.
        for x, y, w, h in [*boxes, *floor]:
            assert 0 <= x and x + w <= 1 and 0 <= y and y + h <= layout.height


def test_the_floor_has_the_praeco_and_a_speaker_each_side():
    layout = hall.amphitheatre([10, 10])
    roles = {f.role: f for f in layout.figures}
    assert set(roles) == {hall.PRAECO, meeting.FOR, meeting.AGAINST}
    # The speaker for on the left, against on the right, as the tally bar.
    assert roles[meeting.FOR].point[0] < roles[hall.PRAECO].point[0]
    assert roles[meeting.AGAINST].point[0] > roles[hall.PRAECO].point[0]


def test_the_hall_is_no_taller_than_wide():
    # The old hall was 2.25 times its radius tall (944 px on a wide page).
    for counts in HALLS:
        assert hall.amphitheatre(counts).height < 0.62


def test_a_click_finds_its_seat_or_wedge():
    layout = hall.amphitheatre([6, 9])
    target = next(s for s in layout.seats if s.group == 1 and s.seat == 4)
    x, y = target.point
    assert hall.seat_at(layout, x, y) == target
    assert hall.group_at(layout, x, y) == 1
    # Between two seats of a wedge: no seat, but the wedge.
    one, two = sorted(
        (s for s in layout.seats if s.group == 0), key=lambda s: s.point[0]
    )[:2]
    middle = ((one.point[0] + two.point[0]) / 2, (one.point[1] + two.point[1]) / 2)
    if hall.seat_at(layout, *middle) is None:
        assert hall.group_at(layout, *middle) == 0
    # Far from every seat (the floor): nothing.
    praeco = next(f for f in layout.figures if f.role == hall.PRAECO)
    assert hall.seat_at(layout, *praeco.point) is None
    assert hall.group_at(layout, *praeco.point) is None


def test_the_floor_names_the_praeco_and_the_cases_speakers():
    saga = everything_saga()
    rhine = _held(saga)
    case = rhine.cases[0]
    case.prosecutor = "Severinus"
    floor = {s.role: s for s in hall.speakers(saga, rhine, rhine.meeting, case)}
    assert floor[hall.PRAECO].name == "Severinus"
    assert floor[hall.PRAECO].words == ""
    # A charge is prosecuted and defended; a motion is spoken for and against.
    assert case.kind != "motion"
    assert floor[meeting.FOR].words == "prosecutes"
    assert floor[meeting.AGAINST].words == "defends"
    # A speaker who is a magus of the saga shows their House.
    severinus = next(c for c in saga.characters if c.name == "Severinus")
    assert floor[meeting.FOR].name == "Severinus"
    assert floor[meeting.FOR].house_id == severinus.hermetic.house
    # No placeholder: the defence is whoever the hearing would name.
    assert floor[meeting.AGAINST].name not in ("", "None", "Its speaker")
    # With no case in hand, only the Praeco is on the floor.
    alone = hall.speakers(saga, rhine, rhine.meeting, None)
    assert [s.role for s in alone] == [hall.PRAECO]


def test_a_motion_no_magus_present_can_speak_for_still_has_its_floor(
    monkeypatch: pytest.MonkeyPatch,
):
    saga = everything_saga()
    rhine = _held(saga)
    case = rhine.cases[0]
    case.kind, case.prosecutor, case.brought_by = "motion", "", ""
    monkeypatch.setattr(meeting, "magi_present", lambda *_a: [])
    assert meeting.default_speaker(saga, rhine, rhine.meeting, case, meeting.FOR) == ""
    floor = {s.role: s for s in hall.speakers(saga, rhine, rhine.meeting, case)}
    assert floor[meeting.FOR].name == "No one yet"
    # A motion's speakers speak for it and against it.
    assert floor[meeting.FOR].words == "speaks for"
    assert floor[meeting.AGAINST].words == "speaks against"


def test_the_tally_words_and_majority():
    assert hall.majority(131) == 66
    assert hall.majority(130) == 66
    assert hall.majority(1) == 1
    # Half the hall and one more wins whatever the undecided do.
    assert hall.tally_words((32, 51, 48)) == "48 undecided · 66 wins outright"
    assert hall.tally_words((3, 0, 0)) == "none undecided · 2 wins outright"


def test_a_wedge_and_a_seat_say_who_sits_there():
    saga = everything_saga()
    rhine = _held(saga)
    case = rhine.cases[0]
    benches = hall.benches(saga, rhine, rhine.meeting, case)
    keep = benches[0]
    card = hall.bench_card(keep)
    assert card.title == "Keep"
    votes = len(keep.seats)
    assert card.subtitle == f"{votes} vote{'' if votes == 1 else 's'}"
    yes = sum(s.side == meeting.FOR for s in keep.seats)
    assert ("For", str(yes)) in card.facts
    assert [label for label, _value in card.facts] == ["For", "Against", "Undecided"]
    seat = keep.seats[0]
    shown = hall.seat_card(keep, seat)
    assert shown.title == seat.who
    assert shown.subtitle == "Keep"
    # Votes are counted by covenant: a seat is one of its covenant's votes
    # that way, not a vote its magus is known to have cast.
    alike = sum(s.side == seat.side for s in keep.seats)
    assert ("Vote", f"{hall.SIDE_WORDS[seat.side]}, one of {alike}") in shown.facts
    assert isinstance(shown.facts, tuple)
    proxy = next(s for b in benches for s in b.seats if s.proxy)
    owner = next(b for b in benches if proxy in b.seats)
    assert ("Sits as", "A proxy") in hall.seat_card(owner, proxy).facts
    # A covenant not yet called has no vote to show.
    waiting = hall.benches(saga, rhine, rhine.meeting, case, called=0)[0]
    assert ("Vote", "Not yet called") in hall.seat_card(waiting, waiting.seats[0]).facts


def test_the_opening_card():
    assert hall.roman(1228) == "MCCXXVIII"
    assert hall.roman(1194) == "MCXCIV"
    saga = everything_saga()
    keep = saga.covenant("cov1")
    assert keep is not None
    keep.arms = Arms("Azure", charge="Tower").to_dict()
    rhine = _held(saga)
    card = hall.opening_card(saga, rhine)
    assert card.anno == "Anno Domini MCCXXVIII"
    assert card.title == "The Rhine Tribunal"
    assert card.opened == "is opened at Durenmar"
    assert [name for name, _arms in card.arms] == ["Keep"]
    assert card.numbers.startswith("2 covenants · ")
    assert card.numbers.endswith("Severinus presiding")


def test_the_desktop_draws_the_hall_and_plays_the_opening_card():
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QWidget

    from ars_magica_manager.gui.hall import GrandHall, OpeningCard
    from ars_magica_manager.gui.themes import PALETTES

    app = QApplication.instance() or QApplication([])
    saga = everything_saga()
    rhine = _held(saga)
    drawn = GrandHall(saga, rhine, rhine.cases[0], PALETTES[0])
    drawn.resize(800, 560)
    assert not drawn.grab().isNull()
    drawn.call_the_vote()
    assert drawn.called == 0
    assert drawn.calling().startswith("Calling Keep")
    for _ in range(3):
        drawn._call_next()
    assert drawn.called is None and not drawn.timer.isActive()
    window = QWidget()
    window.resize(1000, 700)
    window.show()
    card = OpeningCard(window, hall.opening_card(saga, rhine), PALETTES[0])
    card.play()
    app.processEvents()
    assert card.isVisible() and card.geometry() == window.rect()
    card.close()
    assert not card.isVisible()


def test_closing_the_opening_card_opens_the_step_that_follows():
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QWidget

    from ars_magica_manager.gui.hall import OpeningCard
    from ars_magica_manager.gui.themes import PALETTES

    app = QApplication.instance() or QApplication([])
    saga = everything_saga()
    rhine = _held(saga)
    window = QWidget()
    window.resize(1000, 700)
    window.show()
    opened: list[str] = []
    card = OpeningCard(
        window,
        hall.opening_card(saga, rhine),
        PALETTES[0],
        lambda: opened.append("next"),
    )
    card.play()
    app.processEvents()
    assert opened == []
    card.close()
    for _ in range(5):
        app.processEvents()
    assert opened == ["next"]
