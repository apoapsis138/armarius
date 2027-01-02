"""Recovery from wounds at the Command seam: what falls due and when, what is
added to the die, what the roll does, and whose dice are thrown.

Book cited: Ars Magica Fifth Edition: Definitive Edition, pp. 75, 105, 119, 131,
146, 404-406
"""

from __future__ import annotations

import tempfile
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    Falls,
    assert_refused_unchanged,
    new_saga,
    writer_on,
)
from hypothesis import example, given, settings
from hypothesis import strategies as st
from rules_kit import cited_line, wound

from armarius.calendarium import days_later, last_night, season_of
from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Advance,
    AdvanceSeason,
    Applied,
    Command,
    Desk,
    FatigueRoll,
    Move,
    OverdidIt,
    Put,
    RecordsRead,
    RecoveryRoll,
    RemoveWound,
    RollEvent,
    Seat,
    SetDate,
    SetEpitaph,
    SetFatigueMarks,
    SetMagicalAid,
    SetMedics,
    SingleWriter,
    SpendConfidence,
    TakeBackDeath,
    UndoAdvance,
    WholeSaga,
)
from armarius.commands.due import Working
from armarius.records import (
    WOUND_LEVELS,
    AbilityXp,
    Character,
    MagicalAid,
    Medic,
    SagaDate,
    SagaInfo,
    TakenEntry,
    Wound,
    WoundLevel,
)
from armarius.rules import (
    NO_AURA,
    EnteredFaces,
    RuleContext,
    medic_for,
    recovery_roll,
)
from armarius.rules.dice import SeededDice
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
TODAY = INFO.date
TONIGHT = replace(TODAY, night=True)
WEEK_ON = days_later(TODAY, 7)
#: A grog has no Confidence, so no roll of theirs stops a move for it.
ANN = Character(id="ann", name="Ann", type="grog", stamina=1)
#: When the first roll for a wound taken as a test's saga begins falls due.
FIRST_DUE: Mapping[WoundLevel, SagaDate] = {
    "Light": WEEK_ON,
    "Medium": replace(TODAY, month=4),
    "Heavy": replace(TODAY, month=6),
    "Incapacitating": TONIGHT,
}


def hurt(*wounds: Wound, held: tuple[str, ...] = (), **changed: Any) -> Character:
    entries = tuple(TakenEntry(id=each, copy_id=each) for each in held)
    return replace(ANN, wounds=wounds, virtues_and_flaws=entries, **changed)


def totalling(total: int) -> dict[str, Any]:
    """What makes a die of 2 come to `total`."""
    helper = Medic(name="Hugo", score=max(total - 2, 0))
    return {"stamina": min(total - 2, 0), "chirurgeon": helper}


def saga_on(folder: Path, date: SagaDate, *people: Character, **info: Any) -> Path:
    return new_saga(folder, *people, info=replace(INFO, date=date, **info))


def saved(path: Path, who: str = "ann") -> Character:
    with SagaReader.open(path) as saga:
        return saga.get(Character, who).record


def words(path: Path) -> list[str]:
    with SagaReader.open(path) as saga:
        return [entry.words for entry in saga.diary()]


def asked(path: Path, who: str = "ann") -> dict[str, Any]:
    with SagaReader.open(path) as saga:
        read = RecordsRead({who: saga.get(Character, who).version})
    return {"actor": Desk(), "read": read, "character_id": who}


def whole(path: Path) -> WholeSaga:
    with SagaReader.open(path) as saga:
        return WholeSaga(saga.change_counter)


def done(writer: SingleWriter, command: Command | UndoAdvance) -> Applied:
    result = writer.submit(command).result(10)
    assert isinstance(result, Applied), result
    return result


def advance(
    writer: SingleWriter, path: Path, target: SagaDate, *, own_dice: bool = False
) -> Move:
    move = done(
        writer,
        Advance(actor=Desk(), read=whole(path), target=target, own_dice=own_dice),
    ).move
    assert move is not None
    return move


def rolled(patient: Character, *others: Character) -> dict[str, int]:
    """What each line of a Light Wound's first Recovery roll adds."""
    people = {each.id: each for each in (patient, *others)}
    wound = next(each for each in patient.wounds if each.id == "w-1")
    tends = medic_for(patient, wound.cause)
    context = RuleContext(
        saga=replace(INFO, date=WEEK_ON),
        character=patient,
        aura=NO_AURA,
        catalog=CATALOG,
        medic=people.get(tends.character_id or "") if tends else None,
    )
    terms, _ = recovery_roll(context, wound)
    return {line.source_id: line.amount for line in terms.lines}


# The Wound Recovery table and Incapacitation, DE p. 405.
@pytest.mark.parametrize(
    ("level", "total", "now_at", "bonus"),
    [
        ("Light", 3, "Medium", 0),
        ("Light", 4, "Light", 3),
        ("Light", 9, "Light", 3),
        ("Light", 10, None, 0),
        ("Medium", 5, "Heavy", 0),
        ("Medium", 6, "Medium", 3),
        ("Medium", 11, "Medium", 3),
        ("Medium", 12, "Light", 0),
        ("Heavy", 8, "Incapacitating", 0),
        ("Heavy", 9, "Heavy", 3),
        ("Heavy", 14, "Heavy", 3),
        ("Heavy", 15, "Medium", 0),
        ("Incapacitating", 0, "dead", 0),
        ("Incapacitating", 1, "Incapacitating", 0),
        ("Incapacitating", 8, "Incapacitating", 0),
        ("Incapacitating", 9, "Heavy", 0),
    ],
)
def test_a_roll_falls_due_on_its_day_and_does_what_the_table_says(
    tmp_path: Path, level: WoundLevel, total: int, now_at: str | None, bonus: int
) -> None:
    path = new_saga(tmp_path, hurt(wound(level), **totalling(total)))
    due = FIRST_DUE[level]
    by: Command = Advance(actor=Desk(), read=whole(path), target=due)
    if season_of(due) != season_of(TODAY):
        by = AdvanceSeason(actor=Desk(), read=whole(path))
    with writer_on(path, dice=Falls(2)) as writer:
        move = done(writer, by).move
    assert move is not None
    assert (move.reached, [each.date for each in move.worked]) == (due, [due])
    fell = now_at == "dead" or (now_at == "Incapacitating" and level == "Heavy")
    assert move.stopped == ("something due" if fell else "target")
    after = saved(path)
    if now_at == "dead":
        assert (after.dead_on, after.death_cause) == (due, "injury")
        assert [each.level for each in after.wounds] == [level]
        return
    assert after.dead_on is None
    lives = level == now_at == "Incapacitating"
    assert after.incapacitated_penalty == (1 if lives else 0)
    assert [
        (each.level, each.bonus, each.interval_from, each.day_taken)
        for each in after.wounds
    ] == ([(now_at, bonus, due, TODAY)] if now_at else [])


def test_each_stable_roll_adds_to_the_next_until_the_level_changes(
    tmp_path: Path,
) -> None:
    path = new_saga(tmp_path, hurt(wound("Light"), stamina=0))
    # 4, then 4 + 3, then 2 + 6 are stable; 2 + 9 heals it.
    with writer_on(path, dice=Falls(4, 4, 2, 2)) as writer:
        for week, bonus in ((1, 3), (2, 6), (3, 9)):
            advance(writer, path, days_later(TODAY, 7 * week))
            assert saved(path).wounds[0].bonus == bonus
        advance(writer, path, days_later(TODAY, 28))
    assert saved(path).wounds == ()
    assert words(path)[-2] == "A Recovery roll of 11 for Ann's Light Wound: it healed."


def test_the_die_takes_every_term_and_no_wound_penalty(tmp_path: Path) -> None:
    aid = MagicalAid(name="Balm", bonus=4, first_day=TODAY, last_day=WEEK_ON)
    light = replace(wound("Light"), bonus=3)
    patient = hurt(
        light,
        wound("Heavy", "w-2"),
        held=("vf_rapid_convalescence", "vf_fragile_constitution"),
        chirurgeon=Medic(character_id="med"),
        magical_aid=aid,
        long_term_fatigue=2,
        not_resting=True,
    )
    path = saga_on(tmp_path, WEEK_ON, patient, SKILLED)
    heard: list[RollEvent] = []
    with writer_on(path, dice=Falls(5)) as writer:
        writer.on_roll(heard.append)
        done(writer, RecoveryRoll(**asked(path), wound_id="w-1"))
    (event,) = heard
    lines = event.roll.lines
    assert cited_line("medic", "Medic's Chirurgy", 5, 405) in lines
    assert cited_line("magical_aid", "Magical aid", 4, 406) in lines
    assert cited_line("recovery_so_far", "Recovery rolls so far", 3, 405) in lines
    assert event.roll.target == cited_line("ease_factor", "Stable Ease Factor", 4, 405)
    # Stamina 1, medic 5, aid 4, so far 3, +3 and -3, Weary -1, and the die.
    assert event.roll.total == 1 + 5 + 4 + 3 + 3 - 3 - 1 + 5
    assert not any("ound" in line.label for line in lines)


CHIRURGY = AbilityXp(id="ab_chirurgy", specialty="cuts", xp=75)
EMPIRICUS = (TakenEntry(id="vf_surgical_empiricus", copy_id="e"),)
SKILLED = Character(id="med", name="Hugo", abilities=(CHIRURGY,))


@pytest.mark.parametrize(
    ("medic", "fits", "gives"),
    [
        (SKILLED, False, 5),
        (SKILLED, True, 6),
        (replace(SKILLED, virtues_and_flaws=EMPIRICUS), False, 2),
        (replace(SKILLED, virtues_and_flaws=EMPIRICUS), True, 6),
        (replace(SKILLED, abilities=()), False, 0),
        (replace(SKILLED, wounds=(wound("Incapacitating"),)), True, 0),
        (replace(SKILLED, dead_on=TODAY, death_cause="injury"), True, 0),
        (replace(SKILLED, play_state="In Creation"), True, 0),
        (Character(id="someone", name="Not Hugo"), False, 0),
    ],
    ids=[
        "score",
        "specialization",
        "Empiricus outside it",
        "Empiricus within it",
        "unskilled",
        "Incapacitated",
        "dead",
        "In Creation",
        "gone",
    ],
)
def test_a_medic_gives_their_score_as_it_is_on_the_day(
    medic: Character, fits: bool, gives: int
) -> None:
    tends = Medic(character_id="med", specialization_fits=("w-1",) if fits else ())
    patient = hurt(wound("Light"), chirurgeon=tends)
    assert rolled(patient, medic).get("medic", 0) == gives


def test_an_illness_is_tended_with_medicine_and_someone_may_tend_themself(
    tmp_path: Path,
) -> None:
    patient = hurt(
        replace(wound("Light"), cause="disease"),
        chirurgeon=Medic(name="Hugo", score=9),
        physician=Medic(character_id="ann"),
        abilities=(AbilityXp(id="ab_medicine", xp=15),),
    )
    path = saga_on(tmp_path, WEEK_ON, patient)
    heard: list[RollEvent] = []
    with writer_on(path, dice=Falls(5)) as writer:
        writer.on_roll(heard.append)
        done(writer, RecoveryRoll(**asked(path), wound_id="w-1"))
    assert {each.source_id: each.amount for each in heard[0].roll.lines}["medic"] == 2


@pytest.mark.parametrize(
    ("first", "last", "gives"), [(0, 7, 4), (1, 7, 0), (0, 6, 0), (-3, 90, 4)]
)
def test_magical_aid_counts_only_if_it_lasts_the_whole_interval(
    first: int, last: int, gives: int
) -> None:
    aid = MagicalAid(
        name="Balm",
        bonus=4,
        first_day=days_later(TODAY, first),
        last_day=days_later(TODAY, last),
    )
    lines = rolled(hurt(wound("Light"), magical_aid=aid))
    assert lines.get("magical_aid", 0) == gives


def test_aid_for_one_incapacitated_lasts_since_the_earliest_of_their_wounds_counts() -> (
    None
):
    """The one taken first may have become Incapacitating last."""
    worsened = replace(
        wound("Incapacitating"), day_taken=days_later(TODAY, -90), interval_from=WEEK_ON
    )
    newer = replace(
        wound("Incapacitating", "w-2"), interval_from=days_later(WEEK_ON, -1)
    )
    aid = MagicalAid(name="Balm", bonus=4, first_day=WEEK_ON, last_day=WEEK_ON)
    assert "magical_aid" not in rolled(hurt(worsened, newer, magical_aid=aid))


def test_aid_may_begin_each_interval_again_but_for_a_roll_that_waits(
    tmp_path: Path,
) -> None:
    patient = hurt(wound("Light"), wound("Medium", "w-2"))
    path = saga_on(tmp_path, WEEK_ON, patient)
    aid = MagicalAid(
        name="Balm", bonus=4, first_day=WEEK_ON, last_day=days_later(WEEK_ON, 60)
    )
    later_on = replace(aid, first_day=days_later(WEEK_ON, 1))
    over = replace(aid, first_day=TODAY, last_day=days_later(WEEK_ON, -1))
    with writer_on(path) as writer:
        for aided, said in (
            (later_on, "An interval begins again only while the aid lasts."),
            (over, "An interval begins again only while the aid lasts."),
            (None, "There is no magical aid to begin again with."),
        ):
            command = SetMagicalAid(**asked(path), aid=aided, restart_interval=True)
            assert assert_refused_unchanged(writer, path, command).words == said
        done(writer, SetMagicalAid(**asked(path), aid=aid, restart_interval=True))
        light, medium = saved(path).wounds
        assert (light.interval_from, medium.interval_from) == (TODAY, WEEK_ON)
        done(writer, SetMagicalAid(**asked(path), aid=None))
    assert saved(path).magical_aid is None


def test_a_month_from_the_31st_ends_on_the_last_day_the_next_has(
    tmp_path: Path,
) -> None:
    taken = SagaDate(year=1221, month=1, day=31)
    medium = replace(wound("Medium"), day_taken=taken, interval_from=taken)
    path = saga_on(tmp_path, taken, hurt(medium, **totalling(6)))
    with writer_on(path, dice=Falls(2)) as writer:
        move = advance(writer, path, SagaDate(year=1221, month=2, day=28))
    assert [(each.date.month, each.date.day) for each in move.worked] == [(2, 28)]


def test_the_more_serious_wound_goes_first_and_a_worse_one_rolls_again(
    tmp_path: Path,
) -> None:
    """Once Incapacitated, the move stops there; one roll at each sunrise and
    sunset is for every Incapacitating Wound."""
    elder = replace(wound("Light", "old"), day_taken=days_later(TODAY, -1))
    light, heavy = wound("Light", "new"), wound("Heavy", "deep")
    heavy = replace(heavy, interval_from=replace(WEEK_ON, year=1219, month=12))
    ben = replace(hurt(wound("Light")), id="ben", name="Ben")
    path = new_saga(tmp_path, hurt(light, elder, heavy, stamina=0), ben)
    # Heavy 9, old 2, new 4 and Ben's 3 + 1.
    with writer_on(path, dice=Falls(9, 2, 4, 3)) as writer:
        advance(writer, path, WEEK_ON)
        worked = [each for each in words(path) if "roll" in each]
        assert worked == [
            "A Recovery roll of 9 for Ann's Heavy Wound: it got no worse.",
            "A Recovery roll of 2 for Ann's Light Wound: it worsened and is now "
            "Medium.",
            "A Recovery roll of 4 for Ann's Light Wound: it got no worse.",
            "A Recovery roll of 4 for Ben's Light Wound: it got no worse.",
        ]
    medium = next(each for each in saved(path).wounds if each.id == "old")
    assert (medium.level, medium.interval_from) == ("Medium", WEEK_ON)

    alone = hurt(wound("Light"), stamina=0)
    path = new_saga(tmp_path, alone, info=replace(INFO, name="Alone"))
    month_on = replace(WEEK_ON, month=4)
    with writer_on(path, dice=Falls(2, 6)) as writer:
        move = advance(writer, path, month_on)
    assert [each.date for each in move.worked] == [WEEK_ON, month_on]
    assert (saved(path).wounds[0].level, saved(path).wounds[0].bonus) == ("Medium", 3)

    dying = hurt(wound("Incapacitating"), wound("Incapacitating", "w-2"))
    path = new_saga(tmp_path, dying, info=replace(INFO, name="Dying"))
    # Sunset 5 + 1, sunrise 5 + 1 - 1, then 2 + 1 - 2 and 2 + 1 - 3.
    with writer_on(path, dice=Falls(5, 5, 2, 2)) as writer:
        move = advance(writer, path, WEEK_ON)
    assert [(each.date.day, each.date.night) for each in move.worked] == [
        (1, True),
        (2, False),
        (2, True),
        (3, False),
    ]
    assert (move.stopped, saved(path).dead_on) == ("something due", move.reached)


def test_wounds_wait_while_circumstances_are_baneful_and_roll_once_after(
    tmp_path: Path,
) -> None:
    kept = hurt(
        wound("Light"),
        held=("vf_baneful_circumstances",),
        baneful_circumstances=True,
        fatigue_counts_from=TODAY,
    )
    path = new_saga(tmp_path, kept)
    after = days_later(TODAY, 30)
    with writer_on(path, dice=Falls(4)) as writer:
        assert advance(writer, path, after).worked == ()
        waits = RecoveryRoll(**asked(path), wound_id="w-1")
        said = assert_refused_unchanged(writer, path, waits).words
        assert said == "No Recovery roll waits for that wound."
        aid = MagicalAid(name="Balm", bonus=4, first_day=after, last_day=after)
        done(writer, SetMagicalAid(**asked(path), aid=aid, restart_interval=True))
        marks: dict[str, Any] = {
            "not_resting": False,
            "travelling_hard": False,
            "travelling_on_foot": False,
            "baneful_circumstances": False,
        }
        done(writer, SetFatigueMarks(**asked(path), **marks))
        move = advance(writer, path, days_later(after, 1))
    assert len(move.worked) == 1
    assert saved(path).wounds[0].interval_from == after


def test_doing_too_much_only_worsens_the_most_serious_wound(tmp_path: Path) -> None:
    """The one taken first, between equals (DE p. 405)."""
    elder = replace(wound("Medium", "w-3"), day_taken=days_later(TODAY, -1))
    path = new_saga(
        tmp_path,
        hurt(wound("Light"), wound("Medium", "w-2"), elder, stamina=0),
        replace(ANN, id="ben"),
    )
    with writer_on(path, dice=Falls(9, 5)) as writer:
        before = saved(path)
        done(writer, OverdidIt(**asked(path)))
        assert saved(path) == before
        done(writer, OverdidIt(**asked(path)))
        *others, worse = saved(path).wounds
        assert (tuple(others), worse.level) == (before.wounds[:2], "Heavy")
        said = assert_refused_unchanged(writer, path, OverdidIt(**asked(path, "ben")))
    assert said.words == "Ann has no wound to make worse."


def test_a_death_foretold_waits_and_one_taken_back_adds_no_wound(
    tmp_path: Path,
) -> None:
    dying = hurt(wound("Incapacitating"), stamina=-3, incapacitated_penalty=2)
    fated = replace(
        dying,
        id="ben",
        virtues_and_flaws=(TakenEntry(id="vf_death_prophecy", copy_id="fate"),),
    )
    path = saga_on(tmp_path, TONIGHT, dying, fated)
    with writer_on(path, dice=Falls(2, 2, 2)) as writer:
        for who in ("ann", "ben"):
            done(writer, RecoveryRoll(**asked(path, who), wound_id="w-1"))
        assert saved(path, "ben").dead_on is None
        assert saved(path, "ben").incapacitated_penalty == 3
        done(writer, OverdidIt(**asked(path, "ben")))
        assert saved(path, "ben").incapacitated_penalty == 3
        assert saved(path).dead_on == TONIGHT
        done(writer, TakeBackDeath(**asked(path)))
        assert saved(path).dead_on is None
        assert [each.id for each in saved(path).wounds] == ["w-1"]
        # What they lost to it ends with it.
        done(writer, RemoveWound(**asked(path), wound_id="w-1"))
    assert saved(path).incapacitated_penalty == 0


def test_who_and_what_helps_is_only_for_the_living_in_play(tmp_path: Path) -> None:
    dead = hurt(wound("Light"), dead_on=TODAY, death_cause="injury")
    making = replace(ANN, id="new", name="Bea", play_state="In Creation")
    path = new_saga(tmp_path, dead, making, hurt(wound("Light"), id="ben"))
    aid = MagicalAid(name="Balm", bonus=4, first_day=TODAY, last_day=WEEK_ON)
    with writer_on(path) as writer:
        for who, said in (
            ("ann", "Ann is dead."),
            ("new", "Bea is still In Creation and can't be hurt."),
        ):
            for command in (
                SetMedics(**asked(path, who), chirurgeon=None),
                SetMagicalAid(**asked(path, who), aid=aid),
            ):
                assert assert_refused_unchanged(writer, path, command).words == said
        unknown = SetMedics(**asked(path, "ben"), specialization_fits=("w-9",))
        assert assert_refused_unchanged(writer, path, unknown).words == (
            "Ann has no such wound."
        )
        read = replace(unknown, read=RecordsRead({}), specialization_fits=("w-1",))
        assert_refused_unchanged(writer, path, read)
        # Nobody tends it, so there is nobody whose specialization it is.
        done(writer, replace(unknown, specialization_fits=("w-1",)))
        assert saved(path, "ben").chirurgeon is None


def test_whose_specialization_fits_goes_with_the_medic(tmp_path: Path) -> None:
    ill = replace(wound("Light", "w-2"), cause="disease")
    others = (replace(ANN, id=each) for each in ("med", "two"))
    path = saga_on(tmp_path, TODAY, hurt(wound("Light"), ill), *others)
    med, other = Medic(character_id="med"), Medic(character_id="two")

    def ticks(**by: Any) -> tuple[tuple[str, ...] | None, ...]:
        done(writer, SetMedics(**asked(path), **by))
        now = saved(path)
        return tuple(
            each and each.specialization_fits
            for each in (now.chirurgeon, now.physician)
        )

    with writer_on(path) as writer:
        both = {"chirurgeon": med, "physician": med}
        assert ticks(**both, specialization_fits=("w-1", "w-2")) == (("w-1",), ("w-2",))
        assert ticks(chirurgeon=med) == (("w-1",), ("w-2",))
        assert ticks(physician=other) == (("w-1",), ())
        assert ticks(specialization_fits=("w-2",)) == ((), ("w-2",))
        assert ticks(chirurgeon=None) == (None, ("w-2",))
        asks = SetMedics(
            **asked(path), chirurgeon=replace(med, specialization_fits=("w-1",))
        )
        assert_refused_unchanged(writer, path, asks)


def test_a_medic_since_deleted_can_be_taken_away(tmp_path: Path) -> None:
    gone = Medic(character_id="gone")
    path = saga_on(tmp_path, WEEK_ON, hurt(wound("Light"), chirurgeon=gone))
    heard: list[RollEvent] = []
    with writer_on(path, dice=Falls(5)) as writer:
        writer.on_roll(heard.append)
        done(writer, RecoveryRoll(**asked(path), wound_id="w-1"))
        assert "medic" not in {each.source_id for each in heard[0].roll.lines}
        done(writer, SetMedics(**asked(path), physician=None))
        assert saved(path).chirurgeon == gone
        done(writer, SetMedics(**asked(path), chirurgeon=None))
    assert saved(path).chirurgeon is None


def test_a_roll_is_made_once_when_it_falls_due(tmp_path: Path) -> None:
    path = saga_on(tmp_path, WEEK_ON, hurt(wound("Light")))
    with writer_on(path, dice=Falls(4)) as writer:
        once = RecoveryRoll(**asked(path), wound_id="w-1")
        done(writer, once)
        assert_refused_unchanged(writer, path, once, reason="stale")
        again = RecoveryRoll(**asked(path), wound_id="w-1")
        said = assert_refused_unchanged(writer, path, again).words
    assert said == "No Recovery roll waits for that wound."


#: Who can spend one Confidence Point on a roll.
BOLD: dict[str, Any] = {"type": "companion"}
DYING = hurt(wound("Incapacitating"), stamina=-3, **BOLD)


@pytest.mark.parametrize(
    ("patient", "overdid", "die", "did", "does", "told"),
    [
        (
            hurt(wound("Light"), **BOLD),
            False,
            2,
            ("Medium", 0),
            ("Light", 3),
            "of 6 for Ann's Light Wound: it got no worse.",
        ),
        (
            hurt(wound("Light"), **BOLD),
            False,
            6,
            ("Light", 3),
            None,
            "of 10 for Ann's Light Wound: it healed.",
        ),
        (
            hurt(wound("Light"), **BOLD),
            True,
            2,
            ("Medium", 0),
            ("Light", 0),
            "of 6 for Ann's Light Wound: it got no worse.",
        ),
        (
            DYING,
            False,
            2,
            ("dead", 0),
            ("Incapacitating", 1),
            "of 2 for Ann, Incapacitated: they live.",
        ),
    ],
    ids=["worse", "stable", "overdid it", "death"],
)
def test_confidence_settles_the_wound_again_from_the_new_total(
    tmp_path: Path,
    patient: Character,
    overdid: bool,
    die: int,
    did: tuple[str, int],
    does: tuple[str, int] | None,
    told: str,
) -> None:
    """DE p. 29: 3 more for the point."""

    def stands() -> tuple[str, int] | None:
        now = saved(path)
        if now.dead_on:
            return "dead", 0
        left = next(iter(now.wounds), None)
        return left and (left.level, left.bonus or now.incapacitated_penalty)

    path = saga_on(tmp_path, WEEK_ON, patient)
    with writer_on(path, dice=Falls(die)) as writer:
        roll: Command = RecoveryRoll(**asked(path), wound_id="w-1")
        made = done(writer, OverdidIt(**asked(path)) if overdid else roll)
        assert stands() == did
        spend = SpendConfidence(**asked(path), roll_id=made.roll_ids[0], points=1)
        done(writer, spend)
    assert (stands(), saved(path).confidence_spent) == (does, 1)
    assert words(path)[-1] == (
        f"Ann spent 1 Confidence Point on a roll. A Recovery roll {told}"
    )


@pytest.mark.parametrize(
    "since",
    [
        "botched",
        "removed",
        "date",
        "healed, then the date",
        "date set",
        "In Creation",
        "brought back",
        "dead of a later roll",
        "dead of another's roll",
    ],
)
def test_no_confidence_once_what_the_roll_did_no_longer_stands(
    tmp_path: Path, since: str
) -> None:
    """A roll that did the same harm since is no reason to undo it."""
    dying = since.startswith(("brought", "dead"))
    patient = replace(
        DYING if dying else hurt(wound("Light"), **BOLD), owner="ann-plays"
    )
    path = saga_on(tmp_path, WEEK_ON, patient)
    first = {"botched": (0, 0), "healed, then the date": (9,)}.get(since, (2,))
    player = Seat("ann-plays") if since.startswith("dead") else Desk()
    with writer_on(path, dice=Falls(*first, 2)) as writer:
        writer.admit("ann-plays", "player")
        asking: dict[str, Any] = asked(path) | {"actor": player}
        made = done(writer, RecoveryRoll(**asking, wound_id="w-1"))
        if since == "removed":
            done(writer, RemoveWound(**asked(path), wound_id="w-1"))
        elif since in ("date", "healed, then the date"):
            advance(writer, path, days_later(WEEK_ON, 1))
        elif since == "date set":
            to = days_later(WEEK_ON, 30)
            done(writer, SetDate(actor=Desk(), read=whole(path), target=to))
        elif since == "In Creation":
            back = replace(saved(path), play_state="In Creation")
            done(
                writer,
                Put(actor=Desk(), read=asked(path)["read"], record=back, words="Back."),
            )
        elif dying:
            done(writer, TakeBackDeath(**asked(path)))
            if since == "dead of a later roll":
                advance(writer, path, replace(WEEK_ON, night=True))
            elif since == "dead of another's roll":
                done(writer, OverdidIt(**asked(path)))
            assert bool(saved(path).dead_on) == (since != "brought back")
        asking = asked(path) | {"actor": player}
        spend = SpendConfidence(**asking, roll_id=made.roll_ids[0], points=1)
        said = assert_refused_unchanged(writer, path, spend).words
    assert said == {
        "botched": "Confidence can't be spent on a roll that botched.",
        "dead of a later roll": "Ann is dead.",
        "dead of another's roll": "Ann is dead.",
    }.get(since, "That roll can no longer have Confidence spent on it.")


def test_a_move_rests_at_each_roll_its_patient_may_spend_confidence_on(
    tmp_path: Path,
) -> None:
    """They spend or pass before the next roll is thrown (DE p. 29)."""
    two = (wound("Light", "a"), wound("Light", "b"))
    bold, plain = hurt(*two, **BOLD), replace(hurt(wound("Light")), id="ben")
    spent_up = replace(hurt(wound("Light"), **BOLD), id="cy", confidence_spent=3)
    path = saga_on(tmp_path, TODAY, bold, plain, spent_up)
    beyond = days_later(WEEK_ON, 1)
    heard: list[RollEvent] = []

    def moved() -> Applied:
        return done(writer, Advance(actor=Desk(), read=whole(path), target=beyond))

    def spend(roll_id: str) -> SpendConfidence:
        return SpendConfidence(**asked(path), roll_id=roll_id, points=1)

    with writer_on(path, dice=Falls(2, 2, 4, 4)) as writer:
        writer.on_roll(heard.append)
        first = moved()
        assert first.move is not None
        assert (first.move.reached, first.move.stopped) == (WEEK_ON, "confidence")
        assert "Ann" not in first.move.why
        assert [each.level for each in saved(path).wounds] == ["Medium", "Light"]
        done(writer, spend(first.roll_ids[0]))
        assert [(w.level, w.bonus) for w in saved(path).wounds] == [
            ("Light", 3),
            ("Light", 0),
        ]
        # To move again is to pass, and nobody else's roll stops it.
        second = moved()
        assert second.move is not None
        assert (second.move.reached, second.move.stopped) == (WEEK_ON, "confidence")
        for settled in (first, second):
            if settled is second:
                last = moved()
                assert last.move is not None and last.move.stopped == "target"
                assert last.roll_ids == ()
            said = assert_refused_unchanged(
                writer, path, spend(settled.roll_ids[0])
            ).words
            assert said == "That roll can no longer have Confidence spent on it."
    assert [each.id for each in heard] == [*first.roll_ids * 2, *second.roll_ids]
    assert {saved(path, who).wounds[0].bonus for who in ("ben", "cy")} == {3}


@pytest.mark.parametrize(
    ("faces", "stopped", "spends"),
    [((2,), "confidence", True), ((0, 0), "something due", False)],
    ids=["died", "botched"],
)
def test_a_point_may_save_someone_a_move_killed_but_for_a_botch(
    tmp_path: Path, faces: tuple[int, ...], stopped: str, spends: bool
) -> None:
    path = saga_on(tmp_path, TODAY, DYING)
    with writer_on(path, dice=Falls(*faces)) as writer:
        made = done(
            writer, Advance(actor=Desk(), read=whole(path), target=days_later(TODAY, 1))
        )
        assert made.move is not None and made.move.stopped == stopped
        assert (saved(path).dead_on, len(made.roll_ids)) == (TONIGHT, int(spends))
        if spends:
            spend = SpendConfidence(**asked(path), roll_id=made.roll_ids[0], points=1)
            done(writer, spend)
            assert saved(path).dead_on is None


def test_a_seasons_work_is_done_once_however_often_a_roll_stops_it(
    tmp_path: Path,
) -> None:
    """A roll on the season's last week holds the work back, and one on the next
    season's first morning comes after it."""
    summer = SagaDate(year=1220, month=6, day=1)
    since = days_later(summer, -7)
    ann = hurt(replace(wound("Light"), interval_from=days_later(since, -1)), **BOLD)
    ben = hurt(replace(wound("Light"), interval_from=since), **BOLD)
    path = saga_on(tmp_path, since, ann, replace(ben, id="ben"))
    worked: list[SagaDate] = []

    def work(working: Working) -> None:
        worked.append(working.saga.info().date)

    def on() -> Move:
        asks = AdvanceSeason(actor=Desk(), read=whole(path), steps=(work,))
        move = done(writer, asks).move
        assert move is not None and move.stopped == "confidence"
        return move

    with writer_on(path, dice=Falls(4, 4)) as writer:
        assert (on().reached, worked) == (days_later(summer, -1), [])
        assert (on().reached, worked) == (summer, [last_night(season_of(since))])
        advance(writer, path, days_later(summer, 1))
    assert len(worked) == 1


def test_an_epitaph_stays_with_the_dead_a_point_doesnt_save(tmp_path: Path) -> None:
    dying = replace(DYING, incapacitated_penalty=3)
    path = saga_on(tmp_path, WEEK_ON, dying)
    with writer_on(path, dice=Falls(2)) as writer:
        made = done(writer, RecoveryRoll(**asked(path), wound_id="w-1"))
        done(writer, SetEpitaph(**asked(path), text="She held the gate."))
        spend = SpendConfidence(**asked(path), roll_id=made.roll_ids[0], points=1)
        done(writer, spend)
    assert (saved(path).dead_on, saved(path).epitaph) == (WEEK_ON, "She held the gate.")


def test_a_stop_on_the_same_morning_leaves_short_term_fatigue_and_its_roll(
    tmp_path: Path,
) -> None:
    """No time has gone by, so nobody has rested (DE p. 404)."""
    ann = replace(ANN, short_term_fatigue=1, fatigue_counts_from=TODAY, **BOLD)
    ben = replace(hurt(wound("Light"), **BOLD), id="ben")
    path = saga_on(tmp_path, WEEK_ON, ann, ben)
    with writer_on(path, dice=Falls(9, 4)) as writer:
        tired = done(writer, FatigueRoll(**asked(path)))
        assert saved(path).short_term_fatigue == 1
        move = advance(writer, path, days_later(WEEK_ON, 1))
        assert (move.reached, move.stopped) == (WEEK_ON, "confidence")
        assert saved(path).short_term_fatigue == 1
        spend = SpendConfidence(**asked(path), roll_id=tired.roll_ids[0], points=1)
        done(writer, spend)
        assert advance(writer, path, days_later(WEEK_ON, 1)).stopped == "target"
        assert saved(path).short_term_fatigue == 0


@pytest.mark.parametrize("season", [False, True])
def test_a_stop_where_the_move_was_to_end_is_passed_by_the_next_one(
    tmp_path: Path, season: bool
) -> None:
    """On the last day asked for, or a new season's first morning, with another's
    roll still waiting there. Moving on passes on the first roll, though neither
    the date nor its patient's own wounds have changed since it."""
    morning = SagaDate(year=1220, month=6, day=1) if season else WEEK_ON
    since = days_later(morning, -7)
    ann = hurt(replace(wound("Light"), interval_from=since), **BOLD)
    path = saga_on(tmp_path, since, ann, replace(ann, id="ben"))
    with writer_on(path, dice=Falls(4, 4)) as writer:
        asking: dict[str, Any] = {"actor": Desk(), "read": whole(path)}
        first = done(
            writer,
            AdvanceSeason(**asking) if season else Advance(**asking, target=morning),
        )
        assert first.move is not None
        assert (first.move.reached, first.move.stopped) == (morning, "confidence")
        assert saved(path, "ben").wounds[0].bonus == 0
        second = advance(writer, path, days_later(morning, 1))
        assert (second.reached, second.stopped) == (morning, "confidence")
        assert saved(path, "ben").wounds[0].bonus == 3
        spend = SpendConfidence(**asked(path), roll_id=first.roll_ids[0], points=1)
        said = assert_refused_unchanged(writer, path, spend).words
        assert said == "That roll can no longer have Confidence spent on it."
        assert advance(writer, path, days_later(morning, 1)).stopped == "target"


@pytest.mark.parametrize("patient", [DYING, hurt(wound("Light"), **BOLD)])
def test_undo_gives_back_the_point_spent_on_a_moves_roll(
    tmp_path: Path, patient: Character
) -> None:
    path = saga_on(tmp_path, TODAY, patient)
    before = saved(path)
    with writer_on(path, dice=Falls(2)) as writer:
        move = Advance(actor=Desk(), read=whole(path), target=WEEK_ON)
        made = done(writer, move)
        assert saved(path).dead_on or saved(path).wounds != before.wounds
        spend = SpendConfidence(**asked(path), roll_id=made.roll_ids[0], points=1)
        done(writer, spend)
        spent = whole(path).change_counter
        done(writer, UndoAdvance(actor=Desk(), confirm_at=spent))
    assert saved(path) == before


def test_a_date_set_by_hand_begins_each_interval_again(tmp_path: Path) -> None:
    """The dead's too, who may be brought back."""
    dead = hurt(wound("Light"), id="ben", dead_on=TODAY, death_cause="injury")
    path = new_saga(
        tmp_path, hurt(wound("Light"), wound("Incapacitating", "w-2")), dead
    )
    target = days_later(TODAY, 40)
    with writer_on(path, dice=Falls()) as writer:
        done(writer, SetDate(actor=Desk(), read=whole(path), target=target))
    for who in ("ann", "ben"):
        assert {each.interval_from for each in saved(path, who).wounds} == {target}
    assert {each.day_taken for each in saved(path).wounds} == {TODAY}


@pytest.mark.parametrize("season", [False, True])
@pytest.mark.parametrize("who_rolls", ["allowed", "every"])
def test_with_their_own_dice_a_move_rests_at_each_roll_until_it_is_thrown(
    tmp_path: Path, season: bool, who_rolls: Any
) -> None:
    """Every roll that waits on a morning is thrown without moving the date, the
    first morning of a season's included."""
    morning = SagaDate(year=1220, month=6, day=1 if season else 10)
    since = days_later(morning, -7)
    wounds = tuple(
        replace(wound("Light", name), interval_from=since) for name in ("a", "b")
    )
    path = saga_on(tmp_path, since, hurt(*wounds), who_rolls=who_rolls)
    own = who_rolls == "allowed"
    with writer_on(path, dice=Falls()) as writer:
        moves: dict[str, Any] = {"actor": Desk(), "own_dice": own}
        moves["read"] = whole(path)
        onward = Advance(**moves, target=days_later(morning, 5))
        move = done(writer, AdvanceSeason(**moves) if season else onward).move
        assert move is not None
        assert (move.reached, move.stopped, move.worked) == (morning, "dice due", ())
        for name in ("a", "b"):
            again = Advance(
                actor=Desk(),
                read=whole(path),
                target=days_later(morning, 1),
                own_dice=own,
            )
            said = assert_refused_unchanged(writer, path, again).words
            assert said == "A roll already waits for its dice, so the date rests here."
            onto = AdvanceSeason(actor=Desk(), read=whole(path), own_dice=own)
            assert assert_refused_unchanged(writer, path, onto).words == said
            thrown = EnteredFaces(faces=(4,), mode="stress")
            done(writer, RecoveryRoll(**asked(path), wound_id=name, entered=thrown))
        assert {each.bonus for each in saved(path).wounds} == {3}
        assert advance(writer, path, days_later(morning, 1), own_dice=own).stopped == (
            "target"
        )


_WOUNDED = st.lists(
    st.tuples(st.sampled_from(WOUND_LEVELS), st.integers(0, 60)), max_size=4
)


@settings(max_examples=25)
@given(
    ann=_WOUNDED,
    ben=_WOUNDED,
    seed=st.integers(0, 1000),
    rests=st.sets(st.integers(1, 90), max_size=6),
)
@example(
    ann=[("Heavy", 0), ("Light", 3)],
    ben=[("Medium", 10), ("Light", 0)],
    seed=1,
    rests=set(range(1, 91)),
)
def test_a_season_in_one_move_is_the_same_as_in_many_and_undo_gives_it_back(
    ann: list[tuple[WoundLevel, int]],
    ben: list[tuple[WoundLevel, int]],
    seed: int,
    rests: set[int],
) -> None:
    def person(
        who: str, taken: list[tuple[WoundLevel, int]], **changed: Any
    ) -> Character:
        return replace(
            hurt(
                *(
                    replace(
                        wound(level, f"w-{n}"),
                        day_taken=days_later(TODAY, -ago),
                        interval_from=days_later(TODAY, -ago),
                    )
                    for n, (level, ago) in enumerate(taken)
                )
            ),
            id=who,
            **changed,
        )

    def held(path: Path) -> tuple[SagaInfo, list[Character]]:
        with SagaReader.open(path) as saga:
            return saga.info(), [each.record for each in saga.find(Character)]

    people = (person("ann", ann), person("ben", ben, **BOLD))
    ends = last_night(season_of(TODAY))
    rested = [days_later(TODAY, each) for each in sorted(rests)]
    left: list[object] = []
    with tempfile.TemporaryDirectory() as folder:
        for name, targets in (("One", [ends]), ("Many", [*rested, ends])):
            info = replace(INFO, name=name)
            path = new_saga(Path(folder), *people, info=info)
            with writer_on(path, dice=SeededDice(seed)) as writer:
                for target in targets:
                    # A move stopped on the way is asked for again.
                    while held(path)[0].date < target:
                        advance(writer, path, target)
                info, people_then = held(path)
                left.append((info.date, people_then))
                before = held(path)
                done(writer, AdvanceSeason(actor=Desk(), read=whole(path)))
                done(writer, UndoAdvance(actor=Desk()))
                assert held(path) == before
    assert left[0] == left[1]
