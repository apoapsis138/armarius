"""Next Blow in a test: in a new fight its Initiative step runs first,
as the desktop runs it, then the form it opens."""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import Any

from ars_magica_manager import fights
from ars_magica_manager.commands import Act, Form, Outcome, Question, Then, drive
from ars_magica_manager.models import Fight, Saga


def blow_form(saga: Saga, fight: Fight, rng: random.Random | None = None) -> Form:
    """Next Blow's form for the turn `fight` is at, Initiative rolled
    first with `rng` when the fight is new (the app rolling the dice)."""
    step = fights.next_blow(saga, fight, rng)
    if isinstance(step, Act):
        kept = step.apply()
        assert isinstance(kept, Then)
        step = kept.step
    assert isinstance(step, Form)
    return step


def run(step: object, ask: Callable[[Question], Any]) -> Outcome:
    """`step` run as the desktop runs it: a kept step (Then) goes on to
    the step it names."""
    outcome = drive(step, ask)
    while isinstance(outcome, Then):
        outcome = drive(outcome.step, ask)
    return outcome
