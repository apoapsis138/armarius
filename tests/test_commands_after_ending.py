"""commands.after_ending: a step run as it would be, with what follows run
once it and every step it leads to end."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import commands
from ars_magica_manager.commands import Act, Confirm, Form, Refuse, Then


def _following(heard: list[list[str]]) -> Any:
    def after(said: list[str]) -> Any:
        heard.append(said)
        return ["next"]

    return after


def test_notes_nothing_or_one_line_each_go_on_with_what_was_said():
    for ending, said in ((["a", "b"], ["a", "b"]), (None, []), ("one", ["one"])):
        heard: list[list[str]] = []
        assert commands.after_ending(ending, _following(heard)) == ["next"]
        assert heard == [said]


def test_a_form_goes_on_once_it_and_the_form_it_leads_to_are_saved():
    heard: list[list[str]] = []
    second = Form("Second", list, lambda values: [f"saved {values['n']}"])
    first = Form("First", list, lambda _values: second)
    outcome = commands.drive(
        commands.after_ending(first, _following(heard)), lambda _q: {"n": 2}
    )
    assert heard == [["saved 2"]]
    assert outcome == commands.Finished(["next"])


def test_each_answer_of_a_question_and_an_act_go_on_too():
    heard: list[list[str]] = []
    question = Confirm(
        "Sure?",
        lambda: ["yes"],
        yes_label="Yes",
        others=(commands.Answer("Other", lambda: ["other"]),),
    )
    wrapped = commands.after_ending(Act(lambda: question), _following(heard))
    commands.drive(wrapped, lambda q: True)
    commands.drive(wrapped, lambda q: commands.Other(0))
    assert heard == [["yes"], ["other"]]


def test_a_kept_step_stays_kept_and_goes_on_after_what_follows_it():
    heard: list[list[str]] = []
    wrapped = commands.after_ending(Then(["kept"]), _following(heard))
    assert isinstance(wrapped, Then)
    assert wrapped.step == ["next"] and heard == [["kept"]]


def test_closing_a_form_with_closed_goes_on_with_what_it_returns():
    # A question that can't be left unanswered (Wizard's Twilight) answers
    # itself when closed; a plain form's Cancel still cancels.
    asked = Form("Asked", list, lambda _values: ["chosen"], closed=lambda: ["closed"])
    cancelled = commands.drive(asked, lambda _q: commands.CANCELLED)
    assert cancelled == commands.Finished(["closed"])
    plain = Form("Plain", list, lambda _values: ["saved"])
    assert commands.drive(plain, lambda _q: commands.CANCELLED) == commands.CANCELLED
    # Wrapped, what follows hears what closing it said.
    heard: list[list[str]] = []
    wrapped = commands.after_ending(asked, _following(heard))
    assert commands.drive(wrapped, lambda _q: commands.CANCELLED) == (
        commands.Finished(["next"])
    )
    assert heard == [["closed"]]


def test_a_kept_step_keeps_what_it_told():
    wrapped = commands.after_ending(Then(["kept"], told=("said",)), lambda s: s)
    assert isinstance(wrapped, Then) and wrapped.told == ("said",)


def test_a_refusal_ends_the_run_as_it_would():
    heard: list[list[str]] = []
    refused = Refuse("Close", "No.")
    assert commands.after_ending(refused, _following(heard)) is refused
    assert heard == []


def test_a_followed_form_s_closing_goes_through_what_follows():
    asked = Form("Asked", list, lambda _values: ["chosen"], closed=lambda: ["closed"])
    wrapped = commands.followed(asked, lambda done: [*done, "then"], title="Again")
    assert wrapped.title == "Again"
    assert wrapped.apply({}) == ["chosen", "then"]
    assert wrapped.closed is not None and wrapped.closed() == ["closed", "then"]
    plain = commands.followed(Form("Plain", list, lambda _values: []), list)
    assert plain.closed is None


def test_every_wrapper_of_a_form_keeps_what_closing_it_means(
    monkeypatch: Any,
) -> None:
    """A wrapper that copies a form's apply carries its `closed` too, so a
    question whose silence has a meaning (Wizard's Twilight, resisted)
    goes through the wrapper's own next step when closed."""
    from ars_magica_manager import meeting, section_verbs, storage
    from ars_magica_manager.forms import remote_seats

    asked = Form("Asked", list, lambda _values: None, closed=lambda: None)
    ran: list[str] = []
    after_meeting = meeting._then(asked, lambda: ran.append("meeting"))
    assert after_meeting.closed is not None
    after_meeting.closed()
    worded = section_verbs.worded(
        Form("Asked", list, lambda _v: [], closed=lambda: asked), "Add"
    )
    assert worded.closed is not None and worded.closed().save_label == "Add"
    monkeypatch.setattr(storage, "save_saga", lambda _saga: ran.append("saved"))
    desk = remote_seats.SeatsDesk.__new__(remote_seats.SeatsDesk)
    desk.saga = None  # type: ignore[assignment]
    saving = remote_seats._saving(desk, asked)
    assert isinstance(saving, Form) and saving.closed is not None
    saving.closed()
    assert ran == ["meeting", "saved"]


def test_a_table_roll_s_closing_is_shown_with_its_dice_like_its_saving():
    """Off the table, a form whose closing rolls (Wizard's Twilight,
    resisted) shows that roll's dice line as saving it would."""
    from ars_magica_manager import table_rolls
    from ars_magica_manager.rules import dice

    def rolled() -> list[str]:
        dice.stress_die(table_rolls.dice(), 0)
        return ["closed"]

    asked = Form("Asked", list, lambda _values: rolled(), closed=rolled)
    shown = table_rolls.off_the_table(asked)
    assert shown.closed is not None
    assert len(shown.closed()) == len(shown.apply({})) == 2
