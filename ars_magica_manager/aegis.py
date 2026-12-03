"""A covenant's Aegis of the Hearth over time: it is lost when the
covenant moves (mobile_covenants), and a cast Aegis lapses after a Year.
Its Duration is Year, until the fourth equinox or solstice after its
casting (DE p. 304), so an Aegis cast in a season lapses when the saga
reaches that season a year on; Advance Season says so the season before.
Recasting replaces it and starts a new Year (DE pp. 304, 371; errata
p. 32). A typed Aegis with no date never lapses.

Pattern: Temporal Property, a dated value checked by one function at
season advance, as tribunal_terms' rulings with a term are.
"""

from __future__ import annotations

from .commands import notes
from .markup import escape
from .models import SEASONS, Covenant, CovenantDiaryEntry, Saga, season_order

DEFENCE = "Defence & Magic"


def lost(covenant: Covenant, year: int, season: str, why: str) -> list[str]:
    """Drop its Aegis to nothing, forgetting when it was cast and its
    natives, saying so in the Diary; nothing to say without one. Returns
    the line to tell (markup)."""
    level = covenant.aegis_of_the_hearth
    if not level:
        return []
    covenant.aegis_of_the_hearth = 0
    covenant.aegis_penetration = 0
    covenant.aegis_cast_year, covenant.aegis_cast_season = None, ""
    covenant.aegis_participant_ids = []
    text = f"Its Aegis of the Hearth, level {level}, is gone: {why}"
    covenant.diary.append(
        CovenantDiaryEntry(
            year, season, "The Aegis of the Hearth", text, category=DEFENCE
        )
    )
    return notes(f"{escape(covenant.name)}: {escape(text)}")


def lapses(covenant: Covenant) -> int | None:
    """When its Aegis lapses, as a season that sorts by date; None for no
    Aegis, or one with no date cast."""
    if (
        not covenant.aegis_of_the_hearth
        or covenant.aegis_cast_year is None
        or covenant.aegis_cast_season not in SEASONS
    ):
        return None
    return season_order(
        season=covenant.aegis_cast_season, year=covenant.aegis_cast_year + 1
    )


def come_due(saga: Saga) -> list[str]:
    """After the date moves on: each Aegis lapsing next season is told,
    and each whose Year is up is lost. Returns the lines to tell
    (markup)."""
    now = season_order(season=saga.current_season, year=saga.current_year)
    lines: list[str] = []
    for covenant in saga.covenants:
        when = lapses(covenant)
        if when is None:
            continue
        if when <= now:
            lines += lost(
                covenant, saga.current_year, saga.current_season, "its Year is up."
            )
        elif when == now + 1:
            lines.append(
                escape(
                    f"The Aegis of the Hearth at {covenant.name} lapses next season."
                )
            )
    return lines
