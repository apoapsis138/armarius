"""The roll call in the Hall: everyone answers by default, a magus can be
marked absent (and present again), the Presiding Quaesitor allows a
covenant's proxies unless ruled otherwise, and each change is kept in the
meeting's attendance, opening the meeting at its roll call. The quorum and
proxies are the Definitive Edition's (p. 22)."""

from __future__ import annotations

import copy

from support import everything_saga

from ars_magica_manager import hall, meeting, tribunals, world
from ars_magica_manager.commands import Act, Form, Refuse
from ars_magica_manager.models import Saga, Tribunal
from ars_magica_manager.tribunal_packages import hibernia


def _rhine() -> tuple[Saga, Tribunal]:
    saga = everything_saga()
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    return saga, rhine


def _seats(saga: Saga, rhine: Tribunal) -> list[hall.Seat]:
    record = meeting.record(saga, rhine)
    return [s for b in hall.benches(saga, rhine, record, None) for s in b.seats]


def test_everyone_is_present_before_the_roll_is_called():
    saga, rhine = _rhine()
    assert rhine.meeting is None
    assert meeting.at_roll_call(rhine)
    record = meeting.record(saga, rhine)
    for covenant in tribunals.covenants_of(saga, rhine):
        magi = world.covenant_magi(saga, covenant)
        assert meeting.named_present(saga, record, covenant) == magi
    assert all(seat.out == "" for seat in _seats(saga, rhine))


def test_marking_a_magus_absent_keeps_their_seat_out_of_the_vote():
    saga, rhine = _rhine()
    keep = saga.covenant("cov1")
    assert keep is not None
    magus = world.covenant_magi(saga, keep)[0]
    votes = meeting.hall(saga, rhine, meeting.record(saga, rhine))[0]
    meeting.mark_absent(saga, rhine, keep, magus.id)
    # The meeting opens at its roll call, which is still in hand.
    assert rhine.meeting is not None
    assert meeting.at_roll_call(rhine)
    assert magus not in meeting.named_present(saga, rhine.meeting, keep)
    assert meeting.hall(saga, rhine, rhine.meeting)[0] == votes - 1
    gone = [s for s in _seats(saga, rhine) if s.magus_id == magus.id]
    assert [s.out for s in gone] == [meeting.ABSENT]
    # The seat still shows, and a second click marks them present again.
    meeting.mark_absent(saga, rhine, keep, magus.id, absent=False)
    assert magus in meeting.named_present(saga, rhine.meeting, keep)
    assert meeting.hall(saga, rhine, rhine.meeting)[0] == votes


def test_an_unnamed_magus_marked_absent_leaves_one_fewer_in_person():
    saga, rhine = _rhine()
    sketch = saga.covenant("cov_sketch")
    assert sketch is not None and sketch.unnamed_magi > 0
    record = meeting.record(saga, rhine)
    before = meeting.in_person(saga, record, sketch)
    meeting.mark_absent(saga, rhine, sketch, "")
    assert rhine.meeting is not None
    assert meeting.in_person(saga, rhine.meeting, sketch) == before - 1
    assert meeting.absent(saga, rhine.meeting, sketch) == 1
    meeting.mark_absent(saga, rhine, sketch, "", absent=False)
    assert meeting.in_person(saga, rhine.meeting, sketch) == before


def test_the_quaesitor_allows_proxies_unless_ruled_otherwise():
    saga, rhine = _rhine()
    keep = saga.covenant("cov1")
    assert keep is not None
    meeting.set_proxies(saga, rhine, keep, 2)
    assert rhine.meeting is not None
    assert meeting.ruling(rhine.meeting, keep) == meeting.ALLOWED
    assert meeting.present(saga, rhine, rhine.meeting, keep)[1] == 2
    meeting.set_ruling(saga, rhine, keep, meeting.SET_ASIDE)
    assert meeting.present(saga, rhine, rhine.meeting, keep)[1] == 0
    keep_seats = hall.benches(saga, rhine, rhine.meeting, None)[0].seats
    proxies = [s for s in keep_seats if s.proxy]
    # Proxies set aside still show in the hall, out of the vote.
    assert len(proxies) == 2
    assert {s.out for s in proxies} == {meeting.PROXY_SET_ASIDE}


def test_a_proxy_count_never_goes_below_none():
    saga, rhine = _rhine()
    keep = saga.covenant("cov1")
    assert keep is not None
    meeting.set_proxies(saga, rhine, keep, -3)
    assert rhine.meeting is not None
    assert meeting.carried(rhine, rhine.meeting, keep) == 0


def test_a_covenant_without_its_cathach_sits_out_of_the_vote():
    saga, rhine = _rhine()
    rhine.package = hibernia.KEY
    keep = saga.covenant("cov1")
    assert keep is not None
    meeting.set_shows(saga, rhine, keep, False)
    assert rhine.meeting is not None
    assert meeting.present(saga, rhine, rhine.meeting, keep) == (0, 0)
    seats = hall.benches(saga, rhine, rhine.meeting, None)[0].seats
    assert seats and all(s.out for s in seats)
    meeting.set_shows(saga, rhine, keep, True)
    assert meeting.shows(saga, rhine, rhine.meeting, keep)


def test_the_roll_can_be_changed_in_the_hall_only_while_it_is_called():
    saga, rhine = _rhine()
    assert isinstance(meeting.at_the_roll(rhine, lambda: None), Act)
    _hold_next(saga, rhine)
    assert not meeting.at_roll_call(rhine)
    assert isinstance(meeting.at_the_roll(rhine, lambda: None), Refuse)


def _hold_next(saga: Saga, rhine: Tribunal) -> None:
    form = meeting.hold(saga, rhine)
    assert isinstance(form, Form)
    form.apply({f.key: f.value for f in form.fields() if f.kind != "info"})


def test_the_case_in_hand_is_the_one_being_heard():
    saga, rhine = _rhine()
    assert meeting.case_in_hand(rhine) is None
    assert meeting.in_hand_row(rhine) == 0
    _hold_next(saga, rhine)  # the roll call
    assert meeting.case_in_hand(rhine) is None
    assert meeting.in_hand_row(rhine) == 1
    while meeting.case_in_hand(rhine) is None:
        _hold_next(saga, rhine)
    assert rhine.meeting is not None
    step = meeting.current(rhine, rhine.meeting)
    assert isinstance(step, meeting.Hearing)
    assert meeting.case_in_hand(rhine) is step.case


def test_an_officer_marked_absent_shows_so_on_the_floor():
    saga, rhine = _rhine()
    keep = saga.covenant("cov1")
    assert keep is not None
    praeco = world.covenant_magi(saga, keep)[0]
    rhine.praeco_id = praeco.id
    assert meeting.home_in_roll(saga, rhine, praeco.id) is keep

    def floor() -> hall.Speaker:
        record = meeting.record(saga, rhine)
        found = {s.role: s for s in hall.speakers(saga, rhine, record, None)}
        return found[hall.PRAECO]

    assert (floor().magus_id, floor().out) == (praeco.id, "")
    meeting.mark_absent(saga, rhine, keep, praeco.id)
    assert floor().out == meeting.ABSENT
    meeting.mark_absent(saga, rhine, keep, praeco.id, absent=False)
    assert floor().out == ""
    # An officer from beyond the Tribunal's roll answers no roll here.
    assert meeting.home_in_roll(saga, rhine, "") is None


def _sketch_bench(saga: Saga, rhine: Tribunal) -> hall.Bench:
    record = meeting.record(saga, rhine)
    return next(
        b
        for b in hall.benches(saga, rhine, record, None)
        if b.covenant.id == "cov_sketch"
    )


def test_a_seat_clicked_at_the_roll_call_says_who_goes_or_comes_back():
    saga, rhine = _rhine()
    bench = _sketch_bench(saga, rhine)
    unnamed = [i for i, s in enumerate(bench.seats) if not s.magus_id and not s.proxy]
    assert len(unnamed) >= 2
    # Unnamed magi are alike: whichever is clicked, the last present goes.
    assert hall.marking(bench, bench.seats[unnamed[0]]) == (True, unnamed[-1])
    sketch = saga.covenant("cov_sketch")
    assert sketch is not None
    meeting.mark_absent(saga, rhine, sketch, "")
    bench = _sketch_bench(saga, rhine)
    assert bench.seats[unnamed[-1]].out == meeting.ABSENT
    # And the first away comes back, whichever is clicked.
    assert hall.marking(bench, bench.seats[unnamed[0]]) == (True, unnamed[-2])
    assert hall.marking(bench, bench.seats[unnamed[-1]]) == (False, unnamed[-1])
    # A named magus is their own seat.
    keep = hall.benches(saga, rhine, meeting.record(saga, rhine), None)[0]
    named = next(s for s in keep.seats if s.magus_id)
    assert hall.marking(keep, named) == (True, None)


def test_the_votes_edit_holds_the_roll_call_until_it_is_held():
    saga, rhine = _rhine()
    keep = saga.covenant("cov1")
    assert keep is not None
    # A seat clicked in the Hall opens the meeting at its roll call.
    meeting.mark_absent(saga, rhine, keep, world.covenant_magi(saga, keep)[0].id)
    assert rhine.meeting is not None
    form = meeting.vote_ops(saga, rhine).edit(0)
    assert isinstance(form, Form)
    assert "The roll call" in form.title
    assert "The vote" not in form.title


def test_a_case_settled_at_its_hearing_is_not_the_one_put_to_the_vote():
    saga, rhine = _rhine()
    _hold_next(saga, rhine)  # the roll call
    assert rhine.meeting is not None
    first = meeting.vote_case(saga, rhine)
    assert first is not None
    rhine.meeting.setdefault("debates", {})[first.id] = {"settled": True}
    shown = meeting.vote_case(saga, rhine)
    assert shown is not first
    # Edit holds the vote on a case that has one, or else the step in hand.
    form = meeting.vote_ops(saga, rhine).edit(0)
    assert isinstance(form, Form)
    if shown is not None:
        assert shown.title in form.title


def _older_save(saga: Saga, rhine: Tribunal):
    """Keep, its one magus joined by the Praeco and none unnamed, in a
    meeting an older save kept only the count absent of (one)."""
    covenant = saga.covenant("cov1")
    assert covenant is not None
    praeco = copy.deepcopy(world.covenant_magi(saga, covenant)[0])
    praeco.id, praeco.name = "praeco", "Praeco of the Rhine"
    saga.characters.append(praeco)
    covenant.unnamed_magi = 0
    rhine.praeco_id = praeco.id
    rhine.meeting = meeting.record(saga, rhine)
    rhine.meeting["attendance"] = {covenant.id: {"absent": 1}}
    return covenant


def test_an_older_saves_absent_count_takes_a_voting_seat():
    saga, rhine = _rhine()
    covenant = _older_save(saga, rhine)
    assert rhine.meeting is not None
    bench = next(
        b
        for b in hall.benches(saga, rhine, rhine.meeting, None)
        if b.covenant is covenant
    )
    magi, _ = meeting.present(saga, rhine, rhine.meeting, covenant)
    assert len(hall.votes_in(bench)) == magi
    assert [s.out for s in bench.seats].count(meeting.ABSENT) == 1


def test_a_change_in_the_hall_keeps_an_older_saves_absent_magus_absent():
    saga, rhine = _rhine()
    covenant = _older_save(saga, rhine)
    assert rhine.meeting is not None
    # The absent count comes off the magi who vote, the last first.
    gone = world.covenant_magi(saga, covenant)[-2]
    meeting.set_proxies(saga, rhine, covenant, 1)
    entry = rhine.meeting["attendance"][covenant.id]
    assert entry["unnamed"] == 0
    assert gone.id not in entry["present"]
    # Clicked, the absent magus is present again.
    meeting.mark_absent(saga, rhine, covenant, gone.id, absent=False)
    assert gone in meeting.named_present(saga, rhine.meeting, covenant)


def test_the_roll_call_caption_counts_the_hall_so_far():
    saga, rhine = _rhine()
    benches = hall.benches(saga, rhine, meeting.record(saga, rhine), None)
    # Keep has one magus, who casts its one vote.
    assert hall.roll_caption(benches, 0) == (
        "Keep answers",
        "1 magus in person · 1 sigil in the hall so far",
    )
    last = len(benches) - 1
    answers, every = hall.roll_caption(benches, last)
    assert answers == f"{benches[last].covenant.name} answers"
    total = sum(1 for b in benches for s in b.seats if not s.out)
    assert total > 1
    # Both counts run on: every covenant's magi in person so far.
    magi = sum(b.in_person for b in benches)
    assert magi > benches[last].in_person
    assert every == (f"{magi} magi in person · {total} sigils in the hall so far")
