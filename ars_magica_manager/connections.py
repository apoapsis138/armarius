"""A record's connections: the records that point at it, or that it sits
in, as its sheet's Connections section shows them, each name a link.

Pattern: a derived reverse index. Each link is stored once, on the record
that makes it (a faction's Links, a neighbour's ruler, a covenant's
place, a gild's members), and the way back is worked out when the sheet
is drawn, so editing or deleting one side can never leave the other
stale. The headings are a list of small query functions, each giving the
facts it finds for a record (none for a record it doesn't apply to), as
Ahead's list of functions; a new kind of connection is one more
function."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from . import (
    memberships,
    places,
    record_links,
    references,
    viewing,
)
from .models import (
    Book,
    Character,
    Covenant,
    Creature,
    Familiar,
    Laboratory,
    Neighbour,
    Possession,
    Saga,
)
from .references import Fact, Ref
from .rules import sites
from .stories import is_story
from .tribunal_packages import rhine

#: The sheets that show a Connections section.
SHOWN_ON = (Character, Covenant, Laboratory)


@dataclass(frozen=True)
class RecordType:
    """A type of record a Link can point at (a neighbour aside, whose
    kind says it all): the kind a Link to it has, what an Overview's card
    calls it and its icon's artwork concept, and whether a page shows it
    (and so the records that link back to it)."""

    link_kind: str
    label: str
    concept: str
    paged: bool = True


#: Each type of record a Link points at but a neighbour, by its type.
RECORD_TYPES: dict[type, RecordType] = {
    Character: RecordType("characters", "Character", "character"),
    Covenant: RecordType("covenants", "Covenant", "covenant"),
    Laboratory: RecordType("laboratories", "Laboratory", "laboratory"),
    Creature: RecordType("creatures", "Creature", "creature"),
    Familiar: RecordType("familiars", "Familiar", "familiar"),
    Book: RecordType("books", "Book", "library", paged=False),
    Possession: RecordType("possessions", "Possession", "enchanted_item", paged=False),
}


def link_kind(record: Any) -> str | None:
    """The kind a Link to `record` has (models.LINK_KINDS), or None for
    a record no page shows the links back to."""
    if isinstance(record, Neighbour):
        return "places" if sites.is_place(record) else "neighbours"
    found = RECORD_TYPES.get(type(record))
    return found.link_kind if found is not None and found.paged else None


def _shown(found: list[tuple[Any, str]]) -> list[tuple[Any, str]]:
    """`found` (each a record and a note) less any record no page shows
    or whoever is looking may not read."""
    return [
        (r, note)
        for r, note in found
        if references.ref(r) is not None and viewing.reads(r)
    ]


def _named(label: str, found: list[tuple[Any, str]]) -> list[Fact]:
    """A fact naming each of `found` (a record and its note), each
    linked; none while there are none."""
    shown = _shown(found)
    if not shown:
        return []
    value = ", ".join(f"{r.name} ({note})" if note else r.name for r, note in shown)
    return [Fact(label, value, references.refs(*(r for r, _ in shown)))]


def _linking(saga: Saga, record: Any) -> list[tuple[Any, str]]:
    """Each other record whose Links include `record`, with that Link's
    note, as the links list finds them."""
    kind = link_kind(record)
    if kind is None:
        return []
    return [
        (p.record, p.entry.note)
        for p in record_links.links_naming(saga, kind, record.id)
        if p.record is not record
    ]


def member_of(saga: Saga, record: Any) -> list[Fact]:
    """The factions whose members include `record`, each with its role."""
    return _named("Member of", list(memberships.factions_of(saga, record)))


def readable_linking(saga: Saga, record: Any) -> list[tuple[Any, str]]:
    """Every other record whose Links include `record`, but the stories
    (those are In stories), each with that Link's note: those whoever is
    looking may read."""
    return _shown([(r, note) for r, note in _linking(saga, record) if not is_story(r)])


def linked_from(saga: Saga, record: Any) -> list[Fact]:
    """Every other record whose Links include `record`, but the stories:
    those are In stories."""
    return _named("Linked from", readable_linking(saga, record))


def story_links(saga: Saga, record: Any) -> list[tuple[Any, str]]:
    """Every story that Involves `record` (a Link on the story), each
    with that Link's note; a story the reader doesn't know of is left
    out. Only the stories' own Links are read, not the whole saga."""
    kind = link_kind(record)
    saga_kind = record_links.saga_kind(kind) if kind is not None else None
    if saga_kind is None:
        return []
    return _shown(
        [
            (story, link.note)
            for story in saga.neighbours
            if is_story(story) and story is not record
            for link in story.links
            if link.target_id == record.id
            and record_links.saga_kind(link.kind) == saga_kind
        ]
    )


def in_stories(saga: Saga, record: Any) -> list[Fact]:
    """The stories that Involve `record` (story_links), as a fact."""
    return _named("In stories", story_links(saga, record))


def storyguide_fact(saga: Saga, record: Any) -> list[Fact]:
    """Who runs `record` as storyguide ("Storyguide: Bruno"), in a saga
    with a second storyguide (ADR 0015); none otherwise."""
    if not viewing.troupe_style(saga) or not isinstance(record, viewing.ASSIGNABLE):
        return []
    owner = viewing.storyguide_of(record, saga)
    return [Fact("Storyguide", viewing.storyguide_name(saga, owner))]


def owner_and_factions(saga: Saga, record: Any) -> list[Fact]:
    """Who runs `record` as storyguide and the factions it is a member
    of: a neighbour page's header, whose Overview shows the records that
    link to it and the stories it is in as cards."""
    return storyguide_fact(saga, record) + member_of(saga, record)


def links_back(saga: Saga, record: Any) -> list[Fact]:
    """Who runs it as storyguide, the factions `record` is a member of,
    every other record whose Links include it, then the stories it is
    in: a creature's page."""
    return (
        owner_and_factions(saga, record)
        + linked_from(saga, record)
        + in_stories(saga, record)
    )


def _covenant(saga: Saga, record: Any) -> list[Fact]:
    """A character's or laboratory's covenant."""
    if not isinstance(record, (Character, Laboratory)):
        return []
    found = saga.covenant(record.covenant_id)
    return [Fact("Covenant", found.name, references.refs(found))] if found else []


def where_fact(label: str, saga: Saga, at: tuple[Neighbour, int] | None) -> list[Fact]:
    """The place `at` (a place and its level), then each place around
    it, outward, each linked; none for nowhere."""
    if at is None:
        return []
    place, level = at
    chain = [place, *places.inside_of(saga, place)]
    value = ", inside ".join(
        [places.where_text(saga, place.id, level), *(p.name for p in chain[1:])]
    )
    return [Fact(label, value, references.refs(*chain))]


def _located_in(saga: Saga, record: Any) -> list[Fact]:
    """Where a covenant or laboratory is."""
    if isinstance(record, Covenant):
        return where_fact("Located in", saga, sites.covenant_place(saga, record))
    if isinstance(record, Laboratory):
        return where_fact("Located in", saga, sites.lab_place(saga, record))
    return []


def lands_fact(saga: Saga, record: Any) -> list[Fact]:
    """The Tribunal whose lands `record` lies in (places.lands_of), linked;
    for a covenant, whether it is a member of that Tribunal too."""
    if not isinstance(record, (Covenant, Character, Laboratory, Neighbour, Creature)):
        return []
    lands = places.lands_of(saga, record)
    if lands is None:
        return []
    value = lands.name
    if isinstance(record, Covenant) and record.tribunal_id != lands.id:
        value += " (not a member)"
    return [Fact("Tribunal's lands", value, references.refs(lands))]


def _gilds(saga: Saga, record: Any) -> list[Fact]:
    """The gilds a covenant belongs to (a Rhine custom), and the
    Tribunal that keeps them."""
    if not isinstance(record, Covenant):
        return []
    tribunal = saga.tribunal(record.tribunal_id)
    names = rhine.gilds_of(tribunal, record) if tribunal is not None else []
    if tribunal is None or not names:
        return []
    return [
        Fact(
            "Gilds",
            f"{', '.join(names)}, in {tribunal.name}",
            references.refs(tribunal),
        )
    ]


def rules_facts(saga: Saga, record: Any) -> list[Fact]:
    """The neighbours `record` rules or leads, each linked; none while it
    rules none."""
    ruled = references.ruled_by(saga, record)
    if not ruled:
        return []
    return [Fact("Rules", ", ".join(n.name for n in ruled), references.refs(*ruled))]


#: Each heading's query, in the order a sheet shows them.
QUERIES: tuple[Callable[[Saga, Any], list[Fact]], ...] = (
    storyguide_fact,
    _covenant,
    _located_in,
    lands_fact,
    _gilds,
    member_of,
    rules_facts,
    linked_from,
    in_stories,
)


def facts(saga: Saga, record: Any) -> list[Fact]:
    """`record`'s connections, a fact for each heading that has any."""
    return [fact for query in QUERIES for fact in query(saga, record)]


def refs(saga: Saga, record: Any) -> list[tuple[str, Ref]]:
    """Each record the connections name, with its heading."""
    return [(f.label, r) for f in facts(saga, record) for r in f.refs]
