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


def test_no_leader_asks_for_one_and_still_shows_the_ease_factor() -> None:
    saga, siege = _setup(15, 3)
    live = _live(saga, siege, _scale_the_ladders(who=None))
    assert (
        "Engaged, Ease Factor 9: Choose the character at the heart of the event."
        in live
    )
    live = _live(saga, siege, _scale_the_ladders(event=rules.SALLY, who=None))
    assert "A sally, Ease Factor 9: Choose the character" in live


def test_a_sally_can_have_no_player_character_leading() -> None:
    # The troupe picks a focal player character for an event (LoM p. 105);
    # a garrison with none of the saga inside has none, and no Event Total.
    saga, siege = _setup(15, 3)
    form = sieges.next_event(saga, siege)
    assert isinstance(form, Form)
    who = next(f for f in form.fields() if f.key == "who")
    assert who.options is not None and ("(no player character)", "") in who.options
    assert who.value == "k"
    live = _live(saga, siege, _scale_the_ladders(event=rules.SALLY, who=""))
    assert "Stamina" not in live and "Choose the character" not in live
    # With no player character in a pivotal role, the storyguide decides
    # the outcome (LoM p. 104, Winning the Battle from Afar).
    assert (
        "A sally, Ease Factor 9: No player character leads it, so no Event "
        "Total; the storyguide decides who won (p. 104)." in live
    )
    assert "or none: the storyguide decides it" in who.hint


def test_an_escalade_with_no_player_character_is_played_without_a_leader() -> None:
    saga, siege = _setup(15, 3)
    live = _live(saga, siege, _scale_the_ladders(who=""))
    assert (
        "Engaged, Ease Factor 9: No player character leads it, so no Event Total"
        in live
    )
    form = sieges.next_event(saga, siege)
    assert isinstance(form, Form)
    values = {f.key: f.value for f in form.fields()} | _scale_the_ladders(
        who="", result="won"
    )
    form.apply(values)
    # The storyguide's call stands: the besiegers' win lowers the garrison
    # a step (p. 115), and the record names no leader.
    assert siege.garrison < 15
    assert not any(line.startswith("Led by") for line in siege.events[-1].lines)
    assert "No player character led it: the storyguide decided it." in (
        siege.events[-1].lines
    )


def test_with_no_characters_the_event_starts_unled() -> None:
    siege = Siege("The Siege", castle="Burg", defenses="Superior", garrison=15)
    saga = Saga(id="s", name="S", sieges=[siege])
    form = sieges.next_event(saga, siege)
    assert isinstance(form, Form)
    who = next(f for f in form.fields() if f.key == "who")
    assert who.value == "" and who.options == [("(no player character)", "")]


def test_the_probe_totals_as_the_battle_event_would() -> None:
    from ars_magica_manager import battles
    from ars_magica_manager.models import Battle, BattleSide

    saga, siege = _setup(15, 3)
    # Baggage enough for both, as a siege's events need none (p. 115).
    entry = Battle(
        "At the wall",
        sides=[
            BattleSide("B", groups=15, baggage=5),
            BattleSide("G", groups=3, baggage=5),
        ],
    )
    saga.battles.append(entry)
    values = _scale_the_ladders()
    shown = battles.event_live(saga, entry, values | {"side": "0"})
    assert shown.splitlines()[0] in _live(saga, siege, values)


def test_unset_choices_count_as_the_form_s_defaults() -> None:
    from ars_magica_manager import battle_leader

    saga, _siege = _setup(15, 3)
    chosen = battle_leader.event(saga, {"who": "k"}, territorial=0, weight=0)
    # The fields' own defaults: Defend +0, Standard +1, Even +1.
    assert chosen is not None and chosen.bonus == 2


def test_an_empty_wall_is_named() -> None:
    saga, siege = _setup(15, 0)
    live = _live(saga, siege, _scale_the_ladders())
    assert (
        "No one of the garrison holds the North wall: an undefended escalade (p. 113)."
        in live
    )
    saga, siege = _setup(0, 3)
    live = _live(saga, siege, _scale_the_ladders())
    assert "The besiegers have no troops at the North wall." in live


def test_while_an_outwork_stands_the_escalade_strikes_it() -> None:
    from ars_magica_manager.models import Outwork

    saga, siege = _setup(15, 3)
    siege.outworks = [Outwork("The Accursed Tower")]
    live = _live(saga, siege, _scale_the_ladders())
    # The book deploys no troops at an outwork: no numbers there (p. 114).
    assert "A battlefield event against The Accursed Tower" in live
    assert "Numbers +0" in live and "Event Total 10 (" in live


def test_the_played_event_keeps_its_leader_and_total() -> None:
    saga, siege = _setup(15, 3)
    form = sieges.next_event(saga, siege)
    assert isinstance(form, Form)
    values = {f.key: f.value for f in form.fields()} | _scale_the_ladders(result="lost")
    form.apply(values)
    assert any(
        line.startswith("Led by Sir Aimery: Engaged, Ease Factor 9: Event Total 14")
        for line in siege.events[-1].lines
    )


def test_the_escalade_as_one_battle_shows_no_event_total() -> None:
    # Its events are played on Conflicts, each with the Battle Event form.
    saga, siege = _setup(15, 3)
    live = _live(saga, siege, _scale_the_ladders(one_battle=True))
    assert "Event Total" not in live
