"""Revealing one Secret to the troupe: marked revealed this season, with a
dated line in each troupe covenant's Diary naming the record and the
Secret; taking it back unmarks it and takes that line out.

Kept below the forms, so a story's stage reveals what it gives away
(stories.py) the same way as a record's own Reveal (forms/reveal.py)."""

from __future__ import annotations

from typing import Any

from . import viewing, world
from .markup import fit
from .models import CovenantDiaryEntry, Saga, Secret

#: How a reveal's Diary line is named: "Revealed: Gottfried of Arnsberg".
REVEALED = "Revealed: "
#: How wide a Secret's title is shown in a list.
TITLE_WIDTH = 34


def title_of(secret: Secret) -> str:
    """The secret's title, or for an untitled one its first words."""
    if secret.title.strip():
        return secret.title.strip()
    first = " ".join(secret.text.split())
    return fit(first, TITLE_WIDTH) if first else "(untitled)"


def state_text(secret: Secret) -> str:
    """ "Revealed Spring 1221", or "Not revealed"."""
    if not secret.revealed:
        return "Not revealed"
    return f"Revealed {world.when_text(secret.revealed_year, secret.revealed_season)}"


def secret_name(record: Any, secret: Secret) -> str:
    """The secret named with its record: "Lord Otto: Debt"."""
    return f"{record.name}: {title_of(secret)}"


def _line_name(record: Any, secret: Secret) -> str:
    return REVEALED + secret_name(record, secret)


def set_revealed(saga: Saga, record: Any, secret: Secret, on: bool) -> None:
    """Mark `secret` of `record` revealed this season (writing its line in
    each troupe covenant's Diary) or not (taking those lines out)."""
    if secret.revealed == on:
        return
    name = _line_name(record, secret)
    covenants = world.player_covenants(saga)
    if on:
        secret.revealed_year = saga.current_year
        secret.revealed_season = saga.current_season
        for covenant in covenants:
            covenant.diary.append(
                CovenantDiaryEntry(
                    saga.current_year,
                    saga.current_season,
                    name,
                    secret.text.strip(),
                    about=viewing.about(record),
                )
            )
        return
    secret.revealed_year, secret.revealed_season = None, ""
    for covenant in covenants:
        covenant.diary[:] = [
            e
            for e in covenant.diary
            if not (e.name == name and e.about == viewing.about(record))
        ]
