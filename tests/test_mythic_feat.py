"""Epitome Mythic Feats: Chronicle entry, Confidence left, host refusals
and Remote seat requests (HoH:MC p. 31)."""

from __future__ import annotations

from typing import Literal

import pytest

from ars_magica_manager import chronicle, players, storage
from ars_magica_manager.commands import Form, Refuse
from ars_magica_manager.forms import heartbeast as heartbeast_forms
from ars_magica_manager.models import (
    IN_HEARTBEAST,
    INNER_HEARTBEAST,
    Ability,
    Casting,
    Character,
    Characteristics,
    HeartbeastAnimal,
    InnerHeartbeast,
    Saga,
    Session,
    VirtueFlawInstance,
)
from ars_magica_manager.models.character import EpitomeCharacteristic, HeartbeastShape
from ars_magica_manager.remote import identity as ident
from ars_magica_manager.remote.client import (
    RemoteClient,
    RollRefused,
    new_device_secret,
)
from ars_magica_manager.remote.host import PATH
from ars_magica_manager.remote.invites import InviteBook, book_path
from ars_magica_manager.remote.passcodes import RemotePasscodes, passcodes_path
from ars_magica_manager.remote.plan import identity_name
from ars_magica_manager.remote.serve import build
from ars_magica_manager.remote.vault import DeviceVault
from ars_magica_manager.rules import bjornaer as bj
from ars_magica_manager.rules.xp import ability_xp

PASSCODE = "a-long-valid-passcode-1234"


def _epitome_magus(
    *,
    id_: str = "titus",
    name: str = "Titus",
    shape: HeartbeastShape | Literal[""] = INNER_HEARTBEAST,
    epitome_char: EpitomeCharacteristic | Literal[""] = "perception",
    confidence_points: int = 3,
    has_epitome: bool = True,
) -> Character:
    vfs = [VirtueFlawInstance(bj.HEARTBEAST)]
    if has_epitome:
        vfs.append(VirtueFlawInstance(bj.EPITOME))
    magus = Character(
        id=id_,
        name=name,
        type="magus",
        characteristics=Characteristics(perception=-1, stamina=2),
        abilities=[Ability(bj.ABILITY, xp=ability_xp(4), specialty="Eagle")],
        virtues_flaws=vfs,
        heartbeast=HeartbeastAnimal(
            species="Eagle",
            characteristics=Characteristics(perception=2, stamina=1),
            size=-2,
            soak=2,
        ),
        inner_heartbeast=(
            InnerHeartbeast(epitome_characteristic=epitome_char, epitome_checked=True)
            if epitome_char
            else None
        ),
        shape=shape,
    )
    magus.background.confidence_score = 1
    magus.background.confidence_points = confidence_points
    return magus


def _table_saga(
    *characters: Character,
) -> tuple[Saga, Session, chronicle.Chronicle, str, str]:
    saga = Saga(id="mf-saga", name="Mythic Feat Saga", characters=list(characters))
    sg = players.add(
        saga, {"name": "Storyguide", "role": players.STORYGUIDE, "passcode": PASSCODE}
    )
    alice = players.add(
        saga, {"name": "Alice", "role": players.PLAYER, "passcode": PASSCODE}
    )
    castings = (
        [Casting(player_id=alice.id, character_id=characters[0].id)]
        if characters
        else []
    )
    session = Session(id="sess-1", storyguide_id=sg.id, castings=castings)
    saga.sessions.append(session)
    book = chronicle.begin(saga, session, by=sg.id)
    storage.save_saga(saga)
    return saga, session, book, sg.id, alice.id


def test_mythic_feat_refusals_cover_every_threat_model_boundary() -> None:
    titus = _epitome_magus()
    hidden = _epitome_magus(id_="secret", name="Hidden Magus")
    hidden.background.known_to_players = False
    other = _epitome_magus(id_="other", name="Other Magus")
    saga, session, book, _sg_id, alice_id = _table_saga(titus, hidden, other)

    # Hidden and unknown characters get the exact same uniform refusal as another player's.
    r_other = chronicle.why_not_mythic_feat(
        book, saga, session, other.id, "Hear grass grow", alice_id
    )
    r_hidden = chronicle.why_not_mythic_feat(
        book, saga, session, hidden.id, "Hear grass grow", alice_id
    )
    r_missing = chronicle.why_not_mythic_feat(
        book, saga, session, "no-such-id", "Hear grass grow", alice_id
    )
    assert r_other is not None
    assert r_other == r_hidden == r_missing

    # Without Epitome, without chosen Characteristic, outside inner form, or 0 Confidence.
    no_epi = _epitome_magus(id_="no-epi", has_epitome=False)
    no_char = _epitome_magus(id_="no-char", epitome_char="")
    outer = _epitome_magus(id_="outer", shape=IN_HEARTBEAST)
    human = _epitome_magus(id_="human", shape="")
    no_conf = _epitome_magus(id_="no-conf", confidence_points=0)
    saga.characters.extend([no_epi, no_char, outer, human, no_conf])
    session.castings.extend(
        Casting(player_id=alice_id, character_id=c.id)
        for c in (no_epi, no_char, outer, human, no_conf)
    )
    for bad in (no_epi, no_char, outer, human, no_conf):
        assert (
            chronicle.why_not_mythic_feat(
                book, saga, session, bad.id, "Hear grass grow", alice_id
            )
            is not None
        )

    # Bad feat text: blank, too long (> 300), or control characters.
    for bad_feat in ("", "   ", "x" * 301, "Hear\ngrass", "Hear\x00grass"):
        assert (
            chronicle.why_not_mythic_feat(
                book, saga, session, titus.id, bad_feat, alice_id
            )
            is not None
        )


def test_mythic_feat_appends_chronicle_entry_and_counts_confidence_spent() -> None:
    titus = _epitome_magus(confidence_points=2)
    saga, session, book, _sg_id, alice_id = _table_saga(titus)

    entry = chronicle.mythic_feat(
        book,
        saga,
        session,
        titus.id,
        "See a sword being drawn at a mile distance",
        by=alice_id,
    )
    assert entry.kind == chronicle.MYTHIC_FEAT
    assert entry.audience == chronicle.Audience(chronicle.TABLE)
    assert entry.body["character_id"] == titus.id
    assert entry.body["character_name"] == titus.name
    assert entry.body["characteristic"] == "perception"
    assert entry.body["feat"] == "See a sword being drawn at a mile distance"
    assert entry.body["points"] == bj.MYTHIC_FEAT_COST
    assert "Perception" in chronicle.line(entry, {})
    assert "See a sword being drawn at a mile distance" in chronicle.line(entry, {})

    # Confidence left drops by 1; per-roll spend ignores it; End Session deducts it.
    assert chronicle.confidence_spent(book, titus.id) == 1
    assert chronicle.confidence_spent(book, titus.id, on=entry.number) == 0
    assert chronicle.confidence_left(book, titus) == 1
    chronicle.mythic_feat(book, saga, session, titus.id, "Hear grass grow", by=alice_id)
    assert chronicle.confidence_left(book, titus) == 0
    with pytest.raises(ValueError, match="Confidence"):
        chronicle.mythic_feat(
            book, saga, session, titus.id, "One too many", by=alice_id
        )

    chronicle.spend_at_end(saga, book)
    assert titus.background.confidence_points == 0


def test_storyguide_may_perform_mythic_feat_for_unplayed_character_and_command_refuses_wrong_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from ars_magica_manager import at_table

    titus = _epitome_magus(confidence_points=2)
    other = _epitome_magus(id_="other", name="Other Magus", confidence_points=2)
    saga, session, book, sg_id, _alice_id = _table_saga(titus, other)

    # Storyguide may perform a Mythic Feat for a character they don't play.
    assert (
        chronicle.why_not_mythic_feat(
            book, saga, session, other.id, "Hear grass grow", sg_id
        )
        is None
    )

    # SeatChronicle of another Session is refused by mythic_feat_command.
    class _OtherSessionSeat:
        def held(self) -> chronicle.SeatChronicle:
            other_book = chronicle.SeatChronicle()
            other_book.session_id = "other-session"
            return other_book

        def mythic_feat(self, _cid: str, _feat: str) -> str | None:
            return None

    monkeypatch.setattr(at_table, "_seat", _OtherSessionSeat())
    assert isinstance(heartbeast_forms.mythic_feat_command(saga, titus), Refuse)

    # No Session under way is refused by mythic_feat_command.
    monkeypatch.setattr(at_table, "_seat", None)
    saga.sessions = []
    assert isinstance(heartbeast_forms.mythic_feat_command(saga, titus), Refuse)


def test_mythic_feat_form_offers_samples_and_refuses_when_ineligible() -> None:
    titus = _epitome_magus(confidence_points=2)
    saga, session, book, _sg_id, alice_id = _table_saga(titus)
    spent: list[str] = []

    def do_spend(feat: str) -> str | None:
        chronicle.mythic_feat(book, saga, session, titus.id, feat, by=alice_id)
        spent.append(feat)
        return None

    form = heartbeast_forms.mythic_feat_form(saga, titus, book, do_spend)
    assert isinstance(form, Form)
    [sample] = [f for f in form.fields() if f.key == "sample"]
    assert any("mile" in label for label, _ in (sample.options or []))
    assert sample.fills is not None
    assert sample.fills({"sample": "Hear grass grow"}) == {"feat": "Hear grass grow"}
    form.apply({"sample": "", "feat": "Hear grass grow"})
    assert spent == ["Hear grass grow"]

    # Refused outside inner form or at 0 Confidence.
    titus.shape = IN_HEARTBEAST
    assert isinstance(
        heartbeast_forms.mythic_feat_form(saga, titus, book, do_spend), Refuse
    )
    titus.shape = INNER_HEARTBEAST
    titus.background.confidence_points = 1
    assert isinstance(
        heartbeast_forms.mythic_feat_form(saga, titus, book, do_spend), Refuse
    )


@pytest.mark.asyncio
async def test_remote_seat_sends_mythic_feat_to_host() -> None:
    titus = _epitome_magus(confidence_points=2)
    other = _epitome_magus(id_="other", name="Other Magus")
    saga, session, _book, _sg_id, alice_id = _table_saga(titus, other)

    for player in saga.players:
        RemotePasscodes(passcodes_path(saga.name)).note(player, PASSCODE)
    store = ident.MemoryStore()
    host, _devices = build(saga.id, store=store)
    host._events_every = 0.05
    pin = ident.load_or_create(store, identity_name(saga.id)).pin
    invites = InviteBook(book_path(saga.name))
    vault = DeviceVault(ident.MemoryStore())
    secret = new_device_secret()

    port = await host.start()
    try:
        url = f"ws://127.0.0.1:{port}{PATH}"
        async with await RemoteClient.connect(url, pin) as redeem:
            await redeem.redeem(invites.issue(alice_id), "Alice", secret, vault)
            invites.approve(invites.pending()[0].id)
            await redeem.request_status(secret, vault)
        async with await RemoteClient.connect(url, pin) as client:
            await client.sign_in(PASSCODE, vault)
            number = await client.mythic_feat(titus.id, "Hear grass grow")
            assert number >= 1
            chronicle.forget_open()
            book = chronicle.read(saga, session)
            entry = chronicle.entry_at(book, number)
            assert entry is not None and entry.kind == chronicle.MYTHIC_FEAT
            assert entry.body["characteristic"] == "perception"
            assert entry.body["feat"] == "Hear grass grow"
            assert chronicle.confidence_left(book, titus) == 1

            with pytest.raises(RollRefused):
                await client.mythic_feat(other.id, "Hear grass grow")
    finally:
        await host.stop()
