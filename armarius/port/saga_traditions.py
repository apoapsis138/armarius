"""The magical traditions a saga has: each as a card and in full, who belongs to
it, and switching one off.

Pattern: Read Model, as the page they are on is (`saga_content.py`).
"""

from __future__ import annotations

from collections.abc import Collection, Iterator
from dataclasses import dataclass, replace
from typing import Final

from ..catalog import (
    DE_BOOK,
    Catalog,
    CatalogError,
    MagicalTradition,
    entry_of,
    holder,
    problem_of,
    titled,
)
from ..commands import SwitchTradition
from ..records import SagaInfo, SagaSource
from ..rules import belongs_to_tradition, is_tradition_offered
from ..seats import SeenCharacter, Viewer
from ..store import SagaReads
from .description import tradition_summary
from .forms import Act, FormRequest, actor_for
from .house_rules import UNREAD, DeleteHouseRuleForm
from .sheet import Entry, Fact, Group, Passage, SectionView, Summary
from .sources import UNFIT, agreeing, why_not_played
from .tradition_form import AddTraditionForm, EditTraditionForm

TRADITIONS: Final = "traditions"
_KIND: Final = "Magical Tradition"
#: What the traditions of a book are listed under, where not its full title.
_BOOKS: Final = {DE_BOOK: "Ars Magica Definitive Edition"}


@dataclass(frozen=True, slots=True, kw_only=True)
class TraditionView:
    """One magical tradition in brief. What it is in full is in its entry."""

    entry: Entry
    #: What it is, under its name.
    line: str
    in_play: bool
    #: Said of one whose source doesn't pass this version's checks.
    problem: str
    #: Why it can't be switched, for one whose source is out of play.
    held_back: str
    #: Putting it in play, or taking it out if it is.
    switch: Act | None


@dataclass(frozen=True, slots=True, kw_only=True)
class _Found:
    key: str
    name: str
    #: None for one this version can't read, which `why` says.
    tradition: MagicalTradition | None
    why: str = ""
    #: The source it is from; None for a book's.
    source: SagaSource | None = None


def saga_traditions(
    info: SagaInfo,
    sources: Collection[SagaSource],
    seen: Collection[SeenCharacter],
    catalog: Catalog,
    runs: bool,
) -> tuple[tuple[TraditionView, ...], SectionView]:
    """Every tradition of the books and of `sources`, each one's by name, and
    the same as a section lists them. `seen` are the characters the viewer may
    know of, and `runs` is whether they may switch any."""
    groups: list[Group] = []
    views: list[TraditionView] = []
    for group, found in _grouped(sources, catalog):
        groups.append(group)
        found.sort(key=lambda each: each.name.casefold())
        for each in found:
            view = _view(each, info, seen, catalog, runs)
            views.append(replace(view, entry=replace(view.entry, group=group.key)))
    listed = SectionView(
        key=TRADITIONS,
        title=f"Traditions ({how_many_play(views)})",
        columns=("Name",),
        entries=tuple(view.entry for view in views),
        groups=tuple(groups),
        empty="No magical traditions.",
        acts=(Act(label="Add", form=AddTraditionForm()),) if runs else (),
        entry_acts=("Edit", "Delete") if runs and views else (),
    )
    return tuple(views), listed


def how_many_play(traditions: Collection[TraditionView]) -> str:
    playing = sum(each.in_play for each in traditions)
    return f"{playing} of {len(traditions)} in play" if traditions else "0"


def _grouped(
    sources: Collection[SagaSource], catalog: Catalog
) -> Iterator[tuple[Group, list[_Found]]]:
    books: dict[str, list[_Found]] = {}
    for entry in catalog.entries.values():
        if isinstance(entry, MagicalTradition) and ":" not in entry.id:
            books.setdefault(entry.citation.book, []).append(
                _Found(key=entry.id, name=entry.label(), tradition=entry)
            )
    for book, found in books.items():
        yield Group(key=f"book:{book}", title=_BOOKS.get(book, book)), found
    for source in sources:
        if found := [*_of(source)]:
            yield Group(key=source.id, title=source.title), found


def _of(source: SagaSource) -> Iterator[_Found]:
    for kept in source.entries:
        kind, name = titled(kept)
        if kind != _KIND:
            continue
        try:
            entry, why = entry_of(kept), ""
        except CatalogError as error:
            entry, why = None, str(error)
        yield _Found(
            key=kept.id,
            name=name,
            tradition=entry if isinstance(entry, MagicalTradition) else None,
            why=why,
            source=source,
        )


def _view(
    found: _Found,
    info: SagaInfo,
    seen: Collection[SeenCharacter],
    catalog: Catalog,
    runs: bool,
) -> TraditionView:
    tradition, source = found.tradition, found.source
    offered = is_tradition_offered(info, found.key)
    out = source is not None and source.prefix not in catalog.packs
    unfit = bool(source and out and problem_of(source, catalog))
    first = f"Put {source.title} in play on Books first." if source else ""
    if source and out:
        why = why_not_played(source, catalog)
        stands = f"{why} {first}" if runs and not unfit else why
        held_back = first if runs and not unfit else why
    else:
        stands = "In play." if offered else "Out of play. Its members keep it."
        held_back = ""
    passages = [Passage(lead=stands)]
    if found.why:
        why_not = tuple(found.why.split("\n"))
        passages.append(Passage(title=UNREAD, lead=":", lines=why_not, problem=True))
    if members := _members(found.key, seen):
        lead = f" ({len(members)}):"
        passages.append(Passage(title="Members", lead=lead, lines=members))
    details = Summary(title=found.name, subtitle=_KIND)
    if tradition is not None:
        details = replace(tradition_summary(tradition, catalog, in_full=True), note="")
    citation = tradition.citation if tradition else None
    if source and (citation is None or citation.book != source.title):
        printed = f" ({citation.printed})" if citation else ""
        said = Fact(label="Source", value=f"{source.title}{printed}")
        details, citation = replace(details, facts=(*details.facts, said)), None
    gives = tradition is not None and tradition.house_gifts
    form = SwitchTraditionForm(tradition_id=found.key, offered=not offered)
    entry_acts: tuple[Act, ...] = ()
    if runs and source is not None:
        ref = {"source_id": source.id, "entry_id": found.key}
        entry_acts = (
            Act(label="Edit", form=EditTraditionForm(**ref)),
            Act(label="Delete", form=DeleteHouseRuleForm(**ref)),
        )
    return TraditionView(
        entry=Entry(
            key=found.key,
            cells=(found.name,),
            citation=citation,
            details=replace(details, passages=tuple(passages)),
            acts=entry_acts,
        ),
        line="House Ex Miscellanea" if gives else "Magical tradition",
        in_play=offered and not out,
        problem=UNFIT if unfit else "",
        held_back=held_back,
        switch=Act(label="Out of play" if offered else "In play", form=form)
        if runs and not out
        else None,
    )


def _members(tradition_id: str, seen: Collection[SeenCharacter]) -> tuple[str, ...]:
    return tuple(
        holder((each.character, ()))
        for each in seen
        if belongs_to_tradition(each.character, tradition_id)
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class SwitchTraditionForm:
    """Put the tradition in play, or take it out. Its members keep it, so there
    is nothing to agree to."""

    tradition_id: str
    offered: bool

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        entry = catalog.get(self.tradition_id)
        if viewer.role != "storyguide" or not isinstance(entry, MagicalTradition):
            return None
        command = SwitchTradition(
            actor=actor_for(viewer), tradition_id=entry.id, offered=self.offered
        )
        where = "in" if self.offered else "out of"
        return agreeing(f"Put {entry.label()} {where} play", "", command, "Go ahead")
