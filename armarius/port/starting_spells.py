"""The spells a character starts with, on their Creation Worksheet: each one a
step's levels paid for beside the highest level it may be (DE p. 44), adding
several more at once, and taking one back.

Pattern: Presentation Model. The rules give the limit and the page draws it.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, replace

from ..catalog import Catalog, CreationStage, Spell
from ..commands import RefundCreationXp, TakeStartingSpells
from ..records import CreationSpend, TakenEntry
from ..rules import (
    Breakdown,
    RuleContext,
    as_they_were,
    count,
    is_open_to,
    spends_of,
    starting_spell_limit,
    takes_no_year,
    years_given,
)
from ..seats import Viewer
from ..store import SagaReads
from .creation import Meter, Subject, called, stage_meter, subject
from .description import OUT_OF_PLAY, why_out_of_play
from .forms import Act, Answer, Asked, FormRequest
from .sheet import Entry, Fact, SectionView, Summary, with_text
from .spell_choices import (
    arts_of,
    asked_which,
    over_limit,
    spells_listed,
    spells_offered,
    spells_ticked,
    ticking,
)
from .stage_years import year_meter
from .views import UNKNOWN

_COLUMNS = ("Spell", "Arts", "Level", "Limit")


def spells_section(
    found: Subject, stage: CreationStage, *, age: int | None = None
) -> SectionView:
    """The spells the stage (or one year of it) paid for and those no step did,
    by name. What is wrong with one is said in a last column, there only if
    something is."""
    by_year = bool(stage.follows and not takes_no_year(found.context, stage))
    entries = sorted(
        _listed(found, stage, age=age, by_year=by_year),
        key=lambda entry: entry.cells[0],
    )
    wrong = any(len(entry.cells) > len(_COLUMNS) for entry in entries)
    adding = Act(
        label="Add Spells…",
        form=AddSpellsForm(
            character_id=found.character.id,
            stage=stage.id,
            age=age if by_year else None,
        ),
    )
    empty = (
        "No spells taken in this year."
        if by_year
        else ("No spells taken after apprenticeship." if stage.follows else "")
    )
    return SectionView(
        key=f"spells:{stage.id}",
        title="Spells",
        columns=(*_COLUMNS, *(("",) if wrong else ())),
        entries=tuple(entries),
        entry_acts=("Edit…", "Delete"),
        acts=(adding,)
        if _can_add(found.context, stage, age if by_year else None)
        else (),
        empty=empty,
    )


def _listed(
    found: Subject,
    stage: CreationStage,
    *,
    age: int | None = None,
    by_year: bool = False,
) -> Iterator[Entry]:
    catalog, held = found.context.catalog, found.character.spells
    paid = {
        line.target: line
        for line in spends_of(found.character)
        if line.buys == "spells"
    }
    limit_of = _limits(found, stage, age=age if by_year else None)
    here = [
        id
        for id, line in paid.items()
        if line.budget == stage.id and (not by_year or line.age == age)
    ]
    unpaid = [] if stage.follows else [each.id for each in held if each.id not in paid]
    for id in dict.fromkeys((*here, *unpaid)):
        taken = next((each for each in held if each.id == id), TakenEntry(id=id))
        name, spell = catalog.label(taken), catalog.get(id)
        form = DeleteSpellForm(
            character_id=found.character.id, stage=stage.id, spell=id
        )
        delete = Act(
            label="Delete", form=form, in_full=f"Delete {name}", intent="take_off"
        )
        acts = (delete,) if id in here else ()
        if isinstance(spell, Spell):
            limit = limit_of(spell)
            over = over_limit(spell, limit)
            cells = (name, arts_of(spell), str(spell.level), str(limit.total))
            yield Entry(
                key=id,
                cells=(*cells, *((over,) if over else ())),
                citation=spell.citation,
                breakdown=limit,
                details=_details(name, spell, limit),
                acts=acts,
            )
            continue
        out = catalog.set_aside(id)
        level = str(paid[id].amount) if id in here else ""
        said = why_out_of_play(out) if out else UNKNOWN
        yield Entry(
            key=id,
            cells=(name, "", level, "", OUT_OF_PLAY if out else UNKNOWN),
            details=Summary(title=name, note=said),
            acts=acts,
        )


def _limits(
    found: Subject, stage: CreationStage, *, age: int | None = None
) -> Callable[[Spell], Breakdown]:
    """The highest level a spell from the stage may be, as its check has it: by
    the scores they had at `age`, or before any later years."""
    context = found.context
    then = replace(context, character=as_they_were(context, stage, age))
    return lambda spell: starting_spell_limit(then, stage, spell, within_focus=False)


def _details(name: str, spell: Spell, limit: Breakdown) -> Summary:
    facts = {
        "Arts": arts_of(spell),
        "Level": str(spell.level),
        "Range": spell.range,
        "Duration": spell.duration,
        "Target": spell.target,
        "Your limit": over_limit(spell, limit) or str(limit.total),
    }
    said = tuple(Fact(label=label, value=value) for label, value in facts.items())
    return with_text(Summary(title=name, subtitle=arts_of(spell), facts=said), spell)


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteSpellForm:
    """Whether to take back a spell the stage paid for."""

    character_id: str
    #: The stage's catalog id, and the spell's.
    stage: str
    spell: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog)
        if found is None:
            return None
        lines = (
            (place, line)
            for place, line in enumerate(found.character.creation_ledger)
            if isinstance(line, CreationSpend)
            and (line.budget, line.buys, line.target)
            == (self.stage, "spells", self.spell)
        )
        if (paid := next(lines, None)) is None:
            return None
        place, line = paid
        back = f"its {count(line.amount, 'level')} back"
        return FormRequest(
            title=f"Delete {catalog.label(TakenEntry(id=self.spell))}?",
            asks=lambda _: Asked(
                questions=(), says=f"{called(found.seen)} loses it, and gets {back}."
            ),
            build=lambda _: RefundCreationXp(
                actor=found.actor,
                read=found.read,
                character_id=self.character_id,
                line=place,
            ),
            confirm="Delete",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class AddSpellsForm:
    """Which spells to have the stage's (or year's) levels pay for, several at
    once."""

    character_id: str
    stage: str
    #: The age of the year paying for the spells, for a year-by-year stage.
    age: int | None = None

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog)
        stage = catalog.get(self.stage)
        if (
            found is None
            or not isinstance(stage, CreationStage)
            or not _can_add(found.context, stage, self.age)
        ):
            return None
        character = found.character
        paid = {s.target for s in spends_of(character) if s.buys == "spells"}
        known = {each.id for each in character.spells}
        offered = spells_offered(catalog, known | paid)
        by_year = bool(stage.follows and not takes_no_year(found.context, stage))
        limit_of = _limits(found, stage, age=self.age if by_year else None)
        meter = (
            year_meter(found.context, stage, self.age)
            if by_year
            else stage_meter(found.context, stage)
        )
        listed = spells_listed(offered, limit_of, catalog)

        def asks(given: Mapping[str, Answer]) -> Asked:
            asked = asked_which(offered, listed, given)
            levels = sum(offered[t.value].level for t in spells_ticked(offered, given))
            then = replace(meter, spent=meter.spent + levels)
            return replace(asked, says=f"{asked.says}\n{_left(then)}")

        return FormRequest(
            title="Add Spells",
            asks=asks,
            build=lambda answers: TakeStartingSpells(
                actor=found.actor,
                read=found.read,
                character_id=self.character_id,
                budget=self.stage,
                spells=tuple(each.value for each in spells_ticked(offered, answers)),
                age=self.age if by_year else None,
            ),
            tick=lambda _given, _key, value, _others: ticking(offered[value]),
        )


def _can_add(
    context: RuleContext, stage: CreationStage, age: int | None = None
) -> bool:
    """Whether `AddSpellsForm` may spend the stage (at `age` if year by year)."""
    if not is_open_to(context, stage):
        return False
    if takes_no_year(context, stage):
        return age is None
    if age is None:
        return False
    years, _ = years_given(context, stage)
    return age in years


def _left(meter: Meter) -> str:
    return f"{'✘ ' if meter.over else ''}{meter.left_words}"
