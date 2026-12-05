"""A fight over real connections: what a player's seat is sent of a fight
posted at the host holds the creature only as "a creature", no foe's
figures or Might, and no Blind blow."""

from __future__ import annotations

import json
import random
from collections.abc import AsyncIterator

import pytest_asyncio
from test_remote_events import Table, _fenced

from ars_magica_manager import chronicle, fights, storage
from ars_magica_manager.commands import Form
from ars_magica_manager.models import (
    CHARACTER_FIGHTER,
    CREATURE_FIGHTER,
    Combatant,
    Creature,
    Fight,
    FightSide,
)


@pytest_asyncio.fixture
async def table() -> AsyncIterator[Table]:
    """Anna's Aelfric against a wyrm the players don't know of."""
    found = Table()
    saga = found.saga
    saga.characters[0].background.player_ids = [found.id_of("Anna")]
    wyrm = Creature("wyrm", "Wyrm of Hexham", realm="Magic", might=20)
    wyrm.known = False
    saga.creatures = [wyrm]
    saga.fights = [
        Fight(
            "At the ford",
            sides=[
                FightSide(
                    "Ours",
                    combatants=[
                        Combatant(
                            "Aelfric",
                            kind=CHARACTER_FIGHTER,
                            ref_id="aelfric",
                            init=10,
                            attack=9,
                            defence=30,
                            soak=30,
                        )
                    ],
                ),
                FightSide(
                    "Theirs",
                    combatants=[
                        Combatant(
                            "Wyrm of Hexham",
                            kind=CREATURE_FIGHTER,
                            ref_id="wyrm",
                            attack=3,
                            defence=11,
                            soak=40,
                        )
                    ],
                ),
            ],
        )
    ]
    storage.save_saga(saga)
    found.port = await found.host.start()
    yield found
    await found.host.stop()


def _blow(table: Table, visibility: str) -> None:
    form = fights.next_blow(table.saga, table.saga.fights[0], random.Random(7))
    assert isinstance(form, Form)
    form.apply({"blow_visibility": visibility})


async def test_a_players_frames_hold_no_foes_figures_and_no_blind_blow(
    table: Table,
) -> None:
    _blow(table, chronicle.PUBLIC)
    _blow(table, chronicle.BLIND)
    book = chronicle.read(table.saga, table.saga.sessions[0])
    book.refresh()
    assert [e.kind for e in book.entries[1:] if e.kind != chronicle.TURN] == [
        chronicle.FIGHT_BEGUN,
        chronicle.BLOW,
        chronicle.BLOW,
    ]

    fence = table.fence()
    anna = await table.seat("Anna")
    try:
        got = await _fenced(anna, 1, fence, "s1")
    finally:
        await anna.close()

    kinds = [e.kind for _s, e in got if e.kind != chronicle.TURN]
    assert kinds == [chronicle.FIGHT_BEGUN, chronicle.BLOW]
    # The wyrm's turns are the storyguide's: Anna is sent only Aelfric's.
    assert {e.body["unit_id"] for _s, e in got if e.kind == chronicle.TURN} <= {
        "aelfric"
    }
    said = json.dumps([e.body for _s, e in got])
    assert "Wyrm" not in said and "Might" not in said
    [blow] = [e.body for _s, e in got if e.kind == chronicle.BLOW]
    foe = "a creature"
    assert foe in (blow["actor"], blow["target"])
    if blow["actor"] == foe:
        assert "attack" not in blow
    else:
        assert "defence" not in blow
