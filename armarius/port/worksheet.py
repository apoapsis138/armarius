"""The Creation Worksheet of a character still being made: the book's steps,
how each stands, what it has spent and what may be done there.

Pattern: Read Model, as a sheet's view is.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, replace

from ..calendarium import season_of
from ..catalog import Catalog, SampleChildhood
from ..rules import (
    CHARACTERISTIC_COSTS,
    SIZE_POINTS,
    Check,
    Mark,
    age,
    apprenticeship_stage,
    as_created,
    belongs_to_tradition,
    characteristic_total,
    concept_begun,
    confidence_points,
    confidence_score,
    count,
    flaw_points,
    has_apprenticeship,
    has_tradition_house,
    is_abandoned_apprentice,
    is_begun,
    is_by_seasons,
    minor_flaws,
    points_held,
    shared_apprenticeship,
    virtue_points,
    with_spent,
    worst,
)
from ..seats import Viewer
from ..store import SagaReads
from .biography import AbandonedAgeForm, ApprenticeshipAgeForm, may_write
from .childhoods import SampleChildhoodForm
from .creation import (
    EditCharacteristicsForm,
    Meter,
    MoveToPlayForm,
    OneAbilityForm,
    called,
    characteristics_meter,
    checks_of,
)
from .description import (
    house_fact,
    origin_fact,
    personality_traits,
    reputations,
    tradition_fact,
)
from .forms import Act
from .houses import still_to_come
from .identity import concept_step_acts
from .move_forms import date_panel
from .parens import ChooseParensForm, may_edit_lineage, parens_fact
from .personal_gear import starting_gear, weights
from .raw_vis import starting_vis
from .sheet import (
    Entry,
    Fact,
    PageView,
    Passage,
    SectionView,
    SeenContext,
    Summary,
    stacked,
)
from .stage_years import (
    LabYearsView,
    YearStripView,
    lab_years_view,
    no_years_note,
    year_meter,
    year_strip,
    years_mode,
)
from .starting_spells import spells_section
from .step_seasons import SeasonsRead, StepSeasons, seasons_read, step_seasons
from .subject import Subject, subject
from .taking import SIDES, AddVirtuesForm, entry_acts
from .traits import finishing_sections
from .views import PAIRED, virtues_and_flaws
from .xp_table import (
    XpStep,
    XpTableView,
    budget_of,
    xp_steps,
    xp_table_view,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class StepView:
    """One step of making a character."""

    key: str
    title: str
    checks: tuple[Check, ...]
    #: Whether anyone has got to it, where its checks can't say.
    begun: bool = True
    meters: tuple[Meter, ...] = ()
    #: Whether its meters stay in sight over what scrolls, as experience does.
    pins_meters: bool = False
    facts: tuple[Fact, ...] = ()
    phrases: tuple[str, ...] = ()
    #: What typing in its table never changes, unlike `facts`.
    settled: tuple[Fact, ...] = ()
    #: What the other steps still have to say, before the last is taken.
    review: Passage | None = None
    sections: tuple[SectionView, ...] = ()
    #: The starting spells, for each of its stages that buys them.
    spells: tuple[SectionView, ...] = ()
    #: Year-by-year picker and lab seasons strip for a stage that follows another.
    years: YearStripView | None = None
    #: Listed lab years under Lump-sum years.
    lab_years: LabYearsView | None = None
    #: Whether it is planned season by season; None where it can't be.
    seasons: StepSeasons | None = None
    #: Whether they come before what is typed in its table, as where every year of
    #: the step is planned and only a Virtue's points are left to type.
    lists_seasons_first: bool = False
    #: Empty-state explanation when a yearly stage has no years yet.
    empty_note: str = ""
    #: What the step's points are typed in, if they are.
    table: XpTableView | None = None
    acts: tuple[Act, ...] = ()

    @property
    def lists(self) -> tuple[SectionView, ...]:
        """Everything it lists, but for what its points are typed in."""
        seasons = self.seasons.listed if self.seasons else None
        return (*self.sections, *self.spells, *((seasons,) if seasons else ()))

    @property
    def mark(self) -> Mark:
        """How it stands: as the worst of its checks does, and no better than ○
        until anyone has got to it."""
        reached: Mark = "✔" if self.begun else "○"
        return worst((reached, *(check.mark for check in self.checks)))


@dataclass(frozen=True, slots=True, kw_only=True)
class WorksheetView(PageView):
    """The Worksheet as one who runs or plays the character may have it."""

    id: str
    name: str
    subtitle: str
    summary: Summary
    steps: tuple[StepView, ...]


def character_worksheet(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    catalog: Catalog,
    *,
    chosen_years: Mapping[str, int | None] | None = None,
) -> WorksheetView | None:
    """None if `viewer` neither runs nor plays such a character, or their
    creation is over."""
    with saga.snapshot():
        found = subject(saga, viewer, character_id, catalog, "In Creation")
        if found is None:
            return None
        panel = date_panel(saga, viewer)
        parens = parens_fact(saga, viewer, found.seen, catalog, in_full=True)
        spent = seasons_read(saga, viewer, found, catalog)
    before = (*_steps(found, chosen_years or {}, parens, spent),)
    steps = (*before, _finishing(found, before))
    done = sum(step.mark == "✔" for step in steps)
    name = found.character.name
    now = season_of(found.viewed.saga.date)
    return WorksheetView(
        saga_name=found.viewed.saga.name,
        season=now.season,
        year=now.year,
        panel=panel,
        book_codes=catalog.codes,
        medallions=found.viewed.saga.medallions,
        id=character_id,
        name=name,
        subtitle=" · ".join(
            (
                "Creation Worksheet",
                found.character.play_state,
                f"{done} of {count(len(steps), 'step')} done",
                _tally(check for step in steps for check in step.checks),
            )
        ),
        summary=Summary(
            title=called(found.seen),
            facts=(Fact(label="Next step", value=_next_step(before)),),
        ),
        steps=steps,
    )


def _next_step(steps: tuple[StepView, ...]) -> str:
    for mark in ("✘", "○"):
        for step in steps:
            if step.mark == mark:
                return step.title
    return "Move to In Play"


def _tally(checks: Iterable[Check]) -> str:
    marks = [check.mark for check in checks]
    broken, undone, advice = (marks.count(mark) for mark in ("✘", "○", "☞"))
    said = (
        f"{count(broken, 'rule')} broken" if broken else "",
        f"{undone} not done yet" if undone else "",
        f"{advice} advice" if advice else "",
    )
    return ", ".join(filter(None, said)) or "every check passes"


def _steps(
    found: Subject,
    chosen_years: Mapping[str, int | None],
    parens: Fact | None,
    spent: SeasonsRead,
) -> Iterator[StepView]:
    """Every step but the last."""
    context, character = found.context, found.character
    yield StepView(
        key="concept",
        title="Concept",
        checks=(*checks_of(context, "concept"), *still_to_come(context)),
        begun=concept_begun(character)
        or bool(character.house or character.mythic_kind),
        facts=(*_concept(found.viewed),),
        acts=(*concept_step_acts(found),),
    )
    yield StepView(
        key="virtues",
        title="Virtues and Flaws",
        checks=checks_of(context, "virtues"),
        begun=bool(character.virtues_and_flaws),
        facts=(*_points(found.viewed),),
        sections=(*_virtues_and_flaws(found),),
    )
    points = characteristics_meter(context)
    scores = {name: characteristic_total(context, name).lines for name in PAIRED}
    yield StepView(
        key="characteristics",
        title="Characteristics",
        checks=checks_of(context, "characteristics"),
        meters=(points,),
        facts=(
            *(
                Fact(
                    label=name.capitalize(),
                    value=f"{sum(line.amount for line in lines):+d} (bought "
                    f"{lines[0].amount:+d}, "
                    f"cost {CHARACTERISTIC_COSTS[lines[0].amount]:+d})",
                )
                for name, lines in scores.items()
            ),
            Fact(label="Points", value=f"{points.spent} of {points.total}"),
        ),
        acts=(
            Act(
                label="Edit Characteristics",
                form=EditCharacteristicsForm(character_id=character.id),
            ),
        ),
    )
    yield from _experience(found, chosen_years, parens, spent)
    yield StepView(
        key="equipment",
        title="Equipment",
        checks=checks_of(context, "equipment"),
        begun=bool(character.gear or character.raw_vis),
        facts=weights(context),
        sections=(starting_gear(found), starting_vis(found)),
    )


def _experience(
    found: Subject,
    chosen_years: Mapping[str, int | None],
    parens: Fact | None,
    spent: SeasonsRead,
) -> Iterator[StepView]:
    """A step for each budget of experience, the checks about no one of them
    on the last. A magus's `parens` is chosen on their apprenticeship's."""
    context, character = found.context, found.character
    lived = with_spent(context, spent.spent, spent.knows)
    checks, steps = checks_of(lived, "experience"), xp_steps(found.viewed)
    shown = [stage.id for step in steps for stage in step.stages]
    stepless = {check.stage for check in checks}.difference(shown)
    trained = apprenticeship_stage(context) if parens else None
    # Until these are known a step may have no points to spend.
    ages_set = (
        age(context) is not None
        and (character.apprenticed_at is not None or not has_apprenticeship(context))
        and (character.abandoned_at is not None or not is_abandoned_apprentice(context))
    )
    for step in steps:
        ids = {stage.id for stage in step.stages}
        if step == steps[-1]:
            ids |= stepless
        budget = budget_of(context, step)
        touched = any(is_begun(character, stage.id) for stage in step.stages)
        mine = [check for check in checks if check.stage in ids]
        if touched:
            # Points left in one of its budgets are advice once any is spent.
            mine = [
                replace(each, mark="☞") if each.unspent and each.mark == "○" else each
                for each in mine
            ]
        settled = (parens,) if parens and step.stage == trained else ()
        acts = _experience_acts(found, step, has_parens=bool(settled))
        seasons = step_seasons(found, spent, step.stage, [s.stage.id for s in steps])
        planned = is_by_seasons(context, step.stage)
        if step.stage.follows and not planned:
            yield replace(
                _follows_step(found, step, mine, touched or ages_set, chosen_years),
                seasons=seasons,
            )
            continue
        by_seasons = planned or bool(seasons and seasons.is_on)
        # A Virtue may still give points to spend beside the seasons.
        spends = not by_seasons or any(
            each.total or each.spent for each in budget.meters
        )
        # The line over their seasons says who trained them.
        is_said = by_seasons and spent.parens and seasons and seasons.span
        yield StepView(
            seasons=seasons,
            lists_seasons_first=by_seasons,
            key=step.stage.id,
            title=step.stage.label(),
            checks=tuple(mine),
            begun=by_seasons or touched or ages_set,
            meters=budget.meters if spends else (),
            pins_meters=spends,
            facts=budget.facts if spends else (),
            phrases=budget.phrases if spends else (),
            settled=() if is_said else settled,
            spells=tuple(
                spells_section(found, stage)
                for stage in step.stages
                if spends and stage.buys == ("spells",)
            ),
            table=xp_table_view(found, step) if spends and step.is_typed else None,
            acts=tuple(acts),
        )


def _experience_acts(found: Subject, step: XpStep, *, has_parens: bool) -> list[Act]:
    """What may be done on a step of experience, but for spending its points."""
    context, beside = found.context, step.beside
    acts: list[Act] = []
    if has_parens and may_edit_lineage(found):
        choose = ChooseParensForm(character_id=found.character.id)
        acts.append(Act(label="Choose Parens", form=choose))
    if beside:
        acts.append(
            Act(
                label=beside.label(),
                form=OneAbilityForm(character_id=found.character.id, stage=beside.id),
            )
        )
    if any(
        isinstance(each, SampleChildhood) and each.stage == step.stage.id
        for each in context.catalog.entries.values()
    ):
        acts.append(
            Act(
                label="Use a sample childhood",
                form=SampleChildhoodForm(
                    character_id=found.character.id, stage=step.stage.id
                ),
            )
        )
    shared = shared_apprenticeship(context, step.stage)
    if shared is not None and shared.share == "abandoned":
        if may_write(found, "apprenticed_at"):
            acts.append(
                Act(
                    label="Edit Age of Apprenticeship",
                    form=ApprenticeshipAgeForm(character_id=found.character.id),
                )
            )
        if may_write(found, "abandoned_at"):
            acts.append(
                Act(
                    label="Edit Age Abandoned At",
                    form=AbandonedAgeForm(character_id=found.character.id),
                )
            )
    return acts


def _follows_step(
    found: Subject,
    step: XpStep,
    checks: list[Check],
    begun: bool,
    chosen_years: Mapping[str, int | None],
) -> StepView:
    """A step whose years follow another (NoYears, InAYear, or OnePool)."""
    context, stage = found.context, step.stage
    mode = years_mode(context, stage)
    if mode == "no_years":
        return StepView(
            key=stage.id,
            title=stage.label(),
            checks=tuple(checks),
            begun=begun,
            empty_note=no_years_note(stage),
        )
    budget = budget_of(context, step)
    if mode == "one_pool":
        spells = (spells_section(found, stage),) if "spells" in stage.buys else ()
        return StepView(
            key=stage.id,
            title=stage.label(),
            checks=tuple(checks),
            begun=begun,
            meters=budget.meters,
            pins_meters=True,
            facts=budget.facts,
            phrases=budget.phrases,
            spells=spells,
            lab_years=lab_years_view(found, stage),
            table=xp_table_view(found, step) if step.is_typed else None,
        )
    has_chosen = stage.id in chosen_years
    strip = year_strip(
        context, stage, chosen_years.get(stage.id), has_chosen=has_chosen
    )
    age = strip.selected_age
    spells = (spells_section(found, stage, age=age),) if "spells" in stage.buys else ()
    return StepView(
        key=stage.id,
        title=stage.label(),
        checks=tuple(checks),
        begun=begun,
        meters=(year_meter(context, stage, age),),
        pins_meters=True,
        facts=budget.facts,
        phrases=budget.phrases,
        spells=spells,
        years=strip,
        table=xp_table_view(found, step, age=age) if step.is_typed else None,
    )


def _concept(context: SeenContext) -> Iterator[Fact]:
    character = context.character
    kind = character.type
    yield Fact(label="Type", value=f"{kind[:1].upper()}{kind[1:]}")
    if kind == "magus" or character.house is not None:
        yield house_fact(context.catalog, character.house, empty="(none)")
    if origin := origin_fact(context, empty="(none)"):
        yield origin
    if has_tradition_house(context.rules) or belongs_to_tradition(character):
        yield tradition_fact(context, empty="(none)")
    years, born = age(context.rules), character.year_of_birth
    known = years is not None
    yield Fact(label="Age", value=f"{years} (born {born})" if known else "(set Age)")
    if has_apprenticeship(context.rules) and not is_abandoned_apprentice(context.rules):
        begun = character.apprenticed_at
        said = "(not set)" if begun is None else str(begun)
        yield Fact(label="Age of Apprenticeship", value=said)


def _points(context: SeenContext) -> Iterator[Fact]:
    rules = context.rules
    virtues, flaws = virtue_points(rules), flaw_points(rules)
    if virtues is None or flaws is None:
        return
    created = as_created(rules)
    spent, taken = points_held(created, "virtue"), points_held(created, "flaw")
    allowed = virtues.total + spent
    yield Fact(label="Virtue points", value=f"{spent} (allowed {allowed})")
    minor, most = minor_flaws(rules)
    limit = "" if most is None else f", {minor} of {most} Minor Flaws"
    yield Fact(label="Flaw points", value=f"{taken} of {flaws.total + taken}{limit}")
    house = context.catalog.known(context.character.house or "")
    given = [
        context.catalog.label(held)
        for held in context.character.virtues_and_flaws
        if held.grant and held.grant.by_house
    ]
    if house and given:
        yield Fact(label="Free from the House", value=", ".join(given))


def _virtues_and_flaws(found: Subject) -> Iterator[SectionView]:
    held = found.character.virtues_and_flaws
    entries = [
        replace(entry, acts=entry_acts(found, taken, "Edit…"))
        for entry, taken in zip(virtues_and_flaws(found.viewed), held, strict=True)
    ]
    columns = ("Name", "Tier", "Type", "Points")
    for kind, side in SIDES.items():
        yield SectionView(
            key=kind,
            title=side,
            columns=columns,
            numeric_columns=("Points",),
            entries=_stacked_and_priced(e for e in entries if e.group == kind),
            entry_acts=("Edit…", "Delete"),
            acts=(
                Act(
                    label=f"Add {side}…",
                    form=AddVirtuesForm(
                        character_id=found.character.id,
                        kind=kind,
                        play_state="In Creation",
                    ),
                ),
            ),
        )
    if others := _stacked_and_priced(e for e in entries if not e.group):
        yield SectionView(
            key="others",
            title="Others",
            columns=columns,
            numeric_columns=("Points",),
            entries=others,
        )


def _stacked_and_priced(entries: Iterable[Entry]) -> tuple[Entry, ...]:
    return tuple(_priced(entry, taken) for entry, taken in stacked(entries))


def _priced(entry: Entry, taken: int) -> Entry:
    """`entry` with the points of all `taken` of it."""
    if not entry.group:
        return replace(entry, cells=(*entry.cells, entry.note))
    size = entry.cells[1]
    points = {each.capitalize(): points for each, points in SIZE_POINTS.items()}[size]
    cells = (*entry.cells, str(points * taken) if points else "free")
    return replace(entry, group="", cells=cells)


def _finishing(found: Subject, steps: tuple[StepView, ...]) -> StepView:
    context, character = found.context, found.character
    review = tuple(
        f"{step.title}: {_tally(step.checks)}"
        for step in steps
        if any(check.mark != "✔" for check in step.checks)
    )
    score, points = confidence_score(context), confidence_points(context)
    return StepView(
        key="finishing",
        title="Finishing Touches",
        checks=checks_of(context, "finishing"),
        # Its last act ends the Worksheet, so it is never behind them.
        begun=False,
        facts=(
            Fact(
                label="Confidence",
                value=f"{score.total}, {count(points.total, 'point')}",
            ),
        ),
        review=Passage(title="Review", lines=review or ("every check passes",)),
        sections=finishing_sections(
            found,
            personality_traits(found.viewed),
            reputations(found.viewed),
        ),
        acts=(
            Act(
                label="Move to In Play",
                form=MoveToPlayForm(character_id=character.id),
                intent="move_to_play",
            ),
        ),
    )
