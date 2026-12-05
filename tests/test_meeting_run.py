"""Quick hold and Hold unattended: a Tribunal meeting's steps held with
no one filling in the forms (meeting_run), each step answered as the
book has it."""

from __future__ import annotations

import importlib
import random

import pytest
from chronicle_support import HOST
from support import everything_saga
from test_meeting_case_panel import _nothing_asked, _one_case_to_the_vote
from test_meeting_debate import _play, _values
from test_tribunal_book_rules import _begin as _theban_begin
from test_tribunal_book_rules import _hold as _theban_hold
from test_tribunal_book_rules import _polity, _step

from ars_magica_manager import (
    alps_meeting,
    chronicle,
    entered_dice,
    meeting,
    meeting_run,
    table_rolls,
    theban_meeting,
    world,
)
from ars_magica_manager.commands import (
    CANCELLED,
    Act,
    Confirm,
    Form,
    Refuse,
    Then,
    drive,
)
from ars_magica_manager.models import Case, Character, Saga, Session, Tribunal
from ars_magica_manager.sheets import tribunal as tribunal_sheet
from ars_magica_manager.tribunal_packages import alps as alps_package
from ars_magica_manager.tribunal_packages import hibernia, theban
from ars_magica_manager.tribunal_proxies import FOR as DIRECT_FOR


@pytest.fixture(autouse=True)
def _seeded(monkeypatch: pytest.MonkeyPatch) -> None:
    """The debates' dice and the meeting's draws the same every run."""
    monkeypatch.setattr(table_rolls, "plain_source", lambda: random.Random(3))
    monkeypatch.setattr(meeting, "rng", lambda: random.Random(7))


def _rhine(saga: Saga) -> Tribunal:
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    return rhine


def _player_magus(saga: Saga, rhine: Tribunal) -> Character:
    """A magus of the Rhine's first covenant with magi, now a Player's."""
    covenant = next(
        c
        for c in saga.covenants
        if c.tribunal_id == rhine.id and world.covenant_magi(saga, c)
    )
    magus = world.covenant_magi(saga, covenant)[0]
    magus.background.everyone_plays = True
    return magus


def _opened(saga: Saga, rhine: Tribunal) -> None:
    """The meeting opened, with its roll call not yet held."""
    rhine.meeting = meeting._begin(saga, rhine)


# -- which steps need an answer --


def test_the_roll_call_and_opening_need_no_answer_and_a_hearing_does():
    saga = everything_saga()
    rhine = _rhine(saga)
    _opened(saga, rhine)
    assert rhine.meeting is not None
    kinds = {}
    for step in meeting.steps(rhine, rhine.meeting):
        kinds.setdefault(
            type(step).__name__, step.needs_answer(saga, rhine, rhine.meeting)
        )
    assert kinds["Attendance"] is False
    assert kinds["Hearing"] is True
    assert kinds["Closing"] is True
    # The rite's form is the storyguide's: who is introduced, what sigil.
    assert kinds["Rite"] is True


def test_a_vote_needs_an_answer_only_on_a_tie():
    saga = everything_saga()
    rhine = _rhine(saga)
    run = meeting_run.Unattended(saga, rhine)
    asked: dict[str, bool] = {}
    while not run.done:
        assert rhine.meeting is not None
        step = meeting.current(rhine, rhine.meeting)
        if isinstance(step, meeting.Vote) and step.case is not None:
            asked[step.case.title] = step.needs_answer(saga, rhine, rhine.meeting)
        run.step()
    # The motion no one carried is tied, 0 to 0: the Praeco's to break.
    assert asked == {"Fengheld v. Keep": False, "Gild dues": True}


def test_rulings_need_an_answer_once_a_case_was_heard():
    saga = everything_saga()
    rhine = _rhine(saga)
    _opened(saga, rhine)
    assert rhine.meeting is not None
    rulings = next(s for s in meeting.steps(rhine, rhine.meeting) if s.key == "rulings")
    assert rulings.needs_answer(saga, rhine, rhine.meeting) is True
    for case in tribunal_sheet.heard_cases(rhine):
        rhine.cases.remove(case)
    _opened(saga, rhine)
    assert rhine.meeting is not None
    rulings = next(s for s in meeting.steps(rhine, rhine.meeting) if s.key == "rulings")
    assert rulings.needs_answer(saga, rhine, rhine.meeting) is False


# -- Quick hold --


def test_quick_hold_with_no_meeting_is_hold():
    saga = everything_saga()
    rhine = _rhine(saga)
    held = meeting_run.quick_hold(saga, rhine)
    assert isinstance(held, Form) and held.title == meeting.hold(saga, rhine).title  # type: ignore[union-attr]


def _roll_called(saga: Saga, tribunal: Tribunal) -> None:
    """The roll call held by hand, as its form stands."""
    drive(
        meeting.hold(saga, tribunal),
        lambda q: _values(q) if isinstance(q, Form) else CANCELLED,  # type: ignore[arg-type]
    )
    assert tribunal.meeting is not None and meeting.held(
        tribunal.meeting, meeting.steps(tribunal, tribunal.meeting)[0]
    )


def test_quick_hold_at_the_roll_call_is_hold():
    # The roll call opens the meeting, with its card: the troupe says who
    # is there.
    saga = everything_saga()
    rhine = _rhine(saga)
    _opened(saga, rhine)
    assert meeting_run.quick_hold_is_hold(rhine)
    held = meeting_run.quick_hold(saga, rhine)
    assert isinstance(held, Form) and held.title == meeting.hold(saga, rhine).title  # type: ignore[union-attr]


def test_quick_hold_holds_each_step_until_one_needs_an_answer():
    saga = everything_saga()
    rhine = _rhine(saga)
    _roll_called(saga, rhine)
    assert not meeting_run.quick_hold_is_hold(rhine)
    outcome = drive(meeting_run.quick_hold(saga, rhine), _nothing_asked)
    assert rhine.meeting is not None
    assert rhine.meeting.get("done") == ["attendance", "opening"]
    assert isinstance(outcome, Then)
    assert "Quick hold held 1 step." in outcome.told
    # What it opens is the rite's form, as Hold would.
    assert isinstance(outcome.step, Form)
    assert outcome.step.title == meeting.hold(saga, rhine).title  # type: ignore[union-attr]


def test_quick_hold_stops_at_the_alps_ostracism():
    saga = everything_saga()
    alps = saga.tribunal("alps")
    assert alps is not None
    _roll_called(saga, alps)
    outcome = drive(meeting_run.quick_hold(saga, alps), _nothing_asked)
    assert alps.meeting is not None
    assert alps.meeting.get("done") == ["attendance", "opening"]
    assert meeting.current(alps, alps.meeting).key == "ostracism"
    assert isinstance(outcome, Then)
    assert isinstance(outcome.step, Form)


def test_hold_unattended_ostracises_no_one_in_the_alps():
    saga = everything_saga()
    alps = saga.tribunal("alps")
    assert alps is not None
    before = list(alps_package.ostracised(alps))
    run = meeting_run.Unattended(saga, alps)
    while alps.meeting is None or "ostracism" not in alps.meeting.get("done", []):
        assert not run.done, run.stopped or "the meeting closed with no ostracism"
        run.step()
    assert not run.stopped
    assert alps_package.ostracised(alps) == before


def _alps_held_unattended(saga: Saga, by_hand: bool = False) -> list[str]:
    """The Alps meeting held unattended: its closing lines. With `by_hand`,
    the meeting is held up to the ostracism, which is counted by hand (41
    blank sherds), and Hold unattended is started afresh from there."""
    alps = saga.tribunal("alps")
    assert alps is not None
    run = meeting_run.Unattended(saga, alps)
    if by_hand:
        while not run.done and alps.meeting is not None:
            if meeting.current(alps, alps.meeting).key == "ostracism":
                break
            run.step()
        assert alps.meeting is not None and not run.stopped
        assert _count_ostracism_by_hand(saga, alps, cast=41) is None
        run = meeting_run.Unattended(saga, alps)
    while not run.done:
        run.step()
    assert not run.stopped
    return run.finish()


def _count_ostracism_by_hand(
    saga: Saga, alps: Tribunal, **changes: object
) -> str | None:
    """The ostracism's form saved with `changes`: why it was refused, if it was."""
    assert alps.meeting is not None
    step = next(s for s in meeting.steps(alps, alps.meeting) if s.key == "ostracism")
    form = meeting.step_form(saga, alps, step)
    values = {f.key: f.value for f in form.fields() if f.kind != "info"}
    values.update(changes)
    assert form.validate is not None
    problem = form.validate(values)
    if problem is None:
        form.apply(values)
    return problem


def test_hold_unattended_says_the_alps_sherds_werent_counted():
    assert alps_meeting.NOT_COUNTED in _alps_held_unattended(everything_saga())


def test_the_uncounted_sherds_come_before_the_cases():
    """Right after the head, so a long docket cut to the Chronicle's limit
    keeps it."""
    saga = everything_saga()
    alps = saga.tribunal("alps")
    assert alps is not None
    run = meeting_run.Unattended(saga, alps)
    while not run.done:
        run.step()
    run.cases.append(Case("A long dispute", outcome="Carried, 9 to 2."))
    lines = run.lines()
    assert lines.index(alps_meeting.NOT_COUNTED) == 1
    assert lines[-1] == "A long dispute: Carried, 9 to 2."


def test_hold_unattended_says_nothing_of_sherds_counted_by_hand():
    lines = _alps_held_unattended(everything_saga(), by_hand=True)
    assert alps_meeting.NOT_COUNTED not in lines


def test_hold_unattended_says_nothing_of_sherds_elsewhere():
    saga = everything_saga()
    run = meeting_run.Unattended(saga, _rhine(saga))
    while not run.done:
        run.step()
    assert alps_meeting.NOT_COUNTED not in run.finish()


def test_hold_unattended_posts_the_uncounted_sherds_to_the_chronicle(
    monkeypatch: pytest.MonkeyPatch,
):
    said: list[str] = []

    def post(_saga: Saga, lines: list[str]) -> str:
        said.extend(lines)
        return ""

    monkeypatch.setattr(meeting_run, "post", post)
    _alps_held_unattended(everything_saga())
    assert alps_meeting.NOT_COUNTED in said


def test_quick_hold_leaves_a_hearing_for_its_panel():
    saga = everything_saga()
    rhine = _rhine(saga)
    _roll_called(saga, rhine)
    _play(meeting_run.quick_hold(saga, rhine), lambda q: _values(q))  # type: ignore[arg-type]
    outcome = drive(meeting_run.quick_hold(saga, rhine), _nothing_asked)
    assert rhine.meeting is not None
    step = meeting.current(rhine, rhine.meeting)
    assert isinstance(step, meeting.Hearing)
    assert "waits for you" in str(outcome)


def test_quick_hold_saves_each_step_as_its_form_stands():
    by_hand, quick = everything_saga(), everything_saga()
    for saga in (by_hand, quick):
        _roll_called(saga, _rhine(saga))
    hold = meeting.hold(by_hand, _rhine(by_hand))
    drive(hold, lambda q: _values(q) if isinstance(q, Form) else CANCELLED)  # type: ignore[arg-type]
    drive(meeting_run.quick_hold(quick, _rhine(quick)), _nothing_asked)
    hand = _rhine(by_hand).meeting
    fast = _rhine(quick).meeting
    assert hand is not None and fast is not None
    assert hand.get("done") == fast.get("done") == ["attendance", "opening"]
    assert hand.get("opening") == fast.get("opening")


def test_a_step_held_outside_hold_unattended_is_saved_as_it_stands():
    # Only Hold unattended marks the troupe's magi absent.
    saga = everything_saga()
    rhine = _rhine(saga)
    magus = _player_magus(saga, rhine)
    _opened(saga, rhine)
    assert meeting_run.hold_step(saga, rhine, unattended=False) is None
    assert rhine.meeting is not None
    covenant = saga.covenant(magus.covenant_id)
    assert covenant is not None
    assert magus in meeting.named_present(saga, rhine.meeting, covenant)


def test_quick_hold_stops_at_a_vote_a_proxy_betrayed(monkeypatch: pytest.MonkeyPatch):
    # Hold asks whether to open a case against the holder: so does Quick
    # hold, opening the vote as Hold does.
    # The Tribunal's case form, which offers the case, registers itself.
    importlib.import_module("ars_magica_manager.forms.tribunal")
    saga, rhine = _one_case_to_the_vote(monkeypatch)
    case = rhine.cases[0]
    owner = Character(id="mag2", name="Bertha", type="magus", covenant_id="cov1")
    owner.hermetic.sigil_holder = "mag1"
    owner.hermetic.proxy_directions = {case.id: DIRECT_FOR}
    saga.characters.append(owner)
    assert rhine.meeting is not None
    step = meeting.current(rhine, rhine.meeting)
    assert isinstance(step, meeting.Vote)
    assert step.needs_answer(saga, rhine, rhine.meeting) is False
    rhine.meeting["betray"] = {"mag2": [case.id]}
    assert step.needs_answer(saga, rhine, rhine.meeting) is True
    outcome = drive(meeting_run.quick_hold(saga, rhine), _nothing_asked)
    assert isinstance(outcome, Then) and isinstance(outcome.step, Act)
    asked = outcome.step.apply()
    assert isinstance(asked, Then) and isinstance(asked.step, Confirm)
    assert asked.step.title == "A betrayed proxy"


def test_a_new_praeco_and_the_drawn_archai_are_the_storyguide_s():
    assert meeting.Succession.storyguide_decides
    assert theban_meeting.Sortition.storyguide_decides
    assert alps_meeting.Ostracism.storyguide_decides


# -- Hold unattended --


def test_hold_unattended_holds_the_whole_meeting_with_no_form():
    saga = everything_saga()
    rhine = _rhine(saga)
    heard = [c.title for c in tribunal_sheet.heard_cases(rhine)]
    run = meeting_run.Unattended(saga, rhine)
    seen = []
    while not run.done:
        seen.append(run.now())
        run.step()
    assert run.stopped == ""
    assert rhine.meeting is None
    assert seen[0].startswith("Holding unattended, step 1 of ")
    lines = run.finish()
    assert lines[0] == f"Rhine Tribunal met unattended, {run.when}."
    assert [line.split(":")[0] for line in lines[1:-1]] == heard
    # With no Session under way, it says where the outcome is instead.
    assert lines[-1] == meeting_run.NOT_POSTED
    assert all(c.outcome for c in rhine.cases if c.title in heard)


@pytest.mark.parametrize(
    "package", ["rhine", "thebes", "normandy", "transylvania", "alps", "hibernia"]
)
def test_every_tribunal_s_meeting_is_held_unattended(package: str):
    saga = everything_saga()
    for covenant in saga.covenants:
        covenant.tribunal_id = package
    tribunal = saga.tribunal(package)
    assert tribunal is not None
    run = meeting_run.Unattended(saga, tribunal)
    while not run.done:
        run.step()
    assert run.stopped == ""
    assert tribunal.meeting is None


def test_a_player_magus_is_absent_and_the_rest_keep_their_attendance():
    saga = everything_saga()
    rhine = _rhine(saga)
    magus = _player_magus(saga, rhine)
    _opened(saga, rhine)
    assert rhine.meeting is not None
    covenant = saga.covenant(magus.covenant_id)
    assert covenant is not None
    roll_call = meeting.steps(rhine, rhine.meeting)[0]
    values = roll_call.unattended_values(saga, rhine, rhine.meeting)
    assert values[f"all_{covenant.id}"] is False
    assert values[f"present_{covenant.id}_{magus.id}"] is False
    others = [m for m in world.covenant_magi(saga, covenant) if m is not magus]
    assert all(values[f"present_{covenant.id}_{m.id}"] for m in others)
    # Quick hold's roll call is the form as it stands: the magus is there.
    assert roll_call.needs_answer(saga, rhine, rhine.meeting) is False


def test_the_sacred_council_confirms_every_ambassador():
    saga = everything_saga()
    rhine = _rhine(saga)
    rhine.package = hibernia.KEY
    ops = hibernia.ambassador_ops(None, rhine)  # type: ignore[arg-type]
    assert ops.add is not None
    for name, confirmed in (("Fothaid", True), ("Ainid", False)):
        form = ops.add()
        assert isinstance(form, Form)
        form.apply(
            _values(form, faction=f"{name}'s folk", name=name, confirmed=confirmed)
        )
    _opened(saga, rhine)
    assert rhine.meeting is not None
    council = next(
        s for s in meeting.steps(rhine, rhine.meeting) if s.key == "sacred_council"
    )
    values = council.unattended_values(saga, rhine, rhine.meeting)
    confirms = {k: v for k, v in values.items() if k.startswith("confirm_")}
    assert len(confirms) == 2 and all(confirms.values())
    assert council.needs_answer(saga, rhine, rhine.meeting) is True


def test_theban_sentencing_takes_the_march_a_charge_calls_for():
    # Sentences are voted harshest first (TSE p. 35): unattended, the first
    # carries.
    saga = everything_saga()
    thebes = _polity(saga)
    marched = Case(
        "Slaying Kretan 3",
        against="Kretan 1",
        brought_by="Ionian 2",
        charge="A High Crime",
        penalty="Wizard's March",
    )
    fined = Case(
        "Scrying", against="Aegean 1", brought_by="Aegean 2", charge="A Low Crime"
    )
    thebes.cases[:] = [marched, fined]
    _theban_begin(saga, thebes)
    assert thebes.meeting is not None
    thebes.meeting.setdefault("votes", {}).update(
        {c.id: {"for": 10, "against": 2} for c in (marched, fined)}
    )
    values = _step(thebes, "sentences").unattended_values(saga, thebes, thebes.meeting)
    assert values[f"marched_{marched.id}"] is True
    assert values[f"marched_{fined.id}"] is False


def test_the_archai_elect_the_eldest_arche_archon():
    # An arche with no preference votes for the eldest (TSE p. 35).
    saga = everything_saga()
    thebes = _polity(saga)
    thebes.cases.clear()
    _theban_begin(saga, thebes)
    _theban_hold(saga, thebes, "sortition")
    assert thebes.meeting is not None
    archai = [
        o["holder_id"] for o in theban.archai(thebes) if theban_meeting.is_arche(o)
    ]
    eldest = [m.id for m in meeting.eldest_magi(saga, thebes) if m.id in archai]
    values = _step(thebes, "archon_polemarch").unattended_values(
        saga, thebes, thebes.meeting
    )
    assert values["archon"] == eldest[0]


def test_with_no_players_named_the_troupe_s_covenant_magi_are_the_player_magi():
    saga = everything_saga()
    rhine = _rhine(saga)
    for character in saga.characters:
        character.background.player_ids = []
        character.background.everyone_plays = False
    covenant = next(
        c
        for c in saga.covenants
        if c.tribunal_id == rhine.id and world.covenant_magi(saga, c)
    )
    for each in saga.covenants:
        each.played = each is covenant
    assert meeting.player_magi(saga, covenant) == world.covenant_magi(saga, covenant)


def test_a_sigil_held_by_an_absent_player_magus_isn_t_cast():
    saga = everything_saga()
    rhine = _rhine(saga)
    magus = _player_magus(saga, rhine)
    other = Character(
        id="mag_other", name="Bertha", type="magus", covenant_id=magus.covenant_id
    )
    saga.characters.append(other)
    other.background.everyone_plays = True
    other.hermetic.sigil_holder = magus.id
    form = meeting_run.hold_unattended(saga, rhine)
    assert isinstance(form, Form)
    words = " ".join(str(f.value) for f in form.fields())
    assert (
        f"{other.name}'s sigil: held by {magus.name}, who isn't there either, "
        "so it isn't cast." in words
    )


def test_hold_unattended_lists_each_absent_player_magus_s_sigil():
    saga = everything_saga()
    rhine = _rhine(saga)
    magus = _player_magus(saga, rhine)
    form = meeting_run.hold_unattended(saga, rhine)
    assert isinstance(form, Form)
    words = " ".join(str(f.value) for f in form.fields())
    assert f"{magus.name}'s sigil: no one holds it, so it isn't cast." in words
    holder = next(c for c in saga.characters if c.type == "magus" and c is not magus)
    magus.hermetic.sigil_holder = holder.id
    form = meeting_run.hold_unattended(saga, rhine)
    assert isinstance(form, Form)
    words = " ".join(str(f.value) for f in form.fields())
    assert (
        f"{magus.name}'s sigil: held by {holder.name}; the holder's choice on "
        "each case." in words
    )


def test_hold_unattended_is_refused_when_a_player_magus_is_in_the_hall():
    saga = everything_saga()
    rhine = _rhine(saga)
    magus = _player_magus(saga, rhine)
    _opened(saga, rhine)
    hold = meeting.hold(saga, rhine)
    drive(hold, lambda q: _values(q) if isinstance(q, Form) else CANCELLED)  # type: ignore[arg-type]
    assert rhine.meeting is not None and "attendance" in rhine.meeting.get("done", [])
    refused = meeting_run.hold_unattended(saga, rhine)
    assert isinstance(refused, Refuse)
    assert magus.name in refused.why


def test_hold_unattended_is_refused_when_every_die_is_entered(
    monkeypatch: pytest.MonkeyPatch,
):
    saga = everything_saga()
    saga.who_rolls = entered_dice.EVERY_DIE
    # Offered only on a hosted saga: taken as on, as at such a table.
    monkeypatch.setattr(entered_dice, "every", lambda _saga: True)
    refused = meeting_run.hold_unattended(saga, _rhine(saga))
    assert isinstance(refused, Refuse)
    assert "Every die is entered" in refused.why


def test_hold_unattended_starts_the_run_it_is_given():
    saga = everything_saga()
    rhine = _rhine(saga)
    started: list[bool] = []
    form = meeting_run.hold_unattended(saga, rhine, start=lambda: started.append(True))
    assert isinstance(form, Form)
    form.apply({})
    assert started == [True]
    assert rhine.meeting is None


def test_how_each_case_ended_goes_to_the_chronicle():
    saga = everything_saga()
    session = Session("evening")
    saga.sessions.append(session)
    chronicle.forget_open()
    chronicle.path_of(saga, session).unlink(missing_ok=True)
    chronicle.begin(saga, session, by=HOST)
    rhine = _rhine(saga)
    lines = meeting_run.unattended(saga, rhine)
    said = [
        e.body.get("words", "")
        for e in chronicle.read(saga, session).entries
        if e.kind == chronicle.MESSAGE
    ]
    assert said and said[-1] == "\n".join(lines)


def test_app_answers_takes_a_question_s_default_and_leaves_the_rest():
    go_on = Confirm(
        "Round 1", lambda: None, yes_label="Go on", yes_safe=True, default="Go on"
    )
    assert meeting_run.app_answers(go_on) == go_on.reply("Go on")
    assert meeting_run.app_answers(Confirm("Strike it?", lambda: None)) is CANCELLED
