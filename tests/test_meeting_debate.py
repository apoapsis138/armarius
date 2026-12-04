"""A Tribunal debate held one round at a time (Houses of Hermes:
Societates pp. 90-92): saving a hearing with no levels lost begins it;
before each round each side chooses its tactics and the storyguide may
set a modifier on each; each side's dice are a roll of its own through
the one wrapper (table_rolls.rolled); the debate ends at its rounds, a
knockout or when the storyguide ends it, and a reload resumes it. The
Errata has nothing on these pages."""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import Any

import pytest
from chronicle_support import HOST
from support import everything_saga

from ars_magica_manager import chronicle, entered_dice, meeting, storage, table_rolls
from ars_magica_manager.commands import (
    CANCELLED,
    OTHER,
    Confirm,
    Form,
    Outcome,
    Question,
    Then,
    drive,
)
from ars_magica_manager.models import (
    Argument,
    Book,
    Case,
    Character,
    PolemicText,
    Saga,
    Session,
    Tribunal,
)
from ars_magica_manager.rules import debate

ANA, BERO = meeting.AS_ENTERED + "Ana", meeting.AS_ENTERED + "Bero"


class Faces(random.Random):
    """A d10 that shows the given faces in turn."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *_args: object, **_kwargs: object) -> int:  # type: ignore[override]
        return self.faces.pop(0)


def _dice(monkeypatch: pytest.MonkeyPatch, *rolls: tuple[int, ...]) -> None:
    """Roll for me's dice: each side's roll, in turn, shows the faces given
    (its Initiative, Attack and Defence)."""
    sources = [Faces(*faces) for faces in rolls]
    monkeypatch.setattr(table_rolls, "plain_source", lambda: sources.pop(0))


def _values(form: Form, **changes: Any) -> dict[str, Any]:
    values = {f.key: f.value for f in form.fields() if f.kind != "info"}
    values.update(changes)
    return values


def _hearing(saga: Saga, **changes: Any) -> tuple[Tribunal, Case, Any]:
    """The Rhine opened, its first case's hearing saved between Ana and
    Bero (each debating as Middling) with no levels lost: what follows."""
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    opening = drive(meeting.hold(saga, rhine), lambda q: _values(q))  # type: ignore[arg-type]
    assert isinstance(opening, Then)
    drive(opening.step, lambda q: _values(q))  # type: ignore[arg-type]
    case = rhine.cases[0]
    step = next(
        s
        for s in meeting.steps(rhine, rhine.meeting or {})
        if s.key == f"case:{case.id}"
    )
    form = meeting.step_form(saga, rhine, step)
    values = _values(form, **{"prosecutor": ANA, "defender": BERO, **changes})
    assert form.validate is not None and form.validate(values) is None
    return rhine, case, form.apply(values)


class Hall:
    """The storyguide at the debate: each round panel answered with its
    defaults changed by `picks` (by round), no testimony unless picked
    (so the arithmetic is the dice's), Next round after each round
    until `end_after`, when End debate; any other form (the next step)
    left unanswered."""

    def __init__(
        self,
        picks: dict[int, dict[str, Any]] | None = None,
        end_after: int | None = None,
    ) -> None:
        self.picks = picks or {}
        self.end_after = end_after
        self.rounds = 0
        self.asked: list[str] = []
        self.results: list[str] = []

    def __call__(self, question: Question) -> Any:
        if isinstance(question, Confirm):
            self.results.append(question.question)
            if question.yes_label == "Go on":
                return CANCELLED
            if self.end_after is not None and self.rounds >= self.end_after:
                return OTHER
            return True
        assert isinstance(question, Form)
        self.asked.append(question.title)
        if ", round " not in question.title:
            return CANCELLED
        self.rounds += 1
        unused = {
            f.key: "" for f in question.fields() if f.key.startswith("testimony_")
        }
        return _values(question, **{**unused, **self.picks.get(self.rounds, {})})


def _play(first: Any, answer: Callable[[Question], Any]) -> Outcome:
    """Run `first` as the desktop does: after each step kept (Then), the
    saga is saved and the next shown."""
    outcome = drive(first, answer)
    while isinstance(outcome, Then):
        outcome = drive(outcome.step, answer)
    return outcome


def _record(rhine: Tribunal, case: Case) -> dict[str, Any]:
    assert rhine.meeting is not None
    return rhine.meeting.get("debates", {})[case.id]


def test_a_hearing_saved_with_no_levels_lost_begins_its_debate():
    saga = everything_saga()
    rhine, case, following = _hearing(saga)
    assert isinstance(following, Then) and isinstance(following.step, Form)
    assert following.step.title == f"Debate: {case.title}, round 1"
    assert meeting.debate_under_way(rhine) is case
    # Not held yet: the meeting waits at the debate.
    assert rhine.meeting is not None
    assert f"case:{case.id}" not in rhine.meeting.get("done", [])
    keys = {f.key for f in following.step.fields()}
    assert {"attack_0", "defence_0", "modifier_0", "attack_1", "modifier_1"} <= keys
    # Each side starts on what it is best at, the first on a tie.
    chosen = _values(following.step)
    assert (chosen["attack_0"], chosen["defence_0"]) == ("Folk Ken", "Charm")


def test_each_round_is_played_from_its_sides_own_dice_until_the_rounds_run_out(
    monkeypatch: pytest.MonkeyPatch,
):
    saga = everything_saga()
    rhine, case, following = _hearing(saga, rounds=2)
    # Middling: 2 in each Ability. Ana wins the initiative and her Intrigue
    # (2 + 0 against Charm + 5 = 7) fails against Bero's Charm (2 + 6 = 8);
    # Bero's Folk Ken (2 - 3 against Guile + 4 = 3) fails against Ana's
    # Guile (2 + 3 = 5).
    _dice(monkeypatch, (8, 5, 3), (2, 4, 6), (8, 5, 3), (2, 4, 6))
    hall = Hall({1: {"attack_0": "Intrigue", "defence_0": "Guile"}})
    _play(following, hall)
    record = _record(rhine, case)
    assert record["lines"][:2] == [
        "Round 1: Ana's Intrigue (7) fails against Bero's Charm (8).",
        "Round 1: Bero's Folk Ken (3) fails against Ana's Guile (5).",
    ]
    # The second round starts again on the best picks: Folk Ken against
    # Charm (+3) on both sides, 2 + 3 + 5 = 10 against 8 and 2 + 3 + 4 = 9
    # against 5, a level each.
    assert record["lines"][2:] == [
        "Round 2: Ana's Folk Ken (10) beats Bero's Charm (8): 1 level lost.",
        "Round 2: Bero's Folk Ken (9) beats Ana's Charm (5): 1 level lost.",
    ]
    assert "progress" not in record and record["lost"] == [1, 1]
    assert meeting.debate_under_way(rhine) is None
    assert rhine.meeting is not None
    assert f"case:{case.id}" in rhine.meeting.get("done", [])
    # Each side's dice were their own roll; a result after each round.
    assert hall.asked[:2] == [
        f"Debate: {case.title}, round 1",
        f"Debate: {case.title}, round 2",
    ]
    assert len(hall.results) == 2


def test_the_first_side_s_botch_counts_when_the_second_side_plays_the_round(
    monkeypatch: pytest.MonkeyPatch,
):
    saga = everything_saga()
    rhine, case, following = _hearing(saga, rounds=1)
    # Ana's Attack die shows 0 and its botch die 0: a botch, so her Folk
    # Ken's 2 + 3 count for nothing (DE p. 7) against Bero's 2 + 6.
    _dice(monkeypatch, (8, 0, 0, 3), (2, 4, 6))
    _play(following, Hall())
    assert _record(rhine, case)["lines"][0] == (
        "Round 1: Ana's Folk Ken (0: a botch) fails against Bero's Charm (8)."
    )


def test_a_side_s_dice_kept_in_an_older_or_broken_shape_load_as_six_or_none():
    def loaded(*throws: list[Any]) -> list[Any]:
        progress = {"played": 0, "testimony": [[], []], "used": [[], []]}
        progress |= {"chosen": True, "tactics": [], "throws": list(throws)}
        meeting_kept = {"debates": {"c1": {"progress": progress}}}
        data = {"id": "rhine", "name": "Rhine", "meeting": meeting_kept}
        found = Tribunal.from_dict(data).meeting
        assert found is not None
        return found.get("debates", {})["c1"]["progress"]["throws"]

    # A save from before botches were kept has the three dice alone: none
    # botched. A current one loads as it was.
    assert loaded([4, 0, 6], []) == [(4, 0, 6, 0, 0, 0), ()]
    assert loaded([4, 0, 6, 0, 1, 0], [1, 2, 3, 0, 0, 0]) == [
        (4, 0, 6, 0, 1, 0),
        (1, 2, 3, 0, 0, 0),
    ]
    # A record of any other shape is taken as not thrown: that side throws
    # again.
    assert loaded([4, 0], ["a", 1, 2]) == [(), ()]


def test_a_later_round_s_dice_do_not_move_when_an_earlier_round_changes(
    monkeypatch: pytest.MonkeyPatch,
):
    def second_round(first: dict[str, Any], dice: tuple[int, ...]) -> list[str]:
        saga = everything_saga()
        rhine, case, following = _hearing(saga, rounds=2)
        _dice(monkeypatch, dice, (2, 4, 6), (7, 6, 5), (3, 2, 9))
        _play(following, Hall({1: first}))
        return [line for line in _record(rhine, case)["lines"] if "Round 2" in line]

    # Round 1 differs in its choices and its dice, wounding no one either
    # way; round 2 is the same.
    assert second_round({}, (8, 5, 3)) == second_round(
        {"attack_0": "Artes Liberales", "defence_1": "Guile"}, (6, 2, 7)
    )


def test_a_knockout_ends_the_debate_at_once(monkeypatch: pytest.MonkeyPatch):
    saga = everything_saga()
    # Bero argues a preposterous thesis: 3 levels down, Tired (-3).
    rhine, case, following = _hearing(saga, thesis_defender="flawed_3")
    # Ana's Folk Ken against Charm (+3): 2 + 3 + 9 = 14 against 2 - 3 + 2
    # = 1; a Weakening of 13 costs Bero 3 levels: 6, knocked out.
    _dice(monkeypatch, (9, 9, 5), (2, 2, 2))
    hall = Hall()
    _play(following, hall)
    record = _record(rhine, case)
    assert record["lost"] == [0, debate.KNOCKED_OUT]
    assert len(record["lines"]) == 1
    assert "progress" not in record
    assert meeting.strength(rhine.meeting or {}, case) == (meeting.FOR, 5)
    assert hall.rounds == 1


def test_the_storyguide_may_end_the_debate_after_any_round(
    monkeypatch: pytest.MonkeyPatch,
):
    saga = everything_saga()
    rhine, case, following = _hearing(saga)
    _dice(monkeypatch, (8, 5, 3), (2, 4, 6))
    _play(following, Hall(end_after=1))
    record = _record(rhine, case)
    assert record["lines"][-1] == "The praeco ends the debate after round 1."
    assert "progress" not in record
    assert rhine.meeting is not None
    assert f"case:{case.id}" in rhine.meeting.get("done", [])


def test_a_debate_stopped_part_way_resumes_after_a_reload(
    monkeypatch: pytest.MonkeyPatch,
):
    saga = everything_saga()
    _rhine, case, following = _hearing(saga, rounds=3)
    _dice(monkeypatch, (8, 5, 3), (2, 4, 6))
    # One round, then the evening ends: the result's question is cancelled.
    answered = Hall()

    def stop_after_one(question: Question) -> Any:
        if isinstance(question, Confirm):
            return CANCELLED
        return answered(question)

    _play(following, stop_after_one)
    storage.save_saga(saga)
    again = storage.load_saga(saga.id)
    reloaded = again.tribunal("rhine")
    assert reloaded is not None
    assert meeting.debate_under_way(reloaded) is not None
    resumed = meeting.hold(again, reloaded)
    assert isinstance(resumed, Form)
    assert resumed.title == f"Debate: {case.title}, round 2"
    assert len(_record(reloaded, case)["lines"]) == 2


def test_at_a_session_each_side_s_dice_go_to_the_chronicle_as_they_land(
    monkeypatch: pytest.MonkeyPatch,
):
    saga = everything_saga()
    session = Session("evening")
    saga.sessions.append(session)
    chronicle.forget_open()
    chronicle.path_of(saga, session).unlink(missing_ok=True)
    chronicle.begin(saga, session, by=HOST)
    rhine, case, following = _hearing(saga, rounds=3)
    _dice(monkeypatch, (8, 5, 3), (2, 4, 6))
    answered = Hall()

    def stop_after_one(question: Question) -> Any:
        if isinstance(question, Confirm):
            return CANCELLED
        return answered(question)

    _play(following, stop_after_one)
    rolls = [e for e in chronicle.read(saga, session).entries if e.kind == "form_roll"]
    assert [e.body["form"] for e in rolls] == [
        f"Debate: {case.title}, round 1: Ana's dice",
        f"Debate: {case.title}, round 1: Bero's dice",
    ]
    # The first side's line says its dice are in; the second's, the round.
    assert rolls[1].body["lines"] == _record(rhine, case)["lines"]


def test_the_meeting_page_shows_the_debate_so_far(monkeypatch: pytest.MonkeyPatch):
    saga = everything_saga()
    rhine, case, following = _hearing(saga, rounds=3)
    assert meeting.debate_so_far(saga, rhine) == (
        "[$label]Next:[/] round 1 of 3. [$label]Levels lost:[/] Ana 0, Bero 0."
    )
    _dice(monkeypatch, (8, 5, 3), (2, 4, 6))
    answered = Hall()

    def stop_after_one(question: Question) -> Any:
        if isinstance(question, Confirm):
            return CANCELLED
        return answered(question)

    _play(following, stop_after_one)
    # The rounds' lines are the case panel's rows, not repeated here.
    assert meeting.debate_so_far(saga, rhine) == (
        "[$label]Next:[/] round 2 of 3. [$label]Levels lost:[/] Ana 1, Bero 1."
    )
    assert _record(rhine, case)["lines"]
    # Once it ends, nothing is under way.
    drive(meeting.end_debate(saga, rhine), lambda _q: True)
    assert meeting.debate_so_far(saga, rhine) == ""


def test_a_motion_the_tribunal_opposes_is_questioned_by_those_present_in_turn(
    monkeypatch: pytest.MonkeyPatch,
):
    saga = everything_saga()
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    # Two more magi in the hall, so the questioning has a turn to pass on.
    home = saga.character("mag1")
    assert home is not None
    saga.characters += [
        Character(id=cid, name=name, type="magus", covenant_id=home.covenant_id)
        for cid, name in (("panel_a", "Aurelia"), ("panel_b", "Bertrand"))
    ]
    drive(meeting.hold(saga, rhine), lambda q: _values(q))  # type: ignore[arg-type]
    motion = rhine.cases[1]
    step = next(
        s
        for s in meeting.steps(rhine, rhine.meeting or {})
        if s.key == f"case:{motion.id}"
    )
    form = meeting.step_form(saga, rhine, step)
    following = form.apply(
        _values(form, prosecutor="mag1", defender=meeting.THE_TRIBUNAL, rounds=3)
    )
    _dice(monkeypatch, *[(5, 5, 5)] * 6)
    hall = Hall()
    _play(following, hall)
    lines = _record(rhine, motion)["lines"]
    assert lines and not any("The Tribunal" in line for line in lines)
    present = [
        m.name for m, _c in meeting.magi_present(saga, rhine, rhine.meeting or {})
    ]
    others = [name for name in present if name != "Leandro"]
    assert len(others) >= 3
    for n in (1, 2, 3):
        questioner = others[n - 1]
        assert any(
            questioner in line for line in lines if line.startswith(f"Round {n}")
        )
    # The planned rounds are the storyguide's: no line tells the players.
    assert not any("of 3" in line for line in lines)


def test_a_polemic_bonus_counts_in_every_round_s_totals(
    monkeypatch: pytest.MonkeyPatch,
):
    # A circulated text backing the case gives its side a bonus on Attack
    # and Defence (Transforming Mythic Europe pp. 27-35): +4 for a Quality
    # 19 Tractatus (test_polemic). The same dice, 4 more on each total.
    def first_lines(backed: bool) -> list[str]:
        saga = everything_saga()
        rhine = saga.tribunal("rhine")
        assert rhine is not None
        if backed:
            saga.books.append(
                Book(
                    id="pol",
                    name="P",
                    type="Tractatus",
                    ability="Code of Hermes",
                    quality=19,
                )
            )
            backing = Argument("For it", case_id=rhine.cases[0].id)
            backing.texts.append(PolemicText(book_id="pol", circulated=True))
            rhine.arguments.append(backing)
        _rhine, case, following = _hearing(saga, rounds=1)
        _dice(monkeypatch, (8, 5, 3), (2, 4, 6))
        _play(following, Hall())
        return _record(_rhine, case)["lines"]

    plain, backed = first_lines(False), first_lines(True)
    assert plain[0].startswith("Round 1: Ana's Folk Ken (10)")
    assert backed[0].startswith("Round 1: Ana's Folk Ken (14)")
    # Ana's Defence too.
    assert "Ana's Charm (5)" in plain[1] and "Ana's Charm (9)" in backed[1]


def test_entered_dice_play_the_round_as_the_same_faces_rolled_for_me(
    monkeypatch: pytest.MonkeyPatch,
):
    def played(enter: bool) -> list[str]:
        saga = everything_saga()
        saga.who_rolls = entered_dice.ALLOWED
        rhine, case, following = _hearing(saga, rounds=1)
        _dice(monkeypatch, (8, 5, 3), (2, 4, 6))
        typed = iter([8, 5, 3, 2, 4, 6])
        hall = Hall()

        def answer(question: Question) -> Any:
            if isinstance(question, Form) and question.title.endswith("dice"):
                choice = entered_dice.ENTER if enter else entered_dice.ROLL
                return {**_values(question), "dice": choice}
            if isinstance(question, Form) and "face" in {
                f.key for f in question.fields()
            }:
                return {"face": next(typed)}
            return hall(question)

        _play(following, answer)
        return _record(rhine, case)["lines"]

    assert played(enter=True) == played(enter=False)


def test_no_step_is_held_while_a_debate_is_under_way():
    """Holding another step, or the same hearing again, would start a
    second debate or vote on half-played levels: each step waits."""
    saga = everything_saga()
    rhine, case, _following = _hearing(saga)
    assert rhine.meeting is not None
    for step in meeting.steps(rhine, rhine.meeting):
        if step.key in rhine.meeting.get("done", []):
            continue
        form = meeting.step_form(saga, rhine, step)
        assert form.validate is not None
        refused = form.validate(_values(form))
        assert refused is not None and case.title in refused, step.key


def test_a_case_no_longer_heard_mid_debate_ends_it_without_holding_a_step(
    monkeypatch: pytest.MonkeyPatch,
):
    saga = everything_saga()
    rhine, case, following = _hearing(saga, rounds=1)
    case.status = "withdrawn"
    _dice(monkeypatch, (8, 5, 3), (2, 4, 6))
    _play(following, Hall())
    assert "progress" not in _record(rhine, case)
    assert meeting.debate_under_way(rhine) is None


def test_names_in_the_round_panel_are_shown_as_written():
    saga = everything_saga()
    _rhine, _case, following = _hearing(
        saga, defender=meeting.AS_ENTERED + "Bero [Elder]"
    )
    assert isinstance(following, Then) and isinstance(following.step, Form)
    fields = following.step.fields()
    (head,) = [f for f in fields if f.key == "_round"]
    assert "Bero \\[Elder]" in str(head.value)
    labels = [f.label for f in fields if f.key.endswith("_1")]
    assert labels and all(label.startswith("Bero \\[Elder]:") for label in labels)


def test_each_side_starts_on_its_best_testimony_and_keeps_its_own_list(
    monkeypatch: pytest.MonkeyPatch,
):
    saga = everything_saga()
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    rhine.cases[0].evidence = "A written note\nThe word of a peer"
    _rhine, case, following = _hearing(saga, rounds=2)
    assert isinstance(following, Then) and isinstance(following.step, Form)
    # The peer's word (+3) before the note (+1).
    assert _values(following.step)["testimony_0"] == "1"
    _dice(monkeypatch, (8, 5, 3), (2, 4, 6))

    def stop_after_one(question: Question) -> Any:
        # The round panel taken as it starts, then the evening ends.
        if isinstance(question, Confirm):
            return CANCELLED
        assert isinstance(question, Form)
        return _values(question)

    _play(following, stop_after_one)
    # The case's Evidence edited mid-debate: the debate keeps the lines it
    # began with, the peer's word used.
    case.evidence = "A new line of a magus\n" + case.evidence
    panel = meeting.next_round(saga, _rhine)
    assert isinstance(panel, Form)
    (testimony,) = [f for f in panel.fields() if f.key == "testimony_0"]
    assert [label for label, _v in testimony.options or []] == [
        "None this round",
        "A written note (+1)",
    ]


def test_stopping_at_a_die_leaves_the_debate_as_it_was():
    saga = everything_saga()
    saga.who_rolls = entered_dice.ALLOWED
    rhine, case, following = _hearing(saga)
    before: dict[str, Any] = {}

    def answer(question: Question) -> Any:
        assert isinstance(question, Form)
        if question.title.endswith("dice"):
            before.update(_record(rhine, case)["progress"])
            return {**_values(question), "dice": entered_dice.ENTER}
        if "face" in {f.key for f in question.fields()}:
            return CANCELLED
        return _values(question)

    _play(following, answer)
    assert _record(rhine, case)["progress"] == before
    assert _record(rhine, case)["lines"] == []
