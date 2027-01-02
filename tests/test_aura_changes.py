"""How much each kind of day changes each realm's auras in a saga: who may set
it, who may read it, and what it does to a roll at a Place.

*Ars Magica Fifth Edition: Definitive Edition*, printed pages 415 and 418."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    Falls,
    assert_refused_unchanged,
    diary_read,
    new_saga,
    saga_snapshot,
    writer_on,
)
from rules_kit import CAST, FLAMMA
from seat_kit import (
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    join_and_sign_in,
    recv_answer,
    recv_json,
    saga_path_fixture,  # noqa: F401
    send_json,
    writer_fixture,  # noqa: F401
)

from armarius.commands import (
    Applied,
    AtPlace,
    BotchDice,
    Command,
    Desk,
    Seat,
    SetAuraChanges,
)
from armarius.records import Aura, AuraChange, Place, SagaDate
from armarius.remote import identity as ident
from armarius.remote.client import parse_remote_view
from armarius.remote.host import RemoteHost
from armarius.remote.protocol import (
    WireProtocolError,
    decode_client_message,
    serialize_seat_view,
)
from armarius.seats import DESKTOP, Viewer, seat_view
from armarius.store import SagaReader

SG_SEAT, ANA_SEAT = Seat("sg"), Seat("ana")
SG, ANA = Viewer("sg", "storyguide"), Viewer("ana", "player")

SUNDAY = AuraChange(realm="divine", day_kind="sunday", amount=1)
NIGHT = AuraChange(realm="divine", day_kind="night", amount=-1)
FAERIE_SUNDAY = AuraChange(realm="faerie", day_kind="sunday", amount=-3)
FAERIE_NIGHT = AuraChange(realm="faerie", day_kind="night", amount=2)
KEPT = (SUNDAY, NIGHT, FAERIE_NIGHT)


def test_only_a_storyguide_sets_them_and_a_stale_change_is_refused(tmp_path: Path):
    path = new_saga(tmp_path)
    with writer_on(path) as writer, SagaReader.open(path) as saga:
        writer.admit("ana", "player")
        writer.admit("sg", "storyguide")

        def refused(command: Command, reason: Any) -> None:
            assert_refused_unchanged(writer, path, command, reason=reason)

        asked = SetAuraChanges(
            actor=SG_SEAT, instead_of=(), changes=(FAERIE_NIGHT, NIGHT, SUNDAY)
        )
        refused(replace(asked, actor=ANA_SEAT), "not permitted")
        refused(replace(asked, changes=(SUNDAY, replace(SUNDAY, amount=2))), "invalid")
        assert isinstance(writer.submit(asked).result(10), Applied)
        assert saga.info() == replace(INFO, aura_changes=KEPT)
        words = "Auras by Day changed since it was opened."
        assert_refused_unchanged(writer, path, asked, reason="stale", match=words)
        # The same ones in another order are what was read, and change nothing.
        again = replace(asked, instead_of=(NIGHT, FAERIE_NIGHT, SUNDAY))
        assert writer.submit(again).result(10) == Applied(None)
        taken_off = replace(again, actor=Desk(), changes=())
        assert isinstance(writer.submit(taken_off).result(10), Applied)
        assert saga.info() == INFO
    # However they were listed when the saga was made, they are kept in one order.
    assert replace(INFO, aura_changes=KEPT[::-1]).aura_changes == KEPT


def test_a_players_view_never_says_what_is_set_or_that_anything_is(tmp_path: Path):
    path = new_saga(tmp_path)
    with writer_on(path) as writer, SagaReader.open(path) as saga:
        writer.admit("sg", "storyguide")
        before = seat_view(saga, ANA)
        asked = SetAuraChanges(actor=SG_SEAT, instead_of=(), changes=KEPT)
        assert isinstance(writer.submit(asked).result(10), Applied)
        after = seat_view(saga, ANA)
        assert replace(after, change_counter=before.change_counter) == before
        assert "aura" not in repr(after.info)
        for viewer in (SG, DESKTOP):
            seen = parse_remote_view(dict(serialize_seat_view(seat_view(saga, viewer))))
            assert seen.info.aura_changes == KEPT
            assert [each.words for each in diary_read(saga, viewer)] == [
                "Auras by Day was changed."
            ]


@pytest.mark.parametrize(
    ("changes", "day", "night", "rating", "reason"),
    [
        (KEPT, 2, True, 7, " (night)"),
        (KEPT, 2, False, 5, ""),
        ((), 2, True, 5, ""),
        ((FAERIE_SUNDAY, FAERIE_NIGHT), 1, True, 4, " (Sunday and night)"),
    ],
)
def test_a_roll_at_a_place_has_the_change_and_only_a_storyguide_the_reason(
    tmp_path: Path,
    changes: tuple[AuraChange, ...],
    day: int,
    night: bool,
    rating: int,
    reason: str,
):
    """DE p. 411: a Faerie aura adds half its rating, rounded down, to magic,
    and a botch die for each point. 1 March 1220 was a Sunday."""
    date = SagaDate(year=1220, month=3, day=day, night=night)
    mound = Place(
        id="mound", name="Mound", auras=(Aura(realm="faerie", rating=5),), known=True
    )
    path = new_saga(
        tmp_path,
        replace(FLAMMA, owner="ana"),
        mound,
        info=replace(INFO, date=date, aura_changes=changes),
    )
    with (
        writer_on(path, dice=Falls(*[5] * 20)) as writer,
        SagaReader.open(path) as saga,
    ):
        writer.admit("ana", "player")
        writer.admit("sg", "storyguide")
        for seat, why in ((SG_SEAT, reason), (ANA_SEAT, "")):
            cast = replace(CAST, actor=seat, place=AtPlace("mound"), mode="stress")
            base = writer.base_botch_dice(cast, saga)
            made = writer.submit(cast).result(10)
            assert isinstance(base, BotchDice) and isinstance(made, Applied)
            (shown,) = made.rolls
            for lines, amount in (
                (shown.lines, rating // 2),
                (shown.breakdown.botch_dice, rating),
                (base.lines, rating),
            ):
                assert [
                    (each.label, each.amount)
                    for each in lines
                    if each.source_id == "aura"
                ] == [(f"Faerie aura {rating}{why}", amount)]


SAID: dict[str, Any] = {"realm": "faerie", "day_kind": "night", "amount": 2}
SET: dict[str, Any] = {
    "type": "set_aura_changes",
    "request_id": "r",
    "as_role": "storyguide",
    "instead_of": [],
    "changes": [SAID],
}


@pytest.mark.parametrize(
    "wrong",
    [
        {"changes": [{**SAID, "amount": 0}]},
        {"changes": [{**SAID, "amount": 10}]},
        {"changes": [{**SAID, "amount": -10}]},
        {"changes": [{**SAID, "amount": True}]},
        {"changes": [{**SAID, "realm": "mundane"}]},
        {"changes": [{**SAID, "day_kind": "neither"}]},
        {"changes": [{**SAID, "known": True}]},
        {"changes": [SAID] * 21},
        {"instead_of": [SAID] * 21},
        {"instead_of": None},
        {"read": {}},
    ],
)
def test_a_message_that_says_no_such_change_is_malformed(wrong: dict[str, Any]):
    assert decode_client_message(json.dumps(SET).encode()).type == SET["type"]
    with pytest.raises(WireProtocolError) as caught:
        decode_client_message(json.dumps({**SET, **wrong}).encode())
    assert caught.value.code == "malformed"


async def test_a_storyguides_seat_sets_them_over_the_wire_and_a_player_doesnt(
    host: RemoteHost, identity: ident.HostIdentity, saga_path: Path
) -> None:
    sg_ch, sg_pipe, _ = await join_and_sign_in(host, identity.pin, "sg", "storyguide")
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    before = saga_snapshot(saga_path)
    await send_json(ana_ch, {**SET, "as_role": "player"})
    assert (await recv_answer(ana_ch))["reason"] == "not permitted"
    assert saga_snapshot(saga_path) == before
    await send_json(sg_ch, SET)
    assert (await recv_answer(sg_ch))["status"] == "applied"
    for channel, expected in ((sg_ch, (FAERIE_NIGHT,)), (ana_ch, ())):
        await send_json(channel, {"type": "get_view", "request_id": "v"})
        # A player was pushed no view, as nothing they may see has changed.
        answer = await (recv_answer if channel is sg_ch else recv_json)(channel)
        assert answer["type"] == "view"
        assert parse_remote_view(answer["view"]).info.aura_changes == expected
    for pipe in (sg_pipe, ana_pipe):
        pipe.close_peer()
