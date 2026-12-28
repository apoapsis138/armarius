"""Magical traditions: membership, offering switches, choosing, leaving, and
creation checks (DE pp. 46, 83, 203, 243-246).

Pattern: Strategy reduced to data. Each tradition is a `MagicalTradition`
catalog entry read by the shared grant engine, so new traditions add data and
no new rules code.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import replace
from typing import Final

from ..catalog import (
    DE_BOOK,
    HOUSE_SLOT_KEYS,
    Catalog,
    Citation,
    EntryRef,
    House,
    HouseSlotKey,
    MagicalTradition,
    OpenSlot,
    PickOne,
    RequiredFlaw,
    VirtueOrFlaw,
)
from ..records import (
    MAX_CHOICE_LENGTH,
    AbilityXp,
    Character,
    Grant,
    SagaInfo,
    SupernaturalRealm,
    TakenEntry,
)
from .context import RuleContext
from .creation import Check, Mark, worst
from .grants import (
    Gift,
    Given,
    Pick,
    abilities_given,
    all_given,
    check_picks,
    compared,
    fits_slot,
    holds_a_stray,
    how_answered,
    take_with_gifts,
    why_unchecked,
    with_realm,
)
from .houses import join_house, picks_apart, settle_house
from .modifiers import created_house, held_entries, other_house
from .taking import as_created, limit_reached, remove_grants, with_copy_ids

TRADITION_CITATION = Citation(book=DE_BOOK, page=243, verified=True)
_STRAY: Final[tuple[Mark, str]] = (
    "✘",
    "They still have what a tradition added and theirs doesn't. Choosing a "
    "tradition again, or none, takes it back.",
)
_SLOT_LABELS: Final[dict[HouseSlotKey, str]] = {
    "minor_virtue": "Minor Hermetic Virtue",
    "major_virtue": "Major non-Hermetic Virtue",
    "major_flaw": "Major Hermetic Flaw",
}


def _by_tradition(grant: Grant) -> bool:
    return grant.by_tradition


def belongs_to_tradition(character: Character, tradition_id: str | None = None) -> bool:
    """Single membership check: whether `character` belongs to that tradition,
    or to any magical tradition (listed or quick) when none is named."""
    if tradition_id is None:
        return character.tradition_id is not None or bool(character.tradition_name)
    return character.tradition_id == tradition_id


def character_tradition(context: RuleContext) -> MagicalTradition | None:
    """The character's loaded in-play magical tradition, if any."""
    chosen = context.character.tradition_id
    if chosen is None:
        return None
    entry = context.catalog.get(chosen)
    return entry if isinstance(entry, MagicalTradition) else None


def is_tradition_offered(saga: SagaInfo, tradition_id: str) -> bool:
    """Whether that magical tradition is offered in pickers for `saga`."""
    return tradition_id not in saga.unoffered_traditions


def offered_traditions(context: RuleContext) -> tuple[MagicalTradition, ...]:
    """Every in-play magical tradition offered in this saga, by name."""
    entries = context.catalog.entries.values()
    found = (
        entry
        for entry in entries
        if isinstance(entry, MagicalTradition)
        and is_tradition_offered(context.saga, entry.id)
    )
    return tuple(sorted(found, key=MagicalTradition.label))


def switch_tradition(info: SagaInfo, tradition_id: str, *, offered: bool) -> SagaInfo:
    """`info` with that magical tradition offered or switched off."""
    current = set(info.unoffered_traditions)
    if offered:
        current.discard(tradition_id)
    else:
        current.add(tradition_id)
    return replace(info, unoffered_traditions=tuple(sorted(current)))


def has_tradition_house(context: RuleContext) -> bool:
    """Whether the character receives a tradition's House package and required
    checks: a type that joins a House, created by a House declaring traditions
    (including a Guest of House Criamon whose House of Origin is one)."""
    allowed = context.allowance
    if allowed is None or not allowed.joins_a_house:
        return False
    effective = created_house(context) or context.character.house
    house = context.catalog.get(effective) if effective else None
    return isinstance(house, House) and house.has_traditions


def _check_tradition_inputs(
    context: RuleContext,
    tradition: MagicalTradition | None,
    tradition_name: str,
) -> None:
    if tradition_name != tradition_name.strip():
        raise ValueError("A tradition's name must not start or end with spaces.")
    if len(tradition_name) > MAX_CHOICE_LENGTH:
        raise ValueError("A tradition's name is too long.")
    if tradition is not None and tradition_name:
        raise ValueError("Choose a listed tradition or type a name, not both.")
    if (
        tradition is not None
        and not is_tradition_offered(context.saga, tradition.id)
        and context.character.tradition_id != tradition.id
    ):
        raise ValueError("That tradition isn't offered in this saga.")


def _is_similar_entry(
    catalog: Catalog, default_ref: EntryRef, chosen_ref: EntryRef
) -> bool:
    """Whether `chosen_ref` matches `default_ref`'s kind, size, and category."""
    default = catalog.get(default_ref.id)
    chosen = catalog.get(chosen_ref.id)
    if not (isinstance(default, VirtueOrFlaw) and isinstance(chosen, VirtueOrFlaw)):
        return False
    return (
        chosen.kind == default.kind
        and chosen.size == default.size
        and default.category in chosen.categories(chosen_ref)
    )


def resolve_house_picks(
    catalog: Catalog,
    tradition: MagicalTradition,
    picks: tuple[Pick, ...],
) -> tuple[Pick, ...]:
    """Build the House slot picks for `tradition`, applying defaults and
    validating any `'or similar'` swap. ValueError for an unknown slot, a
    duplicate slot, a swap on a fixed entry, or a non-similar swap."""
    if not tradition.house_gifts:
        return picks
    by_slot: dict[str, Pick] = {}
    for pick in picks:
        if pick.choice not in HOUSE_SLOT_KEYS:
            raise ValueError("That House doesn't offer that choice.")
        if pick.choice in by_slot:
            raise ValueError("That choice has been answered too many times.")
        by_slot[pick.choice] = pick
    resolved: list[Pick] = []
    for gift in tradition.house_gifts:
        override = by_slot.get(gift.slot)
        if override is None:
            resolved.append(Pick(choice=gift.slot, entry=gift.entry))
            continue
        if override.entry == gift.entry:
            resolved.append(override)
            continue
        if not gift.or_similar:
            raise ValueError(
                "Only an entry marked 'or similar' can be swapped for another."
            )
        catalog.check_choices(override.entry)
        if not _is_similar_entry(catalog, gift.entry, override.entry):
            default = catalog.get(gift.entry.id)
            if isinstance(default, VirtueOrFlaw):
                size = default.size.capitalize()
                cat = default.category.replace("_", " ").title()
                kind = default.kind.capitalize()
                raise ValueError(f"Only a {size} {cat} {kind} can take its place.")
            raise ValueError("That Virtue or Flaw cannot take its place.")
        chosen = catalog.get(override.entry.id)
        if isinstance(chosen, VirtueOrFlaw) and chosen.grants.choices:
            raise ValueError("What is picked can't have a choice of its own to make.")
        resolved.append(override)
    return tuple(resolved)


def _tradition_mark(tradition: MagicalTradition) -> Grant:
    return Grant(
        by=tradition.id,
        by_tradition=True,
        reason=f"required by {tradition.label()}",
        book=tradition.citation.book,
        page=tradition.citation.page,
    )


def _take_and_settle(
    context: RuleContext,
    entry: EntryRef,
    picks: tuple[Pick, ...],
    *,
    grant: Grant | None,
    realm: SupernaturalRealm | None,
) -> Character:
    """Take a Virtue or Flaw through the same path as `TakeVirtueOrFlaw`,
    splitting House-of-Origin picks and settling any House move."""
    own, of_house = picks_apart(context.catalog, entry, picks)
    taken = take_with_gifts(context, entry, own, grant=grant, realm=realm)
    return settle_house(context, taken, of_house)


def _release_tradition_grants(character: Character) -> Character:
    """Clear `by_tradition` provenance when leaving or changing tradition In
    Play, keeping every Virtue, Flaw, Spell, and Ability XP on the sheet."""

    def clear_taken(entries: tuple[TakenEntry, ...]) -> tuple[TakenEntry, ...]:
        return tuple(
            replace(entry, grant=None)
            if entry.grant and entry.grant.by_tradition
            else entry
            for entry in entries
        )

    def clear_ability(held: AbilityXp) -> AbilityXp:
        kept = tuple(grant for grant in held.grants if not grant.by_tradition)
        if len(kept) == len(held.grants):
            return held
        return replace(
            held,
            grants=kept,
            granted_xp=held.granted_xp if kept else 0,
        )

    return replace(
        character,
        virtues_and_flaws=clear_taken(character.virtues_and_flaws),
        spells=clear_taken(character.spells),
        abilities=tuple(clear_ability(held) for held in character.abilities),
    )


def _strip_before_house(
    context: RuleContext,
    tradition: MagicalTradition,
    required_picks: tuple[Pick, ...],
    house_picks: tuple[Pick, ...],
) -> Character:
    """Remove old `by_tradition` grants that will not stay before `join_house`
    runs, so they never block a House gift while matching copies stay intact
    when re-choosing the same tradition."""
    if context.character.tradition_id != tradition.id:
        return remove_grants(context.character, _by_tradition)
    gifts = (Gift(grants=tradition.required, mark=_tradition_mark(tradition)),)
    before = with_copy_ids(context.character)
    house_ids = {pick.entry.id for pick in house_picks}
    goes = [t for t in before.virtues_and_flaws if t.grant and t.grant.by_tradition]
    for given in all_given(context.catalog, gifts, required_picks):
        if given.entry.id in house_ids:
            continue
        if (again := given.held_in(context.catalog, goes)) is not None:
            goes.remove(again)
    if not goes:
        return before
    return remove_grants(before, copy_ids={taken.copy_id for taken in goes})


def _apply_required(
    context: RuleContext,
    tradition: MagicalTradition,
    picks: tuple[Pick, ...],
) -> Character:
    """Apply `tradition.required` entries, keeping any already-held non-tradition
    copies unmarked so they stay on leaving, and marking only newly added ones
    `by_tradition=True`."""
    mark = _tradition_mark(tradition)
    gifts = (Gift(grants=tradition.required, mark=mark),)
    check_picks(context.catalog, "tradition", gifts, picks)
    before = with_copy_ids(context.character)
    own_existing = [
        t for t in before.virtues_and_flaws if not (t.grant and t.grant.by_tradition)
    ]
    goes = [t for t in before.virtues_and_flaws if t.grant and t.grant.by_tradition]
    to_add: list[Given] = []
    for given in all_given(context.catalog, gifts, picks):
        if any(context.catalog.are_alike(held, given.entry) for held in own_existing):
            continue
        if (again := given.held_in(context.catalog, goes)) is not None:
            goes.remove(again)
            before = with_realm(context.catalog, before, again.copy_id, given.realm)
        else:
            to_add.append(given)
    character = remove_grants(
        replace(
            before,
            abilities=abilities_given(before, gifts, _by_tradition),
            spells=tuple(
                s for s in before.spells if not (s.grant and s.grant.by_tradition)
            ),
        ),
        copy_ids={taken.copy_id for taken in goes},
    )
    for given in to_add:
        now = replace(context, character=character)
        if given.outright and limit_reached(now, given.entry):
            continue
        character = _take_and_settle(
            now,
            given.entry,
            given.gives,
            grant=given.mark,
            realm=given.realm,
        )
    return character


def _is_offered_by_tradition(
    catalog: Catalog, tradition: MagicalTradition, entry: EntryRef
) -> bool:
    """Whether `entry` is named among `tradition`'s suggested, House, or
    required entries (or is a valid 'or similar' swap for a House entry)."""
    direct_ids = {
        *(ref.id for ref in tradition.suggested),
        *(gift.entry.id for gift in tradition.house_gifts),
        *(ref.id for ref in tradition.required.entries),
        *(flaw.entry.id for flaw in tradition.required.flaws),
        *(ref.id for pick in tradition.required.picks for ref in pick.options),
        *(slot.entry for slot in tradition.required.slots if slot.entry),
    }
    if entry.id in direct_ids:
        return True
    return any(
        gift.or_similar and _is_similar_entry(catalog, gift.entry, entry)
        for gift in tradition.house_gifts
    )


def _apply_suggested(
    context: RuleContext,
    tradition: MagicalTradition | None,
    suggested: tuple[Pick, ...],
) -> Character:
    """Take optional paid Virtues and Flaws offered by `tradition`, unmarked."""
    if not suggested:
        return context.character
    if tradition is None:
        raise ValueError("Choose a listed tradition to take its offered entries.")
    character = context.character
    for pick in suggested:
        if pick.choice:
            raise ValueError("An offered entry carries no choice key.")
        if not _is_offered_by_tradition(context.catalog, tradition, pick.entry):
            raise ValueError("That tradition does not offer that Virtue or Flaw.")
        character = _take_and_settle(
            replace(context, character=character),
            pick.entry,
            pick.gives,
            grant=None,
            realm=pick.realm,
        )
    return character


def _apply_house_and_tradition(
    context: RuleContext,
    house: House | None,
    origin: House | None,
    *,
    tradition: MagicalTradition | None,
    tradition_name: str,
    house_picks: tuple[Pick, ...],
    required_picks: tuple[Pick, ...],
    suggested: tuple[Pick, ...],
    rejoin_house: bool,
) -> Character:
    """Shared In Creation path for House Ex Miscellanea + tradition changes:
    strip stale `by_tradition` grants first, then apply House gifts, required
    entries, and suggested entries in order."""
    if tradition is None:
        if required_picks or suggested:
            raise ValueError("No listed tradition was chosen for those picks.")
        character = remove_grants(context.character, _by_tradition)
        if rejoin_house or house_picks:
            character = join_house(
                replace(context, character=character), house, house_picks, origin
            )
        return replace(character, tradition_id=None, tradition_name=tradition_name)
    resolved = (
        resolve_house_picks(context.catalog, tradition, house_picks)
        if tradition.house_gifts
        else house_picks
    )
    gifts = (Gift(grants=tradition.required, mark=_tradition_mark(tradition)),)
    check_picks(context.catalog, "tradition", gifts, required_picks)
    character = _strip_before_house(context, tradition, required_picks, resolved)
    if rejoin_house or tradition.house_gifts or house_picks:
        character = join_house(
            replace(context, character=character), house, resolved, origin
        )
    character = replace(character, tradition_id=tradition.id, tradition_name="")
    character = _apply_required(
        replace(context, character=character), tradition, required_picks
    )
    return _apply_suggested(replace(context, character=character), tradition, suggested)


def choose_tradition(
    context: RuleContext,
    tradition: MagicalTradition | None,
    *,
    tradition_name: str = "",
    picks: tuple[Pick, ...] = (),
    house_picks: tuple[Pick, ...] = (),
    suggested: tuple[Pick, ...] = (),
) -> Character:
    """Join, change, or leave a magical tradition.

    In Play, only membership changes (clearing `by_tradition` marks on leave or
    change while keeping every entry) and picks/suggested are refused.
    In Creation, outsiders change membership (and may take paid `suggested`
    entries); members with House Ex Miscellanea's benefits also receive House
    entries (as House gifts) and paid required entries (marked `by_tradition`,
    leaving any already-held copies unmarked).
    """
    _check_tradition_inputs(context, tradition, tradition_name)
    character = context.character
    if character.play_state == "In Play":
        if picks or house_picks or suggested:
            raise ValueError("In Play, changing tradition changes membership alone.")
        new_id = tradition.id if tradition else None
        updated = (
            _release_tradition_grants(character)
            if new_id != character.tradition_id
            else character
        )
        return replace(
            updated,
            tradition_id=new_id,
            tradition_name=tradition_name,
        )
    if not has_tradition_house(context):
        if picks or house_picks:
            raise ValueError(
                "Only a magus with House Ex Miscellanea's benefits takes tradition picks."
            )
        cleaned = remove_grants(character, _by_tradition)
        updated = replace(
            cleaned,
            tradition_id=tradition.id if tradition else None,
            tradition_name=tradition_name,
        )
        return _apply_suggested(
            replace(context, character=updated), tradition, suggested
        )
    house = context.catalog.get(character.house or "")
    other = other_house(context)
    origin_entry = (
        context.catalog.get(other.origin)
        if other and other.origin and other.house == character.house
        else None
    )
    house_obj = house if isinstance(house, House) else None
    origin_obj = origin_entry if isinstance(origin_entry, House) else None
    old_known = (
        context.catalog.known(character.tradition_id)
        if character.tradition_id
        else None
    )
    had_house_gifts = isinstance(old_known, MagicalTradition) and bool(
        old_known.house_gifts
    )
    return _apply_house_and_tradition(
        context,
        house_obj,
        origin_obj,
        tradition=tradition,
        tradition_name=tradition_name,
        house_picks=house_picks,
        required_picks=picks,
        suggested=suggested,
        rejoin_house=had_house_gifts,
    )


def choose_house_with_tradition(
    context: RuleContext,
    house: House | None,
    picks: tuple[Pick, ...],
    origin: House | None = None,
    *,
    tradition: MagicalTradition | None = None,
    tradition_name: str = "",
    clear_tradition: bool = False,
    tradition_picks: tuple[Pick, ...] = (),
    suggested: tuple[Pick, ...] = (),
) -> Character:
    """Choose a House together with an optional magical tradition (for Houses
    that declare `has_traditions`, or a Guest of House Criamon whose House of
    Origin does). Omitting `tradition`, a quick name, and `clear_tradition`
    leaves existing tradition membership unchanged. Leaving a House with
    traditions keeps membership as an outsider while removing `by_tradition`
    entries before applying the new House's gifts."""
    _check_tradition_inputs(context, tradition, tradition_name)
    if clear_tradition and (
        tradition is not None or tradition_name or tradition_picks or suggested
    ):
        raise ValueError("Cannot clear and choose a tradition at the same time.")
    giver = origin or house
    if giver is None or not giver.has_traditions:
        if (
            tradition is not None
            or tradition_name
            or clear_tradition
            or tradition_picks
            or suggested
        ):
            raise ValueError(
                "A tradition can only be chosen with House Ex Miscellanea here."
            )
        cleaned = remove_grants(context.character, _by_tradition)
        return join_house(replace(context, character=cleaned), house, picks, origin)
    if tradition is None and not tradition_name and not clear_tradition:
        if tradition_picks or suggested:
            raise ValueError("No listed tradition was chosen for those picks.")
        return join_house(context, house, picks, origin)
    return _apply_house_and_tradition(
        context,
        house,
        origin,
        tradition=tradition,
        tradition_name=tradition_name,
        house_picks=picks,
        required_picks=tradition_picks,
        suggested=suggested,
        rejoin_house=True,
    )


def check_tradition(context: RuleContext) -> Check | None:
    """How the character's magical tradition stands In Creation."""
    character = context.character
    if character.tradition_id is None:
        if holds_a_stray(context, (), _by_tradition):
            return _check(_STRAY)
        if character.tradition_name:
            return _check(("✔", ""))
        return None
    tradition = context.catalog.get(character.tradition_id)
    if not isinstance(tradition, MagicalTradition):
        parts: list[tuple[Mark, str]] = [
            why_unchecked(context.catalog, character.tradition_id, "tradition")
        ]
        if holds_a_stray(
            context,
            (),
            lambda grant: grant.by_tradition and grant.by != character.tradition_id,
        ):
            parts.append(_STRAY)
        return _check(*parts)
    effective_house = created_house(context) or character.house
    if effective_house and context.catalog.get(effective_house) is None:
        return _check(
            ("☞", "Their House isn't in play, so their tradition can't be checked."),
            tradition=tradition,
        )
    if not has_tradition_house(context):
        if holds_a_stray(context, (), _by_tradition):
            return _check(_STRAY, tradition=tradition)
        return _check(("✔", ""), tradition=tradition)
    parts = [("✔", "")]
    gifts = (Gift(grants=tradition.required, mark=_tradition_mark(tradition)),)
    if holds_a_stray(context, gifts, _by_tradition):
        parts.append(_STRAY)
    parts.extend(_check_house_gifts(context, tradition))
    parts.extend(_check_required(context, tradition))
    return _check(*parts, tradition=tradition)


def _check_house_gifts(
    context: RuleContext, tradition: MagicalTradition
) -> Iterator[tuple[Mark, str]]:
    """Verify House Ex Miscellanea's three slots match the tradition's three
    House gifts (or a valid `'or similar'` swap)."""
    catalog = context.catalog
    house_held = {
        taken.grant.choice: taken
        for taken in context.character.virtues_and_flaws
        if taken.grant and taken.grant.by_house and taken.grant.choice
    }
    for gift in tradition.house_gifts:
        taken = house_held.get(gift.slot)
        if taken is None:
            continue
        if catalog.ref_of(taken) == gift.entry:
            continue
        slot_name = _SLOT_LABELS[gift.slot]
        if gift.or_similar and _is_similar_entry(
            catalog, gift.entry, catalog.ref_of(taken)
        ):
            yield (
                "☞",
                f"{slot_name}: the troupe judges whether {catalog.label(taken)} "
                f"is {gift.or_similar}.",
            )
        else:
            expected = catalog.label(gift.entry)
            yield (
                "✘",
                f"{slot_name}: {tradition.label()} calls for {expected}.",
            )


def _check_required(
    context: RuleContext, tradition: MagicalTradition
) -> Iterator[tuple[Mark, str]]:
    """Verify every required entry of `tradition` is held — whether marked
    `by_tradition` or already bought by the player."""
    created = as_created(replace(context, character=with_copy_ids(context.character)))
    catalog = created.catalog
    held, _ = held_entries(created)
    counted_taken = [taken for _, taken in held]
    missing: list[EntryRef] = []
    for ref in tradition.required.entries:
        if not any(catalog.are_alike(taken, ref) for taken in counted_taken):
            missing.append(ref)
    for ref in missing:
        if limit := limit_reached(created, ref):
            yield (
                "✘",
                f"The tradition requires {catalog.label(ref)}, which can be taken "
                f"{limit}, and what they have leaves no room for it.",
            )
        else:
            yield (
                "✘",
                f"Required by {tradition.label()}: {catalog.label(ref)} is missing.",
            )
    abilities = {compared(a) for a in created.character.abilities}
    if not abilities.issuperset(map(compared, tradition.required.abilities)):
        yield "✘", "An Ability the tradition requires is missing."
    for choice in tradition.required.choices:
        matches = _choice_matches(choice, held, catalog)
        yield from how_answered(choice, matches, catalog)


def _choice_matches(
    choice: PickOne | OpenSlot | RequiredFlaw,
    held: Iterable[tuple[VirtueOrFlaw, TakenEntry]],
    catalog: Catalog,
) -> list[TakenEntry]:
    """Held copies answering `choice`: those marked `by_tradition` for it, or
    any counted copy that fits it (so pre-existing paid copies satisfy it)."""
    marked = [
        taken
        for _, taken in held
        if taken.grant and taken.grant.by_tradition and taken.grant.choice == choice.key
    ]
    if marked:
        return marked
    if isinstance(choice, OpenSlot):
        return [taken for entry, taken in held if fits_slot(choice, entry, taken)]
    if isinstance(choice, PickOne):
        return [
            taken
            for _, taken in held
            if any(catalog.are_alike(taken, opt) for opt in choice.options)
        ]
    return [taken for _, taken in held if catalog.are_alike(taken, choice.entry)]


def _check(
    *parts: tuple[Mark, str], tradition: MagicalTradition | None = None
) -> Check:
    return Check(
        step="Tradition",
        mark=worst(mark for mark, _ in parts),
        words=" ".join(words for _, words in parts if words),
        citation=tradition.citation if tradition else TRADITION_CITATION,
    )
