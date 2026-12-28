"""How others feel a character's Gift, or what is like it (DE pp. 203-205
and 488-489).

Pattern: one plain function, `gift_line`, answers for a holder and the other
person, so that whatever is based on social interaction agrees.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import NamedTuple

from ..catalog import (
    DE_BOOK,
    Ability,
    BarredFrom,
    BeingKind,
    CatalogEntry,
    Citation,
    FeltAs,
    GiftManner,
    IgnoresTheGift,
    Tradition,
    TrainedIn,
)
from ..records import SupernaturalRealm
from .breakdown import Line
from .context import GiftExcuse, OtherPerson, RuleContext
from .modifiers import facts_in_force, has_the_gift, held_entries

GIFT_CITATION = Citation(book=DE_BOOK, page=204, verified=True)

USED_TO_THEM = GiftExcuse(words="used to them", citation=GIFT_CITATION)
#: The kinds of being that neither it nor Magical Air bothers.
UNBOTHERED: dict[BeingKind, GiftExcuse] = {
    "demons": GiftExcuse(
        words="demons aren't bothered",
        citation=Citation(book=DE_BOOK, page=205, verified=True),
    ),
    "divine_beings": GiftExcuse(
        words="divine beings aren't bothered",
        citation=Citation(book=DE_BOOK, page=488, verified=True),
    ),
}

#: The kind of being that whoever is tied to a realm counts as (DE p. 139).
KIND_OF_REALM: dict[SupernaturalRealm, BeingKind] = {
    "divine": "divine_beings",
    "faerie": "faeries",
    "infernal": "demons",
    "magic": "magical_creatures",
}


#: What a roll calls each manner, the one that replaces every other first:
#: Magical Air is only for whoever has no Gift, and its Blatant form is for
#: either (DE p. 120).
_LABELS: dict[GiftManner, str] = {
    "blatant_magical_air": "Magical Air (Blatant)",
    "magical_air": "Magical Air",
    "blatant_gift": "Gift (Blatant)",
    "gentle_gift": "Gift (Gentle)",
    "the_gift": "Gift",
}
_NEEDS_THE_GIFT: tuple[GiftManner, ...] = ("blatant_gift", "gentle_gift", "the_gift")


class _Felt(NamedTuple):
    label: str
    amount: int
    source: CatalogEntry
    citation: Citation


def other_person(context: RuleContext) -> OtherPerson:
    """What `context`'s character is to someone who deals with them. One is a
    mundane human unless a Supernatural Virtue or Flaw ties them to a realm
    (DE pp. 69, 86, 139, 148)."""
    kinds: set[BeingKind] = {
        KIND_OF_REALM[entry.own_realm or taken.realm or "magic"]
        for entry, taken in held_entries(context)[0]
        if entry.may_have_a_realm(taken)
    }
    parma = _usable_parma(context)
    ignoring = [entry for entry, *_ in facts_in_force(context, IgnoresTheGift)]
    protections = [
        *(
            GiftExcuse(words="unaffected by it", citation=entry.citation)
            for entry in ignoring[:1]
        ),
        *(
            [GiftExcuse(words=f"protected by {parma.name}", citation=parma.citation)]
            if parma
            else []
        ),
    ]
    if not kinds:
        kinds.add("mundane_humans")
    gifted = has_the_gift(context)
    training: frozenset[Tradition] = frozenset(
        fact.target for *_, fact in facts_in_force(context, TrainedIn) if gifted
    )
    return OtherPerson(
        kinds=frozenset(kinds),
        has_the_gift=gifted,
        trained_in=training,
        covenant_id=context.character.covenant_id,
        house=context.character.house,
        protections=tuple(protections),
        has_parma=parma is not None,
    )


def gift_line(context: RuleContext) -> Line | None:
    """The one line The Gift, or what is like it, adds to a total based on
    social interaction with `context.other`: None with nobody, or for whoever has
    neither. One of 0 says why, unless whoever asked may not read why, and one
    that would tell them what they may not read is None."""
    other, felt = context.other, _felt(context)
    if other is None or felt is None:
        return None
    label, amount, source, citation = felt
    if amount and (excuses := tuple(_excuses(context, other))):
        read = excuses if other.as_read is None else _excuses(context, other.as_read)
        # Theirs alone: that another of them isn't so would tell them why.
        why = next(iter(read), None)
        words = why.words if why else "doesn't affect them"
        citation = why.citation if why else GIFT_CITATION
        label, amount = f"{label}, {words}", 0
    elif amount and other.as_read and any(_excuses(context, other.as_read)):
        return None
    return Line(
        source_id=source.id,
        label=label,
        amount=amount,
        citation=citation,
        for_other_person=True,
    )


def _felt(context: RuleContext) -> _Felt | None:
    """How their Gift is felt, or what they have like it."""
    said = {
        fact.manner: (entry, fact.amount)
        for entry, _, fact in facts_in_force(context, FeltAs)
        if fact.amount is not None
    }
    for manner, label in _LABELS.items():
        if manner in said and (manner not in _NEEDS_THE_GIFT or has_the_gift(context)):
            entry, amount = said[manner]
            # What The Gift adds is printed apart from its entry.
            cited = GIFT_CITATION if manner == "the_gift" else entry.citation
            return _Felt(label, amount, entry, cited)
    return None


def _excuses(context: RuleContext, other: OtherPerson) -> Iterator[GiftExcuse]:
    """Each reason that it doesn't bother `other`, first those that nothing
    else about them could make untrue."""
    yield from other.protections
    for entry, _, fact in facts_in_force(context, FeltAs):
        if fact.to in other.kinds:
            yield GiftExcuse(words="inoffensive to them", citation=entry.citation)
    for kind, excuse in UNBOTHERED.items():
        if kind in other.kinds:
            yield excuse
    ours = context.character.covenant_id
    if ours is not None and ours == other.covenant_id and not other.has_the_gift:
        yield USED_TO_THEM


def _usable_parma(context: RuleContext) -> Ability | None:
    """The Ability that protects them from The Gift of others, if they have
    experience in it and nothing bars them from it (DE pp. 146, 169)."""
    barred = (fact.target for *_, fact in facts_in_force(context, BarredFrom))
    if "parma_magica" in barred:
        return None
    for held in context.character.abilities:
        ability = context.catalog.get(held.id)
        if held.xp and isinstance(ability, Ability) and ability.protects_from_the_gift:
            return ability
    return None
