"""Making a character from a template from a player's seat, over the wire."""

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
from armarius.records import Character
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost
from armarius.remote.limits import Limits
from armarius.store import SagaReader

#: Everything a seat may say of a template.
ASKED: dict[str, Any] = {
    "type": "create_from_template",
    "template_id": "template_flambeau",
    "name": "Leandro",
    "answers": {"area": "Rhine", "language": "German"},
    "start_in_play": True,
    "as_role": "player",
}


async def test_a_character_from_a_template_is_made_over_wire(
    writer: SingleWriter, identity: ident.HostIdentity, saga_path: Path
) -> None:
    host = RemoteHost(
        writer=writer,
        saga_path=saga_path,
        identity=identity,
        limits=Limits(max_message=4096, max_strikes=20, max_creates_per_window=2),
    )
    try:
        ana, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
        before = saga_snapshot(saga_path)
        # Nothing in the message can say who plays them or what they have.
        for more in (
            {"owner": "ben"},
            {"play_state": "In Play"},
            {"arts": [{"art": "creo", "xp": 5}]},
            {"template_id": "C:/leak"},
            {"name": ""},
            {"answers": {"area": "x" * 201, "language": "German"}},
            {"answers": {f"a{n}": "x" for n in range(11)}},
        ):
            await send_json(ana, {**ASKED, "request_id": "bad", **more})
            refused = await recv_answer(ana)
            assert (refused["type"], refused["code"]) == ("error", "malformed")
            assert "leak" not in refused["message"]

        await send_json(ana, {**ASKED, "request_id": "r1", "covenant_id": "cov-hidden"})
        hidden = await recv_result(ana, "r1")
        assert hidden["status"] == "refused"
        assert saga_snapshot(saga_path) == before

        await send_json(ana, {**ASKED, "request_id": "r2"})
        assert (await recv_result(ana, "r2"))["status"] == "applied"
        with SagaReader.open(saga_path) as saga:
            (made,) = (
                each.record
                for each in saga.find(Character)
                if each.record.name == "Leandro"
            )
        assert (made.owner, made.play_state) == ("ana", "In Play")
        assert made.house == "house_flambeau"

        # Both of what the window allows are used, whichever way one is made.
        after = saga_snapshot(saga_path)
        by_hand = {
            "type": "create",
            "kind": "character",
            "fields": {"name": "Trianoma", "play_state": "In Creation"},
            "words": "Joined.",
            "as_role": "player",
        }
        for third in (ASKED, by_hand):
            await send_json(ana, {**third, "request_id": "r3"})
            limited = await recv_answer(ana)
            assert (limited["type"], limited["code"]) == ("error", "rate_limited")
        assert saga_snapshot(saga_path) == after
        pipe.close_peer()
    finally:
        host.stop()
