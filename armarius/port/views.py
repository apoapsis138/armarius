"""What a sheet shows one viewer: sections of entries under named columns,
each with the page it is printed on and, where the rules work a total out
for it, its `Breakdown`.

Pattern: Read Model, as the seat view is. It is worked out afresh from the
saga for one viewer and says nothing of how it is drawn; a front-end that
draws two sections differently tells them apart by their `key`. The sections
themselves are a Strategy kept as a plain dict (`SECTIONS`): a feature adds
its own `Section`, and the sheet works without it.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Protocol

from ..catalog import (
    Ability,
    Catalog,
    CatalogEntry,
    Citation,
    Spell,
    VirtueOrFlaw,
)
from ..records import AbilityXp, Character, TakenEntry
from ..rules import (
    Breakdown,
    RuleContext,
    ability_score,
    ability_score_total,
    age,
    casting_score,
    next_ability_score_xp,
    short_arts,
)
from ..seats import FIELDS, Viewer
from ..seats.fields import reaches
from ..store import SagaReads
from .creation import CreationView, character_read, creation_view

#: What an entry says when the saga holds an id the catalog has nothing for.
UNKNOWN = "Not in the catalog"

#: Above this length, a book description shows its short summary first.
LONG_TEXT = 750


@dataclass(frozen=True, slots=True, kw_only=True)
class Fact:
    """One named fact of a record or entry, in plain words."""

    label: str
    value: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Summary:
    """A record or entry in brief: its title, line under it, named facts,
    description (if any) and note."""

    title: str
    subtitle: str = ""
    facts: tuple[Fact, ...] = ()
    description: str = ""
    #: True when `description` is the short summary of a longer book entry.
    abridged: bool = False
    #: The unabridged book entry text when `abridged` is True.
    full_description: str = ""
    note: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class Entry:
    """One thing a section lists."""

    #: What it says under each of its section's columns, in their order,
    #: its name first. Columns it says nothing under are left off the end.
    cells: tuple[str, ...]
    #: What is said of it in place of the cells it lacks.
    note: str = ""
    #: Where it is printed; None for one the catalog lacks.
    citation: Citation | None = None
    #: A total among its cells as the rules work it out, term by term.
    breakdown: Breakdown | None = None
    #: True when `breakdown` should also appear inline under the entry's row.
    inline_breakdown: bool = False
    #: What the entry says in full when chosen.
    details: Summary | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SectionView:
    #: Which section it is, as `SECTIONS` names it.
    key: str
    title: str
    #: What each cell of an entry is, in order.
    columns: tuple[str, ...]
    entries: tuple[Entry, ...]

    def __post_init__(self) -> None:
        for entry in self.entries:
            # A note is said under the columns its entry has no cell for.
            if len(entry.cells) + bool(entry.note) > len(self.columns):
                raise ValueError(f"{self.title} lists more than it has columns for.")


@dataclass(frozen=True, slots=True, kw_only=True)
class SheetView:
    """A record's sheet as one viewer may have it."""

    id: str
    name: str
    subtitle: str
    summary: Summary
    sections: tuple[SectionView, ...]
    #: For a character still being made, to one who runs or plays them.
    creation: CreationView | None = None


class SectionSlot(Protocol):
    """What one section of a character's sheet lists. The character in
    `context` holds only what the sheet's viewer may read."""

    def __call__(self, context: RuleContext) -> tuple[Entry, ...]: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Section:
    title: str
    #: What each cell of its entries is, in order.
    columns: tuple[str, ...]
    #: The `Character` fields it shows: a viewer who may not read every one
    #: is shown no such section.
    reads: tuple[str, ...]
    entries: SectionSlot

    def __post_init__(self) -> None:
        if not set(self.reads) <= set(FIELDS[Character].fields):
            raise ValueError(f"{self.title} reads what no character has.")


def _listed[T: (TakenEntry, AbilityXp), E: CatalogEntry](
    context: RuleContext,
    taken: Iterable[T],
    kind: type[E],
    shown: Callable[[E, T], Entry],
) -> tuple[Entry, ...]:
    """An entry for each id the character holds, as saved: one the catalog
    has nothing of that `kind` for is kept, named by its id and whatever
    fills its blank."""
    entries: list[Entry] = []
    for held in taken:
        found = context.catalog.get(held.id)
        if isinstance(found, kind):
            entries.append(shown(found, held))
        else:
            name = f"{held.id} ({held.detail})" if held.detail else held.id
            entries.append(
                Entry(
                    cells=(name,),
                    note=UNKNOWN,
                    details=Summary(title=name, note=UNKNOWN),
                )
            )
    return tuple(entries)


def _abridged(text: str, short: str) -> tuple[str, bool, str]:
    if len(text) > LONG_TEXT and short:
        return short, True, text
    return text, False, ""


def _plain_label(key: str) -> str:
    return key.replace("_", " ").title()


def abilities(context: RuleContext) -> tuple[Entry, ...]:
    def shown(ability: Ability, held: AbilityXp) -> Entry:
        label = ability.label(held.detail)
        score, next_xp = ability_score(held), next_ability_score_xp(held)
        experience = f"{held.xp} / {next_xp} xp"
        kind_line = f"{ability.type.capitalize()} Ability"
        subtitle = f"{kind_line} · {held.specialty}" if held.specialty else kind_line
        facts = [
            Fact(label="Score", value=str(score)),
            Fact(label="XP", value=f"{held.xp} (score {score + 1} at {next_xp} xp)"),
        ]
        made: Breakdown | None = None
        if not (held.detail and not ability.has_blank) and (
            held.xp > 0
            or (not ability.needs_experience and ability.type != "supernatural")
        ):
            checked = ability_score_total(context, ability, detail=held.detail)
            if len(checked.lines) > 1:
                made = checked
                bonus = checked.total - score
                sign = f"+{bonus}" if bonus >= 0 else str(bonus)
                sources = ", ".join(line.label for line in checked.lines[1:])
                facts.append(
                    Fact(
                        label="Used at",
                        value=f"{checked.total} ({sign} from {sources})",
                    )
                )
        description, abridged, full_description = _abridged(
            ability.text, ability.summary
        )
        return Entry(
            cells=(label, held.specialty, str(score), experience),
            citation=ability.citation,
            breakdown=made,
            details=Summary(
                title=label,
                subtitle=subtitle,
                facts=tuple(facts),
                description=description,
                abridged=abridged,
                full_description=full_description,
            ),
        )

    return _listed(context, context.character.abilities, Ability, shown)


def virtues_and_flaws(context: RuleContext) -> tuple[Entry, ...]:
    def shown(entry: VirtueOrFlaw, held: TakenEntry) -> Entry:
        label = entry.label(held.detail)
        category = _plain_label(entry.category)
        size, kind = entry.size.capitalize(), entry.kind.capitalize()
        facts = (
            Fact(label="Category", value=category),
            Fact(label="Tier", value=f"{size} {kind}"),
        )
        return Entry(
            cells=(label, kind, size),
            citation=entry.citation,
            details=Summary(
                title=label,
                subtitle=f"{size} · {category}",
                facts=facts,
            ),
        )

    held = context.character.virtues_and_flaws
    return _listed(context, held, VirtueOrFlaw, shown)


def spells(context: RuleContext) -> tuple[Entry, ...]:
    def shown(spell: Spell, held: TakenEntry) -> Entry:
        label = spell.label(held.detail)
        arts = short_arts(spell.technique, spell.form, spell.requisites)
        made = casting_score(context, spell, within_focus=False)
        return Entry(
            cells=(label, arts, str(spell.level), str(made.total)),
            citation=spell.citation,
            breakdown=made,
            inline_breakdown=True,
            details=Summary(
                title=label,
                subtitle=arts,
                facts=(
                    Fact(label="Arts", value=arts),
                    Fact(label="Level", value=str(spell.level)),
                    Fact(label="Casting Score", value=str(made.total)),
                ),
            ),
        )

    return _listed(context, context.character.spells, Spell, shown)


def _character_summary(context: RuleContext) -> Summary:
    """What the page's brief shows while nothing on the sheet is chosen."""
    character = context.character
    years = age(context)
    return Summary(
        title=character.name or "(unnamed)",
        subtitle=character.concept,
        facts=(Fact(label="Age", value="—" if years is None else str(years)),),
    )


#: A character sheet's sections by key, in the order they are shown.
SECTIONS: dict[str, Section] = {
    "abilities": Section(
        title="Abilities",
        columns=("Ability", "Specialty", "Score", "Experience"),
        reads=("abilities",),
        entries=abilities,
    ),
    "virtues_and_flaws": Section(
        title="Virtues and Flaws",
        columns=("Virtue or Flaw", "Kind", "Size"),
        reads=("virtues_and_flaws",),
        entries=virtues_and_flaws,
    ),
    "spells": Section(
        title="Spells",
        columns=("Spell", "Arts", "Level", "Casting Score"),
        reads=("spells",),
        entries=spells,
    ),
}


def character_sheet(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> SheetView | None:
    """The sheet of the character with that id as `viewer` may have it; None
    if there is none they may read, which says nothing of which."""
    found = character_read(saga, viewer, character_id, catalog)
    if found is None:
        return None
    context, standing, version = found
    character = context.character
    may_read = FIELDS[Character].fields
    return SheetView(
        id=character.id,
        creation=creation_view(context, standing, version),
        name=character.name,
        subtitle=character.concept,
        summary=_character_summary(context),
        sections=tuple(
            SectionView(
                key=key,
                title=section.title,
                columns=section.columns,
                entries=section.entries(context),
            )
            for key, section in SECTIONS.items()
            if all(reaches(standing, may_read[name].read) for name in section.reads)
        ),
    )
