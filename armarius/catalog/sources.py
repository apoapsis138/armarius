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
from typing import Any, Final, cast

from ..markup import BULLET
from ..records import (
    UNNAMED,
    Character,
    CreationSpend,
    Grant,
    NonBlankText,
    SagaSource,
    SourceEntry,
    TakenEntry,
)
from .blanks import Blank
from .contents import Catalog, OutOfPlay, PackInfo
from .entries import MagicalTradition
from .grants import Choice, Grants, OpenSlot, PickOne, RequiredFlaw
from .loader import CatalogBuild
from .packs import PACK_FORMAT_VERSION, ReadPack
from .reading import CatalogError, parse_entry
from .references import REFERENCE_CHECKS, given_by, virtues_given
from .shapes import BOOK_CODES, NAME_BLANK, CatalogEntry
from .virtues import VirtueOrFlaw, entry_ids_in, ids_chosen

Labelled = tuple[str, CatalogEntry]
#: An entry by its id, if anything says what it is.
Known = Callable[[str], CatalogEntry | None]
#: One character paired with the entries they hold from a source.
Holding = tuple[Character, tuple[SourceEntry, ...]]
#: What stands for a character whoever asked may not know of.
HIDDEN_HOLDER: Final = "A character another storyguide runs"
#: The most lines of a bulleted list a notice or box has room for.
MOST_LINES: Final = 12


def bulleted(lines: Sequence[str], most: int = MOST_LINES) -> str:
    """`lines` as a bulleted list, capped at `most` with how many remain."""
    left = len(lines) - most
    shown = lines if left <= 0 else (*lines[:most], f"and {left} more")
    return "\n".join(f"{BULLET} {line}" for line in shown)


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


def _fields(entry: str) -> dict[str, object]:
    """What an entry's JSON says, or nothing if it is no entry at all."""
    try:
        raw: object = json.loads(entry)
    except ValueError, RecursionError:
        return {}
    return cast("dict[str, object]", raw) if isinstance(raw, dict) else {}


def titled(entry: SourceEntry) -> tuple[str, str]:
    """The kind and the name `entry` is written with, whether or not this
    version can read the rest of it."""
    fields = _fields(entry.entry)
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


def entries_using(
    entry_id: str, sources: Iterable[SagaSource], catalog: Catalog
) -> tuple[SourceEntry, ...]:
    """The other entries of `sources`, in play or not, that name `entry_id`."""
    read = {source.id: _read(source) for source in sources}
    known = _known_by(catalog, read)
    using = {
        entry.id
        for each in read.values()
        for _, entry in each.entries
        if entry.id != entry_id and entry_id in _ids_used((entry,), known)
    }
    return tuple(e for source in sources for e in source.entries if e.id in using)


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


def _required_shape(grants: Grants) -> object:
    """Structural equality key for `MagicalTradition.required`, ignoring
    display-only wording (`name` and `about`) while keeping entry order."""
    return (
        grants.entries,
        frozenset(grants.abilities),
        frozenset(grants.reputations),
        frozenset((pick.key, frozenset(pick.options)) for pick in grants.picks),
        frozenset(
            (
                slot.key,
                slot.kind,
                slot.size,
                slot.category,
                slot.outside_category,
                slot.or_minors,
                slot.entry,
            )
            for slot in grants.slots
        ),
        frozenset(
            (flaw.key, flaw.entry, flaw.size, flaw.substitute) for flaw in grants.flaws
        ),
    )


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
    if (
        isinstance(before, MagicalTradition)
        and isinstance(after, MagicalTradition)
        and (
            {(g.slot, g.entry, bool(g.or_similar)) for g in before.house_gifts}
            != {(g.slot, g.entry, bool(g.or_similar)) for g in after.house_gifts}
            or _required_shape(before.required) != _required_shape(after.required)
        )
    ):
        return False
    if not (isinstance(before, VirtueOrFlaw) and isinstance(after, VirtueOrFlaw)):
        blanks = (set(NAME_BLANK.findall(each.name)) for each in (before, after))
        return next(blanks) == next(blanks)
    if after.choices_differ and not before.choices_differ:
        return False
    if after.choice_groups and after.choice_groups != before.choice_groups:
        return False
    if after.own_realm not in (None, before.own_realm):
        return False
    if after.realm_blank not in ("", before.realm_blank) or (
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
        (now.kind, now.several, now.if_chosen) == (was.kind, was.several, was.if_chosen)
        and set(was.ids) <= set(now.ids)
        and (not now.types or bool(was.types) and set(was.types) <= set(now.types))
        and (not now.no_languages or was.no_languages)
        and (now.count is None or was.count is not None and was.count <= now.count)
        and (not was.or_none or bool(now.or_none))
        and set(now.leaves_out) <= set(was.leaves_out)
    )


def _read(source: SagaSource) -> _Read:
    entries: list[Labelled] = []
    problems: list[str] = []
    for kept in source.entries:
        label = ": ".join(titled(kept))
        try:
            entries.append((label, entry_of(kept)))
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


def catalog_ids(character: Character) -> Iterator[tuple[str, str]]:
    """Each catalog id an edit can put on a character, after what it is there
    as. The creation ledger is left out, since no edit changes it."""

    def given(what: str, grant: Grant) -> Iterator[tuple[str, str]]:
        if grant.by:
            yield f"giver for this {what}", grant.by

    if character.house is not None:
        yield "House", character.house
    if character.tradition_id is not None:
        yield "Magical tradition", character.tradition_id
    if character.mythic_kind is not None:
        yield "Mythic Companion kind", character.mythic_kind
    for what, held in (
        ("Virtue or Flaw", character.virtues_and_flaws),
        ("Spell", character.spells),
    ):
        for taken in held:
            yield what, taken.id
            if taken.grant:
                yield from given(what, taken.grant)
    for ability in character.abilities:
        yield "Ability", ability.id
        for grant in ability.grants:
            yield from given("Ability", grant)
    for reputation in character.reputations:
        yield "Reputation type", reputation.type


def _ids_on(character: Character, catalog: Catalog) -> Iterator[str]:
    for _, held in catalog_ids(character):
        yield held
    for taken in character.virtues_and_flaws:
        yield from catalog.chosen_ids(taken)
    for reputation in character.reputations:
        yield reputation.replaces_type
    for line in character.creation_ledger:
        yield line.budget
        if isinstance(line, CreationSpend):
            yield line.target


def held_by(
    character: Character, source: SagaSource, catalog: Catalog
) -> tuple[SourceEntry, ...]:
    """The entries of `source` that `character` has, wherever on them it is. What
    someone wrote about them is no entry of theirs, whatever it says."""
    ids = frozenset(_ids_on(character, catalog))
    return tuple(entry for entry in source.entries if entry.id in ids)


def holders(
    characters: Iterable[Character], source: SagaSource, catalog: Catalog
) -> list[Holding]:
    """Those of `characters` with an entry of `source`, and which."""
    having = [(each, held_by(each, source, catalog)) for each in characters]
    return [each for each in having if each[1]]


def copies_held(held: Iterable[Holding]) -> Mapping[str, Collection[Copies]]:
    """Each entry in `held`, with the copies of it every character there has."""
    copies: dict[str, list[Copies]] = {}
    for character, entries in held:
        for entry in entries:
            taken = (t for t in character.virtues_and_flaws if t.id == entry.id)
            copies.setdefault(entry.id, []).append(tuple(taken))
    return copies


def holder(holding: Holding) -> str:
    return holding[0].name or UNNAMED


def has_what(holding: Holding) -> str:
    """As "Alys: Marsh-Born"."""
    names = ", ".join(titled(entry)[1] for entry in holding[1])
    return f"{holder(holding)}: {names}"


def told_of(
    held: Collection[Holding],
    can_see: Callable[[Character], bool],
    says: Callable[[Holding], str] = has_what,
) -> tuple[str, ...]:
    """What `says` has of each of `held`, naming only characters `can_see`
    permits and collapsing any others into one anonymous entry."""
    known = [each for each in held if can_see(each[0])]
    hidden = [HIDDEN_HOLDER] if len(known) < len(held) else []
    return (*map(says, known), *hidden)


def unfit_holdings(now: Replacement, held: Iterable[Holding]) -> list[Holding]:
    """Those of `held` that have an entry in `now.unfit`, paired with only
    those unfit entries."""
    ids = {entry.id for entry in now.unfit}
    having = [(who, tuple(e for e in entries if e.id in ids)) for who, entries in held]
    return [each for each in having if each[1]]


def unfit_message(lines: Sequence[str]) -> str:
    """Why a pack replacement can't land while characters hold unfit entries,
    or nothing when `lines` is empty."""
    return (
        "The pack's copy is another kind of entry now, asks for other choices or "
        f"may be had fewer times, than one a character has.\n\n{bulleted(lines)}"
        "\n\nTake the entry off them first."
        if lines
        else ""
    )


def written_here(source: SagaSource) -> str:
    """Why a pack's newer copy can't take the place of `source`: it has House
    rules written or changed in the saga. Nothing if it has none."""
    if all(_as_delivered(entry, source.title) for entry in source.entries):
        return ""
    return (
        f"Its name belongs to {source.title}, which has House rules written or "
        "changed in this saga. Replacing them would lose them. To have both, give "
        "the pack another name."
    )


def _as_delivered(entry: SourceEntry, title: str) -> bool:
    """Whether `entry` is as its pack brought it, but for citing its source's
    new `title`."""
    if entry.delivered is None or entry.entry == entry.delivered:
        return entry.delivered is not None
    now, was = _fields(entry.entry), _fields(entry.delivered)
    return bool(now) and (
        now == was
        or now.get("book") == title
        and {**now, "book": was.get("book")} == was
    )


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
