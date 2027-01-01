"""The Commands that add, edit, delete, Reveal and Hide a Place, and the Place
a new covenant is made with: who may ask, what is refused in which words, and
what the Diary says of it."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any, Literal

import pytest
from conftest import (
    assert_refused_unchanged,
    damage_record,
    damage_saga,
    damaged_saga_snapshot,
    made_up_pack,
    new_saga,
    saga_snapshot,
    writer_on,
)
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
    Actor,
    AddPlace,
    AdvanceSeason,
    Applied,
    AtPlace,
    Command,
    Create,
    DeletePlace,
    Desk,
    EditPlace,
    HidePlace,
    NeedsConfirmation,
    Put,
    RecordsRead,
    RefusedFor,
    RevealPlace,
    RollAbility,
    Seat,
    SingleWriter,
    UndoAdvance,
    WholeSaga,
)
from armarius.records import (
    Aura,
    CalendarEntry,
    Character,
    Covenant,
    DayRating,
    Place,
    Record,
    Recurrence,
)
from armarius.remote import identity as ident
from armarius.remote.client import parse_remote_view
from armarius.remote.host import RemoteHost
from armarius.remote.limits import RateLimiter
from armarius.remote.protocol import WireProtocolError, decode_client_message
from armarius.seats import DESKTOP, Viewer, seat_view
from armarius.store import SagaReader

SG, OTHER_SG = Viewer("sg", "storyguide"), Viewer("other", "storyguide")
ANA = Viewer("ana", "player")
SG_SEAT, OTHER_SEAT, ANA_SEAT = Seat("sg"), Seat("other"), Seat("ana")

MAGIC, FAERIE = Aura(realm="magic", rating=3), Aura(realm="faerie", rating=2)
DIVINE = Aura(realm="divine", rating=4)
SECRET = Aura(realm="infernal", rating=2, known=False)
#: Known to `sg` alone, to every storyguide, and to everyone.
HIDDEN = Place(id="hidden", name="HIDDEN-PLACE", auras=(MAGIC,), storyguide_id="sg")
SHARED = Place(id="shared", name="SHARED-PLACE", auras=(FAERIE,))
OPEN = replace(HIDDEN, id="open", name="OPEN-PLACE", known=True)
#: Known to everyone, and run by the other storyguide.
OTHERS = replace(OPEN, id="others", name="OTHERS-PLACE", storyguide_id="other")
#: A covenant everyone knows, on ground nothing else is said of.
GROUND = Place(id="ground", name="Durenmar", known=True)
HOME = Covenant(id="cov", name="Durenmar", known=True, place_id="ground")
FEAST = CalendarEntry(
    id="feast",
    name="Feast",
    recurrence=Recurrence(recurs="yearly", month=6, day=24),
    day_kind="holy_day",
)
SG_FEAST = replace(FEAST, id="sg-feast", storyguide_id="sg", known=True)


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    places = (HIDDEN, SHARED, OPEN, OTHERS, GROUND)
    return new_saga(tmp_path, *places, HOME, FEAST, SG_FEAST)


@contextmanager
def _seated(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        writer.admit("sg", "storyguide")
        writer.admit("other", "storyguide")
        yield writer


@pytest.fixture(name="seated")
def seated_fixture(path: Path) -> Iterator[SingleWriter]:
    with _seated(path) as writer:
        yield writer


def _places(path: Path) -> dict[str, Place]:
    with SagaReader.open(path) as saga:
        return {each.record.id: each.record for each in saga.find(Place)}


def _words(path: Path) -> list[str]:
    with SagaReader.open(path) as saga:
        return [entry.words for entry in saga.diary()]


def _of(actor: Actor, place_id: str, version: int = 1) -> dict[str, Any]:
    read = RecordsRead({place_id: version})
    return {"actor": actor, "read": read, "place_id": place_id}


def _edit(actor: Actor, place: Place, version: int = 1, **changed: Any) -> EditPlace:
    """An edit from a form that opened on `place`."""
    said: dict[str, Any] = {
        "name": place.name,
        "parent_id": place.parent_id,
        "leaves": place.parent_id,
        "relation": place.relation,
        "auras": place.auras,
        "mundane": place.mundane,
    }
    return EditPlace(**_of(actor, place.id, version), **{**said, **changed})


def _changes(actor: Actor, place_id: str, version: int = 1) -> dict[str, Command]:
    """Each of the Commands that changes a Place that is there."""
    of = _of(actor, place_id, version)
    return {
        "edit": EditPlace(**of, name=" Old\n Oak ", auras=(MAGIC,)),
        "delete": DeletePlace(**of),
        "reveal": RevealPlace(**of),
        "hide": HidePlace(**of),
    }


def _apply(writer: SingleWriter, asked: Command | UndoAdvance) -> Applied:
    done = writer.submit(asked).result(10)
    assert isinstance(done, Applied), done
    return done


@pytest.mark.parametrize(
    ("actor", "runs", "expected"),
    [
        (SG_SEAT, "", "applied"),
        (SG_SEAT, "sg", "applied"),
        (SG_SEAT, "other", "not permitted"),
        (Desk(), "", "applied"),
        (Desk(), "sg", "not permitted"),
        (ANA_SEAT, "", "not permitted"),
        (ANA_SEAT, "ana", "not permitted"),
        (Seat("stranger"), "", "revoked"),
    ],
)
def test_a_storyguide_adds_a_place_closed_to_the_players(
    seated: SingleWriter,
    path: Path,
    actor: Actor,
    runs: str,
    expected: Literal["applied"] | RefusedFor,
):
    asked = AddPlace(
        actor=actor,
        name=" The\n Dell ",
        parent_id="open",
        relation="regio",
        auras=(FAERIE, MAGIC),
        storyguide_id=runs,
    )
    if expected != "applied":
        assert_refused_unchanged(seated, path, asked, reason=expected)
        return
    made = _apply(seated, asked).created_id
    assert made
    assert _places(path)[made] == Place(
        id=made,
        name="The Dell",
        parent_id="open",
        relation="regio",
        auras=(FAERIE, MAGIC),
        storyguide_id=runs,
    )
    assert _words(path) == ["The Place The Dell was added."]


@pytest.mark.parametrize(
    ("actor", "place_id", "expected"),
    [
        (SG_SEAT, "hidden", "applied"),
        (SG_SEAT, "shared", "applied"),
        (Desk(), "shared", "applied"),
        # Read by all, and changed only by who runs it.
        (OTHER_SEAT, "open", "not permitted"),
        (ANA_SEAT, "open", "not permitted"),
        # Hidden, absent and no Place, answered alike.
        (OTHER_SEAT, "hidden", "not permitted"),
        (Desk(), "hidden", "not permitted"),
        (ANA_SEAT, "shared", "not permitted"),
        (SG_SEAT, "absent", "not permitted"),
        (SG_SEAT, "cov", "not permitted"),
    ],
)
def test_only_a_storyguide_who_runs_a_place_changes_it(
    seated: SingleWriter,
    path: Path,
    actor: Actor,
    place_id: str,
    expected: Literal["applied"] | RefusedFor,
):
    if expected != "applied":
        absent = _changes(actor, "nowhere")
        for name, asked in _changes(actor, place_id).items():
            refused = assert_refused_unchanged(seated, path, asked, reason=expected)
            assert refused == assert_refused_unchanged(seated, path, absent[name])
        return
    before = _places(path)[place_id]
    edited = replace(before, name="Old Oak", auras=(MAGIC,))
    for version, (name, then) in enumerate(
        (
            ("reveal", replace(before, known=True)),
            # An edit leaves it Revealed.
            ("edit", replace(edited, known=True)),
            ("hide", edited),
            ("delete", None),
        ),
        1,
    ):
        _apply(seated, _changes(actor, place_id, version)[name])
        assert _places(path).get(place_id) == then
    revealed, changed, *rest = _words(path)
    assert revealed == f"The Place {before.name} was Revealed."
    assert changed.startswith(
        f"The Place {before.name} was changed, and is called Old Oak."
    )
    assert rest == ["The Place Old Oak was hidden.", "The Place Old Oak was deleted."]


def test_a_change_out_of_date_already_made_or_reading_more_is_refused(
    seated: SingleWriter, path: Path
):
    for asked in _changes(SG_SEAT, "shared").values():
        for read in ({}, {"open": 1}, {"shared": 1, "hidden": 1}):
            wider = replace(asked, read=RecordsRead(read))
            assert_refused_unchanged(seated, path, wider, reason="invalid")
    for asked, words in (
        (_changes(SG_SEAT, "shared")["hide"], "already hidden"),
        (_changes(SG_SEAT, "open")["reveal"], "already Revealed"),
    ):
        assert_refused_unchanged(seated, path, asked, reason="invalid", match=words)
    _apply(seated, _changes(SG_SEAT, "shared")["edit"])
    for asked in _changes(SG_SEAT, "shared").values():
        assert_refused_unchanged(seated, path, asked, reason="stale")


@pytest.mark.parametrize("actor", [SG_SEAT, Desk(), ANA_SEAT])
def test_no_plain_edit_makes_or_changes_a_place(
    seated: SingleWriter, path: Path, actor: Actor
):
    new = replace(SHARED, id="", name="Forged", known=True)
    read = RecordsRead({"shared": 1})
    for asked in (
        Create(actor=actor, read=RecordsRead({}), record=new, words="Made."),
        Put(actor=actor, read=read, record=replace(SHARED, known=True), words="x"),
    ):
        assert_refused_unchanged(seated, path, asked, reason="not permitted")


def test_an_add_or_an_edit_to_what_no_place_may_be_is_refused(
    seated: SingleWriter, path: Path
):
    cases: tuple[tuple[dict[str, Any], str], ...] = (
        ({"name": " \n "}, "must not be empty"),
        ({"name": "x" * 201}, "too long"),
        ({"auras": (MAGIC, MAGIC)}, "duplicate"),
        ({"mundane": True, "auras": (MAGIC,)}, "A mundane Place has no auras."),
        ({"relation": "regio", "auras": ()}, "A regio needs an aura of its own."),
    )
    add = AddPlace(actor=SG_SEAT, name="Dell")
    for wrong, words in cases:
        for asked in (
            replace(add, **wrong),
            _edit(SG_SEAT, SHARED, **wrong),
        ):
            assert_refused_unchanged(seated, path, asked, reason="invalid", match=words)


def test_a_place_goes_inside_only_one_the_asker_can_read(
    seated: SingleWriter, path: Path
):
    said = set[str]()
    # Hidden, absent and no Place, answered alike.
    for parent in ("hidden", "absent", "cov"):
        for asked in (
            AddPlace(actor=OTHER_SEAT, name="Dell", parent_id=parent),
            _edit(OTHER_SEAT, SHARED, parent_id=parent),
        ):
            said.add(assert_refused_unchanged(seated, path, asked).words)
    assert said == {"There is no such Place to put it inside."}

    inside = replace(SHARED, parent_id="hidden")
    _apply(seated, _edit(SG_SEAT, SHARED, parent_id="hidden"))
    looped = _edit(SG_SEAT, HIDDEN, parent_id="shared")
    refused = assert_refused_unchanged(seated, path, looped, reason="invalid")
    assert refused.words == "A Place can't be inside itself."
    _apply(seated, _edit(SG_SEAT, inside, 2, parent_id=None))
    assert _places(path)["shared"] == SHARED


def test_an_editor_never_leaves_a_parent_they_werent_shown(
    tmp_path: Path,
):
    cellar = Place(id="cellar", name="Cellar", parent_id="hidden")
    path = new_saga(tmp_path, HIDDEN, OPEN, cellar)
    shown = replace(cellar, parent_id=None)
    with _seated(path) as seated:
        # Naming the parent they can't read gets no other answer.
        for version, leaves in enumerate((None, "hidden", "absent"), 1):
            asked = _edit(OTHER_SEAT, shown, version, leaves=leaves)
            _apply(seated, asked)
            assert _places(path)["cellar"] == cellar
        _apply(seated, RevealPlace(**_of(SG_SEAT, "hidden")))
        for parent in (None, "open"):
            asked = _edit(OTHER_SEAT, shown, 4, parent_id=parent)
            refused = assert_refused_unchanged(seated, path, asked, reason="invalid")
            assert "has changed since it was read" in refused.words
        _apply(seated, _edit(OTHER_SEAT, cellar, 4, parent_id="open"))
        assert _places(path)["cellar"].parent_id == "open"


def test_a_seat_is_never_told_which_record_is_damaged(tmp_path: Path):
    """Whether the damage is met where the asker names the Place, where theirs
    is inside it, in a roll or in a question about one."""
    cellar = Place(id="cellar", name="Cellar", parent_id="hidden")
    otto = Character(id="otto", name="Otto", storyguide_id="other")
    path = new_saga(
        tmp_path, HIDDEN, OPEN, cellar, otto, Character(id="anna", name="Anna")
    )
    damage_record(path, "place", "hidden")

    def asks(
        actor: Actor, saga: SagaReader, roller: str
    ) -> tuple[Command | Callable[[], object], ...]:
        roll = RollAbility(
            actor=actor,
            read=RecordsRead({roller: 1}),
            character_id=roller,
            characteristic="perception",
            place=AtPlace("hidden"),
            mode="stress",
        )
        return (
            AddPlace(actor=actor, name="Dell", parent_id="hidden"),
            _edit(actor, replace(cellar, parent_id=None), parent_id="open"),
            roll,
            lambda: seated.base_botch_dice(roll, saga),
        )

    with _seated(path) as seated, SagaReader.open(path) as saga:
        for asked in asks(OTHER_SEAT, saga, "otto"):
            refused = assert_refused_unchanged(
                seated, path, asked, reason="invalid", snapshot=damaged_saga_snapshot
            )
            assert refused.words == (
                "Nothing was changed or lost. Something in the saga is damaged, and "
                "only the host can see what."
            )
        for asked in asks(Desk(), saga, "anna"):
            named = "place 'hidden' in the saga is damaged"
            assert_refused_unchanged(
                seated, path, asked, match=named, snapshot=damaged_saga_snapshot
            )


@pytest.mark.parametrize("gone_from", [("place",), ("place", "record")])
def test_a_seat_is_never_told_of_a_hidden_record_the_saga_has_lost(
    tmp_path: Path, gone_from: tuple[str, ...]
):
    cellar = Place(id="cellar", name="Cellar", parent_id="hidden", known=True)
    otto = Character(id="otto", name="Otto", storyguide_id="other")
    anna = Character(id="anna", name="Anna")
    path = new_saga(tmp_path, HIDDEN, cellar, otto, anna)
    for table in gone_from:
        damage_saga(path, f"DELETE FROM {table} WHERE id = 'hidden'")

    def roll(actor: Seat | Desk, roller: str) -> RollAbility:
        return RollAbility(
            actor=actor,
            read=RecordsRead({roller: 1}),
            character_id=roller,
            characteristic="perception",
            place=AtPlace("cellar"),
            mode="stress",
        )

    with _seated(path) as seated:
        refused = assert_refused_unchanged(
            seated, path, roll(OTHER_SEAT, "otto"), reason="invalid"
        )
        assert refused.words == (
            "Nothing was changed or lost. Something in the saga is damaged, and "
            "only the host can see what."
        )
        assert_refused_unchanged(seated, path, roll(Desk(), "anna"), match="'hidden'")


def test_an_aura_is_rated_only_for_a_day_there_is(tmp_path: Path):
    def rated(aura: Aura, **day: Any) -> Aura:
        return replace(aura, day_ratings=(DayRating(rating=5, **day),))

    gone = Place(
        id="old",
        name="Old",
        auras=(
            rated(MAGIC, entry_id="deleted"),
            rated(FAERIE, event="gone:feast"),
        ),
    )
    closed = replace(FEAST, id="closed", storyguide_id="sg")
    path = new_saga(tmp_path, SHARED, HIDDEN, gone, FEAST, SG_FEAST, closed)
    pack = made_up_pack(
        tmp_path / "pack",
        {
            "id": "fair",
            "name": "Fair",
            "kind": "event",
            "recurs": "yearly",
            "day_kind": "holy_day",
            "month": 6,
            "day": 24,
        },
        {
            "id": "brawl",
            "name": "Brawl",
            "kind": "ability",
            "type": "general",
            "needs_experience": False,
            "specialties": ["fists"],
            "text": "Fighting unarmed.",
        },
    )
    entry, named = "There is no such Calendar entry.", "The catalog has no such event"
    with writer_on(path, catalog=pack) as seated:
        seated.admit("sg", "storyguide")
        seated.admit("other", "storyguide")
        for actor, place, day, words in (
            # Hidden from the asker, absent, no Calendar entry and, though
            # they can read it, one storyguide's own.
            (OTHER_SEAT, SHARED, {"entry_id": "closed"}, entry),
            (SG_SEAT, SHARED, {"entry_id": "closed"}, entry),
            (SG_SEAT, SHARED, {"entry_id": "absent"}, entry),
            (SG_SEAT, SHARED, {"entry_id": "hidden"}, entry),
            (OTHER_SEAT, SHARED, {"entry_id": "sg-feast"}, entry),
            (SG_SEAT, SHARED, {"event": "gone:feast"}, named),
            (SG_SEAT, SHARED, {"event": "gone"}, named),
            (SG_SEAT, SHARED, {"event": "brawl"}, named),
        ):
            asked = _edit(actor, place, auras=(rated(MAGIC, **day),))
            assert_refused_unchanged(seated, path, asked, reason="invalid", match=words)
            add = AddPlace(actor=actor, name="Dell", auras=(rated(MAGIC, **day),))
            assert_refused_unchanged(seated, path, add, reason="invalid", match=words)
        for version, (place, day) in enumerate(
            (
                (SHARED, {"day_kind": "night"}),
                (SHARED, {"entry_id": "feast"}),
                (SHARED, {"event": "fair"}),
            ),
            1,
        ):
            _apply(seated, _edit(SG_SEAT, place, version, auras=(rated(MAGIC, **day),)))
        _apply(seated, _edit(SG_SEAT, HIDDEN, auras=(rated(MAGIC, entry_id="closed"),)))
        # A day that is gone stays on the aura that had it, and goes on no other.
        _apply(seated, _edit(SG_SEAT, gone, name="Older"))
        for swapped in ({"event": "gone:feast"}, {"entry_id": "deleted"}):
            spread = (rated(DIVINE, **swapped), *gone.auras)
            asked = _edit(SG_SEAT, gone, 6, auras=spread)
            assert_refused_unchanged(seated, path, asked, reason="invalid")


NIGHT = DayRating(rating=5, day_kind="night")


@pytest.mark.parametrize(
    ("known", "was", "now", "said"),
    [
        (
            True,
            (MAGIC,),
            (replace(MAGIC, rating=5),),
            "Its Magic aura went from 3 to 5.",
        ),
        (True, (MAGIC,), (MAGIC, FAERIE), "It gained a Faerie aura of 2."),
        (True, (DIVINE,), (), "It lost its Divine aura of 4."),
        (
            True,
            (MAGIC,),
            (FAERIE, replace(SECRET, known=True)),
            "It lost its Magic aura of 3. It gained a Faerie aura of 2. "
            "It gained an Infernal aura of 2.",
        ),
        (
            True,
            (MAGIC, FAERIE),
            (FAERIE, MAGIC),
            "Its auras are now in the order Faerie, Magic.",
        ),
        (
            True,
            (MAGIC, FAERIE),
            (FAERIE, DIVINE, replace(MAGIC, rating=5)),
            "Its Magic aura went from 3 to 5. It gained a Divine aura of 4. "
            "Its auras are now in the order Faerie, Divine, Magic.",
        ),
        # Those left are in the order they were.
        (
            True,
            (MAGIC, DIVINE, FAERIE),
            (MAGIC, FAERIE),
            "It lost its Divine aura of 4.",
        ),
        (True, (MAGIC,), (FAERIE, MAGIC), "It gained a Faerie aura of 2."),
        # Some or all of it is what the players don't know.
        (False, (MAGIC, FAERIE), (FAERIE, MAGIC), ""),
        (True, (MAGIC, SECRET), (SECRET, MAGIC), ""),
        (True, (MAGIC, FAERIE, SECRET), (FAERIE, MAGIC, SECRET), ""),
        (True, (MAGIC, SECRET), (SECRET, replace(MAGIC, rating=5)), ""),
        (False, (MAGIC,), (replace(MAGIC, rating=5),), ""),
        (True, (MAGIC,), (replace(MAGIC, rating=5), SECRET), ""),
        (True, (MAGIC, SECRET), (replace(MAGIC, rating=5),), ""),
        (True, (SECRET,), (replace(SECRET, rating=5),), ""),
        (True, (MAGIC,), (replace(MAGIC, known=False),), ""),
        (True, (SECRET,), (replace(SECRET, known=True),), ""),
        (True, (MAGIC,), (replace(MAGIC, rating=5, day_ratings=(NIGHT,)),), ""),
        (True, (), (replace(MAGIC, rating=0, day_ratings=(NIGHT,)),), ""),
        (True, (), (replace(MAGIC, day_ratings=(NIGHT,)),), ""),
        # What stays unknown isn't mentioned, and doesn't stop the rest.
        (
            True,
            (SECRET, MAGIC),
            (SECRET, replace(MAGIC, rating=5)),
            "Its Magic aura went from 3 to 5.",
        ),
    ],
)
def test_the_diary_names_an_aura_only_when_players_know_all_that_changed(
    tmp_path: Path,
    known: bool,
    was: tuple[Aura, ...],
    now: tuple[Aura, ...],
    said: str,
):
    place = Place(id="oak", name="Oak", known=known, auras=was)
    path = new_saga(tmp_path, place)
    with _seated(path) as seated:
        _apply(seated, _edit(SG_SEAT, place, auras=now))
    assert _places(path)["oak"].auras == now
    assert _words(path) == [f"The Place Oak was changed. {said}".strip()]


def test_an_add_or_an_edit_says_whether_the_players_know(
    seated: SingleWriter, path: Path
):
    made = _apply(seated, AddPlace(actor=SG_SEAT, name="Dell", known=True)).created_id
    assert made
    dell = _places(path)[made]
    assert dell.known

    def edit(**changed: Any) -> None:
        with SagaReader.open(path) as reader:
            version = reader.get(Place, made).version
        _apply(seated, _edit(SG_SEAT, dell, version, **changed))

    # What the players learn of the auras they didn't see change isn't told.
    edit(known=False, auras=(MAGIC,))
    edit(known=True, auras=(FAERIE,))
    edit(name="The Dell")
    assert _places(path)[made] == replace(dell, name="The Dell")
    assert _words(path) == [
        "The Place Dell was added.",
        "The Place Dell was changed. It was hidden.",
        "The Place Dell was changed. It was Revealed.",
        "The Place Dell was changed, and is called The Dell. "
        "It lost its Faerie aura of 2.",
    ]


def test_a_place_something_stands_on_or_is_inside_isnt_deleted(tmp_path: Path):
    ground = Place(id="ground", name="Durenmar")
    held: tuple[Record, ...] = (
        Covenant(id="cov", name="Durenmar", place_id="ground"),
        Place(id="cellar", name="Cellar", parent_id="ground"),
    )
    closed = tuple(replace(each, storyguide_id="sg") for each in held)
    home, cellar = "the covenant Durenmar stands on it", "the Place Cellar is inside it"
    unseen = "something you can't see stands on it or is inside it"
    for number, (holding, actor, why) in enumerate(
        (
            (held, OTHER_SEAT, f"{home}, and {cellar}"),
            (held[:1], OTHER_SEAT, home),
            (held[1:], OTHER_SEAT, cellar),
            (closed, SG_SEAT, f"{home}, and {cellar}"),
            # However many there are, and whichever they are.
            (closed, OTHER_SEAT, unseen),
            (closed[:1], OTHER_SEAT, unseen),
            (closed[1:], OTHER_SEAT, unseen),
            ((held[0], closed[1]), OTHER_SEAT, f"{home}, and {unseen}"),
        )
    ):
        folder = tmp_path / str(number)
        folder.mkdir()
        path = new_saga(folder, ground, *holding)
        with _seated(path) as seated:
            asked = DeletePlace(**_of(actor, "ground"))
            refused = assert_refused_unchanged(seated, path, asked, reason="invalid")
        assert refused.words == f"Durenmar can't be deleted: {why}."


@pytest.mark.parametrize(("known", "runs"), [(True, ""), (False, "sg")])
def test_a_new_covenant_stands_on_a_place_of_its_own(
    seated: SingleWriter, path: Path, known: bool, runs: str
):
    before = _places(path)
    new = Covenant(id="", name=" Val-\nNegra ", known=known, storyguide_id=runs)
    # Which Place it stands on isn't the asker's to say.
    for asked in (new, replace(new, place_id="shared")):
        made = _apply(seated, Create(actor=SG_SEAT, record=asked, words="Founded."))
        with SagaReader.open(path) as saga:
            covenant = saga.get(Covenant, str(made.created_id)).record
            assert [entry.about for entry in saga.diary()][-1] == {covenant.id}
        after = _places(path)
        (added,) = after.keys() - before.keys()
        assert covenant == replace(new, id=covenant.id, place_id=added)
        assert after[added] == Place(
            id=added, name="Val- Negra", known=known, storyguide_id=runs
        )
        before = after
    assert_refused_unchanged(
        seated, path, Create(actor=SG_SEAT, record=replace(new, id="own"), words="x")
    )


def test_no_edit_of_a_covenant_moves_it(seated: SingleWriter, path: Path):
    for version, place_id in enumerate((None, "open", "absent"), 1):
        asked = Put(
            actor=SG_SEAT,
            read=RecordsRead({"cov": version}),
            record=replace(HOME, name=f"Home {version}", place_id=place_id),
            words="Renamed.",
        )
        _apply(seated, asked)
        with SagaReader.open(path) as saga:
            kept = saga.get(Covenant, "cov").record
        assert kept == replace(HOME, name=f"Home {version}")


@pytest.mark.parametrize(
    ("runs", "ground_runs", "given", "then"),
    [
        ("sg", "sg", "other", "other"),
        ("sg", "sg", "", ""),
        ("", "", "sg", "sg"),
        # Another's Place isn't the asker's to hand on.
        ("sg", "other", "", "other"),
        ("sg", "", "other", ""),
    ],
)
def test_a_covenant_handed_on_takes_its_place_with_it(
    tmp_path: Path, runs: str, ground_runs: str, given: str, then: str
):
    ground = replace(GROUND, auras=(MAGIC,), storyguide_id=ground_runs)
    home = replace(HOME, storyguide_id=runs)
    path = new_saga(tmp_path, ground, home)
    with _seated(path) as seated:
        handed = replace(home, storyguide_id=given)
        read = RecordsRead({"cov": 1})
        asked = Put(actor=SG_SEAT, read=read, record=handed, words="Handed on.")
        _apply(seated, asked)
    assert _places(path) == {"ground": replace(ground, storyguide_id=then)}
    with SagaReader.open(path) as saga:
        assert saga.get(Covenant, "cov").record == handed
        assert [entry.about for entry in saga.diary()] == [{"cov"}]


def test_only_who_runs_a_place_reads_its_diary_lines(seated: SingleWriter, path: Path):
    for asked, lines in (
        (AddPlace(actor=SG_SEAT, name="Dell", storyguide_id="sg"), 1),
        # Naming what another runs keeps no line from who runs this Place.
        (_edit(SG_SEAT, HIDDEN, parent_id="others", name="RENAMED"), 2),
        (RevealPlace(**_of(SG_SEAT, "hidden", 3)), 3),
        (HidePlace(**_of(SG_SEAT, "hidden", 4)), 4),
        # Only the line of the one added is left.
        (DeletePlace(**_of(SG_SEAT, "hidden", 5)), 1),
    ):
        _apply(seated, asked)
        with SagaReader.open(path) as saga:
            read = {
                viewer: len(seat_view(saga, viewer).diary)
                for viewer in (SG, OTHER_SG, DESKTOP, ANA)
            }
        assert read == {SG: lines, OTHER_SG: 0, DESKTOP: 0, ANA: 0}


def test_undo_advance_gives_back_what_was_deleted_changed_and_added(
    seated: SingleWriter, path: Path
):
    before = _places(path)
    with SagaReader.open(path) as saga:
        read = WholeSaga(saga.change_counter)
    _apply(seated, AdvanceSeason(actor=Desk(), read=read))
    for asked in (
        _changes(SG_SEAT, "hidden")["delete"],
        _changes(SG_SEAT, "shared")["reveal"],
        AddPlace(actor=SG_SEAT, name="Dell"),
    ):
        _apply(seated, asked)
    assert _places(path) != before
    warned = seated.submit(UndoAdvance(actor=Desk())).result(10)
    assert isinstance(warned, NeedsConfirmation)
    _apply(seated, UndoAdvance(actor=Desk(), confirm_at=warned.change_counter))
    assert _places(path) == before
    # What was read before the undo is out of date after it.
    for place_id, version in (("hidden", 1), ("shared", 1), ("shared", 2)):
        for asked in _changes(SG_SEAT, place_id, version).values():
            assert_refused_unchanged(seated, path, asked, reason="stale")


AURA: dict[str, Any] = {"realm": "magic", "rating": 3}
NIGHTLY: dict[str, Any] = {"rating": 5, "day_kind": "night"}
FAIR_DAY: dict[str, Any] = {"rating": 6, "event": "practice:fair"}
ADDED: dict[str, Any] = {
    "type": "add_place",
    "name": "Dell",
    "auras": [{**AURA, "day_ratings": [NIGHTLY]}],
    "known": True,
    "storyguide_id": "sg",
}
EDITED: dict[str, Any] = {
    "type": "edit_place",
    "name": "Old Dell",
    "auras": [{**AURA, "known": False}],
    "place_id": "p",
    "read": {"p": 1},
}
RATED: dict[str, Any] = {**EDITED, "auras": [{**AURA, "day_ratings": [FAIR_DAY]}]}


@pytest.mark.parametrize(
    ("message", "wrong"),
    [
        (ADDED, {"name": " \n "}),
        (ADDED, {"name": "x" * 201}),
        (ADDED, {"known": "yes"}),
        (ADDED, {"id": "mine"}),
        (ADDED, {"read": {}}),
        (ADDED, {"leaves": "p"}),
        (ADDED, {"parent_id": "../p"}),
        (ADDED, {"relation": "beside"}),
        (ADDED, {"mundane": "yes"}),
        (ADDED, {"auras": [{**AURA, "rating": 11}]}),
        (ADDED, {"auras": [{**AURA, "rating": 0}]}),
        (ADDED, {"auras": [{**AURA, "rating": True}]}),
        (ADDED, {"auras": [{**AURA, "realm": "mundane"}]}),
        (ADDED, {"auras": [{**AURA, "strength": 1}]}),
        (ADDED, {"auras": [AURA] * 5}),
        (ADDED, {"auras": [{**AURA, "day_ratings": [{"rating": 1}]}]}),
        (ADDED, {"auras": [{**AURA, "day_ratings": [{**NIGHTLY, "x": 1}]}]}),
        (RATED, {"auras": [{**AURA, "day_ratings": [{**FAIR_DAY, "event": "../e"}]}]}),
        (RATED, {"auras": [{**AURA, "day_ratings": [{**FAIR_DAY, **NIGHTLY}]}]}),
        (
            RATED,
            {"auras": [{**AURA, "day_ratings": [{"rating": 5, "named_day": "e"}]}]},
        ),
        (EDITED, {"storyguide_id": ""}),
        (EDITED, {"known": "yes"}),
        (EDITED, {"place_id": "../p"}),
        (EDITED, {"leaves": "../p"}),
    ],
)
def test_wire_decoder_refuses_a_place_no_saga_could_hold(
    message: dict[str, Any], wrong: dict[str, Any]
):
    whole = {**message, "request_id": "r", "as_role": "storyguide"}
    assert decode_client_message(json.dumps(whole).encode()).type == message["type"]
    with pytest.raises(WireProtocolError) as caught:
        decode_client_message(json.dumps({**whole, **wrong}).encode())
    assert caught.value.code == "malformed"


async def test_a_storyguides_seat_runs_all_five_over_the_wire_and_a_player_none(
    host: RemoteHost,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(host, "_create_limiter", RateLimiter(2, 60))
    sg_ch, sg_pipe, _ = await join_and_sign_in(host, identity.pin, "sg", "storyguide")
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")

    async def ask(message: dict[str, Any], *, player: bool = False) -> dict[str, Any]:
        role = "player" if player else "storyguide"
        channel = ana_ch if player else sg_ch
        await send_json(channel, {"request_id": "r", "as_role": role, **message})
        # A player is pushed a view only when what they may see changes.
        return await (recv_json if player else recv_answer)(channel)

    async def refused(message: dict[str, Any], *, player: bool) -> dict[str, Any]:
        before = saga_snapshot(saga_path)
        answer = await ask(message, player=player)
        assert saga_snapshot(saga_path) == before
        return answer

    def places_in(message: dict[str, Any], kind: str) -> tuple[Place, ...]:
        assert message["type"] == kind
        return parse_remote_view(message["view"]).records_of(Place)

    async def ana_reads() -> tuple[Place, ...]:
        await send_json(ana_ch, {"type": "get_view", "request_id": "v"})
        return places_in(await recv_json(ana_ch), "view")

    # Of the two new records a seat may make in a while here, a covenant and its
    # Place are one, and a Place added is the other.
    fields = {"name": "Val-Negra", "storyguide_id": "sg"}
    covenant = {"type": "create", "kind": "covenant", "fields": fields, "words": "x"}
    assert (await ask(covenant))["status"] == "applied"
    before = _places(saga_path)
    assert [each.name for each in before.values()] == ["Val-Negra"]
    assert (await refused(ADDED, player=True))["reason"] == "not permitted"
    assert (await ask(ADDED))["status"] == "applied"
    assert [
        each.name for each in places_in(await recv_json(ana_ch), "view_update")
    ] == ["Dell"]
    assert (await refused(ADDED, player=False))["code"] == "rate_limited"
    (made,) = _places(saga_path).keys() - before.keys()
    added = _places(saga_path)[made]
    night = DayRating(rating=5, day_kind="night")
    assert added == Place(
        id=made,
        name="Dell",
        known=True,
        auras=(replace(MAGIC, day_ratings=(night,)),),
        storyguide_id="sg",
    )
    with SagaReader.open(saga_path) as saga:
        version = saga.get(Place, made).version

    def of(kind: str, changes: int) -> dict[str, Any]:
        read = {made: version + changes}
        return {"type": kind, "place_id": made, "read": read}

    edited = {**EDITED, **of("edit_place", 0), "known": False}
    hidden_aura = replace(MAGIC, known=False)
    after = replace(added, name="Old Dell", auras=(hidden_aura,))
    for asked, known in (
        (edited, False),
        (of("reveal_place", 1), True),
        (of("hide_place", 2), False),
    ):
        assert (await refused(asked, player=True))["reason"] == "not permitted"
        assert (await ask(asked))["status"] == "applied"
        assert _places(saga_path)[made] == replace(after, known=known)
        # A player's view says neither who runs it nor that an aura is hidden.
        shown = (Place(id=made, name="Old Dell"),) if known else ()
        assert places_in(await recv_json(ana_ch), "view_update") == shown
        assert await ana_reads() == shown
    deleted = of("delete_place", 3)
    assert (await refused(deleted, player=True))["reason"] == "not permitted"
    assert (await ask(deleted))["status"] == "applied"
    assert _places(saga_path) == before
    for pipe in (sg_pipe, ana_pipe):
        pipe.close_peer()
