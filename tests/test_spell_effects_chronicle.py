"""A spell's effects at the table: Next Blow offers them to the storyguide
ticked (the house rule, on by default) or lands them at once, the
Chronicle keeps what landed, and a Strike of the blow takes it back."""

from __future__ import annotations

import random
from typing import Any

import pytest
from blow_support import blow_form
from chronicle_support import HOST, begun

from ars_magica_manager import chronicle, fights
from ars_magica_manager.commands import Form, Refuse, Then
from ars_magica_manager.forms import free_roll
from ars_magica_manager.models import (
    CHARACTER_FIGHTER,
    ArtScore,
    Combatant,
    Fight,
    FightSide,
    KnownSpell,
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
CAST = {"action": rules.CAST, "target": "brigand", "spell": "weeps"}


def _table(
    *, confirm: bool = True
) -> tuple[Saga, Session, chronicle.Chronicle, Fight, Combatant]:
    """Aelfric (Perdo 10, Corpus 10) against a brigand, at a Session."""
    saga, session, book = begun()
    saga.characters[0].arts["perdo"] = ArtScore(xp=55)
    saga.characters[0].arts["corpus"] = ArtScore(xp=55)
    saga.spells = [WEEPS]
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
    return saga, session, book, fight, brigand


def _cast(saga: Saga, fight: Fight, **values: Any) -> Any:
    """Next Blow casting the Wound that Weeps: 26 against 15, penetrating."""
    form = blow_form(saga, fight, Scripted(5, 2, 6))
    return form.apply({**CAST, **values})


def _entries(book: chronicle.Chronicle, kind: str) -> list[chronicle.Entry]:
    book.refresh()
    return [e for e in book.entries if e.kind == kind]


def _confirm(step: Any, **ticks: bool) -> Any:
    assert isinstance(step, Then) and isinstance(step.step, Form)
    form = step.step
    values = {f.key: f.value for f in form.fields() if f.kind == "check"}
    return form.apply({**values, **ticks})


def test_the_storyguide_is_offered_the_effects_ticked_and_confirms_them():
    saga, _session, book, fight, brigand = _table()
    step = _cast(saga, fight)
    assert brigand.wounds.light == 0
    checks = [f for f in step.step.fields() if f.kind == "check"]
    assert [(f.label, f.value) for f in checks] == [
        ("Brigand takes a Light Wound", True),
        ("Brigand loses 1 Fatigue level", True),
    ]
    _confirm(step)
    assert brigand.wounds.light == 1 and brigand.fatigue_level == "winded"
    blow = _entries(book, chronicle.BLOW)[-1]
    landed = _entries(book, chronicle.SPELL_EFFECTS)[-1]
    assert landed.body["roll"] == blow.number
    assert landed.body["applied"] == [
        {"combatant": "brigand", "wound": "light", "fatigue": 0},
        {"combatant": "brigand", "wound": "", "fatigue": 1},
    ]


def test_an_effect_unticked_doesnt_land():
    saga, _session, _book, fight, brigand = _table()
    step = _cast(saga, fight)
    _confirm(step, effect_0=False)
    assert brigand.wounds.light == 0 and brigand.fatigue_level == "winded"


def test_a_blow_on_a_defense_n_a_waits_unticked_from_the_chronicle_too():
    # Even with the house rule off: the storyguide's say is the point.
    saga, _session, book, fight, brigand = _table(confirm=False)
    brigand.defence = None
    step = blow_form(saga, fight, Scripted(5, 2, 6)).apply(
        {"action": rules.ATTACK, "target": "brigand"}
    )
    assert isinstance(step, Then) and step.step.title == rules.UNDEFENDED
    blow = _entries(book, chronicle.BLOW)[-1]
    assert blow.number in chronicle.unconfirmed(book)
    later = fights.confirm_effects(saga, book, blow.number)
    assert isinstance(later, Form) and later.title == rules.UNDEFENDED
    checks = [f for f in later.fields() if f.kind == "check"]
    assert checks and not any(f.value for f in checks)
    # Too late once the fight restarts: the refusal keeps the blow's title.
    rules.restart(saga, fight)
    gone = fights.confirm_effects(saga, book, blow.number)
    assert isinstance(gone, Refuse) and gone.title == rules.UNDEFENDED


def test_harm_on_a_member_still_waits_when_the_one_struck_has_left():
    saga, _session, book, fight, brigand = _table(confirm=False)
    brigand.defence = None
    blow_form(saga, fight, Scripted(5, 2, 6)).apply(
        {"action": rules.ATTACK, "target": "brigand"}
    )
    blow = _entries(book, chronicle.BLOW)[-1]
    wisp = Combatant("Wisp", id="wisp", defence=None)
    fight.sides[1].combatants.append(wisp)
    pending = blow.body["pending"][0]
    blow.body["pending"].append({**pending, "holder": "wisp"})
    fight.sides[1].combatants.remove(brigand)
    later = fights.confirm_effects(saga, book, blow.number)
    assert isinstance(later, Form)
    labels = [f.label for f in later.fields() if f.kind == "check"]
    assert labels == [f"Wisp {pending['text']}"]


def test_with_the_house_rule_off_they_land_at_once_and_show_on_the_blow():
    saga, _session, book, fight, brigand = _table(confirm=False)
    said = _cast(saga, fight)
    assert isinstance(said, list)
    assert brigand.wounds.light == 1
    blow = _entries(book, chronicle.BLOW)[-1]
    assert "Brigand takes a Light Wound" in blow.body["text"]
    assert blow.body["applied"][0]["wound"] == "light"


def test_striking_the_blow_undoes_what_landed_at_once():
    saga, session, book, fight, brigand = _table(confirm=False)
    _cast(saga, fight)
    blow = _entries(book, chronicle.BLOW)[-1]
    free_roll.strike_form(book, session, blow.number, HOST, saga).apply(
        {"reason": "Wrong spell"}
    )
    assert brigand.wounds.light == 0 and brigand.fatigue_level == "fresh"


def test_striking_the_blow_undoes_what_the_storyguide_confirmed():
    saga, session, book, fight, brigand = _table()
    _confirm(_cast(saga, fight))
    blow = _entries(book, chronicle.BLOW)[-1]
    free_roll.strike_form(book, session, blow.number, HOST, saga).apply(
        {"reason": "Wrong spell"}
    )
    assert brigand.wounds.light == 0 and brigand.fatigue_level == "fresh"


def test_a_struck_blows_effects_cant_then_be_confirmed():
    saga, session, book, fight, brigand = _table()
    step = _cast(saga, fight)
    blow = _entries(book, chronicle.BLOW)[-1]
    free_roll.strike_form(book, session, blow.number, HOST, saga).apply(
        {"reason": "Wrong spell"}
    )
    said = _confirm(step)
    assert brigand.wounds.light == 0
    assert any("struck" in line for line in said)


def test_a_blow_without_effects_cant_be_struck():
    saga, session, book, fight, _brigand = _table()
    form = blow_form(saga, fight, Scripted(5, 2, 5, 5))
    form.apply({"action": rules.ATTACK, "target": "brigand"})
    blow = _entries(book, chronicle.BLOW)[-1]
    with pytest.raises(ValueError):
        chronicle.strike(book, session, blow.number, "No", by=HOST, saga=saga)


def test_next_blow_fills_the_damage_from_the_spell_chosen():
    saga, _session, _book, fight, _brigand = _table()
    decay = Spell(
        id="decay",
        name="Wither the Flesh",
        technique="Perdo",
        form="Corpus",
        level=10,
        effects=[SpellEffect("damage", amount=10, no_soak=True)],
    )
    saga.spells = [decay, WEEPS]
    saga.characters[0].spells_known = [KnownSpell("decay"), KnownSpell("weeps")]
    rules.begin(saga, fight, Scripted(5, 2))
    fields = {f.key: f for f in fights.blow_fields(saga, fight)}
    # An attack first: no damage until a spell is cast.
    assert fields["spell_damage"].value is None
    fills = fields["spell"].fills
    assert fills is not None
    assert fills({"action": rules.CAST, "spell": "weeps"}) == {"spell_damage": None}
    assert fills({"action": rules.CAST, "spell": "decay"}) == {"spell_damage": 10}
    acting = fields["action"].fills
    assert acting is not None
    assert acting({"action": rules.CAST, "spell": "decay"}) == {"spell_damage": 10}
    # A device's damage is its own, never the spell's still chosen.
    assert acting({"action": rules.DEVICE, "spell": "decay"}) == {"spell_damage": None}


KILLS = Spell(
    id="weeps",
    name="The Wound that Weeps",
    technique="Perdo",
    form="Corpus",
    level=15,
    effects=[SpellEffect("wound", wound="dead")],
)


def test_confirmed_effects_that_down_the_last_foe_end_the_fight():
    saga, _session, book, fight, brigand = _table()
    saga.spells = [KILLS]
    step = _cast(saga, fight)
    assert not fight.over
    said = _confirm(step)
    assert brigand.wounds.dead
    assert fight.over and fight.recorded
    assert fight.log[-1].text == fight.over
    assert any("Brigand is killed" in entry.text for entry in fight.log)
    assert _entries(book, chronicle.FIGHT_ENDED)
    assert any(fight.over in line for line in said)


def test_effects_of_a_blow_the_chronicle_refused_attach_to_no_other(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, _session, book, fight, brigand = _table()
    earlier = {"fight_id": fight.id, "round": 1, "text": "Earlier.", "actor": "x"}
    book.add(chronicle.BLOW, HOST, chronicle.table(), earlier)
    monkeypatch.setattr(fights.fight_posts, "post", lambda *_a, **_k: "No room.")
    _confirm(_cast(saga, fight))
    assert brigand.wounds.light == 1
    assert not _entries(book, chronicle.SPELL_EFFECTS)


def test_striking_a_blow_that_ended_the_fight_says_its_end_stands():
    saga, session, book, fight, brigand = _table(confirm=False)
    saga.spells = [KILLS]
    _cast(saga, fight)
    assert fight.over
    blow = _entries(book, chronicle.BLOW)[-1]
    said = free_roll.strike_form(book, session, blow.number, HOST, saga).apply(
        {"reason": "Wrong spell"}
    )
    assert not brigand.wounds.dead
    assert any("still over" in line for line in said)


def test_a_struck_blows_effects_read_struck_too():
    saga, session, book, fight, _brigand = _table()
    _confirm(_cast(saga, fight))
    blow = _entries(book, chronicle.BLOW)[-1]
    free_roll.strike_form(book, session, blow.number, HOST, saga).apply(
        {"reason": "Wrong spell"}
    )
    landed = _entries(book, chronicle.SPELL_EFFECTS)[-1]
    line = chronicle.line(landed, chronicle.voided(book))
    assert line.startswith("STRUCK (Wrong spell): ")


def test_blind_effects_say_so():
    saga, _session, book, fight, _brigand = _table()
    _confirm(_cast(saga, fight, **{fights.fight_posts.VISIBILITY: chronicle.BLIND}))
    landed = _entries(book, chronicle.SPELL_EFFECTS)[-1]
    assert chronicle.line(landed, {}).endswith("[Blind]")


def test_a_seat_isnt_sent_what_landed():
    saga, _session, _book, fight, _brigand = _table(confirm=False)
    _cast(saga, fight)
    assert "applied" in chronicle.KINDS[chronicle.BLOW].held_back
    assert "applied" in chronicle.KINDS[chronicle.SPELL_EFFECTS].held_back
