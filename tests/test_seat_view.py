"""The seat view (docs/threat-model-remote-seats.md, section 5): a marked word
is seeded in each place the saga can hide something, and each seat's view is
searched for it whole."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from pathlib import Path

import pytest

from armarius import records
from armarius.records import Character, Covenant, Kept, SagaInfo, Secret
from armarius.seats import FIELDS, HOST, SeatView, Shape, Viewer, seat_view
from armarius.store import KINDS, SagaReader, SagaStore

ANA = Viewer("ana", "player")
BEN = Viewer("ben", "player")
SG = Viewer("sg", "storyguide")
OTHER_SG = Viewer("other", "storyguide")
DESK = Viewer(HOST, "storyguide")

#: Each marked word, with who may read it.
MARKED: dict[str, tuple[Viewer, ...]] = {
    "UNKNOWN-NAME": (SG,),
    "unknown-id": (SG,),
    "UNASSIGNED-UNKNOWN": (SG, OTHER_SG, DESK),
    "COVENANT-SECRET": (SG,),
    "CHARACTER-SECRET": (SG, OTHER_SG, DESK),
    "REVEALED-SECRET": (ANA, BEN, SG, OTHER_SG, DESK),
    "ANA-NOTES": (ANA, SG, OTHER_SG, DESK),
    "BEN-NOTES": (BEN, SG),
    "OVERFLOW": (),
}
VIEWERS = (ANA, BEN, SG, OTHER_SG, DESK)


@pytest.fixture
def path(tmp_path: Path) -> Path:
    path = tmp_path / "Durenmar.armarius"
    info = SagaInfo(name="Durenmar", year=1220, season="Spring")
    with SagaStore.create(path, info) as saga, saga.write() as tx:
        tx.put(
            Covenant(
                id="durenmar",
                name="Durenmar",
                known=True,
                storyguide_id="sg",
                secrets=(Secret(id="s-1", title="COVENANT-SECRET", text="Vis."),),
            )
        )
        tx.put(Covenant(id="unknown-id", name="UNKNOWN-NAME", storyguide_id="sg"))
        tx.put(Covenant(id="cov-3", name="UNASSIGNED-UNKNOWN"))
        tx.put(
            Character(
                id="ana-magus",
                name="Tytalus",
                owner="ana",
                covenant_id="unknown-id",
                private_notes="ANA-NOTES",
                secrets=(
                    Secret(id="s-1", title="Lineage", text="CHARACTER-SECRET"),
                    Secret(
                        id="s-2",
                        title="REVEALED-SECRET",
                        text="Told.",
                        revealed_year=1220,
                    ),
                ),
            )
        )
        tx.put(
            Character(
                id="ben-magus",
                name="Bonisagus",
                owner="ben",
                covenant_id="durenmar",
                storyguide_id="sg",
                private_notes="BEN-NOTES",
            )
        )
        tx.keep_overflow("ana-magus", "Covenants", "somewhere", "OVERFLOW")
    return path


def test_each_marked_word_reaches_only_the_seats_that_may_read_it(path: Path):
    with SagaReader.open(path) as saga:
        whole = repr(
            [*saga.find(Covenant), *saga.find(Character), saga.kept_overflow()]
        )
        views = {viewer: repr(seat_view(saga, viewer)) for viewer in VIEWERS}

    assert [word for word in MARKED if word not in whole] == []
    assert {
        word: tuple(viewer for viewer in VIEWERS if word in views[viewer])
        for word in MARKED
    } == MARKED


def seen_character(view: SeatView, record_id: str) -> Mapping[str, object]:
    return next(r.fields for r in view.records if r.fields["id"] == record_id)


def test_a_link_to_a_hidden_record_reads_as_no_link(path: Path):
    with SagaReader.open(path) as saga:
        ana, sg = seat_view(saga, ANA), seat_view(saga, SG)

    assert seen_character(ana, "ana-magus")["covenant_id"] is None
    assert seen_character(ana, "ben-magus")["covenant_id"] == "durenmar"
    assert seen_character(sg, "ana-magus")["covenant_id"] == "unknown-id"


def test_a_seat_may_ask_only_for_pictures_its_view_shows(path: Path):
    with SagaStore.open(path) as saga, saga.write() as tx:
        shown = tx.keep_picture("portraits", b"\x89PNG\r\n\x1a\nshown")
        hidden = tx.keep_picture("portraits", b"\x89PNG\r\n\x1a\nhidden")
        tx.put(Character(id="ch-3", name="Known", known=True, portrait=shown))
        tx.put(Character(id="ch-4", name="Not", storyguide_id="sg", portrait=hidden))
    with SagaReader.open(path) as saga:
        assert seat_view(saga, ANA).pictures == {shown}
        assert seat_view(saga, SG).pictures == {shown, hidden}


def test_every_field_the_saga_keeps_says_who_may_read_it():
    """Add a new kind or field to FIELDS (armarius/seats/fields.py)."""
    kept = [
        cls
        for cls in vars(records).values()
        if isinstance(cls, type) and issubclass(cls, Kept) and is_dataclass(cls)
    ]
    names: list[str] = []
    for cls in {*kept, *(kind.record for kind in KINDS), SagaInfo}:
        declared = set(FIELDS[cls].fields) if cls in FIELDS else set[str]()
        names += [
            f"{cls.__name__}.{name}"
            for name in declared ^ {f.name for f in fields(cls)}
        ]
    assert sorted(names) == []


def test_an_undeclared_kind_or_field_reaches_nobody(path: Path):
    no_covenants = {k: v for k, v in FIELDS.items() if k is not Covenant}
    character = FIELDS[Character]
    no_names = {
        **FIELDS,
        Character: Shape(
            {k: v for k, v in character.fields.items() if k != "name"},
            character.shown,
        ),
    }
    no_secrets = {k: v for k, v in FIELDS.items() if k is not Secret}
    with SagaReader.open(path) as saga:
        without_covenants = seat_view(saga, SG, no_covenants)
        without_names = seat_view(saga, SG, no_names)
        without_secrets = seat_view(saga, SG, no_secrets)

    assert {record.kind for record in without_covenants.records} == {"character"}
    assert seen_character(without_covenants, "ben-magus")["covenant_id"] is None
    assert "name" not in seen_character(without_names, "ana-magus")
    assert seen_character(without_secrets, "ana-magus")["secrets"] == ()


def test_a_diary_entry_reaches_only_who_may_read_what_it_is_about(path: Path):
    entries: list[tuple[str, str, set[str] | None]] = [
        ("", "about nothing", set()),
        ("", "about Ben", {"ben-magus"}),
        ("", "about Tytalus", {"ana-magus"}),
        ("ana", "Ana's own", {"ana-magus"}),
        ("ana", "Ana's, of a hidden record", {"ana-magus", "unknown-id"}),
        ("ana", "about a record since removed", {"gone"}),
        ("ana", "from before entries kept it", None),
    ]
    with SagaStore.open(path) as saga, saga.write() as tx:
        for actor, words, about in entries:
            tx.keep_diary(1220, "Spring", actor, words, about)
    with SagaReader.open(path) as saga:
        read = {v: [e.words for e in seat_view(saga, v).diary] for v in VIEWERS}

    assert read == {
        ANA: ["Ana's own"],
        BEN: [],
        SG: [
            "about nothing",
            "about Ben",
            "about Tytalus",
            "Ana's own",
            "Ana's, of a hidden record",
        ],
        OTHER_SG: ["about nothing", "about Tytalus", "Ana's own"],
        DESK: ["about nothing", "about Ben", "about Tytalus", "Ana's own"],
    }
