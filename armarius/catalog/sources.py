"""The catalog of one saga: the books, with the sources of its own that are in
play added on top.

Building it is a plain function that returns a new immutable `Catalog`, so the
desktop and the single writer read one or the other whole, never one half
changed.
"""

from __future__ import annotations

import json
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, cast

from ..records import SagaSource, SourceEntry, parse_catalog_id
from .loader import (
    PACK_FORMAT_VERSION,
    REFERENCE_CHECKS,
    CatalogBuild,
    CatalogError,
    ReadPack,
    parse_entry,
)
from .models import (
    NAME_BLANK,
    Blank,
    Catalog,
    CatalogEntry,
    Grants,
    OutOfPlay,
    PackInfo,
    VirtueOrFlaw,
)

Labelled = tuple[str, CatalogEntry]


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
    try:
        catalog, broken = _with(books, playing, read), dict[str, str]()
    except CatalogError:
        catalog, broken = _all_that_pass(books, playing, read)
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


def _with(
    books: Catalog, sources: Iterable[SagaSource], read: Mapping[str, _Read]
) -> Catalog:
    build = CatalogBuild.from_base(books)
    for source in sources:
        info = PackInfo(name=source.prefix, format_version=PACK_FORMAT_VERSION)
        build.add_pack(info, read[source.id].entries)
    return build.finish(books)


def _all_that_pass(
    books: Catalog, playing: Sequence[SagaSource], read: Mapping[str, _Read]
) -> tuple[Catalog, dict[str, str]]:
    """The most of `playing` that pass together, the first added kept first,
    and why each of the others doesn't. Sources that use one another are tried
    at once."""
    kept: list[SagaSource] = []
    catalog, broken = books, dict[str, str]()
    for source in playing:
        if source in kept:
            continue
        group = _with_what_it_uses(source, playing, read)
        tried = [each for each in playing if each in kept or each in group]
        try:
            catalog = _with(books, tried, read)
        except CatalogError as error:
            broken[source.id] = str(error)
        else:
            kept = tried
    return catalog, {i: why for i, why in broken.items() if i not in _ids(kept)}


def _ids(sources: Iterable[SagaSource]) -> set[str]:
    return {source.id for source in sources}


def _with_what_it_uses(
    source: SagaSource, among: Sequence[SagaSource], read: Mapping[str, _Read]
) -> list[SagaSource]:
    group = [source]
    for each in group:  # It grows as what each of them uses is found.
        used = _prefixes_used(entry for _, entry in read[each.id].entries)
        group += [s for s in among if s.prefix in used and s not in group]
    return group


def _ids_used(entries: Iterable[CatalogEntry]) -> set[str]:
    """Every id the entries name, what they give included."""
    return {
        ref.target_id
        for entry in entries
        for check in REFERENCE_CHECKS
        for ref in check(entry)
    }


def _prefixes_used(entries: Iterable[CatalogEntry]) -> set[str | None]:
    return {parse_catalog_id(each).prefix for each in _ids_used(entries)}


def users_of(source: SagaSource, sources: Iterable[SagaSource]) -> list[SagaSource]:
    """Those of `sources` in play with an entry that names one of `source`'s."""
    return [each for each in sources if each.in_play and used_by(each, [source])]


def used_by(source: SagaSource, sources: Iterable[SagaSource]) -> list[SagaSource]:
    """Those of `sources` with an entry that one of `source`'s names."""
    used = _prefixes_used(entry for _, entry in _read(source).entries)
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
    #: Held, and another kind of entry now or asking for other choices, so that
    #: what was chosen no longer fits.
    unfit: tuple[SourceEntry, ...]
    #: The source's entries from then on.
    entries: tuple[SourceEntry, ...]


def replacement(
    source: SagaSource, delivered: Sequence[SourceEntry], held: Collection[str]
) -> Replacement:
    """`source` with the entries now `delivered`, while the ids in `held` are on
    someone's sheet."""
    was = {entry.id: entry for entry in source.entries}
    now = {entry.id: entry for entry in delivered}
    staying = _with_what_they_use(held, source).keys() - now.keys()
    kept = tuple(entry for entry in source.entries if entry.id in staying)
    changed = [e for e in delivered if e.id in was and not _alike(was[e.id], e)]
    return Replacement(
        added=tuple(entry for entry in delivered if entry.id not in was),
        changed=tuple(changed),
        kept=kept,
        removed=tuple(
            e for e in source.entries if e.id not in now and e.id not in staying
        ),
        unfit=tuple(e for e in changed if e.id in held and not _fits(was[e.id], e)),
        entries=(*delivered, *kept),
    )


def _with_what_they_use(
    ids: Collection[str], source: SagaSource
) -> dict[str, CatalogEntry | None]:
    """Those of `ids` that are `source`'s, and all else of it that they name."""
    known = {entry.id: entry for _, entry in _read(source).entries}
    found = {
        entry.id: known.get(entry.id) for entry in source.entries if entry.id in ids
    }
    waiting = [entry for entry in found.values() if entry is not None]
    while waiting:
        more = {i: known[i] for i in _ids_used(waiting) if i in known.keys() - found}
        found |= more
        waiting = list(more.values())
    return found


def _alike(one: SourceEntry, other: SourceEntry) -> bool:
    return json.loads(one.entry) == json.loads(other.entry)


def _fits(was: SourceEntry, now: SourceEntry) -> bool:
    """Whether what was chosen for a held entry still fits it."""
    if titled(was)[0] != titled(now)[0]:
        return False
    try:
        before, after = parse_entry(was.entry, ""), parse_entry(now.entry, "")
    except CatalogError:  # Nothing says what this version can't read asked for.
        return True
    if not (isinstance(before, VirtueOrFlaw) and isinstance(after, VirtueOrFlaw)):
        return _gives_choices(before) <= _gives_choices(after) and set(
            NAME_BLANK.findall(before.name)
        ) == set(NAME_BLANK.findall(after.name))
    if after.choices_differ and not before.choices_differ:
        return False
    if after.own_realm not in (None, before.own_realm):
        return False
    if not _gives_choices(before) <= _gives_choices(after):
        return False
    asked = {blank.name: blank for blank in after.asks}
    return asked.keys() == {blank.name for blank in before.asks} and all(
        _takes_what(asked[blank.name], blank) for blank in before.asks
    )


def _gives_choices(entry: CatalogEntry) -> set[str]:
    """The key of each choice among what `entry` gives its holder."""
    given = [getattr(entry, name, None) for name in ("grants", "free", "required")]
    return {c.key for each in given if isinstance(each, Grants) for c in each.choices}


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
