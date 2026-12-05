"""Holding a Tribunal meeting's steps with no one filling in the forms.

Quick hold holds every step in turn that needs no answer, and stops at
the first that does (Step.needs_answer), opening it as Hold would. Hold
unattended, for a meeting no player magus attends, holds the whole
meeting from the roll call to the Closing, each step answered as the
book has it (Step.unattended_values), and posts how each case ended to
the Session's Chronicle.

Who answers a step's questions is a parameter (Strategy reduced to a
function), `app_answers` by default: it saves each form as it stands and
takes each question's safe default. The unattended run holds a step at a
time (`Unattended`), so the desktop can show each step in the step bar as
it is held.

SOURCE: a magus who stays away votes only by proxy (Houses of Hermes:
True Lineages p. 48). Hibernia's Sacred Council confirms each faction's
ambassador (The Contested Isle p. 32); the Rhine's rite introduces the new
magi and confers their sigils (Guardians of the Forests pp. 26-27); the
Theban polity votes sentences harshest first, and an arche with no
preference votes for the eldest archon (The Sundered Eagle p. 35). The
Greater Alps ostracism (Sanctuary of Ice pp. 11-12) has no book default:
unattended, it counts no sherds, so no one is ostracised, and the closing
lines say so (Step.left_undone, a hook each step may fill in).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from . import at_table, chronicle, entered_dice, host_table, tribunal_proxies, tribunals
from . import meeting as core
from .commands import (
    CANCELLED,
    Act,
    Command,
    Confirm,
    Form,
    Outcome,
    Question,
    Refuse,
    Then,
    drive,
    notes,
)
from .form_spec import DialogField, FieldError
from .markup import escape, plain, plural
from .models import Case, Character, Saga, Tribunal
from .rules import sigils
from .sheets import tribunal as tribunal_sheet

QUICK_HOLD = "Quick hold"
HOLD_UNATTENDED = "Hold unattended"
#: Said after how each case ended when no Session is under way.
NOT_POSTED = (
    "No Session is under way, so this isn't in the Chronicle: the Diary has "
    "the minutes."
)


class Stopped(Exception):
    """A question the app can't answer as it stands: why, in plain words."""


def app_answers(question: Question) -> object:
    """The app's answer to `question`: a form saved as it stands, a
    question's safe default (Go on, Next round); anything else is left
    unanswered (CANCELLED). Stopped when a form can't be saved as it
    stands."""
    if isinstance(question, Form):
        try:
            values = core.saved_as_it_stands(question.fields())
        except FieldError as problem:
            raise Stopped(f"{plain(question.title)}: {problem}") from None
        why = question.validate(values) if question.validate is not None else None
        if why:
            raise Stopped(f"{plain(question.title)}: {plain(why)}")
        return values
    if isinstance(question, Confirm) and question.default:
        return question.reply(question.default)
    return CANCELLED


def _held_with_no_form(
    saga: Saga, tribunal: Tribunal, step: core.Step, unattended: bool
) -> Any:
    """Hold `step` (not a case's) as its form saved would, with the
    answers Hold unattended gives it (`unattended`) or as the form stands:
    what it asks next, if anything."""
    meeting = tribunal.meeting
    assert meeting is not None
    try:
        values = (
            step.unattended_values(saga, tribunal, meeting)
            if unattended
            else core.saved_as_it_stands(step.fields(saga, tribunal, meeting))
        )
    except FieldError as problem:
        return Refuse(step.title, escape(str(problem)))
    why = step.validate(meeting, values)
    if why:
        return Refuse(step.title, escape(why))
    asked = step.apply(saga, tribunal, meeting, values)
    if not step.under_way(meeting):
        core._mark_held(saga, tribunal, meeting, step)
    return asked


def hold_step(
    saga: Saga,
    tribunal: Tribunal,
    ask: Callable[[Question], object] = app_answers,
    *,
    unattended: bool = True,
) -> str | None:
    """Hold the step in hand of the meeting being held, `ask` answering
    whatever it asks: a case as the step bar's Hold holds it (its debate
    rolled, its vote as it stands), any other step with Hold unattended's
    answers (`unattended`) or as its form stands. None once it is held,
    else why it wasn't. It never goes on to the next step's form: a
    question asked once the step is held is left unanswered."""
    meeting = tribunal.meeting
    if meeting is None:
        return "No meeting is being held."
    step = core.current(tribunal, meeting)
    if isinstance(step, core.Hearing | core.Vote):
        first: object = core.hold_the_case(saga, tribunal)
    else:
        first = Act(
            lambda: _held_with_no_form(saga, tribunal, step, unattended), step.title
        )

    def finished() -> bool:
        return tribunal.meeting is not meeting or core.held(meeting, step)

    def answer(question: Question) -> object:
        # Holding a step opens the next one's form: this run holds that
        # one itself, with its own answers.
        return CANCELLED if finished() else ask(question)

    try:
        outcome = _played(first, answer)
    except Stopped as stopped:
        return str(stopped)
    if isinstance(outcome, Refuse):
        return plain(outcome.why)
    if not finished():
        return f"{step.title} was left unheld."
    return None


def _played(first: object, ask: Callable[[Question], object]) -> Outcome:
    """`first` run to its end, each step it keeps (Then) run on in turn."""
    outcome = drive(first, ask)
    while isinstance(outcome, Then):
        outcome = drive(outcome.step, ask)
    return outcome


# -- Quick hold --


def quick_hold_is_hold(tribunal: Tribunal) -> bool:
    """Whether Quick hold is Hold here: at the roll call (which opens the
    meeting, the troupe saying who is there) or with a debate under way."""
    return core.at_roll_call(tribunal) or core.debate_under_way(tribunal) is not None


def quick_hold(saga: Saga, tribunal: Tribunal) -> Command:
    """Quick hold: each step that needs no answer held in turn, as it
    stands, until one does, which is opened as Hold opens it (a hearing is
    left for its panel). Where it is Hold (quick_hold_is_hold), Hold."""
    if quick_hold_is_hold(tribunal):
        return core.hold(saga, tribunal)

    def run() -> Any:
        count, why = 0, None
        while (meeting := tribunal.meeting) is not None:
            step = core.current(tribunal, meeting)
            if core.held(meeting, step) or step.needs_answer(saga, tribunal, meeting):
                break
            why = hold_step(saga, tribunal, unattended=False)
            if why is not None:
                break
            count += 1
        said = f"Quick hold held {plural(count, 'step')}."
        meeting = tribunal.meeting
        if why is not None:
            return notes(said, f"It stopped: {escape(why)}")
        if meeting is None:
            return notes(said, "The meeting is closed.")
        step = core.current(tribunal, meeting)
        if isinstance(step, core.Hearing):
            return notes(
                said, f"{escape(step.title)} waits for you: hold it from its panel."
            )
        # As the step bar's Hold opens it: a vote held as it stands, asking
        # only what it must; any other step's form.
        opens = (
            core.hold_the_case(saga, tribunal)
            if isinstance(step, core.Vote)
            else core.hold(saga, tribunal)
        )
        return Then(opens).telling(said)

    return Act(run, title=QUICK_HOLD)


def quick_hold_tip(tribunal: Tribunal) -> str:
    """What Quick hold does here, for its tooltip."""
    if tribunal.meeting is None:
        return "Call the roll, which opens the meeting."
    return (
        "Hold each step that needs no answer, as it stands, and stop at the "
        "first that does."
    )


# -- Hold unattended --


def tribunal_player_magi(saga: Saga, tribunal: Tribunal) -> list[Character]:
    """The player magi of the Tribunal's covenants (meeting.player_magi),
    all absent from a meeting held unattended."""
    return [
        magus
        for covenant in tribunals.covenants_of(saga, tribunal)
        for magus in core.player_magi(saga, covenant)
    ]


def _proxy_line(
    saga: Saga, tribunal: Tribunal, magus: Character, absent: list[Character]
) -> str:
    """Who holds `magus`'s sigil and how they are to cast it; `absent`,
    the player magi who aren't there."""
    # A Tremere's parens holds it unless it was given (sigils.sigil_holder).
    holder, held_by = sigils.sigil_holder(saga, magus)
    if not holder:
        return f"{magus.name}'s sigil: no one holds it, so it isn't cast."
    if held_by is not None and held_by in absent:
        return (
            f"{magus.name}'s sigil: held by {holder}, who isn't there either, "
            "so it isn't cast."
        )
    titles = {c.id: c.title for c in tribunal.cases}
    directions = [
        f"{titles[case_id]}: {tribunal_proxies.DIRECTION_WORDS.get(how, how)}"
        for case_id, how in magus.hermetic.proxy_directions.items()
        if case_id in titles
    ]
    told = "; ".join(directions) if directions else "the holder's choice on each case"
    return f"{magus.name}'s sigil: held by {holder}; {told}."


def _present_player_magus(saga: Saga, tribunal: Tribunal) -> Character | None:
    """A player magus the roll call held has present, if any."""
    meeting = tribunal.meeting
    if meeting is None or not core.held(meeting, core.steps(tribunal, meeting)[0]):
        return None
    for covenant in tribunals.covenants_of(saga, tribunal):
        here = core.named_present(saga, meeting, covenant)
        for magus in core.player_magi(saga, covenant):
            if magus in here:
                return magus
    return None


def hold_unattended(
    saga: Saga, tribunal: Tribunal, start: Callable[[], Any] | None = None
) -> Command:
    """Hold unattended: a form listing each absent player magus's sigil,
    who holds it and how it is to be cast, then the whole meeting held
    with no forms. `start` begins the run (the desktop's, a step at a
    time); by default it is held at once (`unattended`)."""
    title = HOLD_UNATTENDED
    if entered_dice.every(saga):
        return Refuse(
            title,
            "Every die is entered in this saga, so the app can't roll the "
            "debates: hold the meeting step by step.",
        )
    if core.debate_under_way(tribunal) is not None:
        return Refuse(title, "A debate is under way: play it on, or end it, first.")
    present = _present_player_magus(saga, tribunal)
    if present is not None:
        return Refuse(
            title,
            f"{escape(present.name)} is in the hall: Hold unattended is for a "
            "meeting no player magus attends.",
        )

    def fields() -> list[DialogField]:
        magi = tribunal_player_magi(saga, tribunal)
        found = [
            DialogField(
                "_what",
                "",
                "info",
                "The whole meeting is held with no forms: no player magus "
                "attends, each step takes the book's default, and each case's "
                "outcome goes to the Chronicle.",
            )
        ]
        if not magi:
            found.append(
                DialogField("_none", "", "info", "No player magus belongs here.")
            )
        found += [
            DialogField(
                f"_proxy_{m.id}",
                "",
                "info",
                escape(_proxy_line(saga, tribunal, m, magi)),
            )
            for m in magi
        ]
        return found

    def apply(_values: dict[str, Any]) -> Any:
        if start is not None:
            return start()
        return notes(*(escape(line) for line in unattended(saga, tribunal)))

    return Form(title, fields, apply, save_label="Hold", help_id="hold-tribunal")


@dataclass
class Unattended:
    """Hold unattended, a step at a time, so the desktop can show each in
    the step bar: made, it opens the meeting if none is; `step` holds the
    step in hand, `finish` tells how each case ended and posts it to the
    Chronicle."""

    saga: Saga
    tribunal: Tribunal
    stopped: str = ""

    def __post_init__(self) -> None:
        self.cases: list[Case] = list(tribunal_sheet.heard_cases(self.tribunal))
        #: What the steps this run held left the storyguide to do
        #: (Step.left_undone): a step held by hand before it says nothing.
        self.undone: list[str] = []
        if self.tribunal.meeting is None:
            self.tribunal.meeting = core._begin(self.saga, self.tribunal)
        meeting = self.tribunal.meeting
        self.when = f"{meeting.get('season', '')} {meeting.get('year', '')}".strip()

    @property
    def done(self) -> bool:
        return self.tribunal.meeting is None or bool(self.stopped)

    def now(self) -> str:
        """The step bar's line while it runs: the step in hand."""
        meeting = self.tribunal.meeting
        if meeting is None:
            return "Held unattended: the meeting is closed."
        number, count, _ = core.position(
            self.tribunal, meeting, core.current(self.tribunal, meeting)
        )
        return (
            f"Holding unattended, step {number} of {count}: "
            f"{core.now_text(self.tribunal, meeting)}"
        )

    def step(self) -> None:
        """Hold the step in hand; `stopped` says why, if it wasn't. What
        holding it left the storyguide to do is kept for `lines`."""
        if self.done:
            return
        meeting = self.tribunal.meeting
        assert meeting is not None
        step = core.current(self.tribunal, meeting)
        why = hold_step(self.saga, self.tribunal)
        if why is not None:
            self.stopped = why
            return
        undone = step.left_undone(self.saga, self.tribunal, meeting)
        if undone:
            self.undone.append(undone)

    def lines(self) -> list[str]:
        """A line saying how the run went, what it left the storyguide to
        do (first, so a long docket cut to the Chronicle's limit keeps it),
        then how each case ended, a line each."""
        name = tribunals.title(self.tribunal)
        head = (
            f"{name} met unattended, {self.when}."
            if not self.stopped
            else f"{name} was held unattended, {self.when}, until it stopped: "
            f"{self.stopped}"
        )
        return [
            head,
            *self.undone,
            *(f"{case.title}: {_ended(case)}" for case in self.cases),
        ]

    def finish(self) -> list[str]:
        """The lines (`lines`), posted to the Chronicle of a Session under
        way; a line more when they couldn't be."""
        found = self.lines()
        problem = post(self.saga, found)
        return [*found, problem] if problem else found


def _ended(case: Case) -> str:
    outcome = case.outcome.strip()
    return outcome.rstrip(".") + "." if outcome else "no ruling."


def post(saga: Saga, lines: list[str]) -> str:
    """Post `lines` to the Chronicle of the Session under way, on the
    host's own computer: "" once posted (or at a seat, whose host posts),
    else why not."""
    if at_table.seat() is not None:
        return ""
    session = chronicle.under_way(saga)
    if session is None:
        return NOT_POSTED
    words = "\n".join(lines)
    if len(words) > chronicle.MESSAGE_LIMIT:
        words = words[: chronicle.MESSAGE_LIMIT - 1] + "…"
    problem = host_table.HostTable(saga, session, chronicle.here()).say(words, (), ())
    return f"The Chronicle wasn't told: {problem}" if problem else ""


def unattended(saga: Saga, tribunal: Tribunal) -> list[str]:
    """The whole meeting held unattended at once (Unattended): how each
    case ended."""
    run = Unattended(saga, tribunal)
    while not run.done:
        run.step()
    return run.finish()


__all__ = [
    "HOLD_UNATTENDED",
    "NOT_POSTED",
    "QUICK_HOLD",
    "Stopped",
    "Unattended",
    "app_answers",
    "hold_step",
    "hold_unattended",
    "quick_hold",
    "quick_hold_is_hold",
    "quick_hold_tip",
    "tribunal_player_magi",
    "unattended",
]
