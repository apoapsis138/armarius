"""The Within my Focus tick (DE p. 94) for a Spontaneous spell cast in a
fight, in a lacuna and in a dream, as it is on Cast a Spell: the lowest Art
counts again in the Casting Score, and only a caster with a Focus is asked."""

from typing import Any

from ars_magica_manager import chronicle, fight_turns, fights
from ars_magica_manager.forms import action_card, cast_spell, lacuna, tmre_dreams
from ars_magica_manager.models import (
    ArtScore,
    Character,
    Combatant,
    Fight,
    FightSide,
    KnownSpell,
    Saga,
    Spell,
)
from ars_magica_manager.remote import acting
from ars_magica_manager.rules import fight as rules
from ars_magica_manager.rules.xp import art_xp
from tests.test_magical_focus import _cast_values, _focused

FOCUS = "vf_major_magical_focus"


def _fighting(*vf_ids: str) -> tuple[Saga, Character, Fight]:
    magus = _focused(*vf_ids)
    fight = Fight(
        "Test",
        sides=[
            FightSide(
                "Ours", combatants=[Combatant("Magus", "character", "m", id="magus")]
            ),
            FightSide("Theirs", combatants=[Combatant("Bear", id="bear", soak=0)]),
        ],
    )
    saga = Saga(id="s", name="S", characters=[magus], fights=[fight])
    return saga, magus, fight


def _odds(saga: Saga, fight: Fight, **blow: Any) -> rules.MagicOdds:
    every = rules.units(saga, fight)
    spontaneous = rules.Blow(
        rules.CAST,
        "bear",
        spell=rules.SPONTANEOUS,
        arts="Muto Animal",
        level=10,
        **blow,
    )
    found = rules.spell_odds(saga, fight, every["magus"], every["bear"], spontaneous)
    assert found is not None and found.breakdown is not None
    return found


def test_a_fights_spontaneous_spell_with_the_tick_scores_as_cast_a_spell():
    saga, magus, fight = _fighting(FOCUS)
    plain = _odds(saga, fight)
    ticked = _odds(saga, fight, in_focus=True)
    table = cast_spell.casting(saga, _cast_values(saga, magus, in_focus=True))
    assert (plain.breakdown.total, ticked.breakdown.total) == (32, 46)  # type: ignore[union-attr]
    assert ticked.breakdown.total == table.score.total  # type: ignore[union-attr]


def test_a_fights_tick_adds_nothing_without_a_focus():
    saga, _magus, fight = _fighting()
    assert _odds(saga, fight, in_focus=True).breakdown.total == 32  # type: ignore[union-attr]


def test_a_blow_reads_the_tick_from_next_blow_s_values():
    blow = fights.blow_of({"action": rules.CAST, "spell": "x", "in_focus": True})
    assert blow.in_focus
    assert not fights.blow_of({"action": rules.CAST}).in_focus


def test_next_blow_offers_the_tick_only_to_a_caster_with_a_focus():
    saga, _magus, fight = _fighting(FOCUS)
    fight.round = 1
    fight.order = ["magus", "bear"]
    [tick] = [f for f in fights.blow_fields(saga, fight) if f.key == "in_focus"]
    assert (tick.kind, tick.value, tick.label) == ("check", False, "Within my Focus")
    assert tick.show_if is not None
    spont = {"action": rules.CAST, "spell": rules.SPONTANEOUS}
    assert tick.show_if(spont)
    assert not tick.show_if({"action": rules.CAST, "spell": "x"})
    plain_saga, _m, plain_fight = _fighting()
    plain_fight.round = 1
    plain_fight.order = ["magus", "bear"]
    keys = [f.key for f in fights.blow_fields(plain_saga, plain_fight)]
    assert "in_focus" not in keys


def test_the_inspector_counts_the_tick():
    saga, _magus, fight = _fighting(FOCUS)
    fight.round = 1
    fight.order = ["magus", "bear"]
    values = {
        "action": rules.CAST,
        "target": "bear",
        "spell": rules.SPONTANEOUS,
        "arts": "Muto Animal",
        "level": 10,
    }
    plain = fights.blow_live(saga, fight, values)
    ticked = fights.blow_live(saga, fight, {**values, "in_focus": True})
    assert plain != ticked


def test_a_turn_offers_the_focus_only_to_a_magus_who_has_one():
    saga, _magus, fight = _fighting(FOCUS)
    every = rules.units(saga, fight)
    assert rules.offers_focus(every["magus"])
    assert not rules.offers_focus(every["bear"])
    assert not rules.offers_focus(None)
    plain_saga, _m, plain_fight = _fighting()
    assert not rules.offers_focus(rules.units(plain_saga, plain_fight)["magus"])


def _turn_entry(**more: object) -> chronicle.Entry:
    body = {
        "fight_id": "f",
        "unit_id": "magus",
        "unit": "Magus",
        "actions": [rules.CAST],
        "foes": [["Bear", "bear"]],
        "spells": [],
        "effects": [],
        **more,
    }
    return chronicle.Entry(1, "", chronicle.TURN, "", chronicle.table(), body=body)


def test_the_seat_card_offers_the_tick_and_sends_it_to_the_host():
    sent: list[fight_turns.ActCall] = []
    form = action_card.action_form(_turn_entry(focus=True), sent.append)
    assert "in_focus" in [f.key for f in form.fields()]
    plain = action_card.action_form(_turn_entry(), sent.append)
    assert "in_focus" not in [f.key for f in plain.fields()]
    values = {f.key: f.value for f in form.fields()}
    form.apply(
        {
            **values,
            "action": rules.CAST,
            "spell": rules.SPONTANEOUS,
            "target": "bear",
            "in_focus": True,
        }
    )
    assert sent[0].blow.in_focus
    body = fight_turns.body_of(sent[0])
    assert body["in_focus"] is True
    assert fight_turns.call_of(body).blow.in_focus
    # Sent only when ticked: a host from before the tick refuses unknown keys.
    unticked = fight_turns.call_of({**body, "in_focus": False})
    assert "in_focus" not in fight_turns.body_of(unticked)


def test_a_seats_act_message_takes_the_tick_as_an_optional_flag():
    (spec,) = acting.act_specs("s")
    flag = spec.fields["in_focus"]
    assert flag.kind is bool and not flag.required


def test_an_older_turn_entry_has_no_focus_key():
    assert chronicle.TurnBody.__annotations__["focus"]
    form = action_card.action_form(_turn_entry(), lambda _call: None)
    assert "in_focus" not in [f.key for f in form.fields()]


def _lacuna_saga(*vf_ids: str) -> tuple[Saga, Character]:
    magus = _focused(*vf_ids)
    return Saga(id="s", name="S", characters=[magus]), magus


def _lacuna_values(saga: Saga, magus: Character, **more: object) -> dict[str, Any]:
    values: dict[str, Any] = {f.key: f.value for f in lacuna.lacuna_fields(saga, magus)}
    values.update(
        spell=lacuna.SPONTANEOUS, technique="Muto", form="Animal", level=5, **more
    )
    return values


def _lacuna_score(saga: Saga, magus: Character, **more: object) -> int:
    first = lacuna.lines(saga, magus, _lacuna_values(saga, magus, **more))[0]
    return int(first.split()[2])


def test_lacuna_counts_the_tick_in_a_spontaneous_spell():
    saga, magus = _lacuna_saga(FOCUS)
    plain = _lacuna_score(saga, magus)
    assert _lacuna_score(saga, magus, in_focus=True) == plain + 14


def test_lacuna_offers_the_tick_only_with_a_focus_and_a_spontaneous_spell():
    saga, magus = _lacuna_saga(FOCUS)
    saga.spells = [Spell("blast", "Blast", "Muto", "Animal", level=15)]
    magus.spells_known = [KnownSpell("blast")]
    [tick] = [f for f in lacuna.lacuna_fields(saga, magus) if f.key == "in_focus"]
    assert (tick.kind, tick.value, tick.label) == ("check", False, "Within my Focus")
    assert tick.show_if is not None
    assert tick.show_if(_lacuna_values(saga, magus))
    assert not tick.show_if({**_lacuna_values(saga, magus), "spell": "blast"})
    plain, bare = _lacuna_saga()
    assert "in_focus" not in [f.key for f in lacuna.lacuna_fields(plain, bare)]


def _dream_values(saga: Saga, who: Character, **more: object) -> dict[str, Any]:
    values: dict[str, Any] = {
        f.key: f.value for f in tmre_dreams.dream_fields(saga, who)
    }
    values.update(
        roll=tmre_dreams.SPELL, spell=tmre_dreams.SPONTANEOUS, technique="Muto", **more
    )
    return values


def _dream_score(saga: Saga, who: Character, **more: object) -> int:
    score, _what, _level, _spont = tmre_dreams._spell_score(
        saga, who, _dream_values(saga, who, **more)
    )
    return int(score.total)


def test_dreams_count_the_tick_in_a_spontaneous_spell():
    saga, magus = _lacuna_saga(FOCUS)
    # A dream's score uses Imaginem, so that is the lowest Art counted again.
    magus.arts["imaginem"] = ArtScore(xp=art_xp(8))
    plain = _dream_score(saga, magus)
    ticked = _dream_score(saga, magus, in_focus=True)
    assert ticked == plain + 8
    lines = tmre_dreams.dream_lines(
        saga, magus, _dream_values(saga, magus, in_focus=True)
    )
    assert f"Casting Score [b]{ticked}[/]" in lines[1]


def test_dreams_offer_the_tick_only_with_a_focus_and_a_spontaneous_spell():
    saga, magus = _lacuna_saga(FOCUS)
    [tick] = [f for f in tmre_dreams.dream_fields(saga, magus) if f.key == "in_focus"]
    assert (tick.kind, tick.value, tick.label) == ("check", False, "Within my Focus")
    assert tick.show_if is not None
    assert tick.show_if(_dream_values(saga, magus))
    assert not tick.show_if({**_dream_values(saga, magus), "roll": tmre_dreams.WOUND})
    plain, bare = _lacuna_saga()
    assert "in_focus" not in [f.key for f in tmre_dreams.dream_fields(plain, bare)]
