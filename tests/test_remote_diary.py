"""What a Remote seat sends and is sent of the entries typed in a Diary."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from seat_kit import (
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    join_and_sign_in,
    recv_answer,
    saga_path_fixture,  # noqa: F401
    send_json,
    writer_fixture,  # noqa: F401
)
from test_diary_entries import held

from armarius.diary_lines import MOST_LONGER_TEXT, MOST_TYPED_WORDS
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost
from armarius.remote.limits import RateLimiter
from armarius.store import SagaReader


async def test_a_seats_messages_add_edit_remove_and_put_back(
    host: RemoteHost,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """None may say who asks, or leave out a part of what was typed."""
    monkeypatch.setattr(host, "_create_limiter", RateLimiter(1, 60))
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")

    async def ask(message: dict[str, Any]) -> dict[str, Any]:
        whole = {"character_id": "ch-ana", "request_id": "r", "as_role": "player"}
        await send_json(channel, {**whole, **message})
        return await recv_answer(channel)

    with SagaReader.open(saga_path) as saga:
        today = saga.info().date
    date = {"year": today.year, "month": today.month, "day": today.day}
    said = {"date": date, "words": "Said.", "activity": "Other", "longer_text": ""}
    added = {"type": "add_diary_entry", **said}
    assert (await ask(added))["status"] == "applied"
    [entry] = held(saga_path)
    assert (entry.actor, entry.as_player) == ("ana", True)
    assert entry.typed
    edited = {"type": "edit_diary_entry", **said, "words": "Said again."}
    edited |= {"entry_id": entry.typed.id, "version": 1}
    for bad in (
        {**added, "actor": "sg"},
        {**edited, "as_player": False},
        {**edited, "words": "x" * (MOST_TYPED_WORDS + 1)},
        {**edited, "longer_text": "x" * (MOST_LONGER_TEXT + 1)},
        {**edited, "activity": "Idling"},
        {name: value for name, value in edited.items() if name != "longer_text"},
    ):
        assert (await ask(bad))["code"] == "malformed"
    assert (await ask(added))["code"] == "rate_limited"
    assert held(saga_path) == [entry]
    # As long as it may be once its line endings are tidied.
    longest = "x" * (MOST_LONGER_TEXT - 2)
    edited["longer_text"] = f"{longest}\r\ny"
    assert (await ask(edited))["status"] == "applied"
    gone = {"type": "remove_diary_entry", "entry_id": entry.typed.id, "version": 2}
    assert (await ask(gone))["status"] == "applied"
    [removed] = held(saga_path)
    assert removed.typed and removed.typed.removed
    assert removed.typed.removed.by == "ana"
    back = {**gone, "type": "put_back_diary_entry", "version": 3}
    assert (await ask(back))["status"] == "applied"
    [kept] = held(saga_path)
    assert kept.words == "Said again." and kept.typed and not kept.typed.removed
    assert kept.longer_text == f"{longest}\ny"
    pipe.close_peer()
