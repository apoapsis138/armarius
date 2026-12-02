"""Start a fight on the Scene playing: the Fight form, named and placed
as the Scene, with the actors present this time offered as combatants for
the storyguide to sort into sides."""

from __future__ import annotations

from chronicle_support import HOST, begun

from ars_magica_manager import chronicle, scene_play
from ars_magica_manager.commands import Form, Refuse
from ars_magica_manager.forms import scene_fight
from ars_magica_manager.models import (
    CHARACTER_FIGHTER,
    CREATURE_FIGHTER,
    TYPED_FIGHTER,
    Creature,
    CreatureAttack,
    Neighbour,
    Saga,
    Scene,
    SceneUse,
    Session,
)


def _playing() -> tuple[Saga, Session]:
    saga, session, book = begun()
    saga.creatures = [
        Creature(
            "wolf",
            "Grey Wolf",
            attacks=[CreatureAttack("Bite", attack=9, id="bite")],
        )
    ]
    saga.neighbours = [Neighbour(id="reeve", name="The Reeve", kind="lord")]
    saga.scenes = [Scene("ford", title="The ford", place_name="A ford", aura=3)]
    saga.scenes[0].realm = "Faerie"
    session.scenes = [
        SceneUse(
            "u-ford",
            scene_id="ford",
            present=["characters:aelfric", "creatures:wolf", "neighbours:reeve"],
        )
    ]
    scene_play.set_scene(book, saga, session, chronicle.SceneCall("u-ford"), by=HOST)
    return saga, session


def test_no_fight_starts_while_no_scene_plays() -> None:
    saga, session, _book = begun()

    assert isinstance(scene_fight.start_here(saga, session), Refuse)


def test_the_form_offers_each_actor_present_for_a_side() -> None:
    saga, session = _playing()
    saga.current_season, saga.current_year = "Autumn", 1228

    form = scene_fight.start_here(saga, session)

    assert isinstance(form, Form)
    shown = {f.key: f for f in form.fields()}
    assert shown["name"].value == "The ford"
    assert shown["place"].value == "A ford"
    assert shown["aura"].value == 3
    assert (shown["season"].value, shown["year"].value) == (
        saga.current_season,
        saga.current_year,
    )
    assert [shown[k].label for k in shown if k.startswith("actor_")] == [
        "Aelfric",
        "Grey Wolf",
        "The Reeve",
    ]


def test_the_actors_sorted_into_sides_make_the_fight() -> None:
    saga, session = _playing()
    form = scene_fight.start_here(saga, session)
    assert isinstance(form, Form)
    values = {f.key: f.value for f in form.fields()}
    values.update(first="The troupe", second="Wolves")
    values.update(actor_0="0", actor_1="1", actor_2="")

    form.apply(values)

    fight = saga.fights[-1]
    assert (fight.name, fight.aura, fight.aura_realm) == ("The ford", 3, "Faerie")
    first, second = fight.sides
    assert [(c.name, c.kind) for c in first.combatants] == [
        ("Aelfric", CHARACTER_FIGHTER)
    ]
    assert [(c.name, c.kind, c.attack) for c in second.combatants] == [
        ("Grey Wolf", CREATURE_FIGHTER, 9)
    ]


def test_a_neighbour_fights_with_figures_typed_later() -> None:
    saga, session = _playing()
    form = scene_fight.start_here(saga, session)
    assert isinstance(form, Form)
    values = {f.key: f.value for f in form.fields()}
    values.update(actor_0="", actor_1="", actor_2="1")

    form.apply(values)

    [reeve] = saga.fights[-1].sides[1].combatants
    assert (reeve.name, reeve.kind) == ("The Reeve", TYPED_FIGHTER)
