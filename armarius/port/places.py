"""The saga's Places as one viewer may have them: each under the one it is
inside, with its usual aura and today's.

Someone who reads every aura over a Place is told which holds sway, and why. Any
other viewer is told only of the auras of its own that they know, and reads a
Place with a hidden one as they do a Place with none.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import Final

from ..catalog import Catalog
from ..commands import AurasToday, auras_today
from ..records import UNNAMED, Aura, Covenant, DayKind, Place
from ..rules import AuraToday
from ..seats import FIELDS, Seen, Viewer
from ..store import SagaReads
from .forms import Act
from .place_form import DeletePlaceForm, EditPlaceForm, NewPlaceForm
from .sheet import Entry, Fact, SectionView, Summary

#: What is said of a Place where no aura is known of; and where there is none,
#: which only someone who reads them all can be told.
NOTHING, NO_AURA_THERE = "—", "Mundane"
_NEW, _EDIT, _DELETE = "New Place", "Edit Place", "Delete"
#: When an aura has a rating of its own for a kind of day.
_ON: Final[Mapping[DayKind, str]] = {
    "sunday": "on a Sunday",
    "holy_day": "on a holy day",
    "evil_day": "on an evil day",
    "easter_saturday": "on Easter Saturday",
    "night": "at night",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class PlacesView:
    """Each Place comes right after the one it is inside, or after another
    inside that one."""

    listed: SectionView
    #: How many Places each of the entries is inside, in their order.
    depths: tuple[int, ...]


def places_view(
    found: Mapping[str, AurasToday],
    covenants: Iterable[Seen[Covenant]],
    viewer: Viewer,
) -> PlacesView | None:
    """The Places `found` for `viewer`; None for a player who knows of none."""
    runs = viewer.role == "storyguide"
    if not found and not runs:
        return None
    inside = _by_parent(found)
    stands: dict[str, list[str]] = {}
    for each in covenants:
        if each.record.place_id:
            stands.setdefault(each.record.place_id, []).append(
                each.record.name or UNNAMED
            )
    for parent, children in inside.items():
        stands.setdefault(parent, []).extend(each.name for each in children)
    drawn = [*_in_order(inside)]
    columns = ("Place", "Usual aura", "Aura today") if runs else ("Place", "Aura today")
    return PlacesView(
        listed=SectionView(
            key="places",
            title="Places",
            columns=columns,
            entries=tuple(
                _entry(found[place.id], found, stands.get(place.id, []), viewer)
                for place, _ in drawn
            ),
            empty="No Places yet. New Place makes the first one.",
            acts=(Act(label=_NEW, form=NewPlaceForm()),) if runs else (),
        ),
        depths=tuple(depth for _, depth in drawn),
    )


def _by_parent(found: Mapping[str, AurasToday]) -> dict[str, list[Place]]:
    """The Places inside each one, by its id and by name; those inside none the
    viewer can read are under no id."""
    inside: dict[str, list[Place]] = {}
    for each in sorted(
        (each.place.record for each in found.values()),
        key=lambda place: (place.name.casefold(), place.id),
    ):
        inside.setdefault(each.parent_id or "", []).append(each)
    return inside


def _in_order(inside: Mapping[str, list[Place]]) -> Iterator[tuple[Place, int]]:
    """Each Place, those inside it next, and how deep it is."""
    rest = [(each, 0) for each in reversed(inside.get("", ()))]
    while rest:
        place, depth = rest.pop()
        yield place, depth
        rest += [(each, depth + 1) for each in reversed(inside.get(place.id, ()))]


def _entry(
    over: AurasToday, found: Mapping[str, AurasToday], stands: list[str], viewer: Viewer
) -> Entry:
    place, runs = over.place.record, viewer.role == "storyguide"
    regio = place.relation == "regio"
    usual = [_said(each.aura.realm, each.aura.rating) for each in over.auras]
    if over.in_full:
        most = max(over.auras, key=lambda each: each.aura.rating, default=None)
        usual = [_said(most.aura.realm, most.aura.rating)] if most else []
        usual = [each for each in usual if most and most.aura.rating]
    none = NO_AURA_THERE if over.in_full else NOTHING
    now = _now(over)
    parent = found[place.parent_id].place.record.name if place.parent_id else ""
    how = "Regio inside" if regio else "Inside"
    return Entry(
        key=place.id,
        cells=(
            f"{place.name} (regio)" if regio else place.name,
            *(["; ".join(usual) or none] if runs else []),
            now,
        ),
        alone=place.name,
        details=Summary(
            title=place.name,
            subtitle=f"{how} {parent}" if parent else "",
            facts=(
                *(_in_full(over) if over.in_full else [_fact("Aura today", now)]),
                *([_fact("Stands here", ", ".join(stands) or NOTHING)] if runs else []),
            ),
        ),
        acts=(
            Act(
                label=_EDIT,
                form=EditPlaceForm(place_id=place.id),
                in_full=f"Edit {place.name}",
            ),
            Act(
                label=_DELETE,
                form=DeletePlaceForm(place_id=place.id),
                in_full=f"Delete {place.name}",
                intent="take_off",
            ),
        )
        if viewer.runs(place)
        else (),
    )


def with_aura(over: AurasToday) -> str:
    """The Place by name, with any aura of today's the viewer knows of."""
    name, now = over.place.record.name or UNNAMED, _now(over)
    return name if now == NOTHING else f"{name} ({now})"


def places_known(saga: SagaReads, viewer: Viewer, catalog: Catalog) -> dict[str, str]:
    """Each Place `viewer` knows of, by id, said with its aura."""
    with saga.snapshot():
        auras = auras_today(saga, catalog, viewer).values()
    known = {each.place.record.id: with_aura(each) for each in auras}
    return dict(sorted(known.items(), key=lambda each: each[1].casefold()))


def _now(over: AurasToday) -> str:
    """The aura in sway today, or each the viewer knows of."""
    if over.in_full:
        held = over.in_sway
        return _said(held.aura.realm, held.rating) if held else NO_AURA_THERE
    there = [_said(e.aura.realm, e.rating) for e in over.auras]
    return "; ".join(there) or NOTHING


def _in_full(over: AurasToday) -> Iterator[Fact]:
    """All there is to say of the auras there, for who may read every one."""
    held, holder = over.in_sway, over.holder
    yield _fact("Holds sway today", _now(over))
    if held and (why := _why(held)):
        yield _fact("Why", why[0].upper() + why[1:])
    elif held is None:
        gone = [
            f"{_said(each.aura.realm, each.rating)}, {why}"
            for each in over.auras
            if (why := _why(each))
        ]
        if gone:
            yield _fact("Why", "; ".join(gone))
    if holder is None:
        return
    if holder.id != over.place.record.id:
        yield _fact("From", holder.name)
    for each in over.auras:
        if each.rating and each is not held:
            why = _why(each)
            knows = _players_know(holder, each.aura)
            yield _fact(
                "Other aura",
                f"{_said(each.aura.realm, each.rating)}{f' ({why})' if why else ''}, "
                f"players {'know' if knows else "don't know"}",
            )
    if over.auras:
        usual = (
            _said(each.aura.realm, each.aura.rating)
            + ("" if _players_know(holder, each.aura) else ", players don't know")
            for each in over.auras
        )
        yield _fact("Usual", "; ".join(usual))


def _why(aura: AuraToday) -> str:
    """Why it isn't at its usual rating today; empty if it is, or if the viewer
    can't be told."""
    if not aura.because_of:
        return ""
    if not aura.given_by:
        return f"{', '.join(aura.because_of)}, {aura.rating - aura.aura.rating:+d}"
    kinds: list[DayKind] = [each.day_kind for each in aura.given_by if each.day_kind]
    days = [_ON[each] for each in kinds] or [f"on {each}" for each in aura.because_of]
    return f"its own rating {' and '.join(days)}"


def _players_know(holder: Place, aura: Aura) -> bool:
    return holder.known and FIELDS[Aura].shows(aura)


def _said(realm: str, rating: int) -> str:
    return f"{realm.capitalize()} {rating}"


def _fact(label: str, value: str) -> Fact:
    return Fact(label=label, value=value)
