"""A spell cast from a turn's action card (fight_turns.py) does what one
cast from Next Blow does: its Damage is filled in from the spell, and its
effects wait on the blow for the storyguide to confirm (the house rule,
on by default) or land at once."""

from __future__ import annotations

import random
from typing import Any

from chronicle_support import HOST, begun

from ars_magica_manager import chronicle, fight_turns, fights
from ars_magica_manager.commands import Act, Form, Refuse
from ars_magica_manager.forms import action_card, free_roll
from ars_magica_manager.models import (
    CHARACTER_FIGHTER,
    ArtScore,
    Combatant,
    Fight,
    FightSide,
    KnownSpell,
    Modifier,
    Saga,
    Session,
    Spell,
    SpellEffect,
)
from ars_magica_manager.rules import fight as rules
from ars_magica_manager.rules import options


class Scripted(random.Random):
    """A d10 that throws the faces given, in order (then 5s)."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args: object, **kwargs: object) -> int:  # type: ignore[override]
        return self.faces.pop(0) if self.faces else 5


WEEPS = Spell(
    id="weeps",
    name="The Wound that Weeps",
    technique="Perdo",
    form="Corpus",
    level=15,
    effects=[SpellEffect("wound", wound="light"), SpellEffect("fatigue", amount=1)],
)
DECAY = Spell(
    id="decay",
    name="Wither the Flesh",
    technique="Perdo",
    form="Corpus",
    level=10,
    effects=[SpellEffect("damage", amount=10, no_soak=True)],
)


def _table(
    *, confirm: bool = True
) -> tuple[Saga, Session, chronicle.Chronicle, Fight, Combatant]:
    """Aelfric (Ana's, tonight; Perdo 10, Corpus 10) against a brigand, at a
    Session; Next Round has rolled Initiative and stopped at Aelfric's turn."""
    saga, session, book = begun()
    aelfric = saga.characters[0]
    aelfric.arts["perdo"] = ArtScore(xp=55)
    aelfric.arts["corpus"] = ArtScore(xp=55)
    aelfric.background.player_ids = ["ana"]
    aelfric.spells_known = [KnownSpell("weeps"), KnownSpell("decay")]
    session.coming = ["ana"]
    saga.spells = [WEEPS, DECAY]
    saga.rule_options = options.normalized({options.CONFIRM_SPELL_EFFECTS: confirm})
    brigand = Combatant("Brigand", id="brigand", init=-20)
    fight = Fight(
        "Fray",
        sides=[
            FightSide(
                "Ours",
                combatants=[
                    Combatant("Aelfric", CHARACTER_FIGHTER, "aelfric", id="a", init=30)
                ],
            ),
            FightSide("Theirs", combatants=[brigand]),
        ],
    )
    saga.fights = [fight]
    step = fights.next_round(saga, fight, Scripted(5, 2))
    assert isinstance(step, Act)
    step.apply()
    return saga, session, book, fight, brigand


def _turn(book: chronicle.Chronicle) -> chronicle.Entry:
    book.refresh()
    return next(e for e in reversed(book.entries) if e.kind == chronicle.TURN)


def _cast(saga: Saga, session: Session, book: chronicle.Chronicle) -> chronicle.Entry:
    """Ana casts the Wound that Weeps from the card: 26 against 15."""
    call = fight_turns.ActCall(
        saga.fights[0].id, "a", rules.Blow(rules.CAST, "brigand", spell="weeps")
    )
    fight_turns.act(book, saga, session, call, by="ana", rng=Scripted(6), save=id)
    book.refresh()
    return next(e for e in reversed(book.entries) if e.kind == chronicle.BLOW)


def _confirm(saga: Saga, book: chronicle.Chronicle, number: int, **ticks: bool) -> Any:
    form = fights.confirm_effects(saga, book, number)
    assert isinstance(form, Form)
    values = {f.key: f.value for f in form.fields() if f.kind == "check"}
    return form.apply({**values, **ticks})


def test_the_card_fills_the_damage_from_the_spell_chosen() -> None:
    _saga, _session, book, _fight, _brigand = _table()
    turn = _turn(book)
    assert turn.body["damage"] == {"decay": 10}
    form = action_card.action_form(turn, lambda _call: None)
    fields = {f.key: f for f in form.fields()}
    fills = fields["spell"].fills
    assert fills is not None
    assert fills({"action": rules.CAST, "spell": "decay"}) == {"spell_damage": 10}
    assert fills({"action": rules.CAST, "spell": "weeps"}) == {"spell_damage": None}


def test_a_spell_cast_from_the_card_waits_for_the_storyguide() -> None:
    saga, _session, book, _fight, brigand = _table()
    blow = _cast(saga, _session, book)
    assert brigand.wounds.light == 0
    assert blow.number in chronicle.unconfirmed(book)

    _confirm(saga, book, blow.number)

    assert brigand.wounds.light == 1 and brigand.fatigue_level == "winded"
    landed = [e for e in book.entries if e.kind == chronicle.SPELL_EFFECTS]
    assert landed[-1].body["roll"] == blow.number
    assert blow.number not in chronicle.unconfirmed(book)


def test_effects_turned_down_are_not_offered_again() -> None:
    saga, session, book, _fight, brigand = _table()
    blow = _cast(saga, session, book)

    said = _confirm(saga, book, blow.number, effect_0=False, effect_1=False)

    assert brigand.wounds.light == 0
    assert any("No effects land" in line for line in said)
    assert blow.number not in chronicle.unconfirmed(book)


def test_a_struck_blows_effects_are_not_offered() -> None:
    saga, session, book, _fight, _brigand = _table()
    blow = _cast(saga, session, book)
    free_roll.strike_form(book, session, blow.number, HOST, saga).apply(
        {"reason": "Wrong spell"}
    )
    assert blow.number not in chronicle.unconfirmed(book)


def test_with_the_house_rule_off_they_land_at_once_from_the_card() -> None:
    saga, session, book, _fight, brigand = _table(confirm=False)
    blow = _cast(saga, session, book)
    assert brigand.wounds.light == 1
    assert blow.number not in chronicle.unconfirmed(book)


def test_two_confirm_forms_for_one_blow_land_its_effects_once() -> None:
    saga, session, book, _fight, brigand = _table()
    blow = _cast(saga, session, book)
    first = fights.confirm_effects(saga, book, blow.number)
    second = fights.confirm_effects(saga, book, blow.number)
    assert isinstance(first, Form) and isinstance(second, Form)
    ticked = {"effect_0": True, "effect_1": True}

    first.apply(ticked)
    said = second.apply(ticked)

    assert brigand.wounds.light == 1
    assert any("aren't waiting any more" in line for line in said)
    settled = [e for e in book.entries if e.kind == chronicle.SPELL_EFFECTS]
    assert len(settled) == 1


def test_a_restarted_fights_old_effects_are_not_offered() -> None:
    saga, session, book, fight, brigand = _table()
    blow = _cast(saga, session, book)
    rules.restart(saga, fight)
    assert blow.number not in fights.waiting(saga, book)
    assert isinstance(fights.confirm_effects(saga, book, blow.number), Refuse)

    # Nor once the fight has begun again.
    step = fights.next_round(saga, fight, Scripted(5, 2))
    assert isinstance(step, Act)
    step.apply()
    assert blow.number not in fights.waiting(saga, book)
    assert brigand.wounds.light == 0


def test_effects_are_not_offered_once_the_session_is_over() -> None:
    saga, session, book, _fight, _brigand = _table()
    blow = _cast(saga, session, book)
    session.under_way = False
    assert blow.number not in fights.waiting(saga, book)
    assert isinstance(fights.confirm_effects(saga, book, blow.number), Refuse)


def test_effects_are_not_offered_once_the_fight_is_gone() -> None:
    saga, session, book, _fight, _brigand = _table()
    blow = _cast(saga, session, book)
    saga.fights = []
    assert blow.number not in fights.waiting(saga, book)


def test_effects_on_a_victim_gone_from_the_fight_are_refused() -> None:
    saga, session, book, fight, _brigand = _table()
    blow = _cast(saga, session, book)
    fight.sides[1].combatants = []
    refused = fights.confirm_effects(saga, book, blow.number)
    assert isinstance(refused, Refuse)
    assert "left the fight" in refused.why
    assert not [e for e in book.entries if e.kind == chronicle.SPELL_EFFECTS]


SLOW = Spell(
    id="slow",
    name="The Leaden Limbs",
    technique="Perdo",
    form="Corpus",
    level=15,
    duration="Diameter",
    effects=[
        SpellEffect(
            "condition",
            condition="Slowed",
            modifiers=[Modifier("combat_initiative", amount=-5)],
        )
    ],
)


def test_a_condition_waits_lands_with_its_beginning_and_is_struck() -> None:
    saga, session, book, fight, brigand = _table()
    saga.spells.append(SLOW)
    saga.characters[0].spells_known.append(KnownSpell("slow"))
    call = fight_turns.ActCall(
        fight.id, "a", rules.Blow(rules.CAST, "brigand", spell="slow")
    )
    fight_turns.act(book, saga, session, call, by="ana", rng=Scripted(6), save=id)
    book.refresh()
    blow = next(e for e in reversed(book.entries) if e.kind == chronicle.BLOW)
    assert brigand.conditions == []

    _confirm(saga, book, blow.number)

    [made] = brigand.conditions
    assert (made.name, made.spell_id, made.spell_name, made.duration) == (
        "Slowed",
        "slow",
        "The Leaden Limbs",
        "Diameter",
    )
    assert (made.fight_id, made.round, made.session_id) == (fight.id, 1, session.id)
    assert made.modifiers == [Modifier("combat_initiative", amount=-5)]

    free_roll.strike_form(book, session, blow.number, HOST, saga).apply(
        {"reason": "Wrong spell"}
    )
    assert brigand.conditions == []


def test_next_blows_effects_left_unconfirmed_wait_on_the_blow() -> None:
    saga, _session, book, fight, brigand = _table()
    form = fights.next_blow(saga, fight, Scripted(6))
    assert isinstance(form, Form)
    # The storyguide closes the Spell Effects form without confirming.
    form.apply({"action": rules.CAST, "target": "brigand", "spell": "weeps"})
    book.refresh()
    blow = next(e for e in reversed(book.entries) if e.kind == chronicle.BLOW)
    assert blow.number in chronicle.unconfirmed(book)
    _confirm(saga, book, blow.number)
    assert brigand.wounds.light == 1
