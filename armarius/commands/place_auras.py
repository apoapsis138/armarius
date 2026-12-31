"""The aura of a saved Place on the saga's date, worked out on the host, and what
whoever asked may be told of it."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from itertools import takewhile

from ..calendarium import falls_on
from ..catalog import Catalog
from ..records import CalendarEntry, Place
from ..rules import ActingAura, AuraChanges, Sway, Today, sway_over
from ..seats import Viewer, as_seen, can_read, seen
from ..store import SagaReads
from .calendar_entries import kinds_on
from .command import Refusal


@dataclass(frozen=True, slots=True)
class AtPlace:
    """A Place of the saga a roll is made at. Its aura is the host's to say."""

    place_id: str


def aura_at(
    place_id: str, saga: SagaReads, catalog: Catalog, viewer: Viewer
) -> tuple[ActingAura, ActingAura]:
    """The aura there now, whole and as `viewer` may be told of it. Refusal, in
    the same words, for a Place they can't read and for none.

    Both are always worked out, so the time taken doesn't tell whether something
    is hidden. They always agree on the rating, which every total shows."""
    found = seen(viewer, saga, place_id)
    if found is None or not isinstance(found.record, Place):
        raise Refusal("There is no such Place to make the roll at.")
    places = tuple(_outward(found.record, saga))
    shown = tuple(
        as_seen(
            each,
            viewer.standing(each),
            lambda linked: seen(viewer, saga, linked) is not None,
        ).record
        for each in takewhile(lambda each: can_read(viewer, each), places)
    )
    changes: AuraChanges = {}
    whole = sway_over(places, _today(saga, catalog), changes)
    read = sway_over(
        shown,
        _today(saga, catalog, viewer),
        # The saga's changes are its storyguides' to read.
        changes if viewer.role == "storyguide" else {},
    )
    aura = ActingAura(
        realm=whole.realm,
        rating=whole.rating,
        in_regio=whole.in_regio,
        because_of=whole.because_of,
    )
    return aura, replace(
        aura,
        because_of=read.because_of if _is_same(read, whole) else (),
        realm_told=any(
            each.id == whole.place_id and whole.realm in {a.realm for a in each.auras}
            for each in shown
        ),
        regio_told=any(each.relation == "regio" for each in shown),
    )


def _is_same(one: Sway, other: Sway) -> bool:
    """Whether they are the same aura at the same rating, whatever gives it."""
    return replace(one, because_of=(), in_regio=False) == replace(
        other, because_of=(), in_regio=False
    )


def _outward(place: Place, saga: SagaReads) -> Iterator[Place]:
    """It, and each Place it is inside in turn. The store refuses a loop."""
    yield place
    while place.parent_id is not None:
        place = saga.get(Place, place.parent_id).record
        yield place


def _today(saga: SagaReads, catalog: Catalog, viewer: Viewer | None = None) -> Today:
    """The saga's date, made what it is by every Calendar entry, or by those
    `viewer` can read."""
    date = saga.info().date
    return Today(
        kinds=kinds_on(date, saga, catalog, viewer),
        named_days={
            each.id: each.name for each in catalog.named_days if falls_on(each, date)
        },
        entries={
            each.record.id: each.record.name
            for each in saga.find(CalendarEntry)
            if falls_on(each.record, date)
            and (viewer is None or can_read(viewer, each.record))
        },
    )
