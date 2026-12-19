"""Advance Season as the core's command steps (commands.py), which the
desktop runs to play a season out.

The question first (what the season's plans will do, and the new year's
note), then, at the year's end with a covenant in deficit, whether to
advance anyway; then whether anything interrupted work that runs until
it's done, whether each contested resource whose security lapsed was
secured, what each experiment's results are (Experiment Results: which
roll stands, its effects, Discoveries and special results, and whether to
take a Discovery its risk can reach), and whether each magus setting up a
new laboratory spends the next season finishing it, and where each
mobile covenant goes next. Only then is the season played out
(seasons.finish_season) and the date moved on, and the moves logged. The last step ends with `Played`: what the season
did and the line saying so, for the desktop to show the season's
results.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Any

from .. import (
    aegis,
    aging_due,
    entered_dice,
    mobile_covenants,
    references,
    seasons,
    storage,
    tribunal_terms,
    warping_response,
    what_changed,
    world_turns,
)
from .. import economics as eco
from ..commands import Command, Confirm, Form, Go, Then, carried_on, is_step
from ..form_spec import DialogField, RosterRow, RosterSection
from ..markup import PROBLEM_GLYPH, TODO_GLYPH, escape, todo
from ..models import SEASONS, Character, Saga, Season, SeasonPlan, next_season
from ..rules import laboratory_seasons as ls
from ..rules import study
from ..rules.activities import ACTIVITIES, Outcome, wound_may_halve
from ..seasons import defaults, projection, repeat
from ..seasons.advance import Advanced
from . import charter as charter_forms
from . import experiment_results, season_dice
from . import season as season_forms

#: Backs the saga up before a season is applied (storage.backup_saga),
#: and so lets it be undone; or None not to.
Backup = Callable[[Saga], object] | None


@dataclass(frozen=True)
class Deferred:
    """A year's World Turns review a downtime run kept for its end: the
    season it was rolled in and its lines."""

    year: int
    season: Season
    found: tuple[world_turns.Proposal, ...]


class Deferring:
    """The dice of a downtime run (downtime.py): a Random as Advance
    Season's `rng` gives one, which also keeps each Winter's World Turns
    review for the run's end instead of asking it then."""

    def __init__(self, make: Callable[[], random.Random] = random.Random) -> None:
        self._make = make
        self.deferred: list[Deferred] = []

    def __call__(self) -> random.Random:
        return self._make()


@dataclass(frozen=True)
class Played:
    """What advancing did: the season played out and the line telling
    the new date, whose seasons were applied and what Wealth gained."""

    advanced: Advanced
    message: str
    #: Whether there is anything to show: a plan worked out, or the
    #: year's or the covenants' lines.
    results: bool
    #: What changed in each player character over the season
    #: (what_changed.py): their name and a line per change; only those
    #: with any.
    changed: tuple[tuple[str, tuple[str, ...]], ...] = ()
    #: Each Aegis lapsing next season, or lost as its Year is up (markup,
    #: in the message too): what a Downtime run tells at its end.
    aegis: tuple[str, ...] = ()
    #: A line for each Wizard's Twilight answered once the plans were
    #: applied (whose, and what it said; in the message too): what a
    #: Downtime run tells at its end.
    twilight: tuple[str, ...] = ()


#: How many seasons ahead Advance Time's Through offers.
FURTHEST = 8

YEAR_NOTE = (
    "A new year: each covenant's surplus is added to its Wealth (a "
    "deficit Emergency Savings didn't cover is taken from it), inflation "
    "grows a pound per hundred spent, and Emergency Savings start again "
    "at 0."
)

#: The mark beside a person in the list, by how the season treats them.
MARKS: dict[seasons.AdvanceState, str] = {
    seasons.BROKEN: PROBLEM_GLYPH,
    seasons.ASKED: TODO_GLYPH,
    seasons.PLANNED: "",
    seasons.GIVEN: "",
}


def _said(row: seasons.Upcoming) -> str:
    """What the list says of one person (markup)."""
    words = escape(row.words)
    # The saga's default for the unplanned may be to do nothing at all.
    idle = row.words == defaults.NOTHING
    given = "nothing this season" if idle else f"given {words}"
    if row.state == seasons.BROKEN:
        return f"[b]can't be carried out[/b]: {words}"
    if row.state == seasons.ASKED and idle:
        return "[b]nothing planned[/b], and asked about next"
    if row.state == seasons.ASKED:
        return f"[b]nothing planned[/b]; {given}, and asked about next"
    if row.state == seasons.GIVEN:
        return f"[i]{given}[/i]"
    return " · ".join((words, *(todo(escape(c)) for c in row.cautions)))


def roster(saga: Saga) -> tuple[RosterSection, ...]:
    """Who the season about to be played moves, under their headings (an
    empty one left out)."""
    found = seasons.advance_list(saga)
    sections = (
        ("To look at first", found.first),
        ("Planned", found.planned),
        ("Storyguide characters, nothing planned", found.given),
    )
    return tuple(
        RosterSection(f"{heading} ({len(rows)})", tuple(map(_roster_row, rows)))
        for heading, rows in sections
        if rows
    )


def _roster_row(row: seasons.Upcoming) -> RosterRow:
    """A person in the list: the storyguide's, given the default, each
    with a Show link and no type; the rest with their type and no link."""
    given = row.state == seasons.GIVEN
    return RosterRow(
        MARKS[row.state],
        row.name,
        "" if given else row.type,
        _said(row),
        row.character_id if given else "",
    )


def _through_options(saga: Saga) -> list[tuple[str, str]]:
    """Each season Through can reach, labelled by its date."""
    season, year = saga.current_season, saga.current_year
    options: list[tuple[str, str]] = []
    for ahead in range(1, FURTHEST + 1):
        season, year = next_season(season, year)
        options.append((f"{season} {year}", str(ahead)))
    return options


def advance_season(
    saga: Saga, backup: Backup = None, rng: Callable[[], random.Random] = random.Random
) -> Form:
    """Advance the saga: asked first (how far, and who each season moves),
    then played out; Show opens one of those listed instead."""

    def fields() -> list[DialogField]:
        return [
            DialogField(
                "through",
                f"Advance from [b]{saga.current_season} {saga.current_year}[/b], "
                "through",
                "select",
                "1",
                options=_through_options(saga),
            ),
            DialogField("roster", "", "roster", roster(saga)),
        ]

    def year_note(values: dict[str, Any]) -> str:
        """The new year's note, when a Winter is among the seasons played."""
        played = _played_count(values)
        ends = SEASONS.index(saga.current_season) + played > len(SEASONS) - 1
        return YEAR_NOTE if ends else ""

    def apply(values: dict[str, Any]) -> Any:
        # The id of the one whose Show was clicked; else the list as drawn,
        # or None.
        shown = values.get("roster")
        if isinstance(shown, str) and shown:
            return Go(references.ref(saga.character(shown)))
        return _through(saga, backup, rng, _played_count(values))

    return Form(
        "Advance Time",
        fields,
        apply,
        live=year_note,
        save_label="Advance",
        cancel_by_default=True,
        help_id="advance-season-confirm",
    )


def _played_count(values: dict[str, Any]) -> int:
    """How many seasons Through plays."""
    return int(values.get("through") or 1)


def _through(
    saga: Saga, backup: Backup, rng: Callable[[], random.Random], count: int
) -> Any:
    """Play `count` seasons, one after another, each asking what it asks
    and kept before the next (so Undo Last Season undoes the last); what
    they did, merged, at the end."""
    done: list[Played] = []

    def season(left: int) -> Any:
        return carried_on(play_season(saga, backup, rng), lambda end: ended(end, left))

    def ended(end: Any, left: int) -> Any:
        if not isinstance(end, Played):
            return end
        done.append(end)
        if left <= 1:
            return _merged(done)
        following = season(left - 1)
        return Then(following) if is_step(following) else following

    return season(count)


def _merged(done: list[Played]) -> Played:
    """What a run of seasons did, as one: the last season's record, and
    every season's lines."""
    if len(done) == 1:
        return done[0]
    changed: dict[str, list[str]] = {}
    for played in done:
        for name, lines in played.changed:
            changed.setdefault(name, []).extend(lines)
    return Played(
        done[-1].advanced,
        "\n".join(p.message for p in done),
        any(p.results for p in done),
        tuple((name, tuple(lines)) for name, lines in changed.items()),
        tuple(line for p in done for line in p.aegis),
        tuple(line for p in done for line in p.twilight),
    )


def deficit_question(in_deficit: list[tuple[str, int]]) -> str:
    lines = "\n".join(f"  {escape(name)}: {deficit}" for name, deficit in in_deficit)
    return (
        "The year ends with a covenant in deficit:\n\n"
        f"{lines}\n\n"
        "Balance its books first (the date stays), or advance anyway? "
        "Advancing takes what Emergency Savings didn't cover from its Wealth "
        "(DE p. 189)."
    )


def play_season(
    saga: Saga, backup: Backup = None, rng: Callable[[], random.Random] = random.Random
) -> Command | Played:
    """Advance Season once its question is answered Yes: at the year's
    end with a covenant in deficit, ask whether to advance anyway."""
    owed = aging_due.due(saga)
    if owed:
        # Aging Points a disease Crisis left are placed before the next
        # season is played; cancelling leaves the date as it is.
        return aging_due.place_form(saga, owed, lambda: _after_due(saga, backup, rng))
    return _after_due(saga, backup, rng)


def _after_due(
    saga: Saga, backup: Backup, rng: Callable[[], random.Random]
) -> Command | Played:
    in_deficit = (
        eco.covenants_in_deficit(saga) if saga.current_season == "Winter" else []
    )
    if in_deficit:
        return Confirm(
            deficit_question(in_deficit),
            lambda: _interrupted(saga, backup, rng),
            yes_label="Advance anyway",
            title="A Covenant in Deficit",
        )
    return _interrupted(saga, backup, rng)


def interrupted_plans(saga: Saga) -> list[SeasonPlan]:
    """The season's plans for work that runs over several seasons until
    it's done, whose seasons are worked out again once it is played."""
    return [
        p
        for p in seasons.due_plans(saga)
        if repeat.runs_until_done(p) and saga.character(p.character_id) is not None
    ]


def _interruption_fields(saga: Saga, index: int, plan: SeasonPlan) -> list[DialogField]:
    character = saga.character(plan.character_id)
    assert character is not None
    later = repeat.later_seasons(saga, plan)
    until = f", planned to {later[-1].season} {later[-1].year}" if later else ""
    fields = [
        DialogField(
            f"_plan_{index}",
            "",
            "info",
            f"{escape(character.name)}: "
            f"{escape(seasons.plan_summary(saga, character, plan))}{until}.",
        )
    ]
    activity = ACTIVITIES.get(plan.activity)
    if plan.lab_id:
        fields.append(
            DialogField(
                f"days_{index}",
                "Days away from the laboratory",
                "int",
                plan.days_away,
                hint="Up to 10 cost nothing; 11 to 20 lower the Lab Total; "
                "more rule out lab work this season.",
            )
        )
    elif activity is not None and activity.distractable:
        fields.append(
            DialogField(
                f"months_{index}",
                "Months lost",
                "int",
                plan.months_lost,
                hint="Each full month lost to distractions cuts the season's "
                "total by a third (0 to 3).",
            )
        )
    if study.wounds_may_halve(character) and wound_may_halve(plan.activity):
        fields.append(
            DialogField(
                f"wounded_{index}",
                "Wounded a month or more of the season",
                "check",
                plan.wounded_month,
                hint="At a Wound Penalty of -3 to -5 for a month or more of "
                "the season, its Advancement Total is halved (DE p. 405).",
            )
        )
    fields.append(
        DialogField(
            f"lost_{index}",
            "The whole season lost",
            "check",
            False,
            hint="Nothing is done on it this season.",
        )
    )
    return fields


def _interrupted(saga: Saga, backup: Backup, rng: Callable[[], random.Random]):
    """Whether anything interrupted the season's work that runs until it's
    done (days away, months lost, or the whole season), so that the
    seasons it still needs are worked out from what it really did; then
    the rest of the season."""
    due = interrupted_plans(saga)
    if not due:
        return _gaps(saga, (), backup, rng)

    def validate(values: dict[str, Any]) -> str | None:
        for index, _plan in enumerate(due):
            months = values.get(f"months_{index}") or 0
            days = values.get(f"days_{index}") or 0
            if not 0 <= months <= 3:
                return "Months lost must be 0 to 3."
            if not 0 <= days <= 92:
                return "Days away must be 0 to 92."
        return None

    def apply(values: dict[str, Any]):
        lost: list[SeasonPlan] = []
        for index, plan in enumerate(due):
            if values.get(f"lost_{index}"):
                lost.append(plan)
                continue
            if f"days_{index}" in values:
                plan.days_away = values.get(f"days_{index}") or 0
            if f"months_{index}" in values:
                plan.months_lost = values.get(f"months_{index}") or 0
            if f"wounded_{index}" in values:
                plan.wounded_month = bool(values[f"wounded_{index}"])
        return _gaps(saga, tuple(lost), backup, rng)

    def fields() -> list[DialogField]:
        found = [
            DialogField(
                "_why",
                "",
                "info",
                "Work that runs over several seasons until it's done: say if "
                "anything interrupted it this season. The seasons it still "
                "needs are worked out again once the season is played.",
            )
        ]
        for index, plan in enumerate(due):
            found += _interruption_fields(saga, index, plan)
        return found

    return Form(
        "Interruptions",
        fields,
        apply,
        validate=validate,
        save_label="Continue",
        help_id="advance-interrupted",
    )


#: The Unplanned Seasons step's choices.
DEFAULT, NOTHING, PLAN_NOW, LEAVE = "default", "nothing", "plan", "leave"


def _shown(saga: Saga, character_id: str) -> bool:
    character = saga.character(character_id)
    return character is not None and (
        saga.notify_npc_unplanned or defaults.is_player_character(character)
    )


def broken_plans(saga: Saga) -> list[Outcome]:
    """The season's plans that can't be carried out, for the characters
    Advance Season names (players', and others' when the saga says so)."""
    return [
        o for o in seasons.resolve(saga) if not o.ok and _shown(saga, o.character_id)
    ]


def fill_defaults(saga: Saga, skip: set[str] | None = None) -> None:
    """Plan the saga's default season for everyone left with nothing
    planned, but those in `skip` (left with nothing)."""
    for character in seasons.unplanned(saga):
        if skip and character.id in skip:
            continue
        plan = defaults.default_plan(saga, character)
        if plan is not None:
            seasons.set_plan(saga, plan)


def _plan_each(saga: Saga, people: list[Character], then: Callable[[], Any]) -> Any:
    """Plan Season for each of `people` in turn, then `then()`."""
    if not people:
        return then()
    form = season_forms.plan_season(saga, people[0])

    def apply(values: dict[str, Any]) -> Any:
        form.apply(values)
        return _plan_each(saga, people[1:], then)

    return replace(form, apply=apply, save_label="Save and continue")


def _gaps(
    saga: Saga,
    lost: tuple[SeasonPlan, ...],
    backup: Backup,
    rng: Callable[[], random.Random],
):
    """Who has nothing planned, and whose plan can't be carried out: each
    takes the saga's default, nothing, or is planned now; then the rest
    of the season. The characters it doesn't name (non-player characters,
    unless the saga says to) take the saga's default."""
    missing = defaults.notified(saga)
    broken = broken_plans(saga)

    def then() -> Any:
        return _secured(saga, lost, backup, rng)

    if not missing and not broken:
        fill_defaults(saga)
        return then()

    def options(character: Character) -> list[tuple[str, str]]:
        text = defaults.default_text(saga, character)
        found = [] if text == "nothing" else [(f"Default: {text}", DEFAULT)]
        return [*found, ("Nothing this season", NOTHING), ("Plan it now", PLAN_NOW)]

    def fields() -> list[DialogField]:
        found = [
            DialogField(
                "_why",
                "",
                "info",
                "Nothing is planned for these characters this season. Each "
                "can take the saga's default (the saga's settings), do nothing, or be "
                "planned now.",
            )
            if missing
            else DialogField("_why", "", "info", "These plans can't be carried out.")
        ]
        for index, character in enumerate(missing):
            choices = options(character)
            found.append(
                DialogField(
                    f"gap_{index}",
                    f"{escape(character.name)} ({character.type})",
                    "select",
                    choices[0][1],
                    options=choices,
                )
            )
        for index, outcome in enumerate(broken):
            character = saga.character(outcome.character_id)
            assert character is not None
            found.append(
                DialogField(
                    f"fix_{index}",
                    f"{escape(character.name)}: "
                    f"{escape(seasons.plan_summary(saga, character, outcome.plan))}",
                    "select",
                    LEAVE,
                    options=[
                        ("Leave it: it is skipped", LEAVE),
                        ("Plan it again now", PLAN_NOW),
                    ],
                    hint=escape(outcome.problems[0]),
                )
            )
        return found

    def apply(values: dict[str, Any]):
        chosen = {c.id: values.get(f"gap_{i}") for i, c in enumerate(missing)}
        planned = [c for c in missing if chosen[c.id] == PLAN_NOW]
        for index, outcome in enumerate(broken):
            if values.get(f"fix_{index}") == PLAN_NOW:
                character = saga.character(outcome.character_id)
                if character is not None:
                    planned.append(character)
        skip = {cid for cid, how in chosen.items() if how != DEFAULT}

        def after() -> Any:
            fill_defaults(saga, skip)
            return then()

        return _plan_each(saga, planned, after)

    return Form(
        "Unplanned Seasons",
        fields,
        apply,
        save_label="Continue",
        help_id="advance-unplanned",
    )


def _secured(
    saga: Saga,
    lost: tuple[SeasonPlan, ...],
    backup: Backup,
    rng: Callable[[], random.Random],
):
    """Whether each contested resource whose security lapsed was secured
    this season (a tick each), then the season played out."""
    lapsed = seasons.lapsed_resources(saga)
    if not lapsed:
        return _waiting(saga, {}, lost, backup, rng)

    def apply(values: dict[str, Any]):
        answers = {
            resource_id: bool(values.get(f"secured_{index}"))
            for index, (resource_id, _label) in enumerate(lapsed)
        }
        return _waiting(saga, answers, lost, backup, rng)

    return Form(
        "Contested Resources",
        lambda: [
            DialogField(
                "_why",
                "",
                "info",
                "Tick each contested resource secured this season: it is then "
                "secure for five years. One not secured loses its harvest or "
                "income.",
            ),
            *(
                DialogField(
                    f"secured_{index}", f"{escape(label)} secured", "check", False
                )
                for index, (_id, label) in enumerate(lapsed)
            ),
        ],
        apply,
        save_label="Continue",
    )


@dataclass(frozen=True)
class CovenantAnswers:
    """What Advance Season asked about the covenants: whether each lapsed
    contested resource was secured this season (by id), and which vis
    sources still waiting the covenfolk gather now (by id)."""

    secured: dict[str, bool]
    gathered: frozenset[str] = frozenset()


#: The help page of the waiting vis sources' step.
WAITING_HELP = "advance-vis-waiting"


def _waiting(
    saga: Saga,
    secured: dict[str, bool],
    lost: tuple[SeasonPlan, ...],
    backup: Backup,
    rng: Callable[[], random.Random],
):
    """With Harvest Vis by Hand on, each vis source still waiting to be
    gathered (a tick each: ticked, the covenfolk gather it now; unticked,
    it is lost for the year), then the season played out. A downtime run
    ticks them all itself, so a run of seasons doesn't stop to ask."""
    waiting = seasons.waiting_sources(saga, secured)
    every = frozenset(source.id for _covenant, source in waiting)
    if not waiting or isinstance(rng, Deferring):
        return _dice(saga, CovenantAnswers(secured, every), lost, backup, rng)

    def apply(values: dict[str, Any]):
        gathered = frozenset(
            source.id
            for index, (_covenant, source) in enumerate(waiting)
            if values.get(f"gather_{index}")
        )
        answers = CovenantAnswers(secured, gathered)
        return _dice(saga, answers, lost, backup, rng)

    return Form(
        "Vis Sources Waiting",
        lambda: [
            DialogField(
                "_why",
                "",
                "info",
                "Nobody has harvested these vis sources this season. Tick each "
                "the covenfolk gather now, with its usual yield; one left "
                "unticked is lost for the year. Cancel to harvest them by hand "
                "first.",
            ),
            *(
                DialogField(
                    f"gather_{index}",
                    f"{escape(covenant.name)}'s "
                    f"{escape(source.name or 'vis source')}: "
                    f"{source.pawns} {escape(source.art)}",
                    "check",
                    False,
                )
                for index, (covenant, source) in enumerate(waiting)
            ),
        ],
        apply,
        save_label="Continue",
        help_id=WAITING_HELP,
    )


def _dice(
    saga: Saga,
    answers: CovenantAnswers,
    lost: tuple[SeasonPlan, ...],
    backup: Backup,
    rng: Callable[[], random.Random],
):
    """While the saga allows entered dice (never at a Remote seat, nor in
    a downtime run), whether to enter any of the season's dice: on yes,
    the table of its rolls (season_dice), then the season played with
    their faces. Under Every die entered there is no question: the table
    straight away."""

    def then(dice: Callable[[], random.Random]) -> Any:
        return _discoveries(saga, answers, lost, backup, dice)

    if isinstance(rng, Deferring) or not entered_dice.offered(saga, seat_sends=False):
        return then(rng)
    trial = season_dice.season_trial(saga, answers.secured, answers.gathered, lost)
    if entered_dice.every(saga, seat_sends=False):
        return season_dice.every_die(trial, then, rng)
    return season_dice.ask(trial, then, rng)


def _discoveries(
    saga: Saga,
    answers: CovenantAnswers,
    lost: tuple[SeasonPlan, ...],
    backup: Backup,
    rng: Callable[[], random.Random],
):
    """Work out every plan's outcome (before any is applied, so a season's
    results can't change that same season; a season lost isn't played),
    ask the storyguide about each experiment's results (which roll stands,
    its effects, Discoveries and special results, and whether to take a
    Discovery its risk can reach), then play the season out."""
    gone = {p.character_id for p in lost}
    worked = [o for o in seasons.resolve(saga, rng()) if o.character_id not in gone]
    return experiment_results.experiment_results(
        saga,
        worked,
        lambda: _retire_flawed(
            saga, worked, lambda: _new_labs(saga, worked, answers, lost, backup, rng)
        ),
        lambda: season_dice.named(rng(), season_dice.SETTLING),
    )


def _retire_flawed(saga: Saga, worked: list[Any], then: Callable[[], Any]):
    """For each invention finishing the recreation of a flawed spell,
    whether to retire the flawed one (a tick each, unticked: both stay
    known), then the next step."""
    found = seasons.flawed_to_retire(saga, worked)
    if not found:
        return then()

    def apply(values: dict[str, Any]):
        for index, (outcome, _spell) in enumerate(found):
            work = outcome.lab_work
            if work is not None:
                work.retire_flawed = bool(values.get(f"retire_{index}"))
        return then()

    fields: list[DialogField] = []
    for index, (outcome, spell) in enumerate(found):
        magus = saga.character(outcome.character_id)
        assert magus is not None
        fields += [
            DialogField(
                f"_retire_{index}",
                "",
                "info",
                f"{escape(magus.name)} finishes recreating {escape(spell.name)} "
                "this season. Both versions stay known unless the flawed one "
                "is retired (Ars Magica Definitive Edition p. 279).",
            ),
            DialogField(
                f"retire_{index}",
                f"Retire the flawed {escape(spell.name)}?",
                "check",
                False,
                hint="Takes it off Known Spells once the new one is invented; "
                "its Lab Text stays in the library.",
            ),
        ]
    return Form(
        "Retire Flawed Spells",
        lambda: fields,
        apply,
        save_label="Continue",
        help_id="advance-retire-flawed",
    )


def new_lab_seasons(saga: Saga, worked: list[Any]) -> list[Outcome]:
    """The season's first seasons of a new laboratory that will be applied."""
    return [
        o
        for o in worked
        if isinstance(o, Outcome)
        and o.ok
        and o.plan.activity == ls.NEW
        and saga.character(o.character_id) is not None
    ]


def _new_labs(
    saga: Saga,
    worked: list[Any],
    answers: CovenantAnswers,
    lost: tuple[SeasonPlan, ...],
    backup: Backup,
    rng: Callable[[], random.Random],
):
    """Whether each magus setting up a new laboratory would like to spend
    the next season finishing it (a tick each, ticked; untick to decline),
    then the season played out."""
    found = new_lab_seasons(saga, worked)
    if not found:
        return _world_turns(saga, worked, answers, (), lost, backup, rng)

    def apply(values: dict[str, Any]):
        finish = tuple(
            o for index, o in enumerate(found) if values.get(f"finish_{index}")
        )
        return _world_turns(saga, worked, answers, finish, lost, backup, rng)

    fields: list[DialogField] = []
    for index, outcome in enumerate(found):
        magus = saga.character(outcome.character_id)
        assert magus is not None
        name = ls.new_lab_name(magus, outcome.plan)
        fields += [
            DialogField(
                f"_finish_{index}",
                "",
                "info",
                f"{escape(magus.name)} sets up {escape(name)} this season: it "
                "works with the Basic Flaw (-3 General Quality) until a second "
                "season's work in it removes the Flaw.",
            ),
            DialogField(
                f"finish_{index}",
                f"Would you like {escape(magus.name)} to finish it next season?",
                "check",
                True,
                hint="Plans the next season as lab work setting it up; untick "
                "to plan that season yourself.",
            ),
        ]
    return Form(
        "A New Laboratory",
        lambda: fields,
        apply,
        save_label="Continue",
        help_id="advance-new-lab",
    )


def _world_turns(
    saga: Saga,
    worked: list[Any],
    answers: CovenantAnswers,
    finish: tuple[Outcome, ...],
    lost: tuple[SeasonPlan, ...],
    backup: Backup,
    rng: Callable[[], random.Random],
):
    """What the season asks of the world (world_turns): the threat clocks
    whose triggers come in it, and when Winter is played the yearly
    step's review of what the year brought; then whether to end the
    membership of magi expelled under a charter and still of their
    covenant; then the season played out."""

    def played() -> Any:
        return charter_forms.season_reminder(
            saga,
            lambda: mobile_covenants.season_step(
                saga,
                lambda moves: _finish(
                    saga, worked, answers, finish, lost, backup, rng, moves
                ),
            ),
        )

    found = world_turns.season_proposals(
        saga, season_dice.named(rng(), season_dice.WORLD)
    )
    if not found:
        return played()
    if isinstance(rng, Deferring) and saga.current_season == "Winter":
        # A downtime run keeps the year's review, rolled now, for its end.
        rng.deferred.append(
            Deferred(saga.current_year, saga.current_season, tuple(found))
        )
        return played()
    return world_turns.review(saga, found, played)


def _finish(
    live: Saga,
    worked: list[Any],
    answers: CovenantAnswers,
    finish: tuple[Outcome, ...],
    lost: tuple[SeasonPlan, ...],
    backup: Backup,
    rng: Callable[[], random.Random],
    moves: mobile_covenants.Moves = (),
) -> Played | Form:
    """Play the season out in the rules' order and move the date on (the
    caller saves); then log where each mobile covenant went, and plan the
    second season of each new laboratory `finish` names. When the season's
    Warping takes a magus to the edge of Wizard's Twilight, their players
    are asked once the plans are applied, in one form
    (warping_response.season_asked), and the rest of the season plays
    after the answer (seasons.start_season): nothing is kept before it."""
    dice = season_dice.named(rng(), season_dice.END)
    entered = isinstance(dice, season_dice.SeasonDice)
    saga = projection.copied(live) if entered else live
    whose = [
        (c.name, seasons.plan_summary(saga, c, p))
        for p in lost
        if (c := saga.character(p.character_id)) is not None
    ]
    played = [c for c in saga.characters if defaults.is_player_character(c)]
    kept = what_changed.keep_all(saga, played)
    playing = seasons.start_season(
        saga,
        worked,
        answers.secured,
        dice,
        backup=None if entered else backup,
        lost=lost,
        gathered=answers.gathered,
    )

    def ended(twilight: list[str]) -> Played:
        # The rest of the season, once any Wizard's Twilight is answered
        # (a line for each answer in `twilight`).
        done = playing.rest()
        message = f"It is now {saga.current_season} {saga.current_year}."
        moved = mobile_covenants.log_moves(saga, moves)
        if done.applied:
            message += (
                f" Seasons applied for {', '.join(c.name for c in done.applied)}"
                " (see each one's Diary)."
            )
        for name, what in whose:
            message += f" {name}'s season of {what} was lost."
        for line in done.forecast:
            message += f" {line}"
        for outcome in finish:
            new_lab = done.new_labs.get(outcome.character_id)
            planned = (
                seasons.plan_lab_finish(saga, outcome, new_lab) if new_lab else None
            )
            magus = saga.character(outcome.character_id)
            lab = saga.laboratory(planned.lab_id) if planned else None
            if magus is not None and lab is not None:
                message += f" {magus.name} finishes {lab.name} this season (planned)."
        if done.added:
            message += (
                " Wealth: "
                + ", ".join(f"{name} {amount:+d}" for name, amount in done.added)
                + "."
            )
        due = tribunal_terms.come_due(saga)
        if due:
            message += " " + " ".join(due)
        lapsing = aegis.come_due(saga)
        for character in aging_due.due(saga):
            message += (
                f" {character.name} survived a disease Crisis: place the Aging "
                "Point (on Aging & Warping, or asked before the next season)."
            )
        changed = tuple(
            (c.name, tuple(lines))
            for c in played
            if (lines := what_changed.changes(saga, kept[c.id], c))
        )
        tail = "".join(f" {line}" for line in twilight)
        tail += season_dice.astray_note(dice)
        said = " ".join((escape(message + tail), *moved, *lapsing))
        if entered:
            if backup is not None:
                backup(live)
            storage.update_in_place(live, saga)
        if backup is not None:
            # The saga just after the advance, beside the backup from
            # before it: what Undo Last Season compares with
            # (undo_season.py).
            storage.remember_after(live)
        return Played(
            done,
            said,
            bool(worked or done.year_end or changed),
            changed,
            tuple(lapsing),
            tuple(twilight),
        )

    if playing.held:
        # A plain step, so nothing is kept until it is answered: closing
        # the app at the question leaves the season unplayed.
        def prepare(entering: Sequence[bool], answer: Callable[[], Any]) -> Any:
            if isinstance(dice, season_dice.SeasonDice):
                return dice.continue_with(
                    lambda trial: playing.trial(trial, entering), answer
                )
            return answer()

        return warping_response.season_asked(
            saga, playing.held, dice, ended, prepare=prepare
        )
    return ended([])


def records_note(saga: Saga) -> str:
    """Where the season's results are kept, under them."""
    return (
        "Kept under Seasons."
        if saga.keep_season_records
        else "Season records are off (the saga's settings): each character's Diary "
        "still has theirs."
    )
