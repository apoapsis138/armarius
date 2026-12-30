"""Three-way Content pack update merge: compares each entry against what its
pack last delivered so in-app edits, deletions, conflicts, local-only rules,
and entries gone from the pack are handled without losing saga changes.

Pattern: pure functional core — takes immutable records and returns an immutable
`Replacement` describing every case and the merged entry tuple.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Final, Literal, cast, get_args

from ..records import GearItem, SagaSource, SourceEntry, TakenEntry
from .blanks import Blank
from .entries import MagicalTradition
from .gear import Armor, Weapon
from .grants import Choice, Grants, OpenSlot, PickOne, RequiredFlaw
from .reading import CatalogError, parse_entry
from .references import given_by
from .shapes import NAME_BLANK, CatalogEntry
from .virtues import VirtueOrFlaw

#: Entry kinds eligible as user-authored/movable House rules.
HOUSE_RULE_KINDS: Final = frozenset(
    {"virtue", "flaw", "ability", "spell", "weapon", "armor", "magical_tradition"}
)

#: How a conflict between an in-app edit and a pack update is resolved.
ConflictChoice = Literal["saga", "pack"]
CONFLICT_CHOICES: Final[tuple[ConflictChoice, ...]] = get_args(ConflictChoice)

#: One character's copies of an entry, or their pieces of a weapon or armor. None
#: for an entry that is neither.
Copies = tuple[TakenEntry | GearItem, ...]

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
    "ability": "Ability",
    "initiative": "Initiative",
    "attack": "Attack",
    "defense": "Defense",
    "damage": "Damage",
    "min_strength": "Minimum Strength",
    "load": "Load",
    "cost": "Cost",
    "partial": "Partial",
    "full": "Full",
    "easter_offset": "Days from Easter",
    "day_kind": "Kind of day",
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
    "founder": "Founder",
    "history": "History",
    "year_founded": "Year founded",
    "culture": "Culture",
    "favored_tribunals": "Favored Tribunals",
    "house_gifts": "House entries",
    "required": "Required entries",
    "suggested": "Suggested entries",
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
    #: Edited in saga to match the pack's update, or back in the pack as the
    #: saga kept it -> keeps entry, advances `delivered`.
    matched: tuple[SourceEntry, ...]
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


def is_house_rule(entry: SourceEntry) -> bool:
    """Whether a House rule form can write what `entry` says it is, even if
    this version can't read the rest of it."""
    kind = entry_fields(entry.entry).get("kind")
    return isinstance(kind, str) and kind in HOUSE_RULE_KINDS


def book_follows(fields: Mapping[str, object], source_title: str) -> bool:
    """Whether `fields['book']` cites `source_title`, ignoring outer spaces."""
    book = fields.get("book")
    return isinstance(book, str) and book.strip() == source_title.strip()


def with_book(entry: SourceEntry, was_title: str, now_title: str) -> SourceEntry:
    """`entry` citing `now_title` if its `book` follows `was_title`. One that
    can't be decoded or re-encoded is returned unchanged."""
    if was_title == now_title:
        return entry
    fields = entry_fields(entry.entry)
    if not fields or not book_follows(fields, was_title):
        return entry
    try:
        encoded = json.dumps(
            {**fields, "book": now_title}, ensure_ascii=False, allow_nan=False
        )
    except ValueError, RecursionError:
        return entry
    return replace(entry, entry=encoded)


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
    *,
    same_source: bool = False,
) -> Replacement:
    """Three-way merge of `source` with the entries now `delivered`, given the
    held copies per entry id and per-conflict `choices` (defaulting to
    `"saga"`). `same_source` says that what is delivered has this source's
    lasting id, so an entry written here is taken for the one of the same id
    there: it is a conflict if they differ, and stays the saga's own whichever
    is kept. Without it, the saga's own entry is a collision, unless no form
    writes its kind: that one a pack once delivered, and takes what it delivers
    again."""
    picked = choices or {}
    normalized = tuple(replace(entry, delivered=entry.entry) for entry in delivered)
    incoming = {entry.id: entry for entry in normalized}
    deleted = frozenset(source.deleted_ids)
    updated: list[SourceEntry] = []
    kept_edited: list[SourceEntry] = []
    conflicts: list[Conflict] = []
    gone_from_pack: list[SourceEntry] = []
    matched: list[SourceEntry] = []
    collisions: list[SourceEntry] = []
    unfit: list[SourceEntry] = []
    merged: list[SourceEntry] = []
    seen: set[str] = set()

    for current in source.entries:
        seen.add(current.id)
        inc = incoming.get(current.id)
        if current.delivered is None and (
            inc is None or not (same_source or _came_from_a_pack(current))
        ):
            if inc is not None:
                collisions.append(current)
            merged.append(current)
            continue
        if inc is None:
            detached = replace(current, delivered=None)
            gone_from_pack.append(current)
            merged.append(detached)
            continue
        merge = _merge_of(current, same_source=same_source)
        outcome = merge(current, inc, source.title, picked, held)
        merged.append(outcome.entry)
        if outcome.bucket == "updated":
            updated.append(outcome.entry)
        elif outcome.bucket == "kept_edited":
            kept_edited.append(current)
        elif outcome.bucket == "matched":
            matched.append(outcome.entry)
        elif outcome.conflict is not None:
            conflicts.append(outcome.conflict)
        if outcome.unfit is not None:
            unfit.append(outcome.unfit)

    added: list[SourceEntry] = []
    stayed_deleted: list[SourceEntry] = []
    for inc in normalized:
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
        matched=tuple(matched),
        collisions=tuple(collisions),
        unfit=tuple(unfit),
        entries=tuple(merged),
    )


def _came_from_a_pack(entry: SourceEntry) -> bool:
    """Whether a saga's own `entry` can only be one its pack let go of. One
    that names no kind may have been a House rule."""
    kind = entry_fields(entry.entry).get("kind")
    return (
        entry.delivered is None
        and isinstance(kind, str)
        and kind not in HOUSE_RULE_KINDS
    )


@dataclass(frozen=True, slots=True)
class _TrackedResult:
    entry: SourceEntry
    bucket: Literal["unchanged", "updated", "kept_edited", "matched", "conflict"]
    conflict: Conflict | None = None
    unfit: SourceEntry | None = None


def _unfit_if_held(
    current: SourceEntry,
    taken: SourceEntry,
    held: Mapping[str, Collection[Copies]],
) -> SourceEntry | None:
    if current.id in held and not _fits(current, taken, held[current.id]):
        return taken
    return None


def _merge_own(
    current: SourceEntry,
    incoming: SourceEntry,
    source_title: str,
    choices: Mapping[str, ConflictChoice],
    held: Mapping[str, Collection[Copies]],
) -> _TrackedResult:
    """As `_merge_tracked`, for an entry no pack delivered."""
    saga_obj, pack_obj = entry_fields(current.entry), entry_fields(incoming.entry)
    followed = book_follows(saga_obj, source_title)
    if _same_entry(saga_obj, pack_obj, followed, skip_ignored=True):
        return _TrackedResult(entry=current, bucket="unchanged")
    diffs = _field_diffs(saga_obj, pack_obj, followed)
    conflict = Conflict(saga=current, pack=incoming, diffs=diffs)
    if choices.get(current.id, "saga") != "pack":
        return _TrackedResult(entry=current, bucket="conflict", conflict=conflict)
    carried = _with_carried_book(incoming, source_title, followed)
    taken = replace(carried, delivered=None)
    return _TrackedResult(
        entry=taken,
        bucket="conflict",
        conflict=conflict,
        unfit=_unfit_if_held(current, taken, held),
    )


def _merge_returned(
    current: SourceEntry,
    incoming: SourceEntry,
    source_title: str,
    choices: Mapping[str, ConflictChoice],
    held: Mapping[str, Collection[Copies]],
) -> _TrackedResult:
    """As `_merge_tracked`, for an entry the pack let go of and has again. No
    form could have edited it since."""
    kept = replace(current, delivered=current.entry)
    outcome = _merge_tracked(kept, incoming, source_title, choices, held)
    if outcome.bucket == "unchanged":
        return replace(outcome, bucket="matched")
    return outcome


def _merge_of(
    current: SourceEntry, *, same_source: bool
) -> Callable[
    [
        SourceEntry,
        SourceEntry,
        str,
        Mapping[str, ConflictChoice],
        Mapping[str, Collection[Copies]],
    ],
    _TrackedResult,
]:
    if current.delivered is not None:
        return _merge_tracked
    return _merge_own if same_source else _merge_returned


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
    followed = book_follows(saga_obj, source_title)
    saga_edited = not _same_entry(saga_obj, deliv_obj, followed, skip_ignored=True)
    pack_changed = not _same_json(
        pack_obj, deliv_obj, incoming.entry, current.delivered
    )
    if not saga_edited:
        if not pack_changed:
            return _TrackedResult(entry=current, bucket="unchanged")
        taken = _with_carried_book(incoming, source_title, followed)
        return _TrackedResult(
            entry=taken, bucket="updated", unfit=_unfit_if_held(current, taken, held)
        )
    if not _pack_meaningfully_changed(
        pack_obj, deliv_obj, incoming.entry, current.delivered, followed
    ):
        return _TrackedResult(
            entry=replace(current, delivered=incoming.entry), bucket="kept_edited"
        )
    if _same_entry(saga_obj, pack_obj, followed, skip_ignored=True):
        return _TrackedResult(
            entry=replace(current, delivered=incoming.entry), bucket="matched"
        )
    diffs = _field_diffs(saga_obj, pack_obj, followed)
    conflict = Conflict(saga=current, pack=incoming, diffs=diffs)
    if choices.get(current.id, "saga") == "pack":
        taken = _with_carried_book(incoming, source_title, followed)
        return _TrackedResult(
            entry=taken,
            bucket="conflict",
            conflict=conflict,
            unfit=_unfit_if_held(current, taken, held),
        )
    return _TrackedResult(
        entry=replace(current, delivered=incoming.entry),
        bucket="conflict",
        conflict=conflict,
    )


def _same_json(
    left: Mapping[str, object], right: Mapping[str, object], raw_l: str, raw_r: str
) -> bool:
    if left and right:
        return left == right
    return raw_l == raw_r


def _stripped(
    obj: Mapping[str, object], *, drop_book: bool, drop_ignored: bool
) -> dict[str, object]:
    skip: set[str] = set(_SKIP_DIFF_KEYS) if drop_ignored else set()
    if drop_book:
        skip.add("book")
    return {k: v for k, v in obj.items() if k not in skip}


def _pack_meaningfully_changed(
    pack_obj: Mapping[str, object],
    deliv_obj: Mapping[str, object],
    raw_pack: str,
    raw_deliv: str,
    followed: bool,
) -> bool:
    """Whether the pack changed any field beyond `verified` and (when the saga
    entry carries `source.title`) `book`."""
    if not pack_obj or not deliv_obj:
        return raw_pack != raw_deliv
    return _stripped(pack_obj, drop_book=followed, drop_ignored=True) != _stripped(
        deliv_obj, drop_book=followed, drop_ignored=True
    )


def _same_entry(
    saga_obj: Mapping[str, object],
    other_obj: Mapping[str, object],
    followed: bool,
    *,
    skip_ignored: bool = False,
) -> bool:
    """Whether `saga_obj` matches `other_obj`, ignoring a `book`-only
    difference when `followed` is true and optionally ignoring `_SKIP_DIFF_KEYS`."""
    if not saga_obj or not other_obj:
        return False
    return _stripped(
        saga_obj, drop_book=followed, drop_ignored=skip_ignored
    ) == _stripped(other_obj, drop_book=followed, drop_ignored=skip_ignored)


def _with_carried_book(
    incoming: SourceEntry,
    source_title: str,
    followed: bool,
) -> SourceEntry:
    """Return `incoming` carrying `source_title` onto `book` whenever the prior
    entry followed `source_title`."""
    pack_obj = entry_fields(incoming.entry)
    if not followed or not pack_obj or book_follows(pack_obj, source_title):
        return incoming
    carried = json.dumps(
        {**pack_obj, "book": source_title}, ensure_ascii=False, allow_nan=False
    )
    return SourceEntry(id=incoming.id, entry=carried, delivered=incoming.entry)


def _field_diffs(
    saga_obj: Mapping[str, object],
    pack_obj: Mapping[str, object],
    followed: bool,
) -> tuple[FieldDiff, ...]:
    """Field-by-field summary of what differs between `saga_obj` and
    `pack_obj`, ignoring renamed-source `book` parity."""
    diffs: list[FieldDiff] = []
    keys = dict.fromkeys((*saga_obj, *pack_obj))
    for key in keys:
        if key in _SKIP_DIFF_KEYS:
            continue
        if key == "book" and followed:
            continue
        left, right = saga_obj.get(key), pack_obj.get(key)
        if left != right:
            saga_text, pack_text = _diff_pair(left, right)
            diffs.append(
                FieldDiff(
                    field=_FIELD_LABELS.get(key, key.replace("_", " ").capitalize()),
                    saga=saga_text,
                    pack=pack_text,
                )
            )
    return tuple(diffs)


def _full_diff_text(value: object) -> tuple[str, bool]:
    """Return `(rendered, quoted)` for `value` before any length windowing."""
    if value is None:
        return "(none)", False
    if isinstance(value, bool):
        return ("Yes" if value else "No"), False
    if isinstance(value, str):
        return " ".join(value.split()), True
    if isinstance(value, list):
        items = cast("list[object]", value)
        if all(isinstance(x, str) for x in items):
            joined = ", ".join(cast("list[str]", items))
            return (joined, True) if items else ("(none)", False)
    return json.dumps(value, ensure_ascii=False), False


def _excerpt_from(text: str, diff_at: int, *, quoted: bool) -> str:
    if len(text) <= _MAX_DIFF_CHARS:
        return f'"{text}"' if quoted else text
    context = 20
    start = 0 if diff_at <= _MAX_DIFF_CHARS - context else max(0, diff_at - context)
    if start > 0:
        space = text.find(" ", start, min(diff_at, start + 12))
        if space != -1:
            start = space + 1
    budget = _MAX_DIFF_CHARS - (1 if start > 0 else 0)
    end = start + budget
    if end < len(text):
        snippet = text[start : end - 1].rstrip() + "…"
    else:
        snippet = text[start:]
    if start > 0:
        snippet = "…" + snippet
    return f'"{snippet}"' if quoted else snippet


def _diff_pair(left: object, right: object) -> tuple[str, str]:
    """Format two differing values so long shared prefixes window around their
    first difference and whitespace-only differences stay visible."""
    left_raw, left_q = _full_diff_text(left)
    right_raw, right_q = _full_diff_text(right)
    if left_raw == right_raw:
        left_raw, left_q = json.dumps(left, ensure_ascii=False), False
        right_raw, right_q = json.dumps(right, ensure_ascii=False), False
    first_diff = next(
        (
            i
            for i, (a, b) in enumerate(zip(left_raw, right_raw, strict=False))
            if a != b
        ),
        min(len(left_raw), len(right_raw)),
    )
    return (
        _excerpt_from(left_raw, first_diff, quoted=left_q),
        _excerpt_from(right_raw, first_diff, quoted=right_q),
    )


def _required_shape(grants: Grants) -> object:
    """Structural equality key for `MagicalTradition.required`, ignoring
    display-only wording (`name` and `about`) while keeping entry order."""
    return (
        grants.entries,
        frozenset((a.ability_key, a.chosen) for a in grants.abilities),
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
    if loses_form(before, after, held):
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


def loses_form(was: CatalogEntry, now: CatalogEntry, held: Collection[Copies]) -> bool:
    """Whether someone has `was` in a form that `now` isn't made in, as when a
    weapon becomes a way to fight unarmed."""
    if not (isinstance(was, Weapon | Armor) and isinstance(now, Weapon | Armor)):
        return False
    pieces = (each for copies in held for each in copies if isinstance(each, GearItem))
    return any(was.is_made_as(each) and not now.is_made_as(each) for each in pieces)


def _too_many(entry: VirtueOrFlaw, copies: Copies) -> bool:
    """Whether one character can't have all of `copies` of `entry`."""
    taken = [copy for copy in copies if isinstance(copy, TakenEntry)]
    return any(not entry.has_room(copy, taken[:at]) for at, copy in enumerate(taken))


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
