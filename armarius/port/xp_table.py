"""The Abilities a creation step's experience is spent on, as a table to type
in: what each earlier step gave, what this one gives, and the score that
makes. Nothing typed is saved until its one Command is.

Pattern: Presentation Model. A front-end keeps only what was typed, and asks
for the rows afresh after each change.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Final

from ..catalog import Ability, CreationStage
from ..commands import AbilitySpend, Command
from ..records import AbilityXp
from ..rules import (
    RuleContext,
    ability_access,
    ability_held,
    ability_row,
    ability_score,
    bought_label,
    count,
    creation_ability_cap,
    creation_stages,
    experience_left,
    how_many,
    is_open_to,
    label_of,
    set_xp,
    spends_of,
    yearly_xp,
    years_given,
)
from .creation import (
    Meter,
    Picked,
    Subject,
    goes_into_one,
    meter,
    row_spend,
    which_ability,
)
from .forms import FormRequest
from .views import Fact, Summary, ability_entry

#: A step's name over a narrow column.
_SHORT: Final[Mapping[str, str]] = {
    "stage_childhood": "Child.",
    "stage_later_life": "Later",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Phrase:
    """A line of plain words, and those of it to stress, which end it."""

    words: str
    stressed: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class Budget:
    """How a step's experience stands."""

    meters: tuple[Meter, ...]
    facts: tuple[Fact, ...] = ()
    phrases: tuple[Phrase, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class XpStep:
    """A step whose points buy Abilities or more, by its creation stage."""

    stage: CreationStage
    #: The stage, open to the character, that all goes into one Ability this
    #: one can't be spent on, and is seen to on the same step.
    beside: CreationStage | None = None

    @property
    def stages(self) -> tuple[CreationStage, ...]:
        return (self.beside, self.stage) if self.beside else (self.stage,)

    @property
    def is_typed(self) -> bool:
        """Whether its points are typed in a table: those of years that go one
        by one, and those that buy Arts or spells too, aren't."""
        return self.stage.buys == ("abilities",) and not self.stage.follows


def xp_steps(context: RuleContext) -> tuple[XpStep, ...]:
    """The steps that give the character experience, in the book's order,
    with one no longer open to them while anything is spent from it."""
    spent = {line.budget for line in context.character.creation_ledger}
    stages = {
        stage.id: stage
        for stage in creation_stages(context)
        if stage.id in spent or is_open_to(context, stage)
    }
    beside = {
        stage.id: before
        for stage in stages.values()
        if (before := stages.get(stage.apart_from or ""))
        and goes_into_one(context.catalog, before)
    }
    folded_in = {before.id for before in beside.values()}
    return tuple(
        XpStep(stage=stage, beside=beside.get(stage.id))
        for stage in stages.values()
        if stage.id not in folded_in
    )


def budget_of(context: RuleContext, step: XpStep) -> Budget:
    stage, own = step.stage, _meter(context, step.stage)
    if step.beside is None:
        return Budget(meters=(own,), phrases=(*_years(context, stage, own),))
    one, beside = step.beside, _meter(context, step.beside)
    into = " and ".join(
        f"{line.detail or bought_label(context, line)} ({line.amount} xp)"
        for line in spends_of(context.character)
        if line.budget == one.id
    )
    # "Early Childhood" beside its native language is "Other childhood xp".
    label = f"Other {stage.label().split()[-1].lower()} xp"
    return Budget(
        meters=(beside, replace(own, label=label)),
        facts=(
            Fact(label=one.label(), value=into or "(not set)"),
            Fact(label=label, value=f"{own.spent} of {own.total}"),
        ),
        phrases=(*_years(context, stage, own),),
    )


def _meter(context: RuleContext, stage: CreationStage) -> Meter:
    unit = "xp" if stage.unit == "experience point" else f"{stage.unit}s"
    return meter(stage.label(), experience_left(context, stage), unit)


def _years(context: RuleContext, stage: CreationStage, own: Meter) -> list[Phrase]:
    """The years a stage gives points for, and how high they may take an
    Ability."""
    if not stage.yearly_xp:
        return []
    said: list[Phrase] = []
    years, _ = years_given(context, stage)
    if years and not stage.follows:
        ends = context.catalog.get(stage.until or "")
        ended = isinstance(ends, CreationStage) and is_open_to(context, ends)
        until = ends.label().lower() if ends and ended else "now"
        said.append(
            Phrase(
                words=f"{stage.label()}: age {years.start - 1} to {years.stop - 1} "
                f"({until}), {count(how_many(years), 'year')} at "
                f"{yearly_xp(context, stage).total} xp = {own.total} xp, ",
                stressed=f"{own.spent} spent, {own.left_words}",
            )
        )
    if cap := creation_ability_cap(context):
        said.append(Phrase(words=f"Ability cap at this age: {cap.total}"))
    return said


@dataclass(frozen=True, slots=True, kw_only=True)
class XpColumn:
    """A step that gave experience, over what it gave."""

    title: str
    short: str


@dataclass(frozen=True, slots=True, kw_only=True)
class XpRow:
    #: What tells it from the rest, the same however it is typed in.
    key: str
    name: str
    #: What each earlier step gave it, in the columns' order.
    earlier: tuple[int, ...]
    #: What this step gives it, as typed or else as saved.
    xp: int
    total: int
    #: Its score as saved, and as it would be.
    was: int
    score: int
    specialty: str
    #: Whether the step's points can be put in it or taken back.
    is_open: bool
    #: Whether the catalog has it, so that anything of it can be changed.
    is_known: bool
    details: Summary


@dataclass(frozen=True, slots=True, kw_only=True)
class Typed:
    """What was typed in the table and not saved, by its rows' keys."""

    xp: Mapping[str, int] = field(default_factory=dict[str, int])
    specialties: Mapping[str, str] = field(default_factory=dict[str, str])
    added: tuple[Picked, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class XpRows:
    """The table with what was typed in it, as saving it would leave it."""

    rows: tuple[XpRow, ...]
    budget: Budget


@dataclass(frozen=True, slots=True, kw_only=True)
class XpTable:
    """One step's table, for the character as they were read."""

    found: Subject
    step: XpStep
    #: The steps before it that gave any Ability experience, and the one
    #: beside it.
    earlier: tuple[tuple[XpColumn, tuple[CreationStage, ...]], ...]

    @property
    def columns(self) -> tuple[XpColumn, ...]:
        """Each earlier step, then this one."""
        return (*(column for column, _ in self.earlier), _column(self.step.stage))

    def rows(self, typed: Typed) -> XpRows:
        context, stage = self.found.context, self.step.stage
        held, paid = self._held(typed.added), self.found.pays(stage)
        then = context.character
        for key, ability in held.items():
            row = ability_row(context.character, ability.id, ability.detail)
            xp = max(0, typed.xp.get(key, paid.get(row, 0)))
            if xp != paid.get(row, 0):
                bare = replace(ability, specialty="")
                then = set_xp(then, stage.id, bare, xp)
        after = replace(context, character=then)
        before = [
            [self.found.pays(each) for each in stages] for _, stages in self.earlier
        ]
        rows: list[XpRow] = []
        for key, ability in held.items():
            row = ability_row(context.character, ability.id, ability.detail)
            now = ability_held(then, ability.id, ability.detail)
            was = paid.get(row, 0)
            rows.append(
                XpRow(
                    key=key,
                    name=label_of(context, "abilities", ability.id, ability.detail),
                    earlier=tuple(
                        sum(each.get(row, 0) for each in stages) for stages in before
                    ),
                    xp=max(0, typed.xp.get(key, was)),
                    total=now.xp,
                    was=ability_score(ability),
                    score=ability_score(now),
                    specialty=typed.specialties.get(key, ability.specialty),
                    is_open=was > 0 or self._buys(ability),
                    is_known=_is_known(context, ability),
                    details=_details(context, ability),
                )
            )
        rows.sort(key=lambda each: each.name)
        return XpRows(rows=tuple(rows), budget=budget_of(after, self.step))

    def add(self, typed: Typed) -> FormRequest[Picked]:
        """Ask for an Ability to add as a row."""
        shown = frozenset((a.id, a.detail) for a in self._held(typed.added).values())
        return which_ability(self.found, self.step.stage, shown)

    def command(self, typed: Typed) -> Command | None:
        """What saves the rows that were changed, all of them or none; None
        for no change."""
        character, paid = self.found.character, self.found.pays(self.step.stage)
        spends: list[AbilitySpend] = []
        for key, ability in self._held(typed.added).items():
            was = paid.get(ability_row(character, ability.id, ability.detail), 0)
            xp = max(0, typed.xp.get(key, was))
            specialty = typed.specialties.get(key, ability.specialty).strip()
            changed = specialty != ability.specialty
            if xp != was or changed:
                said = specialty if changed else None
                spends.append(row_spend(ability, was, xp, said))
        return self.found.spend(self.step.stage, tuple(spends)) if spends else None

    def _held(self, added: tuple[Picked, ...]) -> dict[str, AbilityXp]:
        """The Abilities the table lists, by key: those the steps up to this
        one gave experience, those no step did, and those added."""
        character = self.found.character
        upto = {stage.id for _, stages in self.earlier for stage in stages}
        upto.add(self.step.stage.id)
        lines = [s for s in spends_of(character) if s.buys == "abilities"]
        touched = {ability_row(character, s.target, s.detail) for s in lines}
        found = [
            ability_held(character, s.target, s.detail)
            for s in lines
            if s.budget in upto
        ]
        found += [a for a in character.abilities if (a.id, a.detail) not in touched]
        found += [ability_held(character, *each) for each in added]
        # Two that aren't held yet and differ only in case are the same one.
        rows = {ability_row(character, a.id, a.detail): a for a in reversed(found)}
        return {f"{id} {detail}".rstrip(): a for (id, detail), a in rows.items()}

    def _buys(self, ability: AbilityXp) -> bool:
        context, beside = self.found.context, self.step.beside
        entry = context.catalog.get(ability.id)
        if not isinstance(entry, Ability):
            return False
        row = ability_row(context.character, ability.id, ability.detail)
        if beside and row in self.found.pays(beside):
            return False
        access = ability_access(context, entry, self.step.stage, ability.detail)
        return access.allowed


def xp_table(found: Subject, step: XpStep) -> XpTable:
    """The table of a step that `is_typed`."""
    earlier: list[tuple[XpColumn, tuple[CreationStage, ...]]] = []
    for each in xp_steps(found.context):
        if each == step:
            break
        earlier.append((_column(each.stage), each.stages))
    if step.beside:
        earlier.append((_column(step.beside), (step.beside,)))
    gave = [
        (column, stages)
        for column, stages in earlier
        if any(found.pays(stage) for stage in stages)
    ]
    return XpTable(found=found, step=step, earlier=tuple(gave))


def _column(stage: CreationStage) -> XpColumn:
    return XpColumn(title=stage.label(), short=_SHORT.get(stage.id, stage.label()))


def _is_known(context: RuleContext, held: AbilityXp) -> bool:
    return isinstance(context.catalog.get(held.id), Ability)


def _details(context: RuleContext, held: AbilityXp) -> Summary:
    """The Ability as their sheet has it, with its limit while they are being
    made and which steps paid for it."""
    ability = context.catalog.get(held.id)
    if not isinstance(ability, Ability):
        return Summary(title=label_of(context, "abilities", held.id, held.detail))
    entry = ability_entry(context, ability, held)
    assert entry.details
    facts = list(entry.details.facts)
    if cap := creation_ability_cap(context):
        over = " (over it)" if ability_score(held) > cap.total else ""
        facts.append(Fact(label="Creation cap", value=f"{cap.total}{over}"))
    if spent := _spent_on(context, held):
        facts.append(Fact(label="Spent on it", value=spent))
    return replace(entry.details, facts=tuple(facts))


def _spent_on(context: RuleContext, held: AbilityXp) -> str:
    character = context.character
    row, said = ability_row(character, held.id, held.detail), list[str]()
    for line in spends_of(character):
        if ability_row(character, line.target, line.detail) == row:
            stage = context.catalog.get(line.budget)
            said.append(f"{stage.label() if stage else 'Another step'} {line.amount}")
    return ", ".join(said)
