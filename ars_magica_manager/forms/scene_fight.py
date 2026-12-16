"""Start a fight on the Scene playing: the Fight form, named, placed and
aura'd as the Scene, with each actor present this time offered as a
combatant for the storyguide to put on a side (or leave out). A
character fights with the first weapon they carry, a creature with its
first attack, a neighbour with figures typed afterwards (Edit
Combatant). Its Initiative, rolled at its first blow, joins it to the
Session and the Scene (fight_posts.join).

Fights are played at the host, so it is the host's verb alone.

Pattern: a FieldsDialog builder (the core Form) reusing the Fights
list's own fields (fights.fields) and combatant maker."""

from __future__ import annotations

from typing import Any

from .. import at_table, chronicle, fights, scene_play, scenes, table_rules
from ..commands import Form, Refuse, notes
from ..form_spec import DialogField
from ..markup import add_title, escape
from ..models import (
    CHARACTER_FIGHTER,
    CREATURE_FIGHTER,
    Combatant,
    Fight,
    FightSide,
    Saga,
    Session,
)
from ..rules import bjornaer

TITLE = "Start a Fight"
#: What an actor's side choice is called: actor_0, actor_1...
ACTOR = "actor_"
SIDES = [("Not fighting", ""), ("First side", "0"), ("Second side", "1")]


def why_not_here(saga: Saga, session: Session) -> str | None:
    """Why a fight can't start on the Scene playing here (a seat, not its
    storyguide, no Scene playing), or None."""
    if at_table.seat() is not None:
        return "Fights are played at the host's computer."
    problem = table_rules.why_not_lead(
        saga, session, chronicle.here(), "starts a fight"
    )
    if problem:
        return problem
    if scene_play.playing_scene(saga, session) is None:
        return "Set a Scene first."
    return None


def start_here(saga: Saga, session: Session) -> Form | Refuse:
    """Start a Fight on the Scene playing, its actors offered as combatants."""
    problem = why_not_here(saga, session)
    found = scene_play.playing_scene(saga, session)
    if problem or found is None:
        return Refuse(TITLE, escape(problem or "Set a Scene first."))
    use, scene = found
    actors = [ref for ref in use.present if scenes.record_of(saga, ref) is not None]
    drafted = Fight(
        scene.title,
        place=scenes.place_text(saga, scene),
        aura=scene.aura,
        season=saga.current_season,
        year=saga.current_year,
        sides=[FightSide(), FightSide()],
    )

    def fields() -> list[DialogField]:
        return [
            *fights.fields(saga, drafted),
            *(
                DialogField(
                    f"{ACTOR}{i}",
                    escape(scenes.name_of(saga, ref)),
                    "select",
                    _first_guess(ref),
                    options=SIDES,
                    hint="Which side they fight on: the storyguide sorts them."
                    if i == 0
                    else "",
                )
                for i, ref in enumerate(actors)
            ),
        ]

    def apply(values: dict[str, Any]) -> list[str]:
        made = Fight(values["name"], sides=[FightSide(), FightSide()])
        fights.write(made, values)
        made.aura_realm = scene.realm
        for i, ref in enumerate(actors):
            side = str(values.get(f"{ACTOR}{i}") or "")
            if side in ("0", "1"):
                made.sides[int(side)].combatants += _combatants(saga, ref)
        saga.fights.append(made)
        return notes(
            f"{escape(made.name)} is ready: its first blow rolls Initiative "
            "and posts to the Chronicle."
        )

    return Form(
        f"{add_title('Fight')}: {escape(scene.title)}",
        fields,
        apply,
        save_label="Start",
        help_id="fights",
    )


def _first_guess(ref: str) -> str:
    """The side an actor starts on in the form: a creature against the
    rest; the storyguide changes it."""
    return "1" if ref.startswith("creatures:") else "0"


def _combatants(saga: Saga, ref: str) -> list[Combatant]:
    kind, _, record_id = ref.partition(":")
    if kind == "characters":
        character = saga.character(record_id)
        carried = (
            bjornaer.as_played(character).inventory if character is not None else []
        )
        weapon = next((i.id for i in carried if i.kind == "weapon"), "")
        return fights.combatants_of(
            saga, {"kind": CHARACTER_FIGHTER, "character": f"{record_id}|{weapon}"}
        )
    if kind == "creatures":
        creature = saga.creature(record_id)
        attack = creature.attacks[0].id if creature and creature.attacks else ""
        return fights.combatants_of(
            saga, {"kind": CREATURE_FIGHTER, "creature": f"{record_id}|{attack}"}
        )
    return [Combatant(scenes.name_of(saga, ref))]
