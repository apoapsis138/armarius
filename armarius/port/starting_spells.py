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
    short_arts,
    spends_of,
    starting_spell_limit,
    takes_no_year,
    years_given,
)
from ..seats import Viewer
from ..store import SagaReads
from .creation import Meter, Subject, called, stage_meter, subject
from .description import OUT_OF_PLAY, why_out_of_play
from .forms import Act, Answer, Asked, FormRequest, Question, Ticked
from .sheet import Entry, Fact, SectionView, Summary, with_text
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
            over = _over(spell, limit)
            cells = (name, _arts(spell), str(spell.level), str(limit.total))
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
    return lambda spell: starting_spell_limit(then, stage, spell)


def _over(spell: Spell, limit: Breakdown) -> str:
    """What is wrong with a spell over its limit; empty for one within it."""
    if spell.level <= limit.total:
        return ""
    return f"✘ level {spell.level}, limit {limit.total}"


def _arts(spell: Spell) -> str:
    return short_arts(spell.technique, spell.form, spell.requisites)


def _details(name: str, spell: Spell, limit: Breakdown) -> Summary:
    facts = {
        "Arts": _arts(spell),
        "Level": str(spell.level),
        "Range": spell.range,
        "Duration": spell.duration,
        "Target": spell.target,
        "Your limit": _over(spell, limit) or str(limit.total),
    }
    said = tuple(Fact(label=label, value=value) for label, value in facts.items())
    return with_text(Summary(title=name, subtitle=_arts(spell), facts=said), spell)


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
        offered = _offered(found)
        by_year = bool(stage.follows and not takes_no_year(found.context, stage))
        limit_of = _limits(found, stage, age=self.age if by_year else None)
        meter = (
            year_meter(found.context, stage, self.age)
            if by_year
            else stage_meter(found.context, stage)
        )
        listed = SectionView(
            key="Spells",
            title="Spells",
            columns=("Name", "Arts and level"),
            entries=tuple(
                _choice(each, limit_of(each), catalog) for each in offered.values()
            ),
        )

        def ticked(given: Mapping[str, Answer]) -> tuple[Ticked, ...]:
            answer = given.get("entries", ())
            ticks = answer if isinstance(answer, tuple) else ()
            return tuple(each for each in ticks if each.value in offered)

        def asks(given: Mapping[str, Answer]) -> Asked:
            now = ticked(given)
            spells = [offered[each.value] for each in now]
            then = replace(meter, spent=meter.spent + sum(s.level for s in spells))
            names = ", ".join(spell.label() for spell in spells)
            question = Question(
                key="entries", label="Spells", kind="several", now=now, listing=listed
            )
            return Asked(
                questions=(question,),
                says=f"{names or 'Tick the spells to add.'}\n{_left(then)}",
                confirm=f"Add {len(now)}",
            )

        return FormRequest(
            title="Add Spells",
            asks=asks,
            build=lambda answers: TakeStartingSpells(
                actor=found.actor,
                read=found.read,
                character_id=self.character_id,
                budget=self.stage,
                spells=tuple(each.value for each in ticked(answers)),
                age=self.age if by_year else None,
            ),
            tick=lambda _given, _key, value, _others: _ticking(offered[value]),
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


def _offered(found: Subject) -> dict[str, Spell]:
    """Each spell they neither know nor have had a step pay for, by name."""
    character = found.character
    had = {each.id for each in character.spells} | {
        line.target for line in spends_of(character) if line.buys == "spells"
    }
    spells = (
        entry
        for entry in found.context.catalog.entries.values()
        if isinstance(entry, Spell) and entry.id not in had
    )
    return {spell.id: spell for spell in sorted(spells, key=lambda each: each.name)}


def _choice(spell: Spell, limit: Breakdown, catalog: Catalog) -> Entry:
    name, arts = spell.label(), f"{_arts(spell)} {spell.level}"
    over = _over(spell, limit)
    details = _details(name, spell, limit)
    source = Fact(label="Source", value=catalog.cite(spell.citation))
    return Entry(
        key=spell.id,
        cells=(f"✘ {name}", f"limit {limit.total}, {arts}") if over else (name, arts),
        facets=(
            Fact(label="Technique", value=spell.technique.capitalize()),
            Fact(label="Form", value=spell.form.capitalize()),
            Fact(label="Book", value=catalog.book_code(spell.citation)),
        ),
        is_beyond=bool(over),
        citation=spell.citation,
        details=replace(details, facts=(*details.facts, source)),
    )


def _left(meter: Meter) -> str:
    return f"{'✘ ' if meter.over else ''}{meter.left_words}"


def _ticking(spell: Spell) -> FormRequest[Ticked]:
    """Ticking a spell asks nothing."""
    return FormRequest(
        title=spell.label(),
        asks=lambda _: Asked(questions=()),
        build=lambda _: Ticked(value=spell.id),
    )
