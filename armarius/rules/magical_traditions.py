"""Magical traditions: membership, offering switches, choosing, leaving, and
creation checks (DE pp. 46, 83, 203, 243-246)."""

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
    Character,
    Grant,
    SagaInfo,
    TakenEntry,
)
from .context import RuleContext
from .creation import Check, Mark, worst
from .grants import (
    Gift,
    Pick,
    all_given,
    check_picks,
    compared,
    fits_slot,
    give,
    holds_a_stray,
    how_answered,
    why_unchecked,
)
from .houses import join_house, take_and_settle_house
from .modifiers import created_house, held_entries, other_house
from .taking import (
    as_created,
    limit_reached,
    release_grants,
    remove_grants,
    with_copy_ids,
)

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


def _allowance_joins_house(context: RuleContext) -> bool:
    allowed = context.allowance
    return allowed is not None and allowed.joins_a_house


def has_tradition_house(context: RuleContext) -> bool:
    """Whether the character receives a tradition's House package and required
    checks: a type that joins a House, created by a House declaring traditions
    (including a Guest of House Criamon whose House of Origin is one)."""
    if not _allowance_joins_house(context):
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
        and not belongs_to_tradition(context.character, tradition.id)
    ):
        raise ValueError("That tradition isn't offered in this saga.")


def gives_a_tradition(context: RuleContext, giver: House | None) -> bool:
    """Whether joining `giver` lets them choose a tradition with it, for what
    the House gives one of its members."""
    return bool(giver and giver.has_traditions) and _allowance_joins_house(context)


def similar_entries(catalog: Catalog, gift: EntryRef) -> tuple[VirtueOrFlaw, ...]:
    """What may take the place of `gift` where a tradition says "or similar",
    in one of the ways it may be taken, for the troupe to judge (DE p. 245)."""
    known = catalog.get(gift.id)
    if not isinstance(known, VirtueOrFlaw):
        return ()
    return tuple(
        entry
        for entry in catalog.entries.values()
        if isinstance(entry, VirtueOrFlaw)
        and entry.id != gift.id
        and not entry.grants.choices
        and (entry.kind, entry.size) == (known.kind, known.size)
        and known.category in entry.all_categories
    )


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


def _strip_before_house(
    context: RuleContext,
    tradition: MagicalTradition,
    gifts: tuple[Gift, ...],
    required_picks: tuple[Pick, ...],
    house_picks: tuple[Pick, ...],
) -> Character:
    """Remove old `by_tradition` grants that will not stay before `join_house`
    runs, so they never block a House gift while matching copies stay intact
    when re-choosing the same tradition."""
    if not belongs_to_tradition(context.character, tradition.id):
        return remove_grants(context.character, _by_tradition)
    before = with_copy_ids(context.character)
    house_ids = {pick.entry.id for pick in house_picks}
    goes = [
        t
        for t in before.virtues_and_flaws
        if t.grant and t.grant.by_tradition and context.catalog.get(t.id) is not None
    ]
    for given in all_given(context.catalog, gifts, required_picks):
        if given.entry.id in house_ids:
            continue
        if (again := given.held_in(context.catalog, goes)) is not None:
            goes.remove(again)
    if not goes:
        return before
    return remove_grants(before, copy_ids={taken.copy_id for taken in goes})


def _existing_house_picks(
    catalog: Catalog,
    character: Character,
    tradition: MagicalTradition | None,
) -> tuple[Pick, ...]:
    """Carry forward valid held House slot answers when `ChooseHouse` is
    submitted with no picks for a character already in a listed tradition."""
    by_slot = (
        {gift.slot: gift for gift in tradition.house_gifts}
        if tradition and tradition.house_gifts
        else None
    )
    carried: list[Pick] = []
    for taken in character.virtues_and_flaws:
        grant = taken.grant
        if not (grant and grant.by_house and grant.choice in HOUSE_SLOT_KEYS):
            continue
        if catalog.get(taken.id) is None:
            continue
        ref = catalog.ref_of(taken)
        if by_slot is None:
            carried.append(Pick(choice=grant.choice, entry=ref, realm=taken.realm))
            continue
        gift = by_slot.get(grant.choice)
        if gift is not None and (
            ref == gift.entry
            or (gift.or_similar and _is_similar_entry(catalog, gift.entry, ref))
        ):
            carried.append(Pick(choice=grant.choice, entry=ref, realm=taken.realm))
    return tuple(carried)


def _existing_required_picks(
    catalog: Catalog, character: Character, tradition: MagicalTradition
) -> tuple[Pick, ...]:
    """Carry forward currently held loaded `by_tradition` choice answers when
    `ChooseHouse` reapplies the character's existing tradition with no new
    required picks."""
    keys = {choice.key for choice in tradition.required.choices}
    return tuple(
        Pick(
            choice=taken.grant.choice,
            entry=catalog.ref_of(taken),
            realm=taken.realm,
        )
        for taken in character.virtues_and_flaws
        if taken.grant
        and taken.grant.by_tradition
        and taken.grant.by == tradition.id
        and taken.grant.choice in keys
        and catalog.get(taken.id) is not None
    )


def entries_of_tradition(tradition: MagicalTradition) -> tuple[EntryRef, ...]:
    """Each Virtue and Flaw `tradition` names, once: what the House gives for
    it, what it requires, and what it suggests."""
    required = tradition.required
    named = (
        *(gift.entry for gift in tradition.house_gifts),
        *required.entries,
        *(flaw.entry for flaw in required.flaws),
        *(ref for pick in required.picks for ref in pick.options),
        *(EntryRef(id=slot.entry) for slot in required.slots if slot.entry),
        *tradition.suggested,
    )
    return tuple(dict.fromkeys(named))


def _is_offered_by_tradition(
    catalog: Catalog, tradition: MagicalTradition, entry: EntryRef
) -> bool:
    """Whether `entry` is named among `tradition`'s suggested, House, or
    required entries (or is a valid 'or similar' swap for a House entry)."""
    if entry.id in {ref.id for ref in entries_of_tradition(tradition)}:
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
        character = take_and_settle_house(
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
    """Shared In Creation path for House + tradition changes: strip stale
    `by_tradition` grants first, then apply House gifts, required entries, and
    suggested entries in order."""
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
    character = _strip_before_house(context, tradition, gifts, required_picks, resolved)
    if rejoin_house or tradition.house_gifts or house_picks:
        character = join_house(
            replace(context, character=character), house, resolved, origin
        )
    character = replace(character, tradition_id=tradition.id, tradition_name="")
    character = give(
        replace(context, character=character),
        gifts,
        required_picks,
        _by_tradition,
        keep_existing=True,
        take=take_and_settle_house,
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
    entries); members with a tradition-bearing House's benefits also receive
    House entries (as House gifts) and paid required entries (marked
    `by_tradition`, leaving any already-held copies unmarked).
    """
    _check_tradition_inputs(context, tradition, tradition_name)
    character = context.character
    if character.play_state == "In Play":
        if picks or house_picks or suggested:
            raise ValueError("In Play, changing tradition changes membership alone.")
        new_id = tradition.id if tradition else None
        updated = (
            release_grants(character, _by_tradition)
            if new_id != character.tradition_id
            else character
        )
        return replace(
            updated,
            tradition_id=new_id,
            tradition_name=tradition_name,
        )
    effective_house = created_house(context) or character.house
    if effective_house and context.catalog.get(effective_house) is None:
        raise ValueError(
            "Their House isn't in play, so their tradition can't be changed here."
        )
    if not has_tradition_house(context):
        if picks or house_picks:
            raise ValueError(
                "Only a magus of a House with traditions takes tradition picks."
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
    keeps existing tradition membership (reapplying a loaded listed tradition
    so its House gifts and required entries stay filled). Leaving a House with
    traditions keeps membership as an outsider while removing `by_tradition`
    entries before applying the new House's gifts."""
    _check_tradition_inputs(context, tradition, tradition_name)
    if clear_tradition and (
        tradition is not None or tradition_name or tradition_picks or suggested
    ):
        raise ValueError("Cannot clear and choose a tradition at the same time.")
    giver = origin or house
    if not gives_a_tradition(context, giver):
        if (
            tradition is not None
            or tradition_name
            or clear_tradition
            or tradition_picks
            or suggested
        ):
            raise ValueError(
                "A tradition can only be chosen with a House that has traditions here."
            )
        cleaned = remove_grants(context.character, _by_tradition)
        return join_house(replace(context, character=cleaned), house, picks, origin)
    if tradition is None and not tradition_name and not clear_tradition:
        if (current := character_tradition(context)) is not None:
            carried_house = picks or _existing_house_picks(
                context.catalog, context.character, current
            )
            carried_req = tradition_picks or _existing_required_picks(
                context.catalog, context.character, current
            )
            return _apply_house_and_tradition(
                context,
                house,
                origin,
                tradition=current,
                tradition_name="",
                house_picks=carried_house,
                required_picks=carried_req,
                suggested=suggested,
                rejoin_house=True,
            )
        if tradition_picks or suggested:
            raise ValueError("No listed tradition was chosen for those picks.")
        carried = picks or (
            _existing_house_picks(context.catalog, context.character, None)
            if context.character.tradition_id is not None
            and house is not None
            and house.id == context.character.house
            else ()
        )
        return join_house(context, house, carried, origin)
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
        slot_name = _SLOT_LABELS[gift.slot]
        if taken is None:
            expected = catalog.label(gift.entry)
            yield (
                "✘",
                f"{slot_name}: {tradition.label()} calls for {expected}.",
            )
            continue
        if catalog.ref_of(taken) == gift.entry:
            continue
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
    counted_taken = [
        taken for _, taken in held if not (taken.grant and taken.grant.by_house)
    ]
    missing: list[EntryRef] = []
    for ref in tradition.required.entries:
        if not any(catalog.are_alike(taken, ref) for taken in counted_taken):
            missing.append(ref)
    for flaw in tradition.required.flaws:
        if not _choice_matches(flaw, held, catalog):
            missing.append(flaw.entry)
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
    any non-House copy that fits it (so pre-existing paid copies satisfy it)."""
    marked = [
        taken
        for _, taken in held
        if taken.grant and taken.grant.by_tradition and taken.grant.choice == choice.key
    ]
    eligible = [
        (entry, taken)
        for entry, taken in held
        if not (taken.grant and taken.grant.by_house)
    ]
    if marked:
        if (
            isinstance(choice, OpenSlot)
            and choice.or_minors > 1
            and len(marked) < choice.or_minors
            and not any(
                entry.size == choice.size
                for entry, taken in eligible
                if taken in marked
            )
        ):
            extra = [
                taken
                for entry, taken in eligible
                if taken not in marked
                and entry.size != choice.size
                and fits_slot(choice, entry, taken)
            ]
            return [*marked, *extra[: choice.or_minors - len(marked)]]
        return marked
    if isinstance(choice, OpenSlot):
        exact = [
            taken
            for entry, taken in eligible
            if fits_slot(choice, entry, taken) and entry.size == choice.size
        ]
        if exact:
            return exact[:1]
        minors = [taken for entry, taken in eligible if fits_slot(choice, entry, taken)]
        limit = max(1, choice.or_minors)
        return minors[:limit]
    if isinstance(choice, PickOne):
        return [
            taken
            for _, taken in eligible
            if any(catalog.are_alike(taken, opt) for opt in choice.options)
        ][:1]
    direct = [taken for _, taken in eligible if catalog.are_alike(taken, choice.entry)]
    if direct:
        return direct[:1]
    if choice.substitute:
        return [taken for entry, taken in eligible if fits_slot(choice, entry, taken)][
            :1
        ]
    return []


def _check(
    *parts: tuple[Mark, str], tradition: MagicalTradition | None = None
) -> Check:
    return Check(
        step="Tradition",
        mark=worst(mark for mark, _ in parts),
        words=" ".join(words for _, words in parts if words),
        citation=tradition.citation if tradition else TRADITION_CITATION,
    )
