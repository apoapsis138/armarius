"""Taking a turn from its action card (fight_turns.py): whoever acts for
the unit, or the storyguide, chooses; the host plays it with every die and
posts the blow, then the next turn."""

from __future__ import annotations

import copy
import random

import pytest
from chronicle_support import HOST, begun

from ars_magica_manager import chronicle, fight_turns, fights, table_rules
from ars_magica_manager.commands import Act
from ars_magica_manager.models import (
    CHARACTER_FIGHTER,
    CREATURE_FIGHTER,
    ArtScore,
    Combatant,
    Creature,
    Fight,
    FightSide,
    Saga,
    Session,
)
from ars_magica_manager.rules import fight as rules


def _fight(saga: Saga, session: Session) -> Fight:
    """Aelfric (Ana's, tonight) against an unknown creature, begun by Next
    Round, which stops at Aelfric's turn, the first."""
    wyrm = Creature("wyrm", "Wyrm of Hexham", realm="Magic", might=20)
    wyrm.known = False
    saga.creatures = [wyrm]
    saga.characters[0].background.player_ids = ["ana"]
    session.coming = ["ana", "ben"]
    ours = Combatant(
        "Aelfric", kind=CHARACTER_FIGHTER, ref_id="aelfric", init=10, id="c-aelfric"
    )
    theirs = Combatant(
        "Wyrm of Hexham",
        kind=CREATURE_FIGHTER,
        ref_id="wyrm",
        init=-40,
        defence=11,
        soak=40,
        id="wyrm-1",
    )
    fight = Fight(
        "At the ford",
        sides=[
            FightSide("Ours", combatants=[ours]),
            FightSide("Theirs", combatants=[theirs]),
        ],
    )
    saga.fights = [fight]
    step = fights.next_round(saga, fight, random.Random(3))
    assert isinstance(step, Act)
    step.apply()
    return fight


def _act(
    saga: Saga,
    session: Session,
    blow: rules.Blow,
    *,
    by: str = "ana",
    unit: str = "c-aelfric",
    saved: list[Saga] | None = None,
    blind: bool = False,
    rng: random.Random | None = None,
) -> chronicle.Entry:
    book = chronicle.read(saga, session)
    call = fight_turns.ActCall(saga.fights[0].id, unit, blow, blind=blind)
    return fight_turns.act(
        book,
        saga,
        session,
        call,
        by=by,
        rng=rng or random.Random(7),
        save=(saved if saved is not None else []).append,
    )


def _entries(saga: Saga, session: Session) -> list[chronicle.Entry]:
    book = chronicle.read(saga, session)
    book.refresh()
    return book.entries


def test_a_player_takes_their_turn_and_the_next_turn_posts() -> None:
    saga, session, _book = begun()
    fight = _fight(saga, session)
    saved: list[Saga] = []

    last = _act(saga, session, rules.Blow(rules.ATTACK, "wyrm-1"), saved=saved)

    *_, blow, turn = _entries(saga, session)
    assert blow.kind == chronicle.BLOW and blow.author == "ana"
    assert blow.body["actor"] == "Aelfric" and blow.body["dice"]
    assert turn.kind == chronicle.TURN and turn.body["unit_id"] == "wyrm-1"
    assert last.number == turn.number
    assert saved == [saga]
    # The fight's own log keeps the dice, as Next Blow's does.
    assert any("Dice" in line or "die" in line for line in fight.log[-1].lines)


def test_no_one_else_takes_a_players_turn() -> None:
    saga, session, _book = begun()
    _fight(saga, session)

    with pytest.raises(ValueError, match=table_rules.NOT_YOUR_TURN):
        _act(saga, session, rules.Blow(rules.ATTACK, "wyrm-1"), by="ben")


def test_the_storyguide_takes_anyones_turn() -> None:
    saga, session, _book = begun()
    _fight(saga, session)

    _act(saga, session, rules.Blow(rules.ATTACK, "wyrm-1"), by=HOST)

    assert _entries(saga, session)[-2].author == HOST


def test_a_turn_that_has_passed_cant_be_taken() -> None:
    saga, session, _book = begun()
    _fight(saga, session)

    with pytest.raises(ValueError, match="That turn has passed"):
        _act(saga, session, rules.Blow(rules.ATTACK, "wyrm-1"), by=HOST, unit="wyrm-1")


@pytest.mark.parametrize(
    "blow",
    [
        rules.Blow("Leap over the moon", "wyrm-1"),
        rules.Blow(rules.ATTACK, "c-aelfric"),
        rules.Blow(rules.ATTACK, "no-one"),
        rules.Blow(rules.CAST, "wyrm-1", spell="unknown-spell"),
        rules.Blow(rules.CAST, "wyrm-1", spell=rules.SPONTANEOUS, arts="Creo Nothing"),
        rules.Blow(rules.DEVICE, "wyrm-1", effect="d|e"),
        rules.Blow(rules.CHARGE, "wyrm-1", saddle="a throne"),
        rules.Blow(rules.CAST, "wyrm-1", spell=rules.SPONTANEOUS, arcane="a hair"),
        rules.Blow(rules.CAST, "wyrm-1", spell=rules.SPONTANEOUS, level=1001),
        rules.Blow(rules.CAST, "wyrm-1", spell=rules.SPONTANEOUS, damage=101),
        rules.Blow(rules.CAST, "wyrm-1", spell=rules.SPONTANEOUS, damage=-1),
        rules.Blow(rules.CHARGE, "wyrm-1", horse_size=11),
        rules.Blow(rules.DEVICE, "wyrm-1", aim_steps=101),
    ],
)
def test_a_blow_the_turn_doesnt_offer_is_refused(blow: rules.Blow) -> None:
    saga, session, _book = begun()
    saga.characters[0].arts = {"Creo": ArtScore(15)}  # Cast a Spell is open
    _fight(saga, session)

    with pytest.raises(ValueError):
        _act(saga, session, blow)


def test_a_spontaneous_spell_is_cast_from_the_card() -> None:
    saga, session, _book = begun()
    saga.characters[0].arts = {"Creo": ArtScore(15)}
    _fight(saga, session)
    blow = rules.Blow(
        rules.CAST,
        "wyrm-1",
        spell=rules.SPONTANEOUS,
        arts="Creo Ignem",
        level=5,
        arcane="Hours or days",
        casting_requisites=("Rego",),
    )

    _act(saga, session, blow)

    assert _entries(saga, session)[-2].kind == chronicle.BLOW


class _Botching(random.Random):
    """A d10 that throws a 0, then 0 again, then 5s."""

    def __init__(self) -> None:
        super().__init__(0)
        self.faces = [0, 0]

    def randrange(self, *_args: object, **_kwargs: object) -> int:  # type: ignore[override]
        return self.faces.pop(0) if self.faces else 5


def test_a_seats_botched_spell_warps_its_caster_and_says_so() -> None:
    saga, session, _book = begun()
    magus = saga.characters[0]
    magus.arts = {"Creo": ArtScore(15), "Ignem": ArtScore(15)}
    fight = _fight(saga, session)
    blow = rules.Blow(
        rules.CAST,
        "wyrm-1",
        spell=rules.SPONTANEOUS,
        arts="Creo Ignem",
        level=5,
        arcane="Hours or days",
    )

    _act(saga, session, blow, rng=_Botching())

    assert magus.aging.warping_points == 1
    assert any("Warping Point" in line for line in fight.log[-1].lines)


@pytest.mark.parametrize(
    "blow",
    [
        rules.Blow(rules.ATTACK, "wyrm-1"),
        rules.Blow(
            rules.CAST,
            "wyrm-1",
            spell=rules.SPONTANEOUS,
            arts="Creo Ignem",
            level=5,
            damage=10,
            fatiguing=True,
            arcane="Hours or days",
            casting_requisites=("Rego", "Corpus"),
            named=True,
            symbol=True,
        ),
        rules.Blow(rules.CHARGE, "wyrm-1", horse_size=2, saddle="cantled"),
        rules.Blow(rules.DEVICE, "wyrm-1", effect="d|e", aim_steps=3, indirect=True),
    ],
)
def test_a_turn_crosses_to_the_host_whole(blow: rules.Blow) -> None:
    """What a seat sends is read back as the same turn: no choice lost."""
    call = fight_turns.ActCall("f1", "aelfric", blow, blind=True)

    assert fight_turns.call_of(fight_turns.body_of(call)) == call


def test_a_turn_already_taken_from_another_copy_of_the_saga_is_refused() -> None:
    """A seat took the turn while the host's window held its saga: the
    Chronicle, which both share, says the turn has passed."""
    saga, session, _book = begun()
    _fight(saga, session)
    stale = copy.deepcopy(saga)
    stale_session = next(s for s in stale.sessions if s.id == session.id)
    _act(saga, session, rules.Blow(rules.ATTACK, "wyrm-1"))

    with pytest.raises(ValueError, match="That turn has passed"):
        _act(stale, stale_session, rules.Blow(rules.ATTACK, "wyrm-1"))


def test_a_blow_struck_but_not_posted_says_so(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, session, _book = begun()
    _fight(saga, session)
    saved: list[Saga] = []

    def locked(*_args: object, **_kwargs: object) -> chronicle.Entry:
        raise OSError("locked")

    monkeypatch.setattr(chronicle.Chronicle, "add", locked)
    with pytest.raises(ValueError, match="was struck"):
        _act(saga, session, rules.Blow(rules.ATTACK, "wyrm-1"), saved=saved)
    assert saved == [saga]


def test_the_storyguide_strikes_a_blind_blow_from_the_card() -> None:
    saga, session, _book = begun()
    _fight(saga, session)

    _act(saga, session, rules.Blow(rules.ATTACK, "wyrm-1"), by=HOST, blind=True)

    blow = _entries(saga, session)[-2]
    assert blow.kind == chronicle.BLOW
    assert blow.audience == chronicle.storyguide_only()


def test_a_player_strikes_no_blind_blow() -> None:
    saga, session, _book = begun()
    _fight(saga, session)

    with pytest.raises(ValueError, match="storyguide"):
        _act(saga, session, rules.Blow(rules.ATTACK, "wyrm-1"), blind=True)


def test_a_fight_over_takes_no_turn() -> None:
    saga, session, _book = begun()
    fight = _fight(saga, session)
    fight.over = "The wyrm flees."

    with pytest.raises(ValueError, match="over"):
        _act(saga, session, rules.Blow(rules.ATTACK, "wyrm-1"))


def test_a_fight_outside_the_session_takes_no_turn() -> None:
    saga, session, _book = begun()
    fight = _fight(saga, session)
    fight.session_id = ""

    with pytest.raises(ValueError, match="this Session"):
        _act(saga, session, rules.Blow(rules.ATTACK, "wyrm-1"))
