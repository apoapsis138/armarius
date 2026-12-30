"""Places: what one may hold, who may change it and is ever told of it, and
what the saga's file, its copies and Undo Advance keep of it."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import assert_refused_unchanged, drop_places, new_saga, writer_on

from armarius.commands import AdvanceSeason, Applied, Desk, UndoAdvance, WholeSaga
from armarius.records import (
    MOST_DAY_RATINGS,
    MOST_PLACE_NAME,
    Aura,
    Covenant,
    DayRating,
    Place,
)
from armarius.remote.client import RemoteView, parse_remote_view
from armarius.remote.protocol import serialize_seat_view
from armarius.seats import Viewer, seat_view
from armarius.store import InvalidRecord, SagaReader, SagaStore, snapshot, writer
from armarius.store.schema import MIGRATIONS
from armarius.store.transfer import export_saga, import_saga

SG, OTHER_SG = Viewer("sg", "storyguide"), Viewer("other", "storyguide")
ANA = Viewer("ana", "player")

AT_NIGHT = DayRating(rating=4, day_kind="night")
MAGIC, FAERIE = Aura(realm="magic", rating=3), Aura(realm="faerie", rating=5)
#: There only at night, so its usual rating is 0.
NIGHTLY = Aura(realm="faerie", rating=0, day_ratings=(AT_NIGHT,))
SECRET = Aura(realm="infernal", rating=2, known=False)

#: Known to `sg` alone, to every storyguide, and to everyone.
HIDDEN = Place(id="hidden", name="HIDDEN-PLACE", auras=(MAGIC,), storyguide_id="sg")
SHARED = Place(id="shared", name="SHARED-PLACE", auras=(FAERIE,))
OPEN = Place(id="open", name="OPEN-PLACE", auras=(MAGIC,), known=True)


def _view(path: Path, viewer: Viewer) -> RemoteView:
    """What `viewer`'s own app makes of the saga."""
    with SagaReader.open(path) as saga:
        sent = serialize_seat_view(seat_view(saga, viewer))
    return parse_remote_view(json.loads(json.dumps(sent)))


@pytest.mark.parametrize(
    ("wrong", "why"),
    [
        (lambda: replace(MAGIC, rating=11), "from 0 to 10"),
        (lambda: replace(MAGIC, rating=-1), "from 0 to 10"),
        (lambda: replace(MAGIC, rating=True), "must be an integer"),
        # An aura of 0 isn't there, but on days of its own.
        (lambda: replace(MAGIC, rating=0), "rating of its own"),
        (
            lambda: replace(NIGHTLY, day_ratings=(replace(AT_NIGHT, rating=0),)),
            "rating of its own",
        ),
        (lambda: replace(AT_NIGHT, rating=11), "from 0 to 10"),
        (lambda: DayRating(rating=1), "names one day"),
        (lambda: replace(AT_NIGHT, entry_id="feast"), "names one day"),
        (lambda: DayRating(rating=1, entry_id="Not plain"), "plain id"),
        (lambda: replace(MAGIC, day_ratings=(AT_NIGHT, AT_NIGHT)), "duplicate"),
        (
            lambda: replace(
                MAGIC,
                day_ratings=tuple(
                    DayRating(rating=1, entry_id=f"e-{n}")
                    for n in range(MOST_DAY_RATINGS + 1)
                ),
            ),
            "at most 50",
        ),
        (lambda: replace(OPEN, auras=(MAGIC, MAGIC)), "duplicate"),
        (lambda: replace(OPEN, mundane=True), "mundane Place has no auras"),
        (lambda: replace(OPEN, relation="regio", auras=()), "regio needs an aura"),
        (lambda: replace(OPEN, parent_id="open"), "inside itself"),
        (lambda: replace(OPEN, name=" "), "must not be empty"),
        (lambda: replace(OPEN, name="x" * (MOST_PLACE_NAME + 1)), "too long"),
    ],
)
def test_a_place_holds_only_auras_the_book_has(wrong: Any, why: str):
    with pytest.raises(ValueError, match=why):
        wrong()


def test_a_hidden_place_reaches_only_a_storyguide_who_runs_it(tmp_path: Path):
    inside = Place(id="cellar", name="Cellar", parent_id="hidden", known=True)
    home = Covenant(id="cov", name="Durenmar", known=True, place_id="hidden")
    path = new_saga(tmp_path, HIDDEN, SHARED, OPEN, inside, home)
    everyones = {"open", "cellar"}
    for viewer, ids in (
        (ANA, everyones),
        (OTHER_SG, everyones | {"shared"}),
        (SG, everyones | {"shared", "hidden"}),
    ):
        view = _view(path, viewer)
        places = {each.id: each for each in view.records_of(Place)}
        assert places.keys() == ids
        # A link to it from what they may read is no link.
        shown = "hidden" if "hidden" in ids else None
        (covenant,) = view.records_of(Covenant)
        assert places["cellar"].parent_id == covenant.place_id == shown


@pytest.mark.parametrize("hidden", [SECRET, NIGHTLY, replace(NIGHTLY, known=False)])
def test_a_place_whose_auras_are_all_hidden_looks_like_one_with_none(
    tmp_path: Path, hidden: Aura
):
    bare = replace(OPEN, id="b", auras=(), storyguide_id="sg")
    holding = replace(bare, id="a", relation="regio", auras=(hidden,))
    path = new_saga(tmp_path, holding, bare)
    # Another's Place is no better known to a storyguide than to a player.
    for viewer in (ANA, OTHER_SG):
        first, second = _view(path, viewer).records_of(Place)
        assert replace(first, id="b") == second
        # The fields sent must not differ either.
        with SagaReader.open(path) as saga:
            sent = [each.fields for each in seat_view(saga, viewer).records]
        assert {**sent[0], "id": "b"} == sent[1]


def test_a_player_reads_a_known_aura_without_its_ratings_for_days(tmp_path: Path):
    regio = replace(
        SHARED,
        relation="regio",
        known=True,
        auras=(SECRET, replace(MAGIC, day_ratings=(AT_NIGHT,))),
    )
    path = new_saga(tmp_path, regio, replace(regio, id="sgs", storyguide_id="sg"))
    # As players are never told who runs it, that it is known, or of a day.
    told = replace(regio, known=False, auras=(MAGIC,))
    for viewer, shared in ((ANA, told), (OTHER_SG, regio)):
        assert {each.id: each for each in _view(path, viewer).records_of(Place)} == {
            "shared": shared,
            "sgs": replace(told, id="sgs"),
        }


def test_places_are_exported_and_an_older_export_gains_one_for_each_covenant(
    tmp_path: Path,
):
    nested = replace(HIDDEN, id="cellar", parent_id="open", relation="regio")
    known = Covenant(id="cov", name="Durenmar", known=True, place_id="open")
    path = new_saga(tmp_path, OPEN, nested, known)
    with SagaReader.open(path) as saga:
        text = export_saga(saga)
    with import_saga(text, tmp_path / "copy.armarius") as copy:
        assert [each.record for each in copy.find(Place)] == [nested, OPEN]

    document = json.loads(text)
    document["format_version"] = 3
    drop_places(document)
    (covenant,) = document["records"]["covenant"]
    # A name no Place may have.
    odd = {**covenant, "id": "odd", "name": " \n", "known": False}
    document["records"]["covenant"].append({**odd, "storyguide_id": "sg"})
    with import_saga(json.dumps(document), tmp_path / "older.armarius") as older:
        _assert_each_covenant_has_its_place(older)

    # Nothing of that version wrote a Place, so one there is damage.
    covenant["place_id"] = "open"
    placed = json.dumps(document)
    del covenant["place_id"]
    document["records"]["place"] = []
    for damaged in (placed, json.dumps(document)):
        with pytest.raises(InvalidRecord, match="holds a Place already"):
            import_saga(damaged, tmp_path / "bad.armarius")


def test_a_v25_saga_gains_a_place_for_each_covenant_and_nothing_else(tmp_path: Path):
    def seed(connection: sqlite3.Connection) -> None:
        connection.execute(
            "INSERT INTO saga (id, year, month, day, night, change_counter, body, "
            "saga_id) VALUES (1, 1220, 3, 1, 0, 7, '{\"name\": \"Rhine\"}', 'saga-v25')"
        )
        for record_id, fields in (
            ("cov", {"name": "Durenmar", "known": True}),
            ("odd", {"name": " \n", "storyguide_id": "sg"}),
        ):
            connection.execute(
                "INSERT INTO record (id, kind, version, changed_at) "
                "VALUES (?, 'covenant', 3, 5)",
                (record_id,),
            )
            connection.execute(
                "INSERT INTO covenant (id, body) VALUES (?, ?)",
                (record_id, json.dumps(fields)),
            )

    path = tmp_path / "Rhine.armarius"
    writer.create(path, seed, MIGRATIONS[:25]).close()
    with SagaStore.open(path) as saga:
        assert saga.change_counter == 7
        assert [each.version for each in saga.find(Covenant)] == [3, 3]
        _assert_each_covenant_has_its_place(saga)


def _assert_each_covenant_has_its_place(saga: SagaStore) -> None:
    homes = {
        each.record.id: saga.get(Place, str(each.record.place_id)).record
        for each in saga.find(Covenant)
    }
    assert len(saga.find(Place)) == 2
    assert homes == {
        "cov": Place(id=homes["cov"].id, name="Durenmar", known=True),
        "odd": Place(id=homes["odd"].id, name="(unnamed)", storyguide_id="sg"),
    }


def test_no_saga_holds_places_inside_one_another_in_a_loop(tmp_path: Path):
    middle = replace(SHARED, id="middle", parent_id="shared")
    inner = replace(SHARED, id="inner", parent_id="middle")
    path = new_saga(tmp_path, SHARED, middle, inner)

    def loop(text: str) -> str:
        document = json.loads(text)
        for each in document["records"]["place"]:
            each["parent_id"] = each["parent_id"] or "inner"
        return json.dumps(document)

    with SagaStore.open(path) as saga:
        text = export_saga(saga)
        for within in ("middle", "inner"):
            looped = replace(SHARED, parent_id=within)
            with (
                pytest.raises(InvalidRecord, match="inside itself"),
                saga.write() as tx,
            ):
                tx.put(looped)
            assert export_saga(saga) == text
        read = WholeSaga(saga.change_counter)

    with pytest.raises(InvalidRecord, match="inside itself"):
        import_saga(loop(text), tmp_path / "looped.armarius")
    assert not (tmp_path / "looped.armarius").exists()

    with writer_on(path) as single:
        moved = single.submit(AdvanceSeason(actor=Desk(), read=read)).result(10)
        assert isinstance(moved, Applied)
        kept = snapshot.snapshot_path(path)
        kept.write_text(loop(kept.read_text("utf-8")), "utf-8")
        undo = UndoAdvance(actor=Desk())
        assert_refused_unchanged(single, path, undo, reason="invalid")


def test_undo_gives_a_place_to_a_covenant_that_stood_on_none(tmp_path: Path):
    path = new_saga(tmp_path, Covenant(id="cov", name="Durenmar", known=True))
    with SagaReader.open(path) as saga:
        read = WholeSaga(saga.change_counter)
    with writer_on(path) as single:
        moved = single.submit(AdvanceSeason(actor=Desk(), read=read)).result(10)
        assert isinstance(moved, Applied)
        kept = snapshot.snapshot_path(path)
        document = json.loads(kept.read_text("utf-8"))
        drop_places(document)
        kept.write_text(json.dumps({**document, "format_version": 3}), "utf-8")
        undone = single.submit(UndoAdvance(actor=Desk())).result(10)
        assert isinstance(undone, Applied)
    with SagaReader.open(path) as saga:
        (place,) = [each.record for each in saga.find(Place)]
        assert place == Place(id=place.id, name="Durenmar", known=True)
        assert saga.get(Covenant, "cov").record.place_id == place.id
