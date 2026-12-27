"""The Abilities a creation step's experience is spent on, as a table to type
in: what each earlier step gave, what this one gives, and the score that
makes. Nothing typed is saved until its one Command is.

Pattern: Presentation Model. A front-end keeps only what was typed, and asks
for the rows afresh after each change.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass, field, replace

from ..catalog import Ability, Catalog, CreationStage
from ..commands import (
    AbilitySpend,
    Command,
    Refused,
    RenameAbility,
    SetAllCreationXp,
    SetCreationXp,
)
from ..records import AbilityXp, check_catalog_id, check_int
from ..rules import (
    RuleContext,
    ability_access,
    ability_held,
    ability_key,
    ability_row,
    ability_score,
    bought_label,
    count,
    counted_xp,
    creation_ability_cap,
    creation_stages,
    ending,
    halvings,
    interrupting,
    is_theirs,
    label_of,
    set_xp,
    spends_of,
    yearly_xp,
    years_given,
)
from ..seats import Viewer
from ..store import SagaReads
from .ability_edits import ability_acts, spent_on
from .creation import (
    Meter,
    Picked,
    Subject,
    goes_into_one,
    row_spend,
    stage_meter,
    subject,
    which_ability,
)
from .form_retry import OUT_OF_DATE
from .forms import Act, FormRequest
from .sheet import Fact, SeenContext, Summary
from .views import ability_entry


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


def xp_steps(context: SeenContext) -> tuple[XpStep, ...]:
    """The steps that give the character experience, in the book's order,
    with one no longer open to them, or whose experience something they hold
    replaces, while anything is spent from it."""
    rules = context.rules
    spent = {line.budget for line in context.character.creation_ledger}
    stages = {
        stage.id: stage
        for stage in creation_stages(rules)
        if stage.id in spent or is_theirs(rules, stage)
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
    stage, own = step.stage, stage_meter(context, step.stage)
    if step.beside is None:
        return Budget(meters=(own,), phrases=(*_years(context, stage, own),))
    one, beside = step.beside, stage_meter(context, step.beside)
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


def _years(context: RuleContext, stage: CreationStage, own: Meter) -> list[Phrase]:
    """The years a stage gives points for, and how high they may take an
    Ability."""
    if not stage.yearly_xp:
        return []
    said: list[Phrase] = []
    years, _ = years_given(context, stage)
    if years and not stage.follows:
        ends = ending(context, stage)
        if ends is None and years.last == context.character.apprenticed_at:
            ends = interrupting(context, stage)
        until = ends.label().lower() if ends else "now"
        ages = " and ".join(f"{run.start - 1} to {run.stop - 1}" for run in years.runs)
        each = yearly_xp(context, stage)
        halved = ", halved" if halvings(context, stage, each.lines) else ""
        said.append(
            Phrase(
                words=f"{stage.label()}: age {ages} "
                f"({until}), {count(years.count, 'year')} at "
                f"{each.total} xp{halved} = {own.total} xp, ",
                stressed=f"{own.spent} spent, {own.left_words}",
            )
        )
    if cap := creation_ability_cap(context):
        table = context.catalog.table_for("creation_ability_cap")
        by_age = table and all(line.source_id == table.id for line in cap.lines)
        what = "Ability cap at this age" if by_age else "Ability cap"
        said.append(Phrase(words=f"{what}: {cap.total}"))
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
    #: Editing it, and deleting what this step put in it.
    acts: tuple[Act, ...] = ()
    #: What this step has saved in it, and its saved Specialty, so a front-end
    #: can record edits against the saved baseline without live domain state.
    saved_xp: int = 0
    saved_specialty: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class Edit[T]:
    """Something typed over what was saved."""

    over: T
    now: T


@dataclass(frozen=True, slots=True, kw_only=True)
class Typed:
    """What was typed in the table and not saved, by its rows' keys. The table
    drops an edit of what has since been saved otherwise, so that nobody saves
    over what they never saw."""

    xp: Mapping[str, Edit[int]] = field(default_factory=dict[str, Edit[int]])
    specialties: Mapping[str, Edit[str]] = field(default_factory=dict[str, Edit[str]])
    added: tuple[Picked, ...] = ()

    def __post_init__(self) -> None:
        for edit in self.xp.values():
            check_int(edit.over, "saved xp", minimum=0)
            check_int(edit.now, "typed xp", minimum=0)
        for ability_id, detail in self.added:
            check_catalog_id(ability_id, "Ability id")
            if detail != detail.strip():
                raise ValueError("Ability detail must be trimmed.")

    def xp_of(self, key: str, saved: int) -> int:
        return edit.now if (edit := self.xp.get(key)) else saved

    def specialty_of(self, key: str, saved: str) -> str:
        return edit.now if (edit := self.specialties.get(key)) else saved

    def with_xp(self, key: str, over: int, xp: int) -> Typed:
        """`self`, with `xp` typed over the saved `over` amount for `key`."""
        return replace(self, xp={**self.xp, key: Edit(over=over, now=max(0, xp))})

    def with_specialty(self, key: str, over: str, words: str) -> Typed:
        """`self`, with `words` typed over the saved `over` Specialty for `key`."""
        return replace(
            self, specialties={**self.specialties, key: Edit(over=over, now=words)}
        )

    def renamed(self, was: Picked, now: Picked, others: Collection[Picked]) -> Typed:
        """What was typed in the row of an Ability, in the row of its new
        name, in place of any typed for one added by that name. `others` are
        the names of the rest of their Abilities."""
        old, new = ability_key(*was), ability_key(*now)
        added = [now if ability_key(*each) == old else each for each in self.added]
        mine, theirs = _key(was), {_key(now), _key(new.canonical)}
        # Added here before another step saved it, it is keyed as it compares,
        # unless that is the name of another.
        was_added = old in {ability_key(*each) for each in self.added}
        is_free = old.canonical not in others
        compared = _key(old.canonical) if was_added and is_free else mine

        def moved[T](edits: Mapping[str, Edit[T]]) -> dict[str, Edit[T]]:
            source = mine if mine in edits else compared
            left = {k: e for k, e in edits.items() if k not in theirs | {source}}
            return left | ({_key(now): edits[source]} if source in edits else {})

        return Typed(
            xp=moved(self.xp),
            specialties=moved(self.specialties),
            added=tuple(dict.fromkeys(added)),
        )


def renamed_rows(
    command: RenameAbility,
    typed: Mapping[str, Typed],
    saga: SagaReads,
    viewer: Viewer,
    catalog: Catalog,
) -> dict[str, Typed]:
    """What was typed on each step, once `command` has given an Ability
    another name."""
    found = subject(saga, viewer, command.character_id, catalog)
    if found is None:
        return {}
    was, now = (command.target, command.detail), (command.target, command.to)
    others = {(a.id, a.detail) for a in found.character.abilities} - {now}
    return {step: each.renamed(was, now, others) for step, each in typed.items()}


@dataclass(frozen=True, slots=True, kw_only=True)
class XpRows:
    """The table with what was typed in it, as saving it would leave it."""

    rows: tuple[XpRow, ...]
    budget: Budget
    #: The character's saved version and step columns this evaluation read.
    version: int = 0
    columns: tuple[XpColumn, ...] = ()
    #: What remains of `typed` once stale edits and gone rows are dropped.
    typed: Typed = field(default_factory=Typed)


@dataclass(frozen=True, slots=True, kw_only=True)
class XpTableSave:
    """Outcome of preparing a table save against a viewed character `version`.
    `command` is set when rows changed on a matching version; `refused` says
    why nothing can be saved (stale version, In Play, or closed step); both
    None means nothing changed."""

    command: Command | None = None
    refused: Refused | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class XpTableView:
    """One step's Abilities table as pure serializable view data: its columns,
    initial saved rows and budget, with no live `Subject` or `Catalog`."""

    character_id: str
    stage_id: str
    #: The character's saved version when the table was read.
    version: int
    columns: tuple[XpColumn, ...]
    rows: tuple[XpRow, ...]
    budget: Budget


@dataclass(frozen=True, slots=True, kw_only=True)
class Changed:
    """A row that differs from what is saved."""

    #: The Ability, the same on every step.
    row: tuple[str, str]
    ability: AbilityXp
    #: What the step pays for in it, as saved and as typed.
    was: int
    xp: int
    #: The Specialty typed; None if it is as saved.
    specialty: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class _XpTable:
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

    def current(self, typed: Typed) -> Typed:
        """`typed` without the edits of what has since been saved otherwise,
        or of a row that is gone, for good. An Ability added goes by the name
        it was saved with, once it is."""
        held, paid = self._held(typed.added), self.found.pays(self.step.stage)
        # Until it is held, its key is how it compares. Any other name was one
        # they held, and mustn't become another that differs only in case.
        added = {
            _key(ability_key(*each).canonical): _key(self._named(*each))
            for each in typed.added
        }

        def named(key: str) -> str:
            return key if key in held else added.get(key, key)

        xp = {named(key): edit for key, edit in typed.xp.items()}
        said = {named(key): edit for key, edit in typed.specialties.items()}
        return replace(
            typed,
            xp={
                key: edit
                for key, edit in xp.items()
                if key in held and edit.over == paid.get(self._row(held[key]), 0)
            },
            specialties={
                key: edit
                for key, edit in said.items()
                if key in held and edit.over == held[key].specialty
            },
        )

    def type_xp(self, typed: Typed, key: str, xp: int) -> Typed:
        """`typed`, with that much of the step's experience typed in a row."""
        typed = self.current(typed)
        ability = self._held(typed.added)[key]
        paid = self.found.pays(self.step.stage).get(self._row(ability), 0)
        edit = Edit(over=paid, now=max(0, xp))
        return replace(typed, xp={**typed.xp, key: edit})

    def type_specialty(self, typed: Typed, key: str, words: str) -> Typed:
        """`typed`, with those words typed as a row's Specialty."""
        typed = self.current(typed)
        ability = self._held(typed.added)[key]
        edit = Edit(over=ability.specialty, now=words)
        return replace(typed, specialties={**typed.specialties, key: edit})

    def rows(self, typed: Typed) -> XpRows:
        typed = self.current(typed)
        context, stage = self.found.context, self.step.stage
        held, paid = self._held(typed.added), self.found.pays(stage)
        then = context.character
        for key, ability in held.items():
            was = paid.get(self._row(ability), 0)
            if (xp := typed.xp_of(key, was)) != was:
                bare = replace(ability, specialty="")
                then = set_xp(then, stage.id, bare, xp)
        after = replace(context, character=then)
        before = [
            [self.found.pays(each) for each in stages] for _, stages in self.earlier
        ]
        rows: list[XpRow] = []
        for key, ability in held.items():
            row = self._row(ability)
            # Not one differing in case, if none of this one is left.
            same = (a for a in then.abilities if _name(a) == _name(ability))
            none = replace(ability, xp=0, granted_xp=0, grants=())
            now, was = next(same, none), paid.get(row, 0)
            known = isinstance(context.catalog.known(ability.id), Ability)
            rows.append(
                XpRow(
                    key=key,
                    name=label_of(context, "abilities", ability.id, ability.detail),
                    earlier=tuple(
                        sum(each.get(row, 0) for each in stages) for stages in before
                    ),
                    xp=typed.xp_of(key, was),
                    total=counted_xp(after, now),
                    was=ability_score(context, ability),
                    score=ability_score(after, now),
                    specialty=typed.specialty_of(key, ability.specialty),
                    is_open=known and (was > 0 or self._buys(ability)),
                    is_known=known,
                    details=_details(self.found.viewed, ability),
                    acts=ability_acts(self.found, stage, ability, was),
                    saved_xp=was,
                    saved_specialty=ability.specialty,
                )
            )
        rows.sort(key=lambda each: each.name)
        return XpRows(
            rows=tuple(rows),
            budget=budget_of(after, self.step),
            version=self.found.read.versions[self.found.character.id],
            columns=self.columns,
            typed=typed,
        )

    def add(self, typed: Typed) -> FormRequest[Picked]:
        """Ask for an Ability to add as a row."""
        shown = frozenset(map(self._row, self._held(typed.added).values()))
        return which_ability(self.found, self.step.stage, shown)

    def command(self, typed: Typed) -> SetCreationXp | None:
        """What saves the rows that were changed, all of them or none; None
        for no change."""
        spends = tuple(
            row_spend(each.ability, each.was, each.xp, each.specialty)
            for each in self.changed(typed)
        )
        return self.found.spend(self.step.stage, spends) if spends else None

    def changed(self, typed: Typed) -> tuple[Changed, ...]:
        """The rows that saving `typed` would change."""
        typed, paid = self.current(typed), self.found.pays(self.step.stage)
        changed: list[Changed] = []
        for key, ability in self._held(typed.added).items():
            row = self._row(ability)
            was = paid.get(row, 0)
            xp = typed.xp_of(key, was)
            specialty = typed.specialty_of(key, ability.specialty).strip()
            said = specialty if specialty != ability.specialty else None
            if xp != was or said is not None:
                each = Changed(row=row, ability=ability, was=was, xp=xp, specialty=said)
                changed.append(each)
        return tuple(changed)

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
        return {_key(self._row(a)): a for a in reversed(found)}

    def _row(self, ability: AbilityXp) -> tuple[str, str]:
        return self._named(ability.id, ability.detail)

    def _named(self, id: str, detail: str) -> tuple[str, str]:
        return ability_row(self.found.character, id, detail)

    def _buys(self, ability: AbilityXp) -> bool:
        context, beside = self.found.context, self.step.beside
        entry = context.catalog.get(ability.id)
        if not isinstance(entry, Ability):
            return False
        if beside and self._row(ability) in self.found.pays(beside):
            return False
        access = ability_access(context, entry, self.step.stage, ability.detail)
        return access.allowed


def _xp_table(found: Subject, step: XpStep) -> _XpTable:
    """The table of a step that `is_typed`."""
    earlier: list[tuple[XpColumn, tuple[CreationStage, ...]]] = []
    for each in xp_steps(found.viewed):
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
    return _XpTable(found=found, step=step, earlier=tuple(gave))


def xp_table_view(found: Subject, step: XpStep) -> XpTableView:
    """Pure serializable view of one typed creation step's Abilities table."""
    table = _xp_table(found, step)
    initial = table.rows(Typed())
    return XpTableView(
        character_id=found.character.id,
        stage_id=step.stage.id,
        version=found.read.versions[found.character.id],
        columns=table.columns,
        rows=initial.rows,
        budget=initial.budget,
    )


def _table_for(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    stage_id: str,
    catalog: Catalog,
) -> _XpTable | None:
    found = subject(saga, viewer, character_id, catalog)
    if found is None:
        return None
    step = next(
        (
            each
            for each in xp_steps(found.viewed)
            if each.is_typed and each.stage.id == stage_id
        ),
        None,
    )
    return _xp_table(found, step) if step is not None else None


def xp_table_rows(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    stage_id: str,
    catalog: Catalog,
    typed: Typed | None = None,
) -> XpRows | None:
    """Evaluate `typed` against the character's current saved state; None if
    `viewer` may not edit that step."""
    table = _table_for(saga, viewer, character_id, stage_id, catalog)
    return (
        table.rows(Typed() if typed is None else typed) if table is not None else None
    )


def xp_table_add(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    stage_id: str,
    catalog: Catalog,
    typed: Typed | None = None,
) -> FormRequest[Picked] | None:
    """Ask for an Ability to add to the step's table; None if `viewer` may not
    edit that step."""
    table = _table_for(saga, viewer, character_id, stage_id, catalog)
    return table.add(Typed() if typed is None else typed) if table is not None else None


def _has_edits(typed: Typed) -> bool:
    return any(edit.now != edit.over for edit in typed.xp.values()) or any(
        edit.now.strip() != edit.over for edit in typed.specialties.values()
    )


def xp_table_command(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    stage_id: str,
    catalog: Catalog,
    typed: Typed,
    *,
    version: int,
) -> XpTableSave:
    """Prepare the Command saving `typed` against `version`. Returns a stale
    refusal when the character changed, moved out of creation, or closed the
    step while `typed` held edits; returns empty `XpTableSave()` for no edits."""
    table = _table_for(saga, viewer, character_id, stage_id, catalog)
    if table is None:
        if _has_edits(typed):
            return XpTableSave(refused=Refused("stale", OUT_OF_DATE))
        return XpTableSave()
    current_version = table.found.read.versions[character_id]
    if version != current_version:
        if _has_edits(typed):
            return XpTableSave(refused=Refused("stale", OUT_OF_DATE))
        return XpTableSave()
    return XpTableSave(command=table.command(typed))


#: Steps with rows changed and not saved, in their order.
Unsaved = tuple[tuple[CreationStage, tuple[Changed, ...]], ...]


def unsaved(found: Subject, typed: Mapping[str, Typed]) -> Unsaved:
    """The steps with rows that differ from what is saved, by what was `typed`
    under each one's id."""
    changed = [
        (step.stage, _xp_table(found, step).changed(typed[step.stage.id]))
        for step in xp_steps(found.viewed)
        if step.is_typed and step.stage.id in typed
    ]
    return tuple((stage, rows) for stage, rows in changed if rows)


def save_all(found: Subject, steps: Unsaved) -> Command:
    """What saves the rows changed on several steps, all of them or none, as
    saving each step in turn would. A Specialty typed on a step before the one
    that gives its Ability experience waits for it."""
    last = {each.row: each for _, rows in steps for each in rows}
    now: dict[tuple[str, str], AbilityXp] = {}
    budgets: dict[str, tuple[AbilitySpend, ...]] = {}
    for stage, rows in steps:
        spends: list[AbilitySpend] = []
        for each in rows:
            held = now.get(each.row, each.ability)
            if each.specialty is not None:
                held = replace(held, specialty=each.specialty)
            # Only the last step to change it can say there is no xp under it.
            said = each.specialty if each is last[each.row] else None
            spends.append(row_spend(held, each.was, each.xp, said))
            xp = max(held.xp + each.xp - each.was, held.granted_xp)
            now[each.row] = replace(held, xp=xp)
        budgets[stage.id] = tuple(spends)
    return SetAllCreationXp(
        actor=found.actor,
        read=found.read,
        character_id=found.character.id,
        budgets=budgets,
    )


def _column(stage: CreationStage) -> XpColumn:
    return XpColumn(title=stage.label(), short=stage.short or stage.label())


def _name(ability: AbilityXp) -> tuple[str, str]:
    return ability.id, ability.detail


def _key(row: tuple[str, str]) -> str:
    return " ".join(row).rstrip()


def _details(context: SeenContext, held: AbilityXp) -> Summary:
    """The Ability as their sheet has it, with its limit while they are being
    made and which steps paid for it."""
    rules = context.rules
    ability = context.catalog.get(held.id)
    if not isinstance(ability, Ability):
        return Summary(title=label_of(rules, "abilities", held.id, held.detail))
    entry = ability_entry(context, ability, held)
    assert entry.details is not None
    facts = list(entry.details.facts)
    if cap := creation_ability_cap(rules, held.id, held.detail):
        over = " (over it)" if ability_score(rules, held) > cap.total else ""
        facts.append(Fact(label="Creation cap", value=f"{cap.total}{over}"))
    spent = [f"{label} {amount}" for _, label, amount in spent_on(rules, held)]
    if spent:
        facts.append(Fact(label="Spent on it", value=", ".join(spent)))
    return replace(entry.details, facts=tuple(facts))
