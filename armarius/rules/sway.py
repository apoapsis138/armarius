"""Which aura holds sway over a Place on a day, and at what rating (DE pp.
409-411)."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Final

from ..records import (
    STRONGEST_AURA,
    Aura,
    DayKind,
    DayRating,
    Place,
    Realm,
    SagaInfo,
    SupernaturalRealm,
)

#: How much each kind of day moves each realm's auras in a saga.
AuraChanges = Mapping[tuple[SupernaturalRealm, DayKind], int]


def aura_changes_of(saga: SagaInfo) -> AuraChanges:
    return {(each.realm, each.day_kind): each.amount for each in saga.aura_changes}


#: What each kind of day is called as the reason for a rating.
_KIND_WORDS: Final[Mapping[DayKind, str]] = {
    "sunday": "Sunday",
    "holy_day": "a holy day",
    "evil_day": "an evil day",
    "easter_saturday": "Easter Saturday",
    "night": "night",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Today:
    """What of a day an aura may turn on."""

    kinds: frozenset[DayKind] = frozenset()
    #: The names of the catalog's named days that fall on it, by id.
    named_days: Mapping[str, str] = field(default_factory=dict[str, str])
    #: The names of the saga's Calendar entries that fall on it, by id.
    entries: Mapping[str, str] = field(default_factory=dict[str, str])


@dataclass(frozen=True, slots=True, kw_only=True)
class Sway:
    """The aura that holds sway over a Place. With none, all but `in_regio` is
    at its default."""

    #: The Place whose own aura it is.
    place_id: str | None = None
    realm: Realm = "mundane"
    rating: int = 0
    #: Whether the Place is in a regio, with an aura today or not.
    in_regio: bool = False
    #: What of the day gives it another rating than its usual one.
    because_of: tuple[str, ...] = ()
    #: The aura's own ratings for the day that give it, as two days can share a
    #: name.
    given_by: tuple[DayRating, ...] = field(default=(), compare=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class AuraToday:
    """One aura as a day makes it."""

    aura: Aura
    #: 0 while it isn't there.
    rating: int
    #: What of the day gives it another rating than its usual one.
    because_of: tuple[str, ...] = ()
    #: Its own ratings for the day that give it; none where the saga's changes
    #: do, or its usual rating stands.
    given_by: tuple[DayRating, ...] = field(default=(), compare=False)


def holder_of(places: Sequence[Place]) -> Place | None:
    """The first of `places`, each inside the next, to have auras of its own or
    be marked mundane: its auras are those of every one before it."""
    return next((each for each in places if each.mundane or each.auras), None)


def aura_today(aura: Aura, today: Today, changes: AuraChanges) -> AuraToday:
    rating, because_of, given_by = _rated(aura, today, changes)
    return AuraToday(
        aura=aura,
        rating=rating,
        because_of=because_of if rating != aura.rating else (),
        given_by=given_by,
    )


def strongest(auras: Sequence[AuraToday]) -> AuraToday | None:
    """Which of a Place's auras, in its order, holds sway: the strongest (DE p.
    410), and the first listed of those as strong. None if none is there."""
    most = max(auras, key=lambda each: each.rating, default=None)
    return most if most and most.rating else None


def sway_over(places: Sequence[Place], today: Today, changes: AuraChanges) -> Sway:
    """What holds sway in the first of `places`, each inside the next."""
    in_regio = any(each.relation == "regio" for each in places)
    holder = holder_of(places)
    if holder is None:
        return Sway(in_regio=in_regio)
    held = strongest([aura_today(each, today, changes) for each in holder.auras])
    if held is None:
        return Sway(in_regio=in_regio)
    return Sway(
        place_id=holder.id,
        realm=held.aura.realm,
        rating=held.rating,
        in_regio=in_regio,
        because_of=held.because_of,
        given_by=held.given_by,
    )


def _rated(
    aura: Aura, today: Today, changes: AuraChanges
) -> tuple[int, tuple[str, ...], tuple[DayRating, ...]]:
    """The aura's rating on the day, 0 if it isn't there, the reasons for it, and
    those of its own ratings that give it. One for a named day comes first, then
    one for a kind of day, then its usual rating with the most that the kinds of
    day raise and lower it by."""
    own = [*_for_named_days(aura, today)] or [
        (each, _KIND_WORDS[each.day_kind])
        for each in aura.day_ratings
        if each.day_kind is not None and each.day_kind in today.kinds
    ]
    if own:
        rating = max(
            (each.rating for each, _ in own),
            key=lambda each: (abs(each - aura.rating), each),
        )
        gave = [(each, why) for each, why in own if each.rating == rating]
        words = dict.fromkeys(why for _, why in gave)
        return rating, tuple(words), tuple(each for each, _ in gave)
    if not aura.rating:
        return 0, (), ()
    moved: dict[DayKind, int] = {
        kind: changes.get((aura.realm, kind), 0)
        for kind in _KIND_WORDS
        if kind in today.kinds
    }
    up, down = max((0, *moved.values())), min((0, *moved.values()))
    rating = min(max(aura.rating + up + down, 1), STRONGEST_AURA)
    counted = {up, down} - {0}
    words = tuple(_KIND_WORDS[kind] for kind in moved if moved[kind] in counted)
    return rating, words, ()


def _for_named_days(aura: Aura, today: Today) -> Iterator[tuple[DayRating, str]]:
    for each in aura.day_ratings:
        for names, day in (
            (today.named_days, each.named_day),
            (today.entries, each.entry_id),
        ):
            if day is not None and day in names:
                yield each, names[day]
