"""One of the saga's own sources as a Content pack file, for another storyguide:
what will be in it, said before it is written."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from ..catalog import (
    Catalog,
    CatalogError,
    NeededSource,
    pack_file_text,
    problem_beside,
    titled,
    used_by,
)
from ..records import SourceEntry
from ..seats import Viewer
from ..store import SagaReads
from .forms import Asked, FormRequest, Told
from .sheet import Passage
from .sources import own_source

NOT_EXPORTED: Final = "Pack not exported"


@dataclass(frozen=True, slots=True, kw_only=True)
class ExportedPack:
    """A Content pack file still to be written."""

    title: str
    text: str


def pack_export(
    saga: SagaReads, viewer: Viewer, catalog: Catalog, source_id: str
) -> FormRequest[ExportedPack] | Told | None:
    """Whether to share the source, listing all that would be, or why it can't
    be; None once it is gone. What is agreed to is what was listed, whatever
    becomes of the source meanwhile."""
    with saga.snapshot():
        sources, name = saga.saga_sources(), saga.info().name
    source = own_source(sources, viewer, source_id)
    if source is None:
        return None
    why = "" if source.entries else "It has no House rules."
    text = ""
    try:
        others = [each for each in sources if each.id != source_id]
        if not (why := why or problem_beside(source, others, catalog)):
            needs = [
                NeededSource(id=each.id, name=each.prefix, title=each.title)
                for each in used_by(source, others, catalog)
            ]
            text = pack_file_text(source, needs)
    except CatalogError as error:
        why = str(error)
    if why:
        return Told(
            title=NOT_EXPORTED, words=f"{source.title} wasn't exported.\n\n{why}"
        )
    listed = Passage(
        title=f"{source.title} ({source.abbreviation})",
        lines=tuple(map(_line, source.entries)),
    )
    says = (
        "One file for another storyguide, holding this Saga source and nothing "
        f"else of {name}."
    )
    made = ExportedPack(title=source.title, text=text)
    return FormRequest(
        title="Export Pack",
        asks=lambda _: Asked(questions=(), says=says, passages=(listed,)),
        build=lambda _: made,
        confirm="Export",
    )


def _line(entry: SourceEntry) -> str:
    kind, name = titled(entry)
    return f"{name} ({kind.lower()})"
