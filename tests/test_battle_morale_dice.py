"""A battle's Morale and rally rolled from the sheets: a player character's
rally of a disordered army, and the losing commander's Morale (against 6)
when the commander has a sheet; a failed Morale's rally (against 9) at the
beginning of the next event, the commander's or a player character's
taking command; a total typed for a lord with no sheet (Lords of Men pp.
106, 134-135)."""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest
from chronicle_support import Faces

from ars_magica_manager import battles, storage, table_rolls
from ars_magica_manager.commands import Form
from ars_magica_manager.models import (
    Ability,
    Battle,
    BattleEvent,
    BattleRally,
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


def test_a_failed_morale_leaves_the_rally_to_the_next_event() -> None:
    """Wulf's Morale, -1 + 1 + a die of 3 = 3, fails against 6: no rally in
    the same event; the Raiders await it at the next one (LoM p. 106)."""
    saga, entry = _with_captain()
    form = _event(saga, entry, (3,))

    told = form.apply(_values(form, commander="r"))

    assert (entry.events[-1].morale, entry.events[-1].rally) == (3, None)
    assert entry.rally_due == 1
    assert battles.spirits(entry) == [battles.STEADY, battles.STEADY]
    assert [line.split(":")[0] for line in told] == ["Wulf's Morale"]


def _awaiting(commander: str = "r") -> tuple[Saga, Battle]:
    """Wulf's Morale failed at the first event: the Raiders' rally awaits."""
    saga, entry = _with_captain()
    entry.events.append(BattleEvent("k", 0, won=True, morale=3))
    entry.rally_due, entry.rally_commander = 1, commander
    return saga, entry


def test_the_next_event_begins_with_the_commander_s_rally_from_their_sheet() -> None:
    """Wulf's rally, 0 + a die of 8 = 8, fails against 9: the Raiders are
    disordered (LoM p. 106), and the event is fought."""
    saga, entry = _awaiting()
    form = _event(saga, entry, (8,))
    first = form.fields()[0]
    assert (first.key, first.label) == ("command_by", "Rallying Raiders")

    told = form.apply(_values(form))

    assert entry.rallies == [BattleRally(before=1, side=1, total=8)]
    assert entry.rally_due is None
    assert len(entry.events) == 2
    assert battles.spirits(entry) == [battles.STEADY, battles.DISORDERED]
    assert [line.split(":")[0] for line in told] == ["Wulf's rally"]


def test_a_commander_s_rally_that_holds_leaves_the_army_steady() -> None:
    saga, entry = _awaiting()
    form = _event(saga, entry, (9,))

    form.apply(_values(form))

    assert entry.rallies[0].total == 9
    assert battles.spirits(entry) == [battles.STEADY, battles.STEADY]
    assert (
        "Before event 2: Raiders's rally (9 against 9) holds: the army is steady"
        in (battles.info(saga, entry))
    )


def _disordered_awaiting() -> tuple[Saga, Battle]:
    """The Raiders disordered after the first event, and Wulf's Morale
    failed again at the second: their rally awaits (LoM p. 106)."""
    saga, entry = _awaiting()
    entry.rallies.append(BattleRally(before=1, side=1, total=3))  # failed
    entry.events.append(BattleEvent("k", 0, won=True, morale=3))
    assert battles.spirits(entry) == [battles.STEADY, battles.DISORDERED]
    return saga, entry


@pytest.mark.parametrize(
    ("faces", "more"),
    [
        ((9,), {}),
        ((5,), {"command_by": "k", "command_way": "roll"}),
        ((), {"command_by": "k", "command_way": "story", "command_story": "won"}),
        ((), {"rally_typed": True, "rally": 10}),
    ],
    ids=["commander", "taking-command-roll", "taking-command-story", "typed"],
)
def test_an_awaited_rally_that_holds_restores_a_disordered_army(
    faces: tuple[int, ...], more: dict[str, Any]
) -> None:
    """Wulf's rally (0 + 9, or 10 typed) or Sir Konrad's taking command
    (2 + 4 + 5 = 11, or a story event won) holds against 9: a successful
    rally restores a disordered group to normal (LoM p. 135)."""
    saga, entry = _disordered_awaiting()
    form = _event(saga, entry, faces)

    form.apply(_values(form, **more))

    made = entry.rallies[-1]
    assert made.before == 2
    assert battles.opening_held(made)
    assert battles.spirits(entry) == [battles.STEADY, battles.STEADY]
    assert battles.rally_text(saga, entry, made).endswith(": the army is steady")


def test_an_older_save_s_rally_that_held_restores_a_disordered_army() -> None:
    """A save from before the mark kept the rally on the event: one that
    held (10 against 9) after the Raiders were disordered lifts them too
    (LoM p. 135)."""
    _, entry = _awaiting()
    entry.events[0].rally = 3
    entry.events.append(BattleEvent("k", 0, won=True, morale=3, rally=10))

    assert battles.spirits(entry) == [battles.STEADY, battles.STEADY]


def test_a_player_character_takes_command_and_rallies_in_their_place() -> None:
    """Sir Konrad's Presence 2 + Leadership 4 + a die of 5 = 11, against 9:
    the Raiders hold; Wulf rolls nothing (LoM pp. 106, 135)."""
    saga, entry = _awaiting()
    form = _event(saga, entry, (5,))

    told = form.apply(_values(form, command_by="k", command_way="roll"))

    assert entry.rallies == [BattleRally(before=1, side=1, by="k", roll=11)]
    assert battles.spirits(entry) == [battles.STEADY, battles.STEADY]
    assert [line.split(":")[0] for line in told] == ["Sir Konrad's rally"]
    assert not entry.events[-1].rally_by  # not also a rally of a disordered army


def test_a_story_event_lost_for_the_rally_disorders_the_army() -> None:
    saga, entry = _awaiting()
    form = _event(saga, entry, ())

    told = form.apply(
        _values(form, command_by="k", command_way="story", command_story="lost")
    )

    assert entry.rallies[0].story == "lost"
    assert battles.spirits(entry) == [battles.STEADY, battles.DISORDERED]
    assert told is None  # no die rolled


def test_a_commander_with_no_sheet_has_their_rally_typed() -> None:
    """A typed Morale of 4 fails: the next event takes the rally typed."""
    saga, entry = _with_captain()
    form = _event(saga, entry, ())
    form.apply(_values(form, morale=4))
    assert (entry.rally_due, entry.rally_commander) == (1, "")

    again = _event(saga, entry, ())
    told = again.apply(_values(again, rally=10))

    assert entry.rallies[0].total == 10
    assert battles.spirits(entry) == [battles.STEADY, battles.STEADY]
    assert told is None


def test_no_rally_made_counts_as_a_failed_one() -> None:
    saga, entry = _awaiting(commander="")
    form = _event(saga, entry, ())

    form.apply(_values(form, rally=None))

    assert battles.spirits(entry) == [battles.STEADY, battles.DISORDERED]


def test_a_commander_whose_sheet_went_has_their_rally_typed() -> None:
    """Wulf's sheet was removed before the event opened: the rally is
    typed, and left blank it was not made, which fails (LoM p. 106)."""
    saga, entry = _awaiting()
    saga.characters = [c for c in saga.characters if c.id != "r"]
    form = _event(saga, entry, ())

    told = form.apply(_values(form, rally=None))

    assert entry.rallies == [BattleRally(before=1, side=1, total=None)]
    assert battles.spirits(entry) == [battles.STEADY, battles.DISORDERED]
    assert told is None


def test_a_commander_who_cannot_act_has_their_rally_typed_at_a_session() -> None:
    """Wulf is Unconscious at the table, so their rally isn't rolled from
    the sheet: its total is typed, and the event is recorded."""
    saga, entry = _awaiting()
    captain = saga.character("r")
    assert captain is not None
    captain.fatigue_level = "unconscious"
    fight_tests._begin(saga)
    form = battles.event_form(saga, entry)
    assert isinstance(form, Form)

    form.apply(fight_tests._public(_values(form, rally_typed=True, rally=10)))

    assert entry.rallies == [BattleRally(before=1, side=1, total=10)]
    assert len(entry.events) == 2


def test_the_other_army_s_rally_is_offered_while_one_awaits() -> None:
    """The first army is disordered and the Raiders await their rally:
    Wulf's rally (0 + 9) holds, and Sir Konrad rallies the first army
    (2 + 4 + 5 = 11 against 9), both at the one event (LoM pp. 106, 135)."""
    saga, entry = _with_captain()
    entry.events.append(BattleEvent("k", 1, won=True, morale=3, rally=3))
    entry.events.append(BattleEvent("k", 0, won=True, morale=3))
    entry.rally_due, entry.rally_commander = 1, "r"
    assert battles.spirits(entry) == [battles.DISORDERED, battles.STEADY]
    form = _event(saga, entry, (9, 5))
    assert {"rally_by", "command_by"} <= {f.key for f in form.fields()}

    form.apply(_values(form, rally_by="k", rally_way="roll"))

    assert entry.rallies == [BattleRally(before=2, side=1, total=9)]
    assert (entry.events[-1].rally_side, entry.events[-1].rally_roll) == (0, 11)
    assert battles.spirits(entry) == [battles.STEADY, battles.STEADY]


def test_a_battle_over_tells_of_no_rally_awaited() -> None:
    saga, entry = _awaiting()
    entry.ended = "Dusk falls."

    assert "failed Morale" not in battles.info(saga, entry)


def test_a_save_with_a_rally_of_a_third_army_is_refused() -> None:
    _, entry = _awaiting()
    entry.rallies.append(BattleRally(before=1, side=2))

    with pytest.raises(ValueError, match="rally"):
        Battle.from_dict(dataclasses.asdict(entry))


def test_a_failed_rally_of_a_disordered_army_routs_it_and_ends_the_battle() -> None:
    """Disordered already, the Raiders fail their rally (0 + 2) and rout:
    the event is not fought, and the battle is over (LoM p. 106)."""
    saga, entry = _awaiting()
    entry.events[0].rally = 3  # an older save's same-event rally: disordered
    form = _event(saga, entry, (2,))

    told = form.apply(_values(form))

    assert len(entry.events) == 1
    assert battles.routed(entry) == 1
    assert told[-1] == "Raiders's army routs: the battle is over (Lords of Men p. 106)."
    assert not isinstance(battles.event_form(saga, entry), Form)


def test_an_older_save_s_failed_morale_awaits_no_rally() -> None:
    """A save from before the mark kept the rally on the event: nothing is
    awaited, so the next event offers no rally."""
    saga, entry = _with_captain()
    entry.events.append(BattleEvent("k", 0, won=True, morale=3))

    form = _event(saga, entry, ())

    assert "command_by" not in [f.key for f in form.fields()]


def test_reloading_the_saga_keeps_the_awaited_rally() -> None:
    saga, entry = _awaiting()
    entry.rallies.append(BattleRally(before=0, side=0, by="k", story="won"))
    storage.save_saga(saga)

    loaded = storage.load_saga(saga.id).battles[0]

    assert (loaded.rally_due, loaded.rally_commander) == (1, "r")
    assert loaded.rallies == entry.rallies


def test_an_event_played_out_as_a_fight_rallies_as_it_begins() -> None:
    """The rally begins the event, so it is rolled as its fight is made;
    the record that follows asks for no rally again."""
    saga, entry = _awaiting()
    form = _event(saga, entry, (8,))

    form.apply(_values(form, play_fight=True))

    assert entry.rallies == [BattleRally(before=1, side=1, total=8)]
    assert len(entry.events) == 1 and saga.fights
    again = _event(saga, entry, ())
    assert "command_by" not in [f.key for f in again.fields()]


def test_a_rally_by_in_an_event_played_out_as_a_fight_counts_as_it_is_made() -> None:
    """Sir Konrad rallies the disordered Raiders (2 + 4 + 5 = 11 against 9)
    as the event's fight is made, so the fight starts with them steady;
    the record after the fight rallies no one again (LoM pp. 106, 135)."""
    saga, entry = _disordered()
    form = _event(saga, entry, (5,))

    told = form.apply(_values(form, rally_by="k", rally_way="roll", play_fight=True))

    assert entry.rallies == [BattleRally(before=1, side=1, by="k", roll=11, lift=True)]
    assert battles.spirits(entry) == [battles.STEADY, battles.STEADY]
    assert len(entry.events) == 1 and saga.fights
    assert told[0].startswith("Sir Konrad's rally")
    again = _event(saga, entry, ())
    assert "rally_by" not in [f.key for f in again.fields()]
    again.apply(_values(again, rally_by="k", rally_way="roll"))
    assert not entry.events[-1].rally_by
    assert battles.spirits(entry) == [battles.STEADY, battles.STEADY]
    assert "Before event 2: Sir Konrad rallies Raiders" in battles.info(saga, entry)


def test_an_event_played_out_as_a_fight_takes_one_rally_by() -> None:
    """Both armies disordered: the rally made as the fight is made is the
    event's one player character's rally; its record offers no other."""
    saga, entry = _disordered()
    entry.events.append(BattleEvent("k", 1, won=True, morale=3, rally=3))
    assert battles.spirits(entry) == [battles.DISORDERED, battles.DISORDERED]
    form = _event(saga, entry, (5,))
    form.apply(_values(form, rally_by="k", rally_way="roll", play_fight=True))

    again = _event(saga, entry, ())

    assert "rally_by" not in [f.key for f in again.fields()]


def test_a_story_lost_for_a_rally_by_as_the_fight_is_made_changes_nothing() -> None:
    saga, entry = _disordered()
    form = _event(saga, entry, ())

    form.apply(
        _values(
            form, rally_by="k", rally_way="story", rally_story="lost", play_fight=True
        )
    )

    assert entry.rallies[0].story == "lost"
    assert battles.spirits(entry) == [battles.STEADY, battles.DISORDERED]


def test_the_battle_tells_of_the_awaited_rally_and_the_rally_made() -> None:
    saga, entry = _awaiting()
    assert "Raiders's commander failed Morale" in battles.info(saga, entry)
    form = _event(saga, entry, (8,))
    form.apply(_values(form))

    shown = battles.info(saga, entry)

    assert "Before event 2: Raiders's rally (8 against 9) fails" in shown
    assert "failed Morale" not in shown
    lord = saga.neighbour("l")
    assert lord is not None
    assert any(
        "As Advantage or Setback begins: Raiders's rally (8 against 9) fails"
        in str(line["text"])
        for line in lord.details["diary"]
    )


def test_a_commander_s_morale_that_holds_rolls_no_rally() -> None:
    saga, entry = _with_captain()
    form = _event(saga, entry, (7,))

    form.apply(_values(form, commander="r"))

    assert (entry.events[-1].morale, entry.events[-1].rally) == (7, None)
    assert entry.rally_due is None


def test_a_botched_morale_counts_as_nothing() -> None:
    """Sir Konrad commands: 6 before the die, but a 0 with a botch die of 0
    is a botch, its total no higher than 0 (DE p. 7): the rally awaits."""
    saga, entry = fight_tests._battle()
    form = _event(saga, entry, (0, 0))

    form.apply(_values(form, commander="k"))

    assert entry.events[-1].morale == 0
    assert entry.rally_due == 1


def test_a_botch_keeps_a_total_already_below_nothing() -> None:
    """Wulf at Presence -3, Leadership 0: a botched Morale is no higher than
    0 (DE p. 7), so it stays -3."""
    saga, entry = _with_captain(presence=-3, leadership=0)
    form = _event(saga, entry, (0, 0))

    form.apply(_values(form, commander="r"))

    assert entry.events[-1].morale == -3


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


def test_a_commander_with_no_sheet_keeps_their_morale_typed() -> None:
    saga, entry = _with_captain()
    form = _event(saga, entry, ())

    told = form.apply(_values(form, morale=7))

    assert (entry.events[-1].morale, entry.events[-1].rally) == (7, None)
    assert told is None  # nothing rolled
