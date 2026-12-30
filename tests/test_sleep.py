"""A night's sleep with Night Terrors or a Sleep Disorder, at the Command seam:
what is rolled, what the morning does, and what can't be rolled.

Book cited: Ars Magica Fifth Edition: Definitive Edition, pp. 29, 138-139, 144,
403-404
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, Falls, assert_refused_unchanged, new_saga, writer_on
from rules_kit import wound

from armarius.calendarium import days_later
from armarius.commands import (
    Advance,
    Applied,
    Command,
    Desk,
    FatigueLost,
    RecordsRead,
    Rest,
    RollTonightsSleep,
    SetDate,
    SingleWriter,
    SpendConfidence,
    TakeBackDeath,
    WholeSaga,
)
from armarius.records import Character, SagaDate, TakenEntry
from armarius.rules import counting_from
from armarius.store import SagaReader

TODAY = INFO.date
TOMORROW = days_later(TODAY, 1)
NEXT_DAY = days_later(TODAY, 2)
TERRORS = "vf_night_terrors"
DISORDER = "vf_sleep_disorder"


def sleeper(flaw: str = TERRORS, **changed: Any) -> Character:
    held = (TakenEntry(id=flaw, copy_id="f"),) if flaw else ()
    ann = Character(id="ann", name="Ann", virtues_and_flaws=held, **changed)
    return counting_from(ann, TODAY)


def saved(path: Path) -> Character:
    with SagaReader.open(path) as saga:
        return saga.get(Character, "ann").record


def last_words(path: Path) -> str:
    with SagaReader.open(path) as saga:
        return list(saga.diary())[-1].words


def asked(path: Path) -> dict[str, Any]:
    with SagaReader.open(path) as saga:
        read = RecordsRead({"ann": saga.get(Character, "ann").version})
    return {"actor": Desk(), "read": read, "character_id": "ann"}


def done(writer: SingleWriter, command: Command) -> Applied:
    result = writer.submit(command).result(10)
    assert isinstance(result, Applied), result
    return result


def advance(writer: SingleWriter, path: Path, target: SagaDate) -> SagaDate:
    with SagaReader.open(path) as saga:
        read = WholeSaga(saga.change_counter)
    move = done(writer, Advance(actor=Desk(), read=read, target=target)).move
    assert move is not None
    return move.reached


@pytest.mark.parametrize(
    ("who", "events", "adds", "needs"),
    [
        (sleeper(), 0, 0, 9),
        (sleeper(), -3, -3, 9),
        # Their Fatigue penalty lowers the Ease Factor, and nothing else (DE p.
        # 139); a wound's comes off the roll (DE p. 404).
        (sleeper(long_term_fatigue=3), 0, 0, 6),
        (sleeper(wounds=(wound("Medium"),)), -1, -4, 9),
        # Unconscious has no number to take off (DE p. 403).
        (sleeper(long_term_fatigue=5), 0, 0, 9),
        # Of a Sleep Disorder's roll the book says no such thing, so both come
        # off it (DE pp. 144, 403-404).
        (sleeper(DISORDER), 0, 0, 6),
        (sleeper(DISORDER, long_term_fatigue=2), 0, -1, 6),
        (sleeper(DISORDER, short_term_fatigue=3), 0, -3, 6),
        (sleeper(DISORDER, wounds=(wound("Medium"),)), 0, -3, 6),
    ],
)
def test_what_a_roll_to_sleep_adds_and_has_to_reach(
    tmp_path: Path, who: Character, events: int, adds: int, needs: int
) -> None:
    for face, sleep in ((needs - adds, "sound"), (needs - adds - 1, "bad")):
        path = new_saga(tmp_path, who, info=replace(INFO, name=sleep))
        # Past 9, a 1 first doubles the next die.
        faces = (1, -(-face // 2)) if face > 9 else (face,)
        with writer_on(path, dice=Falls(*faces)) as writer:
            (made,) = done(
                writer, RollTonightsSleep(**asked(path), events=events)
            ).rolls
        assert made.target is not None
        assert (sum(line.amount for line in made.lines), made.target.amount) == (
            adds,
            needs,
        )
        if len(faces) == 1:
            assert saved(path).tonights_sleep == sleep


def test_a_zero_may_botch_against_terrors_and_never_for_a_sleep_disorder(
    tmp_path: Path,
) -> None:
    for flaw, faces in ((TERRORS, (0, 0)), (DISORDER, (0,))):
        path = new_saga(tmp_path, sleeper(flaw), info=replace(INFO, name=flaw))
        dice = Falls(*faces)
        with writer_on(path, dice=dice) as writer:
            (made,) = done(writer, RollTonightsSleep(**asked(path))).rolls
        assert (made.botched, dice.left) == (flaw == TERRORS, [])
        assert saved(path).tonights_sleep == "bad"


@pytest.mark.parametrize(
    ("who", "events", "said"),
    [
        (sleeper(""), 0, "sleeps soundly without a roll"),
        (sleeper(), -4, "from 0 to 3"),
        (sleeper(), 1, "from 0 to 3"),
        (sleeper(DISORDER), -1, "only a roll against terrors"),
        (sleeper(DISORDER, long_term_fatigue=3), 0, "from sheer exhaustion"),
        (
            sleeper(long_term_fatigue=5, night_terrors_sleeping_until=TOMORROW),
            0,
            "in a deep, dreamless sleep",
        ),
        (sleeper(tonights_sleep="sound"), 0, "already rolled for"),
        (sleeper(play_state="In Creation"), 0, "In Creation"),
    ],
)
def test_a_roll_to_sleep_nobody_has_to_make_is_refused(
    tmp_path: Path, who: Character, events: int, said: str
) -> None:
    path, dice = new_saga(tmp_path, who), Falls(5)
    with writer_on(path, dice=dice) as writer:
        roll = RollTonightsSleep(**asked(path), events=events)
        assert_refused_unchanged(
            writer, path, roll, reason="invalid", match=said, dice=dice
        )


@pytest.mark.parametrize(
    ("who", "face", "until", "lost", "said"),
    [
        (sleeper(long_term_fatigue=2), 9, TOMORROW, 1, "Ann slept soundly."),
        (sleeper(long_term_fatigue=1), 2, TOMORROW, 2, "Ann slept poorly."),
        # The night after counts as any other.
        (sleeper(long_term_fatigue=1), 2, NEXT_DAY, 1, "Ann rested for the night."),
        # Three lost let them sleep, so two are the most to roll with.
        (sleeper(DISORDER, long_term_fatigue=2), 5, TOMORROW, 3, "Ann slept poorly."),
        # A bad night costs a level even where a good one gives none back.
        (sleeper(not_resting=True), 2, NEXT_DAY, 1, "Ann slept poorly."),
        (sleeper(baneful_circumstances=True), 2, NEXT_DAY, 1, "Ann slept poorly."),
    ],
)
def test_the_morning_does_what_the_nights_sleep_did(
    tmp_path: Path, who: Character, face: int, until: SagaDate, lost: int, said: str
) -> None:
    path = new_saga(tmp_path, who)
    with writer_on(path, dice=Falls(face)) as writer:
        done(writer, RollTonightsSleep(**asked(path)))
        advance(writer, path, replace(TODAY, night=True))
        assert saved(path).tonights_sleep is not None
        assert advance(writer, path, until) == until
    now = saved(path)
    assert (now.long_term_fatigue, now.tonights_sleep) == (lost, None)
    with SagaReader.open(path) as saga:
        assert any(entry.words.startswith(said) for entry in saga.diary())


@pytest.mark.parametrize("ends", ["woke", "set by hand", "date set"])
def test_a_string_of_terrors_ends_in_a_day_and_a_night_asleep(
    tmp_path: Path, ends: str
) -> None:
    """They wake Winded (DE p. 139), however much they had lost."""
    path = new_saga(tmp_path, sleeper(long_term_fatigue=4))
    with writer_on(path, dice=Falls(2)) as writer:
        done(writer, RollTonightsSleep(**asked(path)))
        # It stops the move, as anyone who falls Unconscious does.
        assert advance(writer, path, days_later(TODAY, 9)) == TOMORROW
        asleep = saved(path)
        assert asleep.long_term_fatigue == 5
        assert asleep.night_terrors_sleeping_until == NEXT_DAY
        if ends == "set by hand":
            up = FatigueLost(short_term=0, long_term=4)
            done(writer, Rest(**asked(path), to=up))
            assert saved(path).night_terrors_sleeping_until is None
            return
        wakes = NEXT_DAY
        if ends == "date set":
            to = days_later(TODAY, 30)
            with SagaReader.open(path) as saga:
                read = WholeSaga(saga.change_counter)
            done(writer, SetDate(actor=Desk(), read=read, target=to))
            wakes = days_later(to, 1)
        advance(writer, path, replace(days_later(wakes, -1), night=True))
        assert saved(path).long_term_fatigue == 5
        advance(writer, path, wakes)
    now = saved(path)
    assert (now.long_term_fatigue, now.night_terrors_sleeping_until) == (1, None)


def test_days_dead_leave_no_night_or_reserves_behind(tmp_path: Path) -> None:
    ann = sleeper(
        long_term_fatigue=5,
        tonights_sleep="bad",
        night_terrors_sleeping_until=NEXT_DAY,
        reserves_on=True,
        dead_on=TODAY,
        death_cause="injury",
    )
    path = new_saga(tmp_path, ann)
    with writer_on(path) as writer:
        advance(writer, path, days_later(TODAY, 9))
        done(writer, TakeBackDeath(**asked(path)))
    back = saved(path)
    assert (back.tonights_sleep, back.night_terrors_sleeping_until) == (None, None)
    assert (back.reserves_on, back.reserves_used_on) == (False, TODAY)


def test_waking_with_nothing_to_count_leaves_no_day_to_count_from(
    tmp_path: Path,
) -> None:
    asleep = sleeper(
        long_term_fatigue=4,
        short_term_fatigue=1,
        not_resting=True,
        night_terrors_sleeping_until=TOMORROW,
    )
    path = new_saga(tmp_path, asleep)
    with writer_on(path) as writer:
        advance(writer, path, replace(TODAY, night=True))
    up = saved(path)
    assert (up.night_terrors_sleeping_until, up.fatigue_counts_from) == (None, None)


@pytest.mark.parametrize("since", ["", "evening", "slept", "date set"])
def test_confidence_changes_how_they_sleep_until_the_night_is_over(
    tmp_path: Path, since: str
) -> None:
    path = new_saga(tmp_path, sleeper(type="companion"))
    with writer_on(path, dice=Falls(6)) as writer:
        made = done(writer, RollTonightsSleep(**asked(path)))
        assert saved(path).tonights_sleep == "bad"
        if since in ("evening", "slept"):
            to = replace(TODAY, night=True) if since == "evening" else TOMORROW
            advance(writer, path, to)
        elif since:
            with SagaReader.open(path) as saga:
                read = WholeSaga(saga.change_counter)
            done(writer, SetDate(actor=Desk(), read=read, target=NEXT_DAY))
        spend = SpendConfidence(**asked(path), roll_id=made.roll_ids[0], points=1)
        if since:
            assert_refused_unchanged(writer, path, spend, match="can no longer")
            return
        done(writer, spend)
        assert saved(path).tonights_sleep == "sound"
        assert last_words(path).endswith("Ann will sleep soundly tonight.")
