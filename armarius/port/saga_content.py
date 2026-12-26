"""What a saga's pickers offer beside the books: the sources of its own, as one
viewer may have them, and what a storyguide may do with them.

Pattern: Read Model, as the saga's own page is (`saga.py`).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final

from ..catalog import (
    MOST_LINES,
    Catalog,
    CatalogError,
    Holding,
    Replacement,
    abbreviation_problem,
    bulleted,
    copies_held,
    has_what,
    holder,
    holders,
    problem_beside,
    problem_of,
    read_pack,
    replacement,
    source_entries,
    titled,
    told_of,
    unfit_holdings,
    unfit_message,
    users_of,
)
from ..commands import (
    AddSource,
    Command,
    RemoveSource,
    ReplaceSource,
    SwitchSource,
)
from ..records import Character, SagaSource, SourceEntry
from ..rules import count
from ..seats import Viewer, can_read, readable
from ..store import SagaReads
from .creation import characters_by_name
from .forms import Act, Answer, Asked, FormRequest, Question, Told, actor_for
from .sheet import Entry, Fact, PageView, Passage, SectionView, Summary

SOURCES = "saga_sources"
OWN: Final = "The saga's own source"
UNFIT: Final = "✘ Doesn't pass this version's checks"
NOT_ADDED: Final = "Pack not added"
KEPT: Final = "No longer in the pack, kept because a character has it"


def _told(
    held: Collection[Holding],
    viewer: Viewer,
    says: Callable[[Holding], str] = has_what,
) -> tuple[str, ...]:
    return told_of(held, lambda who: can_read(viewer, who), says)


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceView:
    """One of the saga's own sources in brief. What it is in full is in its
    entry."""

    entry: Entry
    abbreviation: str
    title: str
    #: What it is, under its title.
    subtitle: str
    in_play: bool
    #: Said of one that is out of play for not passing this version's checks.
    problem: str
    #: How many of what it holds.
    holds: str
    #: How many characters keep something of it while it is out of play.
    still_held: str
    #: Putting it in play, or disabling it if it is.
    switch: Act | None


@dataclass(frozen=True, slots=True, kw_only=True)
class SagaContentView(PageView):
    subtitle: str
    summary: Summary
    sources: tuple[SourceView, ...]
    #: The same, as a section lists them.
    listed: SectionView
    #: Whether the viewer may bring a Content pack in.
    may_add: bool


def saga_content_view(
    saga: SagaReads, viewer: Viewer, catalog: Catalog
) -> SagaContentView:
    with saga.snapshot():
        info, own = saga.info(), saga.saga_sources()
        characters = readable(saga, Character, viewer)
    seen = [
        each.character
        for each in characters_by_name(
            characters, viewer, {each.id for each in characters}
        )
    ]
    runs = viewer.role == "storyguide"
    sources = tuple(
        _source(source, holders(seen, source, catalog), catalog, runs) for source in own
    )
    subtitle = f"What {info.name}'s pickers offer"
    empty = "No sources of its own yet. Add brings in a Content pack from its folder."
    return SagaContentView(
        saga_name=info.name,
        season=info.season,
        year=info.year,
        subtitle=subtitle,
        summary=Summary(
            title="Saga Content",
            subtitle=subtitle,
            facts=(Fact(label="Saga Sources", value=str(len(own))),),
        ),
        sources=sources,
        listed=SectionView(
            key=SOURCES,
            title=f"Saga Sources ({in_play(own, catalog)})",
            columns=("Title",),
            entries=tuple(source.entry for source in sources),
            empty=empty if runs else "None.",
            entry_acts=("Remove",) if runs and own else (),
        ),
        may_add=runs,
    )


def in_play(sources: Sequence[SagaSource], catalog: Catalog) -> str:
    """How many of `sources` are in play, or 0 if there are none."""
    playing = sum(source.prefix in catalog.packs for source in sources)
    return f"{playing} of {len(sources)} in play" if sources else "0"


def _source(
    source: SagaSource,
    held: list[Holding],
    catalog: Catalog,
    runs: bool,
) -> SourceView:
    playing = source.prefix in catalog.packs
    problem = "" if playing else problem_of(source, catalog)
    who = tuple(map(has_what, held))
    people = count(len(held), "character")
    parts = [Passage(lead="In play." if playing else "Disabled.")]
    if problem:
        why = tuple(problem.split("\n"))
        lead = ", so it is out of play:"
        parts.append(Passage(title=UNFIT, lead=lead, lines=why, problem=True))
        if runs:
            mend = "Add a mended copy of the pack to put it back in play."
            parts.append(Passage(lead=mend))
    holding = Passage(title="Holds", lines=tuple(map(_line, source.entries)))
    if playing:
        parts.append(holding)
        if held:
            parts.append(Passage(title="Held by", lead=f" {people}:", lines=who))
    else:
        if held:
            keep = "who keeps it" if len(held) == 1 else "who keep it"
            lead = f" by {people}, {keep}:"
            parts.append(Passage(title="Still held", lead=lead, lines=who))
        parts.append(holding)
    remove = Act(label="Remove", form=RemoveSourceForm(source_id=source.id))
    switch = SwitchSourceForm(source_id=source.id, in_play=not playing)
    return SourceView(
        entry=Entry(
            key=source.id,
            cells=(source.title,),
            details=Summary(title=source.title, subtitle=OWN, passages=tuple(parts)),
            acts=(remove,) if runs else (),
        ),
        abbreviation=source.abbreviation,
        title=source.title,
        subtitle=OWN,
        in_play=playing,
        problem=UNFIT if problem else "",
        holds=_tally(source.entries),
        still_held=f"Still held by {people}" if held and not playing else "",
        switch=Act(label="Disabled" if playing else "In play", form=switch)
        if runs
        else None,
    )


def _line(entry: SourceEntry) -> str:
    return ": ".join(titled(entry))


def _tally(entries: Sequence[SourceEntry]) -> str:
    """As "2 Virtues & Flaws, 1 Ability", in the order they come."""
    kinds = Counter(titled(entry)[0] for entry in entries)
    if (virtues := kinds["Virtue"]) and (flaws := kinds["Flaw"]):
        said = [f"{virtues + flaws} Virtues & Flaws"]
        del kinds["Virtue"], kinds["Flaw"]
    else:
        said = []
    for kind, many in kinds.items():
        if many > 1 and kind.endswith("y"):
            said.append(f"{many} {kind.removesuffix('y')}ies")
        elif many:
            said.append(count(many, kind))
    return ", ".join(said)


def _found(saga: SagaReads, viewer: Viewer, source_id: str) -> SagaSource | None:
    """The source, for a storyguide; None once it is gone."""
    if viewer.role != "storyguide":
        return None
    return next((each for each in saga.saga_sources() if each.id == source_id), None)


def _everyone(saga: SagaReads) -> list[Character]:
    """Every character by name, hidden ones too: a source is held whoever runs
    who holds it."""
    found = [stored.record for stored in saga.find(Character)]
    return sorted(found, key=lambda each: (each.name.casefold(), each.id))


@dataclass(frozen=True, slots=True, kw_only=True)
class SwitchSourceForm:
    """Put the source in play, or disable it. Disabling one that characters use
    warns of what that does to them first."""

    source_id: str
    in_play: bool

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            source = _found(saga, viewer, self.source_id)
            if source is None:
                return None
            title, says = f"Put {source.title} in play", ""
            if not self.in_play:
                title = f"Disable {source.title}"
                held = holders(_everyone(saga), source, catalog)
                # One another source uses is refused, so there is nothing to
                # agree to.
                if held and not users_of(source, saga.saga_sources(), catalog):
                    title += "?"
                    says = (
                        f"{source.title} goes from In play to Disabled.\n\n"
                        "Characters with content from it\n"
                        "They keep it, marked out of play, and it has no effect "
                        "until the source is back in play.\n"
                        f"{bulleted(_told(held, viewer))}"
                    )
        command = SwitchSource(
            actor=actor_for(viewer), source_id=source.id, in_play=self.in_play
        )
        return _agreeing(title, says, command, "Go ahead")


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveSourceForm:
    """Whether to take the source out of the saga. One in use is refused."""

    source_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            source = _found(saga, viewer, self.source_id)
            if source is None:
                return None
            used = users_of(source, saga.saga_sources(), catalog)
            in_use = used or holders(_everyone(saga), source, catalog)
        title, says = f"Remove {source.title}", ""
        if not in_use:
            title += "?"
            many = len(source.entries)
            what = "one House rule leaves" if many == 1 else f"{many} House rules leave"
            says = (
                f"{source.title} and its {what} this saga. No character has any of "
                "them.\n\nThe Content pack it came from isn't touched."
            )
        command = RemoveSource(actor=actor_for(viewer), source_id=source.id)
        return _agreeing(title, says, command, "Remove")


def _agreeing(title: str, says: str, command: Command, confirm: str) -> FormRequest:
    """`command` as a yes or no, or made at once if there is nothing to say."""
    return FormRequest(
        title=title,
        asks=lambda _: Asked(questions=(), says=says),
        build=lambda _: command,
        confirm=confirm,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class PackForm:
    """A Content pack that has been read, to be copied into the saga: as a new
    source, or in place of the one it brought before."""

    #: The pack's own name.
    name: str
    entries: tuple[SourceEntry, ...]

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        if viewer.role != "storyguide":
            return None
        with saga.snapshot():
            sources = saga.saga_sources()
            for source in sources:
                if source.prefix == self.name:
                    return self._instead_of(source, saga, viewer, catalog)
        return self._as_new(sources, viewer)

    def _as_new(self, sources: tuple[SagaSource, ...], viewer: Viewer) -> FormRequest:
        questions = (
            Question(
                key="abbreviation",
                label="Abbreviation",
                kind="text",
                now="",
                example="e.g. HR",
                note="What its entries cite, as books are cited (DE, HoH:TL...).",
            ),
            Question(
                key="title",
                label="Title",
                kind="text",
                now="",
                example="e.g. Our house rules",
            ),
        )
        says = (
            f"The pack {self.name} is copied into this saga as a Saga source, in "
            "play. The saga keeps its own copy, so changing the pack later changes "
            f"nothing here.\n\nAdds {count(len(self.entries), 'House rule')}\n"
            f"{bulleted([*map(_line, self.entries)])}"
        )

        def asks(given: Mapping[str, Answer]) -> Asked:
            # One not given yet is not wrong yet.
            said = given.get("abbreviation")
            wrong = "" if said is None else abbreviation_problem(str(said), sources)
            return Asked(questions=questions, says=says, problem=wrong)

        return FormRequest(
            title="Add a Saga Source",
            asks=asks,
            build=lambda answers: AddSource(
                actor=actor_for(viewer),
                prefix=self.name,
                abbreviation=str(answers["abbreviation"]),
                title=str(answers["title"]),
                entries=self.entries,
            ),
            confirm="Add",
        )

    def _instead_of(
        self, source: SagaSource, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest:
        held = holders(_everyone(saga), source, catalog)
        now = replacement(source, self.entries, copies_held(held), catalog)
        command = ReplaceSource(
            actor=actor_for(viewer),
            source_id=source.id,
            instead_of=source.entries,
            entries=self.entries,
            keeping=tuple(entry.id for entry in now.kept),
        )
        intro = (
            f"This saga already has {source.title}. Its House rules are replaced by "
            "the ones in this copy."
        )
        says = "\n\n".join([intro, *_what_changes(now, held, viewer)])
        return _agreeing(f"Replace {source.title}?", says, command, "Replace")


def _what_changes(now: Replacement, held: list[Holding], viewer: Viewer) -> list[str]:
    def line(entry: SourceEntry) -> str:
        having = [(who, (entry,)) for who, entries in held if entry in entries]
        names = _told(having, viewer, holder)
        return f"{_line(entry)} (held by {', '.join(names)})" if names else _line(entry)

    was = {entry.id: entry for _, entries in held for entry in entries}
    lists = {
        "New": now.added,
        "Changed": tuple(was.get(entry.id, entry) for entry in now.changed),
        KEPT: now.kept,
        "No longer in the pack, removed": now.removed,
    }
    shown = {title: entries for title, entries in lists.items() if entries}
    most = MOST_LINES // max(len(shown), 1)
    return [
        f"{title}\n{bulleted([*map(line, entries)], most)}"
        for title, entries in shown.items()
    ]


def bring_in(
    folder: Path, saga: SagaReads, viewer: Viewer, played_by: Callable[[], Catalog]
) -> Act | Told:
    """Adding the Content pack in `folder`, read once, or why it can't be
    brought into the saga. `played_by` gives the saga's catalog, and is asked
    only in the snapshot the pack is checked in: a folder may be slow to read,
    and no snapshot is held open for it."""
    where = folder.name or str(folder)
    if viewer.role != "storyguide":
        return _not_added(where, "Only a storyguide may bring one in.")
    try:
        pack = read_pack(folder)
        entries = source_entries(pack)
    except CatalogError as error:
        return _not_added(where, str(error))
    if not entries:
        return _not_added(where, "It holds no House rules.")
    with saga.snapshot():
        why = _nothing_to_add(pack.info.name, entries, saga, viewer, played_by())
    if why:
        return _not_added(where, why)
    return Act(label="Add", form=PackForm(name=pack.info.name, entries=entries))


def _not_added(name: str, why: str) -> Told:
    words = f"{name} wasn't added, and nothing has changed.\n\n{why}"
    return Told(title=NOT_ADDED, words=words)


def _nothing_to_add(
    name: str,
    entries: tuple[SourceEntry, ...],
    saga: SagaReads,
    viewer: Viewer,
    catalog: Catalog,
) -> str:
    """Why the pack isn't to be asked about: the saga can't be played by its
    entries beside what it has, they don't fit what a character has, or they
    would change nothing."""
    already = ""
    coming = SagaSource(
        id="coming",
        prefix=name,
        title=name,
        abbreviation=name,
        in_play=True,
        entries=entries,
    )
    others: list[SagaSource] = []
    for source in saga.saga_sources():
        if source.prefix != name:
            others.append(source)
            continue
        held = holders(_everyone(saga), source, catalog)
        now = replacement(source, entries, copies_held(held), catalog)
        if why := unfit_message(_told(unfit_holdings(now, held), viewer)):
            return why
        coming = replace(source, entries=now.entries)
        if not (now.added or now.changed or now.removed):
            already = "The saga already has this copy of it."
            if now.kept:
                already = (
                    f"It would change nothing. {KEPT}:\n"
                    f"{bulleted([*map(_line, now.kept)])}"
                )
    return problem_beside(coming, others, catalog) or already
