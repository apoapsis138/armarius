"""What a saga's pickers offer beside the books: the sources of its own, as one
viewer may have them, and what a storyguide may do with them.

Pattern: Read Model, as the saga's own page is (`saga.py`).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final, cast

from ..calendarium import season_of
from ..catalog import (
    MOST_LINES,
    Catalog,
    CatalogError,
    Conflict,
    ConflictChoice,
    Holding,
    ReadPack,
    Replacement,
    SharedPack,
    abbreviation_problem,
    bulleted,
    collision_message,
    copies_held,
    entries_in_saga,
    has_what,
    holder,
    holders,
    is_house_rule,
    problem_beside,
    problem_of,
    read_pack,
    replacement,
    source_entries,
    title_problem,
    titled,
    told_of,
    unfit_holdings,
    unfit_message,
    users_of,
    with_book,
)
from ..commands import (
    AddEmptySource,
    AddSource,
    Command,
    EditSource,
    RemoveSource,
    ReplaceSource,
    SourceSnapshot,
    SwitchSource,
    UsedSource,
    untaken,
)
from ..records import MAX_PACK_NAME_LENGTH, Character, SagaSource, SourceEntry
from ..rules import count
from ..seats import DESKTOP, Viewer, as_read_by, readable
from ..store import SagaReads
from .creation import characters_by_name
from .forms import Act, Answer, Asked, Choice, FormRequest, Question, Told, actor_for
from .house_rules import (
    HouseRuleView,
    house_rules,
    listed_rules,
)
from .move_forms import date_panel
from .saga_spells import saga_spells
from .saga_traditions import TraditionView, how_many_play, saga_traditions
from .sheet import Entry, Fact, PageView, Passage, SectionView, Summary
from .sources import UNFIT, agreeing, everyone, own_source

SOURCES = "saga_sources"
OWN: Final = "The saga's own source"
NOT_IMPORTED: Final = "Pack not imported"
NO_RULES: Final = "No House rules"
CONFLICT_KEY: Final = "conflict:"
CONFLICT_OPTIONS: Final = (
    Choice(value="saga", label="Keep saga's"),
    Choice(value="pack", label="Take pack's"),
)


def _told(
    held: Collection[Holding],
    viewer: Viewer,
    catalog: Catalog,
    says: Callable[[Holding], str] = has_what,
) -> tuple[str, ...]:
    return told_of(held, catalog, lambda who: as_read_by(viewer, who), says)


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
    header_facts: tuple[Fact, ...]
    summary: Summary
    sources: tuple[SourceView, ...]
    #: The same, as a section lists them.
    listed: SectionView
    #: Whether the viewer may bring a Content pack in.
    may_add: bool
    #: The House rules of all of them, and the same as a section lists them.
    rules: tuple[HouseRuleView, ...]
    listed_rules: SectionView
    #: The magical traditions of the books and of them all, and the same as a
    #: section lists them.
    traditions: tuple[TraditionView, ...]
    listed_traditions: SectionView
    #: Every spell in play in the saga (shipped books and in-play Saga sources).
    listed_spells: SectionView


def saga_content_view(
    saga: SagaReads, viewer: Viewer, catalog: Catalog
) -> SagaContentView:
    with saga.snapshot():
        info, own = saga.info(), saga.saga_sources()
        characters = readable(saga, Character, viewer)
        panel = date_panel(saga, viewer)
    people = characters_by_name(characters, viewer, {each.id for each in characters})
    seen = [each.character for each in people]
    # A storyguide's seat reads them all. Only the saga's own computer changes them.
    runs = viewer == DESKTOP
    held = {source.id: holders(seen, source, catalog) for source in own}
    sources = tuple(_source(source, held[source.id], catalog, runs) for source in own)
    rules = house_rules(own, held, catalog, runs)
    traditions, listed = saga_traditions(info, own, people, catalog, runs)
    listed_spells = saga_spells(own, catalog, runs)
    own_spells = sum(1 for rule in rules if rule.kind == "spell")
    subtitle = f"What {info.name}'s pickers offer"
    now = season_of(info.date)
    return SagaContentView(
        saga_name=info.name,
        season=now.season,
        year=now.year,
        panel=panel,
        book_codes=catalog.codes,
        medallions=info.medallions,
        subtitle=subtitle,
        header_facts=(
            Fact(label="House Rules", value=str(len(rules))),
            Fact(label="The Saga's Spells", value=str(own_spells)),
        ),
        summary=Summary(
            title="Saga Content",
            subtitle=subtitle,
            facts=(
                Fact(label="Saga Sources", value=str(len(own))),
                Fact(label="Traditions", value=how_many_play(traditions)),
                Fact(label="House Rules", value=str(len(rules))),
            ),
        ),
        sources=sources,
        listed=SectionView(
            key=SOURCES,
            title=f"Saga Sources ({in_play(own, catalog)})",
            columns=("Title",),
            entries=tuple(source.entry for source in sources),
            empty="No Saga sources yet.",
            acts=(Act(label="New Source", form=NewSourceForm()),) if runs else (),
            entry_acts=("Edit", "Remove") if runs and own else (),
        ),
        may_add=runs,
        rules=rules,
        listed_rules=listed_rules(
            rules,
            runs,
            may_move=runs
            and len(own) >= 2
            and any(is_house_rule(e) for s in own for e in s.entries),
        ),
        traditions=traditions,
        listed_traditions=listed,
        listed_spells=listed_spells,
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
            mend = "Import a mended copy of the pack to put it back in play."
            parts.append(Passage(lead=mend))
    holding = (
        Passage(title="Holds", lines=tuple(map(_line, source.entries)))
        if source.entries
        else Passage(lead=f"{NO_RULES}.")
    )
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
    acts = (
        Act(label="Edit", form=EditSourceForm(source_id=source.id)),
        Act(
            label="Remove",
            form=RemoveSourceForm(source_id=source.id),
            intent="take_off",
        ),
    )
    switch = SwitchSourceForm(source_id=source.id, in_play=not playing)
    return SourceView(
        entry=Entry(
            key=source.id,
            cells=(source.title,),
            details=Summary(title=source.title, subtitle=OWN, passages=tuple(parts)),
            acts=acts if runs else (),
        ),
        abbreviation=source.abbreviation,
        title=source.title,
        subtitle=OWN,
        in_play=playing,
        problem=UNFIT if problem else "",
        holds=_tally(source.entries) or NO_RULES,
        still_held=f"Still held by {people}" if held and not playing else "",
        switch=Act(label="Disabled" if playing else "In play", form=switch)
        if runs
        else None,
    )


def _line(entry: SourceEntry) -> str:
    return ": ".join(titled(entry))


def _tally(entries: Sequence[SourceEntry]) -> str:
    """As "2 Virtues & Flaws, 1 Ability", in the order they come."""
    return ", ".join(_by_kind(titled(entry)[0] for entry in entries))


def _by_kind(named: Iterable[str]) -> list[str]:
    """How many of each kind, Virtues and Flaws together if there are both."""
    kinds = Counter(named)
    if (virtues := kinds["Virtue"]) and (flaws := kinds["Flaw"]):
        said = [f"{virtues + flaws} Virtues & Flaws"]
        del kinds["Virtue"], kinds["Flaw"]
    else:
        said = []
    for kind, many in kinds.items():
        if many > 1 and kind.endswith("y") and not kind.endswith(("ay", "ey")):
            said.append(f"{many} {kind.removesuffix('y')}ies")
        elif many:
            said.append(count(many, kind))
    return said


def _is_event(entry: SourceEntry) -> bool:
    return titled(entry)[0] == "Event"


def _counted(entries: Sequence[SourceEntry]) -> str:
    """How many a message says there are. Events are never called House rules,
    so where there are any, they are counted first and each other kind as
    itself."""
    others = [titled(entry)[0] for entry in entries if not _is_event(entry)]
    if len(others) == len(entries):
        return count(len(entries), "House rule")
    events = count(len(entries) - len(others), "event")
    *most, last = (events, *_by_kind(others))
    return f"{', '.join(most)} and {last}" if most else last


def _noun(entries: Sequence[SourceEntry], otherwise: str) -> str:
    """What a message calls `entries` without counting them: `otherwise` of
    those that are not events."""
    events = sum(map(_is_event, entries))
    if not events:
        return otherwise
    return "events" if events == len(entries) else "events and House rules"


def naming(
    title: str,
    confirm: str,
    sources: tuple[SagaSource, ...],
    build: Callable[[str, str], Command],
    *,
    editing: SagaSource | None = None,
    named: tuple[str, str] = ("", ""),
    says: str = "",
    passages: tuple[Passage, ...] = (),
) -> FormRequest:
    """A form that asks for the abbreviation and title a source beside
    `sources` goes by, starting from those `editing` has, or else from `named`.
    `build` makes the change from them."""
    if editing is not None:
        named = editing.abbreviation, editing.title
    abbreviated, titled_now = named
    questions = (
        Question(
            key="abbreviation",
            label="Abbreviation",
            kind="text",
            now=abbreviated,
            example="e.g. HR",
            note="What its entries cite, as books are cited (DE, HoH:TL...).",
        ),
        Question(
            key="title",
            label="Title",
            kind="text",
            now=titled_now,
            example="e.g. Our house rules",
        ),
    )

    def asks(given: Mapping[str, Answer]) -> Asked:
        # One not given yet is not wrong yet.
        said = given.get("abbreviation", abbreviated or None)
        abbr = "" if said is None else str(said)
        wrong = "" if said is None else abbreviation_problem(abbr, sources, editing)
        if not wrong and (said is not None or "title" in given):
            titled_as = str(given.get("title", titled_now))
            wrong = title_problem(titled_as, abbr, sources, editing)
        return Asked(
            questions=questions,
            says=says,
            passages=passages,
            problem=f"✘ {wrong}" if wrong else "",
        )

    return FormRequest(
        title=title,
        asks=asks,
        build=lambda answers: build(
            str(answers["abbreviation"]), str(answers["title"])
        ),
        confirm=confirm,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class NewSourceForm:
    """What a new source with no House rules yet is called."""

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        if viewer.role != "storyguide":
            return None
        return naming(
            "New Source",
            "Create",
            saga.saga_sources(),
            lambda abbreviation, title: AddEmptySource(
                actor=actor_for(viewer), abbreviation=abbreviation, title=title
            ),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class EditSourceForm:
    """What the source is to be called. One that can't be edited is refused at
    once, before anything is typed."""

    source_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        sources = saga.saga_sources()
        source = own_source(sources, viewer, self.source_id)
        if source is None:
            return None

        def edit(abbreviation: str, title: str) -> EditSource:
            return EditSource(
                actor=actor_for(viewer),
                source_id=source.id,
                instead_of=(source.abbreviation, source.title),
                abbreviation=abbreviation,
                title=title,
            )

        heading = f"Edit {source.title}"
        if problem_of(source, catalog):
            as_it_is = edit(source.abbreviation, source.title)
            return agreeing(heading, "", as_it_is, "Save")
        return naming(heading, "Save", sources, edit, editing=source)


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
            sources = saga.saga_sources()
            source = own_source(sources, viewer, self.source_id)
            if source is None:
                return None
            title, says = f"Put {source.title} in play", ""
            if not self.in_play:
                title = f"Disable {source.title}"
                held = holders(everyone(saga), source, catalog)
                # One another source uses is refused, so there is nothing to
                # agree to.
                if held and not users_of(source, sources, catalog):
                    title += "?"
                    says = (
                        f"{source.title} goes from In play to Disabled.\n\n"
                        "Characters with content from it\n"
                        "They keep it, marked out of play, and it has no effect "
                        "until the source is back in play.\n"
                        f"{bulleted(_told(held, viewer, catalog))}"
                    )
        command = SwitchSource(
            actor=actor_for(viewer), source_id=source.id, in_play=self.in_play
        )
        return agreeing(title, says, command, "Go ahead")


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveSourceForm:
    """Whether to take the source out of the saga. One in use is refused."""

    source_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            sources = saga.saga_sources()
            source = own_source(sources, viewer, self.source_id)
            if source is None:
                return None
            used = users_of(source, sources, catalog)
            in_use = used or holders(everyone(saga), source, catalog)
        title, says = f"Remove {source.title}", ""
        if not in_use:
            title += "?"
            many = len(source.entries)
            one = "event" if any(map(_is_event, source.entries)) else "House rule"
            what = (
                f"one {one} leaves"
                if many == 1
                else f"{_counted(source.entries)} leave"
            )
            says = (
                f"{source.title} and its {what} this saga. No character has any of "
                "them.\n\nThe Content pack it came from isn't touched."
                if many
                else f"{source.title} leaves this saga. It has no House rules."
            )
        command = RemoveSource(actor=actor_for(viewer), source_id=source.id)
        return agreeing(title, says, command, "Remove")


@dataclass(frozen=True, slots=True, kw_only=True)
class PackForm:
    """A Content pack that has been read, to be copied into the saga: as a new
    source, or in place of the one it brought before."""

    #: What its entries' ids start with in this saga.
    name: str
    entries: tuple[SourceEntry, ...]
    #: Of one read from a file: the lasting id of the source it is a copy of,
    #: and the abbreviation and title it goes by there.
    lasting_id: str = ""
    abbreviation: str = ""
    title: str = ""
    #: Each other source it uses.
    uses: tuple[UsedSource, ...] = ()

    def replacing(self, source: SagaSource, held: list[Holding]) -> Replacement:
        """What this copy makes of `source`, which an earlier one brought."""
        copies, same = copies_held(held), bool(self.lasting_id)
        return replacement(source, self.entries, copies, same_source=same)

    def brought(self, source: SagaSource) -> bool:
        """Whether `source` is what an earlier copy of this pack brought. A
        folder has only a name to go by."""
        if self.lasting_id:
            return source.id == self.lasting_id
        return source.prefix == self.name

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        if viewer.role != "storyguide":
            return None
        with saga.snapshot():
            sources = saga.saga_sources()
            for source in sources:
                if self.brought(source):
                    if source.prefix != self.name:
                        return None  # its ids were written for another prefix
                    return self._instead_of(source, saga, viewer, catalog)
        return self._as_new(sources, viewer)

    def _as_new(self, sources: tuple[SagaSource, ...], viewer: Viewer) -> FormRequest:
        def add(abbreviation: str, title: str) -> AddSource:
            called = title.strip() or abbreviation.strip()
            return AddSource(
                actor=actor_for(viewer),
                prefix=self.name,
                abbreviation=abbreviation,
                title=title,
                entries=tuple(
                    with_book(entry, self.title, called) if self.title else entry
                    for entry in self.entries
                ),
                lasting_id=self.lasting_id,
                uses=self.uses,
            )

        return naming(
            "Import Pack",
            "Import",
            sources,
            add,
            named=(self.abbreviation, self.title),
            says=(
                "The saga keeps its own copy, in play.\n\n"
                f"Adds {_counted(self.entries)}\n"
                f"{bulleted([*map(_line, self.entries)])}"
            ),
        )

    def _replace_command(
        self,
        source: SagaSource,
        viewer: Viewer,
        choices: tuple[tuple[str, ConflictChoice], ...] = (),
    ) -> ReplaceSource:
        return ReplaceSource(
            actor=actor_for(viewer),
            source_id=source.id,
            instead_of=SourceSnapshot.of(source),
            entries=self.entries,
            choices=choices,
            same_source=bool(self.lasting_id),
            uses=self.uses,
        )

    def _instead_of(
        self, source: SagaSource, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest:
        held = holders(everyone(saga), source, catalog)
        now = self.replacing(source, held)
        passages = _change_passages(now, held, viewer, catalog)
        either = (*source.entries, *self.entries)
        if not now.conflicts:
            intro = (
                f"This saga already has {source.title}. Untouched "
                f"{_noun(either, 'House rules')} take the pack's updates; your edits "
                "stay."
            )
            command = self._replace_command(source, viewer)
            return FormRequest(
                title=f"Replace {source.title}?",
                asks=lambda _: Asked(questions=(), says=intro, passages=passages),
                build=lambda _: command,
                confirm="Replace",
            )
        questions = tuple(
            _conflict_question(conflict, held, viewer, catalog)
            for conflict in now.conflicts
        )
        intro = (
            f"This saga already has {source.title}. Choose what to keep where both "
            f"changed; untouched {_noun(either, 'rules')} take the pack's updates."
        )

        def build(answers: Mapping[str, Answer]) -> Command:
            picks: tuple[tuple[str, ConflictChoice], ...] = tuple(
                (
                    conflict.saga.id,
                    cast(
                        "ConflictChoice",
                        str(answers[f"{CONFLICT_KEY}{conflict.saga.id}"]),
                    ),
                )
                for conflict in now.conflicts
            )
            return self._replace_command(source, viewer, picks)

        return FormRequest(
            title=f"Replace {source.title}?",
            asks=lambda _: Asked(questions=questions, says=intro, passages=passages),
            build=build,
            confirm="Replace",
        )


def _holders_of(
    entry: SourceEntry, held: list[Holding], viewer: Viewer, catalog: Catalog
) -> tuple[str, ...]:
    having = [(who, (entry,)) for who, entries in held if entry in entries]
    return _told(having, viewer, catalog, holder)


def _conflict_question(
    conflict: Conflict, held: list[Holding], viewer: Viewer, catalog: Catalog
) -> Question:
    names = _holders_of(conflict.saga, held, viewer, catalog)
    return Question(
        key=f"{CONFLICT_KEY}{conflict.saga.id}",
        label=_line(conflict.saga),
        kind="pick",
        now="saga",
        choices=CONFLICT_OPTIONS,
        note=f"Held by {', '.join(names)}" if names else "",
    )


def _change_passages(
    now: Replacement, held: list[Holding], viewer: Viewer, catalog: Catalog
) -> tuple[Passage, ...]:
    def line(entry: SourceEntry) -> str:
        names = _holders_of(entry, held, viewer, catalog)
        return f"{_line(entry)} (held by {', '.join(names)})" if names else _line(entry)

    was = {entry.id: entry for _, entries in held for entry in entries}
    passages: list[Passage] = []
    if now.conflicts:
        conflict_lines: list[str] = []
        for conflict in now.conflicts:
            conflict_lines.append(f"• {line(conflict.saga)}")
            for diff in conflict.diffs:
                conflict_lines.append(
                    f"  • {diff.field} — saga: {diff.saga} · pack: {diff.pack}"
                )
        passages.append(
            Passage(
                title="Conflicts",
                lead=" (edited in this saga and changed in the pack):",
                lines=tuple(conflict_lines),
            )
        )
    sections = (
        ("Updated", "", tuple(was.get(e.id, e) for e in now.updated)),
        ("New", "", now.added),
        ("Kept as edited in this saga", "", now.kept_edited),
        ("Already matches pack", "", now.matched),
        ("Stayed deleted", "", now.stayed_deleted),
        ("Gone from pack", " (stays in this saga as your own):", now.gone_from_pack),
    )
    shown = [(t, lead, es) for t, lead, es in sections if es]
    most = MOST_LINES // max(len(shown), 1)
    for title, lead, entries in shown:
        lines = tuple(bulleted([*map(line, entries)], most).splitlines())
        passages.append(Passage(title=title, lead=lead, lines=lines))
    return tuple(passages)


def bring_in(
    path: Path,
    saga: SagaReads,
    viewer: Viewer,
    played_by: Callable[[], Catalog],
    read: Callable[[Path], ReadPack | SharedPack] = read_pack,
) -> Act | Told:
    """Adding the Content pack at `path`, which is `read` once as a folder or, by
    `read_pack_file`, as a file, or why it can't be brought into the saga. `played_by` gives the saga's
    catalog, and is asked only in the snapshot the pack is checked in: a folder
    may be slow to read, and no snapshot is held open for it."""
    where = path.name or str(path)
    if viewer.role != "storyguide":
        return _not_added(where, "Only a storyguide may bring one in.")
    try:
        pack = read(path)
        with saga.snapshot():
            sources, catalog = saga.saga_sources(), played_by()
            form = (
                _as_here(pack, sources, catalog)
                if isinstance(pack, SharedPack)
                else PackForm(name=pack.info.name, entries=source_entries(pack))
            )
            why = _nothing_to_add(form, saga, viewer, catalog)
    except CatalogError as error:
        return _not_added(where, str(error))
    if why:
        return _not_added(where, why)
    return Act(label="Import Pack", form=form)


def _as_here(
    shared: SharedPack, sources: tuple[SagaSource, ...], catalog: Catalog
) -> PackForm:
    """The file as this saga takes it: its ids under the prefix of the source it
    is a copy of, or under one no other source has. CatalogError if it uses a
    source it doesn't name or the saga doesn't have."""
    copy = next((each for each in sources if each.id == shared.id), None)
    taken = {source.prefix for source in sources} | catalog.packs.keys()
    name = shared.pack.info.name
    prefix = copy.prefix if copy else untaken(name, taken, MAX_PACK_NAME_LENGTH)
    needed = {need.id for need in shared.needs}
    return PackForm(
        name=prefix,
        entries=entries_in_saga(shared, prefix, sources, catalog),
        lasting_id=shared.id,
        abbreviation=shared.abbreviation,
        title=shared.title,
        uses=tuple(UsedSource.of(each) for each in sources if each.id in needed),
    )


def _coming(prefix: str, entries: tuple[SourceEntry, ...]) -> SagaSource:
    """A pack as the source it would be. No source a saga has is without an id,
    so it is never taken for one of them."""
    return SagaSource(
        id="",
        prefix=prefix,
        title=prefix,
        abbreviation=prefix,
        in_play=True,
        entries=entries,
    )


def _not_added(name: str, why: str) -> Told:
    words = f"{name} wasn't added, and nothing has changed.\n\n{why}"
    return Told(title=NOT_IMPORTED, words=words)


def _nothing_to_add(
    form: PackForm,
    saga: SagaReads,
    viewer: Viewer,
    catalog: Catalog,
) -> str:
    """Why the pack isn't to be asked about: the saga can't be played by its
    entries beside what it has, they don't fit what a character has, or they
    would change nothing."""
    already = ""
    entries = form.entries
    coming = _coming(form.name, entries)
    others: list[SagaSource] = []
    matched_source = False
    has_conflicts = False
    for source in saga.saga_sources():
        if not form.brought(source):
            others.append(source)
            continue
        matched_source = True
        held = holders(everyone(saga), source, catalog)
        now = form.replacing(source, held)
        if why := collision_message(source, now.collisions):
            return why
        if why := unfit_message(_told(unfit_holdings(now, held), viewer, catalog)):
            return why
        has_conflicts = bool(now.conflicts)
        coming = replace(source, entries=now.entries)
        changed = bool(
            now.updated
            or now.added
            or now.conflicts
            or now.gone_from_pack
            or now.matched
            or now.entries != source.entries
        )
        if not changed:
            already = "The saga already has this copy of it."
            if now.stayed_deleted:
                already = (
                    "It would change nothing. Stayed deleted:\n"
                    f"{bulleted([*map(_line, now.stayed_deleted)])}"
                )
    if not matched_source and not entries:
        return "It holds no House rules."
    if has_conflicts:
        return ""
    return problem_beside(coming, others, catalog) or already
