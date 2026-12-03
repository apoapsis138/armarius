"""Certamen, battles, sieges and a fight's morale as Table rolls
(table_rolls.py): while a Session is Under way each form takes the host's
dice, shows who sees the roll, hides its typed die, and posts its roll and
outcome to the Chronicle. Outside a Session they roll as before."""

from __future__ import annotations

import random
from collections.abc import Iterator
from typing import Any

import pytest

from ars_magica_manager import (
    battle_muster,
    chronicle,
    fight_morale,
    siege_actions,
    sieges,
    table_rolls,
    viewing,
)
from ars_magica_manager.commands import Form
from ars_magica_manager.form_spec import shown
from ars_magica_manager.forms import certamen_duel
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Battle,
    BattleSide,
    Character,
    Characteristics,
    Combatant,
    Fight,
    FightGroup,
    FightSide,
    Neighbour,
    Saga,
    Session,
    Siege,
)
from ars_magica_manager.rules import options
from ars_magica_manager.rules import siege as siege_rules
from ars_magica_manager.rules.xp import ability_xp, art_xp

HOST = viewing.HOST


class Steady(random.Random):
    """A d10 that shows `face` every time it is thrown."""

    def __init__(self, face: int) -> None:
        super().__init__(0)
        self.face = face

    def randrange(self, *_args: object, **_kwargs: object) -> int:  # type: ignore[override]
        return self.face


@pytest.fixture
def host_rolls() -> Iterator[Any]:
    def use(face: int) -> None:
        table_rolls.host_source = lambda: Steady(face)

    yield use
    table_rolls.host_source = table_rolls.system_source


def _begin(saga: Saga) -> chronicle.Chronicle:
    saga.sessions.append(Session("tonight"))
    return chronicle.begin(saga, saga.sessions[-1], by=HOST)


def _form_rolls(book: chronicle.Chronicle) -> list[chronicle.Entry]:
    return [e for e in book.entries if e.kind == chronicle.FORM_ROLL]


def _keys(form: Form) -> list[str]:
    values = {f.key: f.value for f in form.fields()}
    return [f.key for f in form.fields() if shown(f, values)]


def _posted(book: chronicle.Chronicle, form: Form, typed: str = "die") -> Any:
    """The one roll `form` posted, having hidden `typed` and asked who sees it."""
    assert typed not in _keys(form)
    assert table_rolls.VISIBILITY in _keys(form)
    [entry] = _form_rolls(book)
    assert entry.body["faces"]
    return entry


def _public(values: dict[str, Any]) -> dict[str, Any]:
    return {**values, table_rolls.VISIBILITY: chronicle.PUBLIC}


# -- certamen (DE pp. 230-233) -------------------------------------------------


def _magi() -> tuple[Saga, Character]:
    def magus(cid: str, name: str, re: int, te: int) -> Character:
        m = Character(id=cid, name=name, type="magus")
        m.characteristics = Characteristics(presence=1, perception=1, stamina=1)
        m.arts = {"rego": ArtScore(xp=art_xp(re)), "terram": ArtScore(xp=art_xp(te))}
        return m

    mora = magus("m", "Moratamis", 8, 0)
    caro = magus("c", "Carolus", 7, 6)
    return Saga(id="s", name="S", characters=[mora, caro]), mora


DUEL = {
    "rival": "c",
    "technique": "Rego",
    "form": "Terram",
    "concede": "3",
    "their_concede": "3",
    "take_fatigue": True,
}


def test_a_certamen_duel_at_the_table_posts_the_whole_duel_as_one_roll(
    host_rolls: Any,
) -> None:
    saga, mora = _magi()
    book = _begin(saga)
    host_rolls(5)

    form = certamen_duel.duel_form(saga, mora)
    assert isinstance(form, Form)
    lines = form.apply(_public(DUEL))

    entry = _posted(book, form)
    assert entry.body["character_name"] == "Moratamis"
    outcome = [
        line for line in entry.body["lines"] if "wins" in line or "rounds" in line
    ]
    assert outcome  # the duel's result is the roll's outcome
    assert entry.body["lines"][0] in lines[0]  # every round's line, as shown


def test_a_certamen_duel_outside_a_session_shows_its_dice_and_posts_nothing() -> None:
    saga, mora = _magi()

    form = certamen_duel.duel_form(saga, mora)
    assert isinstance(form, Form)
    lines = form.apply(DUEL)

    assert table_rolls.VISIBILITY not in _keys(form)
    assert any("wins" in line or "rounds" in line for line in lines)


# -- battles (LoM pp. 103-109) -------------------------------------------------


def _battle() -> tuple[Saga, Battle]:
    lord = Neighbour(id="l", name="Baron Eckhart", kind="lord")
    lord.details.update({"title": "baron", "wealth": "Average"})
    knight = Character(id="k", name="Sir Konrad", type="companion")
    knight.characteristics = Characteristics(presence=2, intelligence=1)
    knight.abilities = [Ability("Leadership", xp=ability_xp(4))]
    entry = Battle(
        "Falkenstein",
        sides=[
            BattleSide(neighbour_id="l", groups=10),
            BattleSide("Raiders", groups=8),
        ],
    )
    saga = Saga(
        id="s", name="S", characters=[knight], neighbours=[lord], battles=[entry]
    )
    return saga, entry


def test_raising_allies_at_the_table_takes_the_hosts_die_and_posts(
    host_rolls: Any,
) -> None:
    saga, entry = _battle()
    book = _begin(saga)
    host_rolls(4)

    form = battle_muster.raise_allies(saga, entry)
    form.apply(_public({"side": "0", "commander": "k", "affinity": 3, "core": 40}))

    posted = _posted(book, form)
    assert posted.body["faces"] == [4]
    # 2 + 4 + 3 = 9, + die 4 = 13: Equal, as many again as the 40 core groups.
    assert entry.sides[0].groups == 50
    assert "Allies called" in posted.body["lines"][0]


def test_rolling_deployment_at_the_table_takes_the_hosts_die_and_posts(
    host_rolls: Any,
) -> None:
    saga, entry = _battle()
    book = _begin(saga)
    host_rolls(6)

    form = battle_muster.roll_deployment(saga, entry)
    form.apply(_public({"side": "0", "who": "k", "area": "", "spell": 0}))

    posted = _posted(book, form)
    assert posted.body["faces"] == [6]
    assert posted.body["lines"][0].startswith("Deployment Total:")


def test_raising_allies_outside_a_session_asks_no_typed_die() -> None:
    """Its die is the app's, or entered through Dice (ADR 0032)."""
    saga, entry = _battle()

    form = battle_muster.raise_allies(saga, entry)

    assert "die" not in _keys(form)
    assert table_rolls.VISIBILITY not in _keys(form)


# -- a fight's morale (LoM pp. 134-135) ----------------------------------------


def _skirmish() -> tuple[Saga, Fight, FightGroup]:
    men = [Combatant(f"Levy {n}", leadership=2) for n in range(5)]
    group = FightGroup("Levies", [m.id for m in men], leader=men[0].id)
    fight = Fight(
        "Skirmish",
        sides=[FightSide("Ours", combatants=men, groups=[group]), FightSide("Them")],
    )
    saga = Saga(id="s", name="S", fights=[fight], books_in_play=["LoM"])
    saga.rule_options[options.MORALE_DISCIPLINE] = True
    return saga, fight, group


def test_a_morale_check_at_the_table_posts_and_keeps_its_fights_log(
    host_rolls: Any,
) -> None:
    saga, fight, group = _skirmish()
    book = _begin(saga)
    host_rolls(7)

    form = fight_morale.check_form(saga, fight)
    assert isinstance(form, Form)
    form.apply(_public({"group": group.id, "check": "morale"}))

    posted = _posted(book, form)
    assert posted.body["faces"] == [7]
    assert posted.body["lines"][0].startswith("Levies's Morale")
    assert fight.log[-1].text == posted.body["lines"][0]


def test_a_morale_check_for_a_fight_begun_outside_the_session_posts_nothing(
    host_rolls: Any,
) -> None:
    """Its blows don't post to tonight's Chronicle, so neither does its
    morale (fight_posts.session_of)."""
    saga, fight, group = _skirmish()
    fight.round = 2  # begun before the Session, belonging to none
    book = _begin(saga)
    host_rolls(7)

    form = fight_morale.check_form(saga, fight)
    assert isinstance(form, Form)
    told = form.apply({"group": group.id, "check": "morale"})

    assert table_rolls.VISIBILITY not in _keys(form)
    assert "die" not in _keys(form)
    assert not _form_rolls(book)
    assert told[0].startswith("Levies's Morale")


def test_a_rally_at_the_table_posts(host_rolls: Any) -> None:
    saga, fight, group = _skirmish()
    group.state = "routed"
    book = _begin(saga)
    host_rolls(8)

    form = fight_morale.rally_form(saga, fight)
    assert isinstance(form, Form)
    form.apply(_public({"group": group.id, "situation": "Not engaged"}))

    posted = _posted(book, form)
    assert posted.body["faces"] == [8]
    assert posted.body["lines"][0].startswith("Rallying Levies")


# -- sieges (LoM pp. 110-116) --------------------------------------------------


def _siege() -> tuple[Saga, Siege]:
    siege = Siege(
        "The Siege of Burg Falkenstein",
        castle="Burg Falkenstein",
        besieger="Baron Eckhart",
        defenses="Superior",
        garrison=12,
    )
    return Saga(id="s", name="S", sieges=[siege]), siege


def _held(siege: Siege) -> None:
    """The castle in stockade, its first supplies roll due on day 1."""
    siege.besieger_walls = [2, 2, 2]
    siege.next_supply_day = 1


def test_raise_the_siege_at_the_table_takes_the_hosts_die_and_posts(
    host_rolls: Any,
) -> None:
    saga, siege = _siege()
    book = _begin(saga)
    host_rolls(9)

    form = siege_actions.supplies_story(saga, siege)
    form.apply(_public({"story": siege_actions.SPELL_RAISE, "resist": 3}))

    posted = _posted(book, form)
    assert posted.body["faces"] == [9]
    assert posted.body["lines"][0].startswith("Raise the Siege")


def test_running_the_stockade_at_the_table_posts_its_supplies_rolls(
    host_rolls: Any,
) -> None:
    saga, siege = _siege()
    _held(siege)
    book = _begin(saga)
    host_rolls(5)

    form = siege_actions.run_stockade(saga, siege)
    told = form.apply(_public({"intervals": 2}))

    posted = _posted(book, form)
    assert posted.body["faces"]  # the supplies roll that came due
    assert posted.body["lines"][0] == told[0]
    assert told[-1] == "Stress die 5"  # its dice, last
    assert told[0].endswith(f"day {siege.days}.")


def test_the_next_siege_event_at_the_table_posts_and_offers_entered_dice(
    host_rolls: Any,
) -> None:
    saga, siege = _siege()
    saga.rule_options[options.ENTERED_DICE_ALLOWED] = True
    _held(siege)
    book = _begin(saga)
    host_rolls(5)

    form = sieges.next_event(saga, siege)
    assert isinstance(form, Form)
    assert "dice" in _keys(form)
    form.apply(_public({"event": siege_rules.WAIT}))

    posted = _posted(book, form)
    assert posted.body["character_name"] == ""
    assert posted.body["lines"][0] == "The stockade holds."
    assert siege.events[0].day == 0


def test_the_next_siege_event_outside_a_session_still_offers_entered_dice() -> None:
    saga, siege = _siege()
    saga.rule_options[options.ENTERED_DICE_ALLOWED] = True

    form = sieges.next_event(saga, siege)
    assert isinstance(form, Form)

    assert "dice" in _keys(form)
    assert table_rolls.VISIBILITY not in _keys(form)
