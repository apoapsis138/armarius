"""The records a page names, and opening one: a Links row's Open
(open_link), a card's (open_ref) and any other table row's that names a
record (open_record) end in a commands.Go, which the desktop follows.

What a page names comes from its facts' references (references.Ref):
a neighbour's ruler, liege and place, who answers to it, and what its
kind works out (a place's claimant and what is found there); a
character's, covenant's or laboratory's Connections; then its Links."""

from __future__ import annotations

from typing import Any

from .. import connections, neighbours, references, viewing
from ..commands import Act, Command, Go, Refuse
from ..models import Creature, Neighbour, Saga
from ..references import Fact, Ref
from ..sheets import creature as creature_sheet
from ..sheets import region as region_sheet
from .world import links_title


def _facts(saga: Saga, record: Any) -> list[Fact]:
    """The facts `record`'s page shows that can name other records."""
    if isinstance(record, Creature):
        return creature_sheet.facts(saga, record)
    if isinstance(record, connections.SHOWN_ON):
        return connections.facts(saga, record)
    if not isinstance(record, Neighbour):
        return []
    # A neighbour's page names the records linking to it and its stories
    # as cards on its Overview, not in its header facts, so they are added
    # to the header's here.
    return (
        region_sheet.neighbour_facts(saga, record)
        + neighbours.worked_out(saga, record)
        + connections.linked_from(saga, record)
        + connections.in_stories(saga, record)
    )


def _fact_targets(saga: Saga, record: Any) -> list[tuple[str, Ref]]:
    facts = _facts(saga, record)
    return [(fact.label, found) for fact in facts for found in fact.refs]


def link_ref(saga: Saga, link: Any) -> Ref | None:
    """A Ref to what a Link points at, or None for one no page shows (a
    book, a possession) or one gone."""
    found = references.find(saga, references.page_kind(link.kind), link.target_id)
    return references.ref(found)


def targets(saga: Saga, record: Any) -> list[tuple[str, Ref]]:
    """What `record`'s page names that a page can show, each once, with
    the label it is named under: its facts', then its links'."""
    found = _fact_targets(saga, record)
    heading = links_title(record)
    for link in getattr(record, "links", []):
        linked = link_ref(saga, link)
        if linked is not None:
            found.append((heading, linked))
    seen: set[tuple[str, str]] = {(record_kind(record), getattr(record, "id", ""))}
    shown: list[tuple[str, Ref]] = []
    for label, each in found:
        key = (each.kind, each.id)
        if key not in seen and references.target(saga, each) is not None:
            seen.add(key)
            shown.append((label, each))
    return shown


def record_kind(record: Any) -> str:
    return references.KINDS.get(type(record), "")


def link_record(saga: Saga, record: Any, row: int) -> Any | None:
    """What `record`'s Links row (keyed by its link's place) points at:
    None past the end or for one gone."""
    links = getattr(record, "links", [])
    if not 0 <= row < len(links):
        return None
    link = links[row]
    return references.find(saga, references.page_kind(link.kind), link.target_id)


def open_link(saga: Saga, record: Any, row: int) -> Command:
    """A Links row's Open: the record it points at."""
    return open_record(link_record(saga, record, row))


def open_ref(found: Ref | None) -> Command:
    """Open: the record `found` names; refused for a link to nothing a
    page shows (a book, a possession)."""
    if found is None:
        return Refuse("Open", "That link points at nothing a page shows.")
    return Act(lambda: Go(found))


def open_record(record: Any) -> Command:
    """A table row's Open: the record the row names (None: none)."""
    return open_ref(references.ref(record) if record is not None else None)


def openable(record: Any) -> bool:
    """Whether a row naming `record` (None: nothing) has a page to open
    for whoever is looking: never one they don't know of (viewing.py)."""
    return (
        record is not None
        and references.ref(record) is not None
        and viewing.reads(record)
    )


def opens(saga: Saga, record: Any, row: int) -> bool:
    """Whether a Links row's Open has a page to go to."""
    return openable(link_record(saga, record, row))
