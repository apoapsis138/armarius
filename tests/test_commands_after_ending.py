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
