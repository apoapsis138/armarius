"""Health at the port: what a sheet shows of wounds, Fatigue and care, what each
form asks, and what its answers change.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- Soak: p. 394
- Fatigue and wounds: pp. 403-405
- Who and what helps someone heal: pp. 405-406
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, Falls, new_saga, writer_on
from rules_kit import wound
from seat_permissions_kit import ANAS, BENS, OPEN, UNSEEN, outcome
from sources_kit import answer

from armarius.calendarium import days_later
from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Applied,
    Desk,
    RecordsRead,
    SetMedics,
    SetWhoRolls,
    SingleWriter,
)
from armarius.port import Entry, SectionView, SheetView, character_sheet
from armarius.port.care_form import EditCareForm
from armarius.port.entered_dice import EnteredDiceForm
from armarius.port.forms import ActForm, Answer
from armarius.port.health_forms import RecordWoundForm, SleepRollForm
from armarius.port.recovery_forms import OverdidItForm, RecoveryRollForm
from armarius.records import AbilityXp, Character, MagicalAid, Medic, TakenEntry
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
ANA = Viewer(id="ana", role="player")
BEN = Viewer(id="ben", role="player")
RUNS = Viewer(id="sg", role="storyguide")
TODAY = INFO.date
LAST_MONTH = replace(TODAY, month=2)
DUE = replace(
    wound("Medium", "w-due"), day_taken=LAST_MONTH, interval_from=LAST_MONTH, bonus=3
)
GUNNAR = replace(
    ANAS,
    name="Gunnar",
    known=True,
    covenant_id=None,
    stamina=1,
    short_term_fatigue=1,
    long_term_fatigue=1,
    wounds=(wound("Light"), DUE),
)
#: One only the storyguide knows of.
HIDDEN = replace(
    BENS,
    id="alys",
    name="Alys",
    known=False,
    owner="",
    covenant_id=None,
    abilities=(AbilityXp(id="ab_chirurgy", xp=30),),
)
TENDED = replace(
    GUNNAR,
    chirurgeon=Medic(character_id="alys", specialization_fits=("w-due",)),
)


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(tmp_path, TENDED, BENS, HIDDEN, OPEN, UNSEEN)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        single.admit("ana", "player")
        single.admit("ben", "player")
        yield single


def _asked(path: Path, form: ActForm, viewer: Viewer = ANA) -> Any:
    with SagaReader.open(path) as saga:
        return form.request(saga, viewer, CATALOG)


def _made(path: Path, form: ActForm, viewer: Viewer = ANA, **given: Answer) -> Any:
    """What the answers `given` come to, with every other as it starts."""
    request = _asked(path, form, viewer)
    rest = {each.key: each.now for each in request.asked(given).questions}
    return request.command(rest | given)


def _who(path: Path) -> Character:
    with SagaReader.open(path) as saga:
        return saga.get(Character, "anas").record


def _sheet(path: Path, viewer: Viewer = ANA) -> SheetView:
    with SagaReader.open(path) as saga:
        sheet = character_sheet(saga, viewer, "anas", CATALOG)
    assert sheet is not None
    return sheet


def _section(sheet: SheetView, key: str) -> SectionView:
    return next(each for each in sheet.sections if each.key == key)


def _rows(sheet: SheetView, key: str) -> list[tuple[str, ...]]:
    return [each.cells for each in _section(sheet, key).entries]


def _entry(sheet: SheetView, section: str, key: str) -> Entry:
    return next(each for each in _section(sheet, section).entries if each.key == key)


HEALTH = {"wounds", "wound_track", "fatigue", "harm", "care"}


def test_a_sheet_says_how_they_fare(path: Path):
    """DE pp. 403-405."""
    sheet = _sheet(path)
    assert _rows(sheet, "wounds") == [
        ("Medium", "Injury", "1 February 1220", "1 March 1220", "+3"),
        ("Light", "Injury", "1 March 1220", "8 March 1220", "0"),
    ]
    assert _rows(sheet, "wound_track")[0] == ("Light", "1–5 · -1")
    assert _rows(sheet, "wound_track")[4] == ("Dead", "21+")
    taken = [each.score for each in _section(sheet, "wound_track").entries]
    assert taken == [1, 1, 0, 0, 0]
    fatigue = _section(sheet, "fatigue")
    assert [each.cells[0] for each in fatigue.entries if each.score] == ["Weary -1"]
    assert fatigue.notes == ("1 Long-Term",)
    assert _rows(sheet, "harm") == [
        ("Soak", "1"),
        ("Encumbrance", "0"),
        ("Wound Penalty", "-4"),
        ("Total Penalty", "-5"),
    ]
    total = _entry(sheet, "harm", "Total Penalty").breakdown
    assert total and [(each.label, each.amount) for each in total.lines] == [
        ("Medium Wound", -3),
        ("Light Wound", -1),
        ("Fatigue (Weary)", -1),
    ]


def test_who_may_do_what_to_their_health(path: Path, tmp_path: Path):
    def acts(viewer: Viewer) -> tuple[list[str], list[str]]:
        sheet = _sheet(path, viewer)
        wounds = _section(sheet, "wounds")
        due = _entry(sheet, "wounds", "w-due")
        return [each.label for each in wounds.acts], [a.label for a in due.acts]

    own = ["Record a Wound", "Overdid It"]
    assert acts(ANA) == (own, ["Recovery Roll"])
    assert acts(RUNS) == (own, ["Recovery Roll", "Delete"])
    assert acts(BEN) == ([], [])
    bens = _sheet(path, BEN)
    assert not any(
        each.acts or any(entry.acts for entry in each.entries)
        for each in bens.sections
        if each.key in HEALTH
    )
    (tmp_path / "making").mkdir()
    making = new_saga(tmp_path / "making", replace(GUNNAR, play_state="In Creation"))
    shown = _sheet(making, DESKTOP)
    assert not HEALTH & {each.key for each in shown.sections}


def test_a_hidden_medic_is_named_to_nobody_else(path: Path):
    def told(viewer: Viewer) -> tuple[str, list[str]]:
        sheet = _sheet(path, viewer)
        terms = _entry(sheet, "wounds", "w-due").breakdown
        assert terms
        who = _entry(sheet, "care", "Chirurgeon").cells[1]
        return who, [each.label for each in terms.lines]

    assert told(RUNS)[0] == "Alys (Chirurgy 3)"
    assert "Medic's Chirurgy" in told(RUNS)[1]
    for viewer in (ANA, BEN):
        assert told(viewer) == ("—", ["Stamina", "Recovery rolls so far"])
    care = EditCareForm(character_id="anas")
    assert "Alys" in repr(_asked(path, care, RUNS).asked())
    asked = _asked(path, care).asked()
    assert "Alys" not in repr(asked) and "alys" not in repr(asked)


def test_care_left_alone_keeps_a_medic_hidden_from_who_asks(
    path: Path, writer: SingleWriter
):
    form = EditCareForm(character_id="anas")
    left = _made(path, form)
    assert isinstance(left, SetMedics)
    assert (left.chirurgeon, left.physician, left.aid) == ("keep", "keep", "keep")
    aided = _made(path, form, aid="Balm", aid_bonus=2, last_day="20 March 1220")
    assert outcome(answer(writer, aided)) == "applied"
    now = _who(path)
    assert now.chirurgeon == TENDED.chirurgeon
    assert now.magical_aid == MagicalAid(
        name="Balm", bonus=2, first_day=TODAY, last_day=replace(TODAY, day=20)
    )
    # Taken away by one who sees them, and named anew.
    gone = _made(path, form, RUNS, chirurgeon="nobody")
    assert gone.chirurgeon is None
    other = _made(
        path,
        form,
        DESKTOP,
        physician="other",
        physician_name="Otto",
        physician_score=4,
    )
    assert other.physician == Medic(name="Otto", score=4)


def test_a_wound_is_recorded_from_damage_or_by_its_level(
    path: Path, writer: SingleWriter
):
    """DE p. 404, against a Soak of 1."""
    form = RecordWoundForm(character_id="anas")
    request = _asked(path, form)
    assert request.asked({"damage": 9}).says == (
        "9 less Soak 1 is 8: a Medium Wound, -3 to rolls."
    )
    assert request.asked({"damage": 1}).problem == "1 less Soak 1 is 0: no wound."
    assert request.asked({"damage": 40}).says == "40 less Soak 1 is 39: they die."
    assert outcome(answer(writer, _made(path, form, damage=9))) == "applied"
    heavy = next(
        each.acts[0].form
        for each in _section(_sheet(path), "wound_track").entries
        if each.key == "Heavy"
    )
    assert outcome(answer(writer, _made(path, heavy, cause="poison"))) == "applied"
    assert [(each.level, each.cause) for each in _who(path).wounds[2:]] == [
        ("Medium", "injury"),
        ("Heavy", "poison"),
    ]


def test_rest_and_the_ladder_change_fatigue_at_once(path: Path, writer: SingleWriter):
    """DE p. 404: Long-Term levels stay whatever is rested."""
    fatigue = _section(_sheet(path), "fatigue")
    dazed = fatigue.entries[4].acts[0].form
    assert not _asked(path, dazed).asked().questions
    assert outcome(answer(writer, _made(path, dazed))) == "applied"
    assert (_who(path).short_term_fatigue, _who(path).long_term_fatigue) == (3, 1)
    # The page it was offered on is out of date by now.
    assert outcome(answer(writer, _made(path, dazed))) == "stale"
    rest = _section(_sheet(path), "fatigue").acts[0]
    assert (rest.label, rest.why_not) == ("Rest", "")
    assert outcome(answer(writer, _made(path, rest.form))) == "applied"
    assert (_who(path).short_term_fatigue, _who(path).long_term_fatigue) == (0, 1)
    rest = _section(_sheet(path), "fatigue").acts[0]
    assert rest.why_not == "No Short-Term Fatigue"


def test_a_recovery_roll_says_what_each_total_does(path: Path, writer: SingleWriter):
    """DE p. 405: a Medium Wound is stable on 6 and better on 12."""
    changed = SetWhoRolls(actor=Desk(), instead_of="app", who_rolls="every")
    assert isinstance(writer.submit(changed).result(10), Applied)
    form = RecoveryRollForm(character_id="anas", wound_id="w-due")
    # With nothing to choose, only the window for their dice opens.
    assert not _asked(path, form, DESKTOP).asked().says
    dice = _made(path, form, DESKTOP)
    assert isinstance(dice, EnteredDiceForm)
    assert dice.title == "Recovery: Gunnar, Medium Wound"
    steps = dice.says
    assert steps.startswith("1 March 1220. Recovery Total +")
    assert "12 or more: it becomes a Light Wound. 6 to 11: it holds, +3" in steps
    assert "5 or less: it becomes a Heavy Wound." in steps
    throw = _made(path, dice, DESKTOP, stress_face_0="2")
    done = answer(writer, throw)
    assert isinstance(done, Applied)
    told = _asked_done(dice, done)
    assert told.words.endswith("It holds, +3 next time.")
    # Nothing waits any longer, and someone else's player rolls nothing.
    assert _asked(path, form, DESKTOP) is None
    assert _asked(path, OverdidItForm(character_id="anas"), BEN) is None


def test_an_aggravated_injury_is_a_wound_of_its_own_name(tmp_path: Path):
    """DE p. 135."""
    who = replace(
        GUNNAR,
        wounds=(),
        virtues_and_flaws=(TakenEntry(id="vf_lingering_injury", copy_id="c1"),),
        lingering_injury_aggravated=wound("Light", "w-old"),
    )
    ((named, *_),) = _rows(_sheet(new_saga(tmp_path, who)), "wounds")
    assert named == "Aggravated Lingering Injury"


def test_a_nights_sleep_says_all_that_is_added_to_it(tmp_path: Path):
    """DE pp. 29, 138: Confidence may turn a bad night."""
    who = replace(
        GUNNAR,
        wounds=(wound("Medium"),),
        virtues_and_flaws=(TakenEntry(id="vf_night_terrors", copy_id="c1"),),
    )
    path = new_saga(tmp_path, replace(who, type="companion"))
    form = SleepRollForm(character_id="anas")
    request = _asked(path, form, RUNS)
    assert request.asked().says == (
        "Stress die -3, less what they faced, against 8. Less is a bad night."
    )
    with writer_on(path, dice=Falls(8)) as single:
        single.admit("sg", "storyguide")
        done = answer(single, _made(path, form, RUNS, events="-2"))
        assert isinstance(done, Applied)
        told = request.done({}, done).words
        assert "Sleep -5 = 3 vs 8" in told
        offered = _asked(path, request.then(done), RUNS)
        assert offered.title == "Spend Confidence?"


def test_only_the_storyguide_is_told_that_a_death_prophecy_holds(tmp_path: Path):
    """DE pp. 75, 405."""
    who = replace(
        GUNNAR,
        wounds=(replace(DUE, level="Incapacitating"),),
        virtues_and_flaws=(TakenEntry(id="vf_death_prophecy", copy_id="c1"),),
    )
    path = new_saga(tmp_path, who)
    waits = RecoveryRollForm(character_id="anas", wound_id="w-due")
    overdid = OverdidItForm(character_id="anas")
    unsure = "they die, unless their Death Prophecy isn't met"
    for form, sure in ((waits, "they live, -1"), (overdid, "nothing changes")):
        assert unsure in _asked(path, form).asked().says
        told = _asked(path, form, RUNS).asked().says
        assert "die" not in told.partition("or less: ")[2] and sure in told
    met = tmp_path / "met"
    met.mkdir()
    fated = new_saga(met, replace(who, death_prophecy_met=True))
    for form in (waits, overdid):
        assert unsure in _asked(fated, form).asked().says
        assert unsure not in _asked(fated, form, RUNS).asked().says


def test_a_specialization_answered_of_one_medic_says_nothing_of_another(
    tmp_path: Path,
):
    """DE p. 405."""
    odo, ulf = (
        replace(
            HIDDEN,
            id=each,
            name=each.title(),
            known=True,
            abilities=(AbilityXp(id="ab_chirurgy", xp=30, specialty="wounds"),),
        )
        for each in ("odo", "ulf")
    )
    by = Medic(character_id="odo", specialization_fits=("w-due",))
    path = new_saga(tmp_path, replace(GUNNAR, chirurgeon=by), odo, ulf)
    form = EditCareForm(character_id="anas")

    def fits(**given: Answer) -> list[Answer]:
        questions = _asked(path, form).asked(given).questions
        return [each.now for each in questions if each.key.startswith("fits ")]

    assert sorted(fits()) == [False, True]
    assert fits(chirurgeon="who ulf", **{"fits w-due who odo": True}) == [False, False]
    with writer_on(path) as single:
        single.admit("ana", "player")
        swapped = _made(
            path, form, chirurgeon="who ulf", **{"fits w-due who ulf": True}
        )
        assert outcome(answer(single, swapped)) == "applied"
        after = replace(by, character_id="ulf")
        assert _who(path).chirurgeon == after
        # One shown since the form was opened keeps what only the host knew of.
        untold = SetMedics(
            actor=swapped.actor,
            read=RecordsRead({"anas": _version(path)}),
            character_id="anas",
            specialization_fits=(),
            fits_asked=(),
        )
        assert outcome(answer(single, untold)) == "applied"
        assert _who(path).chirurgeon == after


def _version(path: Path) -> int:
    with SagaReader.open(path) as saga:
        return saga.get(Character, "anas").version


def _asked_done(dice: EnteredDiceForm, done: Applied) -> Any:
    return dice.outcome.tell(done)


def test_the_days_on_either_side_of_aid_are_said(path: Path):
    form = EditCareForm(character_id="anas")
    early = {
        "aid": "Balm",
        "first_day": "9 March 1220",
        "last_day": "2 March 1220",
    }
    assert _asked(path, form).asked(early).problem
    late = {**early, "last_day": "20 March 1220", "restart": True}
    assert days_later(TODAY, 8).day == 9
    assert _asked(path, form).asked(late).problem == (
        "The interval is counted again only while the aid lasts."
    )
