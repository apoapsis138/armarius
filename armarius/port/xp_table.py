"""The Arts and Abilities a creation step's experience is spent on, as tables to
type in: what each earlier step gave, what this one gives, and the score that
makes. Each box saves its one row when left, reading the character's version
afresh while checking its baseline value.

Pattern: Presentation Model. A front-end keeps only live in-step edits and
held 0-xp rows, and asks for the rows afresh after each change.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from fractions import Fraction

from ..catalog import Ability, Catalog, Citation, CreationStage
from ..commands import Command, Refused, XpSpend
from ..records import ARTS, AbilityXp, Art, Character, check_catalog_id, check_int
from ..rules import (
    Breakdown,
    RuleContext,
    SharedApprenticeship,
    ability_access,
    ability_held,
    ability_key,
    ability_row,
    ability_score,
    affinity_raises,
    affinity_with,
    art_score,
    as_art,
    as_they_were,
    count,
    counted_art_xp,
    counted_xp,
    creation_ability_cap,
    creation_stages,
    ending,
    halvings,
    interrupting,
    is_open_to,
    is_theirs,
    label_of,
    prorated_rate,
    set_art_xp,
    set_xp,
    shared_apprenticeship,
    spends_from,
    spends_of,
    takes_no_year,
    yearly_xp,
    years_given,
)
from ..seats import Viewer
from ..store import SagaReads
from .ability_edits import ability_acts, spent_on
from .creation import (
    Edit,
    Meter,
    Picked,
    Subject,
    called,
    goes_into_one,
    row_spend,
    stage_meter,
    subject,
    which_ability,
)
from .form_retry import OUT_OF_DATE
from .forms import Act, FormRequest
from .sheet import Fact, SeenContext, Summary
from .stage_years import without_stage_spends, year_meter, years_mode
from .views import ability_entry, arts


@dataclass(frozen=True, slots=True, kw_only=True)
class Budget:
    """How a step's experience stands."""

    meters: tuple[Meter, ...]
    facts: tuple[Fact, ...] = ()
    #: Lines of words, such as the years counted.
    phrases: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class XpStep:
    """A step whose points buy Abilities or more, by its creation stage."""

    stage: CreationStage
    #: The stage, open to the character, that all goes into one Ability this
    #: one can't be spent on, and is seen to on the same step.
    beside: CreationStage | None = None
    #: Stages earned during this one's years, shown beside it on the same step.
    during: tuple[CreationStage, ...] = ()

    @property
    def stages(self) -> tuple[CreationStage, ...]:
        return (
            *((self.beside,) if self.beside else ()),
            self.stage,
            *self.during,
        )

    @property
    def is_typed(self) -> bool:
        """Whether its points are typed in a table: stages that buy only spells
        aren't."""
        return self.stage.buys != ("spells",)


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
    during: dict[str, list[CreationStage]] = {}
    for stage in stages.values():
        if (
            stage.during
            and stage.during in stages
            and not (stage.buys == ("abilities",) and not stage.follows)
        ):
            during.setdefault(stage.during, []).append(stage)
    folded_in = {before.id for before in beside.values()} | {
        child.id for children in during.values() for child in children
    }
    return tuple(
        XpStep(
            stage=stage,
            beside=beside.get(stage.id),
            during=tuple(during.get(stage.id, ())),
        )
        for stage in stages.values()
        if stage.id not in folded_in
    )


def _during_meter(context: RuleContext, child: CreationStage) -> Meter:
    meter = stage_meter(context, child)
    return replace(meter, label="Spells") if child.buys == ("spells",) else meter


def _own_meter(context: RuleContext, step: XpStep) -> Meter:
    """Its own points, called by what they buy where that is more than
    Abilities."""
    meter, buys = stage_meter(context, step.stage), step.stage.buys
    if not step.is_typed or step.stage.follows or "arts" not in buys:
        return meter
    return replace(meter, label="Arts and Abilities" if len(buys) > 1 else "Arts")


def _format_rate(rate: Fraction) -> str:
    if rate.denominator == 1:
        return str(rate.numerator)
    whole, rem = divmod(rate.numerator, rate.denominator)
    return f"{whole} {rem}/{rate.denominator}" if whole else f"{rem}/{rate.denominator}"


def _shared_facts(
    context: RuleContext,
    stage: CreationStage,
    during: tuple[CreationStage, ...],
    shared: SharedApprenticeship,
) -> tuple[Fact, ...]:
    facts: list[Fact] = []
    if shared.share == "abandoned":
        begun = context.character.apprenticed_at
        abandoned = context.character.abandoned_at
        facts.append(
            Fact(
                label="Age of Apprenticeship",
                value="(not set)" if begun is None else str(begun),
            )
        )
        facts.append(
            Fact(
                label="Age Abandoned At",
                value="(not set)" if abandoned is None else str(abandoned),
            )
        )
    if shared.served is None or shared.begun is None or shared.ended is None:
        served_words = "(not set)"
    else:
        rates = [f"{_format_rate(prorated_rate(context, stage, shared))} xp"]
        for child in during:
            rate = _format_rate(prorated_rate(context, child, shared))
            unit = "spell levels" if child.buys == ("spells",) else "xp"
            rates.append(f"{rate} {unit}")
        served_words = (
            f"{count(shared.served, 'year')}, ages {shared.begun} to "
            f"{shared.ended}: {' and '.join(rates)} a year"
        )
    facts.append(Fact(label="Years served", value=served_words))
    return tuple(facts)


def budget_of(context: RuleContext, step: XpStep) -> Budget:
    stage, own = step.stage, _own_meter(context, step)
    extra_meters = tuple(_during_meter(context, child) for child in step.during)
    shared = shared_apprenticeship(context, stage)
    shared_facts = _shared_facts(context, stage, step.during, shared) if shared else ()
    if step.beside is None:
        return Budget(
            meters=(own, *extra_meters),
            facts=shared_facts,
            phrases=(*_years(context, stage, own),),
        )
    beside = stage_meter(context, step.beside)
    # "Early Childhood" beside its native language is "Other childhood xp".
    label = f"Other {stage.label().split()[-1].lower()} xp"
    return Budget(
        meters=(beside, replace(own, label=label), *extra_meters),
        facts=shared_facts,
        phrases=(*_years(context, stage, own),),
    )


def _years(context: RuleContext, stage: CreationStage, own: Meter) -> list[str]:
    """The years a stage gives points for, and how high they may take an
    Ability."""
    if not stage.yearly_xp:
        return []
    said: list[str] = []
    years, _ = years_given(context, stage)
    if years and not stage.follows:
        ends = ending(context, stage)
        if ends is not None and years.last != context.character.apprenticed_at:
            ends = None
        if ends is None and years.last == context.character.apprenticed_at:
            ends = interrupting(context, stage)
        until = ends.label().lower() if ends else "now"
        ages = " and ".join(f"{run.start - 1} to {run.stop - 1}" for run in years.runs)
        each = yearly_xp(context, stage)
        halved = ", halved" if halvings(context, stage, each.lines) else ""
        said.append(
            f"{stage.label()}: age {ages} ({until}), {count(years.count, 'year')} "
            f"at {each.total} xp{halved} = {own.total} xp"
        )
    if cap := creation_ability_cap(context):
        table = context.catalog.table_for("creation_ability_cap")
        by_age = table and all(line.source_id == table.id for line in cap.lines)
        what = "Ability cap at this age" if by_age else "Ability cap"
        more = affinity_raises(context) if by_age else 0
        said.append(
            f"{what}: {cap.total}"
            + (f" ({more} more with an Affinity)" if more else "")
        )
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
    #: What can be done to this Ability on its own, as the Inspector shows it.
    acts: tuple[Act, ...] = ()
    #: What this step paid for it when read, matched against `Edit.over`.
    saved_xp: int = 0
    #: Its Specialty when read, matched against `Edit.over`.
    saved_specialty: str = ""
    #: An Art's total as the rules work it out, and where the Art is printed.
    breakdown: Breakdown | None = None
    citation: Citation | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Typed:
    """What was typed in the table and not saved, by its rows' keys: an Art's
    name, or the id of an Ability and what fills its blank. The table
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
        return replace(self, xp={**self.xp, key: Edit(over=over, now=max(0, xp))})

    def with_specialty(self, key: str, over: str, words: str) -> Typed:
        return replace(
            self, specialties={**self.specialties, key: Edit(over=over, now=words)}
        )

    def without_xp(self, key: str) -> Typed:
        return replace(self, xp={k: v for k, v in self.xp.items() if k != key})

    def without_specialty(self, key: str) -> Typed:
        return replace(
            self, specialties={k: v for k, v in self.specialties.items() if k != key}
        )

    def without_added(self, key: str) -> Typed:
        return replace(
            self,
            added=tuple(
                each
                for each in self.added
                if _key(each) != key and _key(ability_key(*each).canonical) != key
            ),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class XpRows:
    """The table with what was typed in it, as saving it would leave it."""

    rows: tuple[XpRow, ...]
    budget: Budget
    version: int
    columns: tuple[XpColumn, ...]
    typed: Typed = field(default_factory=Typed)
    #: Every Art, in the book's order, if the step's points buy them.
    arts: tuple[XpRow, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class XpTableSave:
    """Prepared table save: `command` if changed, `refused` if stale/closed."""

    command: Command | None = None
    refused: Refused | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class XpTableView:
    """Pure serializable view of one typed creation step's Arts and Abilities."""

    character_id: str
    stage_id: str
    version: int
    columns: tuple[XpColumn, ...]
    rows: tuple[XpRow, ...]
    budget: Budget
    #: As `XpRows.arts`.
    arts: tuple[XpRow, ...] = ()
    #: Selected year's age for a year-by-year stage; None otherwise or for No year.
    age: int | None = None
    #: Whether new Abilities can be added in this view (False on out-of-range years).
    can_add: bool = True

    def initial_rows(self) -> XpRows:
        return XpRows(
            rows=self.rows,
            budget=self.budget,
            version=self.version,
            columns=self.columns,
            arts=self.arts,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class _XpTable:
    """One step's table, for the character as they were read."""

    found: Subject
    step: XpStep
    #: The steps before it that gave any Ability experience, and the one
    #: beside it.
    earlier: tuple[tuple[XpColumn, tuple[CreationStage, ...]], ...]
    #: Selected age for a year-by-year stage; None for lump-sum or non-yearly.
    age: int | None = None

    @property
    def by_year(self) -> bool:
        return bool(
            self.step.stage.follows
            and not takes_no_year(self.found.context, self.step.stage)
        )

    @property
    def _is_lump(self) -> bool:
        return bool(
            self.step.stage.follows
            and takes_no_year(self.found.context, self.step.stage)
        )

    @property
    def allows_new(self) -> bool:
        if not self.by_year:
            return is_open_to(self.found.context, self.step.stage)
        if not is_open_to(self.found.context, self.step.stage) or self.age is None:
            return False
        years, _ = years_given(self.found.context, self.step.stage)
        return self.age in years

    @property
    def columns(self) -> tuple[XpColumn, ...]:
        """Each earlier step, then this one."""
        if self.step.stage.follows:
            before = XpColumn(title="Before", short="Before")
            if self._is_lump:
                now = XpColumn(title=self.step.stage.label(), short="After Appr.")
            elif self.age is None:
                now = XpColumn(title="No year", short="No year")
            else:
                now = XpColumn(title="This year", short="This year")
            return (before, now)
        return (*(column for column, _ in self.earlier), _column(self.step.stage))

    def _snapshots(self) -> tuple[Character, Character]:
        """(before_char, at_char) for `stage.follows`; both equal character else."""
        context, stage = self.found.context, self.step.stage
        character = context.character
        if not stage.follows:
            return character, character
        if self._is_lump:
            return (
                without_stage_spends(character, stage.id, age=None, by_year=False),
                character,
            )
        if self.age is None:
            return (
                without_stage_spends(character, stage.id, age=None, by_year=True),
                character,
            )
        return (
            as_they_were(context, stage, self.age - 1),
            as_they_were(context, stage, self.age),
        )

    def _paid_abilities(self) -> dict[tuple[str, str], int]:
        return self.found.pays(self.step.stage, age=self.age, by_year=self.by_year)

    def current(self, typed: Typed) -> Typed:
        """`typed` without the edits of what has since been saved otherwise,
        or of a row that is gone, for good. An Ability added goes by the name
        it was saved with, once it is."""
        held, paid = self._held(typed.added), self._paid_abilities()
        in_arts = self._paid_in_arts()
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
                if (key in held and edit.over == paid.get(self._row(held[key]), 0))
                or ((art := as_art(key)) and edit.over == in_arts.get(art))
            },
            specialties={
                key: edit
                for key, edit in said.items()
                if key in held and edit.over == held[key].specialty
            },
        )

    def rows(self, typed: Typed) -> XpRows:
        typed = self.current(typed)
        context, stage = self.found.context, self.step.stage
        before_char, at_char = self._snapshots()
        held, paid = self._held(typed.added, at_char), self._paid_abilities()
        in_arts = self._paid_in_arts()
        then_whole = self._apply_typed(context.character, held, paid, in_arts, typed)
        then_at = (
            then_whole
            if at_char == context.character
            else self._apply_typed(at_char, held, paid, in_arts, typed)
        )
        after_whole = replace(context, character=then_whole)
        after_at = replace(context, character=then_at)
        before_ctx = replace(context, character=before_char)
        before_cols = (
            []
            if stage.follows
            else [
                [self.found.pays(each) for each in stages] for _, stages in self.earlier
            ]
        )
        rows = self._ability_rows(held, paid, typed, before_ctx, after_at, before_cols)
        budget = self._budget(after_whole)
        return XpRows(
            rows=tuple(rows),
            budget=budget,
            version=self.found.read.versions[self.found.character.id],
            columns=self.columns,
            typed=typed,
            arts=self._art_rows(in_arts, typed, before_ctx, after_at),
        )

    def _apply_typed(
        self,
        base: Character,
        held: Mapping[str, AbilityXp],
        paid: Mapping[tuple[str, str], int],
        in_arts: Mapping[Art, int],
        typed: Typed,
    ) -> Character:
        stage, age, all_years = (
            self.step.stage,
            self.age if self.by_year else None,
            self._is_lump,
        )
        then = base
        for key, ability in held.items():
            was = paid.get(self._row(ability), 0)
            if (xp := typed.xp_of(key, was)) != was:
                bare = replace(ability, specialty="")
                then = set_xp(then, stage.id, bare, xp, age, all_years=all_years)
        for art, was in in_arts.items():
            if (xp := typed.xp_of(art, was)) != was:
                then = set_art_xp(then, stage.id, art, xp, age, all_years=all_years)
        return then

    def _ability_rows(
        self,
        held: Mapping[str, AbilityXp],
        paid: Mapping[tuple[str, str], int],
        typed: Typed,
        before_ctx: RuleContext,
        after_at: RuleContext,
        before_cols: list[list[dict[tuple[str, str], int]]],
    ) -> list[XpRow]:
        context, stage = self.found.context, self.step.stage
        then = after_at.character
        rows: list[XpRow] = []
        for key, ability in held.items():
            row = self._row(ability)
            same = (a for a in then.abilities if _name(a) == _name(ability))
            none = replace(ability, xp=0, granted_xp=0, grants=())
            now, was_xp = next(same, none), paid.get(row, 0)
            known = isinstance(context.catalog.known(ability.id), Ability)
            if stage.follows:
                before_ab = ability_held(
                    before_ctx.character, ability.id, ability.detail
                )
                earlier = (before_ab.xp,)
                was_score = ability_score(before_ctx, before_ab)
            else:
                earlier = tuple(
                    sum(each.get(row, 0) for each in stages) for stages in before_cols
                )
                was_score = ability_score(context, ability)
            rows.append(
                XpRow(
                    key=key,
                    name=label_of(context, "abilities", ability.id, ability.detail),
                    earlier=earlier,
                    xp=typed.xp_of(key, was_xp),
                    total=counted_xp(after_at, now),
                    was=was_score,
                    score=ability_score(after_at, now),
                    specialty=typed.specialty_of(key, ability.specialty),
                    is_open=known
                    and (was_xp > 0 or (self.allows_new and self._buys(ability))),
                    is_known=known,
                    details=_details(self.found.viewed, ability),
                    acts=ability_acts(
                        self.found,
                        stage,
                        ability,
                        was_xp,
                        age=self.age if self.by_year else None,
                        by_year=self.by_year,
                    ),
                    saved_xp=was_xp,
                    saved_specialty=ability.specialty,
                )
            )
        rows.sort(key=lambda each: each.name)
        return rows

    def _budget(self, after_whole: RuleContext) -> Budget:
        base = budget_of(after_whole, self.step)
        if not self.by_year:
            return base
        return replace(
            base, meters=(year_meter(after_whole, self.step.stage, self.age),)
        )

    def _paid_in_arts(self) -> dict[Art, int]:
        """What the step's (or year's) points pay for in each Art; none at all
        if they buy no Arts."""
        stage = self.step.stage
        if "arts" not in stage.buys:
            return {}
        paid = dict.fromkeys(ARTS, 0)
        for line in spends_from(self.found.context, stage.id):
            if (
                line.buys == "arts"
                and (not self.by_year or line.age == self.age)
                and (art := as_art(line.target))
            ):
                paid[art] += line.amount
        return paid

    def _art_rows(
        self,
        paid: Mapping[Art, int],
        typed: Typed,
        before_ctx: RuleContext,
        after_at: RuleContext,
    ) -> tuple[XpRow, ...]:
        context, stage = self.found.context, self.step.stage
        if not paid:
            return ()
        before_xp = {a.art: a.xp for a in before_ctx.character.arts}
        rows: list[XpRow] = []
        for entry in arts(self.found.viewed):
            assert entry.art is not None and entry.details is not None
            art, was_xp = entry.art, paid[entry.art]
            earlier = (before_xp.get(art, 0),) if stage.follows else ()
            was_score = (
                art_score(before_ctx, art) if stage.follows else art_score(context, art)
            )
            rows.append(
                XpRow(
                    key=art,
                    name=entry.cells[0],
                    earlier=earlier,
                    xp=typed.xp_of(art, was_xp),
                    total=counted_art_xp(after_at, art),
                    was=was_score,
                    score=art_score(after_at, art),
                    specialty="",
                    is_open=was_xp > 0 or self.allows_new,
                    is_known=True,
                    details=entry.details,
                    saved_xp=was_xp,
                    breakdown=entry.breakdown,
                    citation=entry.citation,
                )
            )
        return tuple(rows)

    def add(self, typed: Typed) -> FormRequest[Picked] | None:
        """Ask for an Ability to add as a row; None when the view can't add."""
        if not self.allows_new:
            return None
        _, at_char = self._snapshots()
        shown = frozenset(map(self._row, self._held(typed.added, at_char).values()))
        return which_ability(self.found, self.step.stage, shown)

    def row_command(
        self,
        key: str,
        *,
        xp: Edit[int] | None = None,
        specialty: Edit[str] | None = None,
        added: tuple[Picked, ...] = (),
    ) -> XpTableSave:
        """Prepare a one-row `SetCreationXp` against this fresh read, or an
        explicit stale refusal if the row vanished or its baseline changed."""
        xp_changed = xp is not None and xp.now != xp.over
        spec_changed = specialty is not None and specialty.now.strip() != specialty.over
        if not (xp_changed or spec_changed):
            return XpTableSave()
        cmd_age = self.age if self.by_year else None
        all_years = self._is_lump
        if art := as_art(key):
            if xp is None or self._paid_in_arts().get(art) != xp.over:
                return XpTableSave(refused=Refused("stale", OUT_OF_DATE))
            if not self.allows_new and xp.now > xp.over:
                return XpTableSave(refused=Refused("stale", OUT_OF_DATE))
            spend = XpSpend(target=art, amount=xp.now)
            return XpTableSave(
                command=self.found.spend(
                    self.step.stage, (spend,), age=cmd_age, all_years=all_years
                )
            )
        _, at_char = self._snapshots()
        held, paid = self._held(added, at_char), self._paid_abilities()
        added_map = {
            _key(ability_key(*each).canonical): _key(self._named(*each))
            for each in added
        }
        resolved = key if key in held else added_map.get(key, key)
        if resolved not in held:
            return XpTableSave(refused=Refused("stale", OUT_OF_DATE))
        ability = held[resolved]
        whole = ability_held(self.found.character, ability.id, ability.detail)
        saved_xp = paid.get(self._row(ability), 0)
        if (xp is not None and saved_xp != xp.over) or (
            specialty is not None and whole.specialty != specialty.over
        ):
            return XpTableSave(refused=Refused("stale", OUT_OF_DATE))
        if not self.allows_new and xp is not None and xp.now > xp.over:
            return XpTableSave(refused=Refused("stale", OUT_OF_DATE))
        target_xp = xp.now if xp is not None else saved_xp
        said = (
            specialty.now.strip()
            if specialty is not None and specialty.now.strip() != whole.specialty
            else None
        )
        # On a held 0-xp row, keep a typed Specialty until xp is typed too.
        if (
            target_xp == 0
            and saved_xp == 0
            and whole.xp == 0
            and whole.granted_xp == 0
            and said is not None
        ):
            return XpTableSave()
        spend = row_spend(whole, saved_xp, target_xp, said)
        return XpTableSave(
            command=self.found.spend(
                self.step.stage, (spend,), age=cmd_age, all_years=all_years
            )
        )

    def _held(
        self, added: tuple[Picked, ...], at_char: Character | None = None
    ) -> dict[str, AbilityXp]:
        """The Abilities the table lists, by key: those the steps up to this
        one (or this year) gave experience, those no step did, and those added."""
        character = at_char or self.found.character
        if self.step.stage.follows:
            lines = [s for s in spends_of(character) if s.buys == "abilities"]
            touched = {ability_row(character, s.target, s.detail) for s in lines}
            found = [ability_held(character, s.target, s.detail) for s in lines]
            found += [
                a
                for a in character.abilities
                if (a.xp > 0 or a.granted_xp > 0) and (a.id, a.detail) not in touched
            ]
            found += [ability_held(character, *each) for each in added]
            return {_key(self._row(a)): a for a in reversed(found)}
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


def _xp_table(found: Subject, step: XpStep, *, age: int | None = None) -> _XpTable:
    """The table of a step that `is_typed`."""
    earlier: list[tuple[XpColumn, tuple[CreationStage, ...]]] = []
    if not step.stage.follows:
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
    return _XpTable(found=found, step=step, earlier=tuple(gave), age=age)


def xp_table_view(
    found: Subject, step: XpStep, *, age: int | None = None
) -> XpTableView:
    table = _xp_table(found, step, age=age)
    initial = table.rows(Typed())
    cid = found.character.id
    return XpTableView(
        character_id=cid,
        stage_id=step.stage.id,
        version=found.read.versions[cid],
        columns=table.columns,
        rows=initial.rows,
        budget=initial.budget,
        arts=initial.arts,
        age=age if table.by_year else None,
        can_add=table.allows_new,
    )


def _table_for(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    stage_id: str,
    catalog: Catalog,
    *,
    age: int | None = None,
) -> _XpTable | None:
    if (found := subject(saga, viewer, character_id, catalog)) is None:
        return None
    steps = (s for s in xp_steps(found.viewed) if s.is_typed and s.stage.id == stage_id)
    if (step := next(steps, None)) is None:
        return None
    if step.stage.follows and years_mode(found.context, step.stage) == "no_years":
        return None
    return _xp_table(found, step, age=age)


def xp_table_rows(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    stage_id: str,
    catalog: Catalog,
    typed: Typed | None = None,
    *,
    age: int | None = None,
) -> XpRows | None:
    """Evaluate `typed`; None if unpermitted, In Play, or closed."""
    table = _table_for(saga, viewer, character_id, stage_id, catalog, age=age)
    return table.rows(typed or Typed()) if table else None


def xp_table_add(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    stage_id: str,
    catalog: Catalog,
    typed: Typed | None = None,
    *,
    age: int | None = None,
) -> FormRequest[Picked] | None:
    """Ask for an Ability to add; None if unpermitted, In Play, or closed."""
    table = _table_for(saga, viewer, character_id, stage_id, catalog, age=age)
    return table.add(typed or Typed()) if table else None


def xp_row_command(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    stage_id: str,
    catalog: Catalog,
    *,
    key: str,
    xp: Edit[int] | None = None,
    specialty: Edit[str] | None = None,
    added: tuple[Picked, ...] = (),
    age: int | None = None,
) -> XpTableSave:
    """Prepare one row's save Command against the character's current version,
    or a refusal if the character moved to In Play or that value changed."""
    xp_changed = xp is not None and xp.now != xp.over
    spec_changed = specialty is not None and specialty.now.strip() != specialty.over
    if not (xp_changed or spec_changed):
        return XpTableSave()
    with saga.snapshot():
        table = _table_for(saga, viewer, character_id, stage_id, catalog, age=age)
        if table is None:
            found = subject(saga, viewer, character_id, catalog, play_state=None)
            if found is not None and found.character.play_state == "In Play":
                return XpTableSave(
                    refused=Refused("invalid", f"{called(found.seen)} is In Play now.")
                )
            return XpTableSave(refused=Refused("stale", OUT_OF_DATE))
        return table.row_command(key, xp=xp, specialty=specialty, added=added)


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
    higher = ""
    if affinity := affinity_with(rules, held.id, held.detail):
        part = "half" if affinity.part == Fraction(1, 2) else str(affinity.part)
        gains = f"experience spent on it gains {part} again, rounded up"
        facts.append(Fact(label="Affinity", value=gains))
        if affinity.higher:
            higher = f" (Affinity: {affinity.higher} higher)"
    if cap := creation_ability_cap(rules, held.id, held.detail):
        over = " (over it)" if ability_score(rules, held) > cap.total else ""
        facts.append(Fact(label="Creation cap", value=f"{cap.total}{higher}{over}"))
    spent = [f"{label} {amount}" for _, label, amount in spent_on(rules, held)]
    if spent:
        facts.append(Fact(label="Spent on it", value=", ".join(spent)))
    return replace(entry.details, facts=tuple(facts))
