"""The storyguide's hand on the vote in hand (vote_fixes.py): a seat
flipped, a group's side or counts set at once, each bloc's stance with a
note, and a holder marked as betraying their directions; none once the
vote is held, nor by a player."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from support import everything_saga

from ars_magica_manager import meeting, viewing, vote_fixes
from ars_magica_manager.blocs import ABSTAIN, AGAINST, FOR, UNDECIDED
from ars_magica_manager.commands import Act, Choose, Form, PickerKind, Refuse
from ars_magica_manager.models import Bloc, Character, Player, Saga, Tribunal
from ars_magica_manager.sigil_casting import Cast
from ars_magica_manager.tribunal_proxies import FOR as DIRECT_FOR


@pytest.fixture(autouse=True)
def _storyguide() -> Iterator[None]:
    before = viewing.current()
    viewing.use(viewing.STORYGUIDE_VIEWER, None)
    yield
    viewing.use(before, None)


def _hold_next(saga: Saga, rhine: Tribunal) -> None:
    form = meeting.hold(saga, rhine)
    assert isinstance(form, Form)
    form.apply({f.key: f.value for f in form.fields() if f.kind != "info"})


def _in_hand() -> tuple[Saga, Tribunal]:
    saga = everything_saga()
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    while meeting.case_in_hand(rhine) is None:
        _hold_next(saga, rhine)
    return saga, rhine


def _casts(saga: Saga, rhine: Tribunal) -> list[tuple[str, list[Cast]]]:
    case = meeting.case_in_hand(rhine)
    assert case is not None and rhine.meeting is not None
    return [
        (voter.id, casts)
        for voter, _seats, casts in meeting.seat_casts(saga, rhine, rhine.meeting, case)
    ]


def _run(command: Any) -> Any:
    assert isinstance(command, Act), command
    return command.apply()


def test_nothing_is_fixed_with_no_case_in_hand():
    saga = everything_saga()
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    assert vote_fixes.why_not(saga, rhine) == vote_fixes.NOT_IN_HAND
    assert isinstance(vote_fixes.counts_form(saga, rhine, 0), Refuse)


def test_a_seat_clicked_again_turns_the_other_way_and_stays_chosen():
    saga, rhine = _in_hand()
    _voter, casts = _casts(saga, rhine)[0]
    first = casts[0]
    kept: list[str] = []
    _run(vote_fixes.flip(saga, rhine, first, lambda: kept.append("chosen")))
    after = next(c for c in _casts(saga, rhine)[0][1] if c.key == first.key)
    assert after.side == vote_fixes.flipped(first.side)
    assert after.why == "set by hand" and kept == ["chosen"]
    assert vote_fixes.flipped(FOR) == AGAINST
    assert vote_fixes.flipped(UNDECIDED) == FOR


def test_a_wedge_s_menu_sets_every_seat_and_as_cast_clears_them():
    saga, rhine = _in_hand()
    voter_id, casts = _casts(saga, rhine)[0]
    group = saga.covenant(voter_id)
    assert group is not None
    menu = vote_fixes.wedge_menu(saga, rhine, group, casts)
    assert isinstance(menu, Choose) and menu.kind is PickerKind.MENU
    assert [c.label for c in menu.choices()] == [
        FOR,
        AGAINST,
        ABSTAIN,
        UNDECIDED,
        vote_fixes.AS_CAST,
    ]
    menu.apply(ABSTAIN)
    assert {c.side for c in _casts(saga, rhine)[0][1]} == {ABSTAIN}
    menu.apply("")
    assert rhine.meeting is not None and "fixes" not in rhine.meeting
    assert [c.side for c in _casts(saga, rhine)[0][1]] == [c.side for c in casts]


def test_counts_are_set_in_the_order_of_the_seats_and_must_add_up():
    saga, rhine = _in_hand()
    _voter, casts = _casts(saga, rhine)[1]
    form = vote_fixes.counts_form(saga, rhine, 1)
    assert isinstance(form, Form) and form.validate is not None
    total = len(casts)
    assert total == 3
    wrong = {"for": total, "against": 1, "abstain": 0, "undecided": 0}
    assert form.validate(wrong)
    assert form.validate(
        {"for": -1, "against": total + 1, "abstain": 0, "undecided": 0}
    )
    right = {"for": 1, "against": total - 1, "abstain": 0, "undecided": 0}
    assert form.validate(right) is None
    form.apply(right)
    sides = [c.side for c in _casts(saga, rhine)[1][1]]
    assert sides == [FOR] + [AGAINST] * (total - 1)
    assert isinstance(vote_fixes.counts_form(saga, rhine, None), Refuse)


def test_bloc_stances_and_their_notes_are_the_storyguide_s():
    saga, rhine = _in_hand()
    rhine.blocs.append(Bloc("The Alliance", covenants=["cov1"], id="al"))
    form = vote_fixes.blocs_form(saga, rhine)
    assert isinstance(form, Form)
    keys = [f.key for f in form.fields()]
    assert "stance:al" in keys and "note:al" in keys
    form.apply({"stance:al": AGAINST, "note:al": " A debt to Arnhaven "})
    line = next(x for x in vote_fixes.asks_lines(saga, rhine) if "Alliance" in x)
    assert "The Alliance asks: Against" in line and "A debt to Arnhaven" in line
    assert rhine.meeting is not None
    case = meeting.case_in_hand(rhine)
    assert case is not None
    assert rhine.meeting.get("stance_notes") == {case.id: {"al": "A debt to Arnhaven"}}
    viewing.use(viewing.TABLE_VIEWER, None)
    assert not any("A debt" in x for x in vote_fixes.asks_lines(saga, rhine))


def test_once_the_vote_is_held_nothing_is_set_by_hand():
    saga, rhine = _in_hand()
    case = meeting.case_in_hand(rhine)
    assert case is not None and rhine.meeting is not None
    rhine.meeting.setdefault("votes", {})[case.id] = {"for": 1, "against": 0}
    assert vote_fixes.why_not(saga, rhine) == vote_fixes.HELD
    _voter, casts = _casts(saga, rhine)[0]
    assert isinstance(vote_fixes.flip(saga, rhine, casts[0]), Refuse)


def test_a_player_sets_nothing_by_hand():
    saga, rhine = _in_hand()
    player = Player(id="pia", name="Pia")
    saga.players.append(player)
    viewing.use(viewing.viewer_for(player), saga)
    assert vote_fixes.why_not(saga, rhine) == vote_fixes.NOT_YOURS
    assert isinstance(vote_fixes.set_betrayal(saga, rhine, "m", True), Refuse)


def test_the_storyguide_marks_a_directed_holder_a_betrayer():
    saga, rhine = _in_hand()
    case = meeting.case_in_hand(rhine)
    assert case is not None and rhine.meeting is not None
    holder = saga.character("mag1")
    assert holder is not None
    owner = Character(id="mag2", name="Bertha", type="magus", covenant_id="cov1")
    saga.characters.append(owner)
    owner.hermetic.sigil_holder = holder.id
    owner.hermetic.proxy_directions = {case.id: DIRECT_FOR}
    cast = _held_cast(saga, rhine, owner)
    assert cast.side == FOR and vote_fixes.may_betray(saga, rhine, cast)
    _run(vote_fixes.set_betrayal(saga, rhine, owner.id, True))
    assert vote_fixes.betrays(rhine, owner.id)
    assert _held_cast(saga, rhine, owner).side == AGAINST
    _run(vote_fixes.set_betrayal(saga, rhine, owner.id, False))
    assert "betray" not in rhine.meeting
    assert not vote_fixes.may_betray(saga, rhine, _own_cast(saga, rhine, holder))


def _held_cast(saga: Saga, rhine: Tribunal, owner: Character) -> Cast:
    return next(
        c for _v, casts in _casts(saga, rhine) for c in casts if c.owner_id == owner.id
    )


def _own_cast(saga: Saga, rhine: Tribunal, magus: Character) -> Cast:
    return next(
        c for _v, casts in _casts(saga, rhine) for c in casts if c.key == magus.id
    )
