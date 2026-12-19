"""The Grogs Aging Chart's Aging Score is the Aging Total without its
stress die (Grogs p. 65), so a fraction in it rounds the score down, the
DE default (DE p. 6), rather than cutting the modifiers toward zero
(BODY-0307, Apoapsis 2026-12-16)."""

from types import SimpleNamespace
from typing import Any

import pytest

from ars_magica_manager.models import Character
from ars_magica_manager.rules import effects, grog_aging


def test_a_fractional_modifier_rounds_the_whole_score_down(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    collect = effects.collect

    def with_a_half(sources: Any, applies_to: str, **kw: Any) -> list[Any]:
        found: list[Any] = collect(sources, applies_to, **kw)
        return found + [SimpleNamespace(amount=-1.5)] * (applies_to == "aging_roll")

    monkeypatch.setattr(effects, "collect", with_a_half)
    grog = Character(id="g", name="G", type="grog")
    # 30 / 10 = 3, less 1.5: 1.5 rounds down to 1 (the -1.5 takes off 2).
    assert grog_aging.aging_score(grog, 30, 0) == 1


def test_a_whole_modifier_is_taken_as_it_is() -> None:
    grog = Character(id="g", name="G", type="grog")
    assert grog_aging.aging_score(grog, 30, 0) == 3
