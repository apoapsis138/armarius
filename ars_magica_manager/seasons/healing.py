"""The season's healing: every wounded character's Recovery rolls, their
bruises' residual wounds, and Fatigue rested away (rules.recovery,
rules.harm), then the Conditions the season's end outlasts ended
(rules.conditions.season_end), each written in the Diary."""

from __future__ import annotations

import random

from ..models import Character, DiaryEntry, Saga, SeasonRecordLine
from ..rules import conditions, disease, harm, recovery
from ..rules import living as living_rules
from ..world import takes_part_in_play
from . import chance


def season_healing(saga: Saga, rng: random.Random) -> list[SeasonRecordLine]:
    """This season's healing for every character in play: a record line for
    each one who had wounds to heal."""
    lines: list[SeasonRecordLine] = []
    for character in saga.characters:
        if not takes_part_in_play(character) or character.wounds.dead:
            conditions.season_end(character)
            continue
        bruised = harm.heal_bruises(character)
        had = bool(recovery.states(character.wounds))
        sick = bool(character.wounds.diseases)
        living = living_rules.living_conditions(saga, character) if sick else 0
        before = chance.counted(rng)
        with chance.rolling(rng, f"{character.name}'s disease"):
            illness = disease.season(saga, character, living, rng) if sick else []
        died_of_disease = character.wounds.dead
        with chance.rolling(rng, f"{character.name}'s recovery"):
            played = (
                recovery.Season(died=True)
                if died_of_disease
                else recovery.season(saga, character, rng)
            )
        ended = conditions.season_end(character)
        healing = had or bruised or sick
        if not healing and not ended:
            continue
        tail = [] if died_of_disease else [recovery.season_text(character, played)]
        details = chance.marked_since(
            "\n".join(
                line for line in [*bruised, *illness, *tail, *ended] if line
            ).strip(),
            rng,
            before,
        )
        if not healing:
            summary = "Conditions end"
        elif died_of_disease:
            summary = "died of disease"
        elif played.died:
            summary = "died of their wounds"
        else:
            summary = _left(character)
        rules = [
            *([recovery.SOURCE] if healing else []),
            *([disease.SOURCE] if sick else []),
            *([conditions.AID_SOURCE] if ended else []),
        ]
        character.diary.append(
            DiaryEntry(
                year=saga.current_year,
                season=saga.current_season,
                name=f"Recovery: {summary}",
                details=f"{details}\nRule: {'; '.join(rules)}",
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


def _left(character: Character) -> str:
    """What the season's healing leaves: the wounds by level and the
    diseases, or "healed"."""
    left = recovery.states(character.wounds)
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
