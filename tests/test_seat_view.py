"""The seat view (docs/threat-model-remote-seats.md, section 5): a marked word
is seeded in each place the saga can hide something, and each seat's view is
searched for it whole."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, fields, is_dataclass
from pathlib import Path
from typing import cast

import pytest
from conftest import diary_read, keep_line

from armarius import records
from armarius.records import (
    Activity,
    Aura,
    Book,
    CalendarEntry,
    Character,
    Condition,
    Covenant,
    CreationSpend,
    DayRating,
    Goal,
    Kept,
    PersonalityTrait,
    Place,
    PlanSubject,
    Recurrence,
    Reputation,
    SagaDate,
    SagaInfo,
    SagaSource,
    Secret,
    SourceEntry,
    TaintedVisUsed,
    TeachingRequest,
    VisLot,
)
from armarius.seats import (
    FIELDS,
    HOST,
    TABLE,
    TROUPE,
    SeatView,
    SeenEntry,
    Shape,
    Viewer,
    seat_view,
)
from armarius.store import KINDS, SagaReader, SagaStore

ANA = Viewer("ana", "player")
BEN = Viewer("ben", "player")
SG = Viewer("sg", "storyguide")
OTHER_SG = Viewer("other", "storyguide")
DESK = Viewer(HOST, "storyguide")
#: `OTHER_SG` once they switch to the player role.
OTHER_PLAYING = Viewer("other", "player")
VIEWERS = (ANA, BEN, SG, OTHER_SG, DESK, OTHER_PLAYING)
NIGHT = SagaDate(year=1220, month=3, day=24, night=True)

#: Each marked word, with who may read it.
MARKED: dict[str, tuple[Viewer, ...]] = {
    "UNKNOWN-NAME": (SG,),
    "unknown-id": (SG,),
    "UNKNOWN-CHARACTER": (SG,),
    "Mythic Companion": (SG,),
    "733": (SG,),
    "987": (SG,),
    "UNKNOWN-REPUTATION": (SG,),
    "UNKNOWN-TRAIT": (SG,),
    "ANA-TRAIT": VIEWERS,
    "ANA-REPUTATION": VIEWERS,
    "ANA-CONDITION": VIEWERS,
    "ANA-NOTE-OF-IT": VIEWERS,
    "UNKNOWN-CONDITION": (SG,),
    "BEN-VIS": VIEWERS,
    # Not even to a storyguide who doesn't run him.
    "taint_unknown": (SG,),
    "taint_told": VIEWERS,
    "taint_used": (SG,),
    "UNKNOWN-BIOGRAPHY": (SG,),
    "ANA-BIOGRAPHY": VIEWERS,
    "UNASSIGNED-UNKNOWN": (SG, OTHER_SG, DESK),
    "COVENANT-SECRET": (SG,),
    "CHARACTER-SECRET": (SG, OTHER_SG, DESK),
    "REVEALED-SECRET": VIEWERS,
    "ANA-NOTES": (ANA, SG, OTHER_SG, DESK),
    "LEDGER-NOTE": VIEWERS,
    "BEN-NOTES": (BEN, SG),
    "BEN-GOAL": (BEN, SG),
    "BEN-SHARED-GOAL": VIEWERS,
    # Kept from a storyguide who plays the character, while they are one.
    "STORYGUIDE-NOTES": (SG, OTHER_PLAYING),
    # The troupe's, so every Player's.
    "TROUPE-NOTES": (ANA, BEN, SG, OTHER_PLAYING),
    "CLOSED-DAY": (SG,),
    "REVEALED-DAY": VIEWERS,
    "UNKNOWN-PLACE": (SG,),
    "hidden-place": (SG,),
    "secret-feast": (SG,),
    "PLACE-LINE": (SG,),
    # A hidden character's book, one a hidden character wrote, a known covenant's
    # and one Ben's magus is writing for Ana's.
    "UNKNOWN-BOOK": (SG,),
    "UNKNOWN-AUTHORS-BOOK": VIEWERS,
    "ch-unknown": (SG,),
    "COVENANT-BOOK": (BEN, SG),
    "BEN-DRAFT": (BEN, SG, OTHER_SG, DESK),
    # What a hidden character asks of Ben's magus, and what Ana's asks of a hidden
    # one and of Ben's, which a player who reads them both isn't told of.
    "request-by-unknown": (SG,),
    "request-of-unknown": (ANA, SG, OTHER_SG, DESK),
    "request-of-ben": (ANA, BEN, SG, OTHER_SG, DESK),
    "OVERFLOW": (),
}


def _known_for(content: str) -> Reputation:
    return Reputation(
        content=content,
        type="table_reputation_local",
        bad=True,
        xp=5,
        reach=f"{content}-REACH",
        replaces=f"{content}-REPLACES",
        replaces_type="table_reputation_local",
    )


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    path = tmp_path / "Durenmar.armarius"
    info = SagaInfo(name="Durenmar", date=NIGHT)
    with SagaStore.create(path, info) as saga, saga.write() as tx:
        tx.put(Place(id="hidden-place", name="UNKNOWN-PLACE", storyguide_id="sg"))
        feast = DayRating(rating=5, event="secret-feast")
        tx.put(
            Place(
                id="village",
                name="Village",
                parent_id="hidden-place",
                known=True,
                storyguide_id="sg",
                auras=(
                    Aura(realm="divine", rating=2, day_ratings=(feast,)),
                    Aura(realm="infernal", rating=2, known=False),
                ),
            )
        )
        tx.put(
            Covenant(
                id="durenmar",
                name="Durenmar",
                known=True,
                storyguide_id="sg",
                secrets=(Secret(id="s-1", title="COVENANT-SECRET", text="Vis."),),
                place_id="hidden-place",
            )
        )
        tx.put(Covenant(id="unknown-id", name="UNKNOWN-NAME", storyguide_id="sg"))
        tx.put(Covenant(id="cov-3", name="UNASSIGNED-UNKNOWN"))
        for name, known in (("CLOSED-DAY", False), ("REVEALED-DAY", True)):
            tx.put(
                CalendarEntry(
                    id=name.lower(),
                    name=name,
                    recurrence=Recurrence(recurs="yearly", month=6, day=24),
                    day_kind="holy_day",
                    known=known,
                    storyguide_id="sg",
                )
            )
        tx.put(
            Character(
                id="ch-unknown",
                name="UNKNOWN-CHARACTER",
                storyguide_id="sg",
                type="Mythic Companion",
                year_of_birth=733,
                abandoned_at=987,
                personality_traits=(PersonalityTrait(name="UNKNOWN-TRAIT", score=1),),
                reputations=(_known_for("UNKNOWN-REPUTATION"),),
                conditions=(Condition(id="c-1", name="UNKNOWN-CONDITION"),),
                biography="UNKNOWN-BIOGRAPHY",
            )
        )
        tx.put(
            Character(
                id="ana-magus",
                name="Tytalus",
                owner="ana",
                covenant_id="unknown-id",
                sigil_holder_id="ch-unknown",
                private_notes="ANA-NOTES",
                personality_traits=(PersonalityTrait(name="ANA-TRAIT", score=1),),
                reputations=(_known_for("ANA-REPUTATION"),),
                conditions=(
                    Condition(id="c-1", name="ANA-CONDITION", note="ANA-NOTE-OF-IT"),
                ),
                biography="ANA-BIOGRAPHY",
                secrets=(
                    Secret(id="s-1", title="Lineage", text="CHARACTER-SECRET"),
                    Secret(
                        id="s-2",
                        title="REVEALED-SECRET",
                        text="Told.",
                        revealed=NIGHT,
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
                goals=(
                    Goal(id="g-1", words="BEN-GOAL"),
                    Goal(id="g-2", words="BEN-SHARED-GOAL", shared=True),
                ),
                raw_vis=(
                    VisLot(
                        id="v-1",
                        art="ignem",
                        pawns=3,
                        words="BEN-VIS",
                        taint="taint_unknown",
                    ),
                    VisLot(
                        id="v-2",
                        art="creo",
                        pawns=1,
                        taint="taint_told",
                        taint_known=True,
                    ),
                ),
                tainted_vis_used=(TaintedVisUsed(taint="taint_used", pawns=7),),
                type="magus",
                year_of_birth=1190,
                abandoned_at=17,
                creation_ledger=(
                    CreationSpend(
                        budget="stage_childhood",
                        target="ab_swim",
                        amount=5,
                        note="LEDGER-NOTE",
                    ),
                ),
            )
        )
        tx.put(
            Character(
                id="other-magus",
                name="Merinita",
                owner="other",
                storyguide_id="sg",
                private_notes="STORYGUIDE-NOTES",
            )
        )
        tx.put(
            Character(
                id="grog",
                name="Hugo",
                owner=TROUPE,
                storyguide_id="sg",
                type="grog",
                private_notes="TROUPE-NOTES",
            )
        )
        for title, whose in (
            ("UNKNOWN-BOOK", {"character_id": "ch-unknown"}),
            ("UNKNOWN-AUTHORS-BOOK", {"author_id": "ch-unknown"}),
            ("COVENANT-BOOK", {"covenant_id": "durenmar", "character_id": None}),
            ("BEN-DRAFT", {"maker_id": "ben-magus", "points": 4}),
        ):
            tx.put(
                Book(
                    id=title.lower(),
                    title=title,
                    kind="summa",
                    subject=PlanSubject(art="ignem"),
                    quality=9,
                    level=5,
                    language="Latin",
                    **{"character_id": "ana-magus", **whose},
                )
            )
        for who, asked, name in (
            ("ch-unknown", "ben-magus", "request-by-unknown"),
            ("ana-magus", "ch-unknown", "request-of-unknown"),
            ("ana-magus", "ben-magus", "request-of-ben"),
        ):
            tx.put(
                TeachingRequest(
                    id=name,
                    student_id=who,
                    teacher_id=asked,
                    year=1220,
                    season="Summer",
                    activity=Activity(
                        name="taught", subjects=(PlanSubject(art="ignem"),)
                    ),
                )
            )
        tx.keep_overflow("ana-magus", "Covenants", "somewhere", "OVERFLOW")
    return path


def test_each_marked_word_reaches_only_the_seats_that_may_read_it(path: Path):
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(saga.get(Place, "hidden-place").record)
        tx.write_diary("sg", "PLACE-LINE", {"hidden-place"})
    with SagaReader.open(path) as saga:
        kept = [saga.find(kind.record) for kind in KINDS]
        whole = repr([*kept, saga.kept_overflow(), saga.diary()])
        views = {
            viewer: repr([seat_view(saga, viewer), diary_read(saga, viewer)])
            for viewer in VIEWERS
        }

    # The realm of an aura the players may not know of, which a page may name for
    # reasons of its own.
    marked = {**MARKED, "infernal": (SG,)}
    assert [word for word in marked if word not in whole] == []
    assert {
        word: tuple(viewer for viewer in VIEWERS if word in views[viewer])
        for word in marked
    } == marked


def seen_record(view: SeatView, record_id: str) -> Mapping[str, object]:
    return next(r.fields for r in view.records if r.fields["id"] == record_id)


def test_a_withheld_field_leaves_no_trace_of_itself(path: Path):
    storyguides_own = {"known", "storyguide_id", "tainted_vis_used"}
    with SagaReader.open(path) as saga:
        views = {v: seat_view(saga, v) for v in VIEWERS}

    for record_id in ("ben-magus", "durenmar"):
        seen = {v: seen_record(views[v], record_id) for v in VIEWERS}
        assert {v for v in VIEWERS if storyguides_own & set(seen[v])} == {SG}
    notes = {
        v for v in VIEWERS if "private_notes" in seen_record(views[v], "ben-magus")
    }
    assert notes == {BEN, SG}
    for viewer in VIEWERS:
        ben = seen_record(views[viewer], "ben-magus")
        assert (ben["type"], ben["year_of_birth"], ben["abandoned_at"]) == (
            "magus",
            1190,
            17,
        )
        ana = seen_record(views[viewer], "ana-magus")
        (known,) = cast("list[Mapping[str, object]]", ana["reputations"])
        assert (known["content"], known["bad"]) == ("ANA-REPUTATION", True)
        assert (known["reach"], known["replaces"]) == (
            "ANA-REPUTATION-REACH",
            "ANA-REPUTATION-REPLACES",
        )


def test_a_link_to_a_hidden_record_reads_as_no_link(path: Path):
    with SagaReader.open(path) as saga:
        ana, sg = seat_view(saga, ANA), seat_view(saga, SG)

    assert seen_record(ana, "ana-magus")["covenant_id"] is None
    assert seen_record(ana, "ana-magus")["sigil_holder_id"] is None
    assert seen_record(sg, "ana-magus")["sigil_holder_id"] == "ch-unknown"
    assert seen_record(ana, "ben-magus")["covenant_id"] == "durenmar"
    assert seen_record(sg, "ana-magus")["covenant_id"] == "unknown-id"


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


def test_what_a_pack_delivered_and_the_saga_deleted_is_the_storyguides():
    assert FIELDS[SagaSource].fields["deleted_ids"].read == "storyguide"
    assert FIELDS[SourceEntry].fields["delivered"].read == "storyguide"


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
    no_info = {k: v for k, v in FIELDS.items() if k is not SagaInfo}
    with SagaReader.open(path) as saga:
        assert seat_view(saga, SG, no_info).info == {}
        without_covenants = seat_view(saga, SG, no_covenants)
        without_names = seat_view(saga, SG, no_names)
        without_secrets = seat_view(saga, SG, no_secrets)

    assert "covenant" not in {record.kind for record in without_covenants.records}
    assert seen_record(without_covenants, "ben-magus")["covenant_id"] is None
    assert "name" not in seen_record(without_names, "ana-magus")
    assert seen_record(without_secrets, "ana-magus")["secrets"] == ()


def test_a_diary_entry_reaches_only_who_may_read_what_it_is_about(path: Path):
    asked_as_storyguide = "Ana's, while a storyguide"
    entries: list[tuple[str, str, set[str] | None]] = [
        ("", "about nothing", set()),
        ("", "about Ben", {"ben-magus"}),
        ("", "about Tytalus", {"ana-magus"}),
        ("ana", "Ana's own", {"ana-magus"}),
        ("ana", "Ana's, of a hidden record", {"ana-magus", "unknown-id"}),
        ("other", "a storyguide's, about another's", {"ben-magus"}),
        ("ana", asked_as_storyguide, {"ana-magus"}),
        ("ana", "about a record since removed", {"gone"}),
        ("ana", "from before entries kept it", None),
    ]
    with SagaStore.open(path) as saga, saga.write() as tx:
        for actor, words, about in entries:
            as_player = actor == "ana" and words != asked_as_storyguide
            keep_line(tx, NIGHT, actor, words, about, as_player=as_player)
        for actor, about in (("", {"unknown-id"}), ("other", None)):
            # An import may say a player asked and name none.
            nameless = actor == ""
            keep_line(
                tx,
                NIGHT,
                actor,
                "for everyone",
                about,
                as_player=nameless,
                read_by_all=True,
            )
    with SagaReader.open(path) as saga:
        assert {e.date for v in VIEWERS for e in diary_read(saga, v)} == {NIGHT}
        for viewer in VIEWERS:
            assert seat_view(saga, viewer).info["date"] == asdict(NIGHT)
        diaries = {v: diary_read(saga, v) for v in VIEWERS}
        at_the_table = diary_read(saga, TABLE)

    for viewer, diary in (*diaries.items(), (TABLE, at_the_table)):
        told_who = ("", "other") if viewer.role == "storyguide" else (None, None)
        assert [entry.actor for entry in diary[-2:]] == list(told_who)
        assert {(e.date, e.words) for e in diary[-2:]} == {(NIGHT, "for everyone")}
    assert at_the_table[:-2] == ()
    assert diaries[ANA][0] == SeenEntry(NIGHT, "ana", "Ana's own")
    assert {v: [e.words for e in diary[:-2]] for v, diary in diaries.items()} == {
        ANA: ["Ana's own"],
        BEN: [],
        SG: [
            "about nothing",
            "about Ben",
            "about Tytalus",
            "Ana's own",
            "Ana's, of a hidden record",
            "a storyguide's, about another's",
            asked_as_storyguide,
        ],
        OTHER_SG: ["about nothing", "about Tytalus", "Ana's own", asked_as_storyguide],
        OTHER_PLAYING: [],
        DESK: ["about nothing", "about Tytalus", "Ana's own", asked_as_storyguide],
    }


def test_a_new_records_id_never_shows_what_was_said_of_an_old_one(path: Path):
    with SagaStore.open(path) as saga:
        with saga.write() as tx:
            tx.put(Covenant(id="again", name="Val-Negra", storyguide_id="sg"))
            tx.write_diary("", "Val-Negra fell.", {"again"})
        with saga.write() as tx:
            tx.delete(Covenant, "again")
        with saga.write() as tx:
            tx.put(Covenant(id="again", name="Irencillia", storyguide_id="other"))
            tx.write_diary("", "Irencillia rose.", {"again"})
        read = {v: [e.words for e in diary_read(saga, v)] for v in (SG, OTHER_SG)}

    assert read == {SG: [], OTHER_SG: ["Irencillia rose."]}
