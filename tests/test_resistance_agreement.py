"""A target's Magic Resistance is the same in a fight, at the Table and in
the aura where they are now: the highest of a magus's Form and Parma, True
Faith's, or a creature's Might (they don't add), and a spell penetrates
only by beating it (DE pp. 215, 221, 412, 419-420)."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from ars_magica_manager import scene_aura
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Background,
    Character,
    Combatant,
    Covenant,
    Fight,
    FightSide,
    Saga,
)
from ars_magica_manager.rules import fight as fight_rules
from ars_magica_manager.rules import penetration, realms, table_cast
from ars_magica_manager.rules.xp import ability_xp, art_xp


def _leandro() -> Character:
    """Vim 5 and Parma 3: 5 + 15 in an aura of none."""
    return Character(
        id="t",
        name="Leandro",
        type="magus",
        covenant_id="c",
        arts={"vim": ArtScore(xp=art_xp(5))},
        abilities=[Ability("Parma Magica", xp=ability_xp(3))],
    )


def _brother() -> Character:
    """True Faith 1: Magic Resistance 10 (DE p. 419)."""
    return Character(
        id="t",
        name="Brother Anselm",
        type="companion",
        covenant_id="c",
        background=Background(true_faith_score=1),
    )


def _bare() -> Character:
    return Character(id="t", name="Hans", type="grog", covenant_id="c")


def _three_ways(target: Character) -> tuple[int | None, int | None, int | None]:
    """The target's Magic Resistance against Vim in a fight, at the Table
    and where they are now, all in no aura."""
    home = Covenant(id="c", saga_id="s", name="Keep", aura=0)
    fight = Fight(
        "The ford",
        sides=[
            FightSide("Ours", combatants=[Combatant("Caster", id="caster")]),
            FightSide(
                "Theirs",
                combatants=[Combatant(target.name, "character", target.id, id="t")],
            ),
        ],
        aura=0,
    )
    saga = Saga(id="s", name="S", covenants=[home], characters=[target], fights=[fight])
    unit = fight_rules.units(saga, fight)["t"]
    in_fight = fight_rules.resistance_of(saga, fight, unit.vanguard, "Vim")
    at_table = table_cast.character_target(
        saga, target, "Vim", 0, realms.HERMETIC
    ).resistance
    now = scene_aura.resistance_now(saga, target, "Vim")
    return in_fight, at_table, now


@pytest.mark.parametrize(
    ("target", "expected"),
    [(_leandro, 20), (_brother, 10)],
)
def test_a_targets_resistance_is_one_figure_everywhere(
    target: Callable[[], Character], expected: int
) -> None:
    assert _three_ways(target()) == (expected, expected, expected)


def test_a_target_with_none_is_affected_at_any_penetration() -> None:
    _, at_table, now = _three_ways(_bare())
    assert at_table is None and now is None
    assert penetration.penetrates(0, now)
    # Magic Resistance 0 still needs a Penetration of 1 (DE p. 221).
    assert not penetration.penetrates(0, 0)
    assert penetration.penetrates(1, 0)
