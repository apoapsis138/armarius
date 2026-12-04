"""A battle's Morale and rally rolled from the sheets: a player character's
rally of a disordered army, and the losing commander's Morale (against 6)
and rally (against 9) when the commander has a sheet; a total typed for a
lord with no sheet (Lords of Men pp. 106, 134-135)."""

from __future__ import annotations

from typing import Any

import pytest
from chronicle_support import Faces

from ars_magica_manager import battles, table_rolls
from ars_magica_manager.commands import Form
from ars_magica_manager.models import (
    Ability,
    Battle,
    BattleEvent,
    Character,
    Characteristics,
    Saga,
)
from ars_magica_manager.rules.xp import ability_xp
from tests import test_table_rolls_fights as fight_tests


def _disordered() -> tuple[Saga, Battle]:
    """Falkenstein, its second army (the Raiders) disordered: their
    commander failed Morale and the rally after the first event (p. 106)."""
    saga, entry = fight_tests._battle()
    entry.events.append(BattleEvent("k", 0, won=True, morale=3, rally=3))
    assert battles.spirits(entry) == [battles.STEADY, battles.DISORDERED]
    return saga, entry


def _event(saga: Saga, entry: Battle, faces: tuple[int, ...]) -> Form:
    form = battles.event_form(saga, entry, Faces(*faces))
    assert isinstance(form, Form)
    return form


def _values(form: Form, **more: Any) -> dict[str, Any]:
    return {f.key: f.value for f in form.fields()} | {"who": "k"} | more


def test_a_player_character_s_rally_is_rolled_from_their_sheet() -> None:
    """Sir Konrad's Presence 2 + Leadership 4 + a stress die of 5 = 11,
    against 9: the Raiders steady again (LoM p. 135)."""
    saga, entry = _disordered()
    form = _event(saga, entry, (5,))
    assert "rally_roll" not in [f.key for f in form.fields()]  # no total typed

    told = form.apply(_values(form, rally_by="k", rally_way="roll", side="1"))

    assert entry.events[-1].rally_roll == 11
    assert battles.spirits(entry) == [battles.STEADY, battles.STEADY]
    assert any("11" in line and "vs 9" in line for line in told)


def _with_captain(presence: int = -1, leadership: int = 1) -> tuple[Saga, Battle]:
    """The Raiders' captain, Wulf: Presence -1, Leadership 1 unless said."""
    saga, entry = fight_tests._battle()
    captain = Character(id="r", name="Wulf", type="grog")
    captain.characteristics = Characteristics(presence=presence)
    captain.abilities = [Ability("Leadership", xp=ability_xp(leadership))]
    saga.characters.append(captain)
    return saga, entry


def test_a_losing_commander_s_morale_and_rally_are_rolled_from_their_sheet() -> None:
    """Morale 0 + a die of 3 = 3 fails against 6; the rally, 0 + 8 = 8, fails
    against 9: the Raiders are disordered (LoM p. 106)."""
    saga, entry = _with_captain()
    form = _event(saga, entry, (3, 8))

    told = form.apply(_values(form, commander="r", morale=12, rally=12))

    assert (entry.events[-1].morale, entry.events[-1].rally) == (3, 8)
    assert battles.spirits(entry) == [battles.STEADY, battles.DISORDERED]
    assert [line.split(":")[0] for line in told] == ["Wulf's Morale", "Wulf's rally"]


def test_a_commander_s_morale_that_holds_rolls_no_rally() -> None:
    saga, entry = _with_captain()
    form = _event(saga, entry, (7,))

    form.apply(_values(form, commander="r"))

    assert (entry.events[-1].morale, entry.events[-1].rally) == (7, None)


def test_a_botched_morale_counts_as_nothing_and_calls_for_the_rally() -> None:
    """Sir Konrad commands: 6 before the die, but a 0 with a botch die of 0
    is a botch, its total no higher than 0 (DE p. 7); their rally, 6 + 5 =
    11, holds."""
    saga, entry = fight_tests._battle()
    form = _event(saga, entry, (0, 0, 5))

    form.apply(_values(form, commander="k"))

    assert (entry.events[-1].morale, entry.events[-1].rally) == (0, 11)


def test_a_botch_keeps_a_total_already_below_nothing() -> None:
    """Wulf at Presence -3, Leadership 0: a botched Morale is no higher than
    0 (DE p. 7), so it stays -3; their rally, -3 + 5 = 2."""
    saga, entry = _with_captain(presence=-3, leadership=0)
    form = _event(saga, entry, (0, 0, 5))

    form.apply(_values(form, commander="r"))

    assert (entry.events[-1].morale, entry.events[-1].rally) == (-3, 2)


def test_a_rally_by_with_no_army_disordered_records_no_rally() -> None:
    """A rally is offered only while an army is disordered (LoM p. 106): a
    stale choice left in the values records none, rolled or not."""
    saga, entry = _with_captain()
    form = _event(saga, entry, ())

    form.apply(_values(form, rally_by="k", rally_way="roll", morale=7))

    assert not entry.events[-1].rally_by
    assert entry.events[-1].rally_roll is None


def test_the_commander_chosen_is_kept_while_the_event_is_fought() -> None:
    """Played out as a fight, the event reopens with its commander chosen."""
    saga, entry = _with_captain()
    form = _event(saga, entry, ())
    form.apply(_values(form, commander="r", play_fight=True))

    again = _event(saga, entry, ())

    assert {f.key: f.value for f in again.fields()}["commander"] == "r"


def test_a_commander_who_cannot_act_rolls_no_morale_at_a_session() -> None:
    """A character who is Unconscious rolls nothing at the table: the event
    is refused saying so, and nothing is recorded."""
    saga, entry = _with_captain()
    captain = saga.character("r")
    assert captain is not None
    captain.fatigue_level = "unconscious"
    fight_tests._begin(saga)
    form = battles.event_form(saga, entry)
    assert isinstance(form, Form)

    told = form.apply(fight_tests._public(_values(form, commander="r")))

    assert told is not None and any("Wulf is Unconscious" in line for line in told)
    assert entry.events == []


def test_at_a_session_the_commander_s_morale_posts_to_the_chronicle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The host's die shows 7: Wulf's Morale 0 + 7 holds."""
    saga, entry = _with_captain()
    book = fight_tests._begin(saga)
    monkeypatch.setattr(table_rolls, "host_source", lambda: fight_tests.Steady(7))
    form = battles.event_form(saga, entry)
    assert isinstance(form, Form)

    form.apply(fight_tests._public(_values(form, commander="r")))

    [posted] = fight_tests._form_rolls(book)
    assert posted.body["faces"] == [7]
    assert posted.body["lines"][0].startswith("Wulf's Morale")


def test_at_a_session_an_event_with_no_roll_posts_nothing() -> None:
    saga, entry = _with_captain()
    book = fight_tests._begin(saga)
    form = battles.event_form(saga, entry)
    assert isinstance(form, Form)

    form.apply(fight_tests._public(_values(form, morale=7)))

    assert fight_tests._form_rolls(book) == []
    assert entry.events[-1].morale == 7


def test_a_commander_with_no_sheet_keeps_the_totals_typed() -> None:
    saga, entry = _with_captain()
    form = _event(saga, entry, ())

    told = form.apply(_values(form, morale=4, rally=10))

    assert (entry.events[-1].morale, entry.events[-1].rally) == (4, 10)
    assert battles.spirits(entry) == [battles.STEADY, battles.STEADY]
    assert told is None  # nothing rolled
