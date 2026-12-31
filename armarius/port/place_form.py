"""Making, changing and deleting a Place, at the port: what a storyguide who
runs it is asked, and the one Command their answers become."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from itertools import count
from typing import Final, cast

from ..catalog import Catalog
from ..commands import AddPlace, DeletePlace, EditPlace, RecordsRead, place_held
from ..records import (
    MOST_DAY_RATINGS,
    SUPERNATURAL_REALMS,
    UNNAMED,
    Aura,
    CalendarEntry,
    Covenant,
    DayKind,
    DayRating,
    Place,
    PlaceRelation,
    one_line,
    realm_named,
)
from ..seats import Viewer, as_seen, readable, seen
from ..store import SagaReads
from .forms import (
    Answer,
    Asked,
    Block,
    Choice,
    FormRequest,
    Given,
    Question,
    Ticked,
    actor_for,
)

#: The parent pick's answers: none, or a Place's id behind `_INSIDE`, so that no id
#: can be taken for none.
_NO_PARENT, _INSIDE = "none", "inside:"
#: What a day pick's answers start with, by which of the three a rating names.
_KIND, _ENTRY, _NAMED = "kind:", "entry:", "day:"
_DAY_KINDS: Final[Mapping[DayKind, str]] = {
    "sunday": "Sunday",
    "holy_day": "Holy day",
    "evil_day": "Evil day",
    "easter_saturday": "Easter Saturday",
    "night": "Night",
}
_RELATIONS: Final[Mapping[PlaceRelation, str]] = {"inside": "Inside", "regio": "Regio"}
_NO_SUCH_DAY = "A day not in play"
_TIES = "Strongest holds sway; on a tie, the one listed first."


@dataclass(frozen=True, slots=True, kw_only=True)
class NewPlaceForm:
    """A new Place, which every storyguide runs."""

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        if viewer.role != "storyguide":
            return None
        with saga.snapshot():
            offers = _offers(saga, viewer, catalog, None)
        actor = actor_for(viewer)

        def build(given: Given) -> AddPlace:
            place = _place(given)
            return AddPlace(
                actor=actor,
                name=place.name,
                parent_id=place.parent_id,
                relation=place.relation,
                auras=place.auras,
                mundane=place.mundane,
                known=place.known,
            )

        return FormRequest(
            title="New Place",
            asks=lambda given: _asks(given, offers, None),
            build=build,
            confirm="Save",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class EditPlaceForm:
    place_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            found = _run_by(saga, viewer, self.place_id)
            if found is None:
                return None
            old, read = found
            offers = _offers(saga, viewer, catalog, old)
        actor = actor_for(viewer)

        def build(given: Given) -> EditPlace:
            place = _place(given)
            return EditPlace(
                actor=actor,
                read=read,
                place_id=old.id,
                name=place.name,
                parent_id=place.parent_id,
                leaves=old.parent_id,
                relation=place.relation,
                auras=place.auras,
                mundane=place.mundane,
                known=place.known,
            )

        return FormRequest(
            title="Edit Place",
            asks=lambda given: _asks(given, offers, old),
            build=build,
            confirm="Save",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class DeletePlaceForm:
    """Whether to delete a Place, or what keeps it."""

    place_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            found = _run_by(saga, viewer, self.place_id)
            if found is None:
                return None
            place, read = found
            held = place_held(saga, viewer, place)
        says = held or (
            "Its auras and their ratings for particular days go with it.\n"
            "The Diary keeps a line saying it was deleted.\n"
            "This cannot be undone."
        )
        command = DeletePlace(actor=actor_for(viewer), read=read, place_id=place.id)
        return FormRequest(
            title=f"Delete {place.name}?",
            # As a problem, so that a Place emptied while this is open doesn't
            # turn it into a yes to what it never said.
            asks=lambda _: Asked(questions=(), says=says, problem=held),
            build=lambda _: command,
            confirm="Delete",
        )


def _run_by(
    saga: SagaReads, viewer: Viewer, place_id: str
) -> tuple[Place, RecordsRead] | None:
    """The Place as `viewer`, who runs it, reads it; None for any other."""
    stored = seen(viewer, saga, place_id)
    if stored is None or not isinstance(stored.record, Place):
        return None
    if not viewer.runs(stored.record):
        return None
    read = as_seen(
        stored.record,
        viewer.standing(stored.record),
        lambda linked: seen(viewer, saga, linked) is not None,
    )
    return read.record, RecordsRead({place_id: stored.version})


@dataclass(frozen=True, slots=True, kw_only=True)
class _Offers:
    """What a Place's form is asked from, whatever is answered."""

    parents: tuple[Choice, ...]
    days: tuple[Choice, ...]
    #: Each day no longer in play that a realm's aura is saved with a rating for.
    gone: Mapping[str, tuple[Choice, ...]]
    #: Each usual rating of the Dominion, by how strong it is.
    dominion: tuple[Choice, ...]
    #: What stands on it or is inside it, by name.
    stands: tuple[str, ...]


def _offers(
    saga: SagaReads, viewer: Viewer, catalog: Catalog, place: Place | None
) -> _Offers:
    """What `place`, or a new one that is every storyguide's, is asked from."""
    here, runs = (place.id, place.storyguide_id) if place else ("", "")
    places = sorted(
        readable(saga, Place, viewer), key=lambda each: (each.name.casefold(), each.id)
    )
    covenants = readable(saga, Covenant, viewer)
    entries = [
        each
        for each in readable(saga, CalendarEntry, viewer)
        if each.storyguide_id in ("", runs)
    ]
    days = {f"{_KIND}{kind}": label for kind, label in _DAY_KINDS.items()}
    days |= {f"{_NAMED}{each.id}": each.name for each in catalog.named_days}
    days |= {
        f"{_ENTRY}{each.id}": each.name
        for each in sorted(entries, key=lambda each: (each.name.casefold(), each.id))
    }
    gone = {
        aura.realm: tuple(
            Choice(value=day, label=_NO_SUCH_DAY)
            for day in map(_day_value, aura.day_ratings)
            if day not in days
        )
        for aura in (place.auras if place else ())
    }
    within = _within(here, places)
    table = catalog.table_for("usual_dominion_rating")
    return _Offers(
        parents=(
            Choice(value=_NO_PARENT, label="(none)"),
            *(
                Choice(value=f"{_INSIDE}{each.id}", label=each.name)
                for each in places
                if each.id not in within
            ),
        ),
        days=tuple(Choice(value=value, label=label) for value, label in days.items()),
        gone=gone,
        dominion=tuple(
            Choice(value=str(row.low), label=f"{row.text('label')} {row.low}")
            for row in (table.rows if table else ())
        ),
        stands=(
            *sorted(
                c.name or UNNAMED for c in covenants if here and c.place_id == here
            ),
            *(each.name for each in places if here and each.parent_id == here),
        ),
    )


def _within(place_id: str, places: Iterable[Place]) -> set[str]:
    """It, and every Place inside it however deep: none may be its parent."""
    found, more = {place_id}, {place_id}
    while more:
        more = {each.id for each in places if each.parent_id in more} - found
        found |= more
    return found


def _asks(given: Given, offers: _Offers, now: Place | None) -> Asked:
    auras = _aura_blocks(given.get("auras"), offers, now)
    stands = f"\nStands here: {', '.join(offers.stands)}" if offers.stands else ""
    questions = (
        Question(key="name", label="Name", kind="text", now=now.name if now else ""),
        Question(
            key="parent",
            label="Parent",
            kind="pick",
            now=f"{_INSIDE}{now.parent_id}" if now and now.parent_id else _NO_PARENT,
            choices=offers.parents,
        ),
        Question(
            key="relation",
            label="How it sits there",
            kind="pick",
            now=now.relation if now else "inside",
            choices=tuple(Choice(value=v, label=w) for v, w in _RELATIONS.items()),
            runs_on=True,
        ),
        Question(
            key="known",
            label="Players know",
            kind="yes_no",
            now=now is not None and now.known,
        ),
        Question(
            key="mundane",
            label="Mundane",
            kind="yes_no",
            now=now is not None and now.mundane,
            runs_on=True,
        ),
        Question(
            key="auras",
            label="Auras",
            kind="blocks",
            now=tuple(each.answer for each in auras),
            note=f"{_TIES}{stands}",
            blocks=auras,
            adds="Add Aura",
            new=_new_block(auras) if len(auras) < len(SUPERNATURAL_REALMS) else None,
            ordered=True,
        ),
    )
    answers: dict[str, Answer] = {q.key: q.now for q in questions}
    answers |= {
        q.key: given[q.key] for q in questions[:-1] if q.fits(given.get(q.key, ()))
    }
    return Asked(
        questions=questions,
        problem=_unpicked(auras) or _refused(answers),
    )


def _new_block(blocks: tuple[Block, ...]) -> Ticked:
    """One more block, all of it at what it starts from."""
    taken = {each.value for each in blocks}
    return Ticked(value=next(str(at) for at in count(1) if str(at) not in taken))


def _aura_blocks(
    given: Answer | None, offers: _Offers, now: Place | None
) -> tuple[Block, ...]:
    """A block for each aura answered, or saved while none is. What is answered
    may be anything: whatever doesn't fit starts again."""
    most = len(SUPERNATURAL_REALMS)
    said = _blocks_of(given, most) if isinstance(given, tuple) else None
    if said is None:
        said = [
            _as_answered(at, aura)
            for at, aura in enumerate(now.auras if now else (), 1)
        ]
    blocks: list[Block] = []
    used: set[Answer | None] = set()
    for each in said:
        answers = dict(each.answers)
        later = {dict(e.answers).get("realm") for e in said if e is not each}
        realm = str(answers.get("realm", ""))
        if realm not in SUPERNATURAL_REALMS or realm in used:
            realm = ""
        blocks.append(
            Block(
                value=each.value,
                name=realm.capitalize() or "New aura",
                questions=_about_aura(realm, used | later, answers, offers),
            )
        )
        used.add(realm)
    return tuple(blocks)


def _about_aura(
    realm: str, taken: set[Answer | None], answers: Given, offers: _Offers
) -> tuple[Question, ...]:
    offered = (*offers.days, *offers.gone.get(realm, ()))
    days = _day_blocks(answers.get("days"), offered)
    usual = Question(
        key="dominion",
        label="Usual ratings",
        kind="pick",
        now="",
        choices=offers.dominion,
        example="Usual ratings…",
        fills="rating",
        runs_on=True,
    )
    return (
        Question(
            key="realm",
            label="Realm",
            kind="pick",
            now=realm,
            choices=tuple(
                Choice(value=each, label=each.capitalize())
                for each in SUPERNATURAL_REALMS
                if each == realm or each not in taken
            ),
        ),
        _number("rating", "Usual", answers, 1),
        *([usual] if realm == "divine" and offers.dominion else []),
        Question(
            key="known",
            label="Players know",
            kind="yes_no",
            now=answers.get("known") is not False,
            runs_on=True,
        ),
        Question(
            key="days",
            label="On particular days",
            kind="blocks",
            now=tuple(each.answer for each in days),
            blocks=days,
            adds="Add Day",
            new=_new_block(days)
            if len(days) < min(MOST_DAY_RATINGS, len(offered))
            else None,
        ),
    )


def _day_blocks(given: Answer | None, days: tuple[Choice, ...]) -> tuple[Block, ...]:
    said = _blocks_of(given, MOST_DAY_RATINGS) if isinstance(given, tuple) else []
    offered = {each.value: each.label for each in days}
    picked = [str(dict(each.answers).get("day", "")) for each in said]
    blocks: list[Block] = []
    for at, each in enumerate(said):
        day = (
            picked[at]
            if picked[at] in offered and picked[at] not in picked[:at]
            else ""
        )
        others = {*picked[:at], *picked[at + 1 :]}
        blocks.append(
            Block(
                value=each.value,
                name=offered.get(day, "New day"),
                questions=(
                    Question(
                        key="day",
                        label="Day",
                        kind="pick",
                        now=day,
                        choices=tuple(
                            c for c in days if c.value == day or c.value not in others
                        ),
                    ),
                    _number("rating", "Rating", dict(each.answers), 0),
                ),
            )
        )
    return tuple(blocks)


def _number(key: str, label: str, answers: Given, start: int) -> Question:
    said = answers.get(key)
    now = said if type(said) is int else start
    return Question(key=key, label=label, kind="number", now=now, runs_on=True)


def _blocks_of(given: tuple[Ticked, ...], most: int) -> list[Ticked]:
    """The blocks answered, each once by a number of its own, `most` at most."""
    found = {
        each.value: each
        for each in given
        if each.value.isascii() and each.value.isdecimal() and len(each.value) < 7
    }
    return [*found.values()][:most]


def _as_answered(at: int, aura: Aura) -> Ticked:
    days = tuple(
        Ticked(
            value=str(number),
            answers=(("day", _day_value(each)), ("rating", each.rating)),
        )
        for number, each in enumerate(aura.day_ratings, 1)
    )
    return Ticked(
        value=str(at),
        answers=(
            ("realm", aura.realm),
            ("rating", aura.rating),
            ("known", aura.known),
            ("days", days),
        ),
    )


def _day_value(rating: DayRating) -> str:
    if rating.day_kind is not None:
        return f"{_KIND}{rating.day_kind}"
    if rating.entry_id is not None:
        return f"{_ENTRY}{rating.entry_id}"
    return f"{_NAMED}{rating.named_day}"


def _unpicked(blocks: Iterable[Block]) -> str:
    """What is still to be picked in `blocks`, in the words of any other pick."""
    for question in (q for block in blocks for q in block.questions if not q.fills):
        if question.kind == "pick" and question.unmade:
            return f"{question.label}: choose one."
        if more := _unpicked(question.blocks):
            return more
    return ""


def _refused(answers: Given) -> str:
    """Why no Place may be what is answered; empty if one may."""
    try:
        _place(answers)
    except ValueError as error:
        return str(error)
    return ""


def _place(answers: Given) -> Place:
    """The Place `answers` say; ValueError if there may be none such."""
    parent = str(answers["parent"])
    return Place(
        id="",
        name=one_line(str(answers["name"])),
        parent_id=parent.removeprefix(_INSIDE) if parent.startswith(_INSIDE) else None,
        relation=cast("PlaceRelation", answers["relation"]),
        auras=tuple(_aura(each) for each in _given_blocks(answers["auras"])),
        mundane=answers["mundane"] is True,
        known=answers["known"] is True,
    )


def _given_blocks(answer: Answer) -> tuple[Ticked, ...]:
    return answer if isinstance(answer, tuple) else ()


def _aura(block: Ticked) -> Aura:
    said = dict(block.answers)
    realm = realm_named(str(said["realm"]))
    if realm is None:
        raise ValueError("Realm: choose one.")
    return Aura(
        realm=realm,
        rating=cast("int", said["rating"]),
        known=said["known"] is True,
        day_ratings=tuple(_day_rating(each) for each in _given_blocks(said["days"])),
    )


def _day_rating(block: Ticked) -> DayRating:
    said = dict(block.answers)
    day, rating = str(said["day"]), cast("int", said["rating"])
    if day.startswith(_KIND):
        return DayRating(
            rating=rating, day_kind=cast("DayKind", day.removeprefix(_KIND))
        )
    if day.startswith(_ENTRY):
        return DayRating(rating=rating, entry_id=day.removeprefix(_ENTRY))
    return DayRating(rating=rating, named_day=day.removeprefix(_NAMED))
