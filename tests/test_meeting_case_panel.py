"""One panel per case on the Meeting page: Roll the debate plays the
hearing's rounds with each side's own dice and its best tactics (HoH:
Societates pp. 90-92), as the round forms answered with their defaults
would; the debate's rows are its rounds; Hold the vote holds the vote
with the leanings as they stand, as the Vote form saved with its
defaults would; and holding a step stops at a case, which the panel
holds, instead of opening its form."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from support import everything_saga
from test_meeting_debate import ANA, BERO, _dice, _play, _record, _values

from ars_magica_manager import meeting
from ars_magica_manager.commands import (
    CANCELLED,
    Act,
    Confirm,
    Form,
    Question,
    Refuse,
    Then,
    drive,
)
from ars_magica_manager.models import Case, Character, Saga, Tribunal
from ars_magica_manager.sheets import tribunal as tribunal_sheet
from ars_magica_manager.tribunal_proxies import FOR as DIRECT_FOR

#: The faces each side's roll shows in a two-round debate: none hurt in
#: round one, a level each in round two (test_meeting_debate's
#: arithmetic, with the round panels' defaults).
TWO_ROUNDS = ((8, 5, 3), (2, 4, 6), (8, 5, 3), (2, 4, 6))


def _by_default(question: Question) -> Any:
    """The storyguide who takes every default: each round's tactics as
    the form has them, Next round after each, and the debate's end left
    there."""
    if isinstance(question, Confirm):
        return CANCELLED if question.yes_label == "Go on" else True
    assert isinstance(question, Form)
    if ", round " not in question.title:
        return CANCELLED
    return _values(question)


def _nothing_asked(question: Question) -> Any:
    raise AssertionError(f"Nothing should be asked: {question}")


def _to_the_hearing(saga: Saga) -> Tribunal:
    """The Rhine opened and each step before its first case held as it
    stands: the hearing in hand, and no form of its own opened."""
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    asked: list[str] = []

    def by_default(question: Question) -> Any:
        assert isinstance(question, Form)
        asked.append(question.title)
        return _values(question)

    _play(meeting.hold(saga, rhine), by_default)
    assert rhine.meeting is not None
    hearing = meeting.current(rhine, rhine.meeting)
    assert isinstance(hearing, meeting.Hearing)
    assert not any(hearing.title in title for title in asked)
    return rhine


def _heard(saga: Saga, **changes: Any) -> tuple[Tribunal, Case]:
    """The Rhine's first hearing in hand and saved between Ana and Bero
    (each debating as Middling), its debate begun and no round played."""
    rhine = _to_the_hearing(saga)
    assert rhine.meeting is not None
    hearing = meeting.current(rhine, rhine.meeting)
    assert isinstance(hearing, meeting.Hearing)
    form = meeting.step_form(saga, rhine, hearing)
    values = _values(form, **{"prosecutor": ANA, "defender": BERO, **changes})
    drive(form, lambda _question: values)
    return rhine, hearing.case


def _done(rhine: Tribunal) -> list[str]:
    assert rhine.meeting is not None
    return rhine.meeting.get("done", [])


def test_roll_the_debate_plays_it_as_the_round_forms_taken_by_default_do(
    monkeypatch: pytest.MonkeyPatch,
):
    by_forms = everything_saga()
    rhine, case = _heard(by_forms, rounds=2)
    _dice(monkeypatch, *TWO_ROUNDS)
    _play(meeting.next_round(by_forms, rhine), _by_default)
    expected = _record(rhine, case)

    rolled = everything_saga()
    rhine, case = _heard(rolled, rounds=2)
    _dice(monkeypatch, *TWO_ROUNDS)
    _play(meeting.roll_the_debate(rolled, rhine), _nothing_asked)
    found = _record(rhine, case)
    assert found["lines"] == expected["lines"]
    assert found["lost"] == expected["lost"]
    assert "progress" not in found
    assert f"case:{case.id}" in _done(rhine)


def test_roll_the_debate_ends_on_the_panel_not_the_vote_s_form(
    monkeypatch: pytest.MonkeyPatch,
):
    saga = everything_saga()
    rhine, _case = _heard(saga, rounds=2)
    _dice(monkeypatch, *TWO_ROUNDS)
    outcome = _play(meeting.roll_the_debate(saga, rhine), _nothing_asked)
    assert not isinstance(outcome, Then)
    assert rhine.meeting is not None
    assert isinstance(meeting.current(rhine, rhine.meeting), meeting.Vote)


def test_roll_the_debate_hands_on_a_step_or_ends(
    monkeypatch: pytest.MonkeyPatch,
):
    # The desktop runs a kept step's next one (Window.run): the last dice
    # end the run instead of keeping nothing to follow.
    saga = everything_saga()
    rhine, _case = _heard(saga, rounds=2)
    _dice(monkeypatch, *TWO_ROUNDS)
    _each_kept_step_has_one_to_follow(
        meeting.roll_the_debate(saga, rhine), _nothing_asked
    )


def test_end_debate_hands_on_a_step_or_ends(
    monkeypatch: pytest.MonkeyPatch,
):
    saga = everything_saga()
    rhine, _case = _heard(saga)
    _dice(monkeypatch, (8, 5, 3), (2, 4, 6))

    def end_after_one(question: Question) -> Any:
        if isinstance(question, Confirm) and question.yes_label == "Next round":
            return question.reply("End debate")
        return _by_default(question)

    _each_kept_step_has_one_to_follow(meeting.next_round(saga, rhine), end_after_one)


def _each_kept_step_has_one_to_follow(
    command: Any, answer: Callable[[Question], Any]
) -> None:
    outcome = drive(command, answer)
    while isinstance(outcome, Then):
        assert outcome.step is not None
        outcome = drive(outcome.step, answer)


def test_roll_the_debate_goes_on_from_a_debate_played_part_way(
    monkeypatch: pytest.MonkeyPatch,
):
    saga = everything_saga()
    rhine, case = _heard(saga, rounds=2)
    _dice(monkeypatch, *TWO_ROUNDS)

    def one_round(question: Question) -> Any:
        if isinstance(question, Confirm):
            return CANCELLED
        return _by_default(question)

    _play(meeting.next_round(saga, rhine), one_round)
    assert len(_record(rhine, case)["lines"]) == 2
    _each_kept_step_has_one_to_follow(
        meeting.roll_the_debate(saga, rhine), _nothing_asked
    )
    assert len(_record(rhine, case)["lines"]) == 4
    assert "progress" not in _record(rhine, case)


def test_roll_the_debate_hears_an_unsaved_hearing_as_its_form_stands(
    monkeypatch: pytest.MonkeyPatch,
):
    saga = everything_saga()
    rhine = _to_the_hearing(saga)
    assert rhine.meeting is not None
    hearing = meeting.current(rhine, rhine.meeting)
    assert isinstance(hearing, meeting.Hearing)
    defaults = _values(meeting.step_form(saga, rhine, hearing))
    _dice(monkeypatch, *([(5, 5, 5)] * 2 * meeting.debate.MAX_ROUNDS))
    step = meeting.roll_the_debate(saga, rhine)
    # Nothing is kept until it runs.
    assert meeting.debate_of(rhine.meeting, hearing.case) is None
    _play(step, _nothing_asked)
    record = _record(rhine, hearing.case)
    assert record["speakers"] == [defaults["prosecutor"], defaults["defender"]]
    assert record["rounds"] == defaults["rounds"]
    assert record["lines"] and "progress" not in record
    assert f"case:{hearing.case.id}" in _done(rhine)


def test_roll_the_debate_is_refused_with_no_hearing_in_hand():
    saga = everything_saga()
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    assert isinstance(meeting.roll_the_debate(saga, rhine), Refuse)


def test_rolled_for_me_each_side_s_dice_ask_nothing(monkeypatch: pytest.MonkeyPatch):
    saga = everything_saga()
    rhine, _case = _heard(saga, rounds=1)
    _dice(monkeypatch, (8, 5, 3), (2, 4, 6))
    assert isinstance(meeting.roll_the_debate(saga, rhine), Act)


def test_the_debate_s_rows_are_its_rounds_each_line_with_the_side_attacking(
    monkeypatch: pytest.MonkeyPatch,
):
    saga = everything_saga()
    rhine, case = _heard(saga, rounds=2)
    _dice(monkeypatch, *TWO_ROUNDS)
    _play(meeting.roll_the_debate(saga, rhine), _nothing_asked)
    assert rhine.meeting is not None
    rows = meeting.debate_rows(saga, rhine.meeting, case)
    lines = _record(rhine, case)["lines"]
    assert [(r.round, r.side) for r in rows] == [(1, 0), (1, 1), (2, 0), (2, 1)]
    assert [r.scored for r in rows] == [" level" in line for line in lines]
    assert [r.text for r in rows] == [line.split(": ", 1)[1] for line in lines]
    assert rows[0].text.startswith("Ana's ") and rows[1].text.startswith("Bero's ")


def _with_lines(saga: Saga, *lines: str) -> tuple[Tribunal, Case]:
    rhine, case = _heard(saga)
    _record(rhine, case)["lines"] = list(lines)
    return rhine, case


def test_a_hit_that_costs_no_levels_is_not_scored():
    saga = everything_saga()
    rhine, case = _with_lines(
        saga,
        "Round 1: Ana's Folk Ken (9) beats Bero's Charm (7): 0 levels lost.",
        "Round 1: Bero's Folk Ken (9) beats Ana's Charm (7): 1 level lost.",
    )
    assert rhine.meeting is not None
    rows = meeting.debate_rows(saga, rhine.meeting, case)
    assert [r.scored for r in rows] == [False, True]


def test_a_line_of_neither_speaker_s_name_has_no_side():
    # A speaker renamed since the debate: no side, so no pulse.
    saga = everything_saga()
    rhine, case = _with_lines(
        saga,
        "Round 1: Anna's Folk Ken (9) beats Bero's Charm (7): 1 level lost.",
        "Round 1: Bero's Folk Ken (2) fails against Anna's Charm (7).",
    )
    assert rhine.meeting is not None
    rows = meeting.debate_rows(saga, rhine.meeting, case)
    assert [r.side for r in rows] == [None, 1]


def test_a_row_s_side_is_the_speaker_attacking_not_who_spoke_first(
    monkeypatch: pytest.MonkeyPatch,
):
    # The higher Initiative attacks first: here the defence, so the
    # round's first line is the second side's.
    saga = everything_saga()
    rhine, case = _heard(saga, rounds=1)
    _dice(monkeypatch, (2, 4, 6), (8, 5, 3))
    _play(meeting.roll_the_debate(saga, rhine), _nothing_asked)
    assert rhine.meeting is not None
    rows = meeting.debate_rows(saga, rhine.meeting, case)
    assert rows[0].text.startswith("Bero's ")
    assert [r.side for r in rows] == [1, 0]


def test_the_debate_grid_numbers_each_round_once_and_sets_a_hit_in_bold(
    monkeypatch: pytest.MonkeyPatch,
):
    saga = everything_saga()
    rhine, case = _heard(saga, rounds=2)
    _dice(monkeypatch, *TWO_ROUNDS)
    _play(meeting.roll_the_debate(saga, rhine), _nothing_asked)
    assert rhine.meeting is not None
    rows = meeting.debate_rows(saga, rhine.meeting, case)
    grid = meeting.debate_grid(rows)
    assert [r[0] for r in grid.rows] == ["1", "", "2", ""]
    assert [r[1] for r in grid.rows] == [r.text for r in rows]
    # A hit is bold, not only coloured (DESIGN.md, "Colour vision").
    hits = {row for (row, _column), style in grid.styles.items() if style == "b"}
    assert hits == {i for i, r in enumerate(rows) if r.scored}


def test_the_outcome_is_the_debate_s_text_without_its_rounds(
    monkeypatch: pytest.MonkeyPatch,
):
    saga = everything_saga()
    rhine, case = _heard(saga, rounds=2)
    _dice(monkeypatch, *TWO_ROUNDS)
    _play(meeting.roll_the_debate(saga, rhine), _nothing_asked)
    assert rhine.meeting is not None
    outcome = meeting.debate_outcome(rhine.meeting, case)
    assert outcome.startswith("[$label]The debate:[/]")
    assert "Round " not in outcome
    whole = meeting.debate_text(rhine.meeting, case)
    assert whole.startswith(outcome) and "Round 2: " in whole


def test_a_line_of_no_round_is_a_row_of_its_own(monkeypatch: pytest.MonkeyPatch):
    saga = everything_saga()
    rhine, case = _heard(saga)
    _dice(monkeypatch, (8, 5, 3), (2, 4, 6))

    def end_after_one(question: Question) -> Any:
        if isinstance(question, Confirm) and question.yes_label == "Next round":
            return question.reply("End debate")
        return _by_default(question)

    _play(meeting.next_round(saga, rhine), end_after_one)
    assert rhine.meeting is not None
    last = meeting.debate_rows(saga, rhine.meeting, case)[-1]
    assert (last.round, last.side, last.scored) == (None, None, False)
    assert last.text == "The praeco ends the debate after round 1."


def test_no_debate_has_no_rows():
    saga = everything_saga()
    rhine = _to_the_hearing(saga)
    assert rhine.meeting is not None
    assert meeting.debate_rows(saga, rhine.meeting, rhine.cases[0]) == []


def _to_the_vote(saga: Saga, monkeypatch: pytest.MonkeyPatch) -> meeting.Vote:
    rhine, _case = _heard(saga, rounds=2)
    _dice(monkeypatch, *TWO_ROUNDS)
    _play(meeting.roll_the_debate(saga, rhine), _nothing_asked)
    assert rhine.meeting is not None
    vote = meeting.current(rhine, rhine.meeting)
    assert isinstance(vote, meeting.Vote)
    return vote


def _votes(saga: Saga) -> dict[str, Any]:
    rhine = saga.tribunal("rhine")
    assert rhine is not None and rhine.meeting is not None
    return rhine.meeting.get("votes", {})


def test_hold_the_vote_holds_it_as_the_vote_form_saved_as_it_stands_does(
    monkeypatch: pytest.MonkeyPatch,
):
    by_form = everything_saga()
    vote = _to_the_vote(by_form, monkeypatch)
    rhine = by_form.tribunal("rhine")
    assert rhine is not None
    form = meeting.step_form(by_form, rhine, vote)
    drive(form, lambda q: _values(q) if isinstance(q, Form) else CANCELLED)  # type: ignore[arg-type]
    expected = _votes(by_form)[vote.case.id]

    held = everything_saga()
    vote = _to_the_vote(held, monkeypatch)
    rhine = held.tribunal("rhine")
    assert rhine is not None
    _play(meeting.hold_the_vote(held, rhine), _nothing_asked)
    assert _votes(held)[vote.case.id] == expected
    assert vote.key in _done(rhine)


def _one_case_to_the_vote(monkeypatch: pytest.MonkeyPatch) -> tuple[Saga, Tribunal]:
    """The Rhine with only its first case, put to the vote: what follows
    is no case."""
    saga = everything_saga()
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    del rhine.cases[1:]
    _to_the_vote(saga, monkeypatch)
    return saga, rhine


def test_hold_the_vote_goes_on_to_the_next_step_as_the_vote_form_does(
    monkeypatch: pytest.MonkeyPatch,
):
    by_form, rhine = _one_case_to_the_vote(monkeypatch)
    assert rhine.meeting is not None
    form = meeting.step_form(by_form, rhine, meeting.current(rhine, rhine.meeting))
    expected = drive(form, lambda q: _values(q) if isinstance(q, Form) else CANCELLED)  # type: ignore[arg-type]
    assert isinstance(expected, Then) and isinstance(expected.step, Form)

    held, rhine = _one_case_to_the_vote(monkeypatch)
    following = drive(meeting.hold_the_vote(held, rhine), _nothing_asked)
    assert isinstance(following, Then) and isinstance(following.step, Form)
    assert following.step.title == expected.step.title


def test_hold_the_vote_offers_a_case_against_a_betrayed_proxy(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, rhine = _one_case_to_the_vote(monkeypatch)
    case = rhine.cases[0]
    owner = Character(id="mag2", name="Bertha", type="magus", covenant_id="cov1")
    owner.hermetic.sigil_holder = "mag1"
    owner.hermetic.proxy_directions = {case.id: DIRECT_FOR}
    saga.characters.append(owner)
    assert rhine.meeting is not None
    rhine.meeting["betray"] = {"mag2": [case.id]}
    held = meeting.hold_the_vote(saga, rhine)
    assert isinstance(held, Act)
    asked = held.apply()
    assert isinstance(asked, Then) and isinstance(asked.step, Confirm)
    assert asked.step.title == "A betrayed proxy"
    # Not now goes on to the step after, as the Vote form's Save does.
    following = asked.step.others[0].apply()
    assert isinstance(following, Then) and isinstance(following.step, Form)


def test_a_case_opened_for_a_betrayal_waits_for_the_next_tribunal(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, rhine = _one_case_to_the_vote(monkeypatch)
    case = rhine.cases[0]
    owner = Character(id="mag2", name="Bertha", type="magus", covenant_id="cov1")
    owner.hermetic.sigil_holder = "mag1"
    owner.hermetic.proxy_directions = {case.id: DIRECT_FOR}
    saga.characters.append(owner)
    assert rhine.meeting is not None
    rhine.meeting["betray"] = {"mag2": [case.id]}
    held = meeting.hold_the_vote(saga, rhine)
    assert isinstance(held, Act)
    asked = held.apply()
    assert isinstance(asked, Then) and isinstance(asked.step, Confirm)
    form = asked.step.apply()
    assert isinstance(form, Form)
    form.apply({f.key: f.value for f in form.fields() if f.kind != "info"})
    filed = rhine.cases[-1]
    assert filed.title.startswith("Bertha v. ")
    assert filed not in tribunal_sheet.heard_cases(rhine)
    assert not isinstance(meeting.current(rhine, rhine.meeting), meeting.Hearing)


def test_holding_a_case_rolls_its_debate_then_holds_its_vote(
    monkeypatch: pytest.MonkeyPatch,
):
    saga = everything_saga()
    rhine, _ = _heard(saga, rounds=2)
    _dice(monkeypatch, *TWO_ROUNDS)
    _play(meeting.hold_the_case(saga, rhine), _nothing_asked)
    assert rhine.meeting is not None
    vote = meeting.current(rhine, rhine.meeting)
    assert isinstance(vote, meeting.Vote)
    _play(meeting.hold_the_case(saga, rhine), _nothing_asked)
    assert vote.key in _done(rhine)


def test_holding_with_no_case_in_hand_is_refused():
    saga = everything_saga()
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    assert isinstance(meeting.hold_the_case(saga, rhine), Refuse)


def test_hold_s_tip_says_what_it_does_at_each_step(monkeypatch: pytest.MonkeyPatch):
    saga = everything_saga()
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    assert meeting.hold_tip(rhine) == "Call the roll, which opens the meeting."
    _to_the_hearing(saga)
    assert meeting.hold_tip(rhine) == "Hold the hearing: roll its debate."
    saga = everything_saga()
    rhine, _ = _heard(saga, rounds=3)
    assert meeting.debate_under_way(rhine) is not None
    assert meeting.hold_tip(rhine) == "Hold the hearing: roll the rest of its debate."
    saga = everything_saga()
    _to_the_vote(saga, monkeypatch)
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    assert meeting.hold_tip(rhine) == "Hold the vote as it stands."


def test_a_tied_vote_asks_only_how_the_praeco_casts(monkeypatch: pytest.MonkeyPatch):
    saga = everything_saga()
    vote = _to_the_vote(saga, monkeypatch)
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    monkeypatch.setattr(meeting.holding, "tally", lambda *_args: (3, 3, 1))
    monkeypatch.setattr(meeting.vote, "tally", lambda *_args: (3, 3, 1))
    asked = meeting.hold_the_vote(saga, rhine)
    assert isinstance(asked, Form)
    assert [f.key for f in asked.fields() if f.kind != "info"] == ["tie"]
    _play(asked, lambda q: _values(q, tie=meeting.FOR))  # type: ignore[arg-type]
    assert _votes(saga)[vote.case.id]["tie"] == meeting.FOR
    assert vote.key in _done(rhine)


def test_hold_the_vote_keeps_the_vote_s_note(monkeypatch: pytest.MonkeyPatch):
    saga = everything_saga()
    vote = _to_the_vote(saga, monkeypatch)
    rhine = saga.tribunal("rhine")
    assert rhine is not None and rhine.meeting is not None
    rhine.meeting.setdefault("notes", {})[vote.key] = "Loud."
    _play(meeting.hold_the_vote(saga, rhine), _nothing_asked)
    assert rhine.meeting.get("notes", {})[vote.key] == "Loud."


def test_hold_the_vote_is_refused_with_no_vote_in_hand():
    saga = everything_saga()
    rhine = _to_the_hearing(saga)
    assert isinstance(meeting.hold_the_vote(saga, rhine), Refuse)


def test_a_debate_s_end_goes_on_to_the_panel_not_the_vote_form(
    monkeypatch: pytest.MonkeyPatch,
):
    saga = everything_saga()
    rhine, _case = _heard(saga, rounds=1)
    _dice(monkeypatch, (8, 5, 3), (2, 4, 6))
    asked: list[str] = []

    def go_on(question: Question) -> Any:
        if isinstance(question, Confirm):
            return True
        assert isinstance(question, Form)
        asked.append(question.title)
        return _values(question)

    _play(meeting.next_round(saga, rhine), go_on)
    assert asked and all(", round " in title for title in asked)
