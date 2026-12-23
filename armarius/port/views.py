"""What a sheet shows one viewer: sections of entries, each with the page it
is printed on and, where the rules work a total out for it, its `Breakdown`.

Pattern: Read Model, as the seat view is. It is worked out afresh from the
saga for one viewer and says nothing of how it is drawn, so each front-end
draws every section the same way whatever it holds. The sections themselves
are a Strategy kept as a plain dict (`SECTIONS`): a feature adds its own by
adding a function, and the sheet works without it.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Protocol

from ..catalog import Ability, Catalog, CatalogEntry, Citation, Spell, VirtueOrFlaw
from ..records import AbilityXp, Character, TakenEntry
from ..rules import Breakdown, Place, RuleContext, casting_score
from ..rules.scores import score_from_xp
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

    label: str
    value: str = ""
    #: Where it is printed; None for one the catalog lacks.
    citation: Citation | None = None
    #: Its total as the rules work it out, term by term.
    breakdown: Breakdown | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SectionView:
    title: str
    entries: tuple[Entry, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class SheetView:
    """A record's sheet as one viewer may have it."""

    name: str
    subtitle: str
    sections: tuple[SectionView, ...]


class SectionSlot(Protocol):
    """One section of a character's sheet, worked out from the rules."""

    def __call__(self, context: RuleContext) -> SectionView: ...


def _listed[T: (TakenEntry, AbilityXp), E: CatalogEntry](
    context: RuleContext,
    taken: Iterable[T],
    kind: type[E],
    shown: Callable[[E, T], Entry],
) -> tuple[Entry, ...]:
    """An entry for each id the character holds, as saved: one the catalog
    has nothing of that `kind` for is kept and named by its id."""
    entries: list[Entry] = []
    for held in taken:
        found = context.catalog.get(held.id)
        if isinstance(found, kind):
            entries.append(shown(found, held))
        else:
            entries.append(Entry(label=held.id, value=UNKNOWN))
    return tuple(entries)


def abilities(context: RuleContext) -> SectionView:
    def shown(ability: Ability, held: AbilityXp) -> Entry:
        return Entry(
            label=ability.label(held.detail),
            value=str(score_from_xp(held.xp, 5)),
            citation=ability.citation,
        )

    held = context.character.abilities
    return SectionView(
        title="Abilities", entries=_listed(context, held, Ability, shown)
    )


def virtues_and_flaws(context: RuleContext) -> SectionView:
    def shown(entry: VirtueOrFlaw, held: TakenEntry) -> Entry:
        return Entry(
            label=entry.label(held.detail),
            value=f"{entry.size.capitalize()} {entry.kind.capitalize()}",
            citation=entry.citation,
        )

    held = context.character.virtues_and_flaws
    return SectionView(
        title="Virtues and Flaws",
        entries=_listed(context, held, VirtueOrFlaw, shown),
    )


def spells(context: RuleContext) -> SectionView:
    def shown(spell: Spell, held: TakenEntry) -> Entry:
        arts = f"{spell.technique.capitalize()} {spell.form.capitalize()}"
        return Entry(
            label=spell.label(held.detail),
            value=f"{arts} {spell.level}",
            citation=spell.citation,
            breakdown=casting_score(context, spell, within_focus=False),
        )

    held = context.character.spells
    return SectionView(title="Spells", entries=_listed(context, held, Spell, shown))


#: A character sheet's sections in order, each under the `Character` field
#: it shows: a viewer who may not read the field is shown no such section.
SECTIONS: dict[str, SectionSlot] = {
    "abilities": abilities,
    "virtues_and_flaws": virtues_and_flaws,
    "spells": spells,
}


def character_sheet(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> SheetView | None:
    """The sheet of the character with that id as `viewer` may have it; None
    if there is none they may read, which says nothing of which."""
    with saga.snapshot():
        stored, info = seen(viewer, saga, character_id), saga.info()
    if stored is None or not isinstance(stored.record, Character):
        return None
    character = stored.record
    context = RuleContext(
        saga=info, character=character, place=NO_AURA, catalog=catalog
    )
    standing, fields = viewer.standing(character), FIELDS[Character].fields
    return SheetView(
        name=character.name,
        subtitle=character.concept,
        sections=tuple(
            section(context)
            for field, section in SECTIONS.items()
            if field in fields and reaches(standing, fields[field].read)
        ),
    )
