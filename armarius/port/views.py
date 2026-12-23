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
from dataclasses import MISSING, dataclass, fields, replace
from typing import Any, Protocol, cast

from ..catalog import Ability, Catalog, CatalogEntry, Citation, Spell, VirtueOrFlaw
from ..records import AbilityXp, Character, Kept, TakenEntry
from ..rules import (
    Breakdown,
    Place,
    RuleContext,
    ability_score,
    casting_score,
    next_ability_score_xp,
)
from ..seats import FIELDS, Viewer, seen
from ..seats.fields import reaches
from ..store import SagaReads

#: Where a sheet's totals are worked out: nowhere in particular, so no aura.
NO_AURA = Place(realm="mundane", aura=0)
#: What an entry says when the saga holds an id the catalog has nothing for.
UNKNOWN = "Not in the catalog"


@dataclass(frozen=True, slots=True, kw_only=True)
class Entry:
    """One thing a section lists."""

    #: What it says under each of its section's columns, in their order,
    #: its name first. Columns it says nothing under are left off the end.
    cells: tuple[str, ...]
    #: Where it is printed; None for one the catalog lacks.
    citation: Citation | None = None
    #: A total among its cells as the rules work it out, term by term.
    breakdown: Breakdown | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SectionView:
    #: Which section it is, as `SECTIONS` names it.
    key: str
    title: str
    #: What each cell of an entry is, in order.
    columns: tuple[str, ...]
    entries: tuple[Entry, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class SheetView:
    """A record's sheet as one viewer may have it."""

    name: str
    subtitle: str
    sections: tuple[SectionView, ...]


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
            entries.append(Entry(cells=(name, UNKNOWN)))
    return tuple(entries)


def abilities(context: RuleContext) -> tuple[Entry, ...]:
    def shown(ability: Ability, held: AbilityXp) -> Entry:
        experience = f"{held.xp} / {next_ability_score_xp(held)} xp"
        return Entry(
            cells=(
                ability.label(held.detail),
                held.specialty,
                str(ability_score(held)),
                experience,
            ),
            citation=ability.citation,
        )

    return _listed(context, context.character.abilities, Ability, shown)


def virtues_and_flaws(context: RuleContext) -> tuple[Entry, ...]:
    def shown(entry: VirtueOrFlaw, held: TakenEntry) -> Entry:
        return Entry(
            cells=(
                entry.label(held.detail),
                entry.kind.capitalize(),
                entry.size.capitalize(),
            ),
            citation=entry.citation,
        )

    held = context.character.virtues_and_flaws
    return _listed(context, held, VirtueOrFlaw, shown)


def spells(context: RuleContext) -> tuple[Entry, ...]:
    def shown(spell: Spell, held: TakenEntry) -> Entry:
        arts = f"{spell.technique.capitalize()} {spell.form.capitalize()}"
        made = casting_score(context, spell, within_focus=False)
        return Entry(
            cells=(spell.label(held.detail), arts, str(spell.level), str(made.total)),
            citation=spell.citation,
            breakdown=made,
        )

    return _listed(context, context.character.spells, Spell, shown)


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


def _as_seen(viewer: Viewer, saga: SagaReads, character: Character) -> Character:
    """`character` holding only what `viewer` may read, as the seat view
    has it (ADR 0015): a field they may not read is at its default, a link
    to a record they may not know of is None, and something kept within it
    that isn't shown to them is left out."""
    standing, may_read = viewer.standing(character), FIELDS[Character].fields
    kept: dict[str, Any] = {}
    for each in fields(character):
        field, value = may_read.get(each.name), getattr(character, each.name)
        if field is None or not reaches(standing, field.read):
            if each.default is MISSING:
                raise TypeError(f"{each.name!r} needs a default, or a rule to read it")
            kept[each.name] = each.default
        elif field.link:
            kept[each.name] = value if value and seen(viewer, saga, value) else None
        elif isinstance(value, tuple) and standing != "storyguide":
            items = cast(tuple[Kept, ...], value)
            kept[each.name] = tuple(i for i in items if FIELDS[type(i)].shown(i))
    return replace(character, **kept)


def character_sheet(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> SheetView | None:
    """The sheet of the character with that id as `viewer` may have it; None
    if there is none they may read, which says nothing of which."""
    with saga.snapshot():
        stored, info = seen(viewer, saga, character_id), saga.info()
        if stored is None or not isinstance(stored.record, Character):
            return None
        standing = viewer.standing(stored.record)
        character = _as_seen(viewer, saga, stored.record)
    context = RuleContext(
        saga=info, character=character, place=NO_AURA, catalog=catalog
    )
    may_read = FIELDS[Character].fields
    return SheetView(
        name=character.name,
        subtitle=character.concept,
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
