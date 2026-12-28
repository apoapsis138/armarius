"""The years of a creation stage that follows another (DE pp. 44, 50-51):
per-year choices, carry-over bars, lab seasons, vis allowance, out-of-range
years, and Lump-sum years mode.

Pattern: Presentation Model. The port works out every year's points, marks,
vis allowance, and lab years; the desktop only draws them.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Literal

from ..catalog import Ability, Catalog, CreationStage
from ..commands import DeclareLabSeasons, Refused
from ..records import Character, CreationSpend, LabSeasons, check_int
from ..rules import (
    Mark,
    RuleContext,
    ability_row,
    as_they_were,
    count,
    is_open_to,
    spends_from,
    takes_no_year,
    yearly_xp,
    years_given,
)
from ..rules.ledger import lab_seasons
from ..rules.stage_years import (
    Years,
    carried_before,
    given_once,
    lab_season_cost,
    year_left,
    yearly_vis,
)
from ..seats import Viewer
from ..store import SagaReads
from .creation import Edit, Meter, Subject, called, number, subject, text
from .form_retry import OUT_OF_DATE
from .forms import Act, Answer, Asked, Choice, FormRequest, Question

#: Maximum in-range years materialized into the drop-down so an extreme
#: year of birth never exhausts memory.
_MAX_LISTED_YEARS = 2000
#: Maximum lab seasons in one year.
_MOST_SEASONS = 4

type YearsMode = Literal["no_years", "in_a_year", "one_pool"]


@dataclass(frozen=True, slots=True, kw_only=True)
class YearChoice:
    """One selectable year (or out-of-range / no-year bucket) in the picker."""

    age: int | None
    #: 1-based position among valid years; None when outside range or no year.
    number: int | None
    total_years: int
    in_range: bool
    mark: Mark
    left: int
    carried: int
    lab_seasons: int
    lab_taken: int
    closed_label: str
    list_label: str


@dataclass(frozen=True, slots=True, kw_only=True)
class YearStripView:
    """The year-by-year strip over After Apprenticeship."""

    stage_id: str
    choices: tuple[YearChoice, ...]
    selected_index: int
    selected_age: int | None
    can_prev: bool
    can_next: bool
    lab_seasons: int
    lab_taken: int
    lab_editable: bool
    #: Upper bound for the lab-seasons control (up to _MOST_SEASONS when open & in range, else current).
    lab_max: int
    #: Points taken by 0.._MOST_SEASONS lab seasons in this year (for live display).
    lab_costs: tuple[int, ...] = ()
    vis_pawns: int | None
    vis_text: str
    vis_short: str
    vis_tooltip: str


@dataclass(frozen=True, slots=True, kw_only=True)
class LabYearRow:
    """One year with declared lab seasons under Lump-sum years."""

    age: int
    year_label: str
    in_range: bool
    seasons: int
    #: Upper bound for the inline spinbox (up to _MOST_SEASONS when open & in range, else current).
    lab_max: int
    points_taken: int
    delete: Act


@dataclass(frozen=True, slots=True, kw_only=True)
class LabYearsView:
    """The Lab years section shown under Lump-sum years."""

    stage_id: str
    vis_line: str
    rows: tuple[LabYearRow, ...]
    add: Act | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class LabSeasonsSave:
    """Prepared `DeclareLabSeasons` command, or refusal / unchanged."""

    command: DeclareLabSeasons | None = None
    refused: Refused | None = None


def years_mode(context: RuleContext, stage: CreationStage) -> YearsMode:
    """Whether a stage that follows another is empty, year by year, or pooled."""
    years, _ = years_given(context, stage)
    has_entries = any(
        line.budget == stage.id for line in context.character.creation_ledger
    )
    if not years and not has_entries:
        return "no_years"
    return "one_pool" if takes_no_year(context, stage) else "in_a_year"


def no_years_note(stage: CreationStage) -> str:
    """Empty-state explanation naming Concept's age fields."""
    return (
        f"No years {stage.label().lower()} are counted yet. "
        "Set Age and Age of Apprenticeship on Concept if this magus has "
        f"years {stage.label().lower()}."
    )


def _in_range_choice(
    *,
    at_age: int,
    number: int,
    total_years: int,
    carried: int,
    per_year: int,
    bonus: int,
    seasons: int,
    taken: int,
    spent: int,
) -> YearChoice:
    left = carried + per_year + bonus - taken - spent
    mark: Mark = "✘" if left < 0 else ("✔" if left == 0 else "☞")
    closed = f"Year {number} of {total_years}, age {at_age}"
    pts = f"{abs(left)} over" if left < 0 else f"{left} left"
    lab_tag = f" · {seasons} lab" if seasons else ""
    return YearChoice(
        age=at_age,
        number=number,
        total_years=total_years,
        in_range=True,
        mark=mark,
        left=left,
        carried=carried,
        lab_seasons=seasons,
        lab_taken=taken,
        closed_label=closed,
        list_label=f"{closed} · {pts}{lab_tag}",
    )


def year_choices(context: RuleContext, stage: CreationStage) -> tuple[YearChoice, ...]:
    """Every valid year in order (with running carry-over), plus any
    out-of-range or no-year spends/lab seasons marked ✘."""
    years, _ = years_given(context, stage)
    per_year = yearly_xp(context, stage).total
    once = sum(line.amount for line in given_once(context, stage))
    spent_by_age: Counter[int | None] = Counter()
    for spend in spends_from(context, stage.id):
        spent_by_age[spend.age] += spend.amount
    lab_by_age = {held.age: held.seasons for held in lab_seasons(context, stage.id)}

    choices: list[YearChoice] = []
    total_years = years.count
    listed_count = min(total_years, _MAX_LISTED_YEARS)
    listed_ages: set[int] = set()
    running = 0
    if listed_count:
        start = years.first
        for offset in range(listed_count):
            at_age = start + offset
            listed_ages.add(at_age)
            seasons = lab_by_age.get(at_age, 0)
            choice = _in_range_choice(
                at_age=at_age,
                number=offset + 1,
                total_years=total_years,
                carried=running,
                per_year=per_year,
                bonus=once if offset == 0 else 0,
                seasons=seasons,
                taken=lab_season_cost(context, stage, seasons),
                spent=spent_by_age.get(at_age, 0),
            )
            running = choice.left
            choices.append(choice)
        beyond = sorted(
            {
                at
                for at in spent_by_age
                if at is not None and at in years and at not in listed_ages
            }
            | {at for at in lab_by_age if at in years and at not in listed_ages}
        )
        last_offset = listed_count - 1
        for at_age in beyond:
            offset = at_age - start
            running += (offset - last_offset - 1) * per_year
            seasons = lab_by_age.get(at_age, 0)
            choice = _in_range_choice(
                at_age=at_age,
                number=offset + 1,
                total_years=total_years,
                carried=running,
                per_year=per_year,
                bonus=0,
                seasons=seasons,
                taken=lab_season_cost(context, stage, seasons),
                spent=spent_by_age.get(at_age, 0),
            )
            running = choice.left
            last_offset = offset
            choices.append(choice)

    extras = {at for at in spent_by_age if at is None or at not in years} | {
        at for at in lab_by_age if at not in years
    }
    for extra in sorted(extras, key=lambda at: (at is None, at or 0)):
        spent = spent_by_age.get(extra, 0)
        seasons = lab_by_age.get(extra, 0) if extra is not None else 0
        closed = "No year" if extra is None else f"Age {extra} (outside range)"
        parts: list[str] = []
        if spent:
            parts.append(f"{spent} spent")
        if seasons:
            parts.append(f"{seasons} lab")
        detail = " · ".join(parts) if parts else "0 spent"
        choices.append(
            YearChoice(
                age=extra,
                number=None,
                total_years=total_years,
                in_range=False,
                mark="✘",
                left=-spent,
                carried=0,
                lab_seasons=seasons,
                lab_taken=0,
                closed_label=closed,
                list_label=f"{closed} · {detail}",
            )
        )
    return tuple(choices)


def pick_year_index(
    choices: tuple[YearChoice, ...],
    chosen_age: int | None,
    *,
    has_chosen: bool,
) -> int:
    """Keep the chosen year if still listed; otherwise open on the first year
    with work left (mark != ✔), else the last year."""
    if has_chosen:
        for index, choice in enumerate(choices):
            if choice.age == chosen_age:
                return index
    for index, choice in enumerate(choices):
        if choice.mark != "✔":
            return index
    return len(choices) - 1


def year_meter(context: RuleContext, stage: CreationStage, at_age: int | None) -> Meter:
    """The pinned bar for one year, with carry-over note."""
    breakdown = year_left(context, stage, at_age)
    carried = carried_before(context, stage, at_age) if at_age is not None else 0
    spent = sum(
        spend.amount for spend in spends_from(context, stage.id) if spend.age == at_age
    )
    available = breakdown.total + spent
    note = ""
    if carried > 0:
        note = f"{carried} carried in"
    elif carried < 0:
        note = f"{abs(carried)} over earlier"
    label = "No year" if at_age is None else f"Age {at_age}"
    unit = f"{stage.unit.removeprefix('spell ')}s"
    return Meter(
        label=label,
        spent=spent,
        total=available,
        unit="xp" if stage.unit == "experience point" else unit,
        note=note,
    )


def _vis_lines(
    context: RuleContext, stage: CreationStage, at_age: int | None
) -> tuple[int | None, str, str, str]:
    """(pawns, full text, compact text, tooltip) for the year's vis allowance."""
    if stage.lab_work is None:
        return None, "", "", ""
    then = (
        as_they_were(context, stage, at_age)
        if at_age is not None
        else context.character
    )
    vis = yearly_vis(
        context if then == context.character else replace(context, character=then),
        stage,
    )
    if vis is None:
        return None, "", "", ""
    ability = context.catalog.get(stage.lab_ability or "")
    ab_name = ability.label() if isinstance(ability, Ability) else "Magic Theory"
    per = stage.lab_work.vis_per_score
    pawns = vis.total
    unit = count(pawns, "pawn")
    full = f"Vis: up to {unit} ({ab_name} × {per})"
    short = f"Vis: up to {unit}"
    cite = stage.lab_work.citation.printed_with(context.catalog.book_codes)
    score = pawns // per if per else 0
    tip = f"{ab_name} {score} × {per} = {unit} ({cite}; does not carry over)"
    return pawns, full, short, tip


def year_strip(
    context: RuleContext,
    stage: CreationStage,
    chosen_age: int | None = None,
    *,
    has_chosen: bool = False,
) -> YearStripView:
    """Build the year-by-year strip view for `stage`."""
    choices = year_choices(context, stage)
    idx = pick_year_index(choices, chosen_age, has_chosen=has_chosen)
    selected = choices[idx]
    pawns, vis_text, vis_short, vis_tooltip = _vis_lines(context, stage, selected.age)
    can_grow = (
        stage.lab_work is not None
        and selected.age is not None
        and selected.in_range
        and is_open_to(context, stage)
    )
    lab_editable = can_grow or (
        stage.lab_work is not None
        and selected.age is not None
        and selected.lab_seasons > 0
    )
    lab_max = _MOST_SEASONS if can_grow else selected.lab_seasons
    lab_costs = (
        tuple(lab_season_cost(context, stage, s) for s in range(_MOST_SEASONS + 1))
        if stage.lab_work is not None and selected.in_range
        else ()
    )
    return YearStripView(
        stage_id=stage.id,
        choices=choices,
        selected_index=idx,
        selected_age=selected.age,
        can_prev=idx > 0,
        can_next=idx < len(choices) - 1,
        lab_seasons=selected.lab_seasons,
        lab_taken=selected.lab_taken,
        lab_editable=lab_editable,
        lab_max=lab_max,
        lab_costs=lab_costs,
        vis_pawns=pawns,
        vis_text=vis_text,
        vis_short=vis_short,
        vis_tooltip=vis_tooltip,
    )


def lab_years_view(found: Subject, stage: CreationStage) -> LabYearsView | None:
    """The Lump-sum Lab years section: vis line, listed lab years, and Add act."""
    if stage.lab_work is None:
        return None
    context = found.context
    years, _ = years_given(context, stage)
    pawns, _, _, _ = _vis_lines(context, stage, None)
    ability = context.catalog.get(stage.lab_ability or "")
    ab_name = ability.label() if isinstance(ability, Ability) else "Magic Theory"
    per = stage.lab_work.vis_per_score
    vis_line = (
        f"Vis: up to {count(pawns or 0, 'pawn')} a year "
        f"({ab_name} × {per}, not kept year to year)"
    )

    is_open = is_open_to(context, stage)
    declared = sorted(lab_seasons(context, stage.id), key=lambda each: each.age)
    declared_ages = {each.age for each in declared}
    rows: list[LabYearRow] = []
    for held in declared:
        in_range = held.age in years
        if in_range:
            number = held.age - years.first + 1
            year_label = f"Year {number} of {years.count}"
            taken = lab_season_cost(context, stage, held.seasons)
        else:
            year_label = "Outside range"
            taken = 0
        delete = Act(
            label="Delete",
            form=DeleteLabYearForm(
                character_id=found.character.id, stage=stage.id, age=held.age
            ),
            in_full=f"Remove lab seasons at age {held.age}",
            intent="take_off",
        )
        rows.append(
            LabYearRow(
                age=held.age,
                year_label=year_label,
                in_range=in_range,
                seasons=held.seasons,
                lab_max=_MOST_SEASONS if (in_range and is_open) else held.seasons,
                points_taken=taken,
                delete=delete,
            )
        )

    can_add = (
        is_open
        and bool(years)
        and len(declared_ages & _listed_ages(years))
        < min(years.count, _MAX_LISTED_YEARS)
    )
    add = (
        Act(
            label="Add lab year…",
            form=AddLabYearForm(character_id=found.character.id, stage=stage.id),
        )
        if can_add
        else None
    )
    return LabYearsView(stage_id=stage.id, vis_line=vis_line, rows=tuple(rows), add=add)


def lab_seasons_command(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    stage_id: str,
    catalog: Catalog,
    *,
    age: int,
    seasons: Edit[int],
) -> LabSeasonsSave:
    """Prepare `DeclareLabSeasons` against a fresh snapshot, checking the
    baseline `seasons.over` so concurrent changes aren't overwritten."""
    try:
        check_int(age, "age", minimum=0)
        check_int(seasons.over, "saved seasons", minimum=0)
        check_int(seasons.now, "seasons", minimum=0)
    except ValueError as error:
        return LabSeasonsSave(refused=Refused("invalid", str(error)))
    if seasons.now > _MOST_SEASONS:
        return LabSeasonsSave(
            refused=Refused("invalid", f"A year has at most {_MOST_SEASONS} seasons.")
        )
    if seasons.now == seasons.over:
        return LabSeasonsSave()
    with saga.snapshot():
        found = subject(saga, viewer, character_id, catalog)
        if found is None:
            later = subject(saga, viewer, character_id, catalog, play_state=None)
            if later is not None and later.character.play_state == "In Play":
                return LabSeasonsSave(
                    refused=Refused("invalid", f"{called(later.seen)} is In Play now.")
                )
            return LabSeasonsSave(refused=Refused("stale", OUT_OF_DATE))
        stage = found.context.budget(stage_id)
        if stage is None or stage.lab_work is None:
            return LabSeasonsSave(refused=Refused("stale", OUT_OF_DATE))
        current = next(
            (
                held.seasons
                for held in lab_seasons(found.context, stage.id)
                if held.age == age
            ),
            0,
        )
        if current != seasons.over:
            return LabSeasonsSave(refused=Refused("stale", OUT_OF_DATE))
        years, _ = years_given(found.context, stage)
        can_grow = is_open_to(found.context, stage) and age in years
        if seasons.now > current and not can_grow:
            return LabSeasonsSave(refused=Refused("stale", OUT_OF_DATE))
        return LabSeasonsSave(
            command=DeclareLabSeasons(
                actor=found.actor,
                read=found.read,
                character_id=character_id,
                budget=stage_id,
                age=age,
                seasons=seasons.now,
            )
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class AddLabYearForm:
    """Pick a year after apprenticeship and how many lab seasons it had."""

    character_id: str
    stage: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog)
        stage = found.context.budget(self.stage) if found else None
        if (
            found is None
            or stage is None
            or stage.lab_work is None
            or not is_open_to(found.context, stage)
        ):
            return None
        years, _ = years_given(found.context, stage)
        if not years:
            return None
        taken = {held.age for held in lab_seasons(found.context, stage.id)}
        listed = min(years.count, _MAX_LISTED_YEARS)
        options = tuple(
            Choice(
                value=str(years.first + i),
                label=f"Year {i + 1} of {years.count}, age {years.first + i}",
            )
            for i in range(listed)
            if (years.first + i) not in taken
        )
        if not options:
            return None

        def asks(given: Mapping[str, Answer]) -> Asked:
            picked = text(given, "age", options[0].value)
            seasons = number(given, "seasons", 1)
            problem = ""
            if not 1 <= seasons <= _MOST_SEASONS:
                problem = f"Choose from 1 to {_MOST_SEASONS} seasons."
            deducted = lab_season_cost(found.context, stage, seasons)
            says = (
                problem or f"Takes {count(deducted, stage.unit)} from {stage.label()}."
            )
            return Asked(
                questions=(
                    Question(
                        key="age",
                        label="Year",
                        kind="pick",
                        now=picked,
                        choices=options,
                    ),
                    Question(
                        key="seasons",
                        label="Lab seasons",
                        kind="number",
                        now=seasons,
                    ),
                ),
                says=says,
                problem=problem,
            )

        return FormRequest(
            title="Add Lab Year",
            asks=asks,
            build=lambda answers: DeclareLabSeasons(
                actor=found.actor,
                read=found.read,
                character_id=self.character_id,
                budget=self.stage,
                age=int(text(answers, "age", options[0].value)),
                seasons=number(answers, "seasons", 1),
            ),
            confirm="Add",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteLabYearForm:
    """Confirm removing declared lab seasons for a year."""

    character_id: str
    stage: str
    age: int

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog)
        stage = found.context.budget(self.stage) if found else None
        if found is None or stage is None or stage.lab_work is None:
            return None
        held = next(
            (
                each
                for each in lab_seasons(found.context, stage.id)
                if each.age == self.age
            ),
            None,
        )
        if held is None:
            return None
        years, _ = years_given(found.context, stage)
        returned = (
            lab_season_cost(found.context, stage, held.seasons)
            if self.age in years
            else 0
        )
        back = (
            f" {count(returned, stage.unit)} go back to {stage.label()}."
            if returned
            else ""
        )
        says = (
            f"Remove {count(held.seasons, 'lab season')} at age {self.age} "
            f"for {called(found.seen)}?{back}"
        )
        return FormRequest(
            title=f"Remove lab seasons at age {self.age}?",
            asks=lambda _: Asked(questions=(), says=says),
            build=lambda _: DeclareLabSeasons(
                actor=found.actor,
                read=found.read,
                character_id=self.character_id,
                budget=self.stage,
                age=self.age,
                seasons=0,
            ),
            confirm="Delete",
        )


def _listed_ages(years: Years) -> set[int]:
    count_shown = min(years.count, _MAX_LISTED_YEARS)
    return {years.first + i for i in range(count_shown)}


def without_stage_spends(
    character: Character, stage_id: str, *, age: int | None, by_year: bool
) -> Character:
    """`character` with every Art and Ability spend of `stage_id` (optionally
    only those at `age`) removed from its ledger and totals."""
    arts_drop: Counter[str] = Counter()
    abs_drop: Counter[tuple[str, str]] = Counter()
    kept: list[CreationSpend | LabSeasons] = []
    for line in character.creation_ledger:
        if (
            isinstance(line, CreationSpend)
            and line.budget == stage_id
            and (not by_year or line.age == age)
            and line.buys != "spells"
        ):
            if line.buys == "arts":
                arts_drop[line.target] += line.amount
            else:
                abs_drop[ability_row(character, line.target, line.detail)] += (
                    line.amount
                )
            continue
        kept.append(line)
    return replace(
        character,
        creation_ledger=tuple(kept),
        arts=tuple(
            replace(held, xp=max(0, held.xp - arts_drop[held.art]))
            for held in character.arts
        ),
        abilities=tuple(
            replace(
                held,
                xp=max(
                    held.granted_xp,
                    held.xp - abs_drop[ability_row(character, held.id, held.detail)],
                ),
            )
            for held in character.abilities
        ),
    )
