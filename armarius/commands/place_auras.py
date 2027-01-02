"""The auras of saved Places on the saga's date, worked out on the host, and what
whoever asked may be told of them."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from functools import partial
from itertools import takewhile

from ..calendarium import falls_on
from ..catalog import Catalog
from ..records import CalendarEntry, Place
from ..rules import (
    NO_AURA,
    ActingAura,
    AuraToday,
    Sway,
    Today,
    aura_changes_of,
    aura_today,
    holder_of,
    strongest,
    sway_over,
)
from ..seats import Seen, Viewer, as_seen, can_read, seen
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

    Both are worked out even with nothing hidden. They always agree on the
    rating, which every total shows."""
    found = seen(viewer, saga, place_id)
    if found is None or not isinstance(found.record, Place):
        raise Refusal("There is no such Place to make the roll at.")
    places = tuple(
        _outward(found.record, lambda parent: saga.get(Place, parent).record)
    )
    shown = _shown(places, saga, viewer)
    changes = aura_changes_of(saga.info())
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
        in_regio=whole.in_regio and whole.rating > 0,
        because_of=whole.because_of,
    )
    return aura, replace(
        aura,
        # Another reason they could give for the same rating isn't what gave it.
        because_of=whole.because_of
        if replace(read, in_regio=whole.in_regio) == whole
        and read.given_by == whole.given_by
        else (),
        realm_told=any(
            each.id == whole.place_id and whole.realm in {a.realm for a in each.auras}
            for each in shown
        ),
        regio_told=any(each.relation == "regio" for each in shown),
    )


def usual_sway(place: Place, saga: SagaReads, viewer: Viewer | None = None) -> Sway:
    """What holds sway there whatever the day; as the saga has it, or as far as
    what `viewer`, who can read the Place, may read says."""
    places = tuple(_outward(place, lambda parent: saga.get(Place, parent).record))
    if viewer is not None:
        places = _shown(places, saga, viewer)
    return sway_over(places, Today(), {})


def season_aura(
    place_id: str | None, saga: SagaReads, viewer: Viewer | None = None
) -> ActingAura:
    """The aura a season spent there is spent in, which is its usual one, as a season
    is many days. Without a `viewer` it is whole, for working the season out and
    never for whoever asks; for one, it is what they may read, and nothing says
    that there is more."""
    found = saga.look_up(place_id) if place_id else None
    if found is None or not isinstance(found.record, Place):
        return NO_AURA
    if viewer is not None and not can_read(viewer, found.record):
        return NO_AURA
    usual = usual_sway(found.record, saga, viewer)
    return ActingAura(
        realm=usual.realm,
        rating=usual.rating,
        in_regio=usual.in_regio and usual.rating > 0,
    )


def church_quality(
    place_id: str | None, saga: SagaReads, viewer: Viewer | None = None
) -> int | None:
    """The Divine aura that holds sway there whatever the day, which is what Worship
    is worth (DE p. 378). None alike where another does, where there is none and
    where there is no such Place, and for a `viewer` who can't read all of that.

    To one who doesn't run the Place, only an aura of its own counts: that it has the
    aura of the Place it is inside would tell them that none of its own is hidden."""
    with saga.snapshot():
        found = saga.look_up(place_id) if place_id else None
        if found is None or not isinstance(found.record, Place):
            return None
        whole = usual_sway(found.record, saga)
        if viewer is not None:
            if not can_read(viewer, found.record):
                return None
            read = usual_sway(found.record, saga, viewer)
            of_its_own = read.place_id == found.record.id
            if not (of_its_own or viewer.runs(found.record)):
                return None
            if (read.place_id, read.realm, read.rating) != (
                whole.place_id,
                whole.realm,
                whole.rating,
            ):
                return None
    return whole.rating if whole.realm == "divine" and whole.rating > 0 else None


def _shown(
    places: tuple[Place, ...], saga: SagaReads, viewer: Viewer
) -> tuple[Place, ...]:
    """`places`, each inside the next, as `viewer` may have them, up to the
    first they can't read."""
    return tuple(
        as_seen(
            each,
            viewer.standing(each),
            lambda linked: seen(viewer, saga, linked) is not None,
        ).record
        for each in takewhile(lambda each: can_read(viewer, each), places)
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class AurasToday:
    """The auras over a Place as one viewer may read them."""

    #: As the viewer may have it.
    place: Seen[Place]
    #: In their Place's order, one that isn't there today included.
    auras: tuple[AuraToday, ...]
    #: Whose auras they are, as the viewer may have it, for one who runs it and
    #: each Place between, in which case the strongest holds sway. None if no aura
    #: is set, or for any other viewer: they are told of the Place's own alone,
    #: and never that another could be there.
    holder: Place | None = None
    #: Whether the viewer runs each Place its auras could come from.
    in_full: bool = False

    @property
    def in_sway(self) -> AuraToday | None:
        return strongest(self.auras) if self.in_full else None


def auras_today(
    saga: SagaReads, catalog: Catalog, viewer: Viewer
) -> dict[str, AurasToday]:
    """The auras now of each Place `viewer` can read, by its id. The ratings are
    the day's own whoever asks, and the reasons only those `viewer` can read."""
    places = {each.record.id: each.record for each in saga.find(Place)}
    whole, read, changes = (
        _today(saga, catalog),
        _today(saga, catalog, viewer),
        aura_changes_of(saga.info()),
    )
    found: dict[str, AurasToday] = {}
    for place in places.values():
        if not can_read(viewer, place):
            continue
        # A Place inside one they can't read is to them inside none.
        around = _outward(place, places.__getitem__)
        line = [*takewhile(partial(can_read, viewer), around)]
        run = [*takewhile(viewer.runs, line)]
        shown, *over = (
            as_seen(
                each,
                viewer.standing(each),
                lambda linked: linked in places and can_read(viewer, places[linked]),
            )
            for each in line
        )
        own = {each.realm: each for each in place.auras}
        holder = holder_of([each.record for each in (shown, *over)][: len(run)])
        # Which it is may not turn on what is there that they can't read.
        if holder is None and len(run) < len(line):
            told = [
                replace(
                    aura_today(own[each.realm], whole, changes),
                    aura=each,
                    because_of=(),
                    given_by=(),
                )
                for each in shown.record.auras
            ]
            found[place.id] = AurasToday(place=shown, auras=tuple(told))
            continue
        found[place.id] = AurasToday(
            place=shown,
            auras=tuple(
                _as_read(
                    aura_today(each, whole, changes), aura_today(each, read, changes)
                )
                for each in (holder.auras if holder else ())
            ),
            holder=holder,
            in_full=True,
        )
    return found


def _as_read(true: AuraToday, read: AuraToday) -> AuraToday:
    """`true`, without its reasons unless they are those of `read`, what its
    reader could work out: another for the same rating isn't what gave it."""
    if read == true and read.given_by == true.given_by:
        return true
    return replace(true, because_of=(), given_by=())


def _outward(place: Place, find: Callable[[str], Place]) -> Iterator[Place]:
    """It, and each Place it is inside in turn. The store refuses a loop."""
    yield place
    while place.parent_id is not None:
        place = find(place.parent_id)
        yield place


def _today(saga: SagaReads, catalog: Catalog, viewer: Viewer | None = None) -> Today:
    """The saga's date, made what it is by every Calendar entry, or by those
    `viewer` can read."""
    date = saga.info().date
    return Today(
        kinds=kinds_on(date, saga, catalog, viewer),
        events={
            each.id: each.name
            for each in catalog.events
            if falls_on(each.recurrence, date)
        },
        entries={
            each.record.id: each.record.name
            for each in saga.find(CalendarEntry)
            if falls_on(each.record.recurrence, date)
            and (viewer is None or can_read(viewer, each.record))
        },
    )
