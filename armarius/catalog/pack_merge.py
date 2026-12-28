"""Three-way Content pack update merge: compares each entry against what its
pack last delivered so in-app edits, deletions, conflicts, local-only rules,
and entries gone from the pack are handled without losing saga changes.

Pattern: pure functional core — takes immutable records and returns an immutable
`Replacement` describing every case and the merged entry tuple.
"""

from __future__ import annotations

import json
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Final, Literal, cast, get_args

from ..records import SagaSource, SourceEntry, TakenEntry
from .blanks import Blank
from .entries import MagicalTradition
from .grants import Choice, Grants, OpenSlot, PickOne, RequiredFlaw
from .reading import CatalogError, parse_entry
from .references import given_by
from .shapes import NAME_BLANK, CatalogEntry
from .virtues import VirtueOrFlaw

#: How a conflict between an in-app edit and a pack update is resolved.
ConflictChoice = Literal["saga", "pack"]
CONFLICT_CHOICES: Final[tuple[ConflictChoice, ...]] = get_args(ConflictChoice)

#: One character's copies of an entry, none for one that isn't taken as a copy.
Copies = tuple[TakenEntry, ...]

#: Human-readable names for catalog entry JSON keys shown in a conflict diff.
_FIELD_LABELS: Final[Mapping[str, str]] = {
    "kind": "Kind",
    "name": "Name",
    "size": "Size",
    "category": "Category",
    "categories": "Categories",
    "type": "Type",
    "realm": "Realm",
    "needs_experience": "Needs experience",
    "specialties": "Suggested specialties",
    "is_language": "Language",
    "technique": "Technique",
    "form": "Form",
    "requisites": "Requisites",
    "level": "Level",
    "range": "Range",
    "duration": "Duration",
    "target": "Target",
    "ritual": "Ritual",
    "book": "Book",
    "page": "Page",
    "text": "Description",
    "summary": "Summary",
    "blanks": "Choices",
    "modifiers": "Modifiers",
    "grants": "Grants",
    "facts": "Facts",
    "requires": "Requirements",
    "creation_xp": "Creation XP",
    "most_copies": "Copy limit",
    "most_alike": "Same-choice limit",
}
_SKIP_DIFF_KEYS: Final = frozenset({"id", "verified"})
_MAX_DIFF_CHARS: Final = 80


@dataclass(frozen=True, slots=True, kw_only=True)
class FieldDiff:
    """One field where the saga's edited entry and the pack's update differ."""

    field: str
    saga: str
    pack: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Conflict:
    """An entry edited in the saga and also changed in the incoming pack."""

    saga: SourceEntry
    pack: SourceEntry
    diffs: tuple[FieldDiff, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Replacement:
    """What a newer copy of a Content pack makes of the source it updates."""

    #: Untouched in saga, changed in pack -> takes pack's update.
    updated: tuple[SourceEntry, ...]
    #: New in pack and not in deleted_ids -> added to the source.
    added: tuple[SourceEntry, ...]
    #: Edited in saga, unchanged in pack -> stays as edited.
    kept_edited: tuple[SourceEntry, ...]
    #: Edited in both saga and pack -> resolved by caller's `choices`.
    conflicts: tuple[Conflict, ...]
    #: New in pack whose id is in deleted_ids -> stays deleted.
    stayed_deleted: tuple[SourceEntry, ...]
    #: Had `delivered` set, absent from incoming pack -> stays in saga with
    #: `delivered = None`.
    gone_from_pack: tuple[SourceEntry, ...]
    #: Local-only (`delivered is None`), absent from pack -> untouched.
    local_kept: tuple[SourceEntry, ...]
    #: Local-only entries whose id collides with an incoming pack entry.
    collisions: tuple[SourceEntry, ...]
    #: Held entries whose chosen incoming copy no longer fits what a character
    #: has.
    unfit: tuple[SourceEntry, ...]
    #: The source's merged entries after applying `choices`.
    entries: tuple[SourceEntry, ...]


def entry_fields(entry: str) -> dict[str, object]:
    """What an entry's JSON says, or nothing if it is no JSON object."""
    try:
        raw: object = json.loads(entry)
    except ValueError, RecursionError:
        return {}
    return cast("dict[str, object]", raw) if isinstance(raw, dict) else {}


def titled(entry: SourceEntry) -> tuple[str, str]:
    """The kind and the name `entry` is written with, whether or not this
    version can read the rest of it."""
    fields = entry_fields(entry.entry)
    kind, name = fields.get("kind"), fields.get("name")
    return (
        kind.replace("_", " ").title() if isinstance(kind, str) else "Entry",
        NAME_BLANK.sub(r"\1", name) if isinstance(name, str) else entry.id,
    )


def collision_message(source: SagaSource, collisions: Sequence[SourceEntry]) -> str:
    """Why a pack update can't proceed while incoming ids collide with local
    House rules, or nothing when `collisions` is empty."""
    if not collisions:
        return ""
    first = collisions[0]
    _, name = titled(first)
    if len(collisions) == 1:
        what = f"{name} ({first.id}), which is already a House rule written in {source.title}."
    else:
        names = ", ".join(f"{titled(e)[1]} ({e.id})" for e in collisions[:3])
        extra = f" and {len(collisions) - 3} more" if len(collisions) > 3 else ""
        what = (
            f"{names}{extra}, which are already House rules written in {source.title}."
        )
    return (
        f"The pack adds {what}\n\n"
        "Move or delete the saga's copy first, or give the pack's entry another id."
    )


def replacement(
    source: SagaSource,
    delivered: Sequence[SourceEntry],
    held: Mapping[str, Collection[Copies]],
    choices: Mapping[str, ConflictChoice] | None = None,
) -> Replacement:
    """Three-way merge of `source` with the entries now `delivered`, given the
    held copies per entry id and per-conflict `choices` (defaulting to
    `"saga"`)."""
    picked = choices or {}
    incoming = {entry.id: entry for entry in delivered}
    deleted = frozenset(source.deleted_ids)
    updated: list[SourceEntry] = []
    kept_edited: list[SourceEntry] = []
    conflicts: list[Conflict] = []
    gone_from_pack: list[SourceEntry] = []
    local_kept: list[SourceEntry] = []
    collisions: list[SourceEntry] = []
    unfit: list[SourceEntry] = []
    merged: list[SourceEntry] = []
    seen: set[str] = set()

    for current in source.entries:
        seen.add(current.id)
        inc = incoming.get(current.id)
        if current.delivered is None:
            if inc is not None:
                collisions.append(current)
            else:
                local_kept.append(current)
            merged.append(current)
            continue
        if inc is None:
            detached = replace(current, delivered=None)
            gone_from_pack.append(current)
            merged.append(detached)
            continue
        outcome = _merge_tracked(current, inc, source.title, picked, held)
        merged.append(outcome.entry)
        if outcome.bucket == "updated":
            updated.append(outcome.entry)
        elif outcome.bucket == "kept_edited":
            kept_edited.append(current)
        elif outcome.conflict is not None:
            conflicts.append(outcome.conflict)
        if outcome.unfit is not None:
            unfit.append(outcome.unfit)

    added: list[SourceEntry] = []
    stayed_deleted: list[SourceEntry] = []
    for inc in delivered:
        if inc.id in seen:
            continue
        if inc.id in deleted:
            stayed_deleted.append(inc)
        else:
            added.append(inc)
            merged.append(inc)

    return Replacement(
        updated=tuple(updated),
        added=tuple(added),
        kept_edited=tuple(kept_edited),
        conflicts=tuple(conflicts),
        stayed_deleted=tuple(stayed_deleted),
        gone_from_pack=tuple(gone_from_pack),
        local_kept=tuple(local_kept),
        collisions=tuple(collisions),
        unfit=tuple(unfit),
        entries=tuple(merged),
    )


@dataclass(frozen=True, slots=True)
class _TrackedResult:
    entry: SourceEntry
    bucket: Literal["unchanged", "updated", "kept_edited", "conflict"]
    conflict: Conflict | None = None
    unfit: SourceEntry | None = None


def _merge_tracked(
    current: SourceEntry,
    incoming: SourceEntry,
    source_title: str,
    choices: Mapping[str, ConflictChoice],
    held: Mapping[str, Collection[Copies]],
) -> _TrackedResult:
    assert current.delivered is not None
    saga_obj = entry_fields(current.entry)
    deliv_obj = entry_fields(current.delivered)
    pack_obj = entry_fields(incoming.entry)
    followed = _book_follows(saga_obj, source_title)
    saga_edited = not _same_entry(saga_obj, deliv_obj, source_title, followed)
    pack_changed = not _same_json(
        pack_obj, deliv_obj, incoming.entry, current.delivered
    )
    if not saga_edited:
        if not pack_changed:
            return _TrackedResult(entry=current, bucket="unchanged")
        taken = _with_carried_book(incoming, deliv_obj, source_title, followed)
        bad = (
            taken
            if current.id in held and not _fits(current, taken, held[current.id])
            else None
        )
        return _TrackedResult(entry=taken, bucket="updated", unfit=bad)
    if not pack_changed:
        return _TrackedResult(entry=current, bucket="kept_edited")
    if _same_entry(saga_obj, pack_obj, source_title, followed):
        return _TrackedResult(
            entry=replace(current, delivered=incoming.entry), bucket="unchanged"
        )
    diffs = _field_diffs(saga_obj, pack_obj, deliv_obj, source_title, followed)
    conflict = Conflict(saga=current, pack=incoming, diffs=diffs)
    if choices.get(current.id, "saga") == "pack":
        taken = _with_carried_book(incoming, deliv_obj, source_title, followed)
        bad = (
            taken
            if current.id in held and not _fits(current, taken, held[current.id])
            else None
        )
        return _TrackedResult(
            entry=taken, bucket="conflict", conflict=conflict, unfit=bad
        )
    return _TrackedResult(
        entry=replace(current, delivered=incoming.entry),
        bucket="conflict",
        conflict=conflict,
    )


def _book_follows(saga_obj: Mapping[str, object], source_title: str) -> bool:
    book = saga_obj.get("book")
    return isinstance(book, str) and book.strip() == source_title.strip()


def _same_json(
    left: Mapping[str, object], right: Mapping[str, object], raw_l: str, raw_r: str
) -> bool:
    if left and right:
        return left == right
    return raw_l == raw_r


def _same_entry(
    saga_obj: Mapping[str, object],
    other_obj: Mapping[str, object],
    source_title: str,
    followed: bool,
) -> bool:
    """Whether `saga_obj` matches `other_obj`, ignoring a `book`-only
    difference where `saga_obj["book"]` follows `source_title`."""
    if not saga_obj or not other_obj:
        return False
    if saga_obj == other_obj:
        return True
    return followed and {**saga_obj, "book": other_obj.get("book")} == other_obj


def _with_carried_book(
    incoming: SourceEntry,
    deliv_obj: Mapping[str, object],
    source_title: str,
    followed: bool,
) -> SourceEntry:
    """Return `incoming` carrying `source_title` onto `book` when the prior
    entry followed `source_title` and the pack kept its own `book`."""
    pack_obj = entry_fields(incoming.entry)
    if (
        not followed
        or not pack_obj
        or pack_obj.get("book") != deliv_obj.get("book")
        or _book_follows(pack_obj, source_title)
    ):
        return incoming
    carried = json.dumps(
        {**pack_obj, "book": source_title}, ensure_ascii=False, allow_nan=False
    )
    return SourceEntry(id=incoming.id, entry=carried, delivered=incoming.entry)


def _field_diffs(
    saga_obj: Mapping[str, object],
    pack_obj: Mapping[str, object],
    deliv_obj: Mapping[str, object],
    source_title: str,
    followed: bool,
) -> tuple[FieldDiff, ...]:
    """Field-by-field summary of what differs between `saga_obj` and
    `pack_obj`, ignoring renamed-source `book` parity."""
    diffs: list[FieldDiff] = []
    keys = dict.fromkeys((*saga_obj, *pack_obj))
    for key in keys:
        if key in _SKIP_DIFF_KEYS:
            continue
        if key == "book" and followed and pack_obj.get("book") == deliv_obj.get("book"):
            continue
        left, right = saga_obj.get(key), pack_obj.get(key)
        if left != right:
            diffs.append(
                FieldDiff(
                    field=_FIELD_LABELS.get(key, key.replace("_", " ").capitalize()),
                    saga=_brief_value(left),
                    pack=_brief_value(right),
                )
            )
    return tuple(diffs)


def _brief_value(value: object) -> str:
    if value is None:
        return "(none)"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, str):
        compact = " ".join(value.split())
        if len(compact) > _MAX_DIFF_CHARS:
            compact = compact[: _MAX_DIFF_CHARS - 1].rstrip() + "…"
        return f'"{compact}"'
    if isinstance(value, list):
        items = cast("list[object]", value)
        if all(isinstance(x, str) for x in items):
            joined = ", ".join(cast("list[str]", items)) or "(none)"
            return f'"{joined}"' if items else joined
    text = json.dumps(value, ensure_ascii=False)
    if len(text) > _MAX_DIFF_CHARS:
        return text[: _MAX_DIFF_CHARS - 1].rstrip() + "…"
    return text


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
