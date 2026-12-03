"""A Remote seat's change to a Handout (ADR 0038): a Player writes their
own, changes one they were given Edits on, and Shares and deletes only
their own; what their seat never held survives the change."""

from __future__ import annotations

from dataclasses import asdict

import pytest
from test_seat_view import hidden_saga

from ars_magica_manager import handout_access, players, viewing
from ars_magica_manager.models import Handout, HandoutShow, Player, Saga
from ars_magica_manager.seat_changes import ChangeRefused, apply_change
from ars_magica_manager.seat_view import seat_view


def _saga() -> tuple[Saga, Player, Player]:
    """hidden_saga with Anna and Bo, the storyguide's letter Shared with
    both (Anna Reads, Bo Edits), and Anna's notes Shared with Bo."""
    saga = hidden_saga()
    players.add(saga, {"name": "Bo", "passcode": "another long passcode"})
    anna, bo = saga.players[-2], saga.players[-1]
    saga.handouts = [
        Handout(
            "letter",
            title="Letter",
            grants={anna.id: "reads", bo.id: "edits"},
            links=["neighbours:grove"],
            place_id="grove",
            place_name="The LEAK-UNKNOWN Grove",
        ),
        Handout("notes", title="Notes", owner=anna.id, grants={bo.id: "reads"}),
    ]
    return saga, anna, bo


def _seen(saga: Saga, player: Player, handout_id: str) -> dict:
    view = asdict(seat_view(saga, viewing.viewer_for(player, hosts=False)))
    return next(h for h in view["handouts"] if h["id"] == handout_id)


def test_a_player_writes_a_handout_of_their_own():
    saga, anna, _bo = _saga()
    new = asdict(Handout("diary", title="My diary", owner=anna.id, text="Day one."))
    done = apply_change(saga, anna, "handouts", "diary", None, new)
    assert done.saga.handouts[-1].owner == anna.id
    # Never one in another's name, nor the storyguide's.
    for owner in ("", "someone"):
        forged = {**new, "id": "forged", "owner": owner}
        with pytest.raises(ChangeRefused):
            apply_change(saga, anna, "handouts", "forged", None, forged)


def test_a_player_owns_at_most_so_many_handouts():
    saga, anna, _bo = _saga()
    saga.handouts += [
        Handout(f"h{n}", owner=anna.id) for n in range(handout_access.MOST_OWNED - 1)
    ]
    new = asdict(Handout("one-too-many", owner=anna.id))
    with pytest.raises(ChangeRefused, match="100"):
        apply_change(saga, anna, "handouts", "one-too-many", None, new)


def test_an_editor_changes_the_text_and_what_their_seat_lacked_survives():
    saga, anna, bo = _saga()
    before = _seen(saga, bo, "letter")
    assert before["grants"] == {bo.id: "edits"} and before["links"] == []
    after = {**before, "text": "Bo's addition."}
    done = apply_change(saga, bo, "handouts", "letter", before, after)
    letter = done.saga.handouts[0]
    assert letter.text == "Bo's addition."
    assert letter.grants == {anna.id: "reads", bo.id: "edits"}
    assert letter.links == ["neighbours:grove"]
    assert (letter.place_id, letter.place_name) == ("grove", "The LEAK-UNKNOWN Grove")


def test_what_a_show_made_of_it_stays_the_hosts_whatever_a_seat_sends():
    saga, anna, bo = _saga()
    letter = saga.handouts[0]
    letter.source = "neighbours:grove"
    letter.shows = [HandoutShow("s1", "2026-01-01", to=[anna.id, bo.id])]
    seen = _seen(saga, bo, "letter")
    forged = {**seen, "text": "Bo's addition.", "source": "", "shows": []}
    done = apply_change(saga, bo, "handouts", "letter", seen, forged)
    kept = done.saga.handouts[0]
    assert kept.text == "Bo's addition."
    assert kept.source == "neighbours:grove"
    assert [s.to for s in kept.shows] == [[anna.id, bo.id]]


def test_a_reader_or_editor_may_not_share_or_delete_it():
    saga, anna, bo = _saga()
    seen = _seen(saga, anna, "letter")
    with pytest.raises(ChangeRefused):
        apply_change(saga, anna, "handouts", "letter", seen, {**seen, "text": "x"})
    seen = _seen(saga, bo, "letter")
    with pytest.raises(ChangeRefused):
        apply_change(
            saga, bo, "handouts", "letter", seen, {**seen, "grants": {bo.id: "reads"}}
        )
    cy = players.add(saga, {"name": "Cy", "passcode": "a third long passcode"})
    with pytest.raises(ChangeRefused, match="owner Shares"):
        gives = {bo.id: "edits", cy.id: "reads"}
        apply_change(saga, bo, "handouts", "letter", seen, {**seen, "grants": gives})
    with pytest.raises(ChangeRefused):
        apply_change(saga, bo, "handouts", "letter", seen, None)


def test_the_owner_shares_and_deletes_their_own():
    saga, anna, bo = _saga()
    seen = _seen(saga, anna, "notes")
    shared = {**seen, "grants": {bo.id: "edits"}}
    done = apply_change(saga, anna, "handouts", "notes", seen, shared)
    assert done.saga.handouts[1].grants == {bo.id: "edits"}
    done = apply_change(done.saga, anna, "handouts", "notes", shared, None)
    assert [h.id for h in done.saga.handouts] == ["letter"]


def test_a_handout_the_player_cant_read_cant_be_changed():
    saga, _anna, bo = _saga()
    saga.handouts[1].grants = {}
    forged = asdict(saga.handouts[1]) | {"text": "Bo was here"}
    with pytest.raises(ChangeRefused):
        apply_change(saga, bo, "handouts", "notes", forged, forged)


def test_a_handout_of_the_wrong_shape_is_refused():
    saga, anna, _bo = _saga()
    seen = _seen(saga, anna, "notes")
    with pytest.raises(ChangeRefused, match="can read"):
        apply_change(saga, anna, "handouts", "notes", seen, {**seen, "grants": [1]})


def test_a_handout_from_a_seat_keeps_the_apps_own_stationery():
    saga, anna, _bo = _saga()
    seen = _seen(saga, anna, "notes")
    with pytest.raises(ChangeRefused):
        apply_change(
            saga, anna, "handouts", "notes", seen, {**seen, "stationery": "parchment"}
        )
