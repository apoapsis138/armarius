"""What the forms about a saga's own sources, and the House rules in them,
share."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Final

from ..catalog import Catalog, CatalogEntry, problem_of
from ..commands import Command
from ..records import Character, SagaSource
from ..seats import Viewer
from ..store import SagaReads
from .forms import Asked, FormRequest

UNFIT: Final = "✘ Doesn't pass this version's checks"


def own_source(
    sources: Iterable[SagaSource], viewer: Viewer, source_id: str
) -> SagaSource | None:
    """The source, for a storyguide; None once it is gone."""
    if viewer.role != "storyguide":
        return None
    return next((each for each in sources if each.id == source_id), None)


def cited(source: SagaSource, entry: CatalogEntry | None) -> str:
    """`source`, with the page `entry` gives, if any, and its book if another."""
    if entry is None or entry.citation.page is None:
        return source.title
    if entry.citation.book == source.title:
        return f"{source.title}, p. {entry.citation.page}"
    return f"{source.title} ({entry.citation.printed})"


def why_not_played(source: SagaSource, catalog: Catalog) -> str:
    """Said of what a source that is out of play holds."""
    why = (
        "doesn't pass this version's checks"
        if problem_of(source, catalog)
        else "is disabled"
    )
    return f"Out of play, because {source.title} {why}."


def everyone(saga: SagaReads) -> list[Character]:
    """Every character by name, hidden ones too: a source is held whoever runs
    who holds it."""
    found = [stored.record for stored in saga.find(Character)]
    return sorted(found, key=lambda each: (each.name.casefold(), each.id))


def agreeing(title: str, says: str, command: Command, confirm: str) -> FormRequest:
    """`command` as a yes or no, or made at once if there is nothing to say."""
    return FormRequest(
        title=title,
        asks=lambda _: Asked(questions=(), says=says),
        build=lambda _: command,
        confirm=confirm,
    )
