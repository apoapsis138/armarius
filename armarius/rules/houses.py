"""Choosing a Hermetic House and what it gives (DE pp. 45-46)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
from typing import Final

from ..catalog import (
    DE_BOOK,
    Catalog,
    Citation,
    CreatedAsAnotherHouse,
    EntryRef,
    Grants,
    House,
    Opens,
    VirtueOrFlaw,
)
from ..records import Character, Chosen, Grant, SupernaturalRealm
from .breakdown import Line
from .context import RuleContext
from .creation import Check, Mark, concept_begun, left_empty, worst
from .grants import (
    Gift,
    Pick,
    check_picks,
    give,
    holds_a_stray,
    how_gifts_stand,
    take_with_gifts,
    why_unchecked,
)
from .modifiers import (
    OtherHouse,
    created_house,
    fact_targets,
    is_opened,
    other_house,
    other_houses,
)
from .taking import remove_grants, with_choices

HOUSE_CITATION = Citation(book=DE_BOOK, page=45, verified=True)
_STRAY: Final[tuple[Mark, str]] = (
    "✘",
    "They still have what a House gave and theirs doesn't. Choosing a House "
    "again, or none, takes it back.",
)
_CANT_JOIN: Final = "Nothing this character has lets them join that House."
_NO_ORIGIN: Final = "Nothing this character has gives them a House of Origin."
_WAS_IN: Final = "Their House of Origin is the House they were in."


def may_join(context: RuleContext, house_id: str) -> bool:
    """Whether everyone of their type is of a House, as a magus is, or they hold
    a Virtue or Flaw that opens this one to them, as Redcap does House Mercere
    (DE p. 105)."""
    return _type_joins_a_house(context) or is_opened(context, house_id)


def is_of_the_order(context: RuleContext) -> bool:
    """Whether they are a member of the Order of Hermes: a magus, or someone
    who may join a House without being one, as a Redcap may (DE pp. 15, 105)."""
    return _type_joins_a_house(context) or _is_let_into_a_house(context)


def _type_joins_a_house(context: RuleContext) -> bool:
    allowed = context.allowance
    return allowed is not None and allowed.joins_a_house


def _is_let_into_a_house(context: RuleContext) -> bool:
    """Whether a Virtue or Flaw they hold opens any House to them. What a House
    gave them can't."""
    opened = fact_targets(_without_gifts(context), Opens)
    return any(isinstance(context.catalog.get(key), House) for key in opened)


def ex_house(name: str, house_id: str | None, catalog: Catalog) -> str:
    """A magus as the Order names them, such as "Severinus ex Bonisagus": by
    `name` alone where their House isn't known."""
    house = catalog.known(house_id or "")
    return f"{name} ex {house.label()}" if isinstance(house, House) else name


def of_house(name: str, house_id: str | None, catalog: Catalog) -> str:
    """The same in a sentence, such as "Severinus of House Bonisagus"."""
    house = catalog.known(house_id or "")
    return f"{name} of House {house.label()}" if isinstance(house, House) else name


def open_houses(context: RuleContext) -> tuple[House, ...]:
    """The Houses they may join, by name. What a House gave them opens none."""
    without = _without_gifts(context)
    houses = (e for e in context.catalog.entries.values() if isinstance(e, House))
    found = (house for house in houses if may_join(without, house.id))
    return tuple(sorted(found, key=House.label))


def given_by_house(context: RuleContext, house: House) -> tuple[Grants, ...]:
    """All the House gives them, which `join_house`'s picks answer."""
    return tuple(gift.grants for gift in _gifts(context, house))


def join_house(
    context: RuleContext,
    house: House | None,
    picks: tuple[Pick, ...],
    origin: House | None = None,
) -> Character:
    """The character in `house`, or in none, with what it gives a magus (DE
    p. 45) in place of what any House gave them before. For one of `house` who
    was created in another, `origin`, that one gives it instead (DE p. 84).
    ValueError if nothing they hold without that lets them join, or lets them
    have been created in another, and for a pick `check_picks` or `give`
    refuses."""
    catalog, without = context.catalog, _without_gifts(context)
    if any(each and not may_join(without, each.id) for each in (house, origin)):
        raise ValueError(_CANT_JOIN)
    giver = origin or house
    gifts = _gifts(context, giver)
    if giver:
        picks = tuple(_made_by(catalog, pick, giver.id) for pick in picks)
    checked = check_picks(catalog, "House", gifts, picks)
    character = replace(context.character, house=house.id if house else None)
    character = give(replace(context, character=character), checked)
    other = _only_other(replace(context, character=character))
    if origin and (other is None or house is None or other.house != house.id):
        raise ValueError(_NO_ORIGIN)
    if other is None:
        return character
    if house and house.id != other.house and _is_from_a_house(other):
        joined = isinstance(catalog.get(other.house), House)
        if not joined or not may_join(without, other.house):
            raise ValueError(_CANT_JOIN)
        character = replace(character, house=other.house)
        return _named(catalog, character, other, house.id)
    return _named(catalog, character, other, origin.id if origin else "")


def _without_gifts(context: RuleContext) -> RuleContext:
    """Them without what a House gave, as that can't let them join one."""
    return replace(context, character=remove_grants(context.character, _by_house))


def _made_by(catalog: Catalog, pick: Pick, giver: str) -> Pick:
    """The `pick` of what the House `giver` gives, as `_given_by` has it.
    ValueError if it names another as the House they were created in."""
    entry = _given_by(catalog, pick.entry, giver)
    if not set(pick.entry.choices) <= set(entry.choices):
        raise ValueError(_WAS_IN)
    return replace(pick, entry=entry)


def _given_by(catalog: Catalog, entry: EntryRef, giver: str) -> EntryRef:
    """`entry` as the House `giver` gives it: one that makes them of another
    House names `giver` as the House they were created in, and one that makes
    them of `giver` names none."""
    known = catalog.get(entry.id)
    if isinstance(known, VirtueOrFlaw):
        for fact in known.facts_of(CreatedAsAnotherHouse):
            choices = tuple(c for c in entry.choices if c.blank != fact.chosen)
            if fact.house != giver:
                choices = (*choices, Chosen(blank=fact.chosen, value=giver))
            entry = replace(entry, choices=choices)
    return entry


def _only_other(context: RuleContext) -> OtherHouse | None:
    """What makes them of one House and created in another. ValueError for two."""
    found = tuple(other_houses(context))
    if len(found) > 1:
        raise ValueError("They have a House of Origin by another Virtue or Flaw.")
    return found[0] if found else None


def picks_apart(
    catalog: Catalog, entry: EntryRef, picks: tuple[Pick, ...]
) -> tuple[tuple[Pick, ...], tuple[Pick, ...]]:
    """The `picks` that answer what `entry` gives, then those `settle_house`
    takes: of one that says they were created in another House, what that House
    gives."""
    known = catalog.get(entry.id)
    if isinstance(known, VirtueOrFlaw) and known.facts_of(CreatedAsAnotherHouse):
        return (), picks
    return picks, ()


def take_and_settle_house(
    context: RuleContext,
    entry: EntryRef,
    picks: tuple[Pick, ...] = (),
    grant: Grant | None = None,
    realm: SupernaturalRealm | None = None,
) -> Character:
    """Take `entry` with its own gifts and settle any House move or House of
    Origin it brings."""
    own, of_house = picks_apart(context.catalog, entry, picks)
    taken = take_with_gifts(context, entry, own, grant=grant, realm=realm)
    return settle_house(context, taken, of_house)


def settle_house(
    before: RuleContext, after: Character, picks: tuple[Pick, ...] = ()
) -> Character:
    """`after`, whose Virtues and Flaws were changed from `before`, in the House
    those now put them in (DE p. 84). Taking what makes them of one House and
    created in another moves them to the one, and the House they were in is the
    other; one who is in it already may name the other, which `picks` answer.
    Losing it puts them back in the House they were created in. Once they are
    In Play, none can be named, one of that House already can't take it, and
    what a House gave them stays as it is. ValueError for that, for another
    House named than the one they were in, or for one by itself."""
    catalog, now = before.catalog, replace(before, character=after)
    had, has = other_house(before), _only_other(now)
    if had and has:
        if (had.held.copy_id, had.origin) != (has.held.copy_id, has.origin) or picks:
            raise ValueError("Choose their House again to change where they are from.")
        return after
    if had:
        left = had.origin and after.house == had.house
        return replace(after, house=had.origin) if left else after
    if has is None:
        return after
    making = after.play_state == "In Creation"
    joined, origin = catalog.get(has.house), catalog.get(has.origin)
    if not making and after.house == has.house:
        name = joined.label() if joined else has.house
        raise ValueError(f"They are already a member of House {name}.")
    if not making and (picks or has.origin):
        raise ValueError("A House of Origin is chosen In Creation.")
    if isinstance(joined, House) and may_join(_without_gifts(now), joined.id):
        if after.house not in (None, joined.id):
            if picks or has.origin not in ("", after.house):
                raise ValueError(_WAS_IN)
            moved = replace(after, house=joined.id)
            return _named(catalog, moved, has, after.house)
        if not making:
            return replace(after, house=joined.id)
        if isinstance(origin, House):
            return join_house(now, joined, picks, origin)
        if not picks:
            return after if after.house else join_house(now, joined, ())
    elif not (picks or has.origin):
        return after
    raise ValueError(_NO_ORIGIN)


def _named(
    catalog: Catalog, character: Character, other: OtherHouse, origin: str
) -> Character:
    """The character with `origin` as the House they were created in, or with
    none named. ValueError for one that can't be."""
    held = catalog.as_chosen(other.held)
    chosen = tuple(each for each in held.choices if each.blank != other.blank)
    if origin:
        chosen = (*chosen, Chosen(blank=other.blank, value=origin))
        catalog.check_choices(EntryRef(id=held.id, choices=chosen))
    return with_choices(character, held.copy_id, chosen)


def _is_from_a_house(other: OtherHouse) -> bool:
    return other.held.grant is not None and other.held.grant.by_house


def check_house(context: RuleContext) -> Check | None:
    """Whether a House is chosen, by someone who may join it, and what it
    gives is held and nothing any other gave."""
    character = context.character
    if character.house is None:
        if holds_a_stray(context, (), _by_house):
            return _check(_STRAY)
        if _type_joins_a_house(context):
            mark = left_empty(begun=concept_begun(character))
            return _check((mark, "None chosen yet."))
        if _is_let_into_a_house(context):
            return _check(("☞", "They may join a House, and are in none."))
        return None
    made_in, other = created_house(context) or character.house, other_house(context)
    house = context.catalog.get(made_in)
    known = house if isinstance(house, House) else None
    parts: list[tuple[Mark, str]] = []
    if not may_join(_without_gifts(context), character.house):
        parts.append(("✘", "Nothing they hold lets them join a House."))
    elif other and other.house != character.house:
        of = context.catalog.known(other.house)
        words = f"{context.catalog.label(other.held)} makes them of House "
        parts.append(("✘", f"{words}{of.label() if of else other.house}."))
    elif other and not other.origin:
        parts.append(("○", other.unnamed))
    if known is None:
        parts.append(why_unchecked(context.catalog, made_in, "House"))
        if holds_a_stray(
            context, (), lambda grant: grant.by_house and grant.by != made_in
        ):
            parts.append(_STRAY)
        return _check(*parts)
    parts.append(("✔", ""))
    gifts = _gifts(context, known)
    if holds_a_stray(context, gifts, _by_house):
        parts.append(_STRAY)
    if not _type_joins_a_house(context):
        return _check(*parts, house=known)
    parts.extend(how_gifts_stand(context, "House", gifts))
    warping = known.warping
    pending = warping and Line(
        source_id=known.id,
        label=f"Warping Point, {warping.condition}",
        amount=warping.points,
        citation=warping.citation,
    )
    return _check(*parts, house=known, pending=(pending,) if pending else ())


def _by_house(grant: Grant) -> bool:
    return grant.by_house


def _gifts(context: RuleContext, house: House | None) -> tuple[Gift, ...]:
    """What the House gives them: nothing unless everyone of their
    type is of one."""
    if house is None or not _type_joins_a_house(context):
        return ()
    mark = Grant(
        by=house.id,
        by_house=True,
        reason=f"House {house.label()}",
        book=house.citation.book,
        page=house.citation.page,
    )
    grants = house.grants

    def named(entries: Iterable[EntryRef]) -> tuple[EntryRef, ...]:
        return tuple(_given_by(context.catalog, each, house.id) for each in entries)

    given = replace(
        grants,
        entries=named(grants.entries),
        picks=tuple(replace(p, options=named(p.options)) for p in grants.picks),
        flaws=tuple(replace(f, entry=named((f.entry,))[0]) for f in grants.flaws),
    )
    return (Gift(grants=given, mark=mark),)


def _check(
    *parts: tuple[Mark, str], house: House | None = None, pending: tuple[Line, ...] = ()
) -> Check:
    return Check(
        step="House",
        mark=worst(mark for mark, _ in parts),
        words=" ".join(words for _, words in parts if words),
        citation=house.citation if house else HOUSE_CITATION,
        pending=pending,
    )
