"""Taking a fight's turn from a Remote seat (protocol 4; fight_turns.py).

A seat sends `act` with the fight, the unit whose turn it is and the blow,
in Next Blow's own keys. The host plays it from its own saga with every
die, saves the saga in the seat's Player's name, and posts the blow and
the next turn; the who-may rule is the host's (table_rules
.why_not_take_turn), so a seat that doesn't act for the unit is refused
as at the host's own window."""

from __future__ import annotations

import time
from collections.abc import Callable

from .. import chronicle, fight_turns, models, players, storage
from ..models import Saga
from .events import table_verb
from .protocol import Body, Field, Limit, MessageSpec

#: Turns one seat may take in a minute.
TURNS_PER_MINUTE = 30
#: The longest id or name a seat may send.
ID_MAX = 64
NAME_MAX = 128


def _act(
    book: chronicle.Chronicle,
    saga: Saga,
    under_way: models.Session,
    by: str,
    body: Body,
) -> chronicle.Entry:
    player = players.player_by_id(saga, by)
    if player is None:
        raise ValueError("The Player is gone.")
    name = player.name
    return fight_turns.act(
        book,
        saga,
        under_way,
        fight_turns.call_of(dict(body)),
        by=by,
        save=lambda kept: storage.save_saga(kept, storage.Saver(name)),
    )


def act_specs(
    saga_id: str, clock: Callable[[], float] = time.monotonic
) -> list[MessageSpec]:
    """`act`, for a signed-in seat."""
    text = Field(str, max_length=ID_MAX)
    name = Field(str, max_length=NAME_MAX)
    flag = Field(bool)
    return [
        MessageSpec(
            "act",
            {
                "fight_id": text,
                "unit_id": text,
                "action": text,
                "target": text,
                "spell": name,
                "arts": text,
                "level": Field(int, low=0, high=fight_turns.LEVEL_MOST),
                "fatiguing": flag,
                "standing_off": flag,
                "horse_size": Field(
                    int, low=-fight_turns.HORSE_MOST, high=fight_turns.HORSE_MOST
                ),
                "saddle": text,
                "effect": name,
                "indirect": flag,
                "aim_steps": Field(int, low=0, high=fight_turns.AIM_MOST),
                "arcane": text,
                "named": flag,
                "symbol": flag,
                # Lords of Men's Bruises (p. 132); a seat a version behind
                # doesn't send it.
                "to_bruise": Field(bool, required=False),
                # A Spontaneous spell within the caster's Magical Focus (DE
                # p. 94); a seat a version behind doesn't send it.
                "in_focus": Field(bool, required=False),
                "blind": flag,
                "requisite_technique": text,
                "requisite_form": text,
                "spell_damage": Field(
                    int, low=0, high=fight_turns.DAMAGE_MOST, required=False
                ),
            },
            table_verb(
                saga_id,
                refused="act_refused",
                done="acted",
                unsaved="The blow couldn't be saved.",
                act=_act,
            ),
            Limit.per_minute(
                TURNS_PER_MINUTE, "act_refused", "Too many turns: wait a minute.", clock
            ),
        )
    ]
