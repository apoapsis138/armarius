"""The Creation Worksheet of a character still being made: the book's steps,
how each stands, what it has spent and what may be done there.

Pattern: Read Model, as a sheet's view is.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from typing import Final

from ..catalog import Catalog
from ..rules import (
    CHARACTERISTIC_COSTS,
    SIZE_POINTS,
    Check,
    Mark,
    age,
    as_created,
    characteristic_total,
    concept_begun,
    confidence_points,
    confidence_score,
    count,
    flaw_points,
    has_apprenticeship,
    is_abandoned_apprentice,
    is_begun,
    label_of,
    minor_flaws,
    other_house,
    points_held,
    shared_apprenticeship,
    virtue_points,
    worst,
)
from ..seats import Viewer
from ..store import SagaReads
from .biography import AbandonedAgeForm, ApprenticeshipAgeForm, may_write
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
from .description import house_fact, personality_traits, reputations
from .forms import Act, Asked, FormRequest
from .houses import ORIGIN, still_to_come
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
from .xp_table import (
    Changed,
    Phrase,
    Typed,
    Unsaved,
    XpTableView,
    budget_of,
    save_all,
    unsaved,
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
    facts: tuple[Fact, ...] = ()
    phrases: tuple[Phrase, ...] = ()
    #: What the other steps still have to say, before the last is taken.
    review: Passage | None = None
    sections: tuple[SectionView, ...] = ()
    #: What the step itself lists, its buttons among the step's own.
    listed: SectionView | None = None
    #: What the step's points are typed in, if they are.
    table: XpTableView | None = None
    acts: tuple[Act, ...] = ()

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
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> WorksheetView | None:
    """None if `viewer` neither runs nor plays such a character, or their
    creation is over."""
    found = subject(saga, viewer, character_id, catalog)
    if found is None:
        return None
    before = (*_steps(found),)
    steps = (*before, _finishing(found, before))
    done = sum(step.mark == "✔" for step in steps)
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


def _steps(found: Subject) -> Iterator[StepView]:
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
    yield from _experience(found)


def _experience(found: Subject) -> Iterator[StepView]:
    """A step for each budget of experience, the checks about no one of them
    on the last."""
    context, character = found.context, found.character
    checks, steps = checks_of(context, "experience"), xp_steps(found.viewed)
    # Until these are known a step may have no points to spend.
    ages_set = (
        age(context) is not None
        and (character.apprenticed_at is not None or not has_apprenticeship(context))
        and (character.abandoned_at is not None or not is_abandoned_apprentice(context))
    )
    for step in steps:
        ids = {stage.id for stage in step.stages}
        if step == steps[-1]:
            ids.add("")
        budget, beside = budget_of(context, step), step.beside
        touched = any(is_begun(character, stage.id) for stage in step.stages)
        mine = [check for check in checks if check.stage in ids]
        if touched:
            # Points left in one of its budgets are advice once any is spent.
            mine = [
                replace(each, mark="☞") if each.unspent and each.mark == "○" else each
                for each in mine
            ]
        acts: list[Act] = []
        if beside:
            acts.append(
                Act(
                    label=beside.label(),
                    form=OneAbilityForm(
                        character_id=found.character.id, stage=beside.id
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
        yield StepView(
            key=step.stage.id,
            title=step.stage.label(),
            checks=tuple(mine),
            begun=touched or ages_set,
            meters=budget.meters,
            facts=budget.facts,
            phrases=budget.phrases,
            table=xp_table_view(found, step) if step.is_typed else None,
            acts=tuple(acts),
        )


def _concept(context: SeenContext) -> Iterator[Fact]:
    character = context.character
    kind = character.type
    yield Fact(label="Type", value=f"{kind[:1].upper()}{kind[1:]}")
    if kind == "magus" or character.house is not None:
        yield house_fact(context.catalog, character.house, empty="(none)")
    other = other_house(context.rules)
    if other and other.house == character.house:
        origin = house_fact(context.catalog, other.origin, empty="(none)")
        yield replace(origin, label=ORIGIN)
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
        # Its last act ends the Worksheet, so it is never behind them.
        begun=False,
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


#: How many lines a list in a box has at most.
_LISTED: Final = 10


@dataclass(frozen=True, slots=True, kw_only=True)
class SaveBeforePlayForm:
    """Whether to save what is typed on a character's Worksheet before they
    move to In Play, which drops it. It asks nothing if there is nothing to
    save, and it only saves: moving them is for `MoveToPlayForm`."""

    character_id: str
    #: What is typed and not saved, by its step's key.
    typed: Mapping[str, Typed]

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            found = subject(saga, viewer, self.character_id, catalog)
            if found is None or not (steps := unsaved(found, self.typed)):
                return None
            made = character_worksheet(saga, viewer, self.character_id, catalog)
        if made is None:
            return None
        passages = (_unsaved_rows(found, steps), *_recap(made))
        return FormRequest(
            title=f"Move {called(found.seen)} to In Play?",
            asks=lambda _: Asked(questions=(), passages=passages),
            build=lambda _: save_all(found, steps),
            confirm="Save and Move",
            instead="Move Without Saving",
        )


def _unsaved_rows(found: Subject, steps: Unsaved) -> Passage:
    def names(rows: tuple[Changed, ...]) -> str:
        held = (row.ability for row in rows)
        return ", ".join(
            sorted(label_of(found.context, "abilities", a.id, a.detail) for a in held)
        )

    lines = (f"{stage.label()}: {names(rows)}" for stage, rows in steps)
    return Passage(
        title="☞ Not saved on the Worksheet",
        lines=(*lines, "Moving to In Play drops them."),
    )


def _recap(made: WorksheetView) -> Iterator[Passage]:
    """How creation stands as saved: what breaks a rule, then what is still to
    do or advised."""
    checks = [check for step in made.steps for check in step.checks]
    for title, marks in (
        ("Against the rules", ("✘",)),
        ("Not yet done (fine)", ("○", "☞")),
    ):
        said = [
            f"{check.mark} {check.step}" + (f": {check.words}" if check.words else "")
            for check in checks
            if check.mark in marks
        ]
        if said:
            yield Passage(title=f"{title} ({len(said)})", lines=(*said[:_LISTED],))
