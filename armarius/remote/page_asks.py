"""What a Remote seat asks of its host's pages and forms, and what it is told.

Both are closed: a seat can send only an `Asking`, and is sent only an
`Answering`. A form is asked for by the handle the page came with, and by an id
of its own while it is open, so a seat never says what a form is.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from typing import cast

from ..commands import RefusedFor
from ..port import (
    Asked,
    Caution,
    Given,
    Picked,
    SagaContentView,
    SagaSettingsView,
    SagaView,
    SavedSettingsView,
    Ticked,
    Told,
    Typed,
    XpRows,
)
from ..port.diary import DiaryAsk, DiaryPage
from ..port.identity import SetScoreForm
from ..port.pages import Page, PageAsk
from ..port.table_asks import AddRow, ReadRows, SaveLabSeasons, SaveRow
from ..records import check_catalog_id, check_plain_id, is_whole_number
from .view_codec import CodecError, Keep, decode, encode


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
class LostRoll:
    """Read back the roll the `SubmitForm` sent as `roll_request_id` made, if it
    is still its character's latest."""

    #: Who the seat had on show. A move of the date can roll for another, so a
    #: storyguide's is looked for among everyone they run.
    character_id: str | None
    roll_request_id: str


type FormAsk = AskForm | TickEntry | SubmitForm | CloseForm
type Asking = (
    PageAsk
    | DiaryAsk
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
#: The furthest from 0 one in an answer may be: the most a number's box holds.
MOST_SHOWN = 2**31 - 1
#: What `write_answer` names a long list: the start of its hash.
LISTING_ID = re.compile("[0-9a-f]{32}")


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenedForm:
    """A form the host now holds open, and what it asks first."""

    form_id: str
    title: str
    confirm: str
    cancel: str
    asked: Asked
    #: Which "are you sure" it is, if it may be turned off.
    caution: Caution | None = None
    #: The handle of what to ask next if it is left; empty for nothing.
    left: str = ""
    #: Whether the change may take the host many seconds to make.
    takes_long: bool = False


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
    #: The handle of what to ask next; empty for nothing.
    then: str = ""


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
    | DiaryPage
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
    if is_whole_number(found) or isinstance(found, float):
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
        # Made for its checks: each id is a catalog id, each detail is trimmed.
        Typed(added=asking.added)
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


def read_answer(
    said: object, sent: object, held: Mapping[str, object] | None = None
) -> Answering:
    """What the host answered, given each long list `sent` with it and those
    `held` from earlier answers. CodecError if it is no answer to a seat, or
    came with a list it doesn't name."""
    if not isinstance(sent, dict):
        raise CodecError("Its lists aren't held by name.")
    came = cast("dict[str, object]", sent)
    listings, named = {**(held or {}), **came}, set[str]()
    for question in _questions(said):
        name = question.get("listing")
        if name is None:
            continue
        # Its id is sent back with each question asked afterwards.
        if not isinstance(name, str) or not LISTING_ID.fullmatch(name):
            raise CodecError("It names a list by no id a host makes.")
        if name not in listings:
            raise CodecError("It names a list that was never sent.")
        named.add(name)
        question["listing"] = listings[name]
    if not came.keys() <= named:
        raise CodecError("It came with a list it doesn't name.")
    answer = cast("Answering", decode(said, Answering))
    if _largest(said) > MOST_SHOWN:
        raise CodecError("It holds a number too big to show.")
    if isinstance(answer, Page) and _is_the_desks(answer):
        raise CodecError("It is a page for the saga's own computer.")
    return answer


def _is_the_desks(page: Page) -> bool:
    """Whether it offers what is done with the files or settings of the computer
    it is drawn on."""
    match page.view:
        case SagaView(settings=SagaSettingsView(saved=SavedSettingsView())):
            return True
        case SagaContentView(may_add=True):
            return True
        case _:
            pass
    return False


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
