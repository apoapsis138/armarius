"""Raw vis at the Command seam: who may change a lot, what is refused, and that
nobody is told of a Taint they aren't to know of (DE pp. 212, 422)."""

from __future__ import annotations

import json
import tempfile
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any, Literal

import pytest
from conftest import (
    PURE_MEMORY,
    assert_refused_unchanged,
    diary_read,
    new_saga,
    write_content_pack,
)
from hypothesis import given
from hypothesis import strategies as st
from seat_kit import (
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    join_and_sign_in,
    recv_json,
    saga_path_fixture,  # noqa: F401
    send_json,
    writer_fixture,  # noqa: F401
)
from seat_permissions_kit import (
    ANA,
    ANAS,
    BEN,
    BENS,
    HIDDEN,
    KNOWN,
    MAKING,
    OPEN,
    OTHER_SG,
    POOLED,
    SEEDED,
    SG,
    outcome,
)
from sources_kit import played, with_sources
from test_character_conditions import of, seated

from armarius.catalog import (
    CatalogError,
    Taint,
    load_definitive_edition,
    load_pack,
)
from armarius.commands import (
    Actor,
    AddRawVis,
    Applied,
    Create,
    DeleteRawVis,
    Desk,
    EditRawVis,
    GiveRawVis,
    Put,
    RecordsRead,
    RefusedFor,
    RemoveSource,
    Seat,
    SetTaintedVisUsed,
    SingleWriter,
    SwitchSource,
    TaintMark,
)
from armarius.records import (
    MOST_PAWNS,
    MOST_VIS_LOTS,
    MOST_VIS_WORDS,
    Art,
    Character,
    Chosen,
    TakenEntry,
    VisLot,
)
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost
from armarius.rules import spend_vis, vis_handed_over
from armarius.seats import Viewer, seat_view
from armarius.store import SagaReader, SagaStore
from armarius.store.transfer import export_saga, import_saga

INFERNAL = "taint_infernal"
ACORNS = VisLot(id="v-1", art="ignem", pawns=5, words="golden acorns", taint=INFERNAL)
PLAIN = replace(ACORNS, id="v-2", taint=None)
NO_TAINT = TaintMark(taint=None, known=False)
PRACTICE = Path(__file__).parent / "practice_pack"
#: What no answer, line or view for a player has while the Taint is hidden.
TELLS = ("infernal", "taint is", "no taint")


def version(path: Path, who: str) -> int:
    with SagaReader.open(path) as saga:
        return saga.get(Character, who).version


def add(actor: Actor, who: str = "bens", **said: Any) -> AddRawVis:
    what: dict[str, Any] = {"art": "ignem", "pawns": 5, **said}
    read = RecordsRead({who: SEEDED})
    return AddRawVis(actor=actor, read=read, character_id=who, **what)


def edit(actor: Actor, who: str = "bens", lot: str = "v-1", **said: Any) -> EditRawVis:
    what: dict[str, Any] = {"art": "ignem", "pawns": 5, "words": "golden acorns"}
    read = RecordsRead({who: SEEDED})
    return EditRawVis(
        actor=actor, read=read, character_id=who, lot_id=lot, **{**what, **said}
    )


def delete(actor: Actor, who: str = "bens", lot: str = "v-1") -> DeleteRawVis:
    read = RecordsRead({who: SEEDED})
    return DeleteRawVis(actor=actor, read=read, character_id=who, lot_id=lot)


def give(
    actor: Actor, to: str, who: str = "bens", lot: str = "v-1", pawns: int = 2
) -> GiveRawVis:
    return GiveRawVis(
        actor=actor,
        read=RecordsRead({who: SEEDED, to: SEEDED}),
        character_id=who,
        lot_id=lot,
        pawns=pawns,
        receiver_id=to,
    )


def saga_with(folder: Path, *people: Character) -> Path:
    return new_saga(folder, KNOWN, HIDDEN, *people)


def applied(writer: SingleWriter, path: Path, asked: Any) -> Applied:
    """What `asked` did, sent as from someone who has just read each record."""
    now = RecordsRead({who: version(path, who) for who in asked.read.versions})
    done = writer.submit(replace(asked, read=now)).result(10)
    assert isinstance(done, Applied), done
    return done


def lots_seen(path: Path, viewer: Viewer, who: str) -> list[dict[str, Any]]:
    with SagaReader.open(path) as saga:
        records = seat_view(saga, viewer).records
    [lots] = [each.fields["raw_vis"] for each in records if each.fields["id"] == who]
    return json.loads(json.dumps(lots))


def test_a_hidden_taint_outlasts_all_a_player_does_and_is_never_told(tmp_path: Path):
    path = saga_with(tmp_path, ANAS, BENS)
    ben = Viewer("ben", "player")
    with seated(path) as writer:
        words = "golden\n acorns "
        marked = add(SG, words=words, mark=TaintMark(taint=INFERNAL, known=False))
        applied(writer, path, marked)
        [lot] = of(path, "bens").raw_vis
        assert lot == replace(ACORNS, id=lot.id)

        [shown] = lots_seen(path, ben, "bens")
        ordinary = asdict(replace(lot, taint=None))
        assert shown == {k: v for k, v in ordinary.items() if k != "taint"}
        [to_sg] = lots_seen(path, Viewer("sg", "storyguide"), "bens")
        assert (to_sg["taint"], to_sg["taint_known"]) == (INFERNAL, False)

        told = [
            applied(writer, path, edit(BEN, lot=lot.id, art="aquam", pawns=6)),
            applied(writer, path, give(BEN, "anas", lot=lot.id)),
        ]
        left = replace(lot, art="aquam", pawns=4)
        assert of(path, "bens").raw_vis == (left,)
        [given] = of(path, "anas").raw_vis
        assert given == replace(left, id=given.id, pawns=2) and given.id != lot.id

        for who, viewer in (("bens", ben), ("anas", Viewer("ana", "player"))):
            with SagaReader.open(path) as saga:
                view = repr(seat_view(saga, viewer)).lower()
            assert "golden acorns" in view
            assert not [word for word in TELLS if word in view], who
        assert not [w for w in TELLS for done in told if w in repr(done).lower()]

        reveal = TaintMark(taint=INFERNAL, known=True)
        applied(writer, path, edit(SG, lot=lot.id, art="aquam", pawns=4, mark=reveal))
        [shown] = lots_seen(path, ben, "bens")
        assert (shown["taint"], shown["taint_known"]) == (INFERNAL, True)
        applied(writer, path, delete(BEN, lot=lot.id))
        assert of(path, "bens").raw_vis == ()

    acorns = "Ignem vis (golden acorns)"
    of_water = "Aquam vis (golden acorns)"
    hers = "Its Taint is Infernal, which the players"
    with SagaReader.open(path) as saga:
        lines = [entry.words for entry in saga.diary()]
        bens = [entry.words for entry in diary_read(saga, ben)]
    assert bens == [line for line in lines if hers not in line]
    assert lines == [
        f"Bonisagus gained 5 pawns of {acorns}.",
        f"Bonisagus's 5 pawns of {acorns}: {hers} don't know.",
        f"Bonisagus's 5 pawns of {acorns} became 6 pawns of {of_water}.",
        f"Bonisagus gave 2 pawns of {of_water} to Tytalus.",
        f"Bonisagus's 4 pawns of {of_water}: {hers} know.",
        f"Bonisagus no longer has 4 pawns of {of_water}.",
    ]


@pytest.mark.parametrize(
    ("actor", "who", "expected"),
    [
        (ANA, "anas", "applied"),
        (ANA, "pooled", "applied"),
        (SG, "bens", "applied"),
        (Desk(), "anas", "applied"),
        (BEN, "anas", "not permitted"),
        (ANA, "open", "not permitted"),
        (OTHER_SG, "bens", "not permitted"),
        (ANA, "unseen", "not permitted"),
        (ANA, "nobody", "not permitted"),
        (Seat("stranger"), "anas", "revoked"),
    ],
)
def test_who_may_add_edit_give_and_delete_whose_vis(
    tmp_path: Path, actor: Actor, who: str, expected: Literal["applied"] | RefusedFor
):
    unseen = Character(id="unseen", name="Tremere")
    people = [
        replace(each, raw_vis=(ACORNS,)) for each in (ANAS, BENS, OPEN, POOLED, unseen)
    ]
    taker = Character(id="taker", name="Jerbiton", known=True)
    path = saga_with(tmp_path, *people, taker)
    asks = (
        add(actor, who),
        edit(actor, who, pawns=4),
        give(actor, "taker", who),
        delete(actor, who),
    )
    with seated(path) as writer:
        for asked in asks:
            if expected == "applied":
                applied(writer, path, asked)
            else:
                assert_refused_unchanged(writer, path, asked, reason=expected)
    if expected == "applied":
        assert [each.pawns for each in of(path, who).raw_vis] == [5]
        assert [each.pawns for each in of(path, "taker").raw_vis] == [2]


@pytest.mark.parametrize(
    "held",
    [ACORNS, replace(ACORNS, taint_known=True), PLAIN],
    ids=["tainted", "known", "plain"],
)
def test_only_their_own_storyguide_says_anything_of_a_taint(
    tmp_path: Path, held: VisLot
):
    """Refused alike whether there is one or not, clearing it included."""
    path = saga_with(tmp_path, replace(BENS, raw_vis=(held,)))
    with seated(path) as writer:
        for actor in (BEN, OTHER_SG, Desk()):
            for mark in (NO_TAINT, TaintMark(taint=INFERNAL, known=True)):
                for asked in (
                    add(actor, mark=mark),
                    edit(actor, lot=held.id, mark=mark),
                ):
                    assert_refused_unchanged(
                        writer, path, asked, reason="not permitted"
                    )
        applied(writer, path, edit(SG, lot=held.id, mark=NO_TAINT))
    assert of(path, "bens").raw_vis == (replace(held, taint=None, taint_known=False),)


@pytest.mark.parametrize(
    ("said", "words"),
    [
        ({"pawns": 0}, "pawns"),
        ({"pawns": MOST_PAWNS + 1}, "pawns"),
        ({"art": "vis"}, "one Technique or Form"),
        ({"words": "x" * (MOST_VIS_WORDS + 1)}, "at most"),
        ({"mark": TaintMark(taint="taint_magical", known=False)}, "no such Taint"),
        ({"mark": TaintMark(taint="vf_tough", known=False)}, "no such Taint"),
        ({"mark": TaintMark(taint=None, known=True)}, "no Taint"),
    ],
)
def test_a_lot_that_cant_be_kept_is_refused(
    tmp_path: Path, said: dict[str, Any], words: str
):
    path = saga_with(tmp_path, replace(BENS, raw_vis=(ACORNS,)))
    with seated(path) as writer:
        for asked in (add(SG, **said), edit(SG, **said)):
            assert_refused_unchanged(writer, path, asked, reason="invalid", match=words)


def test_a_gift_that_cant_be_made_moves_nothing(tmp_path: Path):
    full = tuple(replace(PLAIN, id=f"f-{n}") for n in range(MOST_VIS_LOTS))
    path = saga_with(
        tmp_path,
        replace(ANAS, raw_vis=full),
        replace(BENS, raw_vis=(ACORNS,)),
        replace(MAKING, raw_vis=(PLAIN,)),
        Character(id="unseen", name="Tremere"),
        replace(OPEN, raw_vis=()),
    )
    extra = RecordsRead({"bens": SEEDED, "open": SEEDED, "anas": SEEDED})
    unread = RecordsRead({"bens": SEEDED})
    with seated(path) as writer:
        for asked, words in (
            (give(BEN, "anas"), "no room"),
            (add(ANA, "anas"), f"at most {MOST_VIS_LOTS} lots"),
            (give(BEN, "bens"), "someone else"),
            (give(BEN, "open", pawns=0), "from 1 to 5"),
            (give(BEN, "open", pawns=6), "from 1 to 5"),
            (give(BEN, "open", pawns=True), "from 1 to 5"),
            (give(BEN, "open", lot="v-9"), "no longer has that vis"),
            (delete(BEN, lot="v-9"), "no longer has that vis"),
            (edit(BEN, lot="v-9"), "no longer has that vis"),
            (give(ANA, "open", "making", "v-2"), "In Creation"),
            (replace(give(BEN, "open"), read=extra), "no other"),
            (replace(give(BEN, "open"), read=unread), "wasn't read"),
            (replace(edit(BEN), read=extra), "nobody else"),
        ):
            assert_refused_unchanged(writer, path, asked, reason="invalid", match=words)
        for at, reason in ((SEEDED, "stale"), (0, "invalid")):
            hidden, absent = (
                assert_refused_unchanged(
                    writer,
                    path,
                    replace(
                        give(BEN, who), read=RecordsRead({"bens": SEEDED, who: at})
                    ),
                    reason=reason,
                )
                for who in ("unseen", "nobody")
            )
            assert hidden.words.replace("unseen", "nobody") == absent.words

        applied(writer, path, edit(ANA, "making", "v-2", pawns=1))
        applied(writer, path, add(ANA, "making"))
        applied(writer, path, delete(ANA, "making", "v-2"))
        assert [each.pawns for each in of(path, "making").raw_vis] == [5]
        # Read before someone else changed who gives it, then who gets it.
        applied(writer, path, edit(SG, words="silver acorns"))
        for stale in (edit(BEN), delete(BEN), give(BEN, "open")):
            assert_refused_unchanged(writer, path, stale, reason="stale")
        applied(writer, path, add(Desk(), "open"))
        now = RecordsRead({"bens": version(path, "bens"), "open": SEEDED})
        late = replace(give(BEN, "open"), read=now)
        assert_refused_unchanged(writer, path, late, reason="stale")


def test_no_edit_of_the_character_changes_their_vis_or_tells_of_a_taint(tmp_path: Path):
    """A player's copy lacks a hidden Taint, so it isn't an alteration of it, and
    one that guesses it right is refused as one that guesses wrong is."""
    path = saga_with(tmp_path, replace(BENS, raw_vis=(ACORNS,)))

    def put(lot: VisLot, biography: str = "Tall.") -> Put:
        seen = replace(BENS, storyguide_id="", raw_vis=(lot,), biography=biography)
        read = RecordsRead({"bens": SEEDED})
        return Put(actor=BEN, read=read, record=seen, words="Changed.")

    with seated(path) as writer:
        guesses = [
            assert_refused_unchanged(writer, path, put(lot), match="raw_vis")
            for lot in (ACORNS, replace(ACORNS, taint="taint_divine"))
        ]
        assert guesses[0] == guesses[1]
        richer = put(replace(ACORNS, taint=None, pawns=9))
        assert_refused_unchanged(writer, path, richer, match="raw_vis")
        as_shown = put(replace(ACORNS, taint=None))
        assert outcome(writer.submit(as_shown).result(10)) == "applied"
    who = of(path, "bens")
    assert (who.biography, who.raw_vis) == ("Tall.", (ACORNS,))


def test_a_packs_taint_is_used_and_outlasts_its_pack_being_out_of_play(tmp_path: Path):
    """What he wrote of himself may be a Taint's id, and isn't told as one."""
    wrote = Chosen(blank="secret", value="practice:turnip_blight")
    secret = TakenEntry(id="vf_dark_secret", choices=(wrote,))
    gone = replace(PLAIN, taint="gone:blight")
    path = saga_with(
        tmp_path, replace(BENS, virtues_and_flaws=(secret,), raw_vis=(gone,))
    )
    with_sources(path, tmp_path, ("PP", "Practice Pack", PRACTICE))
    blight = TaintMark(taint="practice:turnip_blight", known=False)
    with seated(path) as writer:
        applied(writer, path, edit(BEN, lot=gone.id, pawns=4))
        assert of(path, "bens").raw_vis == (replace(gone, pawns=4),)
        applied(writer, path, delete(BEN, lot=gone.id))
        applied(writer, path, add(SG, mark=blight))
        [lot] = of(path, "bens").raw_vis
        entry = played(writer, path).get("practice:turnip_blight")
        assert isinstance(entry, Taint) and entry.warning

        with SagaReader.open(path) as saga:
            [source] = saga.saga_sources()
        # The Desk runs the saga, not Bonisagus, so isn't told what he has.
        kept = assert_refused_unchanged(
            writer, path, RemoveSource(actor=Desk(), source_id=source.id)
        )
        assert "Bonisagus" not in kept.words and "Blight" not in kept.words
        counted = SetTaintedVisUsed(
            actor=SG,
            read=RecordsRead({"bens": SEEDED}),
            character_id="bens",
            taint="practice:turnip_blight",
            pawns=2,
        )
        applied(writer, path, counted)
        off = SwitchSource(actor=Desk(), source_id=source.id, in_play=False)
        assert isinstance(writer.submit(off).result(10), Applied)

        applied(writer, path, edit(BEN, lot=lot.id, pawns=3))
        applied(writer, path, edit(SG, lot=lot.id, pawns=2, mark=blight))
        # What is there already is still counted, and can still be cleared.
        spent = spend_vis(of(path, "bens"), {lot.id: 1}, played(writer, path))
        assert [used.pawns for used in spent.character.tainted_vis_used] == [3]
        applied(writer, path, replace(counted, pawns=0))
        assert of(path, "bens").tainted_vis_used == ()
        now = RecordsRead({"bens": version(path, "bens")})
        again = replace(add(SG, mark=blight), read=now)
        assert_refused_unchanged(writer, path, again, match="no such Taint")
        counted = replace(counted, read=now)
        assert_refused_unchanged(writer, path, counted, match="no such Taint")
    [lot] = of(path, "bens").raw_vis
    assert (lot.pawns, lot.taint) == (2, "practice:turnip_blight")


@pytest.mark.parametrize(
    ("said", "words"),
    [
        ({"id": "taint_infernal"}, "practice:"),
        ({"name": "x" * 101}, "name.*at most 100"),
        ({"name": "Taint of {realm}"}, "blank"),
        ({"text": ""}, "text"),
        ({"text": "x" * 5_001}, "text.*at most 5000"),
        ({"warning": "x" * 501}, "warning.*at most 500"),
        ({"spoils": True}, "spoils"),
    ],
)
def test_a_pack_with_a_bad_taint_is_refused_whole(
    tmp_path: Path, said: dict[str, Any], words: str
):
    """The book's three can't be written over, for an id needs the prefix."""
    [sound] = json.loads((PRACTICE / "taints.json").read_text("utf-8"))["entries"]
    fine = {**sound, "id": "practice:other_blight"}
    folder = write_content_pack(
        tmp_path / "practice",
        {"taints.json": [fine, {**sound, **said}]},
        name="practice",
    )
    with pytest.raises(CatalogError, match=words):
        load_pack(folder, base=load_definitive_edition())


def test_the_books_taints_are_three_and_only_the_infernal_warns():
    book = load_definitive_edition()
    taints = [each for each in book.entries.values() if isinstance(each, Taint)]
    assert {each.name: bool(each.warning) for each in taints} == {
        "Faerie": False,
        "Divine": False,
        "Infernal": True,
    }
    assert {(each.citation.page, each.citation.verified) for each in taints} == {
        (422, True)
    }


def test_vis_is_exported_and_an_older_export_has_none(tmp_path: Path):
    path = saga_with(tmp_path, replace(BENS, raw_vis=(ACORNS, PLAIN)))
    with SagaStore.open(path) as saga:
        text = export_saga(saga)
    import_saga(text, tmp_path / "copy.armarius").close()
    assert of(tmp_path / "copy.armarius", "bens") == of(path, "bens")

    def older_body(said: dict[str, Any]) -> dict[str, Any]:
        return {name: value for name, value in said.items() if name != "raw_vis"}

    older = json.dumps(json.loads(text, object_hook=older_body))
    assert "raw_vis" in text and "raw_vis" not in older
    import_saga(older, tmp_path / "older.armarius").close()
    assert of(tmp_path / "older.armarius", "bens") == replace(
        of(path, "bens"), raw_vis=()
    )
    damaged = text.replace('"pawns": 5', '"pawns": 0')
    assert damaged != text
    with pytest.raises(ValueError, match="pawns"):
        import_saga(damaged, tmp_path / "bad.armarius")


async def test_a_storyguides_messages_of_vis_say_its_taint(
    host: RemoteHost, identity: ident.HostIdentity, saga_path: Path
) -> None:
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "sg", "storyguide")
    said = {"art": "ignem", "pawns": 5, "words": "golden acorns", "taint": INFERNAL}
    lot_id = {}
    for asked, known in (
        ("add_tainted_raw_vis", False),
        ("edit_tainted_raw_vis", True),
    ):
        message = {
            "type": asked,
            "character_id": "ch-ana",
            "read": {"ch-ana": version(saga_path, "ch-ana")},
            "request_id": asked,
            "as_role": "storyguide",
            **said,
            "taint_known": known,
            **lot_id,
        }
        await send_json(channel, message)
        while (answer := await recv_json(channel))["type"] == "view_update":
            pass
        assert answer["status"] == "applied", answer
        [lot] = of(saga_path, "ch-ana").raw_vis
        assert lot == replace(ACORNS, id=lot.id, taint_known=known)
        lot_id = {"lot_id": lot.id}
    pipe.close_peer()


async def test_a_players_messages_of_vis_have_no_word_for_a_taint(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
) -> None:
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")

    async def ask(message: dict[str, Any], **read: int) -> dict[str, Any]:
        whole = {
            "character_id": "ch-ana",
            "read": {"ch-ana": version(saga_path, "ch-ana"), **read},
            "request_id": f"r-{version(saga_path, 'ch-ana')}",
            "as_role": "player",
        }
        await send_json(channel, {**whole, **message})
        while (answer := await recv_json(channel))["type"] == "view_update":
            pass
        return answer

    said = {"art": "ignem", "pawns": 5, "words": "golden acorns"}
    added = {"type": "add_raw_vis", **said}
    assert (await ask(added))["status"] == "applied"
    [lot] = of(saga_path, "ch-ana").raw_vis
    edited = {"type": "edit_raw_vis", "lot_id": lot.id, **said, "pawns": 4}
    assert (await ask(edited))["status"] == "applied"
    gift = {"type": "give_raw_vis", "lot_id": lot.id, "pawns": 1}
    gift["receiver_id"] = "cov-1"
    consumed = {"type": "consume_vis_pawn", "lot_id": lot.id}
    assert (await ask(consumed))["reason"] == "invalid"
    for bad in (
        {**added, "taint": INFERNAL},
        {**added, "taint_known": False},
        {**edited, "taint": None},
        {**added, "pawns": MOST_PAWNS + 1},
        {**added, "art": "fire"},
        {**added, "words": "x" * (MOST_VIS_WORDS + 1)},
        {**edited, "lot_id": "../v"},
        {**gift, "pawns": 0},
        # Each time in full, so that leaving one out can't clear it.
        {**added, "type": "add_tainted_raw_vis", "taint": INFERNAL},
    ):
        assert (await ask(bad))["code"] == "malformed", bad
    tainted = {"taint": None, "taint_known": False}
    for theirs in (
        {**added, **tainted, "type": "add_tainted_raw_vis"},
        {**edited, **tainted, "type": "edit_tainted_raw_vis"},
        {"type": "set_tainted_vis_used", "taint": INFERNAL, "pawns": 0},
    ):
        assert (await ask(theirs))["reason"] == "not permitted"
    assert of(saga_path, "ch-ana").raw_vis == (replace(lot, pawns=4),)
    other = Create(
        actor=Desk(), record=Character(id="", name="Jerbiton", known=True), words="New."
    )
    assert isinstance(writer.submit(other).result(10), Applied)
    with SagaReader.open(saga_path) as saga:
        [to] = [
            each.record.id
            for each in saga.find(Character)
            if each.record.name == "Jerbiton"
        ]
    gift |= {"receiver_id": to, "request_id": "gift"}
    answer = await ask(gift, **{to: version(saga_path, to)})
    assert answer["status"] == "applied", answer
    [given] = of(saga_path, to).raw_vis
    assert given == replace(lot, id=given.id, pawns=1)
    deleted = {"type": "delete_raw_vis", "lot_id": lot.id}
    assert (await ask(deleted))["status"] == "applied"
    assert of(saga_path, "ch-ana").raw_vis == ()
    pipe.close_peer()


def _some_lot(art: Art, pawns: int, taint: str | None, known: bool) -> VisLot:
    known = known and taint is not None
    return VisLot(id="any", art=art, pawns=pawns, taint=taint, taint_known=known)


_ARTS: list[Art] = ["creo", "ignem"]
_LOTS = st.lists(
    st.builds(
        _some_lot,
        st.sampled_from(_ARTS),
        st.integers(1, MOST_PAWNS),
        st.sampled_from([None, INFERNAL, "practice:turnip_blight"]),
        st.booleans(),
    ),
    max_size=4,
)


def _having(who: str, lots: list[VisLot]) -> Character:
    held = tuple(replace(each, id=f"{who}{at}") for at, each in enumerate(lots))
    return Character(id=who, name=who, raw_vis=held)


@PURE_MEMORY
@given(_LOTS.filter(bool), _LOTS, st.data())
def test_a_gift_of_vis_keeps_every_pawn_and_its_taint_and_joins_no_lots(
    lots: list[VisLot], had: list[VisLot], data: st.DataObject
):
    giver, receiver = _having("a", lots), _having("b", had)
    lot = data.draw(st.sampled_from(giver.raw_vis))
    pawns = data.draw(st.integers(1, lot.pawns))

    left, got = vis_handed_over(giver, lot, pawns, receiver)
    *before, given_lot = got.raw_vis
    assert tuple(before) == receiver.raw_vis
    assert given_lot == replace(lot, id=given_lot.id, pawns=pawns)
    assert given_lot.id not in {e.id for e in (*giver.raw_vis, *receiver.raw_vis)}
    rest = lot.pawns - pawns
    assert left.raw_vis == tuple(
        replace(each, pawns=rest) if each.id == lot.id else each
        for each in giver.raw_vis
        if rest or each.id != lot.id
    )


@given(
    _LOTS.filter(bool),
    st.lists(
        st.tuples(
            st.sampled_from(["edit", "give"]),
            st.integers(0, 3),
            st.sampled_from(_ARTS),
            st.integers(1, MOST_PAWNS),
        ),
        min_size=1,
        max_size=4,
    ),
)
def test_nothing_a_player_does_to_a_lot_changes_its_taint(
    lots: list[VisLot], asks: list[tuple[str, int, Art, int]]
):
    """Nor does any answer say that there is one they don't know of."""
    held = _having("bens", lots).raw_vis
    with tempfile.TemporaryDirectory() as folder:
        path = saga_with(Path(folder), ANAS, replace(BENS, raw_vis=held))
        with seated(path) as writer:
            for what, at, art, pawns in asks:
                mine, hers = (of(path, who).raw_vis for who in ("bens", "anas"))
                if not mine:
                    break
                lot = mine[at % len(mine)]
                if what == "edit":
                    done = applied(
                        writer, path, edit(BEN, lot=lot.id, art=art, pawns=pawns)
                    )
                    [now] = [e for e in of(path, "bens").raw_vis if e.id == lot.id]
                else:
                    some = min(pawns, lot.pawns)
                    done = applied(
                        writer, path, give(BEN, "anas", lot=lot.id, pawns=some)
                    )
                    *before, now = of(path, "anas").raw_vis
                    assert tuple(before) == hers
                assert (now.taint, now.taint_known) == (lot.taint, lot.taint_known)
                assert not [word for word in TELLS if word in repr(done).lower()]
