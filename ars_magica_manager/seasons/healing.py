"""The season's healing: every wounded character's Recovery rolls, their
bruises' residual wounds, and Fatigue rested away (rules.recovery,
rules.harm), then the Conditions the season's end outlasts ended
(rules.conditions.season_end), each written in the Diary."""

from __future__ import annotations

import random
import re

from .. import entered_dice
from ..models import Character, DiaryEntry, Saga, SeasonRecordLine
from ..rules import body, conditions, disease, recovery
from ..world import takes_part_in_play


def days_remaining(saga: Saga) -> int:
    return max(0, recovery.DAYS - saga.season_day)


def pass_days(saga: Saga, days: int, rng: random.Random) -> None:
    """Play whole days for the troupe without advancing the season."""
    if not 1 <= days <= days_remaining(saga):
        raise ValueError("Choose a number of days within the current season.")
    _play_days(saga, days, rng, season_end=False)
    saga.season_day += days


def season_healing(saga: Saga, rng: random.Random) -> list[SeasonRecordLine]:
    """Play the rest of the season and expire Conditions at its end."""
    return _play_days(saga, days_remaining(saga), rng, season_end=True)


def _play_days(
    saga: Saga,
    days: int,
    rng: random.Random,
    *,
    season_end: bool,
) -> list[SeasonRecordLine]:
    patients = [
        character
        for character in saga.characters
        if takes_part_in_play(character) and not character.wounds.dead
    ]
    sick = {c.id for c in patients if c.wounds.diseases}
    results = recovery.advance_recoveries(saga, patients, days, rng)

    ended = (
        {c.id: conditions.season_end(c) for c in saga.characters} if season_end else {}
    )
    lines: list[SeasonRecordLine] = []
    for character in patients:
        played = results[character.id]
        closing = ended.get(character.id, [])
        if not played.rolls and not closing:
            continue
        if played.died_of_disease:
            summary = "died of disease"
        elif played.died:
            summary = "died of their wounds"
        else:
            summary = _left(character) if played.rolls else "Conditions end"
        rules = [
            recovery.SOURCE,
            *([disease.SOURCE] if character.id in sick else []),
            conditions.AID_SOURCE,
        ]
        closing = [f"Day {recovery.DAYS}: {line}" for line in closing]
        written = _worse_runs_folded(played.rolls, set(played.dice_marks))
        for index, (entered, by_app) in played.dice_marks.items():
            written[index] = entered_dice.marked(written[index], entered, by_app=by_app)
        details = "\n".join(
            [*filter(None, written), *closing, f"Rule: {'; '.join(rules)}"]
        )
        character.diary.append(
            DiaryEntry(
                year=saga.current_year,
                season=saga.current_season,
                name=f"Recovery: {summary}",
                details=details,
                activity="Recovery",
            )
        )
        lines.append(
            SeasonRecordLine(
                character.id,
                character.name,
                character.covenant_id,
                "Recovery",
                "",
                summary,
            )
        )
    return lines


#: An Incapacitated character's twice-daily roll that leaves them no better.
_WORSE = re.compile(r"Day (?P<day>[\d.]+): Worse \((?P<total>-?\d+)\)")


def _worse_runs_folded(rolls: list[str], marked: set[int]) -> list[str]:
    """The Diary's lines, a run of two or more "Worse" rolls as one line on
    its first roll's place and "" on the rest (so `marked`, the rolls with
    dice entered, keep their places and are never folded)."""
    written = list(rolls)
    run: list[tuple[int, re.Match[str]]] = []

    def fold() -> None:
        if len(run) > 1:
            totals = [int(found["total"]) for _, found in run]
            written[run[0][0]] = (
                f"Days {run[0][1]['day']}–{run[-1][1]['day']}: Worse on "
                f"{len(run)} rolls (totals {min(totals)} to {max(totals)})"
            )
            for index, _ in run[1:]:
                written[index] = ""
        run.clear()

    for index, line in enumerate(rolls):
        found = _WORSE.fullmatch(line)
        if found is None or index in marked:
            fold()
        else:
            run.append((index, found))
    fold()
    return written


def _left(character: Character) -> str:
    """What the season's healing leaves: the wounds by level and the
    diseases, or "healed"."""
    left = body.states(character.wounds)
    return (
        ", ".join(
            [
                *(
                    f"{sum(s.severity == sev for s in left)} {sev.title()}"
                    for sev in recovery.SEVERITIES
                    if any(s.severity == sev for s in left)
                ),
                *(f"{d.name} ({d.level})" for d in character.wounds.diseases),
            ]
        )
        or "healed"
    )
