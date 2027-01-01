"""The saga's Places at the port: what each viewer may read of one and of its
auras today, and the forms that make, change and delete one.

Auras are from *Ars Magica Fifth Edition: Definitive Edition*, printed pages
409-410 and 418-419."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import new_saga, writer_on

from armarius.catalog import load_definitive_edition
from armarius.commands import AddPlace, Applied, Seat, auras_today
from armarius.port import (
    ActForm,
    Answer,
    DeletePlaceForm,
    EditPlaceForm,
    FormRequest,
    NewPlaceForm,
    PlacesView,
    Question,
    Ticked,
    saga_view,
)
from armarius.records import (
    Aura,
    AuraChange,
    CalendarEntry,
    Covenant,
    DayRating,
    Place,
    Record,
    Recurrence,
    SagaDate,
    SagaInfo,
)
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader, SagaStore

CATALOG = load_definitive_edition()
SG, OTHER_SG = Viewer("sg", "storyguide"), Viewer("other", "storyguide")
ANA = Viewer("ana", "player")
#: Midsummer's Day, a Wednesday.
FEAST_DAY = SagaInfo(name="Matrix", date=SagaDate(year=1220, month=6, day=24))
FEAST = CalendarEntry(
    id="feast",
    name="Old Feast Day",
    recurrence=Recurrence(recurs="yearly", month=6, day=24),
    day_kind="neither",
)
SG_FEAST = replace(FEAST, id="sg-feast", name="CLOSED-DAY", storyguide_id="sg")

DIVINE = Aura(realm="divine", rating=2)
FAERIE = Aura(
    realm="faerie",
    rating=0,
    day_ratings=(DayRating(rating=4, entry_id="feast"),),
)
MAGIC = Aura(realm="magic", rating=3)
SECRET = Aura(realm="infernal", rating=5, known=False)
WOOD = Place(id="wood", name="Schwarzwald", known=True, auras=(MAGIC,))
MOUND = Place(
    id="mound",
    name="The old mound",
    known=True,
    parent_id="wood",
    relation="regio",
    auras=(DIVINE, FAERIE),
)
KEEP = Place(id="keep", name="Keep", known=True, parent_id="mound")
MARKET = Place(id="market", name="market", mundane=True)
FENGHELD = Covenant(id="cov", name="Fengheld", known=True, place_id="mound")


def _saga(tmp_path: Path, *records: Record) -> Path:
    return new_saga(tmp_path, *records, info=FEAST_DAY)


def _places(path: Path, viewer: Viewer) -> PlacesView | None:
    with SagaReader.open(path) as reader:
        return saga_view(reader, viewer, CATALOG).places


def _said(view: PlacesView | None, place_id: str) -> tuple[Any, ...]:
    """A Place's cells, the line under its name, and what is said of it."""
    assert view is not None
    [entry] = [each for each in view.listed.entries if each.key == place_id]
    assert entry.details is not None
    facts = [(each.label, each.value) for each in entry.details.facts]
    return entry.cells, entry.details.subtitle, facts


def test_whoever_runs_the_places_reads_what_holds_sway_and_why(tmp_path: Path) -> None:
    path = _saga(tmp_path, WOOD, MOUND, KEEP, MARKET, FENGHELD, FEAST)
    view = _places(path, DESKTOP)
    assert view is not None
    assert view.listed.columns == ("Place", "Usual aura", "Aura today")
    # Each comes under the one it is inside, and by name there.
    assert [each.cells for each in view.listed.entries] == [
        ("market", "Mundane", "Mundane"),
        ("Schwarzwald", "Magic 3", "Magic 3"),
        ("The old mound (regio)", "Divine 2", "Faerie 4"),
        # With no aura of its own, it has the mound's.
        ("Keep", "Divine 2", "Faerie 4"),
    ]
    assert view.depths == (0, 0, 1, 2)
    assert _said(view, "mound")[1:] == (
        "Regio inside Schwarzwald",
        [
            ("Holds sway today", "Faerie 4"),
            ("Why", "Its own rating on Old Feast Day"),
            ("Other aura", "Divine 2, players know"),
            ("Usual", "Divine 2; Faerie 0, players don't know"),
            ("Stands here", "Fengheld, Keep"),
        ],
    )
    assert ("From", "The old mound") in _said(view, "keep")[2]
    assert _said(view, "market")[1:] == (
        "",
        [("Holds sway today", "Mundane"), ("Stands here", "—")],
    )
    assert [act.label for act in view.listed.acts] == ["New Place"]
    assert {tuple(act.label for act in each.acts) for each in view.listed.entries} == {
        ("Edit Place", "Delete")
    }


def test_a_player_reads_a_place_with_a_hidden_aura_as_one_with_none(
    tmp_path: Path,
) -> None:
    """The players' own auras alone, at today's rating, whatever else is there."""
    hidden = Place(id="hidden", name="HIDDEN-PLACE", auras=(SECRET,))
    closed = (DayRating(rating=6, entry_id="sg-feast"),)
    gone = replace(DIVINE, day_ratings=(DayRating(rating=0, entry_id="feast"),))
    inside = replace(
        KEEP,
        id="inside",
        parent_id="hidden",
        auras=(replace(MAGIC, day_ratings=closed), gone, SECRET),
    )
    bare = replace(KEEP, id="bare", name="Bare", auras=(SECRET,))
    path = _saga(tmp_path, WOOD, MOUND, KEEP, hidden, inside, bare, MARKET)
    with SagaStore.open(path) as store, store.write() as change:
        for each in (FEAST, SG_FEAST):
            change.put(each)
    view = _places(path, ANA)
    assert view is not None
    assert view.listed.columns == ("Place", "Aura today")
    nothing = [("Aura today", "—")]
    assert _said(view, "bare")[2] == _said(view, "keep")[2] == nothing
    assert _said(view, "inside") == (
        ("Keep", "Magic 6; Divine 0"),
        "",
        [("Aura today", "Magic 6; Divine 0")],
    )
    with SagaReader.open(path) as reader:
        told = auras_today(reader, CATALOG, ANA)["inside"].auras
    assert [(each.because_of, each.given_by) for each in told] == [((), ())] * 2
    assert _said(view, "mound") == (
        ("The old mound (regio)", "Divine 2"),
        "Regio inside Schwarzwald",
        [("Aura today", "Divine 2")],
    )
    assert not view.listed.acts
    assert not any(each.acts for each in view.listed.entries)
    assert not any(
        word in repr(view) for word in ("HIDDEN", "Infernal", "Faerie", "DAY")
    )


def test_a_day_that_takes_the_last_aura_away_is_told_of(tmp_path: Path) -> None:
    gone = replace(MAGIC, day_ratings=(DayRating(rating=0, entry_id="feast"),))
    path = _saga(tmp_path, replace(WOOD, auras=(gone,)), FEAST)
    assert _said(_places(path, SG), "wood")[2][:2] == [
        ("Holds sway today", "Mundane"),
        ("Why", "Magic 0, its own rating on Old Feast Day"),
    ]


def test_the_sagas_changes_move_an_aura_and_say_why(tmp_path: Path) -> None:
    """A Sunday, with a rise that a roll there would have too."""
    own = replace(DIVINE, day_ratings=(DayRating(rating=5, day_kind="sunday"),))
    sunday = replace(
        FEAST_DAY,
        date=SagaDate(year=1220, month=6, day=21),
        aura_changes=(
            AuraChange(realm="magic", day_kind="sunday", amount=-1),
            AuraChange(realm="divine", day_kind="sunday", amount=1),
        ),
    )
    rated = replace(MOUND, auras=(own,))
    path = new_saga(tmp_path, WOOD, rated, info=sunday)
    assert _said(_places(path, SG), "wood")[2][:2] == [
        ("Holds sway today", "Magic 2"),
        ("Why", "Sunday, -1"),
    ]
    # Its own rating for the day is in place of the saga's change.
    assert _said(_places(path, SG), "mound")[2][:2] == [
        ("Holds sway today", "Divine 5"),
        ("Why", "Its own rating on a Sunday"),
    ]
    assert _said(_places(path, ANA), "wood")[2] == [("Aura today", "Magic 2")]


def test_places_inside_one_another_are_listed_however_deep(tmp_path: Path) -> None:
    deep = [
        Place(id=f"p{at}", name=f"P{at}", parent_id=f"p{at - 1}" if at else None)
        for at in range(1200)
    ]
    view = _places(_saga(tmp_path, *deep), DESKTOP)
    assert view is not None
    assert view.depths == tuple(range(1200))


def test_only_who_knows_a_place_has_the_chapter(tmp_path: Path) -> None:
    path = _saga(tmp_path, replace(WOOD, known=False))
    assert _places(path, ANA) is None
    assert _places(path, SG) is not None
    (tmp_path / "bare").mkdir()
    empty = _places(_saga(tmp_path / "bare"), DESKTOP)
    assert empty is not None
    assert empty.listed.empty == "No Places yet. New Place makes the first one."


def test_a_storyguide_isnt_told_of_what_another_keeps(tmp_path: Path) -> None:
    """Neither a Calendar entry that gives a rating, nor the auras of a Place
    that the one they run is inside."""
    rated = Aura(
        realm="magic",
        rating=3,
        day_ratings=(DayRating(rating=6, entry_id="sg-feast"),),
    )
    shared = replace(WOOD, auras=(rated,))
    theirs = replace(WOOD, id="theirs", storyguide_id="sg", auras=(MAGIC, SECRET))
    ours = Place(id="ours", name="Ours", parent_id="theirs")
    path = _saga(tmp_path, shared, theirs, ours, SG_FEAST)
    assert ("Why", "Its own rating on CLOSED-DAY") in _said(_places(path, SG), "wood")[
        2
    ]
    view = _places(path, OTHER_SG)
    assert _said(view, "wood")[2][:2] == [
        ("Holds sway today", "Magic 6"),
        ("Usual", "Magic 3"),
    ]
    assert _said(view, "ours")[0] == ("Ours", "—", "—")
    assert _said(view, "theirs")[0] == ("Schwarzwald", "Magic 3", "Magic 3")
    assert "CLOSED-DAY" not in repr(view)
    assert "Infernal" not in repr(view)


@pytest.mark.parametrize("known", [True, False])
def test_what_another_keeps_changes_nothing_a_storyguide_is_told(
    tmp_path: Path, known: bool
) -> None:
    """The Place theirs is inside, whether or not they know of it."""
    top = replace(WOOD, name="Top")
    between = Place(
        id="between", name="KEPT", known=known, storyguide_id="sg", parent_id="wood"
    )
    ours = Place(id="ours", name="Ours", parent_id="between")
    told: list[tuple[Any, ...]] = []
    for at, kept in enumerate(
        (between, replace(between, auras=(SECRET,)), replace(between, mundane=True))
    ):
        (tmp_path / str(at)).mkdir()
        path = _saga(tmp_path / str(at), top, kept, ours)
        told.append(_said(_places(path, OTHER_SG), "ours"))
        with SagaReader.open(path) as reader:
            assert auras_today(reader, CATALOG, OTHER_SG)["ours"].holder is None
    assert told[0] == told[1] == told[2]
    # Inside none they know of, it is a Place no aura is set for.
    says = "—" if known else "Mundane"
    assert told[0][0] == ("Ours", says, says)


def _ask(
    path: Path, form: ActForm, viewer: Viewer = DESKTOP
) -> FormRequest[Any] | None:
    with SagaReader.open(path) as reader:
        return form.request(reader, viewer, CATALOG)


def _answers(asked: FormRequest[Any], **given: Answer) -> dict[str, Answer]:
    return {each.key: each.now for each in asked.asked(given).questions}


def _auras(asked: FormRequest[Any], **given: Answer) -> Question:
    return {each.key: each for each in asked.asked(given).questions}["auras"]


def _aura(at: int, realm: str, rating: int, *days: tuple[str, int]) -> Ticked:
    said = (
        Ticked(value=str(n), answers=(("day", day), ("rating", strong)))
        for n, (day, strong) in enumerate(days, 1)
    )
    return Ticked(
        value=str(at),
        answers=(
            ("realm", realm),
            ("rating", rating),
            ("known", True),
            ("days", tuple(said)),
        ),
    )


def test_a_place_is_made_and_changed_by_its_form(tmp_path: Path) -> None:
    path = _saga(tmp_path, WOOD, MOUND, KEEP, FENGHELD, FEAST)
    new, edit = _ask(path, NewPlaceForm()), _ask(path, EditPlaceForm(place_id="mound"))
    assert new
    assert edit
    # Nothing it may be put inside is inside it.
    [parent] = [q for q in edit.asked().questions if q.key == "parent"]
    assert [each.label for each in parent.choices] == ["(none)", "Schwarzwald"]
    assert "Stands here: Fengheld, Keep" in _auras(edit).note
    kept = _auras(edit).now
    assert isinstance(kept, tuple)
    nightly = _aura(3, "magic", 1, ("kind:night", 0), ("entry:feast", 7))
    with writer_on(path) as writer:
        for asked, given in (
            (new, {"name": " The  Dell ", "known": True, "auras": (nightly,)}),
            (edit, {"auras": (*kept[::-1], nightly)}),
        ):
            command = asked.command(_answers(asked, **given))
            assert isinstance(writer.submit(command).result(10), Applied)
    with SagaReader.open(path) as reader:
        found = {each.record.name: each.record for each in reader.find(Place)}
    said = Aura(
        realm="magic",
        rating=1,
        day_ratings=(
            DayRating(rating=0, day_kind="night"),
            DayRating(rating=7, entry_id="feast"),
        ),
    )
    dell = found["The Dell"]
    assert dell == Place(id=dell.id, name="The Dell", known=True, auras=(said,))
    assert found["The old mound"] == replace(MOUND, auras=(FAERIE, DIVINE, said))
    # A seat's 1 is equal to True, and is taken as what was asked.
    odd = replace(
        nightly,
        answers=tuple((k, 1 if k == "known" else said) for k, said in nightly.answers),
    )
    made = new.command(_answers(new, name="Dell") | {"auras": (odd,)})
    assert isinstance(made, AddPlace)
    assert made.auras == (said,)


@pytest.mark.parametrize(
    ("given", "problem"),
    [
        ({}, "A Place's name must not be empty."),
        ({"name": "Dell", "relation": "regio"}, "A regio needs an aura of its own."),
        ({"auras": (_aura(1, "", 3),)}, "Realm: choose one."),
        ({"auras": (_aura(1, "magic", 3, ("", 3)),)}, "Day: choose one."),
        # One of each realm, and one rating for each day.
        ({"auras": (_aura(1, "magic", 3), _aura(2, "magic", 4))}, "Realm: choose one."),
        (
            {"auras": (_aura(1, "magic", 3, ("kind:night", 1), ("kind:night", 2)),)},
            "Day: choose one.",
        ),
        ({"auras": (_aura(1, "magic", 3, ("entry:sg-feast", 1)),)}, "Day: choose one."),
        (
            {"name": "Dell", "mundane": True, "auras": (_aura(1, "magic", 3),)},
            "A mundane Place has no auras.",
        ),
        (
            {"name": "Dell", "auras": (_aura(1, "magic", 11),)},
            "An aura's usual rating is from 0 to 10.",
        ),
    ],
)
def test_the_form_says_why_no_place_may_be_what_is_answered(
    tmp_path: Path, given: dict[str, Answer], problem: str
) -> None:
    asked = _ask(_saga(tmp_path, SG_FEAST), NewPlaceForm(), OTHER_SG)
    assert asked
    assert asked.asked(given).problem == problem
    with pytest.raises(ValueError, match=problem):
        asked.command(_answers(asked, **given))


@pytest.mark.parametrize(
    "said",
    [
        (Ticked(value="x"), Ticked(value="-1"), Ticked(value="1" * 99)),
        (Ticked(value="1", answers=(("realm", 7), ("rating", True), ("days", 3))),),
        tuple(Ticked(value=str(at)) for at in range(1, 99)),
        (Ticked(value="999999"),),
        "magic",
    ],
)
def test_answers_that_are_no_auras_start_again(tmp_path: Path, said: Answer) -> None:
    """A seat may send anything as an answer."""
    asked = _ask(_saga(tmp_path), NewPlaceForm(), SG)
    assert asked
    auras = _auras(asked, auras=said)
    assert len(auras.blocks) <= 4
    if auras.new:
        more = _auras(asked, auras=(*(b.answer for b in auras.blocks), auras.new))
        assert len(more.blocks) == len(auras.blocks) + 1
    for block in auras.blocks:
        found = {each.key: each.now for each in block.questions}
        assert found == {"realm": "", "rating": 1, "known": True, "days": ()}


def test_a_divine_aura_offers_the_books_usual_ratings(tmp_path: Path) -> None:
    asked = _ask(_saga(tmp_path), NewPlaceForm())
    assert asked
    said = (_aura(1, "divine", 3), _aura(2, "magic", 3))
    divine, magic = _auras(asked, auras=said).blocks
    [usual] = [each for each in divine.questions if each.fills]
    assert usual.fills == "rating"
    assert [(each.value, each.label) for each in usual.choices] == [
        ("1", "Fields around a village 1"),
        ("2", "Village 2"),
        ("3", "Town or city 3"),
        ("4", "Place of worship 4"),
        ("5", "Cathedral, important mosque or major monastery's church 5"),
        ("6", "Relics of a very important saint 6"),
        ("7", "Relics of Christ or the Virgin Mary 7"),
        ("8", "Site of a saint's martyrdom 8"),
        ("9", "Site of an apostle's martyrdom 9"),
        ("10", "Place of God's direct intervention 10"),
    ]
    assert not [each for each in magic.questions if each.fills]
    # Which one was picked isn't kept.
    assert "dominion" not in dict(divine.answer.answers)


def test_a_day_that_is_gone_can_still_be_kept(tmp_path: Path) -> None:
    gone = DayRating(rating=5, event="pack:old_day")
    place = replace(WOOD, auras=(replace(MAGIC, day_ratings=(gone,)),))
    path = _saga(tmp_path, place)
    asked = _ask(path, EditPlaceForm(place_id="wood"))
    assert asked
    [aura] = _auras(asked).blocks
    [day] = aura.questions[-1].blocks
    assert day.name == "A day not in play"
    # No other realm's aura may be given it.
    other = _aura(2, "faerie", 1, (str(day.questions[0].now), 5))
    faerie = _auras(asked, auras=(aura.answer, other)).blocks[1]
    assert faerie.questions[-1].blocks[0].name == "New day"
    with writer_on(path) as writer:
        command = asked.command(_answers(asked, name="Wood"))
        assert isinstance(writer.submit(command).result(10), Applied)
    with SagaReader.open(path) as reader:
        assert reader.get(Place, "wood").record == replace(place, name="Wood")


@pytest.mark.parametrize("form", [EditPlaceForm, DeletePlaceForm])
def test_only_who_runs_a_place_is_asked_to_change_it(
    tmp_path: Path, form: Callable[..., ActForm]
) -> None:
    path = _saga(tmp_path, replace(WOOD, storyguide_id="sg"))
    assert _ask(path, form(place_id="wood"), SG)
    for viewer in (OTHER_SG, ANA, DESKTOP):
        assert _ask(path, form(place_id="wood"), viewer) is None
    assert _ask(path, NewPlaceForm(), ANA) is None


def test_a_place_is_deleted_once_nothing_stands_there(tmp_path: Path) -> None:
    path = _saga(tmp_path, WOOD, MOUND)
    held = _ask(path, DeletePlaceForm(place_id="wood"), SG)
    free = _ask(path, DeletePlaceForm(place_id="mound"), SG)
    assert held
    assert free
    assert held.asked().problem == (
        "Schwarzwald can't be deleted: the Place The old mound is inside it."
    )
    assert free.title == "Delete The old mound?"
    with writer_on(path) as writer:
        writer.admit("sg", "storyguide")
        command = free.command({})
        assert command.actor == Seat("sg")
        assert isinstance(writer.submit(command).result(10), Applied)
    with SagaReader.open(path) as reader:
        assert reader.look_up("mound") is None
