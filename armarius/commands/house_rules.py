"""Single House rules, as Commands: one written or changed by hand, or deleted.

A front-end sends a draft, which has only what its form asks. What else an
entry says, such as what its Content pack gave it, stays as it is written.
"""

from __future__ import annotations

import json
from collections.abc import Collection, Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Final, Literal, cast

from .. import catalog as catalog_queries
from ..catalog import (
    NAME_BLANK,
    Ability,
    AbilityType,
    Armor,
    CatalogError,
    Citation,
    House,
    MagicalTradition,
    Spell,
    VirtueOrFlaw,
    Weapon,
)
from ..records import (
    MAX_ID_LENGTH,
    Art,
    Character,
    Form,
    SagaSource,
    SourceEntry,
    SupernaturalRealm,
    Technique,
    check_catalog_id,
)
from ..rules import (
    Pick,
    check_house,
    check_tradition,
    choose_house_with_tradition,
    choose_tradition,
    has_tradition_house,
)
from ..seats import can_read
from .character_command import as_player_sees, read_character
from .command import Change, Command, RecordsRead, Refusal
from .field_sides import CITATION, EVERY_ENTRY, FieldSides, Written, described
from .gear_drafts import (
    ArmorDraft,
    WeaponDraft,
    armor_draft_of,
    gear_rules_changed,
    weapon_draft_of,
)
from .sources import (
    SourceCommand,
    called,
    held_from,
    new_source,
    plain_name,
    untaken,
)
from .tradition_drafts import (
    TraditionDraft,
    merge_tradition_json,
    tradition_draft_of,
    tradition_fields,
    tradition_rules_changed,
)
from .virtue_drafts import (
    VirtueFlawDraft,
    merge_virtue_json,
    rule_fields_changed,
    virtue_draft_of,
    virtue_fields,
)

#: The source made for the first House rule of a saga that has none.
DEFAULT_ABBREVIATION: Final = "HR"
DEFAULT_TITLE: Final = "House Rules"
_NO_HELD: Final[Mapping[str, frozenset[str]]] = MappingProxyType({})


ABILITY_FIELDS: Final[Mapping[type[object], FieldSides]] = MappingProxyType(
    {
        Ability: EVERY_ENTRY.and_also(
            asked="type needs_experience specialties is_language realm text summary",
            left="takes_specialization house never_rolled protects_from_the_gift "
            "may_penetrate opened_by_penetrating tends not_applied",
        ),
        Citation: CITATION,
    }
)
SPELL_FIELDS: Final[Mapping[type[object], FieldSides]] = MappingProxyType(
    {
        Spell: EVERY_ENTRY.and_also(
            asked="technique form requisites level range duration target ritual "
            "text summary"
        ),
        Citation: CITATION,
    }
)


@dataclass(frozen=True, slots=True, kw_only=True)
class AbilityDraft:
    """An Ability as its form asks for it."""

    name: str
    type: AbilityType
    needs_experience: bool
    specialties: tuple[str, ...] = ()
    #: None if it wasn't asked, which leaves it as it is.
    is_language: bool | None = None
    realm: SupernaturalRealm | None = None
    page: int | None = None
    text: str = ""
    summary: str = ""
    #: The size of the Supernatural Virtue to make with it, if one is.
    virtue: Literal["major", "minor"] | None = None

    kind = "ability"
    ids = "ab"

    def written(self) -> Written:
        """Its fields as an entry has them, None for one to leave out."""
        return {
            "name": self.name.strip(),
            "type": self.type,
            "needs_experience": self.needs_experience,
            "specialties": [each.strip() for each in self.specialties],
            "realm": self.realm,
            **({} if self.is_language is None else {"is_language": self.is_language}),
            **described(self.page, self.text, self.summary),
        }


@dataclass(frozen=True, slots=True, kw_only=True)
class SpellDraft:
    """A spell as its form asks for it."""

    name: str
    technique: Technique
    form: Form
    requisites: tuple[Art, ...] = ()
    level: int
    range: str
    duration: str
    target: str
    ritual: bool = False
    page: int | None = None
    text: str = ""
    summary: str = ""

    kind = "spell"
    ids = "sp"

    def written(self) -> Written:
        """Its fields as an entry has them, None for one to leave out."""
        return {
            "name": self.name.strip(),
            "technique": self.technique,
            "form": self.form,
            "requisites": [*self.requisites],
            "level": self.level,
            "range": self.range.strip(),
            "duration": self.duration.strip(),
            "target": self.target.strip(),
            "ritual": self.ritual,
            **described(self.page, self.text, self.summary),
        }


#: Those written field for field as their forms ask them.
_Plain = AbilityDraft | SpellDraft | WeaponDraft | ArmorDraft
Draft = _Plain | VirtueFlawDraft | TraditionDraft
#: An entry that a House rule form writes.
Drafted = Ability | Spell | Weapon | Armor | VirtueOrFlaw | MagicalTradition


def draft_of(entry: Drafted) -> Draft:
    """What `entry`'s form starts from."""
    if isinstance(entry, MagicalTradition):
        return tradition_draft_of(entry)
    if isinstance(entry, VirtueOrFlaw):
        return virtue_draft_of(entry)
    if isinstance(entry, Weapon):
        return weapon_draft_of(entry)
    if isinstance(entry, Armor):
        return armor_draft_of(entry)
    if isinstance(entry, Ability):
        return AbilityDraft(
            name=entry.name,
            type=entry.type,
            needs_experience=entry.needs_experience,
            specialties=entry.specialties,
            is_language=entry.is_language,
            realm=entry.own_realm,
            page=entry.citation.page,
            text=entry.text,
            summary=entry.summary,
        )
    return SpellDraft(
        name=entry.name,
        technique=entry.technique,
        form=entry.form,
        requisites=entry.requisites,
        level=entry.level,
        range=entry.range,
        duration=entry.duration,
        target=entry.target,
        ritual=entry.ritual,
        page=entry.citation.page,
        text=entry.text,
        summary=entry.summary,
    )


def draft_rules_changed(before: Draft, now: Draft) -> bool:
    """Whether `now` changes rules or choices that affect characters holding
    the entry, rather than prose, name, summary, or page alone."""
    if isinstance(before, TraditionDraft) and isinstance(now, TraditionDraft):
        return tradition_rules_changed(before, now)
    if isinstance(before, VirtueFlawDraft) and isinstance(now, VirtueFlawDraft):
        return rule_fields_changed(before, now)
    if isinstance(before, WeaponDraft | ArmorDraft) and isinstance(
        now, WeaponDraft | ArmorDraft
    ):
        return gear_rules_changed(before, now)
    if isinstance(before, AbilityDraft) and isinstance(now, AbilityDraft):
        return (
            before.type != now.type
            or before.needs_experience != now.needs_experience
            or (now.is_language is not None and before.is_language != now.is_language)
            or before.realm != now.realm
            or NAME_BLANK.findall(before.name) != NAME_BLANK.findall(now.name)
        )
    if isinstance(before, SpellDraft) and isinstance(now, SpellDraft):
        return (
            before.technique != now.technique
            or before.form != now.form
            or before.requisites != now.requisites
            or before.level != now.level
            or before.range.strip() != now.range.strip()
            or before.duration.strip() != now.duration.strip()
            or before.target.strip() != now.target.strip()
            or before.ritual != now.ritual
        )
    return True


@dataclass(frozen=True, slots=True, kw_only=True)
class SaveHouseRule(SourceCommand):
    """Add a House rule of the saga's own to a source, or change one it has."""

    #: Empty for a saga with no source, which then has one made for it.
    source_id: str
    draft: Draft
    #: The entry to change; empty to add one.
    entry_id: str = ""
    #: That entry as whoever asked saw it, for them to be asked again if it
    #: has changed.
    instead_of: str = ""
    #: The saga's `change_counter` when the storyguide saw the characters
    #: holding this entry and confirmed applying updated rules; None until
    #: confirmed. Refused if any current holder changed after `confirm_at`.
    confirm_at: int | None = None

    def apply(self, change: Change) -> str:
        if self.entry_id:
            return self._changed(change)
        return self._added(change)

    def _added(self, change: Change) -> str:
        sources = change.saga.saga_sources()
        if self.source_id:
            source = called(sources, self.source_id)
        elif sources:
            raise Refusal("The saga has a source now. Choose one for the House rule.")
        else:
            source = new_source(DEFAULT_ABBREVIATION, DEFAULT_TITLE, change)
        made = _new_entries(self.draft, source)
        _keep(source, source.with_entries((*source.entries, *made)), change)
        name = _named(made[0])
        beside = " and its Supernatural Virtue" if len(made) > 1 else ""
        return f"{name}{beside} was added to {source.title}."

    def _changed(self, change: Change) -> str:
        source, was = _found(change, self.source_id, self.entry_id)
        name, entry = _named(was), _parsed(was)
        if entry is None:
            raise Refusal(
                f"{name} can't be edited, because this version of Armarius can't "
                "read all of it."
            )
        _refuse_if_changed(was, self.instead_of)
        if not isinstance(entry, Drafted):
            raise Refusal(f"{name} can't be edited here.")
        before = draft_of(entry)
        if type(before) is not type(self.draft):
            raise Refusal(f"{name} is another kind of entry.")
        if isinstance(self.draft, AbilityDraft) and self.draft.virtue is not None:
            raise Refusal("A Supernatural Virtue is only made with a new Ability.")
        held_values: Mapping[str, frozenset[str]] = (
            _held_choice_values(self.entry_id, change)
            if isinstance(entry, VirtueOrFlaw)
            else _NO_HELD
        )
        now = replace(
            was,
            entry=_rewritten(
                was.entry, entry, before, self.draft, held_values=held_values
            ),
        )
        entries = tuple(now if each is was else each for each in source.entries)
        if now != was:
            if draft_rules_changed(before, self.draft):
                alone = replace(source, entries=(was,), deleted_ids=())
                if held := held_from(alone, change):
                    _refuse_if_form_lost(entry, now, held, change)
                    _check_confirmed_holders(name, held, self.confirm_at, change)
            _keep(source, source.with_entries(entries), change)
        return f"{_named(now)} was updated in {source.title}."


@dataclass(frozen=True, slots=True)
class SeenEntry:
    """The entry JSON and pack-delivered state a caller saw before deleting or
    moving it, so neither can change concurrently unnoticed."""

    entry: str
    delivered: bool

    @classmethod
    def of(cls, kept: SourceEntry) -> SeenEntry:
        return cls(entry=kept.entry, delivered=kept.delivered is not None)


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteHouseRule(SourceCommand):
    """Take one House rule out of its source. Its Content pack's own copy of it
    is noted as deleted."""

    source_id: str
    entry_id: str
    #: The entry JSON and pack-delivered state whoever asked saw. One changed
    #: since, or written anew under the same id, isn't what they agreed to delete.
    instead_of: SeenEntry

    def apply(self, change: Change) -> str:
        source, gone = _found(change, self.source_id, self.entry_id)
        name = _named(gone)
        _refuse_if_seen_changed(gone, self.instead_of)
        alone = replace(source, entries=(gone,), deleted_ids=())
        if names := _told(held_from(alone, change), change):
            if (
                catalog_queries.entry_fields(gone.entry).get("kind")
                == "magical_tradition"
            ):
                raise Refusal(
                    f"{name} can't be deleted while a character belongs to it.\n\n"
                    f"{catalog_queries.bulleted(names)}\n\nHave them leave it first."
                )
            raise Refusal(
                f"{name} can't be deleted while a character has it.\n\n"
                f"{catalog_queries.bulleted(names)}\n\nTake it off them first."
            )
        sources = change.saga.saga_sources()
        if using := catalog_queries.entries_using(gone.id, sources, change.catalog):
            lines = [": ".join(catalog_queries.titled(each)) for each in using]
            kind, _ = catalog_queries.titled(gone)
            raise Refusal(
                f"The {kind} {name} can't be deleted while another entry uses it."
                f"\n\n{catalog_queries.bulleted(lines)}\n\n"
                "Delete or change that one first."
            )
        left = source.with_entries(tuple(e for e in source.entries if e is not gone))
        left = replace(left, deleted_ids=(*left.deleted_ids, gone.id))
        if catalog_queries.problem_of(source, change.catalog):
            change.write.keep_source(left)
        else:
            _keep(source, left, change)
        info = change.saga.info()
        if gone.id in info.unoffered_traditions:
            rest = tuple(each for each in info.unoffered_traditions if each != gone.id)
            change.write.set_info(replace(info, unoffered_traditions=rest))
        return f"{name} was deleted from {source.title}."


@dataclass(frozen=True, slots=True, kw_only=True)
class JoinHouse:
    """The House (and optional Guest of House Criamon origin) to join alongside
    a newly authored full magical tradition."""

    house: str
    origin: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SaveTraditionAndJoin(Command):
    """Create a full magical tradition in an in-play Saga source (creating the
    default `HR` / `House Rules` source if the saga has none) and join a
    character to it by permanent id in one atomic transaction."""

    read: RecordsRead
    character_id: str
    #: Empty for a saga with no source, which then has `House Rules (HR)` made.
    source_id: str
    draft: TraditionDraft
    #: Set to also join a House; None leaves the character's House alone.
    with_house: JoinHouse | None = None
    #: Manual House slot picks when the tradition defines no `house_gifts`, or
    #: realm/grant details matching the tradition's own `house_gifts` entries.
    house_picks: tuple[Pick, ...] = ()

    def apply(self, change: Change) -> str:
        sources = change.saga.saga_sources()
        if self.source_id:
            source = called(sources, self.source_id)
            if not source.in_play:
                raise Refusal(
                    "Choose a Saga source that is in play to join a character "
                    "to this tradition."
                )
        elif sources:
            raise Refusal("The saga has a source now. Choose one for the tradition.")
        else:
            source = new_source(DEFAULT_ABBREVIATION, DEFAULT_TITLE, change)
        made = _new_entries(self.draft, source)
        updated_source = source.with_entries((*source.entries, *made))
        _keep(source, updated_source, change)
        new_catalog = change.catalog_now()
        tradition = new_catalog.get(made[0].id)
        if not isinstance(tradition, MagicalTradition):
            raise Refusal("That tradition couldn't be put in play.")
        if tradition.house_gifts and self.house_picks:
            by_slot = {gift.slot: gift.entry for gift in tradition.house_gifts}
            if any(
                pick.choice not in by_slot or pick.entry != by_slot[pick.choice]
                for pick in self.house_picks
            ):
                raise Refusal(
                    "House slot picks apply only when the tradition defines no "
                    "House entries of its own."
                )
        context = read_character(change.saga, new_catalog, self.read, self.character_id)
        try:
            if self.with_house is not None:
                if context.character.play_state != "In Creation":
                    raise Refusal(
                        f"{context.character.name} is In Play, so their creation "
                        "is over."
                    )
                house_obj = new_catalog.get(self.with_house.house)
                if not isinstance(house_obj, House):
                    raise Refusal("The catalog has no such House.")
                origin_obj = None
                if self.with_house.origin is not None:
                    found_origin = new_catalog.get(self.with_house.origin)
                    if not isinstance(found_origin, House):
                        raise Refusal("The catalog has no such House.")
                    origin_obj = found_origin
                character = choose_house_with_tradition(
                    context,
                    house_obj,
                    self.house_picks,
                    origin_obj,
                    tradition=tradition,
                    tradition_name="",
                    clear_tradition=False,
                )
            else:
                character = choose_tradition(
                    context,
                    tradition,
                    tradition_name="",
                    house_picks=self.house_picks,
                )
        except ValueError as error:
            raise Refusal(str(error)) from error
        if character != context.character:
            change.write.put(character)
        if character.play_state == "In Creation":
            shown = as_player_sees(replace(context, character=character), change.saga)
            if trad_check := check_tradition(shown):
                change.checks.append(trad_check)
            if (self.with_house is not None or has_tradition_house(shown)) and (
                house_check := check_house(shown)
            ):
                change.checks.append(house_check)
        return (
            f"{tradition.label()} was added to {source.title} and chosen for "
            f"{character.name}."
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class MovingEntry:
    """One House rule chosen to move, with the entry state its caller saw."""

    from_source_id: str
    entry_id: str
    instead_of: SeenEntry


@dataclass(frozen=True, slots=True, kw_only=True)
class MoveHouseRules(SourceCommand):
    """Move one or more unheld, unreferenced House rules into `to_source_id`
    in one atomic batch, re-prefixing each id to `<dest.prefix>:<slug>`."""

    to_source_id: str
    #: Destination's `(title, in_play)` as whoever asked saw it, so a concurrent
    #: rename or disable asks them to look it over again.
    instead_of_dest: tuple[str, bool]
    moving: tuple[MovingEntry, ...]

    def apply(self, change: Change) -> str:
        if not self.moving:
            raise Refusal("Choose at least one House rule to move.")
        sources = change.saga.saga_sources()
        dest = called(sources, self.to_source_id)
        if (dest.title, dest.in_play) != self.instead_of_dest:
            raise Refusal(f"{dest.title} has changed since. Look it over again.")
        chosen = _resolve_moving(self.moving, sources, dest)
        _check_movable(chosen, sources, change)
        moved_entries = _reprefix_batch(chosen, dest)
        updated_by_id = _apply_move_updates(sources, dest, chosen, moved_entries)
        _keep_moved(sources, updated_by_id, dest, change)
        moved_ids = {
            kept.id: moved.id
            for (_, kept), moved in zip(chosen, moved_entries, strict=True)
        }
        info = change.saga.info()
        if any(each in moved_ids for each in info.unoffered_traditions):
            carried = tuple(
                sorted(
                    {moved_ids.get(each, each) for each in info.unoffered_traditions}
                )
            )
            change.write.set_info(replace(info, unoffered_traditions=carried))
        if len(moved_entries) == 1:
            return f"{_named(moved_entries[0])} was moved to {dest.title}."
        return f"{len(moved_entries)} House rules were moved to {dest.title}."


def _resolve_moving(
    moving: tuple[MovingEntry, ...],
    sources: tuple[SagaSource, ...],
    dest: SagaSource,
) -> list[tuple[SagaSource, SourceEntry]]:
    seen_ids: set[str] = set()
    chosen: list[tuple[SagaSource, SourceEntry]] = []
    for item in moving:
        if item.entry_id in seen_ids:
            raise Refusal("Choose each House rule once.")
        seen_ids.add(item.entry_id)
        src = called(sources, item.from_source_id)
        if src.id == dest.id:
            raise Refusal(f"{dest.title} already has that House rule.")
        kept = next((e for e in src.entries if e.id == item.entry_id), None)
        if kept is None:
            raise Refusal("The saga no longer has that House rule.")
        _refuse_if_seen_changed(kept, item.instead_of)
        _, name = catalog_queries.titled(kept)
        if not catalog_queries.is_house_rule(kept):
            raise Refusal(f"{name} can't be moved here.")
        if _parsed(kept) is None:
            raise Refusal(
                f"{name} can't be moved, because this version of Armarius can't "
                "read all of it."
            )
        chosen.append((src, kept))
    return chosen


def _check_movable(
    chosen: list[tuple[SagaSource, SourceEntry]],
    sources: tuple[SagaSource, ...],
    change: Change,
) -> None:
    used_by, self_refs = catalog_queries.entry_references(sources, change.catalog)
    held_by_entry: dict[str, list[tuple[Character, tuple[SourceEntry, ...]]]] = {}
    for src_id in dict.fromkeys(src.id for src, _ in chosen):
        src = called(sources, src_id)
        for who, having in held_from(src, change):
            for entry in having:
                held_by_entry.setdefault(entry.id, []).append((who, (entry,)))
    for _, kept in chosen:
        kind, name = catalog_queries.titled(kept)
        if names := _told(held_by_entry.get(kept.id, ()), change):
            raise Refusal(
                f"{name} can't be moved while a character has it.\n\n"
                f"{catalog_queries.bulleted(names)}\n\nTake it off them first."
            )
        if using := used_by.get(kept.id):
            lines = [": ".join(catalog_queries.titled(each)) for each in using]
            raise Refusal(
                f"The {kind} {name} can't be moved while another entry uses it."
                f"\n\n{catalog_queries.bulleted(lines)}\n\n"
                "Change or delete that one first."
            )
        if kept.id in self_refs:
            raise Refusal(
                f"The {kind} {name} can't be moved while it refers to itself.\n\n"
                "Change it first."
            )


def _reprefix_batch(
    chosen: list[tuple[SagaSource, SourceEntry]], dest: SagaSource
) -> list[SourceEntry]:
    existing = {entry.id for entry in dest.entries}
    planned: set[str] = set()
    moved: list[SourceEntry] = []
    for src, kept in chosen:
        _, name = catalog_queries.titled(kept)
        _, _, slug = kept.id.partition(":")
        new_id = f"{dest.prefix}:{slug}"
        try:
            check_catalog_id(new_id, "entry id")
        except ValueError as error:
            raise Refusal(f"{name} can't be moved to {dest.title}: {error}") from error
        if new_id in existing:
            raise Refusal(
                f"{name} can't be moved to {dest.title}, because {dest.title} "
                "already has an entry with that id."
            )
        if new_id in planned:
            raise Refusal(
                f"{name} and another chosen House rule would have the same id "
                f"in {dest.title}."
            )
        planned.add(new_id)
        rewritten = _reprefixed_entry(kept, new_id, src.title, dest.title)
        try:
            catalog_queries.entry_of(rewritten)
        except CatalogError as error:
            raise Refusal(str(error)) from error
        moved.append(rewritten)
    return moved


def _reprefixed_entry(
    kept: SourceEntry, new_id: str, old_title: str, new_title: str
) -> SourceEntry:
    fields = cast("Written", json.loads(kept.entry))
    updated: Written = {**fields, "id": new_id}
    if catalog_queries.book_follows(fields, old_title):
        updated["book"] = new_title
    encoded = json.dumps(updated, ensure_ascii=False, allow_nan=False)
    return SourceEntry(id=new_id, entry=encoded, delivered=None)


def _apply_move_updates(
    sources: tuple[SagaSource, ...],
    dest: SagaSource,
    chosen: list[tuple[SagaSource, SourceEntry]],
    moved_entries: list[SourceEntry],
) -> dict[str, SagaSource]:
    removed_by_src: dict[str, list[SourceEntry]] = {}
    for src, kept in chosen:
        removed_by_src.setdefault(src.id, []).append(kept)
    updated: dict[str, SagaSource] = {}
    for src in sources:
        if src.id not in removed_by_src:
            continue
        gone_ids = {e.id for e in removed_by_src[src.id]}
        remaining = tuple(e for e in src.entries if e.id not in gone_ids)
        newly_deleted = tuple(e.id for e in removed_by_src[src.id])
        updated[src.id] = replace(
            src,
            entries=remaining,
            deleted_ids=(*src.deleted_ids, *newly_deleted),
        )
    updated[dest.id] = dest.with_entries((*dest.entries, *moved_entries))
    return updated


def _keep_moved(
    sources: tuple[SagaSource, ...],
    updated_by_id: Mapping[str, SagaSource],
    dest: SagaSource,
    change: Change,
) -> None:
    """Keep the sources a move changes. Refusal if the saga can't be played by
    them."""
    every = tuple(updated_by_id.get(s.id, s) for s in sources)
    new_dest = updated_by_id[dest.id]
    others = [s for s in every if s.id != dest.id]
    if new_dest.in_play and (
        why := catalog_queries.lacking(new_dest, others, change.catalog)
    ):
        raise Refusal(why)
    books = change.catalog.without({each.prefix for each in every})
    if (
        not new_dest.in_play
        and not catalog_queries.problem_of(dest, change.catalog)
        and (why := catalog_queries.problem_if_played(new_dest, others, books))
    ):
        raise Refusal(why)
    changed_ids = {
        sid
        for sid in updated_by_id
        if not catalog_queries.problem_of(called(sources, sid), change.catalog)
    }
    for source in updated_by_id.values():
        change.write.keep_source(source)
    if why := catalog_queries.catalog_problem(
        change.catalog_now(), change.catalog, every, changed_ids
    ):
        raise Refusal(why)


def _found(
    change: Change, source_id: str, entry_id: str
) -> tuple[SagaSource, SourceEntry]:
    source = called(change.saga.saga_sources(), source_id)
    for entry in source.entries:
        if entry.id == entry_id:
            return source, entry
    raise Refusal("The saga no longer has that House rule.")


def _named(entry: SourceEntry) -> str:
    return catalog_queries.titled(entry)[1]


def _refuse_if_changed(entry: SourceEntry, instead_of: str) -> None:
    if entry.entry != instead_of:
        raise Refusal(f"{_named(entry)} has changed since. Look it over again.")


def _refuse_if_seen_changed(entry: SourceEntry, seen: SeenEntry) -> None:
    if entry.entry != seen.entry or (entry.delivered is not None) != seen.delivered:
        raise Refusal(f"{_named(entry)} has changed since. Look it over again.")


def _check_confirmed_holders(
    name: str,
    held: Collection[catalog_queries.Holding],
    confirm_at: int | None,
    change: Change,
) -> None:
    """Refuse an unconfirmed rule edit on a held entry, or one whose holders
    changed after the snapshot `confirm_at` shown in the warning."""
    if confirm_at is None:
        names = _told(held, change)
        raise Refusal(
            f"Characters have {name}. Confirm to apply updated rules "
            f"across the saga.\n\n{catalog_queries.bulleted(names)}"
        )
    changed, _ = change.saga.changes_since(confirm_at)
    if (
        confirm_at < 0
        or confirm_at > change.saga.change_counter
        or any(who.id in changed for who, _ in held)
    ):
        names = _told(held, change)
        raise Refusal(
            f"Characters holding {name} have changed since. Confirm to apply "
            f"updated rules across the saga.\n\n{catalog_queries.bulleted(names)}"
        )


def _refuse_if_form_lost(
    was: catalog_queries.CatalogEntry,
    now: SourceEntry,
    held: Collection[catalog_queries.Holding],
    change: Change,
) -> None:
    """Refuse an edit that takes away the form a character has a weapon or armor
    in."""
    after = _parsed(now)
    losing = [
        each
        for each in held
        if after
        and catalog_queries.loses_form(
            was, after, catalog_queries.copies_held([each])[now.id]
        )
    ]
    if losing:
        raise Refusal(
            f"A character has {was.name} in a form that this takes away.\n\n"
            f"{catalog_queries.bulleted(_told(losing, change))}\n\n"
            "Take it off them first."
        )


def _parsed(kept: SourceEntry) -> catalog_queries.CatalogEntry | None:
    try:
        return catalog_queries.entry_of(kept)
    except CatalogError:
        return None


def _told(held: Collection[catalog_queries.Holding], change: Change) -> tuple[str, ...]:
    """Those `held` is of, naming only those whoever asked may know of."""
    return catalog_queries.told_of(
        held,
        lambda who: can_read(change.viewer, who),
        catalog_queries.holder,
    )


def _keep(was: SagaSource, now: SagaSource, change: Change) -> None:
    """Keep `now` in place of `was`. Refusal if `now` can't be played, unless `was` couldn't be either, for
    the same reason. An entry `was` has that can't be read is left out of it:
    it says nothing about the one that changed."""
    before = {entry.id: entry for entry in was.entries}
    unread = {i for i, entry in before.items() if _parsed(entry) is None}
    for entry in now.entries:
        if entry != before.get(entry.id):
            try:
                catalog_queries.entry_of(entry)
            except CatalogError as error:
                raise Refusal(str(error)) from error
    others = [each for each in change.saga.saga_sources() if each.id != was.id]

    def problem(source: SagaSource) -> str:
        read = tuple(entry for entry in source.entries if entry.id not in unread)
        return catalog_queries.problem_beside(
            source.with_entries(read), others, change.catalog
        )

    # A source that is disabled, or has entries left out, is tried as it isn't
    # kept, so it needs a catalog of its own.
    if not now.in_play or unread:
        why = problem(now)
        change.write.keep_source(now)
    else:
        why = catalog_queries.lacking(now, others, change.catalog)
        kept_id = change.write.keep_source(now)
        why = why or catalog_queries.catalog_problem(
            change.catalog_now(),
            change.catalog,
            change.saga.saga_sources(),
            {kept_id},
        )
    if why and (not was.id or why != problem(was)):
        raise Refusal(why)


def _held_choice_values(entry_id: str, change: Change) -> dict[str, frozenset[str]]:
    """Every saved choice value currently held on `entry_id`, grouped by blank."""
    found: dict[str, set[str]] = {}
    for stored in change.saga.find(Character):
        for taken in stored.record.virtues_and_flaws:
            if taken.id == entry_id:
                for chosen in taken.choices:
                    found.setdefault(chosen.blank, set()).add(chosen.value)
    return {name: frozenset(values) for name, values in found.items()}


def _rewritten(
    stored: str,
    entry: Drafted,
    before: Draft,
    now: Draft,
    *,
    held_values: Mapping[str, frozenset[str]] = _NO_HELD,
) -> str:
    """The `stored` entry with only what differs between the two drafts
    written again."""
    fields = cast("Written", json.loads(stored))
    if (
        isinstance(entry, MagicalTradition)
        and isinstance(before, TraditionDraft)
        and isinstance(now, TraditionDraft)
    ):
        merged = merge_tradition_json(fields, before, now)
        if merged is None:
            return stored
        return json.dumps(merged, ensure_ascii=False, allow_nan=False)
    if (
        isinstance(entry, VirtueOrFlaw)
        and isinstance(before, VirtueFlawDraft)
        and isinstance(now, VirtueFlawDraft)
    ):
        merged = merge_virtue_json(fields, entry, before, now, held_values=held_values)
        if merged is None:
            return stored
        return json.dumps(merged, ensure_ascii=False, allow_nan=False)
    if isinstance(before, _Plain) and isinstance(now, _Plain):
        was = before.written()
        changes = {k: v for k, v in now.written().items() if v != was.get(k)}
        if not changes:
            return stored
        if (
            isinstance(now, AbilityDraft)
            and changes.get("type", "supernatural") != "supernatural"
        ):
            # What only a Supernatural Ability may say.
            changes |= {"realm": None, "may_penetrate": None}
        return _as_json({**fields, **changes})
    return stored


def _as_json(fields: Written) -> str:
    kept = {key: value for key, value in fields.items() if value is not None}
    return json.dumps(kept, ensure_ascii=False, allow_nan=False)


def _new_entries(draft: Draft, source: SagaSource) -> tuple[SourceEntry, ...]:
    """The entry `draft` makes, and the Supernatural Virtue that goes with it."""
    taken = {entry.id for entry in source.entries}
    head: Written = {"book": source.title, "verified": False}

    def entry(
        kind: str, ids: str, fields: Written, *, keep_null: bool = False
    ) -> SourceEntry:
        start = f"{source.prefix}:{ids}_"
        name = NAME_BLANK.sub("", draft.name)
        slug = plain_name((name,), draft.kind)
        entry_id = untaken(start + slug, taken, MAX_ID_LENGTH)
        whole = {"id": entry_id, "kind": kind, **fields, **head}
        encoded = (
            json.dumps(whole, ensure_ascii=False, allow_nan=False)
            if keep_null
            else _as_json(whole)
        )
        return SourceEntry(id=entry_id, entry=encoded)

    if isinstance(draft, TraditionDraft):
        return (entry(draft.kind, draft.ids, tradition_fields(draft)),)
    if isinstance(draft, VirtueFlawDraft):
        return (entry(draft.kind, draft.ids, virtue_fields(draft), keep_null=True),)
    first = entry(draft.kind, draft.ids, draft.written())
    if not isinstance(draft, AbilityDraft) or draft.virtue is None:
        return (first,)
    if draft.type != "supernatural":
        raise Refusal("Only a Supernatural Ability has a Supernatural Virtue.")
    given: Written = {"id": first.id}
    fields: Written = {
        "name": draft.name.strip(),
        "size": draft.virtue,
        "category": "supernatural",
        "realm": draft.realm or "magic",
        "text": f"It gives the Ability {_named(first)}.",
    }
    if blank := NAME_BLANK.search(draft.name):
        given["chosen"] = blank[1]
        fields["blanks"] = [{"name": blank[1], "kind": "words"}]
    fields["grants"] = {"abilities": [given]}
    return first, entry("virtue", "vf", fields)
