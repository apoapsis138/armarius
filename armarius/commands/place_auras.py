"""The auras of saved Places on the saga's date, worked out on the host, and what
whoever asked may be told of them."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import partial
from itertools import takewhile

from ..calendarium import falls_on
from ..catalog import Catalog
from ..records import CalendarEntry, Place
from ..rules import (
    ActingAura,
    AuraChanges,
    AuraToday,
    Today,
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
    places = tuple(_outward(found.record, saga))
    shown = tuple(
        as_seen(
            each,
            viewer.standing(each),
            lambda linked: seen(viewer, saga, linked) is not None,
        ).record
        for each in takewhile(lambda each: can_read(viewer, each), places)
    )
    changes = _changes()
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
        _changes(),
    )
    found: dict[str, AurasToday] = {}
    for place in places.values():
        if not can_read(viewer, place):
            continue
        # A Place inside one they can't read is to them inside none.
        line = [*takewhile(partial(can_read, viewer), _line_of(place, places))]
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


def _changes() -> AuraChanges:
    """How much each kind of day moves each realm's auras in the saga."""
    return {}


def _line_of(place: Place, places: Mapping[str, Place]) -> Sequence[Place]:
    """It, and each Place it is inside in turn, out of `places`."""
    line = [place]
    while line[-1].parent_id is not None:
        line.append(places[line[-1].parent_id])
    return line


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
