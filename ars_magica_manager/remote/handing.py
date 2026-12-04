"""A Player's arrangement of their Handouts, to and from Remote seats
(protocol 4; handout_arrangement.py).

The Handouts themselves are in the seat's own copy of the saga
(seat_view sends it those its Player may read). A Player's own
arrangement (titles, pins, folders) is read with `handout_arrangement`
and changed with `arrange_handouts`, by that Player's seat alone; the
host keeps it.

Pattern: Remote Proxy: each verb a seat's Table asks for is carried out
here, under the host's own rules."""

from __future__ import annotations

import json
import time
from collections.abc import Callable

from .. import handout_arrangement, storage
from .protocol import Body, Field, Limit, MessageSpec, Refused, Reply, Session
from .records import in_parts

#: Arrangements one seat may read in a minute.
READS_PER_MINUTE = 30
#: Changes to its Handouts' arrangement one seat may make in a minute.
ARRANGES_PER_MINUTE = 60
#: The longest Player id a seat may name.
PLAYER_ID_MAX = 64


def handout_specs(
    saga_id: str, clock: Callable[[], float] = time.monotonic
) -> list[MessageSpec]:
    """`handout_arrangement` and `arrange_handouts`, for a signed-in seat."""

    def arrangement(session: Session, body: Body) -> Reply:
        """A Player's own arrangement, to that Player's seat alone."""
        player_id = str(body["player"])
        try:
            found = handout_arrangement.arrangement_of(
                saga_id, player_id, session.player_id
            )
        except ValueError:  # a saga id no folder could be named by
            raise Refused from None
        if isinstance(found, str):
            return Reply("show_refused", {"why": found})
        blob = json.dumps(handout_arrangement.to_data(found), ensure_ascii=False)
        return in_parts("handout_arrangement", blob.encode(), {"player": player_id})

    def arrange(session: Session, body: Body) -> Reply:
        """One change to a Player's own arrangement, from that Player's
        seat alone, carried out here (handout_arrangement.arrange)."""
        try:
            saga = storage.load_saga(saga_id)
        except OSError, ValueError:
            return Reply("show_refused", {"why": "The saga can't be read just now."})
        pinned = body.get("pinned")
        call = handout_arrangement.Arrange(
            str(body["key"]),
            title=str(body["title"]) if "title" in body else None,
            pinned=pinned if isinstance(pinned, bool) else None,
            folder=str(body["folder"]) if "folder" in body else None,
        )
        why = handout_arrangement.arrange(
            saga, str(body["player"]), call, by=session.player_id
        )
        return Reply("show_refused", {"why": why}) if why else Reply("arranged", {})

    player = Field(str, max_length=PLAYER_ID_MAX)
    return [
        MessageSpec(
            "handout_arrangement",
            {"player": player},
            arrangement,
            Limit.per_minute(
                READS_PER_MINUTE,
                "show_refused",
                "Too many asked for: wait a minute.",
                clock,
            ),
        ),
        MessageSpec(
            "arrange_handouts",
            {
                "player": player,
                "key": Field(str, max_length=600),
                # Each given changes its own; "" puts back the Handout's own
                # title, or takes it out of its folder.
                "title": Field(
                    str, max_length=handout_arrangement.MOST_TITLE, required=False
                ),
                "pinned": Field(bool, required=False),
                "folder": Field(
                    str, max_length=handout_arrangement.MOST_FOLDER, required=False
                ),
            },
            arrange,
            Limit.per_minute(
                ARRANGES_PER_MINUTE,
                "show_refused",
                "Too many changes: wait a minute.",
                clock,
            ),
        ),
    ]
