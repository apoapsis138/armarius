"""A siege's battlefield events show their Event Total, as the Battle Event
form does (Lords of Men pp. 105-106, 114-115): a probing escalade with the
troops at its wall, a sally at Ease Factor 9 with neither ground nor
numbers."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import sieges
from ars_magica_manager.commands import Form
from ars_magica_manager.models import Ability, Character, Saga, Siege
from ars_magica_manager.rules import siege as rules


def _setup(besiegers: int, garrison: int) -> tuple[Saga, Siege]:
    knight = Character(id="k", name="Sir Aimery", type="companion")
    knight.characteristics.stamina = 1
    knight.abilities.append(Ability("Leadership", xp=30))  # 3
    siege = Siege("The Siege", castle="Burg", defenses="Superior", garrison=15)
    siege.besieger_walls = [besiegers, 0, 0, 0]
    siege.garrison_walls = [garrison, 0, 0, 0]
    return Saga(id="s", name="S", characters=[knight], sieges=[siege]), siege


def _live(saga: Saga, siege: Siege, values: dict[str, Any]) -> str:
    form = sieges.next_event(saga, siege)
    assert isinstance(form, Form) and form.live is not None
    shown = {f.key: f.value for f in form.fields()} | values
    return form.live(shown)


def _scale_the_ladders(**more: Any) -> dict[str, Any]:
    # Run the Gauntlet +2, Standard +1, Overwhelmed +3 (LoM p. 106).
    return {
        "event": rules.ESCALADE,
        "wall": "0",
        "who": "k",
        "maneuver": "Run the Gauntlet",
        "enemy": "Standard",
        "size": "Overwhelmed",
    } | more


def test_a_probing_escalade_counts_the_troops_at_its_wall() -> None:
    # 15 groups against 3 at the North wall: 5 to 1, +4 (p. 105); no ground,
    # since only taking the castle in one battle brings the Defense Bonus.
    saga, siege = _setup(15, 3)
    live = _live(saga, siege, _scale_the_ladders())
    assert (
        "Engaged, Ease Factor 9: Event Total 14 (Stamina +1, Leadership 3, "
        "Ground +0, Numbers +4, Event Bonus 6): it can be won." in live
    )


def test_a_larger_garrison_at_the_wall_counts_against_the_besiegers() -> None:
    saga, siege = _setup(3, 6)
    live = _live(saga, siege, _scale_the_ladders(maneuver="Defend", size="Even"))
    # 1 + 3 - 2 + (0 + 1 + 1) = 4 against 9.
    assert "Event Total 4 (" in live and "Numbers -2" in live
    assert "it is played, but can't be won." in live
    # Leading the garrison's defence, the numbers are theirs.
    live = _live(
        saga, siege, _scale_the_ladders(maneuver="Defend", size="Even", side="1")
    )
    assert "Event Total 8 (" in live and "Numbers +2" in live


def test_a_sally_has_neither_ground_nor_numbers() -> None:
    saga, siege = _setup(15, 3)
    values = _scale_the_ladders(event=rules.SALLY, target="Miners", initiative=True)
    live = _live(saga, siege, values)
    # 1 + 3 + 6 + 1 for the initiative = 11 against the sally's 9 (p. 115).
    assert (
        "A sally, Ease Factor 9: Event Total 11 (Stamina +1, Leadership 3, "
        "Ground +0, Numbers +0, Event Bonus 6, +1 for the initiative): it can be won."
        in live
    )


def test_no_leader_asks_for_one() -> None:
    saga, siege = _setup(15, 3)
    live = _live(saga, siege, _scale_the_ladders(who=None))
    assert "Choose the character at the heart of the event." in live


def test_the_escalade_as_one_battle_shows_no_event_total() -> None:
    # Its events are played on Conflicts, each with the Battle Event form.
    saga, siege = _setup(15, 3)
    live = _live(saga, siege, _scale_the_ladders(one_battle=True))
    assert "Event Total" not in live
