"""What a Remote seat asks of its host's pages and forms, and what it is told.

Both are closed: a seat can send only an `Asking`, and is sent only an
`Answering`. A form is asked for by the handle the page came with, and by an id
of its own while it is open, so a seat never says what a form is.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from typing import cast

from ..commands import RefusedFor
from ..port import Answer, Asked, Edit, Picked, Ticked, Told, Typed, XpRows
from ..port.identity import SetScoreForm
from ..port.pages import Page, PageAsk
from ..records import check_catalog_id, check_plain_id
from .view_codec import CodecError, Keep, decode, encode

type Given = Mapping[str, Answer]


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenForm:
    """Open the form an act of a page asks."""

    handle: str


@dataclass(frozen=True, slots=True, kw_only=True)
class AskForm:
    """What an open form asks of someone who has answered `given`."""

    form_id: str
    given: Given
    #: The listings the seat has already, by the id each came under.
    held: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class TickEntry:
    """Open what ticking `value` in question `key` asks first."""

    form_id: str
    given: Given
    key: str
    value: str
    ticked: tuple[Ticked, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class SubmitForm:
    form_id: str
    given: Given


@dataclass(frozen=True, slots=True, kw_only=True)
class CloseForm:
    form_id: str


@dataclass(frozen=True, slots=True, kw_only=True)
class _TableAsk:
    character_id: str
    stage_id: str
    age: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadRows(_TableAsk):
    """A Worksheet table's rows with what is typed in them."""

    typed: Typed = field(default_factory=Typed)


@dataclass(frozen=True, slots=True, kw_only=True)
class AddRow(_TableAsk):
    """Open the form that adds an Ability to a Worksheet's table."""

    typed: Typed = field(default_factory=Typed)


@dataclass(frozen=True, slots=True, kw_only=True)
class SaveRow(_TableAsk):
    key: str
    xp: Edit[int] | None = None
    specialty: Edit[str] | None = None
    added: tuple[Picked, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class SaveLabSeasons:
    character_id: str
    stage_id: str
    age: int
    seasons: Edit[int]


@dataclass(frozen=True, slots=True, kw_only=True)
class LostRoll:
    """Read back the roll the `SubmitForm` sent as `roll_request_id` made, if it
    is still that character's latest."""

    character_id: str
    roll_request_id: str


type FormAsk = AskForm | TickEntry | SubmitForm | CloseForm
type Asking = (
    PageAsk
    | OpenForm
    | SetScoreForm
    | FormAsk
    | ReadRows
    | AddRow
    | SaveRow
    | SaveLabSeasons
    | LostRoll
)
#: What may change the saga, so counts against a seat's own limit.
CHANGES = (SubmitForm, SaveRow, SaveLabSeasons)
#: The furthest from 0 a number a seat sends may be, as rules count up to it.
MOST_NUMBER = 1_000_000


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenedForm:
    """A form the host now holds open, and what it asks first."""

    form_id: str
    title: str
    confirm: str
    cancel: str
    asked: Asked


@dataclass(frozen=True, slots=True)
class Nothing:
    """There is nothing to ask, or it is closed."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Chosen:
    """What the answers to a form that changes no saga come to."""

    value: Ticked | Picked


@dataclass(frozen=True, slots=True, kw_only=True)
class Made:
    """The saga was changed, or a roll made."""

    created_id: str | None = None
    told: Told | None = None


@dataclass(frozen=True, slots=True)
class Unchanged:
    """There was nothing to save."""


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnedDown:
    reason: RefusedFor
    words: str
    #: What to say of it in a notice, in place of `words`.
    told: Told | None = None
    #: Whether the form is still open, asking of the saga as it is now.
    again: bool = False


type Answering = (
    Page
    | OpenedForm
    | Asked
    | Nothing
    | Chosen
    | Made
    | Unchanged
    | TurnedDown
    | XpRows
)


def _largest(found: object) -> float:
    """How far from 0 any number in some JSON is."""
    if isinstance(found, int | float):
        return abs(found)
    held: Iterable[object] = ()
    if isinstance(found, dict):
        held = cast("dict[str, object]", found).values()
    elif isinstance(found, list):
        held = cast("list[object]", found)
    return max(map(_largest, held), default=0)


def read_asking(found: object) -> Asking:
    """What a seat asks. ValueError if it is nothing a seat may."""
    asking = cast("Asking", decode(found, Asking))
    if _largest(found) > MOST_NUMBER:
        raise ValueError(f"No number may be past {MOST_NUMBER:,}.")
    if isinstance(asking, PageAsk):
        for stage in (*asking.chosen_years, *asking.typed, *asking.ages):
            check_catalog_id(stage, "stage_id")
        if not asking.character_id:
            return asking
    if isinstance(asking, SaveRow):
        Typed(added=asking.added)  # which checks them
    for name in ("character_id", "form_id", "handle", "roll_request_id"):
        if (value := getattr(asking, name, None)) is not None:
            check_plain_id(value, name)
    if (stage := getattr(asking, "stage_id", None)) is not None:
        check_catalog_id(stage, "stage_id")
    return asking


def write_asking(asking: Asking) -> object:
    return encode(asking, Asking, no_form)


def no_form(_: object) -> str:
    """The `Keep` of what holds no form."""
    raise CodecError("Nobody would keep that form.")


def write_answer(
    answer: Answering, keep: Keep, held: Collection[str] = ()
) -> tuple[object, dict[str, object]]:
    """`answer` as JSON with an id for each long list in it, and each of those
    lists the seat doesn't hold yet."""
    said = encode(answer, Answering, keep)
    sent: dict[str, object] = {}
    for question in _questions(said):
        if (listing := question.get("listing")) is not None:
            raw = json.dumps(listing, sort_keys=True).encode()
            name = hashlib.sha256(raw).hexdigest()[:32]
            question["listing"] = name
            if name not in held:
                sent[name] = listing
    return said, sent


def read_answer(said: object, listings: Mapping[str, object]) -> Answering:
    """What the host answered, given each long list it or an earlier answer
    came with. CodecError if it is no answer."""
    for question in _questions(said):
        name = question.get("listing")
        if name is None:
            continue
        if not isinstance(name, str) or name not in listings:
            raise CodecError("It names a list that was never sent.")
        question["listing"] = listings[name]
    return cast("Answering", decode(said, Answering))


def _questions(said: object) -> list[dict[str, object]]:
    """The questions in an answer's JSON, whichever way it holds them."""
    if not isinstance(said, dict):
        return []
    answer = cast("dict[str, object]", said)
    asked = answer.get("asked", answer)
    if not isinstance(asked, dict):
        return []
    questions = cast("dict[str, object]", asked).get("questions")
    if not isinstance(questions, list):
        return []
    return [
        cast("dict[str, object]", each)
        for each in cast("list[object]", questions)
        if isinstance(each, dict)
    ]
