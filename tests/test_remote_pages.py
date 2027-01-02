"""A seat's pages and forms as its host builds them: what each is sent, what no
seat can ask for, and what its answers become (docs/threat-model-remote-seats.md,
section 5)."""

from __future__ import annotations

import asyncio
import json
import threading
from collections.abc import Iterator
from copy import deepcopy
from dataclasses import dataclass, fields, is_dataclass, replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from conftest import KeepAsIs, saga_snapshot, watching, writer_on
from season_kit import STUDY, planning
from seat_kit import (
    connect,
    edit_ana,
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    join_and_sign_in,
    place_ana,
    recv_answer,
    recv_json,
    saga_path_fixture,  # noqa: F401
    seat_player,
    send_json,
    writer_fixture,  # noqa: F401
)
from sources_kit import MARSH_BORN, answer, bring_in, pack
from test_port_apprenticeship import MARCUS, PILUM
from test_seat_view import (
    ANA,
    BEN,
    MARKED,
    OTHER_PLAYING,
    OTHER_SG,
    SG,
    path_fixture,  # noqa: F401
)

from armarius.commands import (
    Applied,
    ChangeEvent,
    Desk,
    ForgetName,
    RecordsRead,
    SetMedics,
    SingleWriter,
)
from armarius.port import (
    Act,
    Asked,
    Edit,
    FormRequest,
    Question,
    SagaView,
    SectionView,
    SheetView,
    Ticked,
    saga_content_view,
    saga_view,
)
from armarius.port.diary import DiaryAsk, DiaryPage
from armarius.port.identity import SetScoreForm
from armarius.port.month_grid import MonthGridView
from armarius.port.pages import Page, PageAsk, PageKind, read_page
from armarius.port.saga_settings import MedallionStyleForm
from armarius.port.table_asks import SaveRow
from armarius.records import (
    TROUPE,
    AuraChange,
    Character,
    Medic,
    PlayState,
    SagaDate,
    SagaSource,
    SourceEntry,
)
from armarius.remote import identity as ident
from armarius.remote import seat_pages
from armarius.remote.host import RemoteHost
from armarius.remote.limits import Limits, RateLimiter
from armarius.remote.page_asks import (
    Answering,
    AskForm,
    Asking,
    Chosen,
    LostRoll,
    Made,
    Nothing,
    OpenedForm,
    OpenForm,
    SubmitForm,
    TickEntry,
    TurnedDown,
    no_form,
    read_answer,
    read_asking,
    write_answer,
    write_asking,
)
from armarius.remote.seat_pages import (
    MOST_FORMS,
    MOST_HANDLES,
    Look,
    SeatPages,
    ToSend,
)
from armarius.remote.secure import SecureChannel
from armarius.remote.view_codec import CodecError, HeldForm, decode
from armarius.seats import DESKTOP, Role, SeenEntry, Viewer
from armarius.settings import SavedSagaSettings
from armarius.store import DamagedSaga, SagaReader, SagaStore, Stored, StoreError

SEATS = (ANA, BEN, SG, OTHER_SG, OTHER_PLAYING)
A_ROW: dict[str, object] = {
    "": "SaveRow",
    "character_id": "ch-ana",
    "stage_id": "stage_apprenticeship",
    "key": "creo",
}


@dataclass
class Seat:
    """A signed-in seat asking its host over the wire."""

    channel: SecureChannel
    role: Role = "player"
    asked: int = 0

    async def __call__(self, asking: Asking, role: Role | None = None) -> Answering:
        reply = await self.raw(write_asking(asking), role)
        assert reply["type"] == "page_answer", reply
        return read_answer(reply["answer"], reply["listings"])

    async def raw(self, ask: object, role: Role | None = None) -> dict[str, Any]:
        self.asked += 1
        said = {
            "type": "page",
            "request_id": f"q-{self.asked}",
            "as_role": role or self.role,
            "ask": ask,
        }
        await send_json(self.channel, said)
        return await recv_answer(self.channel)

    async def sheet(self, character_id: str) -> SheetView:
        page = await self(PageAsk(kind="sheet", character_id=character_id))
        assert isinstance(page, Page) and isinstance(page.view, SheetView)
        return page.view

    async def open(self, act: Act) -> OpenedForm:
        opened = await self(OpenForm(handle=handle(act)))
        assert isinstance(opened, OpenedForm), opened
        return opened


def handle(act: Act) -> str:
    assert isinstance(act.form, HeldForm)
    return act.form.handle


def acts_in(value: object) -> Iterator[Act]:
    if isinstance(value, Act):
        yield value
    if is_dataclass(value):
        for each in fields(value):
            yield from acts_in(getattr(value, each.name))
    elif isinstance(value, tuple):
        for each in cast("tuple[object, ...]", value):
            yield from acts_in(each)
    elif isinstance(value, dict):
        yield from acts_in(tuple(cast("dict[str, object]", value).values()))


def act_named(view: object, label: str) -> Act:
    return next(a for a in acts_in(view) if label in (a.label, a.in_full))


def everything_sent(saga: SagaReader, writer: SingleWriter, viewer: Viewer) -> str:
    """Every page a seat can ask for, by any id the saga has, and every form of
    every act on them, as the seat reads them."""
    pages = SeatPages(viewer)
    look = Look(saga, viewer, writer.catalog_for(saga))

    def ask(asking: Asking) -> Answering:
        answer = pages.answer(look, asking)
        assert not isinstance(answer, ToSend)
        said, listings = write_answer(answer, pages.keep)
        return read_answer(json.loads(json.dumps(said)), listings)

    who = [each.record.id for each in saga.find(Character)]
    asks: list[Asking] = [PageAsk(kind="saga"), PageAsk(kind="content")]
    asks += [PageAsk(kind="seasons")]
    asks += [DiaryAsk(character_id=each) for each in who]
    asks += [PageAsk(kind="sheet", character_id=each) for each in who]
    asks += [PageAsk(kind="worksheet", character_id=each) for each in who]
    sent = [ask(each) for each in asks]
    acts = [act for page in sent for act in acts_in(page)]
    sent += [ask(OpenForm(handle=handle(act))) for act in acts]
    sent += [
        ask(SetScoreForm(character_id=each, version=1, name="stamina", score=2))
        for each in who
    ]
    return repr(sent)


@pytest.mark.usefixtures("path")
def test_no_page_or_form_shows_a_seat_what_it_may_not_read(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A handle's random hex can hold one of the marked numbers by chance.
    fixed = SimpleNamespace(token_hex=lambda _: "abcdef")
    monkeypatch.setattr(seat_pages, "secrets", fixed)
    with SagaStore.open(path) as store, store.write() as tx:
        for stored in store.find(Character):
            who = stored.record.id
            spent = replace(watching(who), activity=STUDY, applied=True, year=1219)
            tx.put(replace(spent, id=f"played-{who}"))
    with writer_on(path) as writer, SagaReader.open(path) as saga:
        sent = {seat: everything_sent(saga, writer, seat) for seat in SEATS}
    leaked = {
        (word, seat.id, seat.role)
        for word, readers in MARKED.items()
        for seat in SEATS
        # Every seat's Type question lists this one.
        if word != "Mythic Companion"
        if word in sent[seat] and seat not in readers
    }
    assert leaked == set()
    # The pages do show the marked words to someone.
    assert "UNKNOWN-CHARACTER" in sent[SG] and "ANA-TRAIT" in sent[BEN]


def test_a_seat_is_told_what_a_source_holds_and_not_what_its_pack_delivered(
    path: Path,
) -> None:
    def named(name: str) -> str:
        return json.dumps(
            {
                "id": "practice:fair",
                "kind": "event",
                "recurs": "yearly",
                "name": name,
                "month": 6,
                "day": 24,
                "day_kind": "neither",
                "book": "Practice Pack",
                "page": 1,
                "verified": False,
            }
        )

    fair = SourceEntry(
        id="practice:fair", entry=named("KEPT-FAIR"), delivered=named("DELIVERED-FAIR")
    )
    with SagaStore.open(path) as store, store.write() as tx:
        tx.keep_source(
            SagaSource(
                id="",
                prefix="practice",
                title="Practice Pack",
                abbreviation="PP",
                in_play=True,
                entries=(fair,),
                deleted_ids=("practice:deleted_fair",),
            )
        )
    with writer_on(path) as writer, SagaReader.open(path) as saga:
        for seat in (ANA, SG):
            sent = everything_sent(saga, writer, seat)
            assert "Event: KEPT-FAIR" in sent
            assert "DELIVERED-FAIR" not in sent and "deleted_fair" not in sent


def test_a_seats_pages_leave_out_what_only_the_host_changes(path: Path) -> None:
    with writer_on(path) as writer, SagaReader.open(path) as saga:
        catalog = writer.catalog_for(saga)
        desk = saga_view(saga, DESKTOP, catalog).settings
        seat = saga_view(saga, SG, catalog).settings
        pages = SeatPages(SG)
        content = pages.answer(Look(saga, SG, catalog), PageAsk(kind="content"))
        assert list(acts_in(saga_content_view(saga, DESKTOP, catalog)))
    assert desk is not None and seat is not None
    assert desk.edit_saga is not None and seat.edit_saga is None
    assert desk.medallion.act is not None and seat.medallion.act is None
    # Moving the date is a storyguide's wherever they sit.
    assert isinstance(content, Page)
    assert [*acts_in(content)] == [*acts_in(content.view.panel)] != []


@pytest.mark.parametrize(
    "ask",
    [
        {"": "PageAsk", "kind": "sheet", "character_id": "../saga"},
        {"": "PageAsk", "kind": "diary"},
        {"": "DiaryAsk", "character_id": "ch-ana", "search": "x" * 101},
        {"": "DiaryAsk", "character_id": "ch-ana", "older": -1},
        {"": "DiaryAsk", "character_id": "ch-ana", "older": 10**9},
        {"": "DiaryAsk", "character_id": "ch-ana", "activity": "Gaming"},
        {"": "DiaryAsk", "character_id": "../saga"},
        {"": "DiaryAsk"},
        {"": "SetPortrait", "picture": "x"},
        {"": "SubmitForm", "form_id": "f-1", "given": {"trait": 1.5}},
        {"": "SubmitForm", "form_id": "f-1", "given": {"trait": "\ud800"}},
        {"": "AskForm", "form_id": "f-1", "given": {}, "held": [], "actor": "desk"},
        {"": "OpenForm", "handle": {"": "EditSagaForm"}},
        {"": "PageAsk", "chosen_years": {"../stage": 1}},
        {**A_ROW, "added": [["../bad", ""]]},
        {**A_ROW, "xp": {"over": 0, "now": 10**9}},
        [],
    ],
)
def test_what_is_no_question_of_a_seats_is_refused_unread(ask: object) -> None:
    with pytest.raises(ValueError):
        read_asking(ask)


async def test_a_form_is_opened_answered_and_made_over_wire(
    host: RemoteHost, identity: ident.HostIdentity, saga_path: Path
) -> None:
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    seat = Seat(channel)
    sheet = await seat.sheet("ch-ana")
    opened = await seat.open(act_named(sheet, "Edit Notes"))
    key = opened.asked.questions[0].key
    given = {key: "Born by the Rhine."}
    asked = await seat(AskForm(form_id=opened.form_id, given=given))
    assert isinstance(asked, Asked) and asked.questions[0].now == given[key]

    with SagaReader.open(saga_path) as saga:
        before = saga.get(Character, "ch-ana"), saga.change_counter
    wrong = await seat(SubmitForm(form_id=opened.form_id, given={"other": "x"}))
    assert isinstance(wrong, TurnedDown) and wrong.again
    with SagaReader.open(saga_path) as saga:
        assert (saga.get(Character, "ch-ana"), saga.change_counter) == before
    made = await seat(SubmitForm(form_id=opened.form_id, given=given))
    assert isinstance(made, Made)
    with SagaReader.open(saga_path) as saga:
        assert saga.get(Character, "ch-ana").record.private_notes == given[key]

    # It closed as it was made, and a handle or form nobody gave out opens none.
    for gone in (
        SubmitForm(form_id=opened.form_id, given=given),
        AskForm(form_id="f-999", given={}),
        OpenForm(handle="h-999999"),
    ):
        assert isinstance(answer := await seat(gone), TurnedDown), gone
        assert answer.reason == "stale" and not answer.again
    # What fits its field and names nothing the form has is refused alone.
    fresh = await seat.open(act_named(await seat(PageAsk()), "New Character"))
    odd = await seat(AskForm(form_id=fresh.form_id, given={"type": "bogus"}))
    assert isinstance(odd, TurnedDown) and odd.reason == "invalid"
    refused = await seat.raw({"": "PageAsk", "kind": "diary"})
    assert refused["code"] == "malformed"
    pipe.close_peer()


async def test_a_storyguides_seat_sets_the_auras_by_day_and_a_players_has_none(
    host: RemoteHost, identity: ident.HostIdentity, saga_path: Path
) -> None:
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana", "storyguide")
    seat = Seat(channel, "storyguide")
    edit = "Edit Auras by Day"
    opened = await seat.open(act_named(await seat(PageAsk(kind="saga")), edit))
    unset = {each.key: each.now for each in opened.asked.questions}
    assert len(unset) == 20 and set(unset.values()) == {0}
    past = {**unset, "divine_sunday": 10}
    before = saga_snapshot(saga_path)
    refused = await seat(SubmitForm(form_id=opened.form_id, given=past))
    assert isinstance(refused, TurnedDown) and refused.again
    assert "Divine, Sunday: from -9 to +9." in refused.words
    assert saga_snapshot(saga_path) == before
    given = {**unset, "divine_sunday": 1, "infernal_night": -9}
    made = await seat(SubmitForm(form_id=opened.form_id, given=given))
    assert isinstance(made, Made)
    with SagaReader.open(saga_path) as saga:
        assert saga.info().aura_changes == (
            AuraChange(realm="divine", day_kind="sunday", amount=1),
            AuraChange(realm="infernal", day_kind="night", amount=-9),
        )

    # What it had open closes once it is a player's, whose page has no such card.
    held = await seat.open(act_named(await seat(PageAsk(kind="saga")), edit))
    host.set_role("ana", "player")
    before = saga_snapshot(saga_path)
    late = await seat(SubmitForm(form_id=held.form_id, given=unset), "player")
    assert isinstance(late, TurnedDown) and not late.again
    assert saga_snapshot(saga_path) == before
    page = await seat(PageAsk(kind="saga"), "player")
    assert "Auras by Day" not in repr(page)
    pipe.close_peer()


async def test_a_storyguides_seat_moves_the_date_and_takes_the_move_back(
    host: RemoteHost, identity: ident.HostIdentity, saga_path: Path
) -> None:
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana", "storyguide")
    seat = Seat(channel, "storyguide")

    async def month(at: int | None = None) -> MonthGridView:
        page = await seat(PageAsk(month=at))
        assert isinstance(page, Page) and isinstance(page.view, SagaView)
        return page.view.calendarium

    def date() -> SagaDate:
        with SagaReader.open(saga_path) as saga:
            return saga.info().date

    now = await month()
    assert now.after is not None
    turned = await month(now.after)
    assert turned.month == now.after and turned.title != now.title
    was = date()
    asked = await seat.open(next(each.act for each in now.until if each.mark is None))
    assert asked.caution == "advance"
    moved = await seat(SubmitForm(form_id=asked.form_id, given={}))
    assert isinstance(moved, Made) and moved.told is not None
    assert moved.told.shown is not None and date() != was
    undone = await seat.open(act_named(await seat(PageAsk()), "Undo Advance"))
    assert undone.caution is None
    assert isinstance(await seat(SubmitForm(form_id=undone.form_id, given={})), Made)
    assert date() == was

    host.set_role("ana", "player")
    shown = await seat(PageAsk(), "player")
    assert not {"Undo Advance", "Advance Season", "Add Entry", "Set Date"} & {
        each.label for each in acts_in(shown)
    }
    for odd in (True, "3", 10**9):
        refused = await seat.raw({"": "PageAsk", "month": odd}, "player")
        assert refused["code"] == "malformed"
    pipe.close_peer()


async def test_a_seats_advance_season_lists_who_is_still_without_a_plan_afresh(
    host: RemoteHost,
    identity: ident.HostIdentity,
    saga_path: Path,
    writer: SingleWriter,
) -> None:
    """Each is settled by an act of the host's own, over the open form."""
    dropped = planning(saga_path, Desk(), activity=None, who="ch-ana")
    assert isinstance(answer(writer, dropped), Applied)
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana", "storyguide")
    seat = Seat(channel, "storyguide")
    page = await seat(PageAsk())
    advance = await seat.open(act_named(page, "Advance Season"))
    waits = advance.asked.to_settle
    assert waits is not None
    (first,) = waits.entries
    early = await seat(SubmitForm(form_id=advance.form_id, given={}))
    assert isinstance(early, TurnedDown)
    assert (await seat.open(first.acts[0])).title == "Plan Season: Tytalus"
    watch = watching("ch-ana").activity
    for activity in (watch, None, watch):
        changed = planning(saga_path, Desk(), activity=activity, who="ch-ana")
        assert isinstance(answer(writer, changed), Applied)
        again = await seat(AskForm(form_id=advance.form_id, given={}))
        assert isinstance(again, Asked)
        assert (again.to_settle is None) == (activity is watch)
    made = await seat(SubmitForm(form_id=advance.form_id, given={}))
    assert isinstance(made, Made)
    pipe.close_peer()


async def test_a_seats_days_away_form_is_held_to_the_limit_on_new_records(
    host: RemoteHost,
    identity: ident.HostIdentity,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(host, "_create_limiter", RateLimiter(1, 60))
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana", "storyguide")
    seat = Seat(channel, "storyguide")
    form = await seat.open(act_named(await seat(PageAsk()), "Days Away"))
    given: dict[str, Any] = {"days": 40, "who": (Ticked(value="ch-ana"),)}
    assert isinstance(await seat(SubmitForm(form_id=form.form_id, given=given)), Made)
    form = await seat.open(act_named(await seat(PageAsk()), "Days Away"))
    again = await seat(SubmitForm(form_id=form.form_id, given=given | {"days": 7}))
    assert isinstance(again, TurnedDown)
    assert again.words == "Too many new records."
    pipe.close_peer()


async def test_a_role_changed_since_closes_what_was_open(
    host: RemoteHost, identity: ident.HostIdentity
) -> None:
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana", "storyguide")
    seat = Seat(channel, "storyguide")
    act = act_named(await seat.sheet("ch-ana"), "Edit Notes")
    opened = await seat.open(act)
    host.set_role("ana", "player")
    late = await seat(AskForm(form_id=opened.form_id, given={}))
    assert isinstance(late, TurnedDown) and late.reason == "stale"
    seat.role = "player"
    for old in (
        AskForm(form_id=opened.form_id, given={}),
        OpenForm(handle=handle(act)),
    ):
        assert isinstance(await seat(old), TurnedDown)
    # Back in the role, nothing goes by a name it had before, and a page read
    # twice names its forms alike.
    host.set_role("ana", "storyguide")
    seat.role = "storyguide"
    await seat(OpenForm(handle=handle(act)))
    again, more = await seat.sheet("ch-ana"), await seat.sheet("ch-ana")
    assert again == more
    assert handle(act) not in {handle(each) for each in acts_in(again)}
    pipe.close_peer()


async def test_starting_spells_are_taken_through_their_form(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
) -> None:
    assert isinstance(answer(writer, KeepAsIs(record=MARCUS)), Applied)
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    seat = Seat(channel)
    page = await seat(PageAsk(kind="worksheet", character_id=MARCUS.id))
    opened = await seat.open(act_named(page, "Add Spells…"))
    listed = opened.asked.questions[0]
    ticking = TickEntry(form_id=opened.form_id, given={}, key=listed.key, value=PILUM)
    # What the question doesn't list can't be ticked.
    unlisted = await seat(replace(ticking, value="vf_tough"))
    assert isinstance(unlisted, TurnedDown)
    first = await seat(ticking)
    assert isinstance(first, OpenedForm)
    chosen = await seat(SubmitForm(form_id=first.form_id, given={}))
    assert isinstance(chosen, Chosen) and isinstance(chosen.value, Ticked)
    given = {listed.key: (chosen.value,)}

    # A listing the seat says it has is not sent it twice.
    asking = AskForm(form_id=opened.form_id, given=given)
    listing = (await seat.raw(write_asking(asking)))["listings"]
    assert listing
    again = await seat.raw(write_asking(replace(asking, held=tuple(listing))))
    assert again["listings"] == {}
    assert isinstance(read_answer(again["answer"], listing), Asked)

    made = await seat(SubmitForm(form_id=opened.form_id, given=given))
    assert isinstance(made, Made)
    with SagaReader.open(saga_path) as saga:
        spells = saga.get(Character, MARCUS.id).record.spells
    assert spells[-1].id == PILUM and len(spells) == len(MARCUS.spells) + 1
    pipe.close_peer()


async def test_a_table_row_is_saved_by_its_player_alone(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
) -> None:
    assert isinstance(answer(writer, KeepAsIs(record=MARCUS)), Applied)
    row = SaveRow(
        character_id=MARCUS.id,
        stage_id="stage_apprenticeship",
        key="creo",
        xp=Edit(over=45, now=46),
    )
    for player, kept, said in (("ben", 45, TurnedDown), ("ana", 46, Made)):
        channel, pipe, _ = await join_and_sign_in(host, identity.pin, player)
        assert isinstance(await Seat(channel)(row), said)
        with SagaReader.open(saga_path) as saga:
            arts = saga.get(Character, MARCUS.id).record.arts
        assert next(art.xp for art in arts if art.art == "creo") == kept
        pipe.close_peer()


@pytest.mark.parametrize(
    "ask",
    [
        AskForm(form_id="f-1", given={}),
        DiaryAsk(character_id="ch-ana"),
        SubmitForm(form_id="f-1", given={}),
    ],
)
async def test_reads_are_limited_apart_from_changes(
    writer: SingleWriter, saga_path: Path, identity: ident.HostIdentity, ask: Asking
) -> None:
    host = RemoteHost(
        writer=writer,
        saga_path=saga_path,
        identity=identity,
        limits=Limits(messages_per_window=8, reads_per_window=12),
    )
    try:
        channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
        seat = Seat(channel)
        answered = 0
        while (await seat.raw(write_asking(ask))).get("code") != "rate_limited":
            answered += 1
        assert answered < 8 if isinstance(ask, SubmitForm) else answered == 12
        pipe.close_peer()
    finally:
        host.stop()


async def test_a_page_is_pushed_for_when_only_the_entries_change(
    host: RemoteHost, writer: SingleWriter, identity: ident.HostIdentity, tmp_path: Path
) -> None:
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    bring_in(writer, pack(tmp_path, MARSH_BORN))
    assert (await recv_json(channel))["type"] == "view_update"
    pipe.close_peer()


async def test_a_page_is_pushed_for_when_only_a_name_it_shows_is_forgotten(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
) -> None:
    hidden = Character(id="ch-isolde", name="Isolde", play_state="In Play")
    assert isinstance(writer.submit(KeepAsIs(record=hidden)).result(5), Applied)
    tended = SetMedics(
        actor=Desk(),
        read=RecordsRead({"ch-ana": 1}),
        character_id="ch-ana",
        chirurgeon=Medic(character_id=hidden.id),
        agreed=frozenset({(hidden.id, TROUPE)}),
    )
    assert isinstance(writer.submit(tended).result(5), Applied)
    ana, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    ben, other_pipe, _ = await join_and_sign_in(host, identity.pin, "ben")
    with SagaReader.open(saga_path) as saga:
        known = saga.versions([hidden.id])[hidden.id]
    forgotten = ForgetName(
        actor=Desk(),
        read=RecordsRead({hidden.id: known}),
        character_id=hidden.id,
        player_id="ana",
    )
    assert isinstance(writer.submit(forgotten).result(5), Applied)
    pushed = await recv_json(ana)
    assert pushed["type"] == "view_update" and "solde" not in json.dumps(pushed)
    # Nobody else is told that anything changed.
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(recv_json(ben), timeout=0.15)
    pipe.close_peer()
    other_pipe.close_peer()


async def test_a_roll_whose_answer_was_lost_is_offered_back_once(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rolled = threading.Event()
    writer.on_roll(lambda _: rolled.set())
    channel, pipe, ana, _ = await seat_player(host, identity.pin, "ana")
    seat = Seat(channel)
    opened = await seat.open(
        act_named(await seat.sheet("ch-ana"), "Roll a Personality Trait")
    )
    given = {question.key: question.now for question in opened.asked.questions}
    lost = SubmitForm(form_id=opened.form_id, given=given)
    said = {"type": "page", "request_id": "lost-1", "as_role": "player"}
    await send_json(channel, {**said, "ask": write_asking(lost)})
    assert await asyncio.to_thread(rolled.wait, 5)
    pipe.close_peer()

    sg, sg_pipe, _ = await join_and_sign_in(host, identity.pin, "sg", "storyguide")
    channel, pipe = await connect(host, identity.pin)
    assert (await ana.sign_in(channel))["type"] == "welcome"
    seat = Seat(channel)
    mine = LostRoll(character_id="ch-ana", roll_request_id="lost-1")
    for asker, ask in (
        (Seat(sg, "storyguide"), mine),
        (seat, replace(mine, roll_request_id="lost-2")),
    ):
        assert isinstance(await asker(ask), Nothing)

    # Reading it back makes nothing, so the seat is told to ask again.
    def unreadable(**_: object) -> object:
        raise StoreError("The disk is gone.")

    monkeypatch.setattr(seat_pages, "RecoveredRoll", unreadable)
    failed = await seat.raw(write_asking(mine))
    assert (failed["type"], failed["code"]) == ("error", "unavailable")
    monkeypatch.undo()

    back = await seat(mine)
    assert isinstance(back, OpenedForm) and back.title == "Your Roll Came Back"
    assert (back.confirm, back.cancel) == ("Spend Confidence", "Keep the Roll")
    (fell,) = back.asked.passages
    assert fell.figure and "Each spent adds 3." in fell.lines[0]
    assert fell.title == (
        "Personality Trait: Brave: stress die 5 + 3 = 8 vs 6: succeeds by 2"
    )
    spent = await seat(SubmitForm(form_id=back.form_id, given={}))
    assert isinstance(spent, Made) and spent.told is not None
    assert spent.told.words == (
        "Personality Trait: Brave + Confidence: "
        "stress die 5 + 3 + 3 = 11 vs 6: succeeds by 5"
    )
    # As much as their Score allows is spent, so it is only told.
    again = await seat(mine)
    assert isinstance(again, Made) and again.told is not None
    assert again.told.words.endswith(spent.told.words)
    for each in (pipe, sg_pipe):
        each.close_peer()


@pytest.mark.parametrize("now", [2**31, -(2**31), 10**400])
def test_an_answer_with_a_number_no_field_holds_is_refused(now: int) -> None:
    asked = Asked(questions=(Question(key="xp", label="XP", kind="number", now=now),))
    said, listings = write_answer(asked, no_form)
    with pytest.raises(CodecError):
        read_answer(said, listings)
    for odd in (float("nan"), float("inf")):
        with pytest.raises(CodecError):
            decode(odd, float)


@pytest.mark.parametrize(
    ("lines", "count", "older"), [(101, 101, 0), (0, -1, 0), (0, 0, -1), (1, 1, 1)]
)
def test_a_diary_page_no_host_makes_is_refused(
    lines: int, count: int, older: int
) -> None:
    line = SeenEntry(SagaDate(year=1220, month=3, day=1), None, "Read.")
    said, listings = write_answer(
        DiaryPage(entries=(line,), count=1, total=1, every=1), no_form
    )
    assert isinstance(read_answer(deepcopy(said), listings), DiaryPage)
    page = cast("dict[str, Any]", said)
    page |= {"entries": page["entries"] * lines, "count": count, "older": older}
    page |= {"total": 999, "every": 999}
    with pytest.raises(CodecError):
        read_answer(page, listings)


async def test_a_form_closes_once_its_seat_may_no_longer_have_it(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
) -> None:
    assert isinstance(answer(writer, KeepAsIs(record=MARCUS)), Applied)
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    seat = Seat(channel)
    notes = await seat.open(act_named(await seat.sheet("ch-ana"), "Edit Notes"))
    page = await seat(PageAsk(kind="worksheet", character_id=MARCUS.id))
    spells = await seat.open(act_named(page, "Add Spells…"))
    key = spells.asked.questions[0].key
    ticking = TickEntry(form_id=spells.form_id, given={}, key=key, value=PILUM)
    first = await seat(ticking)
    assert isinstance(first, OpenedForm)

    edit_ana(writer, saga_path, owner="ben")
    bens = KeepAsIs(record=replace(MARCUS, owner="ben"))
    assert isinstance(answer(writer, bens), Applied)
    asks: tuple[Asking, ...] = (
        AskForm(form_id=notes.form_id, given={}),
        AskForm(form_id=first.form_id, given={}),
        ticking,
        SubmitForm(form_id=notes.form_id, given={}),
    )
    for asking in asks:
        gone = await seat(asking)
        assert isinstance(gone, TurnedDown), asking
        assert gone.reason == "stale" and not gone.again
    pipe.close_peer()


@pytest.mark.parametrize("then", ["unreadable", "another role"])
async def test_a_change_made_is_told_as_made_whatever_comes_of_reading_it(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    then: str,
) -> None:
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    seat = Seat(channel)
    opened = await seat.open(act_named(await seat(PageAsk()), "New Character"))
    given = {each.key: each.now for each in opened.asked.questions}
    submitted = SubmitForm(form_id=opened.form_id, given={**given, "name": "Hilda"})

    def unreadable(_: object) -> object:
        raise StoreError("The disk is gone.")

    def changed(_: ChangeEvent) -> None:
        # On the writer's thread, before the seat is given its answer.
        if then == "unreadable":
            monkeypatch.setattr(writer, "catalog_for", unreadable)
        else:
            host.set_role("ana", "storyguide")

    writer.on_change(changed)
    # What was made isn't named to a seat in another role.
    assert await seat(submitted) == Made()
    writer.off_change(changed)
    monkeypatch.undo()
    late = await seat(submitted)
    assert isinstance(late, TurnedDown) and not late.again
    with SagaReader.open(saga_path) as saga:
        named = [each.record.name for each in saga.find(Character)]
    assert named.count("Hilda") == 1
    pipe.close_peer()


def test_a_form_that_meets_damage_names_no_record(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def damaged(*_: object) -> object:
        raise DamagedSaga("covenant 'hidden' in the saga is damaged, name: wrong")

    with writer_on(path) as writer, SagaReader.open(path) as saga:
        pages, look = SeatPages(SG), Look(saga, SG, writer.catalog_for(saga))
        opened = pages.answer(look, OpenForm(handle=pages.keep(MedallionStyleForm())))
        assert isinstance(opened, OpenedForm)
        monkeypatch.setattr(FormRequest, "command", damaged)
        told = pages.answer(look, SubmitForm(form_id=opened.form_id, given={}))
    assert told == TurnedDown(
        reason="invalid",
        words="Nothing was changed or lost. Something in the saga is damaged, and "
        "only the host can see what.",
        again=True,
    )


def test_what_a_seat_leaves_open_is_bounded_and_no_form_sends_a_barred_command(
    path: Path,
) -> None:
    with writer_on(path) as writer, SagaReader.open(path) as saga:
        pages, look = SeatPages(SG), Look(saga, SG, writer.catalog_for(saga))
        # No seat's page has this one's button.
        style = MedallionStyleForm()
        opened: list[OpenedForm] = []
        for _ in range(MOST_FORMS + 1):
            asked = pages.answer(look, OpenForm(handle=pages.keep(style)))
            assert isinstance(asked, OpenedForm)
            opened.append(asked)
        given = {"medallions": opened[0].asked.questions[0].now}
        first, *_, last = (
            pages.answer(look, SubmitForm(form_id=each.form_id, given=given))
            for each in opened
        )
        assert isinstance(first, TurnedDown) and first.reason == "stale"
        assert isinstance(last, TurnedDown) and last.reason == "not permitted"
        oldest = pages.keep(style)
        for at in range(MOST_HANDLES):
            pages.keep(
                SetScoreForm(character_id="x", version=at, name="stamina", score=1)
            )
        gone = pages.answer(look, OpenForm(handle=oldest))
    assert isinstance(gone, TurnedDown) and gone.reason == "stale"


@pytest.mark.parametrize(
    ("role", "state"), [("player", "In Creation"), ("storyguide", "In Play")]
)
async def test_a_score_is_set_over_the_version_it_was_typed_over_alone(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
    role: Role,
    state: PlayState,
) -> None:
    def saved() -> Stored[Character]:
        with SagaReader.open(saga_path) as saga:
            return saga.get(Character, "ch-ana")

    async def typed(version: int, score: int = 1) -> Answering:
        return await seat(
            SetScoreForm(
                character_id="ch-ana", version=version, name="stamina", score=score
            )
        )

    async def set_it(form: Answering) -> Answering:
        # One that no sheet could hold may be turned down before it is asked.
        if not isinstance(form, OpenedForm):
            return form
        return await seat(SubmitForm(form_id=form.form_id, given={}))

    place_ana(writer, saga_path, play_state=state)
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana", role)
    seat = Seat(channel, role)
    first = saved().version
    open_since = await typed(first)
    edit_ana(writer, saga_path, concept="Changed meanwhile.")
    before = saved()
    for form, reason in (
        (open_since, "stale"),
        (await typed(first), "stale"),
        (await typed(before.version, 99), "invalid"),
    ):
        refused = await set_it(form)
        assert isinstance(refused, TurnedDown) and not refused.again
        assert refused.reason == reason
        # A refusal closes it, as it names the version its page showed.
        assert isinstance(await set_it(form), TurnedDown)
    assert saved() == before
    assert isinstance(await set_it(await typed(before.version)), Made)
    assert saved().record.stamina == 1
    pipe.close_peer()


async def test_several_confidence_points_are_spent_on_the_latest_roll_alone(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
) -> None:
    place_ana(writer, saga_path, confidence_raises=2, confidence_gained=20)
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    seat = Seat(channel)
    act = act_named(await seat.sheet("ch-ana"), "Roll a Personality Trait")
    asks: list[LostRoll] = []
    for _ in range(2):
        opened = await seat.open(act)
        given = {each.key: each.now for each in opened.asked.questions}
        rolled = await seat(SubmitForm(form_id=opened.form_id, given=given))
        assert isinstance(rolled, Made)
        name = f"q-{seat.asked}"
        asks.append(LostRoll(character_id="ch-ana", roll_request_id=name))
    older, newer = asks
    assert isinstance(await seat(older), Nothing)
    back = await seat(newer)
    assert isinstance(back, OpenedForm)
    many = await seat(SubmitForm(form_id=back.form_id, given={}))
    assert isinstance(many, OpenedForm) and many.asked.questions[0].now == 1
    for points, said in ((4, TurnedDown), (2, Made), (1, TurnedDown)):
        spent = SubmitForm(form_id=many.form_id, given={"points": points})
        assert isinstance(await seat(spent), said), points
    with SagaReader.open(saga_path) as saga:
        assert saga.get(Character, "ch-ana").record.confidence_spent == 2
    pipe.close_peer()


@pytest.mark.parametrize("kind", ["saga", "content"])
def test_a_page_only_the_sagas_own_computer_draws_is_refused(
    path: Path, kind: PageKind
) -> None:
    ask = PageAsk(kind=kind)
    kept = SavedSagaSettings(saved_on="2026-12-29")

    def sent(viewer: Viewer) -> tuple[object, dict[str, object]]:
        catalog, own = writer.catalog_for(saga), viewer == DESKTOP
        page = read_page(
            saga, viewer, catalog, ask, saved_settings=(lambda: kept) if own else None
        )
        return write_answer(page, SeatPages(viewer).keep)

    with writer_on(path) as writer, SagaReader.open(path) as saga:
        assert isinstance(read_answer(*sent(SG)), Page)
        with pytest.raises(CodecError):
            read_answer(*sent(DESKTOP))


@pytest.mark.parametrize(
    "listings", [None, 123, [], {"\ud800": None}, {"a" * 32: {"entries": []}}]
)
def test_a_long_list_no_answer_names_is_refused(listings: object) -> None:
    said, sent = write_answer(Nothing(), no_form)
    assert read_answer(said, sent) == Nothing()
    with pytest.raises(CodecError):
        read_answer(said, listings)


@pytest.mark.parametrize("name", ["\ud800", "a" * 16_384, ""])
def test_a_long_list_named_as_no_host_would_is_refused(name: str) -> None:
    listed = SectionView(key="k", title="K", columns=("Name",), entries=())
    question = Question(key="q", label="Q", kind="several", now=(), listing=listed)
    said, sent = write_answer(Asked(questions=(question,)), no_form)
    said = cast("dict[str, Any]", said)
    (section,) = sent.values()
    assert read_answer(deepcopy(said), sent) == Asked(questions=(question,))
    # Kept, it would be sent back with everything asked from then on.
    said["questions"][0]["listing"] = name
    with pytest.raises(CodecError):
        read_answer(said, {name: section})


def test_an_entry_that_says_nothing_is_refused() -> None:
    def listed(cells: list[str]) -> object:
        entry = {"key": "e-1", "cells": cells}
        return {"key": "k", "title": "K", "columns": ["Name"], "entries": [entry]}

    assert decode(listed(["Awareness"]), SectionView)
    with pytest.raises(CodecError):
        decode(listed([]), SectionView)
