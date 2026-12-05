"""Two of a character's own forms at the core: Biographical Detail's
Played by ticks and Steward, each shown only when it means something and
saved; and a magus's Research Goals, the Breakthrough's kind filling its
target, a grant cleared on Edit, and the last goal deleted."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import commands, form_spec
from ars_magica_manager.forms import character as character_forms
from ars_magica_manager.models import Breakthrough, Character, Player, Saga
from ars_magica_manager.rules import experiment


def _answer(form: Any, typed: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    """The values `form` saves with `typed` over its fields' own, shown
    fields only, and its validation's refusal (or None)."""
    assert isinstance(form, commands.Form)
    fields = form.fields()
    raw = {f.key: f.value for f in fields} | typed
    shown = [f for f in fields if f.kind != "info" and form_spec.shown(f, raw)]
    values = form_spec.result(shown, lambda f: raw[f.key])
    problem = form.validate(values) if form.validate else None
    return values, problem


def _save(form: Any, typed: dict[str, Any]) -> Any:
    values, problem = _answer(form, typed)
    assert problem is None, problem
    return form.apply(values)


def _field(form: commands.Form, key: str) -> form_spec.DialogField:
    return next(f for f in form.fields() if f.key == key)


# -- Played by --


def _troupe() -> tuple[Saga, Character]:
    grog = Character(id="g", name="Hans", type="grog")
    saga = Saga(id="s", name="S", characters=[grog])
    saga.players = [Player("ana", "Ana", "player"), Player("ben", "Ben", "player")]
    return saga, grog


def _biography(saga: Saga, grog: Character) -> commands.Form:
    return character_forms.description_edits(saga, grog)["Biographical Detail"]


def test_a_steward_is_asked_only_while_no_player_is_named():
    saga, grog = _troupe()
    plays = character_forms.PLAYS
    values, _ = _answer(_biography(saga, grog), {})
    assert {f"{plays}ana", f"{plays}ben", "steward_id"} <= values.keys()
    _save(_biography(saga, grog), {"steward_id": "ben"})
    assert grog.background.steward_id == "ben" and grog.background.player_ids == []
    values, _ = _answer(_biography(saga, grog), {f"{plays}ana": True})
    assert "steward_id" not in values  # a named Player: no Steward
    _save(_biography(saga, grog), {f"{plays}ana": True})
    assert grog.background.player_ids == ["ana"]
    assert grog.background.steward_id == ""


def test_the_whole_troupe_hides_the_ticks_but_asks_a_steward():
    saga, grog = _troupe()
    plays = character_forms.PLAYS
    values, _ = _answer(_biography(saga, grog), {"everyone_plays": True})
    assert f"{plays}ana" not in values and "steward_id" in values
    _save(_biography(saga, grog), {"everyone_plays": True, "steward_id": "ana"})
    assert grog.background.everyone_plays
    assert grog.background.steward_id == "ana"


# -- Research Goals --


def test_a_research_goals_kind_fills_its_target():
    magus = Character(id="m", name="Ludovicus", type="magus")
    ops = character_forms.research_goal_ops(magus)
    assert ops.add is not None
    form = ops.add()
    assert isinstance(form, commands.Form)
    kind = _field(form, "kind")
    assert kind.fills is not None
    assert kind.fills({"kind": "Major"}) == {"target": experiment.KINDS["Major"]}
    # No kind chosen: a Minor Breakthrough's target.
    assert kind.fills({"kind": ""}) == {"target": experiment.KINDS["Minor"]}
    _, problem = _answer(form, {"name": "Aegis", "target": 0})
    assert problem == "The target is at least 1 point."
    _, problem = _answer(form, {"name": "Aegis", "points": -1})
    assert problem == "The points gained can't be negative."
    _save(form, {"name": "Aegis", "kind": "Major", "target": 45})
    assert (magus.breakthroughs[0].kind, magus.breakthroughs[0].target) == ("Major", 45)


def test_editing_a_goal_clears_its_grant_and_the_last_is_deleted():
    magus = Character(id="m", name="Ludovicus", type="magus")
    magus.breakthroughs = [
        Breakthrough(name="Aegis", grant_kind="Ability", grant="Aegis Lore")
    ]
    ops = character_forms.research_goal_ops(magus)
    assert ops.edit is not None and ops.remove is not None
    form = ops.edit(0)
    values, _ = _answer(form, {})
    assert values["grant_ability"] == "Aegis Lore"
    assert "known" not in values  # an Integration only for a new goal
    values, _ = _answer(form, {"grant_kind": None})
    assert "grant_ability" not in values
    _save(form, {"grant_kind": None})
    (goal,) = magus.breakthroughs
    assert (goal.grant_kind, goal.grant) == ("", "")
    step = ops.remove(0)
    assert isinstance(step, commands.Confirm)
    step.apply()
    assert magus.breakthroughs == []
