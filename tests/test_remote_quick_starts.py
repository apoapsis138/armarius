"""Making a character with what they chose first, from a player's seat, over
the wire."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from conftest import saga_snapshot
from seat_kit import (
    identity_fixture,  # noqa: F401
    join_and_sign_in,
    recv_answer,
    recv_result,
    saga_path_fixture,  # noqa: F401
    send_json,
    writer_fixture,  # noqa: F401
)

from armarius.commands import SingleWriter
from armarius.commands.taking import MOST_CHANGES
from armarius.records import Character
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost
from armarius.remote.limits import Limits
from armarius.store import SagaReader

SIGHT: dict[str, Any] = {"id": "vf_second_sight"}
#: Everything a seat may say of someone new and what they chose.
ASKED: dict[str, Any] = {
    "type": "create_and_take",
    "character_type": "Mythic Companion",
    "name": "Morwen",
    "kind": "kind_faerie_doctor",
    "picks": [
        {
            "choice": "social_status",
            "id": "vf_wise_one",
            "choices": [{"blank": "abilities", "value": "arcane"}],
        }
    ],
    "takes": [SIGHT],
    "least": {},
    "as_role": "player",
}


async def test_someone_new_with_what_they_chose_is_made_over_wire(
    writer: SingleWriter, identity: ident.HostIdentity, saga_path: Path
) -> None:
    host = RemoteHost(
        writer=writer,
        saga_path=saga_path,
        identity=identity,
        limits=Limits(max_message=8192, max_strikes=20, max_creates_per_window=1),
    )
    try:
        ana, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
        before = saga_snapshot(saga_path)
        # Nothing in the message can say who plays them or what they have learned.
        for more in (
            {"owner": "ben"},
            {"play_state": "In Play"},
            {"abilities": [{"id": "ab_brawl", "xp": 5}]},
            {"character_type": "deity"},
            {"kind": "C:/leak"},
            {"name": ""},
            {"takes": [SIGHT] * (MOST_CHANGES + 1)},
            {"least": {"ab_area_lore": "x" * 201}},
            {"least": {f"ab_{n}": "x" for n in range(11)}},
        ):
            await send_json(ana, {**ASKED, "request_id": "bad", **more})
            refused = await recv_answer(ana)
            assert (refused["type"], refused["code"]) == ("error", "malformed"), more
            assert "leak" not in refused["message"]
        assert saga_snapshot(saga_path) == before

        await send_json(ana, {**ASKED, "request_id": "r1"})
        assert (await recv_result(ana, "r1"))["status"] == "applied"
        with SagaReader.open(saga_path) as saga:
            (made,) = (
                each.record
                for each in saga.find(Character)
                if each.record.name == "Morwen"
            )
        assert (made.owner, made.play_state) == ("ana", "In Creation")
        assert made.mythic_kind == "kind_faerie_doctor"
        assert "vf_second_sight" in {each.id for each in made.virtues_and_flaws}
        assert made.creation_ledger

        after = saga_snapshot(saga_path)
        assert after != before
        await send_json(ana, {**ASKED, "request_id": "r2"})
        limited = await recv_answer(ana)
        assert (limited["type"], limited["code"]) == ("error", "rate_limited")
        assert saga_snapshot(saga_path) == after
        pipe.close_peer()
    finally:
        host.stop()
