"""Holding a Tribunal: the step order, step forms, hall views and ops."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Any

from .. import acta, tribunal_packages, tribunals, world
from ..blocs import AGAINST
from ..commands import Act, Command, Confirm, Form, Refuse, SectionOps, Then, followed
from ..form_spec import DialogField
from ..grids import Grid
from ..markup import escape, plural
from ..models import (
    CASE_DECIDED,
    Attitude,
    Case,
    Character,
    Covenant,
    Meeting,
    Reason,
    Ruling,
    Saga,
    TreasuryEntry,
    Tribunal,
    TribunalDiaryEntry,
)
from ..references import Fact
from ..rules import hermetic_law
from ..sections import BUSINESS_SECTION, VOTE_SECTION
from ..sheets import tribunal as tribunal_sheet
from ..tribunal_packages import Envoy
from .attendance import Attendance
from .base import (
    SET_ASIDE,
    Step,
    StepBar,
    _begin,
    _flow,
    _join,
    _next,
    _party,
    _then_or_end,
    _when,
    absent,
    call_the_vote,
    carried,
    certamen_winner,
    day_name,
    day_of,
    days,
    hall,
    held,
    leanings,
    present,
    present_text,
    quorum,
    record,
    ruling,
    seat_casts,
    settled,
    shows,
    tally,
    voters,
    write_minutes,
)
from .closing import Closing
from .elections import Elections
from .hearing import Hearing, _as_it_stands, _resume, debate_under_way, roll_the_debate
from .host_by_lot import HostByLot
from .opening import Opening
from .rulings import Rulings, fine_text, parties, ruling_of
from .succession import Succession
from .treasury import Treasury
from .vote import Vote


def _then(step: Any, after: Callable[[], Any]) -> Any:
    """`step`, with `after()` run once it and every form it leads to are
    saved, or a question it asks answered (None: at once)."""
    if step is None:
        return after()
    if isinstance(step, Form):
        return followed(step, lambda done: _then(done, after))
    if isinstance(step, Then):
        return replace(step, step=_then(step.step, after))
    if isinstance(step, Confirm):
        yes = step.apply
        return replace(
            step,
            apply=lambda: _then(yes(), after),
            others=tuple(
                replace(a, apply=lambda given=a.apply: _then(given(), after))
                for a in step.others
            ),
        )
    return step


def votes_of(
    saga: Saga,
    tribunal: Tribunal,
    meeting: Meeting,
    voter: Covenant | Envoy,
    held: dict[str, list[Character]] | None = None,
) -> int:
    """A voter's votes in the hall: a covenant's seats that vote, an
    envoy's own and the sigils they carry."""
    if isinstance(voter, Envoy):
        return 1 + voter.proxies
    return sum(present(saga, tribunal, meeting, voter, held))


def at_roll_call(tribunal: Tribunal) -> bool:
    """Whether the roll is being called: no meeting opened yet, or one
    whose roll call is still the step in hand."""
    meeting = tribunal.meeting
    return meeting is None or current(tribunal, meeting).key == "attendance"


def at_the_roll(tribunal: Tribunal, change: Callable[[], Any]) -> Command:
    """A change made in the hall to the roll: made while the roll is
    called, refused once it has been held."""
    if not at_roll_call(tribunal):
        return Refuse(
            "The roll call",
            "The roll has been called: who is present can't change now.",
        )
    return Act(change)


def _form_of(saga: Saga, tribunal: Tribunal, step: Step | None) -> Form | None:
    """The form holding goes on to at `step`: none after the last step,
    nor at a case's hearing or vote, which its panel on the Meeting page
    holds."""
    if step is None or isinstance(step, (Hearing, Vote)):
        return None
    return step_form(saga, tribunal, step)


def _onward(saga: Saga, tribunal: Tribunal, step: Step) -> Then | None:
    """On from `step`, once held, to the next step's form (None with the
    meeting over, after the last step, or at a case)."""
    if tribunal.meeting is None:
        return None
    return _then_or_end(
        _form_of(saga, tribunal, next_step(tribunal, tribunal.meeting, step))
    )


def hold_the_vote(saga: Saga, tribunal: Tribunal) -> Command:
    """Hold the vote: the case put to the vote is voted on with each
    covenant's leaning as it stands, as its form saved as it stands would;
    a tie asks only how the Praeco casts."""
    now = _case_step(tribunal)
    meeting = tribunal.meeting
    if not isinstance(now, Vote) or meeting is None:
        return Refuse("Hold the vote", "No case is put to the vote.")
    fields = now.fields(saga, tribunal, meeting)
    values = _as_it_stands(fields)
    lean = leanings(saga, tribunal, meeting, now.case)

    def held(tie: str) -> Any:
        # What it asks (a betrayed proxy's case) comes first, as at Save.
        asked = now.apply(saga, tribunal, meeting, {**values, "tie": tie})
        _mark_held(saga, tribunal, meeting, now)
        return _then(asked, lambda: _onward(saga, tribunal, now))

    yes, no, _abstain = tally(saga, tribunal, meeting, now.case, lean)
    if yes != no:
        return Act(lambda: held(""), title="Hold the vote")
    tie_field = next(f for f in fields if f.key == "tie")
    return Form(
        f"The vote: {escape(now.case.title)}",
        lambda: [
            DialogField("_tied", "", "info", f"The votes are tied, {yes} to {no}."),
            replace(tie_field, show_if=None),
        ],
        lambda chosen: held(chosen.get("tie") or AGAINST),
        save_label="Hold the vote",
        help_id="hold-tribunal",
    )


def hold_the_case(saga: Saga, tribunal: Tribunal) -> Command:
    """Hold the case in hand, as the step bar's Hold does: a vote is held
    as it stands (hold_the_vote), a hearing or a debate under way rolled
    to its end (roll_the_debate). No case's form is opened."""
    now = _case_step(tribunal)
    if isinstance(now, Vote):
        return hold_the_vote(saga, tribunal)
    if isinstance(now, Hearing):
        return roll_the_debate(saga, tribunal)
    return Refuse("Hold", "No case is in hand.")


def hold_tip(tribunal: Tribunal) -> str:
    """What the step bar's Hold does at the step in hand, for its tooltip:
    at a case it holds it with no form (hold_the_case), at any other step
    it opens the step's form."""
    if tribunal.meeting is None:
        return "Call the roll, which opens the meeting."
    now = _case_step(tribunal)
    if isinstance(now, Vote):
        return "Hold the vote as it stands."
    if isinstance(now, Hearing):
        if debate_under_way(tribunal) is not None:
            return "Hold the hearing: roll the rest of its debate."
        return "Hold the hearing: roll its debate."
    return "Hold the step in hand: open its form."


#: The package steps the core knows how to hold, by name: what the list
#: calls each, its kind, and when it is held: on the first day after the
#: attendance ("opening"), or on the last day before the rulings ("end")
#: or just before the closing ("closing").
_PACKAGE_STEPS: dict[str, tuple[str, type[Step], str]] = {
    "elections": ("Elections", Elections, "end"),
    "succession": ("The Praeco's succession", Succession, "opening"),
    "host_by_lot": ("The next host, by lot", HostByLot, "closing"),
}


#: The steps that fill the Tribunal's offices, so the Acta lists them.
OFFICE_STEPS = {"elections", "sortition", "archon_polemarch"}


def register_step(name: str, title: str, kind: type[Step], when: str) -> None:
    """Makes a package's own step one the meeting can hold, under the name
    its package lists in meeting_steps."""
    _PACKAGE_STEPS[name] = (title, kind, when)


def steps(tribunal: Tribunal, meeting: Meeting) -> list[Step]:
    """The order of business, in the order it is held."""
    last = days(meeting)
    added: dict[str, list[Step]] = {"opening": [], "end": [], "closing": []}
    for name in tribunal_packages.of(tribunal).meeting_steps:
        title, kind, when = _PACKAGE_STEPS.get(name, (name.title(), Step, "end"))
        added[when].append(kind(name, title, 1 if when == "opening" else last))
    found: list[Step] = [
        Attendance("attendance", "The roll call and proxies", 1),
        Opening("opening", "Opening and the oaths", 1),
        *added["opening"],
    ]
    cases = sorted(
        tribunal_sheet.heard_cases(tribunal), key=lambda c: day_of(meeting, c)
    )
    for case in cases:
        found.append(Hearing(case, day_of(meeting, case)))
        if not settled(meeting, case) and certamen_winner(meeting, case) is None:
            found.append(Vote(case, day_of(meeting, case)))
    found += [
        *added["end"],
        Rulings("rulings", "Rulings and fines", last),
        Treasury("treasury", "Treasury and vis", last),
        *added["closing"],
        Closing("closing", "Closing", last),
    ]
    return found


def current(tribunal: Tribunal, meeting: Meeting) -> Step:
    """The step in hand: the first not yet held."""
    found = steps(tribunal, meeting)
    return next((s for s in found if not held(meeting, s)), found[-1])


def now_text(tribunal: Tribunal, meeting: Meeting) -> str:
    """ "The Second Day › Fengheld v. Arnhaven"."""
    step = current(tribunal, meeting)
    return f"{day_name(step.day)} › {step.title}"


def write_free_proxies(
    saga: Saga, tribunal: Tribunal, meeting: Meeting, step: Step
) -> None:
    """A vote's minutes keep whose sigils were cast as their holders chose
    (owner to holder), for each owner to disown afterwards
    (tribunal_proxies; HoH: TL p. 48)."""
    if not isinstance(step, Vote):
        return
    entry_id = meeting.get("minutes", {}).get(step.key)
    entry = next((e for e in tribunal.diary if e.id == entry_id), None)
    if entry is None:
        return
    entry.free_proxies = {
        c.owner_id: c.holder_id
        for _voter, _seats, casts in seat_casts(saga, tribunal, meeting, step.case)
        for c in casts
        if c.free and c.owner_id and c.holder_id
    }


#: What is told when a step is held (Observer): each gets the step just
#: held, after it is marked held. The minutes are the first.
LISTENERS: list[Callable[[Saga, Tribunal, Meeting, Step], None]] = [
    write_minutes,
    write_free_proxies,
]


def _decide(saga: Saga, tribunal: Tribunal, meeting: Meeting) -> None:
    """Each case with a ruling is decided, and what its ruling says is
    written: the Peripheral Code, the fine owed to the treasury, and the
    party's attitude."""
    year, season = _when(saga, meeting)
    for case in tribunal_sheet.heard_cases(tribunal):
        if not case.outcome.strip():
            continue
        case.status = CASE_DECIDED
        kept = ruling_of(meeting, case)
        if kept.get("term"):
            case.term_ends_year = year + int(kept["term"])
            case.term_ends_season = season or "Summer"
            case.term_docketed = False
        if kept.get("code"):
            tribunal.rulings.append(Ruling(case.title, year, case.outcome, case.id))
        if kept.get("marched"):
            hermetic_law.renounce(saga, tribunal, case, year)
        if kept.get("fine"):
            art = kept.get("art") or ""
            tribunal.treasury.append(
                TreasuryEntry(
                    "fine" if art else "silver",
                    kept["fine"],
                    art=art,
                    who=kept.get("who", ""),
                    case_id=case.id,
                    note="" if art else "a fine, owed",
                )
            )
        change = int(kept.get("attitude") or 0)
        pair = parties(saga, case)
        if change and pair is not None:
            other, player = pair
            attitude = world.attitude_toward(other, player.id)
            if attitude is None:
                attitude = Attitude(player.id, 0)
                other.attitudes.append(attitude)
            attitude.reasons.append(
                Reason(f"Ruled on at Tribunal: {case.title}", change, year, season)
            )


def acta_text(saga: Saga, tribunal: Tribunal, meeting: Meeting) -> str:
    """The Acta, built from the meeting (acta.ActaBuilder)."""
    year, season = _when(saga, meeting)
    builder = acta.ActaBuilder().heading(
        tribunals.title_text(tribunal.name), meeting.get("place", ""), season, year
    )
    attending = [
        c.name
        for c in tribunals.covenants_of(saga, tribunal)
        if sum(present(saga, tribunal, meeting, c)) > 0
    ]
    builder.attendance(attending, present_text(saga, tribunal, meeting))
    for case in tribunal_sheet.heard_cases(tribunal):
        if case.outcome.strip():
            kept = ruling_of(meeting, case)
            fine = fine_text(kept) if kept.get("fine") else ""
            builder.ruling(case.title, case.outcome, fine, kept.get("who", ""))
    if OFFICE_STEPS & set(meeting.get("done", [])):
        for office in tribunal_packages.entries(tribunal, tribunal.package, "archai"):
            holder = saga.character(office.get("holder_id"))
            if holder is not None:
                term = office.get("term_ends")
                builder.office(
                    office.get("office") or "to an office",
                    holder.name,
                    str(term) if term else "",
                )
    witnesses = [
        c.name
        for c in (
            saga.character(tribunal.praeco_id),
            saga.character(tribunal.quaesitor_id),
        )
        if c is not None
    ]
    return builder.witnesses(witnesses).text()


def _close(saga: Saga, tribunal: Tribunal, meeting: Meeting) -> None:
    """The meeting ends: its rulings are written, the Acta goes into the
    Diary, and the next meeting is set."""
    year, season = _when(saga, meeting)
    text = acta_text(saga, tribunal, meeting)
    _decide(saga, tribunal, meeting)
    tribunal.diary.append(
        TribunalDiaryEntry(
            year,
            season,
            acta.title(tribunals.title_text(tribunal.name), season, year),
            text,
        )
    )
    tribunal.next_year = _next(tribunal, meeting)
    tribunal.next_season = meeting.get("season") or tribunal.next_season
    tribunal.meeting = None


def position(
    tribunal: Tribunal, meeting: Meeting, step: Step
) -> tuple[int, int, Step | None]:
    """Where `step` stands in the order of business: its number, how many
    steps there are, and the next one (None after the last)."""
    found = steps(tribunal, meeting)
    keys = [s.key for s in found]
    index = keys.index(step.key) if step.key in keys else len(found) - 1
    following = found[index + 1] if index + 1 < len(found) else None
    return index + 1, len(found), following


def next_step(tribunal: Tribunal, meeting: Meeting, step: Step) -> Step | None:
    """The step holding `step` leads to: the one after it, or (when that
    was held already) the step in hand; None after the Closing."""
    if isinstance(step, Closing):
        return None
    _number, _count, following = position(tribunal, meeting, step)
    if following is not None and not held(meeting, following):
        return following
    in_hand = current(tribunal, meeting)
    if held(meeting, in_hand) or in_hand.key == step.key:
        return None
    return in_hand


def guide_lines(
    saga: Saga,
    tribunal: Tribunal,
    meeting: Meeting,
    step: Step,
    markup: bool = True,
) -> list[str]:
    """What the app works out at `step` and what your entries change: the
    details panel's markup lines, or (`markup` False) the form head's
    plain ones."""
    worked, entered = step.guide(saga, tribunal, meeting)

    def line(head: str, words: str) -> str:
        if not words:
            return ""
        return f"[b]{head}[/] {escape(words)}" if markup else f"{head} {words}"

    return [
        found
        for found in (
            line("Worked out for you:", worked),
            line("What you enter changes:", entered),
        )
        if found
    ]


#: The key of a step form's What happens toggle among its values: on, the
#: form shows how saving goes on and what the step works out and changes.
WHAT_HAPPENS = "what_happens"


def _intro(
    saga: Saga, tribunal: Tribunal, meeting: Meeting, step: Step
) -> list[DialogField]:
    """The head of a step's form: one line, where it stands and what
    follows; then, while What happens is on, how saving goes on and its
    guide."""
    number, count, _following = position(tribunal, meeting, step)
    following = next_step(tribunal, meeting, step)
    # How saving goes on, under What happens; none where the line says it.
    going_on: list[str] = []
    if isinstance(step, Closing):
        then = "Closing ends the meeting."
        going_on = ["Saving holds it and closes the meeting."]
    elif following is None:
        then = "Saving holds it."
    else:
        then = f"Next: {following.title}."
        going_on = [
            "Saving holds it and opens the next step. "
            "Cancel to stop; the meeting waits at the step in hand."
        ]
    lines = [*going_on, *guide_lines(saga, tribunal, meeting, step, markup=False)]

    def what_happens_on(values: dict[str, Any]) -> bool:
        return bool(values.get(WHAT_HAPPENS))

    return [
        DialogField(WHAT_HAPPENS, "What happens", "toggle", False),
        DialogField("_where", "", "info", f"Step {number} of {count}. {then}"),
        *(
            DialogField(f"_guide_{i}", "", "info", line, show_if=what_happens_on)
            for i, line in enumerate(lines)
        ),
    ]


def _mark_held(saga: Saga, tribunal: Tribunal, meeting: Meeting, step: Step) -> None:
    """`step` held: marked done, its minutes written, and the Closing
    ending the meeting."""
    done = meeting.setdefault("done", [])
    if step.key not in done:
        done.append(step.key)
    for listener in LISTENERS:
        listener(saga, tribunal, meeting, step)
    if isinstance(step, Closing):
        _close(saga, tribunal, meeting)


def step_form(
    saga: Saga,
    tribunal: Tribunal,
    step: Step,
    meeting: Meeting | None = None,
) -> Form:
    """Hold `step` of the meeting being held (or of `meeting`, a new one
    its roll call begins): its form; on saving it (and any form it asks
    next, such as a ruling's blanks) the step is marked held and the next
    step's form opens (commands.Then); the Closing ends the meeting."""
    record = meeting if meeting is not None else tribunal.meeting
    assert record is not None

    def validate(values: dict[str, Any]) -> str | None:
        # A debate under way is played out or ended first: another step,
        # or this hearing again, would begin a second debate or count its
        # half-played levels.
        debating = debate_under_way(tribunal) if meeting is None else None
        if debating is not None:
            return (
                f"The debate on {debating.title} is under way: play it on with "
                "Next round, or End debate, first."
            )
        return step.validate(record, values)

    def go_on() -> Any:
        return _onward(saga, tribunal, step)

    def apply(values: dict[str, Any]) -> Any:
        tribunal.meeting = record
        asked = step.apply(saga, tribunal, record, values)
        if step.under_way(record):
            return asked  # held when what it began ends (a debate)
        _mark_held(saga, tribunal, record, step)
        return _then(asked, go_on)

    number, count, _following = position(tribunal, record, step)
    heading = (
        f"Hold Tribunal: {tribunals.title(tribunal)}"
        if meeting is not None
        else f"Step {number} of {count}: {day_name(step.day)}, {step.title}"
    )
    return Form(
        heading,
        lambda: [
            *_intro(saga, tribunal, record, step),
            *step.fields(saga, tribunal, record),
        ],
        apply,
        validate=validate,
        live=lambda values: step.live(saga, tribunal, record, values),
        save_label=step.save_label(),
        help_id="hold-tribunal",
    )


def hold(saga: Saga, tribunal: Tribunal) -> Command:
    """Hold Tribunal: the step in hand, or (with no meeting being held)
    a new meeting's Opening; cancelling that holds none. A debate under
    way goes on where it stands."""
    if tribunal.meeting is not None:
        debating = debate_under_way(tribunal)
        if debating is not None:
            return _resume(saga, tribunal, debating)
        return step_form(saga, tribunal, current(tribunal, tribunal.meeting))
    meeting = _begin(saga, tribunal)
    return step_form(saga, tribunal, steps(tribunal, meeting)[0], meeting)


def step_bar(saga: Saga, tribunal: Tribunal) -> StepBar:
    """The bar over the meeting (Facade): it asks the meeting which step
    is in hand rather than reading its steps."""
    meeting = tribunal.meeting
    if meeting is None:
        return StepBar("Not yet opened: Hold calls the roll and opens it.", False)
    number, count, _following = position(tribunal, meeting, current(tribunal, meeting))
    return StepBar(f"Step {number} of {count}: {now_text(tribunal, meeting)}", True)


def facts(saga: Saga, tribunal: Tribunal) -> list[Fact]:
    """Where it is held, the step after the one in hand (the step bar
    names that one), the votes in the hall and the quorum."""
    meeting = record(saga, tribunal)
    held_at = Fact("Held at", meeting.get("place") or "(not set)")
    if tribunal.meeting is None:
        return [held_at]
    following = next_step(tribunal, meeting, current(tribunal, meeting))
    return [
        held_at,
        Fact(
            "Then",
            following.title if following is not None else "the meeting closes",
        ),
        Fact("Present", present_text(saga, tribunal, meeting)),
        Fact("Quorum", quorum(saga, tribunal, meeting)),
    ]


def business_title(saga: Saga, tribunal: Tribunal) -> str:
    count = days(record(saga, tribunal))
    return f"Order of Business ({count} day{'' if count == 1 else 's'})"


def business_grid(saga: Saga, tribunal: Tribunal) -> Grid:
    """The steps by day, each day a heading over its steps (keyed by
    their place in the order of business), each marked held ✓, in hand ▶
    or to come."""
    meeting = record(saga, tribunal)
    now = current(tribunal, meeting).key if tribunal.meeting is not None else None
    rows: list[list[str]] = []
    keys: list[int | None] = []
    styles: dict[tuple[int, int], str] = {}
    shown_day = 0
    for index, step in enumerate(steps(tribunal, meeting)):
        if step.day != shown_day:
            rows.append([day_name(step.day), ""])
            keys.append(None)
            shown_day = step.day
        row = len(rows)
        if held(meeting, step):
            mark = "✓ held"
        elif step.key == now:
            mark = "▶ in hand"
            styles[(row, 0)] = styles[(row, 1)] = "b"
        else:
            mark = "to come"
            styles[(row, 1)] = "$label"
        rows.append([step.title, mark])
        keys.append(index)
    return Grid(["Step", ""], rows, keys, "", styles, caps=[44, 9])


def _attending(
    saga: Saga, tribunal: Tribunal, meeting: Meeting, voter: Covenant | Envoy
) -> list[str]:
    """A voter's magi, those absent, the proxies it carries and its votes
    in the hall (an envoy has no roll: its own vote and the sigils it
    carries)."""
    if isinstance(voter, Envoy):
        carries = str(voter.proxies) if voter.proxies else ""
        return ["", "", carries, str(votes_of(saga, tribunal, meeting, voter))]
    proxies = carried(tribunal, meeting, voter)
    set_aside = proxies and ruling(meeting, voter) == SET_ASIDE
    votes = str(sum(present(saga, tribunal, meeting, voter)))
    if not shows(saga, tribunal, meeting, voter):
        votes = f"0, no {tribunal_packages.of(tribunal).credential}"
    return [
        str(world.votes(saga, voter)),
        str(absent(saga, meeting, voter)),
        f"{proxies} (set aside)" if set_aside else str(proxies),
        votes,
    ]


def vote_case(saga: Saga, tribunal: Tribunal) -> Case | None:
    """The case the Vote section shows: the one in hand (its debate or
    its vote), else the last voted on, else the first to be heard but one
    settled at its hearing or by certamen, which no vote follows. While
    the roll is called, as with no meeting open, no case is in hand."""
    meeting = record(saga, tribunal)
    if not at_roll_call(tribunal):
        now = current(tribunal, meeting)
        if isinstance(now, (Hearing, Vote)):
            return now.case
    cases = [
        c
        for c in tribunal_sheet.heard_cases(tribunal)
        if not settled(meeting, c) and certamen_winner(meeting, c) is None
    ]
    voted = [c for c in cases if c.id in meeting.get("votes", {})]
    if voted:
        return voted[-1]
    return min(cases, key=lambda c: day_of(meeting, c), default=None)


def vote_title(saga: Saga, tribunal: Tribunal) -> str:
    """ "The Vote: Fengheld v. Keep (23 votes)", or with no case to vote
    on, "The Vote (23 votes in the hall)"."""
    votes, _ = hall(saga, tribunal, record(saga, tribunal))
    counted = plural(votes, "vote")
    case = vote_case(saga, tribunal)
    if case is None:
        return f"The Vote ({counted} in the hall)"
    return f"The Vote: {case.title} ({counted})"


#: The vote table's columns: who is in the hall, then how they vote.
_HALL_COLUMNS = ["Covenant", "Magi", "Absent", "Proxies", "Votes"]
_VOTE_COLUMNS = ["For", "Against", "Undecided", "Note"]


def vote_grid(saga: Saga, tribunal: Tribunal, *, tally_row: bool = False) -> Grid:
    """Each covenant once, as the Praeco calls it: its magi, those absent,
    the proxies it carries and its votes in the hall; then, with a case
    to vote on, its votes for, against and undecided, and those the
    debate swayed; then (`tally_row`) the tally, as a row of the grid.
    Under a secret ballot only who is in the hall: the Hall shows the
    tally kept."""
    case = vote_case(saga, tribunal)
    meeting = record(saga, tribunal)
    rows: list[list[str]] = []
    styles: dict[tuple[int, int], str] = {}
    if case is None or tribunal_packages.secret_ballot(tribunal):
        for voter in voters(saga, tribunal, meeting):
            rows.append([voter.name, *_attending(saga, tribunal, meeting, voter)])
        return Grid(
            _HALL_COLUMNS,
            rows,
            list(range(len(rows))),
            "No covenant belongs to this Tribunal yet.",
            caps=[22, 4, 6, 13, 0],
        )
    called = list(call_the_vote(saga, tribunal, meeting, case))
    note_column = len(_HALL_COLUMNS) + 3
    for index, c in enumerate(called):
        note = ""
        if _party(c.covenant, case.brought_by):
            note = "brings it"
        elif _party(c.covenant, case.against):
            note = "defends"
        if c.swayed:
            note = _join_words(note, f"{c.swayed} swayed")
            styles[(index, note_column)] = "$warning"
        rows.append(
            [
                c.covenant.name,
                *_attending(saga, tribunal, meeting, c.covenant),
                str(c.yes),
                str(c.no),
                str(c.abstain),
                note,
            ]
        )
    keys: list[int | None] = list(range(len(rows)))
    if called and tally_row:
        yes, no, abstain = called[-1].tally
        rows.append(
            ["Tally", "", "", "", str(yes + no + abstain), str(yes), str(no)]
            + [str(abstain), ""]
        )
        keys.append(None)
        for column in range(len(rows[-1])):
            styles[(len(rows) - 1, column)] = "b"
    return Grid(
        _HALL_COLUMNS + _VOTE_COLUMNS,
        rows,
        keys,
        "No covenant belongs to this Tribunal yet.",
        styles,
        caps=[22, 4, 6, 13, 5, 3, 7, 9, 24],
    )


def _join_words(first: str, second: str) -> str:
    return f"{first}; {second}" if first else second


def vote_ops(saga: Saga, tribunal: Tribunal) -> SectionOps:
    """Edit holds the vote on the case the section shows; while the roll
    is called (or no meeting is open) it holds the roll call first. With
    no case, the table shows only who is in the hall, and Edit holds the
    roll call again; with a case no vote follows, the step in hand."""

    def edit(_row: int) -> Command:
        if tribunal.meeting is None or at_roll_call(tribunal):
            return hold(saga, tribunal)
        case = vote_case(saga, tribunal)
        key = "attendance" if case is None else f"vote:{case.id}"
        found = steps(tribunal, tribunal.meeting)
        step = next((s for s in found if s.key == key), None)
        if step is None:
            return hold(saga, tribunal)
        return step_form(saga, tribunal, step)

    return SectionOps(
        edit=edit,
        rows=lambda: [c.name for c in voters(saga, tribunal, record(saga, tribunal))],
    )


def in_hand_row(tribunal: Tribunal) -> int:
    """The step in hand's place in the order of business (the roll call's,
    with no meeting open)."""
    if tribunal.meeting is None:
        return 0
    key = current(tribunal, tribunal.meeting).key
    found = steps(tribunal, tribunal.meeting)
    return next(i for i, step in enumerate(found) if step.key == key)


def _case_step(tribunal: Tribunal) -> Hearing | Vote | None:
    """The step in hand, if it hears a case or votes on one."""
    if tribunal.meeting is None:
        return None
    now = current(tribunal, tribunal.meeting)
    return now if isinstance(now, (Hearing, Vote)) else None


def case_in_hand(tribunal: Tribunal) -> Case | None:
    """The case being heard or voted on, if the step in hand is one."""
    now = _case_step(tribunal)
    return None if now is None else now.case


def in_hand_line(tribunal: Tribunal) -> str:
    """The case in hand in a line: being heard or put to the vote, and
    who brings it and against whom ("" with no case in hand)."""
    now = _case_step(tribunal)
    if now is None:
        return ""
    case = now.case
    parts = ["Being heard" if isinstance(now, Hearing) else "Put to the vote"]
    if case.brought_by.strip():
        parts.append(f"brought by {case.brought_by.strip()}")
    if case.against.strip():
        parts.append(f"against {case.against.strip()}")
    return " · ".join(parts)


def step_text(saga: Saga, tribunal: Tribunal, index: int | None) -> str:
    """The details panel: the chosen step, what was entered at it and
    what it worked out."""
    meeting = record(saga, tribunal)
    found = steps(tribunal, meeting)
    if index is None or index >= len(found):
        return "[$label]Choose a step to read what was entered at it.[/]"
    step = found[index]
    if tribunal.meeting is None:
        state = "the meeting is not yet open"
    else:
        state = "held" if held(meeting, step) else "to come"
    heading = f"[b]{escape(step.title)}[/]  {day_name(step.day)}, {state}"
    body = step.text(saga, tribunal, meeting) if tribunal.meeting is not None else ""
    return _join(
        heading,
        body or "[$label]Hold it with Hold step.[/]",
        *guide_lines(saga, tribunal, meeting, step),
    )


def business_ops(saga: Saga, tribunal: Tribunal) -> SectionOps:
    """Edit holds the chosen step (again, if it was held; with no meeting
    open, the Opening), or with none chosen the step in hand; Delete
    abandons the meeting, keeping what its steps changed."""

    def edit(row: int) -> Command:
        if tribunal.meeting is None:
            return hold(saga, tribunal)
        found = steps(tribunal, tribunal.meeting)
        step = found[min(row, len(found) - 1)]
        if isinstance(step, Hearing) and step.under_way(tribunal.meeting):
            return _resume(saga, tribunal, step.case)
        return step_form(saga, tribunal, step)

    def remove(_row: int) -> Command:
        if tribunal.meeting is None:
            return Refuse("Abandon", "No meeting is being held.")

        def apply() -> None:
            tribunal.meeting = None

        return Confirm(
            "Abandon this meeting? What its steps changed stays as it is.",
            apply,
            yes_label="Abandon",
        )

    return SectionOps(
        edit=edit,
        remove=remove,
        rows=lambda: [s.title for s in steps(tribunal, record(saga, tribunal))],
        unchosen=lambda: in_hand_row(tribunal),
    )


def ops(saga: Saga, tribunal: Tribunal) -> dict[str, SectionOps]:
    """The hall's sections the core edits, by id."""
    return {
        BUSINESS_SECTION: business_ops(saga, tribunal),
        VOTE_SECTION: vote_ops(saga, tribunal),
    }


_flow.steps = lambda tribunal, meeting: steps(tribunal, meeting)
_flow.next_step = lambda tribunal, meeting, step: next_step(tribunal, meeting, step)
_flow.form_of = lambda saga, tribunal, step: _form_of(saga, tribunal, step)
_flow.mark_held = lambda saga, tribunal, meeting, step: _mark_held(
    saga, tribunal, meeting, step
)
_flow.case_step = lambda tribunal: _case_step(tribunal)
