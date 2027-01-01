"""A death at the port, and what follows the rolls a wound or a season waits on:
the window that marks it, what the sheet says of it, whether Confidence is spent
and the next roll that waits.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- Confidence: p. 29
- Bound to (Realm): pp. 120-121
- Wounds, recovery and death: pp. 403-405
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, Falls, KeepAsIs, new_saga, taken_as, writer_on
from rules_kit import wound
from seat_permissions_kit import ANAS, BENS, outcome
from sources_kit import answer

from armarius.calendarium import last_night, season_of
from armarius.catalog import load_definitive_edition
from armarius.commands import Applied, Desk, SetWhoRolls, SingleWriter
from armarius.port import Entry, SectionView, SheetView, character_sheet
from armarius.port.death import DeathWindow
from armarius.port.forms import ActForm, Answer
from armarius.port.health_forms import RecordWoundForm
from armarius.port.move_forms import AdvanceForm, AdvanceSeasonForm
from armarius.port.recovery_forms import (
    Aftermath,
    BoundRollForm,
    OverdidItForm,
    RecoveryRollForm,
    WaitingRoll,
)
from armarius.port.saga import saga_view
from armarius.records import (
    Aura,
    CalendarEntry,
    Character,
    Covenant,
    Place,
    Recurrence,
    WhoRolls,
)
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
ANA = Viewer(id="ana", role="player")
BEN = Viewer(id="ben", role="player")
TODAY = INFO.date
LAST_MONTH = replace(TODAY, month=2)
DYING = replace(
    wound("Incapacitating", "w-dying"), day_taken=LAST_MONTH, interval_from=LAST_MONTH
)
GUNNAR = replace(ANAS, name="Gunnar", known=True, covenant_id=None, wounds=(DYING,))
ULF = replace(GUNNAR, id="ulf", name="Ulf", wounds=(replace(DYING, id="w-ulf"),))
FAIR = CalendarEntry(
    id="fair",
    name="The Keep Fair",
    known=True,
    recurrence=Recurrence(recurs="yearly", month=TODAY.month, day=TODAY.day),
    day_kind="neither",
)
PLOT = replace(FAIR, id="plot", name="The Plot", known=False)


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path, request: pytest.FixtureRequest) -> Path:
    """Both are dying, of a wound taken a month ago, so that its roll waits,
    or on the day a test gives."""
    taken = getattr(request, "param", LAST_MONTH)
    dying = tuple(
        replace(
            who,
            wounds=(replace(who.wounds[0], day_taken=taken, interval_from=taken),),
        )
        for who in (GUNNAR, ULF)
    )
    return new_saga(tmp_path, *dying, FAIR, PLOT)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path, dice=Falls(3)) as single:
        single.admit("ana", "player")
        yield single


def _asked(path: Path, form: ActForm | None, viewer: Viewer = DESKTOP) -> Any:
    assert form is not None
    with SagaReader.open(path) as saga:
        return form.request(saga, viewer, CATALOG)


def _done(
    writer: SingleWriter, request: Any, given: dict[str, Answer] | None = None
) -> tuple[Applied, Any]:
    """`request` agreed to, and the form to ask after it."""
    given = given or {}
    rest = {each.key: each.now for each in request.asked(given).questions}
    made = answer(writer, request.command(rest | given))
    assert isinstance(made, Applied), made
    return made, request.then(made)


def _rolls(writer: SingleWriter, who_rolls: WhoRolls) -> None:
    changed = SetWhoRolls(actor=Desk(), instead_of="app", who_rolls=who_rolls)
    assert isinstance(writer.submit(changed).result(10), Applied)


def _sheet(path: Path, viewer: Viewer = DESKTOP) -> SheetView:
    with SagaReader.open(path) as saga:
        sheet = character_sheet(saga, viewer, "anas", CATALOG)
    assert sheet is not None
    return sheet


def _section(sheet: SheetView, key: str) -> SectionView:
    return next(each for each in sheet.sections if each.key == key)


def _facts(entries: tuple[Entry, ...]) -> dict[str, str]:
    return {each.cells[0]: each.cells[1] for each in entries}


def _who(path: Path, character_id: str = "anas") -> Character:
    with SagaReader.open(path) as saga:
        return saga.get(Character, character_id).record


def test_a_death_is_marked_written_over_and_taken_back(
    path: Path, writer: SingleWriter
):
    """DE p. 404. The window comes once the wound is recorded."""
    deadly = _asked(path, RecordWoundForm(character_id="anas"))
    _, window = _done(writer, deadly, {"damage": 24})
    request = _asked(path, window)
    assert request.title == "Gunnar Has Died"
    asked = request.asked()
    assert asked.intro == "1 March 1220, The Keep Fair.\nInjury, 24 past Soak."
    assert asked.aside.label == "Take Back the Death"
    assert request.asked({"epitaph": "x" * 501}).problem
    _done(writer, request, {"epitaph": "He held the gate."})

    sheet = _sheet(path)
    shown = {each.key for each in sheet.sections}
    assert {"death", "wound_track"} <= shown
    assert not {"wounds", "fatigue", "conditions", "harm", "care"} & shown
    assert [label.words for label in sheet.labels] == ["Dead"] and sheet.is_dead
    assert "Died 1 March 1220" in sheet.subtitle
    death = _section(sheet, "death")
    assert _facts(death.entries) == {
        "Epitaph": "He held the gate.",
        "Died": "1 March 1220, day",
        "Cause": "Injury, 24 past Soak",
        "Event": "The Keep Fair",
    }
    track = _section(sheet, "wound_track")
    assert track.entries[-1].score == 1
    assert not any(each.acts for each in track.entries)
    assert [each.label for each in death.acts] == [
        "Edit Epitaph",
        "Take Back the Death",
    ]
    # Whoever plays them writes the epitaph, and only the storyguide takes it back.
    own = _section(_sheet(path, ANA), "death")
    assert [each.label for each in own.acts] == ["Edit Epitaph"]
    assert _asked(path, window, ANA).asked().aside is None
    assert _asked(path, death.acts[1].form, ANA) is None
    assert not _section(_sheet(path, BEN), "death").acts
    assert _asked(path, window, BEN) is None

    back = _asked(path, death.acts[1].form)
    assert back.asked().says == "Their epitaph is lost."
    _done(writer, back)
    assert _who(path).dead_on is None
    assert _asked(path, window) is None


@pytest.mark.parametrize("viewer", [DESKTOP, ANA, BEN])
def test_no_death_names_a_calendar_entry_the_players_dont_know_of(
    path: Path, writer: SingleWriter, viewer: Viewer
):
    _, window = _done(
        writer, _asked(path, RecordWoundForm(character_id="anas")), {"damage": 90}
    )
    sheet = _sheet(path, viewer)
    assert "The Keep Fair" in repr(sheet) and "The Plot" not in repr(sheet)
    if viewer != BEN:
        assert "The Plot" not in repr(_asked(path, window, viewer).asked())


def test_confidence_is_offered_before_a_death_is_marked_then_the_next_roll(
    path: Path, writer: SingleWriter
):
    """DE pp. 29, 405: 0 or less is fatal to an Incapacitating Wound."""
    _rolls(writer, "every")
    form = RecoveryRollForm(character_id="anas", wound_id="w-dying")
    dice = _asked(path, form).command({})
    rolled, after = _done(writer, _asked(path, dice), {"stress_face_0": "1", **ONE})
    del rolled
    spend = _asked(path, after)
    assert spend.title == "Spend Confidence?"
    assert "A roll for Gunnar:" in spend.asked().about
    # Kept as it fell, or not, what comes next is the same.
    assert spend.left == spend.then(None)
    following = _asked(path, spend.left)
    assert following.title == "Recovery: Ulf, Incapacitating Wound"
    # Its faces are asked for at once.
    assert [each.label for each in following.asked().questions] == ["Stress die"]
    # A seat is never asked for the host's dice.
    assert _asked(path, spend.left, ANA) is None


@pytest.mark.parametrize(
    ("form", "given"),
    [
        (RecoveryRollForm(character_id="anas", wound_id="w-dying"), {"dice": "roll"}),
        (OverdidItForm(character_id="anas"), {"dice": "roll"}),
        (OverdidItForm(character_id="anas"), {"dice": "enter"}),
    ],
)
def test_no_other_roll_is_asked_for_after_one_that_leads_to_none(
    path: Path, writer: SingleWriter, form: ActForm, given: dict[str, Answer]
):
    """Ulf's roll waits all the while."""
    _rolls(writer, "allowed")
    request = _asked(path, form)
    if given["dice"] == "enter":
        request = _asked(path, request.command(given))
        given = {"stress_face_0": "3"}
    _, after = _done(writer, request, given)
    spend = _asked(path, after)
    assert spend.title == "Spend Confidence?"
    assert _asked(path, spend.left) is None


def test_the_rolls_that_wait_come_worst_first_then_those_to_stay_well(tmp_path: Path):
    light = replace(wound("Light", "w-light"), day_taken=LAST_MONTH)
    light = replace(light, interval_from=LAST_MONTH)
    ends = last_night(season_of(TODAY))
    both = replace(BOUND, wounds=(light, DYING))
    path = new_saga(tmp_path, KEEP, HOME, both, ULF, info=replace(INFO, date=ends))
    titles = list[str]()
    with writer_on(path) as writer:
        _rolls(writer, "every")
        while (request := _asked(path, WaitingRoll())) is not None:
            titles.append(request.title)
            _done(writer, request, {"stress_face_0": "9"})
    assert titles[0] == "Recovery: Gunnar, Incapacitating Wound"
    assert titles[-1] == "Staying Well: Gunnar"
    assert titles.index("Recovery: Gunnar, Light Wound") < titles.index(
        "Recovery: Ulf, Incapacitating Wound"
    )


def test_a_death_taken_back_leaves_what_follows_it_to_be_asked(
    path: Path, writer: SingleWriter
):
    dead = replace(GUNNAR, dead_on=TODAY, death_cause="injury")
    gone = replace(ULF, dead_on=TODAY, death_cause="injury", play_state="In Creation")
    for who in (dead, gone):
        assert isinstance(answer(writer, KeepAsIs(record=who)), Applied)
    marks = Aftermath(alive=("ulf", "anas"))
    assert _asked(path, marks).title == "Gunnar Has Died"
    nobody = DeathWindow(character_id="ulf", then=marks)
    assert _asked(path, nobody).title == "Gunnar Has Died"


ONE: dict[str, Answer] = {"stress_face_1": "4"}


@pytest.mark.parametrize("path", [TODAY], indirect=True)
def test_a_move_rests_at_a_roll_and_asks_what_follows(path: Path, writer: SingleWriter):
    """Their wound was taken today, so its first roll is at nightfall."""
    tonight = replace(TODAY, night=True)
    move = _asked(path, AdvanceForm(target=tonight))
    assert not move.asked().questions
    _, after = _done(writer, move)
    spend = _asked(path, after)
    assert spend.title == "Spend Confidence?"
    _, last = _done(writer, spend)
    assert _asked(path, last) is None


@pytest.mark.parametrize("path", [TODAY], indirect=True)
@pytest.mark.parametrize("season", [False, True])
def test_the_host_may_throw_what_falls_due_on_a_move(
    path: Path, writer: SingleWriter, season: bool
):
    _rolls(writer, "allowed")
    tonight = replace(TODAY, night=True)
    form = (
        AdvanceSeasonForm(ends=season_of(TODAY))
        if season
        else AdvanceForm(target=tonight, asks=False)
    )
    (pick,) = _asked(path, form).asked().questions
    assert [each.label for each in pick.choices] == ["Roll for me", "I'll roll it"]
    _, after = _done(writer, _asked(path, form), {"dice": "enter"})
    waiting = _asked(path, after)
    assert waiting.title.startswith("Recovery: ")
    # Who throws was asked once, for all of them.
    assert [each.label for each in waiting.asked().questions] == ["Stress die"]
    # Only the host's own desktop throws dice by hand.
    seat = _asked(path, form, Viewer(id="sg", role="storyguide"))
    assert seat is None or not seat.asked().questions


KEEP = Place(id="keep", name="Keep", auras=(Aura(realm="faerie", rating=3),))
HOME = Covenant(id="home", name="Durenmar", known=True, place_id="keep")
BOUND = replace(
    GUNNAR,
    wounds=(),
    covenant_id="home",
    virtues_and_flaws=(taken_as("vf_bound_to_realm", "faerie", copy_id="bound"),),
)


def test_the_roll_to_stay_well_waits_on_a_seasons_last_night(tmp_path: Path):
    """DE p. 121: failing it costs a Heavy Wound."""
    ends = last_night(season_of(TODAY))
    (tmp_path / "before").mkdir()
    early = new_saga(
        tmp_path / "before", KEEP, HOME, BOUND, info=replace(INFO, date=TODAY)
    )
    path = new_saga(tmp_path, KEEP, HOME, BOUND, info=replace(INFO, date=ends))
    form = BoundRollForm(character_id="anas")
    assert _asked(early, form) is None
    assert "Stamina Roll" not in repr(_section(_sheet(early), "wounds"))
    offered = [each.label for each in _section(_sheet(path), "wounds").acts]
    assert offered[-1] == "Stamina Roll"
    # Ana isn't shown the Place, so isn't told that it falls short.
    assert _asked(path, form, ANA) is None
    request = _asked(path, form)
    assert request.title == "Staying Well: Gunnar"
    assert request.asked().says.endswith("Less: they sicken, with a Heavy Wound.")
    with writer_on(path, dice=Falls(2)) as writer:
        made, after = _done(writer, request)
        assert request.done({}, made).words.endswith("They sicken, with a Heavy Wound.")
        assert [each.level for each in _who(path).wounds] == ["Heavy"]
        # Confidence can undo it.
        _, last = _done(writer, _asked(path, after))
    assert _asked(path, last) is None
    assert _asked(path, form) is None


def test_a_player_who_made_the_roll_to_stay_well_isnt_offered_it_again(
    tmp_path: Path,
):
    near = replace(KEEP, known=True, auras=(replace(KEEP.auras[0], known=True),))
    ends = last_night(season_of(TODAY))
    path = new_saga(tmp_path, near, HOME, BOUND, info=replace(INFO, date=ends))
    form = BoundRollForm(character_id="anas")
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        _done(writer, _asked(path, form, ANA))
    assert _asked(path, form, ANA) is None
    assert "Stamina Roll" not in repr(_section(_sheet(path, ANA), "wounds"))


def test_everyone_rests_at_once_for_a_storyguide_alone(
    tmp_path: Path,
):
    tired = replace(GUNNAR, wounds=(), short_term_fatigue=2)
    path = new_saga(tmp_path, tired, BENS)

    def act(viewer: Viewer) -> Any:
        with SagaReader.open(path) as saga:
            return saga_view(saga, viewer, CATALOG).rest_everyone

    assert act(ANA) is None
    offered = act(DESKTOP)
    assert (offered.label, offered.why_not) == ("Rest Everyone", "")
    assert _asked(path, offered.form, ANA) is None
    with writer_on(path) as writer:
        assert outcome(answer(writer, _asked(path, offered.form).command({}))) == (
            "applied"
        )
    assert _who(path).short_term_fatigue == 0
    assert act(DESKTOP).why_not == "Nobody is tired"
