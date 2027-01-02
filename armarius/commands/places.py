"""What a storyguide does to a Place they run, as Commands.

Whoever reads a refusal or a Diary line may not know of every Place and aura, so
neither says anything of one its reader may not know of."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field, replace

from ..catalog import Event
from ..records import (
    UNNAMED,
    Aura,
    CalendarEntry,
    Covenant,
    DayRating,
    Place,
    PlaceRelation,
    one_line,
)
from ..seats import FIELDS, Viewer, can_read, seen
from ..store import SagaReads
from .command import Change, Command, RecordsRead, Refusal, refuse_unread


@dataclass(frozen=True, slots=True, kw_only=True)
class AddPlace(Command):
    """Add a Place, closed to the players unless it is added known to them."""

    line_kind = "saga"
    read: RecordsRead = field(init=False, default=RecordsRead({}))
    name: str
    parent_id: str | None = None
    relation: PlaceRelation = "inside"
    auras: tuple[Aura, ...] = ()
    mundane: bool = False
    known: bool = False
    #: Whoever adds it, to keep it from the other storyguides; empty for a
    #: Place that is every storyguide's.
    storyguide_id: str = ""

    def apply(self, change: Change) -> str:
        _refuse_unseen_parent(change, self.parent_id)
        try:
            new = Place(
                id="",
                name=one_line(self.name),
                parent_id=self.parent_id,
                relation=self.relation,
                auras=self.auras,
                mundane=self.mundane,
                known=self.known,
                storyguide_id=self.storyguide_id,
            )
        except ValueError as error:
            raise Refusal(str(error)) from error
        _refuse_unknown_days(change, new, None)
        change.write.create(new)
        return f"The Place {new.name} was added."


@dataclass(frozen=True, slots=True, kw_only=True)
class EditPlace(Command):
    """Give a Place this name, these auras in this order, and this Place to be
    inside. Who runs it stays as it is."""

    line_kind = "saga"
    read: RecordsRead
    place_id: str
    name: str
    #: None leaves it inside a Place the asker can't read, as they are shown
    #: that link as None.
    parent_id: str | None = None
    #: The Place it was inside as the asker read it, so that one Revealed since
    #: isn't left by somebody who never saw it there.
    leaves: str | None = None
    relation: PlaceRelation = "inside"
    auras: tuple[Aura, ...] = ()
    mundane: bool = False
    #: Whether the players know of it; None leaves that as it is.
    known: bool | None = None

    def apply(self, change: Change) -> str:
        old = _place(change, self.read, self.place_id)
        try:
            new = replace(
                old,
                name=one_line(self.name),
                parent_id=self._parent(change, old),
                relation=self.relation,
                auras=self.auras,
                mundane=self.mundane,
                known=old.known if self.known is None else self.known,
            )
        except ValueError as error:
            raise Refusal(str(error)) from error
        _refuse_unknown_days(change, new, old)
        change.write.put(new)
        renamed = "" if new.name == old.name else f", and is called {new.name}"
        shown = ("It was Revealed." if new.known else "It was hidden.",)
        return " ".join(
            (
                f"The Place {old.name} was changed{renamed}.",
                *_aura_words(old, new),
                *(shown if new.known != old.known else ()),
            )
        )

    def _parent(self, change: Change, old: Place) -> str | None:
        _refuse_unseen_parent(change, self.parent_id)
        held = old.parent_id
        if held is None or held == self.parent_id:
            return self.parent_id
        if seen(change.viewer, change.saga, held) is None:
            return self.parent_id or held
        if self.leaves != held:
            raise Refusal("What this Place is inside has changed since it was read.")
        return self.parent_id


@dataclass(frozen=True, slots=True, kw_only=True)
class DeletePlace(Command):
    """Take a Place out of the saga. One a covenant stands on, or another
    Place is inside, stays. A season planned at it is left with no Place, which
    whoever reads the plan may never have been shown, so nobody is told."""

    line_kind = "saga"
    read: RecordsRead
    place_id: str

    def apply(self, change: Change) -> str:
        old = _place(change, self.read, self.place_id)
        if holds := place_held(change.saga, change.viewer, old):
            raise Refusal(holds)
        for plan in change.saga.season_plans(place_id=old.id):
            change.write.put(replace(plan.record, place_id=None))
        change.write.delete(Place, old.id)
        return f"The Place {old.name} was deleted."


@dataclass(frozen=True, slots=True, kw_only=True)
class RevealPlace(Command):
    """Show the players a Place, with the auras of it they may know."""

    line_kind = "saga"
    read: RecordsRead
    place_id: str

    def apply(self, change: Change) -> str:
        place = _place(change, self.read, self.place_id)
        if place.known:
            raise Refusal("That Place is already Revealed.")
        change.write.put(replace(place, known=True))
        return f"The Place {place.name} was Revealed."


@dataclass(frozen=True, slots=True, kw_only=True)
class HidePlace(Command):
    """Close a Place to the players again."""

    line_kind = "saga"
    read: RecordsRead
    place_id: str

    def apply(self, change: Change) -> str:
        place = _place(change, self.read, self.place_id)
        if not place.known:
            raise Refusal("That Place is already hidden.")
        change.write.put(replace(place, known=False))
        return f"The Place {place.name} was hidden."


def place_held(saga: SagaReads, viewer: Viewer, place: Place) -> str:
    """Why `place`, which `viewer` runs, can't be deleted, in words that name
    only what `viewer` may know of; empty if nothing holds it."""
    held = [
        (can_read(viewer, record), words) for record, words in _holding(saga, place)
    ]
    if not held:
        return ""
    return cant_be_deleted(
        place.name, held, unseen="something you can't see stands on it or is inside it"
    )


def cant_be_deleted(name: str, held: list[tuple[bool, str]], *, unseen: str) -> str:
    """The refusal to delete what goes by `name`. Each of `held` is something
    that keeps it, in words said only if the asker may read them; `unseen` is
    said once for all the others."""
    clauses = [words for readable, words in held if readable]
    if len(clauses) < len(held):
        clauses.append(unseen)
    *others, last = clauses
    listed = f"{', '.join(others)}, and {last}" if others else last
    return f"{name} can't be deleted: {listed}."


def _holding(saga: SagaReads, place: Place) -> Iterator[tuple[Covenant | Place, str]]:
    """Each record that keeps `place` from being deleted, and how."""
    for stored in saga.find(Covenant):
        if stored.record.place_id == place.id:
            name = stored.record.name or UNNAMED
            yield stored.record, f"the covenant {name} stands on it"
    for stored in saga.find(Place):
        if stored.record.parent_id == place.id:
            yield stored.record, f"the Place {stored.record.name} is inside it"


def _place(change: Change, read: RecordsRead, place_id: str) -> Place:
    refuse_unread(place_id, read)
    if len(read.versions) > 1:
        # The Diary line is read by whoever runs every record that was read.
        raise Refusal("A Place's change reads that Place and nothing else.")
    return change.saga.get(Place, place_id).record


def _refuse_unseen_parent(change: Change, parent_id: str | None) -> None:
    """Refuse a Place the asker can't read, one that isn't there and any other
    kind of record in the same words."""
    if parent_id is None:
        return
    stored = seen(change.viewer, change.saga, parent_id)
    if stored is None or not isinstance(stored.record, Place):
        raise Refusal("There is no such Place to put it inside.")


def _refuse_unknown_days(change: Change, new: Place, saved: Place | None) -> None:
    """Refuse an aura rated for a day there is none of. One the same aura is
    saved with may stay, so a Place can still be edited once the day is gone."""
    was = {aura.realm: aura.day_ratings for aura in saved.auras} if saved else {}
    for aura in new.auras:
        kept = {each.day for each in was.get(aura.realm, ())}
        for rating in aura.day_ratings:
            if rating.day not in kept:
                _refuse_unknown_day(change, new, rating)


def _refuse_unknown_day(change: Change, place: Place, rating: DayRating) -> None:
    if rating.entry_id is not None:
        stored = seen(change.viewer, change.saga, rating.entry_id)
        # A storyguide who runs the Place is shown the entry's id.
        if (
            stored is None
            or not isinstance(stored.record, CalendarEntry)
            or stored.record.storyguide_id not in ("", place.storyguide_id)
        ):
            raise Refusal("There is no such Calendar entry.")
    if rating.event is not None and not isinstance(
        change.catalog.get(rating.event), Event
    ):
        raise Refusal("The catalog has no such event.")


def _aura_words(old: Place, new: Place) -> tuple[str, ...]:
    """What became of each aura and of their order, for the Diary; none unless
    the players know of the Place and of all that changed, as naming the rest
    would show that something was left out. An order is of every aura there."""
    before = {aura.realm: aura for aura in old.auras}
    after = {aura.realm: aura for aura in new.auras}
    changed = [
        (before.get(realm), after.get(realm))
        for realm in before | after
        if before.get(realm) != after.get(realm)
    ]
    if not (old.known and new.known) or not all(
        _players_know(*pair) for pair in changed
    ):
        return ()
    words = tuple(_became(*pair) for pair in changed)
    if [realm for realm in before if realm in after] == [
        realm for realm in after if realm in before
    ]:
        return words
    if not all(aura.known for aura in (*old.auras, *new.auras)):
        return ()
    order = ", ".join(realm.capitalize() for realm in after)
    return (*words, f"Its auras are now in the order {order}.")


def _players_know(was: Aura | None, now: Aura | None) -> bool:
    """Whether the players know all of a change to an aura."""
    shows = FIELDS[Aura].shows
    days = [each.day_ratings if each else () for each in (was, now)]
    return days[0] == days[1] and all(shows(each) for each in (was, now) if each)


def _became(was: Aura | None, now: Aura | None) -> str:
    if was and now:
        realm = now.realm.capitalize()
        return f"Its {realm} aura went from {was.rating} to {now.rating}."
    if was:
        return f"It lost its {was.realm.capitalize()} aura of {was.rating}."
    assert now is not None
    article = "an" if now.realm == "infernal" else "a"
    return f"It gained {article} {now.realm.capitalize()} aura of {now.rating}."
