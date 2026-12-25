"""The experience a Virtue gives as a character is made, which is a budget of
its own beside those of the stages of their life.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- Baccalaureus: p. 71
- Falconer: p. 80
- Magister in Artibus: p. 93
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from conftest import ref
from creation_kit import (  # noqa: F401
    drop,
    everything,
    held,
    path_fixture,
    send,
    step_of,
    strict_fixture,
    writer_fixture,
)

from armarius.commands import (
    AbilitySpend,
    Applied,
    Command,
    FinishCreation,
    RefundCreationXp,
    Refused,
    Result,
    SetCreationXp,
    SingleWriter,
    SpendCreationXp,
    TakeVirtueOrFlaw,
)

LATIN = ("ab_dead_language", "Latin")
BRAWL = ("ab_brawl", "")

Ask = Callable[..., Result]


@pytest.fixture(name="ask")
def ask_fixture(path: Path, writer: SingleWriter) -> Ask:
    def ask(command: Callable[..., Command], **asked: Any) -> Result:
        return send(writer, path, command, **asked)

    return ask


def spend(ask: Ask, budget: str, ability: tuple[str, str], amount: int) -> Result:
    target, detail = ability
    return ask(
        SpendCreationXp, budget=budget, target=target, detail=detail, amount=amount
    )


@pytest.mark.parametrize(
    ("status", "name", "gives", "page", "buys", "never"),
    [
        ("vf_magister_in_artibus", "Magister in Artibus", 240, 93)
        + (("ab_teaching", ""), BRAWL),
        ("vf_baccalaureus", "Baccalaureus", 90, 71)
        + (LATIN, ("ab_dead_language", "Ancient Greek")),
        ("vf_falconer", "Falconer", 50, 80)
        + (("ab_profession", "falconer"), ("ab_profession", "Marshal")),
    ],
)
def test_a_virtues_experience_is_a_budget_of_its_own(
    ask: Ask,
    writer: SingleWriter,
    path: Path,
    strict: bool,
    status: str,
    name: str,
    gives: int,
    page: int,
    buys: tuple[str, str],
    never: tuple[str, str],
):
    """What it buys takes nothing from a stage. What it may not buy is saved and
    marked, and so is all it bought once the Virtue is dropped."""
    unheld = everything(path)
    refused = spend(ask, status, buys, 5)
    assert isinstance(refused, Refused) and name in refused.words
    none, unknown = (spend(ask, i, buys, 5) for i in ("vf_tough", "vf_nothing"))
    assert isinstance(none, Refused) and isinstance(unknown, Refused)
    assert none.words == unknown.words and "vf_" not in none.words
    assert everything(path) == unheld

    assert isinstance(ask(TakeVirtueOrFlaw, entry=ref(status)), Applied)
    result = spend(ask, status, buys, gives)
    step, later = step_of(result, name), step_of(result, "Later Life")
    assert step and step.mark == "✔" and step.citation.page == page
    assert step.budget and step.budget.total == 0
    assert later and later.budget and later.budget.total == 225

    over = step_of(spend(ask, status, buys, 1), name)
    assert over and over.mark == "✘" and "1 experience point too many" in over.words
    assert isinstance(ask(RefundCreationXp, line=1), Applied)
    assert isinstance(ask(RefundCreationXp, line=0), Applied)

    result = spend(ask, status, never, gives)
    step = step_of(result, name)
    assert step and step.mark == "✘" and "can't be spent on" in step.words
    ended = ask(FinishCreation)
    assert isinstance(ended, Refused if strict else Applied)
    if not strict:
        return

    row = AbilitySpend(target=never[0], detail=never[1], amount=0)
    cleared = ask(SetCreationXp, budget=status, spends=(row,))
    assert (step := step_of(cleared, name)) and step.mark == "✔"
    spend(ask, status, buys, 10)
    assert isinstance(drop(writer, path, status), Applied)
    dropped = step_of(ask(FinishCreation), name)
    assert dropped and dropped.mark == "✘" and dropped.budget
    assert dropped.budget.total == -10
    returned = ask(RefundCreationXp, line=0)
    assert step_of(returned, name) is None
    now, _ = held(path)
    assert not now.creation_ledger and not now.abilities
