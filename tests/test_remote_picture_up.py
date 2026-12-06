"""A new map sent up from a storyguide's Remote seat over a real connection
(picture_up.py, ADR 0029): the host checks it, keeps it by its hash in its
own maps folder and logs it; anything else is refused, and a lie about its
bytes is a strike."""

from __future__ import annotations

import hashlib
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from test_atlas import _png
from test_remote_records import Hosted
from test_seat_view import hidden_saga

from ars_magica_manager import picture_files, players
from ars_magica_manager.remote import audit, picture_up
from ars_magica_manager.remote.audit import AuditLog, audit_path
from ars_magica_manager.remote.changes import CHANGE_PART
from ars_magica_manager.remote.client import NOT_TAKEN, RemoteClient, UnreadableReply
from ars_magica_manager.remote.limits import Limits
from ars_magica_manager.remote.picture_up import picture_messages
from ars_magica_manager.remote.secure import ChannelError


def _big_png(size: int) -> bytes:
    """A PNG's header, then filler up to `size` bytes: as much as a large
    map, read as a picture by its header."""
    head = _png(4, 3)
    return head + bytes(size - len(head))


@pytest_asyncio.fixture
async def hosted() -> AsyncIterator[Hosted]:
    saga = hidden_saga()
    anna = players.find(saga, "Anna")
    assert anna is not None
    anna.role = players.STORYGUIDE
    serving = Hosted(saga)
    serving.port = await serving.host.start()
    yield serving
    await serving.host.stop()


@pytest_asyncio.fixture
async def as_player() -> AsyncIterator[Hosted]:
    saga = hidden_saga()
    anna = players.find(saga, "Anna")
    assert anna is not None
    # Anna plays the first character, and no other.
    saga.characters[0].background.player_ids = [anna.id]
    serving = Hosted(saga)
    serving.port = await serving.host.start()
    yield serving
    await serving.host.stop()


def _events(hosted: Hosted) -> list[tuple[str, str]]:
    return [
        (e.event, e.record)
        for e in AuditLog(audit_path(hosted.saga.name)).entries()
        if e.event in (audit.PICTURE_KEPT, audit.PICTURE_REFUSED)
    ]


async def test_a_storyguides_map_is_kept_by_the_host_in_parts(hosted: Hosted) -> None:
    # More parts than the connection's pace lets through in its window: a
    # picture's parts are taken outside it.
    data = _big_png(CHANGE_PART * (Limits().messages_per_window + 5))
    client = await hosted.signed_in()
    try:
        name = await client.send_picture(picture_files.MAPS, "saga", data)
        again = await client.send_picture(picture_files.MAPS, "saga", data)
        # The connection goes on as before.
        assert await client.hello()
    finally:
        await client.close()
    assert name == again == hashlib.sha256(data).hexdigest()[:20] + ".png"
    kept = picture_files.KINDS[picture_files.MAPS].directory() / name
    assert kept.read_bytes() == data
    # The log says how much each sign-in sent, for the host to see.
    logged = f"maps:saga:{name}:{len(data)}"
    assert _events(hosted) == [(audit.PICTURE_KEPT, logged)] * 2


async def test_only_a_pictures_own_parts_go_outside_the_pace(hosted: Hosted) -> None:
    # A head announcing many parts lends nothing to other messages: they
    # are paced as ever, and a flood still ends the connection.
    window = Limits().messages_per_window
    head = picture_messages(
        picture_files.MAPS, "saga", _big_png(CHANGE_PART * (window + 5))
    )[0]
    client = await hosted.signed_in()
    greeted = 0
    try:
        assert await _raw(client, [head]) == ["more"]
        with pytest.raises(ChannelError):
            for _ in range(window * 2):
                await client.hello()
                greeted += 1
    finally:
        await client.close()
    assert greeted < window


async def test_a_small_map_goes_in_one_message(hosted: Hosted) -> None:
    data = _png(30, 20)
    client = await hosted.signed_in()
    try:
        name = await client.send_picture(picture_files.MAPS, "saga", data)
    finally:
        await client.close()
    assert (picture_files.KINDS[picture_files.MAPS].directory() / name).is_file()


async def test_a_player_may_not_send_a_map(as_player: Hosted) -> None:
    client = await as_player.signed_in()
    try:
        with pytest.raises(picture_files.PictureNotKept) as refused:
            await client.send_picture(picture_files.MAPS, "saga", _png(3, 3))
    finally:
        await client.close()
    assert refused.value.why == NOT_TAKEN
    assert _events(as_player) == [(audit.PICTURE_REFUSED, "maps:saga")]
    assert not list(picture_files.KINDS[picture_files.MAPS].directory().glob("*"))


@pytest.mark.parametrize(
    ("folder", "record"),
    [("portraits", "saga"), ("maps", "characters:aelfric"), ("../maps", "saga")],
)
async def test_only_a_map_for_the_saga_may_be_sent(
    hosted: Hosted, folder: str, record: str
) -> None:
    client = await hosted.signed_in()
    try:
        with pytest.raises(picture_files.PictureNotKept):
            await client.send_picture(folder, record, _png(3, 3))
    finally:
        await client.close()
    assert _events(hosted) == [(audit.PICTURE_REFUSED, f"{folder}:{record}")]


def _anna_and_another(hosted: Hosted) -> tuple[str, str]:
    """A character of Anna's as a player, and one not hers, as a
    portrait's record."""
    own, other = hosted.saga.characters[:2]
    return (
        picture_files.character_record(own.id),
        picture_files.character_record(other.id),
    )


async def test_a_player_sends_their_own_characters_portrait(as_player: Hosted) -> None:
    data = _png(30, 40)
    own, _ = _anna_and_another(as_player)
    client = await as_player.signed_in()
    try:
        name = await client.send_picture(picture_files.PORTRAITS, own, data)
    finally:
        await client.close()
    kept = picture_files.KINDS[picture_files.PORTRAITS].directory() / name
    assert kept.read_bytes() == data
    assert _events(as_player) == [
        (audit.PICTURE_KEPT, f"portraits:{own}:{name}:{len(data)}")
    ]


async def test_a_player_may_not_send_another_characters_portrait(
    as_player: Hosted,
) -> None:
    _, theirs = _anna_and_another(as_player)
    client = await as_player.signed_in()
    try:
        with pytest.raises(picture_files.PictureNotKept):
            await client.send_picture(picture_files.PORTRAITS, theirs, _png(3, 3))
    finally:
        await client.close()
    assert _events(as_player) == [(audit.PICTURE_REFUSED, f"portraits:{theirs}")]
    assert not list(picture_files.KINDS[picture_files.PORTRAITS].directory().glob("*"))


async def test_a_seat_behind_the_host_is_told_the_portrait_isnt_its_to_send(
    as_player: Hosted,
) -> None:
    # The seat's copy still had the character as Anna's: since given to
    # another Player, or removed. The host's refusal is the same for both,
    # and the seat's words blame neither the host's version nor which.
    _, theirs = _anna_and_another(as_player)
    said = []
    client = await as_player.signed_in()
    try:
        for record in (theirs, "characters:nobody"):
            with pytest.raises(picture_files.PictureNotKept) as refused:
                await client.send_picture(picture_files.PORTRAITS, record, _png(3, 3))
            said.append(refused.value.why)
    finally:
        await client.close()
    assert said[0] == said[1] == NOT_TAKEN
    assert "isn't yours to send" in NOT_TAKEN
    assert "too old" not in NOT_TAKEN


async def test_a_storyguide_sends_any_characters_portrait(hosted: Hosted) -> None:
    _, theirs = _anna_and_another(hosted)
    client = await hosted.signed_in()
    try:
        name = await client.send_picture(picture_files.PORTRAITS, theirs, _png(3, 3))
    finally:
        await client.close()
    assert (picture_files.KINDS[picture_files.PORTRAITS].directory() / name).is_file()


async def test_a_portrait_for_no_character_is_refused(hosted: Hosted) -> None:
    client = await hosted.signed_in()
    try:
        with pytest.raises(picture_files.PictureNotKept):
            await client.send_picture(
                picture_files.PORTRAITS, "characters:nobody", _png(3, 3)
            )
    finally:
        await client.close()


async def test_a_portrait_over_its_cap_is_refused_naming_it(as_player: Hosted) -> None:
    own, _ = _anna_and_another(as_player)
    client = await as_player.signed_in()
    try:
        with pytest.raises(picture_files.PictureNotKept) as refused:
            await client.send_picture(
                picture_files.PORTRAITS, own, _big_png(5 * picture_files.MB + 1)
            )
    finally:
        await client.close()
    assert "5 MB, the most a portrait may be" in refused.value.why


async def test_a_file_that_isnt_a_picture_is_refused_with_why(hosted: Hosted) -> None:
    client = await hosted.signed_in()
    try:
        with pytest.raises(picture_files.PictureNotKept) as refused:
            await client.send_picture(picture_files.MAPS, "saga", b"not a picture")
    finally:
        await client.close()
    assert refused.value.why == picture_files.NOT_A_PICTURE


async def test_a_picture_without_a_size_in_its_header_is_refused(
    hosted: Hosted,
) -> None:
    client = await hosted.signed_in()
    try:
        with pytest.raises(picture_files.PictureNotKept) as refused:
            await client.send_picture(picture_files.MAPS, "saga", b"\xff\xd8\xff" * 9)
    finally:
        await client.close()
    assert "no size" in refused.value.why


async def test_a_png_cut_short_is_refused_and_the_connection_goes_on(
    hosted: Hosted,
) -> None:
    client = await hosted.signed_in()
    try:
        with pytest.raises(picture_files.PictureNotKept) as refused:
            await client.send_picture(picture_files.MAPS, "saga", _png(3, 3)[:20])
        assert "no size" in refused.value.why
        assert await client.hello()
    finally:
        await client.close()


async def test_one_sign_in_may_send_only_so_much(
    hosted: Hosted, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _big_png(CHANGE_PART * 2)
    monkeypatch.setattr(picture_up, "SIGN_IN_CAP", len(data) * 2)
    client = await hosted.signed_in()
    try:
        await client.send_picture(picture_files.MAPS, "saga", data)
        await client.send_picture(picture_files.MAPS, "saga", data)
        with pytest.raises(picture_files.PictureNotKept) as refused:
            await client.send_picture(picture_files.MAPS, "saga", _png(3, 3))
    finally:
        await client.close()
    assert refused.value.why == picture_up.PAST_SIGN_IN_CAP


async def _raw(client: RemoteClient, messages: list[tuple[str, dict]]) -> list[str]:
    return [(await client.request(name, body)).type for name, body in messages]


async def test_a_lie_about_the_bytes_is_refused_and_nothing_kept(
    hosted: Hosted,
) -> None:
    data = _big_png(CHANGE_PART + 10)
    messages = picture_messages(picture_files.MAPS, "saga", data)
    messages[0][1]["sha256"] = "0" * 64
    client = await hosted.signed_in()
    try:
        assert await _raw(client, messages) == ["more", "refused"]
    finally:
        await client.close()
    assert not list(picture_files.KINDS[picture_files.MAPS].directory().glob("*"))
    assert _events(hosted) == [(audit.PICTURE_REFUSED, "maps:saga")]


@pytest.mark.parametrize(
    "lie",
    [
        {"size": picture_up.LARGEST + 1},
        {"parts": 1},
        {"parts": 3},
        {"data": "not base64!"},
        {"size": 10},
    ],
    ids=["over-any-cap", "too-few-parts", "too-many-parts", "not-base64", "short"],
)
async def test_a_hostile_head_is_refused_and_nothing_kept(
    hosted: Hosted, lie: dict
) -> None:
    head = picture_messages(picture_files.MAPS, "saga", _big_png(CHANGE_PART + 10))[0]
    head[1].update(lie)
    client = await hosted.signed_in()
    try:
        assert await _raw(client, [head]) == ["refused"]
    finally:
        await client.close()
    assert not list(picture_files.KINDS[picture_files.MAPS].directory().glob("*"))


async def test_parts_out_of_order_or_unasked_for_are_refused(hosted: Hosted) -> None:
    data = _big_png(CHANGE_PART * 3)
    head, first, second = picture_messages(picture_files.MAPS, "saga", data)
    client = await hosted.signed_in()
    try:
        assert await _raw(client, [second]) == ["refused"]
        assert await _raw(client, [head, second, first]) == [
            "more",
            "refused",
            "refused",
        ]
    finally:
        await client.close()


async def test_a_hostile_hosts_name_for_the_picture_is_unreadable() -> None:
    from ars_magica_manager.remote.client import _picture_name
    from ars_magica_manager.remote.protocol import Reply

    for name in ("../saga.json", "C:x.png", "", "x.exe"):
        with pytest.raises(UnreadableReply):
            _picture_name(Reply(picture_up.KEPT, {"name": name}))
    assert _picture_name(Reply(picture_up.KEPT, {"name": "ab.png"})) == "ab.png"
    with pytest.raises(picture_files.PictureNotKept, match="full"):
        _picture_name(Reply(picture_up.NOT_KEPT, {"why": "full"}))


def test_a_picture_too_large_for_any_kind_isnt_sent() -> None:
    with pytest.raises(ValueError, match="larger than"):
        picture_messages(picture_files.MAPS, "saga", bytes(picture_up.LARGEST + 1))
    with pytest.raises(ValueError):
        picture_messages(picture_files.MAPS, "saga", b"")
