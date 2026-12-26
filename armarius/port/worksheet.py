"""The Creation Worksheet of a character still being made: the book's steps,
how each stands, what it has spent and what may be done there.

Pattern: Read Model, as a sheet's view is.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace

from ..catalog import Catalog, House
from ..rules import (
    CHARACTERISTIC_COSTS,
    SIZE_POINTS,
    Check,
    Mark,
    age,
    as_created,
    characteristic_total,
    confidence_points,
    confidence_score,
    count,
    flaw_points,
    has_apprenticeship,
    minor_flaws,
    points_held,
    virtue_points,
    worst,
)
from ..seats import Viewer
from ..store import SagaReads
from .creation import (
    EditCharacteristicsForm,
    Meter,
    MoveToPlayForm,
    OneAbilityForm,
    Subject,
    called,
    characteristics_meter,
    checks_of,
    subject,
)
from .description import house_marked, personality_traits, reputations
from .forms import Act
from .houses import still_to_come
from .identity import concept_step_acts
from .sheet import (
    Entry,
    Fact,
    PageView,
    Passage,
    SectionView,
    SeenContext,
    Summary,
)
from .taking import SIDES, AddVirtuesForm, entry_acts
from .traits import finishing_list
from .views import PAIRED, virtues_and_flaws
from .xp_table import Phrase, XpTable, budget_of, xp_steps, xp_table


@dataclass(frozen=True, slots=True, kw_only=True)
class StepView:
    """One step of making a character."""

    key: str
    title: str
    checks: tuple[Check, ...]
    meters: tuple[Meter, ...] = ()
    facts: tuple[Fact, ...] = ()
    phrases: tuple[Phrase, ...] = ()
    #: What the other steps still have to say, before the last is taken.
    review: Passage | None = None
    sections: tuple[SectionView, ...] = ()
    #: What the step itself lists, its buttons among the step's own.
    listed: SectionView | None = None
    #: What the step's points are typed in, if they are.
    table: XpTable | None = None
    acts: tuple[Act, ...] = ()

    @property
    def mark(self) -> Mark:
        """How it stands, which is well for a step with no checks."""
        return worst(("✔", *(check.mark for check in self.checks)))


@dataclass(frozen=True, slots=True, kw_only=True)
class WorksheetView(PageView):
    """The Worksheet as one who runs or plays the character may have it."""

    id: str
    name: str
    subtitle: str
    summary: Summary
    steps: tuple[StepView, ...]


def character_worksheet(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> WorksheetView | None:
    """None if `viewer` neither runs nor plays such a character, or their
    creation is over."""
    found = subject(saga, viewer, character_id, catalog)
    if found is None:
        return None
    steps = (*_steps(found),)
    steps = (*steps, _finishing(found, steps))
    done = sum(step.mark in ("✔", "☞") for step in steps)
    name = found.character.name
    return WorksheetView(
        saga_name=found.viewed.saga.name,
        season=found.viewed.saga.season,
        year=found.viewed.saga.year,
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
            facts=(Fact(label="Next step", value=_next_step(steps)),),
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


def _steps(found: Subject) -> Iterator[StepView]:
    """Every step but the last."""
    context, character = found.context, found.character
    yield StepView(
        key="concept",
        title="Concept",
        checks=(*checks_of(context, "concept"), *still_to_come(context)),
        facts=(*_concept(found.viewed),),
        acts=(*concept_step_acts(found),),
    )
    yield StepView(
        key="virtues",
        title="Virtues and Flaws",
        checks=checks_of(context, "virtues"),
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
    yield from _experience(found)


def _experience(found: Subject) -> Iterator[StepView]:
    """A step for each budget of experience, the checks about no one of them
    on the last."""
    context = found.context
    checks, steps = checks_of(context, "experience"), xp_steps(found.viewed)
    for step in steps:
        ids = {stage.id for stage in step.stages}
        if step == steps[-1]:
            ids.add("")
        budget, beside = budget_of(context, step), step.beside
        yield StepView(
            key=step.stage.id,
            title=step.stage.label(),
            checks=tuple(check for check in checks if check.stage in ids),
            meters=budget.meters,
            facts=budget.facts,
            phrases=budget.phrases,
            table=xp_table(found, step) if step.is_typed else None,
            acts=(
                Act(
                    label=beside.label(),
                    form=OneAbilityForm(
                        character_id=found.character.id, stage=beside.id
                    ),
                ),
            )
            if beside
            else (),
        )


def _concept(context: SeenContext) -> Iterator[Fact]:
    character = context.character
    kind = character.type
    yield Fact(label="Type", value=f"{kind[:1].upper()}{kind[1:]}")
    if kind == "magus" or character.house is not None:
        house = context.catalog.known(character.house or "")
        named = "(none)"
        if isinstance(house, House):
            named = house_marked(house, context.catalog)
        yield Fact(label="House", value=named)
    years, born = age(context.rules), character.year_of_birth
    known = years is not None
    yield Fact(
        label="Age", value=f"{years} (born {born})" if known else "(set Year Born)"
    )
    if has_apprenticeship(context.rules):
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
            entries=tuple(_priced(entry) for entry in entries if entry.group == kind),
            entry_acts=("Edit…",),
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
    if others := tuple(_priced(entry) for entry in entries if not entry.group):
        yield SectionView(key="others", title="Others", columns=columns, entries=others)


def _priced(entry: Entry) -> Entry:
    if not entry.group:
        return replace(entry, cells=(*entry.cells, entry.note))
    size = entry.cells[1]
    points = {each.capitalize(): points for each, points in SIZE_POINTS.items()}[size]
    cells = (*entry.cells, str(points) if points else "free")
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
        facts=(
            Fact(
                label="Confidence",
                value=f"{score.total}, {count(points.total, 'point')}",
            ),
        ),
        review=Passage(title="Review", lines=review or ("every check passes",)),
        listed=finishing_list(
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
