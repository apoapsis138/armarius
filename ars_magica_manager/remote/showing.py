"""Shows from Remote seats (protocol 4; shows.py).

A storyguide's seat Shows with `show`: what to show (a record by kind and
id, a picture already in the saga by folder and name, or a written
Handout by its id), its title, the Players shown (none: the Table), an
open story and the record's Secrets ticked to go with it, by their place.
The host gives Reads on the Handout shown, or one it makes of the record
or picture, saves the saga and writes the entry as that seat's Player;
the who-may rule is the host's (table_rules.why_not_lead).

A seat opens a Show's Handout from its own copy of the saga, which holds
it once its Player is given Reads (seat_view); a picture comes by the
picture request (records.py), for a seat that may read a Handout of it.

A storyguide's seat withdraws a Show with `withdraw_show`, by its entry's
number: the host takes back the Reads it gave (shows.take_back)."""

from __future__ import annotations

import re
import time
from collections.abc import Callable

from .. import (
    chronicle,
    models,
    players,
    record_links,
    references,
    shows,
    storage,
    story_lines,
    viewing,
)
from ..models import Saga
from ..seat_view import seat_view
from .events import table_verb
from .limits import RateLimiter
from .protocol import Body, Field, MessageSpec
from .records import PICTURE_NAME_MAX

#: Shows one seat may make in a minute.
SHOWS_PER_MINUTE = 30
#: The longest record, story or Handout id a seat may send.
SHOW_ID_MAX = 64


#: A ticked Secret as a seat sends it: its place, a colon, its mark.
_TICK = re.compile(r"(\d{1,4}):([0-9a-f]{1,64})")


def _ticks(sent: str) -> tuple[tuple[int, str], ...]:
    """The Secrets a seat ticked, one a line; ValueError (refused) for any
    line not a tick."""
    found = []
    for line in sent.split("\n") if sent else []:
        tick = _TICK.fullmatch(line)
        if tick is None:
            raise ValueError(shows.NOT_A_SECRET)
        found.append((int(tick[1]), tick[2]))
    return tuple(found)


def call_of(body: Body) -> chronicle.ShowCall:
    """The Show a seat's `show` asks for (its fields already checked);
    ValueError for ticked Secrets it can't read."""
    kind, record_id = str(body.get("kind", "")), str(body.get("id", ""))
    folder, name = str(body.get("folder", "")), str(body.get("name", ""))
    return chronicle.ShowCall(
        str(body["title"]),
        record=references.Ref(kind, record_id, "") if kind else None,
        picture=(folder, name) if folder else None,
        to=tuple(t for t in str(body.get("to", "")).split("\n") if t),
        story_id=str(body.get("story_id", "")),
        secrets=_ticks(str(body.get("secrets", ""))),
        reveal=body.get("reveal") is True,
        handout=str(body.get("handout", "")),
    )


def _saver(saga: Saga, by: str) -> Callable[[Saga], object]:
    """Save the saga as seat Player `by` saves it."""
    player = players.player_by_id(saga, by)
    if player is None:
        raise ValueError("The Player is gone.")
    name = player.name
    return lambda kept: storage.save_saga(kept, storage.Saver(name))


def why_not_held(saga: Saga, by: str, call: chronicle.ShowCall) -> str | None:
    """Why seat Player `by` may not Show what `call` names, or None: the
    record, written Handout, picture and story must each be in that seat's
    own copy of the saga (seat_view), so a seat can't Show, or learn of, one
    hidden from it by guessing its id. One it doesn't hold is refused as
    one that isn't there."""
    player = players.player_by_id(saga, by)
    if player is None:
        return shows.CHOOSE
    view = seat_view(saga, viewing.viewer_for(player))
    if call.record is not None and references.target(view, call.record) is None:
        return shows.CHOOSE
    if call.handout and all(h.id != call.handout for h in view.handouts):
        return shows.CHOOSE
    if call.picture is not None and call.picture not in record_links.pictures(view):
        return shows.CHOOSE
    if call.story_id and story_lines.open_story(view, call.story_id) is None:
        return shows.NOT_OPEN
    return None


def _show(
    book: chronicle.Chronicle,
    saga: Saga,
    under_way: models.Session,
    by: str,
    body: Body,
) -> chronicle.Entry:
    call = call_of(body)
    # The host's own rules first, so a refusal for something hidden is the
    # one given for something that isn't there.
    problem = shows.why_not_show(saga, under_way, call, by) or why_not_held(
        saga, by, call
    )
    if problem:
        raise ValueError(problem)
    return shows.show(book, saga, under_way, call, by=by, save=_saver(saga, by))


def _withdraw(
    book: chronicle.Chronicle,
    saga: Saga,
    under_way: models.Session,
    by: str,
    body: Body,
) -> chronicle.Entry:
    number = body["number"]
    if isinstance(number, bool) or not isinstance(number, int):
        raise ValueError("There is no such Show.")
    return shows.withdraw(book, saga, under_way, number, by=by, save=_saver(saga, by))


def show_specs(
    saga_id: str, clock: Callable[[], float] = time.monotonic
) -> list[MessageSpec]:
    """`show` and `withdraw_show`, for a signed-in seat."""
    show = table_verb(
        saga_id,
        RateLimiter(SHOWS_PER_MINUTE, 60.0, clock),
        refused="show_refused",
        done="shown",
        too_many="Too many Shows: wait a minute.",
        unsaved="The Show couldn't be saved.",
        act=_show,
    )

    withdraw = table_verb(
        saga_id,
        RateLimiter(SHOWS_PER_MINUTE, 60.0, clock),
        refused="show_refused",
        done="withdrawn",
        too_many="Too many Shows withdrawn: wait a minute.",
        unsaved="The Show couldn't be withdrawn just now.",
        act=_withdraw,
    )

    return [
        MessageSpec(
            "show",
            {
                "title": Field(str, max_length=200),
                "kind": Field(str, max_length=32, required=False),
                "id": Field(str, max_length=SHOW_ID_MAX, required=False),
                "folder": Field(str, max_length=16, required=False),
                "name": Field(str, max_length=PICTURE_NAME_MAX, required=False),
                "to": Field(str, max_length=2_000, required=False),
                "story_id": Field(str, max_length=SHOW_ID_MAX, required=False),
                # The Secrets ticked, one a line: "place:mark".
                "secrets": Field(str, max_length=2_000, required=False),
                # Whether the Show also reveals the record.
                "reveal": Field(bool, required=False),
                # A written Handout, by its id.
                "handout": Field(str, max_length=SHOW_ID_MAX, required=False),
            },
            show,
        ),
        MessageSpec(
            "withdraw_show",
            {"number": Field(int, low=1, high=2**31 - 1)},
            withdraw,
        ),
    ]
