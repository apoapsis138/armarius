"""The game state of a saga as JSON, the same in every file that holds it.

Pattern: Memento. A whole-saga export (transfer.py) and a season snapshot
(snapshot.py) each put an envelope of their own around a `GameStateMemento`,
so what it holds, how an older one is brought up to date and what it is
refused for are decided here for both. It never holds the Diary, the seats,
a record's version or the change counter.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from copy import deepcopy
from dataclasses import dataclass
from typing import Final, cast

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from ..records import Record, SagaInfo, SagaSource
from . import boundary, pictures, sources
from .covenant_places import give_places
from .errors import InvalidRecord
from .kinds import BY_NAME, KINDS, SAGA
from .recurring_events import name_events
from .repository import Overflow, SagaReads
from .schema import give_copy_ids
from .season_stamps import date_document
from .settled_days import settle_all_days
from .typed_gear import drop_all_typed_gear

#: The format version of every file that holds a game state (GLOSSARY, "Format
#: version"). Raised only when an older Armarius would misread one; a migration
#: of the saga's tables leaves it alone.
#: Version 1 dated the saga, its Diary, its Secrets and the move a season
#: snapshot undoes by year and season. Version 2 held a typed armor Protection
#: and Encumbrance, version 3 had covenants that stood on no Place, and version
#: 4 had a Calendar entry's `repeat` and date, and an imported event's
#: `named_day`, for a recurrence. A file of version 5 or before is read as having
#: no Season plans, and one of version 6 or before no books. Version 7 had no plan
#: that says only that somebody is away, and kept neither how many days away were
#: settled nor a saga's default plans. An export of version 8 or before says
#: nothing of who was told of what, and one of version 9 or before gives no Diary
#: entry a kind. One of version 10 or before says of no season which Arts Secondary
#: Insight adds to, that an Art was present, or that a score may be passed, and one
#: of version 11 or before is read as having no requests to be taught. One of
#: version 12 or before has no season of Practice, Adventure, Worship or Other work,
#: one of version 13 or before no entry that somebody typed, and one of version 14
#: or before no season of studying vis. One of version 15 or before has no longer
#: text but what somebody typed, one of version 16 or before no season planned
#: before play, one of version 17 or before none that opened somebody's Arts, taught
#: them spells or went to help in a laboratory, and one of version 18 or before no
#: unfinished tractatus.
FORMAT_VERSION: Final = 19


@dataclass(frozen=True, slots=True)
class HeldIn:
    """How refusals name the file a game state was read from."""

    #: After "in the": where a damaged record was found.
    place: str
    #: Before "holds": the file itself.
    subject: str


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class OverflowEntry(Strict):
    record_id: str | None
    book: str
    path: str
    value: JsonValue


class PictureListing(Strict):
    kind: pictures.PictureKindName
    name: str


class GameStateMemento[P: PictureListing](Strict):
    """What every such file holds, its pictures listed as `P` says."""

    info: dict[str, JsonValue]
    records: dict[str, list[dict[str, JsonValue]]]
    overflow: list[OverflowEntry]
    pictures: list[P]
    #: Absent from a file made before a saga could have any.
    sources: list[dict[str, JsonValue]] = Field(
        default_factory=list[dict[str, JsonValue]]
    )


@dataclass(frozen=True, slots=True)
class GameState:
    """A memento's game state, checked and ready to put in a saga."""

    info: SagaInfo
    records: tuple[Record, ...]
    overflow: tuple[Overflow, ...]
    sources: tuple[SagaSource, ...]


def capture_state(saga: SagaReads) -> GameStateMemento[PictureListing]:
    """The game state of `saga`, as one commit or the write under way has it."""
    with saga.snapshot():
        records: dict[str, list[dict[str, JsonValue]]] = {}
        for kind in KINDS:
            checker = boundary.adapter(kind.record)
            records[kind.name] = [
                checker.dump_python(stored.record, mode="json")
                for stored in saga.find(kind.record)
            ]
        return GameStateMemento(
            info=boundary.adapter(SagaInfo).dump_python(saga.info(), mode="json"),
            records=records,
            overflow=[
                OverflowEntry.model_validate(
                    {
                        "record_id": entry.record_id,
                        "book": entry.book,
                        "path": entry.path,
                        "value": entry.value,
                    }
                )
                for entry in saga.kept_overflow()
            ],
            pictures=[
                PictureListing.model_validate({"kind": kind, "name": name})
                for name, kind in saga.kept_pictures()
            ],
            sources=sources.dump(saga.saga_sources()),
        )


def upgraded(
    text: str,
    version: int,
    held_in: HeldIn,
    *,
    date_envelope: Callable[[dict[str, object]], None] | None = None,
) -> str:
    """The JSON in `text`, a file at format `version`, as `FORMAT_VERSION` has
    it. `date_envelope` dates what only this file held by season at version 1.
    What isn't shaped as that version had it is left for the store's door to
    refuse."""
    if not 1 <= version < FORMAT_VERSION:
        return text
    found_in = held_in.place
    try:
        document = cast("dict[str, object]", json.loads(text))
    except ValueError as error:
        raise InvalidRecord(f"The {found_in} is damaged: {error}") from None
    if version <= 1:
        date_document(document, found_in=found_in)
        if date_envelope is not None:
            date_envelope(document)
    if version <= 2:
        drop_all_typed_gear(document)
    if version <= 3:
        give_places(document, found_in=found_in)
    if version <= 4:
        name_events(document)
    if version <= 7:
        settle_all_days(document)
    return json.dumps({**document, "format_version": FORMAT_VERSION})


def refuse_unknown_kinds[P: PictureListing](
    memento: GameStateMemento[P], held_in: HeldIn
) -> None:
    """InvalidRecord if `memento` holds records of a kind no saga has."""
    unknown = sorted(set(memento.records) - set(BY_NAME))
    if unknown:
        raise InvalidRecord(
            f"{held_in.subject} holds records of unknown kinds: {', '.join(unknown)}."
        )


def checked[P: PictureListing](
    memento: GameStateMemento[P], held_in: HeldIn
) -> GameState:
    """What `memento` holds, each part checked as a stored one is.
    InvalidRecord if any is damaged, unknown or there twice."""
    found_in = held_in.place
    refuse_unknown_kinds(memento, held_in)
    info = boundary.validate(SAGA, dict(memento.info), found_in=found_in)
    # A file from before copies had ids gets them as an older save does.
    characters = deepcopy(memento.records.get("character", []))
    for character in characters:
        give_copy_ids(character)
    held = {**memento.records, "character": characters}
    records = tuple(
        boundary.validate(kind, dict(fields), found_in=found_in)
        for kind in KINDS
        for fields in held.get(kind.name, [])
    )
    once("record", ((record.id,) for record in records), held_in)
    once(
        "unplaced value",
        ((o.record_id, o.book, o.path) for o in memento.overflow),
        held_in,
    )
    once("picture", ((p.kind, p.name) for p in memento.pictures), held_in)
    return GameState(
        info=info,
        records=records,
        overflow=tuple(
            Overflow(o.record_id, o.book, o.path, o.value) for o in memento.overflow
        ),
        sources=sources.parse(memento.sources, found_in=found_in),
    )


def once(what: str, keys: Iterable[tuple[object, ...]], held_in: HeldIn) -> None:
    """InvalidRecord if the file holds the `what` of one key twice."""
    if (named := boundary.first_duplicate(keys)) is not None:
        raise InvalidRecord(f"{held_in.subject} holds {what} {named} twice.")
