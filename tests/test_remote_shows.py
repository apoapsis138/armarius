"""Shows over real connections (remote/showing.py): a storyguide's seat
Shows through the host, which gives Reads on a live Handout; each seat's
copy of the saga then holds that Handout, and the record or picture it
shows, only while its Player reads it (ADR 0038)."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from test_remote_events import Table, _fenced

from ars_magica_manager import (
    chronicle,
    handout_arrangement,
    handout_list,
    paths,
    references,
    shows,
    storage,
    story_lines,
    viewing,
)
from ars_magica_manager.forms import show as show_forms
from ars_magica_manager.handout_arrangement import Arrange
from ars_magica_manager.models import (
    SEALED_LETTER,
    AtlasMap,
    Character,
    Covenant,
    Handout,
    HandoutPicture,
    Saga,
    Secret,
)
from ars_magica_manager.remote import showing
from ars_magica_manager.remote.client import RemoteClient, ShowRefused
from ars_magica_manager.remote.protocol import REFUSED_TYPE, Body

HOST = viewing.HOST
PICTURE = b"\x89PNG\r\n\x1a\n" + b"map" * 30


@pytest_asyncio.fixture
async def table() -> AsyncIterator[Table]:
    found = Table()
    found.saga.maps = [AtlasMap(id="m", name="The Rhine", picture="rhine.png")]
    for folder, name in ((paths.MAPS, "rhine.png"), (paths.HANDOUTS, "seal.png")):
        kept = paths.data_dir() / folder
        kept.mkdir(parents=True, exist_ok=True)
        (kept / name).write_bytes(PICTURE)
    storage.save_saga(found.saga)
    found.port = await found.host.start()
    yield found
    await found.host.stop()


def _host_show(table: Table, call: chronicle.ShowCall) -> chronicle.Entry:
    return shows.show(
        table.book,
        table.saga,
        table.saga.sessions[0],
        call,
        by=HOST,
        save=storage.save_saga,
    )


async def _saga_of(seat: RemoteClient) -> Saga:
    _stamp, found = await seat.read_saga()
    assert found is not None
    return found


def _leads_as_storyguide(table: Table, name: str) -> str:
    """Make Player `name` a storyguide who runs the Session; their id."""
    player_id = table.id_of(name)
    next(p for p in table.saga.players if p.id == player_id).role = viewing.STORYGUIDE
    table.saga.sessions[0].storyguide_id = player_id
    return player_id


def _wolf(table: Table) -> None:
    """A grog the troupe doesn't know of."""
    table.saga.characters.append(
        Character(id="wolf", name="Wolf", type="grog", known=False)
    )
    storage.save_saga(table.saga)


async def test_a_record_shown_reaches_only_the_seats_it_was_shown_to(
    table: Table,
) -> None:
    """The Wolf, unknown to the troupe, shown to Anna: her seat holds its
    Handout and the record to draw it from; Bea's holds neither."""
    _wolf(table)
    anna_id = table.id_of("Anna")
    entry = _host_show(
        table,
        chronicle.ShowCall(
            "The Wolf", references.Ref("characters", "wolf", ""), to=(anna_id,)
        ),
    )
    anna, bea = await table.seat("Anna"), await table.seat("Bea")
    try:
        for_anna, for_bea = await _saga_of(anna), await _saga_of(bea)
    finally:
        await anna.close()
        await bea.close()

    opened = show_forms.opened(for_anna, entry, anna_id, lambda _f, _n: None)
    assert isinstance(opened, shows.Shown) and "Wolf" in opened.text
    assert [h.source for h in for_anna.handouts] == ["characters:wolf"]
    assert for_bea.handouts == [] and for_bea.character("wolf") is None


async def test_no_seat_reads_a_withdrawn_show(table: Table) -> None:
    """Bea runs the Session from her seat and withdraws the Show she gave
    Anna: Anna's seat holds the Handout, and fetches its picture, only
    until then."""
    bea_id, anna_id = _leads_as_storyguide(table, "Bea"), table.id_of("Anna")
    table.saga.handouts = [
        Handout("seal", "A seal", pictures=[HandoutPicture(paths.HANDOUTS, "seal.png")])
    ]
    storage.save_saga(table.saga)
    call = chronicle.ShowCall(
        "The seal", picture=(paths.HANDOUTS, "seal.png"), to=(anna_id,)
    )
    anna, bea = await table.seat("Anna"), await table.seat("Bea")
    try:
        number = await bea.show(call)
        held = await _saga_of(anna)
        before = await anna.picture(paths.HANDOUTS, "seal.png")
        with pytest.raises(ShowRefused, match="storyguide"):
            await anna.withdraw(number)
        await bea.withdraw(number)
        after = await _saga_of(anna)
    finally:
        await anna.close()
        await bea.close()

    assert [h.source for h in held.handouts] == ["picture:handouts:seal.png"]
    assert before == PICTURE
    assert after.handouts == []
    book = chronicle.read(table.saga, table.saga.sessions[0])
    book.refresh()
    assert (book.entries[-1].kind, book.entries[-1].author) == (
        chronicle.WITHDRAWN,
        bea_id,
    )


async def test_a_seat_arranges_its_own_handouts_and_no_one_elses(
    table: Table,
) -> None:
    anna_id = table.id_of("Anna")
    entry = _host_show(
        table,
        chronicle.ShowCall(
            "Aelfric", references.Ref("characters", "aelfric", ""), to=(anna_id,)
        ),
    )
    key = handout_list.written_key(str(entry.body["handout"]))
    anna, bea = await table.seat("Anna"), await table.seat("Bea")
    try:
        await anna.arrange_handouts(anna_id, Arrange(key, title="Mine", pinned=True))
        kept = await anna.handout_arrangement(anna_id)
        with pytest.raises(ShowRefused, match="Only you"):
            await bea.arrange_handouts(anna_id, Arrange(key, title="Hers"))
        with pytest.raises(ShowRefused, match="Only you"):
            await bea.handout_arrangement(anna_id)
        with pytest.raises(ShowRefused, match="isn't in your list"):
            await anna.arrange_handouts(anna_id, Arrange("nothing:here", pinned=True))
    finally:
        await anna.close()
        await bea.close()

    [place] = kept.places
    assert (place.key, place.title, place.pinned) == (key, "Mine", True)
    on_file = handout_arrangement.load(table.saga.id, anna_id)
    assert on_file.places[0].title == "Mine"


async def test_a_written_handouts_picture_reaches_only_the_seats_shown(
    table: Table,
) -> None:
    table.saga.handouts = [
        Handout(
            "letter",
            "A letter",
            stationery=SEALED_LETTER,
            text="[picture 1]",
            pictures=[HandoutPicture(paths.HANDOUTS, "seal.png")],
        )
    ]
    storage.save_saga(table.saga)
    _host_show(
        table,
        chronicle.ShowCall("A letter", handout="letter", to=(table.id_of("Bea"),)),
    )
    anna, bea = await table.seat("Anna"), await table.seat("Bea")
    try:
        for_bea = await bea.picture(paths.HANDOUTS, "seal.png")
        for_anna = await anna.picture(paths.HANDOUTS, "seal.png")
    finally:
        await anna.close()
        await bea.close()

    assert for_bea == PICTURE
    assert for_anna is None


async def test_a_show_reaches_its_seat_for_it_without_any_players_id(
    table: Table,
) -> None:
    anna_id = table.id_of("Anna")
    _host_show(
        table,
        chronicle.ShowCall(
            "Aelfric", references.Ref("characters", "aelfric", ""), to=(anna_id,)
        ),
    )
    fence = table.fence()
    anna, bea = await table.seat("Anna"), await table.seat("Bea")
    try:
        for_anna = await _fenced(anna, 1, fence, "s1")
        for_bea = await _fenced(bea, 1, fence, "s1")
    finally:
        await anna.close()
        await bea.close()

    [(_s, shown)] = for_anna
    assert shown.kind == chronicle.SHOW and shown.for_you is True
    assert shows.is_live(shown)
    assert anna_id not in json.dumps(shown.body)
    assert for_bea == []


async def test_a_storyguides_seat_shows_through_the_host(table: Table) -> None:
    """Bea runs the Session from her seat: the host gives the Reads and
    writes the Show as hers; Anna, a player, is refused."""
    bea_id = table.id_of("Bea")
    table.saga.sessions[0].storyguide_id = bea_id
    storage.save_saga(table.saga)
    call = chronicle.ShowCall("The Rhine", picture=(paths.MAPS, "rhine.png"))
    anna, bea = await table.seat("Anna"), await table.seat("Bea")
    try:
        with pytest.raises(ShowRefused, match="storyguide"):
            await anna.show(call)
        number = await bea.show(call)
    finally:
        await anna.close()
        await bea.close()

    book = chronicle.read(table.saga, table.saga.sessions[0])
    book.refresh()
    entry = next(e for e in book.entries if e.number == number)
    assert (entry.kind, entry.author) == (chronicle.SHOW, bea_id)
    saga = storage.load_saga(table.saga.id)
    [handout] = saga.handouts
    assert handout.source == "picture:maps:rhine.png"
    assert handout.pictures == [HandoutPicture(paths.MAPS, "rhine.png")]
    assert set(handout.grants) == {table.id_of("Anna")}


async def test_a_seat_shows_the_chosen_holder_of_a_shared_picture(table: Table) -> None:
    _leads_as_storyguide(table, "Bea")
    ford = "ford-" + "long-name-" * 11 + "map"
    table.saga.maps.append(AtlasMap(id=ford, name="The Ford", picture="rhine.png"))
    storage.save_saga(table.saga)
    async with await table.seat("Bea") as bea:
        await bea.hello()
        for holder in ("m", ford):
            await bea.show(
                chronicle.ShowCall(holder, picture=(paths.MAPS, "rhine.png", holder))
            )
        with pytest.raises(ShowRefused, match=shows.CHOOSE):
            await bea.show(
                chronicle.ShowCall("Gone", picture=(paths.MAPS, "rhine.png", "gone"))
            )

    saga = storage.load_saga(table.saga.id)
    assert [h.pictures for h in saga.handouts] == [
        [HandoutPicture(paths.MAPS, "rhine.png", "m")],
        [HandoutPicture(paths.MAPS, "rhine.png", ford)],
    ]


async def test_show_refuses_a_malformed_picture_holder(table: Table) -> None:
    _leads_as_storyguide(table, "Bea")
    storage.save_saga(table.saga)
    async with await table.seat("Bea") as bea:
        for holder in (123, "x" * 201):
            reply = await bea.request(
                "show",
                {
                    "title": "Map",
                    "folder": paths.MAPS,
                    "name": "rhine.png",
                    "holder_id": holder,
                },
            )
            assert reply.type == REFUSED_TYPE


async def test_a_seat_gets_a_shown_portrait_without_its_hidden_holder(
    table: Table,
) -> None:
    anna_id = table.id_of("Anna")
    _wolf(table)
    wolf = table.saga.character("wolf")
    assert wolf is not None
    wolf.portrait = "face.png"
    portraits = paths.data_dir() / paths.PORTRAITS
    portraits.mkdir(parents=True, exist_ok=True)
    (portraits / wolf.portrait).write_bytes(PICTURE)
    _host_show(
        table,
        chronicle.ShowCall(
            "A face",
            picture=(paths.PORTRAITS, "face.png", "wolf"),
            to=(anna_id,),
        ),
    )
    async with await table.seat("Anna") as anna:
        held = await _saga_of(anna)
        assert held.character("wolf") is None
        [handout] = held.handouts
        assert handout.pictures == [HandoutPicture(paths.PORTRAITS, "face.png")]
        assert await anna.picture(paths.PORTRAITS, "face.png") == PICTURE

        # A separate record Show can leave the character in Anna's snapshot
        # to draw its Handout. That still gives no right to Show the holder.
        _host_show(
            table,
            chronicle.ShowCall(
                "The Wolf",
                references.Ref("characters", "wolf", ""),
                to=(anna_id,),
            ),
        )
        table.saga.sessions[0].storyguide_id = anna_id
        storage.save_saga(table.saga)
        assert (await _saga_of(anna)).character("wolf") is not None
        await anna.hello()
        with pytest.raises(ShowRefused, match=shows.CHOOSE):
            await anna.show(
                chronicle.ShowCall(
                    "A face",
                    picture=(paths.PORTRAITS, "face.png", "wolf"),
                )
            )


async def test_a_storyguides_seat_sends_the_secrets_it_ticked(table: Table) -> None:
    """Bea, a storyguide, runs the Session from her seat and Shows Aelfric
    with his second Secret: the Handout keeps it, and not the first."""
    _leads_as_storyguide(table, "Bea")
    aelfric = table.saga.character("aelfric")
    assert aelfric is not None
    aelfric.secrets = [Secret("Kept", "KEPT-SECRET"), Secret("Other", "OTHER-SECRET")]
    storage.save_saga(table.saga)
    other = (1, shows.secret_mark(aelfric.secrets[1]))
    call = chronicle.ShowCall(
        "Aelfric",
        references.Ref("characters", "aelfric", ""),
        secrets=(other,),
        reveal=True,
    )
    bea = await table.seat("Bea")
    try:
        await bea.show(call)
    finally:
        await bea.close()

    [handout] = storage.load_saga(table.saga.id).handouts
    [given] = handout.shows[0].secrets
    assert given.text == "OTHER-SECRET"


def test_a_seats_show_carries_its_ticks_and_reveal_and_refuses_a_bad_tick() -> None:
    body: Body = {"title": "T", "kind": "characters", "id": "a", "reveal": True}
    body["secrets"] = "1:ab\n3:cd"
    call = showing.call_of(body)
    assert call.secrets == ((1, "ab"), (3, "cd")) and call.reveal
    for bad in ("1", "-1:ab", "x:ab", "1:ab\n\n2", "1:"):
        with pytest.raises(ValueError, match=shows.NOT_A_SECRET):
            showing.call_of({"title": "T", "kind": "characters", "secrets": bad})


def test_a_seats_show_of_a_name_without_its_folder_or_kind_is_refused() -> None:
    # Never dropped unread: a picture is a folder and a name, a record a
    # kind and an id.
    for half in ({"name": "../\x00"}, {"id": "aelfric"}):
        with pytest.raises(ValueError, match=shows.CHOOSE):
            showing.call_of({"title": "T", **half})


async def test_a_storyguides_seat_shows_a_written_handout(table: Table) -> None:
    table.saga.handouts = [Handout("letter", "A letter", text="Hail")]
    bea_id = _leads_as_storyguide(table, "Bea")
    storage.save_saga(table.saga)
    bea = await table.seat("Bea")
    try:
        number = await bea.show(chronicle.ShowCall("A letter", handout="letter"))
    finally:
        await bea.close()

    book = chronicle.read(table.saga, table.saga.sessions[0])
    book.refresh()
    entry = next(e for e in book.entries if e.number == number)
    assert (entry.author, entry.body["handout"]) == (bea_id, "letter")
    [handout] = storage.load_saga(table.saga.id).handouts
    assert set(handout.grants) == {table.id_of("Anna")}


async def _refusals(seat: RemoteClient, calls: list[chronicle.ShowCall]) -> set[str]:
    """Why the host refused each of `calls`, which it must."""
    found = set()
    for call in calls:
        with pytest.raises(ShowRefused) as refused:
            await seat.show(call)
        found.add(str(refused.value))
    return found


async def test_a_storyguides_seat_shows_nothing_its_copy_doesnt_hold(
    table: Table,
) -> None:
    """Bea, a storyguide, runs the Session from their seat. The Wolf, its
    portrait and its story are the host's, unknown to the troupe, so their
    copy of the saga holds none of them: naming one by a guessed id is
    refused as one that isn't there is, whatever else the Show asks, and
    nothing is shown."""
    _leads_as_storyguide(table, "Bea")
    keep = Covenant(id="keep", saga_id=table.saga.id, name="Keep", played=True)
    table.saga.covenants = [keep]
    hunt, _line = story_lines.make(table.saga, keep, "The Hunt", when=(1220, "Spring"))
    hunt.id, hunt.known, hunt.storyguide_id = "hunt", False, HOST
    table.saga.characters.append(
        Character(
            id="wolf",
            name="Wolf",
            type="grog",
            known=False,
            storyguide_id=HOST,
            portrait="wolf.png",
        )
    )
    portraits = paths.data_dir() / paths.PORTRAITS
    portraits.mkdir(parents=True, exist_ok=True)
    (portraits / "wolf.png").write_bytes(PICTURE)
    storage.save_saga(table.saga)
    rhine = (paths.MAPS, "rhine.png")
    portrait = (paths.PORTRAITS, "wolf.png")
    bea = await table.seat("Bea")
    try:
        refused = await _refusals(
            bea,
            [
                call
                for name in ("nobody", "wolf")
                for call in (
                    chronicle.ShowCall("W", references.Ref("characters", name, "")),
                    chronicle.ShowCall(
                        "W",
                        references.Ref("characters", name, ""),
                        secrets=((0, "abcd"),),
                    ),
                    chronicle.ShowCall(
                        "W", references.Ref("characters", name, ""), to=("someone",)
                    ),
                    chronicle.ShowCall(
                        "W", references.Ref("characters", name, ""), story_id="hunt"
                    ),
                )
            ]
            + [
                chronicle.ShowCall("W", picture=portrait),
                chronicle.ShowCall("W", picture=portrait, to=("someone",)),
            ],
        )
        no_story = await _refusals(
            bea,
            [
                chronicle.ShowCall("W", picture=rhine, story_id="nothing"),
                chronicle.ShowCall("W", picture=rhine, story_id="hunt"),
            ],
        )
    finally:
        await bea.close()

    assert refused == {"Choose a record or picture to show."}
    assert no_story == {"That story isn't open."}
    assert storage.load_saga(table.saga.id).handouts == []


async def test_a_record_shown_to_one_isnt_shown_on_by_another_storyguide(
    table: Table,
) -> None:
    """The host Shows its Wolf, unknown to the troupe, to Anna alone. Bea,
    another storyguide, reads that Show's Handout, but the Wolf is still
    the host's to Show: Bea's seat may not Show it to the Table."""
    _wolf(table)
    wolf = table.saga.character("wolf")
    assert wolf is not None
    wolf.storyguide_id = HOST
    shown = references.Ref("characters", "wolf", "")
    _host_show(table, chronicle.ShowCall("The Wolf", shown, to=(table.id_of("Anna"),)))
    _leads_as_storyguide(table, "Bea")
    storage.save_saga(table.saga)
    bea = await table.seat("Bea")
    try:
        refused = await _refusals(bea, [chronicle.ShowCall("The Wolf", shown)])
    finally:
        await bea.close()

    assert refused == {"Choose a record or picture to show."}
    [handout] = storage.load_saga(table.saga.id).handouts
    assert set(handout.grants) == {table.id_of("Anna")}


async def test_a_players_seat_leading_the_session_shows_only_what_it_holds(
    table: Table,
) -> None:
    """Bea, a player, runs the Session from their seat: a storyguide's
    written Handout they don't read is refused as one that isn't there."""
    table.saga.handouts = [Handout("letter", "A letter", text="Hail")]
    table.saga.sessions[0].storyguide_id = table.id_of("Bea")
    storage.save_saga(table.saga)
    bea = await table.seat("Bea")
    try:
        refused = await _refusals(
            bea,
            [
                chronicle.ShowCall("W", handout="nothing"),
                chronicle.ShowCall("W", handout="letter"),
            ],
        )
    finally:
        await bea.close()

    assert refused == {"Choose a record or picture to show."}
    assert storage.load_saga(table.saga.id).handouts[0].grants == {}


def test_a_seats_show_carries_the_handout_it_names() -> None:
    call = showing.call_of({"title": "T", "handout": "letter"})
    assert (call.handout, call.record, call.picture) == ("letter", None, None)
