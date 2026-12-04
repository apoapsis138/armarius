"""Wizard's Twilight held for the player while a season is played: the
Warping a season's rules give (a laboratory Disaster's, everyone's in the
lab; a botch studying vis; a stabilized Discovery's) is added as it plays,
but where it takes a magus to the edge of Twilight their answer, resist or
enter willingly (DE p. 228), waits until the season's plans are applied,
when Advance Time asks it (forms.warping_response.season_asked), before
the rest of the season plays.

Only while `holding` (seasons.start_season): elsewhere, and for any
answer that isn't Wizard's Twilight (a tradition's, or points below the
trigger), the answer is rolled at once, as before (seasons.gain_warping).

An infernalist's Vituperation, which they may accept without the roll
(RoP: The Infernal p. 95), is held and asked the same way.

A Disaster's wounds wait with a held Wizard's Twilight: a magus who
chooses not to resist enters Twilight before the Disaster's other
effects, and so takes none of its personal damage (`SOURCE`); others
suffer as their tradition does, wounds and all."""

from __future__ import annotations

import random
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

from ..models import Character, Saga
from ..rules import realm_warping
from .character_effects import Warped, add_warping, respond_to_warping

SOURCE = (
    "Ars Magica Definitive Edition, Wizard's Twilight, p. 228; Laboratory "
    "Disasters, p. 275; Errata, p. 31"
)


@dataclass
class Held:
    """Warping Points added as a season played that risk Wizard's
    Twilight, whose answer waits: whose, the points (`warped`), the aura
    where it happened, where the points came from ("a Disaster in Tower"),
    and the wounds the same event deals them, kept until the answer
    (Heavy Wounds, and whether it Incapacitates)."""

    character_id: str
    warped: Warped
    aura: int
    came_from: str
    heavy_wounds: int = 0
    incapacitated: bool = False

    @property
    def spares_wounds(self) -> bool:
        """Whether entering willingly spares the same event's wounds: only
        Wizard's Twilight, entered before a Disaster's other effects."""
        return self.warped.answer == realm_warping.MAGIC

    @property
    def has_wounds(self) -> bool:
        """Whether wounds wait with it, which entering willingly spares."""
        return bool(self.heavy_wounds or self.incapacitated)


def wound(
    person: Character,
    held: Held | None,
    *,
    heavy: int = 0,
    incapacitated: bool = False,
) -> None:
    """A Disaster's wounds for `person`: kept on their `held` Wizard's
    Twilight until it is answered, else dealt at once (another answer
    held, Vituperation, spares no wounds: SOURCE)."""
    if held is not None and held.spares_wounds:
        held.heavy_wounds += heavy
        held.incapacitated |= incapacitated
    else:
        person.wounds.heavy += heavy
        person.wounds.incapacitated |= incapacitated


_HELD: ContextVar[list[Held] | None] = ContextVar("twilight_held", default=None)


@contextmanager
def holding() -> Iterator[list[Held]]:
    """While a season is played: the Twilight each `warp` risks is held
    in the list given, for the player to answer once it is played."""
    held: list[Held] = []
    token = _HELD.set(held)
    try:
        yield held
    finally:
        _HELD.reset(token)


def warp(
    saga: Saga,
    character_id: str,
    points: int,
    rng: random.Random,
    *,
    aura: int,
    came_from: str,
    opened: bool = False,
) -> Held | None:
    """A season's Warping Points for the character (seasons.add_warping):
    while `holding`, Twilight they risk is held for the player (returned);
    any other answer, or Twilight outside a held season, is rolled at once
    with `rng` (None returned)."""
    character = saga.character(character_id)
    if character is None:
        return None
    warped = add_warping(saga, character, points, opened=opened)
    held = _HELD.get()
    if warped.asks and held is not None:
        found = Held(character_id, warped, aura, came_from)
        held.append(found)
        return found
    respond_to_warping(saga, character, warped, rng, aura=aura)
    return None


def answer_held(
    saga: Saga, held: Held, rng: random.Random, *, enter: bool
) -> list[str]:
    """The player's answer to `held`: roll to resist Wizard's Twilight, or
    `enter` it willingly, with no roll to avoid it (DE p. 228). Entering
    spares them the same event's wounds; resisting takes them (DE p. 275).
    The answer's lines, in the Warping's Diary entry too."""
    character = saga.character(held.character_id)
    if character is None:
        return []
    after: list[str] = []
    if held.has_wounds and enter:
        after.append(
            f"{character.name} enters Twilight before the Disaster's other "
            "effects and takes none of its wounds (DE p. 275)."
        )
    elif held.has_wounds:
        wound(
            character,
            None,
            heavy=held.heavy_wounds,
            incapacitated=held.incapacitated,
        )
    return respond_to_warping(
        saga, character, held.warped, rng, aura=held.aura, enter=enter, after=after
    )
