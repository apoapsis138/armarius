"""The years a creation stage gives points for (DE pp. 44, 49-51), and a
magus's years after apprenticeship, which are gone through one by one."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace

from ..catalog import (
    Ability,
    CreationStage,
    GivenStage,
    Opens,
    StageShare,
    VirtueOrFlaw,
)
from ..records import Character, LabSeasons, check_int
from .breakdown import Breakdown, Line
from .characteristics import age
from .context import RuleContext
from .creation import Check, Mark
from .creation_limits import halvings
from .ledger import count, lab_seasons, spend_lines, spends_from
from .modifiers import collect_modifiers, facts_in_force, held_entries, is_opened
from .options import is_on
from .starting_spells import score_in_use


@dataclass(frozen=True, slots=True, kw_only=True)
class SharedApprenticeship:
    """A character's prorated share of an apprenticeship stage (DE pp. 49-50,
    70, 119)."""

    share: StageShare
    #: The stage whose years are shared (itself, or `stage.during`).
    parent: CreationStage
    #: The Virtue or Flaw opening this stage as a shared apprenticeship.
    entry: VirtueOrFlaw
    #: Years served (0..parent.years), or None while a required age is missing.
    served: int | None
    #: Start and end ages of the served span, when `served is not None`.
    begun: int | None = None
    ended: int | None = None
    notes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Years:
    """Ages they reached in years of their life, in runs from the lowest with a
    gap after each. They are counted and never gone through, as nothing limits a
    year of birth."""

    runs: tuple[range, ...] = ()

    def __post_init__(self) -> None:
        merged: list[range] = []
        for run in self.runs:
            if not run:
                continue
            if merged and merged[-1].stop == run.start:
                merged[-1] = range(merged[-1].start, run.stop)
            else:
                merged.append(run)
        object.__setattr__(self, "runs", tuple(merged))

    def __bool__(self) -> bool:
        return bool(self.runs)

    def __contains__(self, at_age: int | None) -> bool:
        # A range is searched from end to end for anything but a number.
        return at_age is not None and any(at_age in run for run in self.runs)

    @property
    def count(self) -> int:
        """How many there are. `len` fails past 64 bits."""
        return sum(run.stop - run.start for run in self.runs)

    @property
    def first(self) -> int:
        return self.runs[0].start

    @property
    def last(self) -> int:
        return self.runs[-1].stop - 1

    def before(self, at_age: int) -> Years:
        return Years(
            tuple(range(run.start, min(run.stop, at_age)) for run in self.runs)
        )


def is_open_to(context: RuleContext, stage: CreationStage) -> bool:
    """Whether the stage is for the character's type, or something they hold
    gives it or opens it to them."""
    if isinstance(stage, GivenStage):
        return any(entry.id == stage.id for entry, _ in held_entries(context)[0])
    types = stage.character_types
    anyone = not types and not stage.only_if_opened
    return anyone or context.character.type in types or is_opened(context, stage.id)


def replacement_of(context: RuleContext, stage: CreationStage) -> str:
    """What they hold whose own experience takes the place of the stage's, as
    it is called; empty if nothing does (DE p. 130)."""
    return next(
        (
            context.catalog.label(taken)
            for entry, taken in held_entries(context)[0]
            if stage.id in entry.replaces_stages
        ),
        "",
    )


def is_theirs(context: RuleContext, stage: CreationStage) -> bool:
    """Whether the stage is open to them and gives them its points."""
    return is_open_to(context, stage) and not replacement_of(context, stage)


def begins_at(context: RuleContext, stage: CreationStage) -> int | None:
    """The age the stage begins at; None for one no age is given for, or while
    theirs isn't known."""
    apprenticed = context.character.apprenticed_at
    if before := _stage(context, stage.follows):
        return None if apprenticed is None else apprenticed + before.years
    if during := _stage(context, stage.during):
        return begins_at(context, during)
    if stage.years:
        return apprenticed
    return stage.after_age if stage.yearly_xp else None


def start_ages(context: RuleContext) -> frozenset[int]:
    """The ages they may begin to be planned season by season at: those a stage of
    theirs begins at (DE p. 55)."""
    return frozenset(
        begins
        for stage in context.catalog.creation_stages
        if is_theirs(context, stage)
        and (begins := begins_at(context, stage)) is not None
    )


def may_start_at(context: RuleContext, at_age: int) -> bool:
    """Whether their seasons may begin to be planned at that age. Those of a magus
    who is made as they were when they took an apprentice begin at any age past
    their own apprenticeship."""
    return at_age in start_ages(context) or (
        context.character.type == "magus"
        and any(
            at_age >= begins
            for stage in context.catalog.creation_stages
            if stage.follows
            and is_theirs(context, stage)
            and (begins := begins_at(context, stage)) is not None
        )
    )


def is_by_seasons(context: RuleContext, stage: CreationStage) -> bool:
    """Whether the whole of the stage is planned season by season, and so gives no
    points to spend. One whose years give their points together is, if any of them
    is planned so, as no year's part of those is known."""
    start = context.character.seasons_start_age
    if start is None:
        return False
    if during := _stage(context, stage.during):
        return is_by_seasons(context, during)
    begins = begins_at(context, stage)
    if begins is None:
        # A stage of theirs at an unknown age may be in any of the years planned.
        return bool(stage.years or stage.follows) and is_theirs(context, stage)
    return begins >= start or _ends_at(context, stage, begins) > start


def _ends_at(context: RuleContext, stage: CreationStage, begins: int) -> int:
    """The age a stage of so many years ends at; the one it begins at for any
    other."""
    shared = shared_apprenticeship(context, stage)
    if shared and shared.share == "abandoned" and shared.ended is not None:
        return shared.ended
    return begins + stage.years


def step_at(context: RuleContext, at_age: int) -> CreationStage | None:
    """The stage of their life that the year begun at that age is in."""
    found = [
        (begins, stage.years, stage)
        for stage in context.catalog.creation_stages
        if stage.during is None
        and is_open_to(context, stage)
        and (begins := begins_at(context, stage)) is not None
        and begins <= at_age
        and (not stage.years or at_age < _ends_at(context, stage, begins))
    ]
    return max(found, key=lambda each: each[:2], default=(0, 0, None))[2]


def step_planned(context: RuleContext) -> CreationStage | None:
    """The stage their seasons start within, if none of theirs begins at that age
    any more."""
    start = context.character.seasons_start_age
    if start is None or start in start_ages(context):
        return None
    return step_at(context, start)


def interrupting(context: RuleContext, stage: CreationStage) -> CreationStage | None:
    """The stage of theirs whose years this one's stop for, and the longest if
    there are several, as all of them begin at one age."""
    found = (
        each
        for each in context.catalog.creation_stages
        if each.interrupts == stage.id and is_theirs(context, each)
    )
    return max(found, key=lambda each: each.years, default=None)


def shared_apprenticeship(
    context: RuleContext, stage: CreationStage
) -> SharedApprenticeship | None:
    """How `stage` is shared by years served for a current or abandoned
    apprentice; None when the character takes the full stage (such as a magus
    or a holder of a full opener) or holds no shared opener."""
    if isinstance(stage, GivenStage) or context.character.type in stage.character_types:
        return None
    parent = _stage(context, stage.during) if stage.during else stage
    if parent is None or not parent.years:
        return None
    if context.character.type in parent.character_types:
        return None
    openers: list[tuple[VirtueOrFlaw, StageShare | None]] = [
        (entry, fact.share)
        for entry, _, fact in facts_in_force(context, Opens)
        if fact.target == parent.id
    ]
    if not openers or any(share is None for _, share in openers):
        return None
    shared_only: list[tuple[VirtueOrFlaw, StageShare]] = [
        (entry, share) for entry, share in openers if share is not None
    ]
    abandoned = next((pair for pair in shared_only if pair[1] == "abandoned"), None)
    entry, share = abandoned if abandoned is not None else shared_only[0]
    return _served_span(context, parent, entry, share)


def _served_span(
    context: RuleContext,
    parent: CreationStage,
    entry: VirtueOrFlaw,
    share: StageShare,
) -> SharedApprenticeship:
    def missing(note: str) -> SharedApprenticeship:
        return SharedApprenticeship(
            share=share, parent=parent, entry=entry, served=None, notes=(note,)
        )

    begun = context.character.apprenticed_at
    label = parent.label()
    reached = age(context)
    if reached is None:
        return missing(
            f"Their age isn't known, so no years of {label} are counted. "
            "Their year of birth gives it."
        )
    if begun is None:
        return missing(
            f"The age they began {label} at isn't known, so no years of {label} "
            "are counted."
        )
    if share == "ongoing":
        end = reached
    else:
        abandoned = context.character.abandoned_at
        if abandoned is None:
            return missing(
                f"The age they were abandoned at isn't known, so no years of "
                f"{label} are counted."
            )
        end = min(abandoned, reached)
    served = min(max(0, end - begun), parent.years)
    return SharedApprenticeship(
        share=share,
        parent=parent,
        entry=entry,
        served=served,
        begun=begun,
        ended=begun + served,
    )


def is_abandoned_apprentice(context: RuleContext) -> bool:
    """Whether a held entry opens a multi-year apprenticeship stage as an
    abandoned apprenticeship."""
    return any(
        (shared := shared_apprenticeship(context, stage)) is not None
        and shared.share == "abandoned"
        for stage in context.catalog.creation_stages
        if stage.years
    )


def ending(context: RuleContext, stage: CreationStage) -> CreationStage | None:
    """The stage open to them that this one's years end at, if one does."""
    ends = _stage(context, stage.until)
    return ends if ends and is_open_to(context, ends) else None


def _interrupted_years(
    context: RuleContext,
    first: int,
    reached: int,
    begun: int,
    ends: CreationStage | None,
    break_for: CreationStage | None,
) -> tuple[Years, tuple[str, ...]]:
    until = range(first, min(reached, begun) + 1)
    if ends is not None:
        shared = shared_apprenticeship(context, ends)
        if shared is not None and shared.share == "abandoned":
            abandoned = context.character.abandoned_at
            if abandoned is None:
                note = (
                    "The age they were abandoned at isn't known, so no year "
                    f"after {ends.label()} is counted."
                )
                return Years((until,)), (note,)
            again = max(first, begun + 1, abandoned + 1)
            return Years((until, range(again, reached + 1))), ()
        return Years((until,)), ()
    if break_for is None:
        return Years((until,)), ()
    again = max(first, begun + break_for.years + 1)
    return Years((until, range(again, reached + 1))), ()


def takes_no_year(context: RuleContext, stage: CreationStage) -> bool:
    """Whether what is spent from the stage may say no year: its years don't go
    one by one, or the saga spends them as one sum."""
    return not stage.follows or is_on(context.saga, "lump_sum_years")


def years_given(
    context: RuleContext, stage: CreationStage
) -> tuple[Years, tuple[str, ...]]:
    """The ages they reached in the years the stage gives points for, none if
    it is replaced, and why none is counted if that isn't known. A year that is
    planned season by season gives none (DE p. 55)."""
    years, unknown = _years_of(context, stage)
    start = context.character.seasons_start_age
    # The year that begins at one age is the one they reach the next in.
    return (years if start is None else years.before(start + 1)), unknown


def _years_of(
    context: RuleContext, stage: CreationStage
) -> tuple[Years, tuple[str, ...]]:
    if replacement_of(context, stage):
        return Years(), ()
    reached = age(context)
    begun = context.character.apprenticed_at
    before = _stage(context, stage.follows)
    if stage.follows:
        if before is None or not is_open_to(context, stage):
            return Years(), ()
        if not is_open_to(context, before):
            return Years(), (
                f"{before.label()} isn't open to them, so no year after it is counted.",
            )
    ends, break_for = ending(context, stage), interrupting(context, stage)
    first = stage.after_age + 1
    since = f"after {before.label() if before else stage.after_age}"
    if reached is None:
        return Years(), (
            f"Their age isn't known, so no year {since} is counted. "
            "Their year of birth gives it.",
        )
    if named := before or ends or break_for:
        if begun is None:
            return Years(), (
                f"The age they began {named.label()} at isn't known, so no year "
                f"{since} is counted.",
            )
        if before:
            first = begun + before.years + 1
        else:
            return _interrupted_years(context, first, reached, begun, ends, break_for)
    return Years((range(first, reached + 1),)), ()


def yearly_xp(context: RuleContext, stage: CreationStage) -> Breakdown:
    """The points the stage gives for each year it counts (DE pp. 49-50), as
    whatever halves its points leaves them if its years go one by one. Any other
    stage's are halved in all."""
    modifiers, unknown = collect_modifiers(context, "creation_yearly_xp", stage.id)
    each_year = Line(
        source_id=stage.id,
        label=stage.label(),
        amount=stage.yearly_xp,
        citation=stage.citation,
    )
    lines = ((each_year,) if stage.yearly_xp else ()) + modifiers
    if stage.follows:
        lines += halvings(context, stage, lines)
    return Breakdown(total_kind="creation_yearly_xp", lines=lines, unknown=unknown)


def year_left(
    context: RuleContext, stage: CreationStage, at_age: int | None
) -> Breakdown:
    """The points left at the end of the year they reached `at_age` in, less
    than 0 if too many are spent by then. What a year leaves goes into the
    next, and what an entry adds once is in the first. A year the stage
    doesn't give them has none, and nor has None, which is for what was spent
    from no year."""
    years, _ = years_given(context, stage)
    yearly = yearly_xp(context, stage)
    spends = [s for s in spends_from(context, stage.id) if s.age == at_age]
    lines: tuple[Line, ...] = ()
    if at_age is not None and at_age in years:
        once = given_once(context, stage) if at_age == years.first else ()
        lines = (*_from_before(context, stage, at_age), *yearly.lines, *once)
    return Breakdown(
        total_kind="creation_yearly_xp",
        lines=(
            *lines,
            *(line for at, line in lab_work_lines(context, stage) if at == at_age),
            *spend_lines(context, stage, spends),
        ),
        unknown=yearly.unknown,
    )


def given_once(context: RuleContext, stage: CreationStage) -> tuple[Line, ...]:
    """What the entries they hold add to the stage's points, however many
    years it gives them for, halved as `yearly_xp` is."""
    lines, _ = collect_modifiers(context, "creation_xp", stage.id)
    return (*lines, *halvings(context, stage, lines)) if stage.follows else lines


def carried_before(context: RuleContext, stage: CreationStage, at_age: int) -> int:
    """Points carried into `at_age` from earlier years of `stage` (negative when
    earlier years were overspent), or 0 for the first year or an outside age."""
    years, _ = years_given(context, stage)
    if at_age not in years:
        return 0
    before = years.before(at_age)
    if not before:
        return 0
    left = before.count * yearly_xp(context, stage).total
    left += sum(line.amount for line in given_once(context, stage))
    left += sum(
        line.amount for at, line in lab_work_lines(context, stage) if at in before
    )
    left -= sum(
        spend.amount for spend in spends_from(context, stage.id) if spend.age in before
    )
    return left


def _from_before(
    context: RuleContext, stage: CreationStage, at_age: int
) -> Iterator[Line]:
    """What the stage's years before that one left, or are over by. Added up
    and not gone through, as nothing limits how many there are."""
    left = carried_before(context, stage, at_age)
    if left:
        yield Line(
            source_id=stage.id,
            label="Left from earlier years" if left > 0 else "Over in earlier years",
            amount=left,
            citation=stage.citation,
        )


def lab_season_cost(context: RuleContext, stage: CreationStage, seasons: int) -> int:
    """Points taken from one year of `stage` by `seasons` of lab work,
    floored at 0 remaining from that year's own allowance (DE p. 51)."""
    if stage.lab_work is None or seasons <= 0:
        return 0
    gives = max(0, yearly_xp(context, stage).total)
    return min(gives, seasons * stage.lab_work.season_points)


def lab_work_lines(
    context: RuleContext, stage: CreationStage
) -> Iterator[tuple[int, Line]]:
    """What lab work takes from each year with any, by the age reached in it,
    and never more than the year gives (DE p. 51)."""
    if stage.lab_work is None:
        return
    years, _ = years_given(context, stage)
    for held in lab_seasons(context, stage.id):
        if held.age in years:
            taken = lab_season_cost(context, stage, held.seasons)
            yield (
                held.age,
                Line(
                    source_id=stage.id,
                    label=f"{count(held.seasons, 'lab season')} at age {held.age}",
                    amount=-taken,
                    citation=stage.lab_work.citation,
                ),
            )


def yearly_vis(context: RuleContext, stage: CreationStage) -> Breakdown | None:
    """The most pawns of vis a year's lab work may use: Magic Theory x 5, as
    it counts in use (DE p. 51). None for a stage with no lab work."""
    ability = context.catalog.get(stage.lab_ability or "")
    if stage.lab_work is None or not isinstance(ability, Ability):
        return None
    pawns = stage.lab_work.vis_per_score
    score = score_in_use(context, ability, stage.lab_work.citation)
    return replace(
        score,
        total_kind="yearly_vis",
        lines=tuple(
            replace(
                line,
                label=f"{line.label}, {pawns} for each point",
                amount=line.amount * pawns,
            )
            for line in score.lines
        ),
    )


def declare_lab_seasons(
    character: Character, stage: CreationStage, at_age: int, seasons: int
) -> Character:
    """The character with that many seasons of lab work in that year in place
    of what they had, 0 for none. ValueError for more than a year has, or for
    a stage with no lab work."""
    if stage.lab_work is None:
        raise ValueError(f"{stage.label()} has no lab seasons.")
    check_int(seasons, "seasons", minimum=0)
    now = LabSeasons(budget=stage.id, age=at_age, seasons=seasons or 1)
    kept = tuple(
        line
        for line in character.creation_ledger
        if not isinstance(line, LabSeasons)
        or (line.budget, line.age) != (now.budget, now.age)
    )
    return replace(character, creation_ledger=(*kept, now) if seasons else kept)


def check_years(context: RuleContext, stage: CreationStage) -> Iterator[Check]:
    """How each year they have spent from or done lab work in stands, what each
    of the others gives, and the vis a year may use, for a stage whose years
    go one by one. In a saga that spends them as one sum, only the lab work in
    a year they haven't had, and the vis."""
    if stage.follows is None:
        return
    years, unknown = years_given(context, stage)
    spent = {spend.age for spend in spends_from(context, stage.id)}
    used = spent | {held.age for held in lab_seasons(context, stage.id)}
    as_one = is_on(context.saga, "lump_sum_years")
    if as_one:
        used = {
            held.age for held in lab_seasons(context, stage.id) if held.age not in years
        }
    elif years and given_once(context, stage):
        used.add(years.first)
    before = _stage(context, stage.follows)
    may_have = before and is_theirs(context, stage) and is_open_to(context, before)
    dates = age(context), context.character.apprenticed_at
    for at_age in sorted(used, key=lambda at: -1 if at is None else at):
        budget = year_left(context, stage, at_age)
        left = budget.total
        points = count(abs(left), stage.unit)
        mark: Mark = "✔"
        words = ""
        if left and years and at_age == years.last:
            mark = "☞"
            words = f"{points} left to spend."
        elif left:
            words = f"{points} left, which go into the next year."
        if at_age not in years:
            mark = "☞" if may_have and None in dates else "✘"
            words = " ".join(unknown) or "The step doesn't give them this year."
        if left < 0:
            mark = "✘"
            over = f"{points} too many spent."
            words = over if at_age in years else f"{words} {over}"
        yield Check(
            step=f"{stage.label()}: "
            + ("no year" if at_age is None else f"age {at_age}"),
            mark=mark,
            words=words,
            citation=stage.citation,
            budget=budget,
        )
    # Told of together, since how many there are is up to whoever set the ages.
    others = years.count - sum(at in years for at in used)
    if others and not as_one:
        yearly = yearly_xp(context, stage)
        yield Check(
            step=f"{stage.label()}: other years",
            mark="✔",
            words=f"{count(others, 'year')} from age {years.first} to {years.last} with "
            "nothing spent or declared: "
            f"{count(max(0, yearly.total), stage.unit)} in each. What a year "
            "leaves goes into the next.",
            citation=stage.citation,
            budget=yearly,
        )
    vis = yearly_vis(context, stage) if years else None
    if vis and stage.lab_work:
        yield Check(
            step=f"{stage.label()}: vis",
            mark="✔",
            words=f"Lab work may use up to {count(vis.total, 'pawn')} of vis in "
            "each year, and none is kept for the next.",
            citation=stage.lab_work.citation,
            limit=vis,
        )


def _stage(context: RuleContext, stage_id: str | None) -> CreationStage | None:
    stage = context.catalog.get(stage_id or "")
    return stage if isinstance(stage, CreationStage) else None
