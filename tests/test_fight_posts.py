"""A fight posts to the Chronicle: a fight whose Initiative is rolled while
a Session is Under way belongs to it, and to the Scene playing, whose aura
and realm it takes; it posts "fight begun", a "blow" for each turn and
"fight ended", in words the players may read (Player-view names, no foe's
figures); a Blind blow is the storyguide's alone. Outside a Session
nothing posts. The rules are unchanged (DE pp. 394-395: Initiative once
per combat, each side a stress die, Attack Advantage less Soak)."""

from __future__ import annotations

import json
import random
from dataclasses import replace
from typing import Any

import pytest
from blow_support import blow_form, run
from chronicle_support import HOST, begun

from ars_magica_manager import catalog, chronicle, entered_dice, fights, scene_play
from ars_magica_manager.commands import Act, Form, Question
from ars_magica_manager.entered_dice import ENTER
from ars_magica_manager.models import (
    CHARACTER_FIGHTER,
    CREATURE_FIGHTER,
    Character,
    Combatant,
    Creature,
    Fight,
    FightGroup,
    FightSide,
    KnownSpell,
    Neighbour,
    Saga,
    Scene,
    SceneUse,
    Session,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import fight as rules


def _fight(saga: Saga) -> Fight:
    """Aelfric (Ana's) against an unknown creature, the Wyrm of Hexham."""
    wyrm = Creature("wyrm", "Wyrm of Hexham", realm="Magic", might=20)
    wyrm.known = False
    saga.creatures = [wyrm]
    saga.characters[0].background.player_ids = ["ana"]
    ours = Combatant(
        "Aelfric",
        kind=CHARACTER_FIGHTER,
        ref_id="aelfric",
        init=10,
        attack=9,
        defence=30,
        soak=30,
    )
    theirs = Combatant(
        "Wyrm of Hexham",
        kind=CREATURE_FIGHTER,
        ref_id="wyrm",
        attack=3,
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
    return fight


def _blow(saga: Saga, fight: Fight, **values: Any) -> list[str]:
    return blow_form(saga, fight, random.Random(7)).apply(values)


def _everything(saga: Saga, session: Session) -> list[chronicle.Entry]:
    book = chronicle.read(saga, session)
    book.refresh()
    return [e for e in book.entries if e.kind != chronicle.BEGIN]


def _posted(saga: Saga, session: Session) -> list[chronicle.Entry]:
    """What the fight posted, but for its turns (each a card for whoever
    acts, tested on its own)."""
    return [e for e in _everything(saga, session) if e.kind != chronicle.TURN]


def test_a_fight_in_a_session_posts_its_start_and_each_blow() -> None:
    saga, session, _book = begun()
    fight = _fight(saga)

    _blow(saga, fight)
    _blow(saga, fight)

    posted = _posted(saga, session)
    assert [e.kind for e in posted] == [
        chronicle.FIGHT_BEGUN,
        chronicle.BLOW,
        chronicle.BLOW,
    ]
    assert fight.session_id == session.id
    assert posted[0].body["fight"] == "At the ford"
    assert all(e.audience == chronicle.table() for e in posted)
    assert posted[1].body["dice"]


def test_outside_a_session_nothing_posts() -> None:
    saga, session, _book = begun()
    fight = _fight(saga)
    chronicle.end(saga, session, by=HOST)

    _blow(saga, fight)

    assert fight.session_id == ""
    assert [e.kind for e in _posted(saga, session)] == [chronicle.END]


def test_a_fight_begun_outside_the_session_doesnt_post_in_it() -> None:
    saga, session, _book = begun()
    fight = _fight(saga)
    session.under_way = False
    _blow(saga, fight)
    session.under_way = True

    _blow(saga, fight)

    assert _posted(saga, session) == []


def test_the_fight_posts_its_end_once_with_its_outcome() -> None:
    saga, session, _book = begun()
    fight = _fight(saga)
    fight.sides[1].combatants[0].soak = -50  # Aelfric's every hit lands
    fight.sides[1].combatants[0].defence = -50
    session.castings = []  # Aelfric is the storyguide's, so Next Round runs on

    for _ in range(30):
        if fight.over:
            break
        step = fights.next_round(saga, fight, random.Random(3))
        assert isinstance(step, Act)
        step.apply()

    ended = [e for e in _posted(saga, session) if e.kind == chronicle.FIGHT_ENDED]
    assert [e.body["text"] for e in ended] == [fight.over]
    assert chronicle.KINDS[chronicle.FIGHT_ENDED].account(ended[0], _book) == (
        f"At the ford: {fight.over}"
    )


def test_a_player_reads_a_creature_and_no_foes_figures() -> None:
    saga, session, _book = begun()
    fight = _fight(saga)

    _blow(saga, fight)
    _blow(saga, fight)

    posted = _posted(saga, session)
    said = json.dumps([e.body for e in posted])
    assert "Wyrm" not in said
    assert sorted(posted[0].body["order"]) == ["Aelfric", "a creature"]
    blows = [e.body for e in posted if e.kind == chronicle.BLOW]
    by_aelfric = next(b for b in blows if b["actor"] == "Aelfric")
    by_wyrm = next(b for b in blows if b["actor"] == "a creature")
    assert "attack" in by_aelfric and "defence" not in by_aelfric
    assert "attack" not in by_wyrm and "defence" in by_wyrm
    assert by_aelfric["target"] == "a creature"
    assert by_wyrm["text"].startswith("A creature ")


def test_a_blow_reads_as_sentences() -> None:
    line = chronicle.blow_line(
        {
            "text": "Aelfric hits a creature, but the blow is soaked.",
            "attack": 12,
            "dice": [{"stress": True, "faces": [6], "botch_faces": []}],
            "blind": True,
        }
    )

    assert line == (
        "Aelfric hits a creature, but the blow is soaked. Attack 12. "
        "Dice: Stress die 6. (Blind)"
    )


def test_a_creature_the_players_know_is_named() -> None:
    saga, session, _book = begun()
    fight = _fight(saga)
    saga.creatures[0].known = True

    _blow(saga, fight)

    assert "Wyrm of Hexham" in json.dumps(_posted(saga, session)[0].body)


def test_a_blind_blow_is_the_storyguides_alone() -> None:
    saga, session, _book = begun()
    fight = _fight(saga)

    _blow(saga, fight, blow_visibility=chronicle.BLIND)

    begun_, blow = _posted(saga, session)
    assert begun_.audience == chronicle.table()
    assert blow.audience == chronicle.storyguide_only()
    found = chronicle.feed(saga, "ana", session.id, 0)
    assert found is not None
    assert chronicle.BLOW not in [e.kind for e in found.entries]


def test_next_blow_asks_who_sees_it_only_while_it_would_post() -> None:
    saga, session, _book = begun()
    fight = _fight(saga)

    def keys() -> list[str]:
        return [f.key for f in blow_form(saga, fight).fields()]

    assert "blow_visibility" in keys()
    session.under_way = False
    assert "blow_visibility" not in keys()


def test_the_scene_playing_gives_the_fight_its_aura_and_realm() -> None:
    saga, session, book = begun()
    fight = _fight(saga)
    saga.scenes = [Scene("ford", title="The ford", aura=5, realm="Faerie")]
    session.scenes = [SceneUse("u-ford", scene_id="ford")]
    scene_play.set_scene(book, saga, session, chronicle.SceneCall("u-ford"), by=HOST)

    _blow(saga, fight)

    assert (fight.scene_use_id, fight.aura, fight.aura_realm) == (
        "u-ford",
        5,
        "Faerie",
    )


def _in_the_ford(saga: Saga, session: Session, book: chronicle.Chronicle) -> None:
    saga.scenes = [Scene("ford", title="The ford", aura=5, realm="Faerie")]
    session.scenes = [SceneUse("u-ford", scene_id="ford")]
    scene_play.set_scene(book, saga, session, chronicle.SceneCall("u-ford"), by=HOST)


def test_a_blind_first_blow_still_names_no_creature_to_the_table() -> None:
    saga, session, _book = begun()
    fight = _fight(saga)

    _blow(saga, fight, blow_visibility=chronicle.BLIND)

    begun_ = _posted(saga, session)[0]
    assert begun_.audience == chronicle.table()
    assert "Wyrm" not in json.dumps(begun_.body)


def test_a_neighbour_the_players_dont_know_is_someone() -> None:
    saga, session, _book = begun()
    fight = _fight(saga)
    reeve = Neighbour(id="reeve", name="The Reeve", kind="lord")
    reeve.known = False
    saga.neighbours = [reeve]
    fight.sides[1].combatants[0] = Combatant(
        "The Reeve", attack=3, defence=11, soak=40, id="reeve-1"
    )

    _blow(saga, fight)
    _blow(saga, fight)

    said = json.dumps([e.body for e in _posted(saga, session)])
    assert "Reeve" not in said and "someone" in said


def test_a_groups_own_name_is_hidden_with_its_members() -> None:
    saga, session, _book = begun()
    fight = _fight(saga)
    fight.sides[1].groups = [FightGroup("The Tuskwood pack", ["wyrm-1"])]

    _blow(saga, fight)
    _blow(saga, fight)

    said = json.dumps([e.body for e in _posted(saga, session)])
    assert "Tuskwood" not in said and "a creature" in said


def test_an_aura_of_the_fights_own_stays_under_the_scenes_realm() -> None:
    saga, session, book = begun()
    fight = _fight(saga)
    fight.aura = 2
    _in_the_ford(saga, session, book)

    _blow(saga, fight)

    assert (fight.aura, fight.aura_realm) == (2, "Faerie")


def test_a_realm_chosen_for_the_fight_keeps_its_own_aura_in_a_scene() -> None:
    # The realm chosen travels with the fight's own rating, never the Scene's.
    saga, session, book = begun()
    fight = _fight(saga)
    fight.own_aura_realm = "Divine"
    _in_the_ford(saga, session, book)

    _blow(saga, fight)

    assert fight.aura == 0


def test_a_fight_restarted_outside_the_scene_drops_its_realm() -> None:
    saga, session, book = begun()
    fight = _fight(saga)
    _in_the_ford(saga, session, book)
    _blow(saga, fight)
    rules.restart(saga, fight)
    chronicle.end(saga, session, by=HOST)

    _blow(saga, fight)

    assert (fight.scene_use_id, fight.aura_realm) == ("", "")


def test_entered_dice_try_the_blow_in_the_scenes_aura(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, session, book = begun()
    fight = _fight(saga)
    saga.who_rolls = entered_dice.ALLOWED
    _in_the_ford(saga, session, book)
    auras: list[int] = []
    play = rules.play

    def watched(s: Saga, f: Fight, *rest: Any) -> rules.Played:
        auras.append(f.aura)
        return play(s, f, *rest)

    monkeypatch.setattr(rules, "play", watched)

    # Aelfric's Initiative die 9, then 5s: no tie to re-roll.
    faces = [9]

    def table(question: Question) -> Any:
        assert isinstance(question, Form)
        if [f.key for f in question.fields()] == ["face"]:
            return {"face": str(faces.pop(0) if faces else 5)}
        return {"dice": ENTER}

    run(fights.next_blow(saga, fight), table)

    assert auras and set(auras) == {5}


def _round(saga: Saga, fight: Fight) -> list[str]:
    step = fights.next_round(saga, fight, random.Random(3))
    assert isinstance(step, Act)
    return step.apply()


def _blows(saga: Saga, session: Session) -> list[chronicle.Entry]:
    return [e for e in _posted(saga, session) if e.kind == chronicle.BLOW]


def test_next_round_plays_the_storyguides_units_and_stops_at_a_players() -> None:
    """Aelfric is Ana's tonight: Next Round plays the Wyrm's turn, then
    stops at his, and stays stopped until his turn is played."""
    saga, session, _book = begun()
    session.coming = ["ana"]
    fight = _fight(saga)
    fight.sides[1].combatants[0].init = 40  # the Wyrm acts first

    said = _round(saga, fight)

    assert len(_blows(saga, session)) == 1
    aelfric = fight.sides[0].combatants[0].id
    assert fight.order[fight.turn] == aelfric
    assert said[-1] == "Next Round stops at Aelfric: Ana acts for them."
    assert _round(saga, fight)[-1] == said[-1]
    assert len(_blows(saga, session)) == 1


def test_next_round_on_a_new_fight_rolls_initiative_before_stopping() -> None:
    saga, session, _book = begun()
    session.coming = ["ana"]
    fight = _fight(saga)
    fight.sides[1].combatants[0].init = -40  # Aelfric acts first

    said = _round(saga, fight)

    assert fight.round == 1
    posted = _posted(saga, session)
    assert [e.kind for e in posted] == [chronicle.FIGHT_BEGUN]
    # The Initiative dice go to the table with the fight's start.
    assert posted[0].body["dice"]
    assert "Dice:" in chronicle.fight_begun_line(posted[0].body)
    assert said[-1] == "Next Round stops at Aelfric: Ana acts for them."


def test_the_next_turn_posts_for_the_player_who_acts_for_it() -> None:
    saga, session, _book = begun()
    session.coming = ["ana"]
    fight = _fight(saga)
    fight.sides[1].combatants[0].init = 40  # the Wyrm acts first

    _round(saga, fight)

    turn = _everything(saga, session)[-1]
    assert turn.kind == chronicle.TURN
    assert turn.body["unit_id"] == fight.sides[0].combatants[0].id
    assert turn.body["unit"] == "Aelfric"
    assert turn.body["foes"] == [["a creature", "wyrm-1"]]
    assert rules.ATTACK in turn.body["actions"]
    assert turn.audience == chronicle.chosen("ana")
    assert chronicle.for_whom(turn, session, saga) == {"ana"}
    # The card's first choice is Next Blow's: here, whoever struck last.
    assert turn.body["target"] == "wyrm-1"
    assert turn.body.get("personal") == []


def test_a_turn_names_the_personal_spells_its_caster_aims_at_themself() -> None:
    saga, session, _book = begun()
    session.coming = ["ana"]
    fight = _fight(saga)
    fight.sides[1].combatants[0].init = 40
    aelfric = saga.character(fight.sides[0].combatants[0].ref_id)
    assert aelfric is not None
    fortitude = catalog.find_spell_by_name(saga, "Gift of the Bear's Fortitude")
    assert fortitude is not None
    aelfric.spells_known = [KnownSpell(fortitude.id)]

    _round(saga, fight)

    turn = _everything(saga, session)[-1]
    assert turn.body["personal"] == [fortitude.id]
    assert chronicle.TurnBody.__annotations__["personal"]


def test_a_turn_says_its_caster_has_a_magical_focus_only_when_so() -> None:
    saga, session, _book = begun()
    session.coming = ["ana"]
    fight = _fight(saga)
    fight.sides[1].combatants[0].init = 40
    _round(saga, fight)
    assert "focus" not in _everything(saga, session)[-1].body

    saga, session, _book = begun()
    session.coming = ["ana"]
    fight = _fight(saga)
    fight.sides[1].combatants[0].init = 40
    aelfric = saga.character(fight.sides[0].combatants[0].ref_id)
    assert aelfric is not None
    aelfric.virtues_flaws.append(VirtueFlawInstance(vf_id="vf_minor_magical_focus"))
    _round(saga, fight)
    assert _everything(saga, session)[-1].body["focus"] is True


def test_a_turn_offers_to_bruise_only_with_the_bruises_option() -> None:
    saga, session, _book = begun()
    saga.rule_options = {"bruises": False}
    session.coming = ["ana"]
    fight = _fight(saga)
    fight.sides[1].combatants[0].init = 40
    _round(saga, fight)
    assert "bruise" not in _everything(saga, session)[-1].body

    saga, session, _book = begun()
    saga.rule_options = {}
    session.coming = ["ana"]
    fight = _fight(saga)
    fight.sides[1].combatants[0].init = 40
    _round(saga, fight)
    assert _everything(saga, session)[-1].body["bruise"] is True
    assert chronicle.TurnBody.__annotations__["bruise"]


def test_two_foes_the_player_doesnt_know_read_apart_on_the_card() -> None:
    saga, session, _book = begun()
    session.coming = ["ana"]
    fight = _fight(saga)
    wyrms = fight.sides[1].combatants
    wyrms[0].init = -40  # Aelfric acts first
    wyrms.append(replace(wyrms[0], id="wyrm-2", init=-50))

    _round(saga, fight)

    turn = _everything(saga, session)[-1]
    assert turn.body["foes"] == [
        ["a creature", "wyrm-1"],
        ["a creature (2)", "wyrm-2"],
    ]


def test_a_storyguides_turn_is_theirs_alone() -> None:
    saga, session, _book = begun()
    fight = _fight(saga)
    fight.sides[1].combatants[0].init = -40  # Aelfric acts first

    _blow(saga, fight)

    turn = _everything(saga, session)[-1]
    assert turn.kind == chronicle.TURN
    assert turn.body["unit_id"] == "wyrm-1"
    assert turn.audience == chronicle.storyguide_only()
    assert chronicle.for_whom(turn, session, saga) == {HOST}


def test_a_fight_that_ends_posts_no_turn() -> None:
    saga, session, _book = begun()
    fight = _fight(saga)
    fight.sides[1].combatants[0].soak = -50  # Aelfric's every hit lands
    fight.sides[1].combatants[0].defence = -50
    session.castings = []

    while not fight.over:
        _round(saga, fight)

    assert _everything(saga, session)[-1].kind == chronicle.FIGHT_ENDED


def _field(saga: Saga, fight: Fight | None, key: str) -> Any:
    return next((f for f in fights.fields(saga, fight) if f.key == key), None)


def test_the_fight_form_hands_shared_grogs_to_a_coming_player() -> None:
    saga, session, _book = begun()
    session.coming = ["ben"]
    fight = _fight(saga)

    handed = _field(saga, fight, "grogs_to")

    assert handed is not None
    assert handed.options == [("(their Steward)", ""), ("Ben", "ben")]
    values = {f.key: f.value for f in fights.fields(saga, fight)}
    fights.write(fight, {**values, "grogs_to": "ben"})
    assert fight.grogs_to == "ben"


def test_without_a_session_the_form_keeps_the_hand_over_unasked() -> None:
    saga, session, _book = begun()
    fight = _fight(saga)
    fight.grogs_to = "ben"
    chronicle.end(saga, session, by=HOST)

    assert _field(saga, fight, "grogs_to") is None
    values = {f.key: f.value for f in fights.fields(saga, fight)}
    fights.write(fight, values)
    assert fight.grogs_to == "ben"


def test_next_round_outside_a_session_plays_every_turn() -> None:
    saga = Saga(id="solo", name="Solo")
    saga.characters = [Character(id="aelfric", name="Aelfric", type="magus")]
    fight = _fight(saga)

    said = _round(saga, fight)

    assert fight.round == 2 or fight.over
    struck = [e for e in fight.log if e.text.startswith("Aelfric")]
    assert struck, "Aelfric's turn was played"
    assert not any("Next Round stops" in line for line in said)


def test_the_form_keeps_a_hand_over_to_a_player_not_coming() -> None:
    saga, session, _book = begun()
    session.coming = ["ana"]
    fight = _fight(saga)
    fight.grogs_to = "ben"

    handed = _field(saga, fight, "grogs_to")

    assert handed.value in [v for _label, v in handed.options]
    assert ("Ben (not here)", "ben") in handed.options
