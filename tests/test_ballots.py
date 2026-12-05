"""Secret ballots and "name one" ballots: the count each Tribunal's
customs make of the sherds (the Alps' quarter, Sanctuary of Ice p. 12;
the Theban "no one" and re-run on a tie, The Sundered Eagle p. 34), the
Alps' ostracism held at the meeting, and what a secret ballot shows."""

from __future__ import annotations

import json
from dataclasses import asdict

from support import everything_saga

from ars_magica_manager import (
    ballots,
    hall,
    meeting,
    storage,
    tribunal_packages,
    viewing,
)
from ars_magica_manager.commands import Form
from ars_magica_manager.forms import tribunal as tribunal_forms
from ars_magica_manager.models import Saga, Tribunal
from ars_magica_manager.seat_view import seat_view
from ars_magica_manager.tribunal_packages import alps, theban

ALPS = alps.ALPS.name_one
THEBAN = theban.THEBAN.name_one


# -- the count --


def test_the_alps_exile_the_most_named_only_if_one_sherd_in_four_names_them():
    assert ALPS is not None
    # 11 of 41 sherds: 44 is at least 41, so a quarter named them.
    counted = ballots.count(ALPS, {"a": 11, "b": 3}, blanks=27)
    assert (counted.exiled, counted.cast) == ("a", 41)
    # 10 of 41 is short of a quarter: no one goes.
    counted = ballots.count(ALPS, {"a": 10, "b": 3}, blanks=28)
    assert counted.exiled is None and counted.tied == ()
    assert "one in four" in counted.why


def test_blank_sherds_count_among_those_cast():
    assert ALPS is not None
    # The same piles: with no blanks a quarter names "a", with blanks not.
    assert ballots.count(ALPS, {"a": 5, "b": 4}, blanks=0).exiled == "a"
    assert ballots.count(ALPS, {"a": 5, "b": 4}, blanks=12).exiled is None


def test_an_alps_tie_exiles_no_one():
    # Sanctuary of Ice names only "the magus with the largest pile": with
    # two, no one is exiled, and the ballot isn't run again.
    assert ALPS is not None
    counted = ballots.count(ALPS, {"a": 12, "b": 12}, blanks=6)
    assert counted.exiled is None and counted.tied == ()


def test_a_theban_tie_is_voted_again_between_those_tied():
    assert THEBAN is not None
    counted = ballots.count(THEBAN, {"a": 5, "b": 5, "c": 1}, blanks=2)
    assert counted.exiled is None and counted.tied == ("a", "b")
    # "No one" tied with a name is voted again with it.
    counted = ballots.count(THEBAN, {"a": 4, "b": 2}, blanks=4)
    assert counted.tied == ("a", ballots.NO_ONE)


def test_no_one_on_most_theban_sherds_ostracises_no_one():
    assert THEBAN is not None
    counted = ballots.count(THEBAN, {"a": 3}, blanks=5)
    assert counted.exiled is None and counted.tied == ()
    # With no quarter to reach, the most names win.
    assert ballots.count(THEBAN, {"a": 3, "b": 2}, blanks=2).exiled == "a"


def test_a_count_with_no_sherds_names_no_one():
    assert THEBAN is not None
    counted = ballots.count(THEBAN, {}, blanks=0)
    assert (counted.exiled, counted.tied, counted.cast) == (None, (), 0)


def test_only_a_custom_tribunal_chooses_secret_ballots():
    saga = everything_saga()
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    rhine.secret_ballot = True
    # The Rhine's customs hold open votes, whatever the record says.
    assert not tribunal_packages.secret_ballot(rhine)
    rhine.package = "core"
    assert tribunal_packages.secret_ballot(rhine)
    rhine.secret_ballot = False
    assert not tribunal_packages.secret_ballot(rhine)
    assert Tribunal.from_dict({"id": "t", "name": "T"}).secret_ballot is False


def test_the_edit_form_offers_only_a_custom_tribunal_a_secret_ballot():
    saga = everything_saga()
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    rhine.package = "core"
    form = tribunal_forms.edit_tribunal_form(saga, rhine)
    (field,) = [f for f in form.fields() if f.key == "secret_ballot"]
    assert (field.kind, field.value) == ("check", False)
    assert field.show_if is not None
    assert field.show_if({"package": "core"})
    assert not field.show_if({"package": "rhine"})
    assert not field.show_if({"package": "theban"})
    form.apply({"secret_ballot": True})
    assert rhine.secret_ballot and tribunal_packages.secret_ballot(rhine)


# -- what a secret ballot shows --


def _secret_rhine(saga: Saga) -> Tribunal:
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    rhine.package = "core"
    rhine.secret_ballot = True
    opening = meeting.hold(saga, rhine)
    assert isinstance(opening, Form)
    opening.apply({f.key: f.value for f in opening.fields() if f.kind != "info"})
    return rhine


def test_a_secret_ballots_hall_shows_only_the_tally():
    saga = everything_saga()
    rhine = _secret_rhine(saga)
    case = rhine.cases[0]
    assert rhine.meeting is not None
    leaning = {"cov1": meeting.AGAINST, "cov_sketch": meeting.FOR}
    rhine.meeting.setdefault("votes", {})[case.id] = {"leanings": leaning}
    benches = hall.benches(saga, rhine, rhine.meeting, case)
    assert {s.side for b in benches for s in b.seats} == {meeting.UNDECIDED}
    assert all(s.cast is None for b in benches for s in b.seats)
    # Once counted, the tally is the count; no seat shows its side.
    rhine.meeting.setdefault("votes", {})[case.id] |= {
        "for": 7,
        "against": 4,
        "abstain": 1,
    }
    benches = hall.benches(saga, rhine, rhine.meeting, case)
    assert hall.shown_tally(rhine, rhine.meeting, case, benches) == (7, 4, 1)
    rhine.secret_ballot = False
    benches = hall.benches(saga, rhine, rhine.meeting, case)
    assert hall.shown_tally(rhine, rhine.meeting, case, benches) == hall.tally_so_far(
        benches
    )


def test_a_secret_ballots_vote_table_shows_who_is_in_the_hall_not_their_sides():
    saga = everything_saga()
    rhine = _secret_rhine(saga)
    assert meeting.vote_case(saga, rhine) is not None
    grid = meeting.vote_grid(saga, rhine, tally_row=True)
    assert grid.columns == meeting.vote_grid(saga, Tribunal(id="t", name="T")).columns
    assert not any(row[0] == "Tally" for row in grid.rows)
    rhine.secret_ballot = False
    assert len(meeting.vote_grid(saga, rhine).columns) > len(grid.columns)


def _with_casts(tribunal: Tribunal) -> None:
    tribunal.meeting = {
        "votes": {
            "case": {
                "leanings": {"leak-leaning": "For"},
                "for": 7,
                "against": 4,
                "abstain": 1,
                "tie": "",
                "casts": {"leak-cast": "For"},
                "swayed": ["leak-swayed"],
            }
        },
        "fixes": {"case": {"leak-fix": "For"}},
    }


SECRET_CASTS = ("leak-leaning", "leak-cast", "leak-swayed", "leak-fix")


def _text(saga: Saga) -> str:
    return json.dumps(asdict(saga))


def test_a_secret_ballots_casts_reach_no_seat_only_its_counts():
    saga = everything_saga()
    rhine = saga.tribunals[0]
    rhine.package, rhine.secret_ballot = "core", True
    _with_casts(rhine)
    copy = seat_view(saga, viewing.TABLE_VIEWER)
    text = _text(copy)
    assert not [word for word in SECRET_CASTS if word in text]
    seen = copy.tribunals[0].meeting
    assert seen is not None
    assert {
        k: seen.get("votes", {})["case"][k] for k in ("for", "against", "abstain")
    } == {
        "for": 7,
        "against": 4,
        "abstain": 1,
    }
    # The host's own record keeps them, and an open vote's reach the seats.
    assert all(word in _text(saga) for word in SECRET_CASTS)
    rhine.secret_ballot = False
    assert all(
        word in _text(seat_view(saga, viewing.TABLE_VIEWER)) for word in SECRET_CASTS
    )


# -- the Alps' ostracism at the meeting --


def _values(form: Form, **changes: object) -> dict[str, object]:
    values = {f.key: f.value for f in form.fields() if f.kind != "info"}
    values.update(changes)
    return values


def _alps(saga: Saga) -> Tribunal:
    found = saga.tribunal("alps")
    assert found is not None
    form = meeting.hold(saga, found)
    assert isinstance(form, Form)
    form.apply(_values(form))
    return found


def _ostracism(tribunal: Tribunal) -> meeting.Step:
    assert tribunal.meeting is not None
    return next(
        s for s in meeting.steps(tribunal, tribunal.meeting) if s.key == "ostracism"
    )


def _count(saga: Saga, tribunal: Tribunal, **changes: object) -> str | None:
    form = meeting.step_form(saga, tribunal, _ostracism(tribunal))
    values = _values(form, **changes)
    assert form.validate is not None
    problem = form.validate(values)
    if problem is None:
        form.apply(values)
    return problem


def test_the_alps_ostracism_is_the_meetings_first_business():
    saga = everything_saga()
    alps_ = _alps(saga)
    assert alps_.meeting is not None
    keys = [s.key for s in meeting.steps(alps_, alps_.meeting)]
    assert keys.index("opening") + 1 == keys.index("ostracism")


def test_the_alps_ostracism_counts_the_sherds_and_exiles_the_most_named():
    saga = everything_saga()
    alps_ = _alps(saga)
    assert alps_.meeting is not None
    before = len(alps.ostracised(alps_))
    magus = next(c for c in saga.characters if c.type == "magus")
    assert _count(saga, alps_, named=magus.id, sherds=11, next=3, cast=41) is None
    entry = alps.ostracised(alps_)[-1]
    year = int(alps_.meeting.get("year") or saga.current_year)
    assert (entry["character_id"], entry["sherds"], entry["voters"]) == (
        magus.id,
        11,
        41,
    )
    assert alps.until(entry) == year + alps.EXILE_YEARS
    words, _margin = _ostracism(alps_).minutes(saga, alps_, alps_.meeting)
    assert "11 of 41 sherds" in words and magus.name in words
    # Counted again short of a quarter, the exile is undone.
    assert _count(saga, alps_, named=magus.id, sherds=10, next=3, cast=41) is None
    assert len(alps.ostracised(alps_)) == before
    words, _margin = _ostracism(alps_).minutes(saga, alps_, alps_.meeting)
    assert "no one was ostracised" in words


def test_an_alps_ostracism_counted_again_after_its_exile_is_edited_exiles_once():
    saga = everything_saga()
    alps_ = _alps(saga)
    before = len(alps.ostracised(alps_))
    magus = next(c for c in saga.characters if c.type == "magus")
    assert _count(saga, alps_, named=magus.id, sherds=11, next=3, cast=41) is None
    alps.ostracised(alps_)[-1]["why"] = "Edited on the Ostracism list"
    assert _count(saga, alps_, named=magus.id, sherds=11, next=3, cast=41) is None
    assert len(alps.ostracised(alps_)) == before + 1


def test_the_alps_ostracism_names_only_the_tribunals_magi():
    saga = everything_saga()
    alps_ = _alps(saga)
    covenant = saga.covenants[0]
    covenant.tribunal_id = alps_.id
    ours = {
        c.id
        for c in saga.characters
        if c.type == "magus" and c.covenant_id == covenant.id
    }
    assert ours
    named = next(
        f
        for f in _ostracism(alps_).fields(saga, alps_, alps_.meeting or {})
        if f.key == "named"
    )
    assert {value for _label, value in named.options or []} == ours


def test_an_alps_meeting_saved_before_the_ostracism_goes_on_where_it_stood():
    saga = everything_saga()
    alps_ = _alps(saga)
    assert alps_.meeting is not None
    later = [s.key for s in meeting.steps(alps_, alps_.meeting)][3]
    alps_.meeting["done"] = ["attendance", "opening", later]
    storage.save_saga(saga)
    loaded = storage.load_saga(saga.id).tribunal("alps")
    assert loaded is not None and loaded.meeting is not None
    assert meeting.current(loaded, loaded.meeting).key not in ("ostracism", later)
    # One begun since holds it after the Opening.
    alps_.meeting["done"] = ["attendance", "opening"]
    storage.save_saga(saga)
    loaded = storage.load_saga(saga.id).tribunal("alps")
    assert loaded is not None and loaded.meeting is not None
    assert meeting.current(loaded, loaded.meeting).key == "ostracism"


def test_an_alps_tie_or_a_miscount_is_caught_on_the_form():
    saga = everything_saga()
    alps_ = _alps(saga)
    magus = next(c for c in saga.characters if c.type == "magus")
    step = _ostracism(alps_)
    assert alps_.meeting is not None
    live = step.live(
        saga,
        alps_,
        alps_.meeting,
        {"named": magus.id, "sherds": 12, "next": 12, "cast": 30},
    )
    assert "tie" in live.lower()
    assert _count(saga, alps_, named=magus.id, sherds=12, next=13, cast=30)
    assert _count(saga, alps_, named=magus.id, sherds=30, next=3, cast=30)
