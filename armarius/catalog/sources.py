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

from ..records import SagaSource, SourceEntry, TakenEntry
from .loader import (
    PACK_FORMAT_VERSION,
    REFERENCE_CHECKS,
    CatalogBuild,
    CatalogError,
    ReadPack,
    given_by,
    parse_entry,
    virtues_given,
)
from .models import (
    NAME_BLANK,
    Blank,
    Catalog,
    CatalogEntry,
    Choice,
    OpenSlot,
    OutOfPlay,
    PackInfo,
    PickOne,
    RequiredFlaw,
    VirtueOrFlaw,
    ids_chosen,
)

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


def _raw_entries(text: str, label: str) -> list[dict[str, Any]]:
    try:
        return cast("dict[str, list[dict[str, Any]]]", json.loads(text))["entries"]
    except ValueError, RecursionError:
        raise CatalogError(f"{label}: isn't JSON a saga can keep.") from None


def titled(entry: SourceEntry) -> tuple[str, str]:
    """The kind and the name `entry` is written with, whether or not this
    version can read the rest of it."""
    try:
        raw: object = json.loads(entry.entry)
    except ValueError, RecursionError:
        raw = None
    fields = cast("dict[str, object]", raw) if isinstance(raw, dict) else {}
    kind, name = fields.get("kind"), fields.get("name")
    return (
        kind.replace("_", " ").title() if isinstance(kind, str) else "Entry",
        NAME_BLANK.sub(r"\1", name) if isinstance(name, str) else entry.id,
    )


def saga_catalog(books: Catalog, sources: Sequence[SagaSource]) -> Catalog:
    """`books` with each source that is in play and passes the checks a pack's
    file does. One that doesn't pass is out of play with its reason, as are its
    dependants, and the rest of the saga reads on without it."""
    if not sources:
        return books
    read = {source.id: _read(source) for source in sources}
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
    return replace(catalog, out_of_play=out)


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
        ids |= {ref.target_id for check in REFERENCE_CHECKS for ref in check(entry)}
        for _, given in virtues_given(entry):
            ids.update(ids_chosen(given, known(given.id)))
    return ids


def _prefixes_used(entries: Iterable[CatalogEntry], known: Known) -> set[str]:
    used = _ids_used(entries, known)
    return {each.partition(":")[0] for each in used if ":" in each}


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


@dataclass(frozen=True, slots=True, kw_only=True)
class Replacement:
    """What a pack brought in again makes of the source it replaces."""

    added: tuple[SourceEntry, ...]
    changed: tuple[SourceEntry, ...]
    #: Gone from the pack, and staying as they were: held, or needed by one
    #: that is.
    kept: tuple[SourceEntry, ...]
    removed: tuple[SourceEntry, ...]
    #: Held, and another kind of entry now, asking for other choices or to be
    #: taken fewer times, so that what a character has no longer fits.
    unfit: tuple[SourceEntry, ...]
    #: The source's entries from then on.
    entries: tuple[SourceEntry, ...]


#: One character's copies of an entry, none for one that isn't taken as a copy.
Copies = tuple[TakenEntry, ...]


def replacement(
    source: SagaSource,
    delivered: Sequence[SourceEntry],
    held: Mapping[str, Collection[Copies]],
    catalog: Catalog,
) -> Replacement:
    """`source` with the entries now `delivered`, while the ids in `held` are on
    someone's sheet, each with the copies every character has of it. `catalog`
    is what the saga is played by."""
    was = {entry.id: entry for entry in source.entries}
    now = {entry.id: entry for entry in delivered}
    staying = _with_what_they_use(held, source, catalog).keys() - now.keys()
    kept = tuple(entry for entry in source.entries if entry.id in staying)
    changed = [e for e in delivered if e.id in was and not _alike(was[e.id], e)]
    return Replacement(
        added=tuple(entry for entry in delivered if entry.id not in was),
        changed=tuple(changed),
        kept=kept,
        removed=tuple(
            e for e in source.entries if e.id not in now and e.id not in staying
        ),
        unfit=tuple(
            e for e in changed if e.id in held and not _fits(was[e.id], e, held[e.id])
        ),
        entries=(*delivered, *kept),
    )


def _with_what_they_use(
    ids: Collection[str], source: SagaSource, catalog: Catalog
) -> dict[str, CatalogEntry | None]:
    """Those of `ids` that are `source`'s, and all else of it that they name."""
    read = _read(source)
    known = {entry.id: entry for _, entry in read.entries}
    any_known = _known_by(catalog, {source.id: read})
    found = {
        entry.id: known.get(entry.id) for entry in source.entries if entry.id in ids
    }
    waiting = [entry for entry in found.values() if entry is not None]
    while waiting:
        used = _ids_used(waiting, any_known)
        more = {i: known[i] for i in used if i in known.keys() - found}
        found |= more
        waiting = list(more.values())
    return found


def _alike(one: SourceEntry, other: SourceEntry) -> bool:
    return json.loads(one.entry) == json.loads(other.entry)


def _fits(was: SourceEntry, now: SourceEntry, held: Collection[Copies]) -> bool:
    """Whether what was chosen for a held entry still fits it, and each character
    may still have the copies they do."""
    if titled(was)[0] != titled(now)[0]:
        return False
    try:
        before, after = parse_entry(was.entry, ""), parse_entry(now.entry, "")
    except CatalogError:  # Nothing says what this version can't read asked for.
        return True
    if not _still_gives(after, before):
        return False
    if not (isinstance(before, VirtueOrFlaw) and isinstance(after, VirtueOrFlaw)):
        blanks = (set(NAME_BLANK.findall(each.name)) for each in (before, after))
        return next(blanks) == next(blanks)
    if after.choices_differ and not before.choices_differ:
        return False
    if after.own_realm not in (None, before.own_realm) or (
        _may_be_supernatural(before) != _may_be_supernatural(after)
    ):
        return False
    if any(_too_many(after, each) and not _too_many(before, each) for each in held):
        return False
    asked = {blank.name: blank for blank in after.asks}
    return asked.keys() == {blank.name for blank in before.asks} and all(
        _takes_what(asked[blank.name], blank) for blank in before.asks
    )


def _may_be_supernatural(entry: VirtueOrFlaw) -> bool:
    return "supernatural" in entry.all_categories


def _too_many(entry: VirtueOrFlaw, copies: Copies) -> bool:
    """Whether one character can't have all of `copies` of `entry`."""
    return any(not entry.has_room(copy, copies[:at]) for at, copy in enumerate(copies))


def _still_gives(now: CatalogEntry, was: CatalogEntry) -> bool:
    """Whether each choice among what `was` gives is one `now` gives too, and
    takes every answer it did."""
    after = {choice.key: choice for choice in _choices(now)}
    return all(_answers_still(after.get(each.key), each) for each in _choices(was))


def _choices(entry: CatalogEntry) -> Iterator[Choice]:
    for given in given_by(entry).values():
        yield from given.choices


def _answers_still(now: Choice | None, was: Choice) -> bool:
    if isinstance(now, PickOne) and isinstance(was, PickOne):
        return set(was.options) <= set(now.options)
    if isinstance(now, OpenSlot) and isinstance(was, OpenSlot):
        return replace(was, name=now.name, about=now.about) == now
    if isinstance(now, RequiredFlaw) and isinstance(was, RequiredFlaw):
        return replace(was, name=now.name) == now
    return False


def _takes_what(now: Blank, was: Blank) -> bool:
    """Whether every answer to `was` is still one to `now`."""
    return (
        now.kind == was.kind
        and set(was.ids) <= set(now.ids)
        and (not now.types or bool(was.types) and set(was.types) <= set(now.types))
    )


def _read(source: SagaSource) -> _Read:
    entries: list[Labelled] = []
    problems: list[str] = []
    for kept in source.entries:
        kind, name = titled(kept)
        label = f"{kind}: {name}"
        try:
            entry = parse_entry(kept.entry, label)
            if entry.id != kept.id:
                raise CatalogError(f"{label}: isn't the entry it was saved as.")
            entries.append((label, entry))
        except CatalogError as error:
            problems.append(str(error))
    return _Read(tuple(entries), "\n".join(problems))
