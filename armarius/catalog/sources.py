"""The catalog of one saga: the books, with the sources of its own that are in
play added on top.

Building it is a plain function that returns a new immutable `Catalog`, so the
desktop and the single writer read one or the other whole, never one half
changed.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, cast

from ..records import (
    Chosen,
    Kept,
    NonBlankText,
    SagaSource,
    SourceEntry,
    check_catalog_id,
    parse_catalog_id,
)
from .contents import Catalog, OutOfPlay, PackInfo
from .effects import Answer
from .entries import MagicalTradition
from .field_roles import FIELD_ROLES
from .loader import CatalogBuild
from .pack_file import (
    NeededSource,
    SharedPack,
    pack_file_text,
    shared_pack,
    shortened,
)
from .pack_merge import entry_fields, titled
from .packs import PACK_FORMAT_VERSION, ReadPack
from .reading import CatalogError, map_citations, parse_entry
from .references import REFERENCE_CHECKS, virtues_given
from .shapes import BOOK_CODES, BOOK_TITLES, Authored, CatalogEntry
from .virtues import entry_ids_in, ids_chosen

Labelled = tuple[str, CatalogEntry]
#: An entry by its id, if anything says what it is.
Known = Callable[[str], CatalogEntry | None]


@dataclass(frozen=True, slots=True)
class _Read:
    """A source's entries as this version reads them, and why if it can't."""

    entries: tuple[Labelled, ...]
    problem: str


def source_entries(pack: ReadPack) -> tuple[SourceEntry, ...]:
    """The entries of a pack as a saga keeps them. CatalogError, naming the
    file, if one isn't an entry, or isn't the pack's own."""
    build = CatalogBuild.from_base(None)
    build.add_pack(pack.info, pack.entries())
    return tuple(
        SourceEntry(id=raw["id"], entry=text, delivered=text)
        for file in pack.files
        for raw in _raw_entries(file.text, file.label)
        for text in (json.dumps(raw, ensure_ascii=False, allow_nan=False),)
    )


def entries_in_saga(
    shared: SharedPack, prefix: str, sources: Iterable[SagaSource], catalog: Catalog
) -> tuple[SourceEntry, ...]:
    """The entries of a Content pack file for a source of this saga whose ids
    start with `prefix`. Those of each source it needs are named as they are
    here, found among `sources` by its lasting id, and `catalog` says what the
    books' are. CatalogError if the saga lacks one, naming it, or if an entry
    names one of a source that the file doesn't say it needs, which here could
    be anyone's."""
    here = {source.id: source for source in sources}
    prefixes = {shared.pack.info.name: prefix}
    for need in shared.needs:
        if need.id not in here:
            raise CatalogError(
                f"It uses entries from {shortened(need.title)}, which this saga "
                "doesn't have. Import that source first."
            )
        prefixes[need.name] = here[need.id].prefix
    coming = {kept.id: kept for kept in source_entries(shared.pack)}
    own = {entry_id: entry_of(kept) for entry_id, kept in coming.items()}
    needed = {need.id: _read(here[need.id]) for need in shared.needs}
    theirs = _known_by(catalog, needed)

    def known(entry_id: str) -> CatalogEntry | None:
        name, _, slug = entry_id.rpartition(":")
        return own.get(entry_id) or theirs(
            f"{prefixes[name]}:{slug}" if name in prefixes else entry_id
        )

    names = _Names(prefixes, known)
    return tuple(
        SourceEntry(id=raw["id"], entry=text, delivered=text)
        for entry_id, kept in coming.items()
        for raw in (names.of_entry(json.loads(kept.entry), own[entry_id]),)
        for text in (json.dumps(raw, ensure_ascii=False, allow_nan=False),)
    )


@dataclass(frozen=True, slots=True)
class _Names:
    """How a pack's ids are written in this saga: each with its prefix here."""

    prefixes: Mapping[str, str]
    #: What an id is, as the pack writes it.
    known: Known

    def of_entry(self, raw: dict[str, Any], entry: CatalogEntry) -> dict[str, Any]:
        """`raw`, the JSON that reads as `entry`, with each id as it is here."""
        return {**self._within(raw, entry, entry), "id": self._id(raw["id"])}

    def _within(
        self, raw: dict[str, Any], shape: Authored | Kept, asker: CatalogEntry | None
    ) -> dict[str, Any]:
        """`raw`, which reads as `shape`, where `asker` has the blanks it
        answers. What `FIELD_ROLES` doesn't call an id is the author's words,
        and so is an answer to a blank that asks for words."""
        roles = FIELD_ROLES[type(shape)]
        words = isinstance(shape, Answer | Chosen) and not entry_ids_in(
            (Answer(blank=raw["blank"], value=raw["value"]),), asker
        )
        # What is chosen of an entry fills that entry's blanks, not the asker's.
        of_another = {"choices": raw.get("id"), "if_chosen": raw.get("entry")}
        now = dict(raw)
        for key, each in raw.items():
            if roles.get(key) == "entry_id" and not words:
                now[key] = self._ids(each)
            elif roles.get(key) == "nested":
                other = of_another.get(key)
                has_blanks = self.known(other) if isinstance(other, str) else asker
                now[key] = self._nested(each, getattr(shape, key), has_blanks)
        return now

    def _nested(self, raw: Any, shape: Any, asker: CatalogEntry | None) -> Any:
        if isinstance(raw, list):
            parts = zip(cast("list[object]", raw), shape, strict=True)
            return [self._nested(each, part, asker) for each, part in parts]
        if not isinstance(raw, dict):
            return raw
        return self._within(cast("dict[str, Any]", raw), shape, asker)

    def _ids(self, raw: Any) -> Any:
        if isinstance(raw, list):
            return [self._ids(each) for each in cast("list[object]", raw)]
        return self._id(raw) if isinstance(raw, str) else raw

    def _id(self, written: str) -> str:
        try:
            named = parse_catalog_id(written)
        except ValueError:
            return written
        if named.prefix is None:
            return written
        if named.prefix not in self.prefixes:
            raise CatalogError("It uses entries from a source it doesn't name.")
        try:
            return check_catalog_id(
                f"{self.prefixes[named.prefix]}:{named.name}", "entry id"
            )
        except ValueError as error:
            raise CatalogError(str(error)) from None


def text_to_share(
    source: SagaSource, others: Sequence[SagaSource], catalog: Catalog
) -> str:
    """`source` as the text of a Content pack file that a saga with the sources
    it uses can take in. CatalogError if there can be none."""
    needs = [
        NeededSource(id=each.id, name=each.prefix, title=each.title)
        for each in used_by(source, others, catalog)
    ]
    text = pack_file_text(source, needs)
    shared = shared_pack(text, source.title)
    try:
        entries_in_saga(shared, source.prefix, others, catalog)
    except CatalogError:
        raise CatalogError(
            "It uses entries from a source this saga no longer has."
        ) from None
    return text


def _raw_entries(text: str, label: str) -> list[dict[str, Any]]:
    try:
        return cast("dict[str, list[dict[str, Any]]]", json.loads(text))["entries"]
    except ValueError, RecursionError:
        raise CatalogError(f"{label}: isn't JSON a saga can keep.") from None


def saga_catalog(books: Catalog, sources: Sequence[SagaSource]) -> Catalog:
    """`books` with each source that is in play and passes the checks a pack's
    file does. One that doesn't pass is out of play with its reason, as are its
    dependants, and the rest of the saga reads on without it."""
    if not sources:
        return books
    read = {source.id: _read(source, books.book_codes) for source in sources}
    playing = [s for s in sources if s.in_play and not read[s.id].problem]
    known = _known_by(books, read)
    waiting = {
        source.id: _waits_for(source, sources, playing, read, known)
        for source in playing
    }
    playing = [source for source in playing if not waiting[source.id]]
    try:
        catalog, broken = _with(books, playing, read), dict[str, str]()
    except CatalogError:
        catalog, broken = _all_that_pass(books, playing, read, known)
    broken |= {i: why for i, why in waiting.items() if why}
    out = tuple(
        OutOfPlay(
            source_id=source.id,
            prefix=source.prefix,
            title=source.title,
            entries={entry.id: entry for _, entry in read[source.id].entries},
            problem=read[source.id].problem or broken.get(source.id, ""),
        )
        for source in sources
        if source.prefix not in catalog.packs
    )
    return replace(
        catalog,
        out_of_play=out,
        book_codes=_book_codes(books, sources, catalog.packs),
        pack_codes=_pack_codes(sources),
    )


def _book_codes(
    books: Catalog,
    sources: Sequence[SagaSource],
    in_play_prefixes: Collection[str],
) -> Mapping[str, str]:
    """Shipped book codes plus each Saga source's title mapped to its
    abbreviation. In-play sources override out-of-play ones, and shipped book
    codes are never overwritten."""
    out = (source for source in sources if source.prefix not in in_play_prefixes)
    playing = (source for source in sources if source.prefix in in_play_prefixes)
    codes = {
        source.title: abbr
        for source in (*out, *playing)
        if (abbr := source.abbreviation.strip())
    }
    return codes | dict(books.book_codes)


def _pack_codes(sources: Sequence[SagaSource]) -> Mapping[str, str]:
    """Each Saga source's unique prefix mapped to its abbreviation (empty if
    none, so a missing abbreviation never falls through to another source)."""
    return {source.prefix: source.abbreviation.strip() for source in sources}


def problem_if_played(
    source: SagaSource, others: Iterable[SagaSource], books: Catalog
) -> str:
    """Why `source` couldn't be in play beside those of `others` that are, and
    those it uses, or nothing if it could."""
    others = tuple(others)
    read = {each.id: _read(each) for each in (*others, source)}
    used = _with_what_it_uses(source, others, read, _known_by(books, read))
    beside = [replace(o, in_play=True) for o in others if o.in_play or o in used]
    tried = saga_catalog(books, [*beside, replace(source, in_play=True)])
    return next(
        (out.problem for out in tried.out_of_play if out.source_id == source.id), ""
    )


def _known_by(books: Catalog, read: Mapping[str, _Read]) -> Known:
    """What each id is, in the books or in any source that was `read`."""
    own = {entry.id: entry for each in read.values() for _, entry in each.entries}
    return lambda entry_id: own.get(entry_id) or books.known(entry_id)


def _with(
    books: Catalog, sources: Iterable[SagaSource], read: Mapping[str, _Read]
) -> Catalog:
    build = CatalogBuild.from_base(books)
    for source in sources:
        info = PackInfo(name=source.prefix, format_version=PACK_FORMAT_VERSION)
        build.add_pack(info, read[source.id].entries)
    return build.finish(books)


def _all_that_pass(
    books: Catalog,
    playing: Sequence[SagaSource],
    read: Mapping[str, _Read],
    known: Known,
) -> tuple[Catalog, dict[str, str]]:
    """The most of `playing` that pass together, the first added kept first,
    and why each of the others doesn't. Sources that use one another are tried
    at once, and one that failed again after another is kept: what it lacked,
    such as a state, may not say which source it is of."""
    kept: list[SagaSource] = []
    catalog, broken = books, dict[str, str]()
    trying = True
    while trying:
        trying = False
        for source in playing:
            if source in kept:
                continue
            group = _with_what_it_uses(source, playing, read, known)
            tried = [each for each in playing if each in kept or each in group]
            try:
                catalog = _with(books, tried, read)
            except CatalogError as error:
                broken[source.id] = str(error)
            else:
                trying, kept = bool(broken), tried
    ids = {source.id for source in kept}
    return catalog, {i: why for i, why in broken.items() if i not in ids}


def _waits_for(
    source: SagaSource,
    sources: Sequence[SagaSource],
    playing: Sequence[SagaSource],
    read: Mapping[str, _Read],
    known: Known,
) -> str:
    """What to say of `source` if one it uses, or one that does, is out of play."""
    for used in _with_what_it_uses(source, sources, read, known):
        if used not in playing:
            return f"It uses entries from {used.title}, which is out of play."
    return ""


def _with_what_it_uses(
    source: SagaSource,
    among: Sequence[SagaSource],
    read: Mapping[str, _Read],
    known: Known,
) -> list[SagaSource]:
    group = [source]
    for each in group:  # It grows as what each of them uses is found.
        used = _prefixes_used((entry for _, entry in read[each.id].entries), known)
        group += [s for s in among if s.prefix in used and s not in group]
    return group


def _ids_used(entries: Iterable[CatalogEntry], known: Known) -> set[str]:
    """Every id the entries name, what they give or offer included."""
    ids: set[str] = set()
    for entry in entries:
        for check in REFERENCE_CHECKS:
            for ref in check(entry):
                ids.add(ref.target_id)
                if ref.answer:
                    ids.update(entry_ids_in((ref.answer,), known(ref.target_id)))
        for _, given in virtues_given(entry):
            ids.update(ids_chosen(given, known(given.id)))
        if isinstance(entry, MagicalTradition):
            for ref in entry.suggested:
                ids.update(ids_chosen(ref, known(ref.id)))
    return ids


def _prefixes_used(entries: Iterable[CatalogEntry], known: Known) -> set[str]:
    used = _ids_used(entries, known)
    return {each.partition(":")[0] for each in used if ":" in each}


def entry_of(kept: SourceEntry) -> CatalogEntry:
    """`kept` as this version reads it. CatalogError if it can't."""
    label = ": ".join(titled(kept))
    entry = parse_entry(kept.entry, label)
    if entry.id != kept.id:
        raise CatalogError(f"{label}: isn't the entry it was saved as.")
    return entry


def entry_references(
    sources: Collection[SagaSource], catalog: Catalog
) -> tuple[dict[str, list[SourceEntry]], set[str]]:
    """In one pass over `sources`, return `(used_by_target, self_refs)` where
    `used_by_target[target_id]` lists other entries naming `target_id` (even
    unreadable ones via raw JSON strings) and `self_refs` holds ids of entries
    that reference themselves."""
    read = {source.id: _read_cached(source, catalog) for source in sources}
    known = _known_by(catalog, read)
    by_id = {kept.id: kept for source in sources for kept in source.entries}
    used_by: dict[str, list[SourceEntry]] = {}
    self_refs: set[str] = set()
    for source in sources:
        readable = {entry.id: entry for _, entry in read[source.id].entries}
        for kept in source.entries:
            parsed = readable.get(kept.id)
            if parsed is not None:
                refs = _ids_used((parsed,), known)
                if kept.id in refs:
                    self_refs.add(kept.id)
                for target in refs:
                    if target != kept.id and target in by_id:
                        used_by.setdefault(target, []).append(kept)
            else:
                for token in set(_words_in(entry_fields(kept.entry))):
                    if token != kept.id and token in by_id:
                        used_by.setdefault(token, []).append(kept)
    return used_by, self_refs


def entries_using(
    entry_id: str, sources: Collection[SagaSource], catalog: Catalog
) -> tuple[SourceEntry, ...]:
    """The other entries of `sources`, in play or not, that name `entry_id`. One
    that can't be read does if any words in it are that id."""
    used_by, _ = entry_references(sources, catalog)
    return tuple(used_by.get(entry_id, ()))


def _read_cached(source: SagaSource, catalog: Catalog) -> _Read:
    if source.prefix in catalog.packs:
        entries: list[Labelled] = []
        for kept in source.entries:
            loaded = catalog.entries.get(kept.id)
            if loaded is not None:
                entries.append((": ".join(titled(kept)), loaded))
            else:
                return _read(source)
        return _Read(tuple(entries), "")
    return _read(source)


def _words_in(value: object) -> Iterator[str]:
    """Every text in what an entry's JSON says, however deep."""
    waiting = [value]
    while waiting:
        each = waiting.pop()
        if isinstance(each, str):
            yield each
        elif isinstance(each, dict):
            waiting += cast("dict[str, object]", each).values()
        elif isinstance(each, list):
            waiting += cast("list[object]", each)


def users_of(
    source: SagaSource, sources: Iterable[SagaSource], catalog: Catalog
) -> list[SagaSource]:
    """Those of `sources` with an entry that names one of `source`'s, and that
    `catalog` has in play. One that doesn't pass the checks isn't."""
    playing = (each for each in sources if each.prefix in catalog.packs)
    return [each for each in playing if used_by(each, [source], catalog)]


def used_by(
    source: SagaSource, sources: Iterable[SagaSource], catalog: Catalog
) -> list[SagaSource]:
    """Those of `sources` with an entry that one of `source`'s names, where
    `catalog` says what the rest of the saga's entries are."""
    read = _read(source)
    known = _known_by(catalog, {source.id: read})
    used = _prefixes_used((entry for _, entry in read.entries), known)
    return [each for each in sources if each.id != source.id and each.prefix in used]


def _read(source: SagaSource, shipped_books: Mapping[str, str] = BOOK_CODES) -> _Read:
    entries: list[Labelled] = []
    problems: list[str] = []
    for kept in source.entries:
        label = ": ".join(titled(kept))
        try:
            entry = map_citations(
                entry_of(kept),
                lambda c: (
                    replace(c, pack=source.prefix) if c.book not in shipped_books else c
                ),
            )
            entries.append((label, entry))
        except CatalogError as error:
            problems.append(str(error))
    return _Read(tuple(entries), "\n".join(problems))


def abbreviation_problem(
    abbreviation: str,
    sources: tuple[SagaSource, ...],
    editing: SagaSource | None = None,
) -> str:
    """Why a new source, or `editing`, can't be cited by `abbreviation`, or
    nothing if it can. One already cited by it may stay so."""
    if editing is not None and abbreviation.strip() == editing.abbreviation:
        return ""
    try:
        asked = NonBlankText(abbreviation)
    except ValueError:
        return "Give the source an abbreviation."
    if ";" in asked.text:
        return "An abbreviation can't contain ';'."
    if asked in {NonBlankText(code) for code in BOOK_CODES.values()}:
        return f"{asked.text} is already a book's abbreviation."
    if asked in {NonBlankText(s.abbreviation) for s in sources if s != editing}:
        return f"The saga already has a source called {asked.text}."
    return ""


def title_problem(
    title: str,
    abbreviation: str,
    sources: tuple[SagaSource, ...],
    editing: SagaSource | None = None,
) -> str:
    """Why a new source, or `editing`, can't use `title` (falling back to
    `abbreviation` when blank), or nothing if it can."""
    effective = title.strip() or abbreviation.strip()
    if not effective:
        return ""
    asked = NonBlankText(effective)
    shipped = {NonBlankText(name) for name in (*BOOK_CODES, *BOOK_TITLES.values())}
    if asked in shipped:
        return f"{asked.text} is already a book's title."
    if asked in {NonBlankText(s.title) for s in sources if s != editing}:
        return f"The saga already has a source titled {asked.text}."
    return ""


def problem_of(source: SagaSource, catalog: Catalog) -> str:
    """Why `source` doesn't pass this version's checks, or nothing if it does."""
    return next(
        (out.problem for out in catalog.out_of_play if out.source_id == source.id), ""
    )


def catalog_problem(
    now: Catalog,
    before: Catalog,
    sources: Iterable[SagaSource],
    changed: Collection[str],
) -> str:
    """Why `now` can't take the place of `before`, or nothing if it can: a
    source of those `changed`, or one that passed the checks `before`, is meant
    to be in play and doesn't pass. One that already didn't is no reason to
    refuse another."""
    already = {out.source_id for out in before.out_of_play if out.problem}
    meant = {source.id for source in sources if source.in_play}
    for out in now.out_of_play:
        if out.problem and out.source_id in changed and out.source_id in meant:
            return out.problem
    for out in now.out_of_play:
        if out.problem and out.source_id in meant - already:
            return f"{out.title} couldn't stay in play.\n\n{out.problem}"
    return ""


def lacking(source: SagaSource, sources: Iterable[SagaSource], catalog: Catalog) -> str:
    """Why `source` can't be in play if its entries need those of one of
    `sources` that is disabled, or nothing if they don't."""
    for used in used_by(source, sources, catalog):
        if not used.in_play:
            return (
                f"{source.title} can't be put in play while {used.title} is "
                f"disabled, because it uses entries from it.\n\nPut {used.title} in "
                "play first."
            )
    return ""


def problem_beside(
    source: SagaSource, others: Sequence[SagaSource], catalog: Catalog
) -> str:
    """Why the saga, now played by `catalog`, can't have `source` as it is given
    beside `others`, or nothing if it can. One that is disabled must be fit to
    be put in play too."""
    if source.in_play and (why := lacking(source, others, catalog)):
        return why
    every = (*others, source)
    books = catalog.without({each.prefix for each in every})
    if not source.in_play:
        return problem_if_played(source, others, books)
    return catalog_problem(saga_catalog(books, every), catalog, every, {source.id})
