"""A tradition chapter's Commands (forms/tradition.py) at the core: its
effects and items, and the beings bound to it, each added, edited and
deleted for a sample galdraman, filled and applied, the change to the
character checked; and the refusals."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import commands, form_spec, traditions
from ars_magica_manager.forms import tradition as tf
from ars_magica_manager.models import (
    BoundBeing,
    Character,
    Saga,
    TraditionDef,
    TraditionEffect,
)
from ars_magica_manager.rules import galdor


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


def _yes(step: Any) -> Any:
    assert isinstance(step, commands.Confirm)
    return step.apply()


def _galdor() -> TraditionDef:
    found = traditions.find(galdor.TRADITION_ID)
    assert found is not None
    return found


def _singer() -> Character:
    """Einar, with another tradition's effect and being kept apart from
    galdor's rows."""
    singer = Character("c1", "Einar", "companion")
    singer.traditions = [galdor.TRADITION_ID]
    singer.tradition_effects = [TraditionEffect("Elsewhere", tradition="other")]
    singer.bound_beings = [BoundBeing("Stranger", "other")]
    return singer


# -- effects and items --


def test_add_an_effect_then_edit_it_and_delete_it():
    singer, trad = _singer(), _galdor()
    ops = tf.effect_ops(singer, trad)
    assert ops.add is not None and ops.edit is not None and ops.remove is not None
    assert ops.rows() == []
    form = ops.add()
    assert isinstance(form, commands.Form) and form.save_label == "Add"
    song = trad.abilities[0]
    _save(form, {"name": "Wind Song", "use_1": song, "level": 15})
    added = singer.tradition_effects[-1]
    assert (added.name, added.tradition, added.uses, added.level) == (
        "Wind Song",
        galdor.TRADITION_ID,
        [song],
        15,
    )
    assert ops.rows() == ["Wind Song"]

    edit = ops.edit(0)
    assert isinstance(edit, commands.Form) and edit.save_label == "Save"
    assert {f.key: f.value for f in edit.fields()}["level"] == 15
    _save(edit, {"level": 20})
    assert singer.tradition_effects[1].level == 20
    assert singer.tradition_effects[0].name == "Elsewhere"

    _yes(ops.remove(0))
    assert [e.name for e in singer.tradition_effects] == ["Elsewhere"]


def test_an_effect_refuses_a_negative_level_or_an_art_named_twice():
    trad = _galdor()
    add = tf.effect_ops(_singer(), trad).add
    assert add is not None
    song = trad.abilities[0]
    _, problem = _answer(add(), {"name": "W", "level": -5})
    assert problem == "The level can't be negative."
    _, problem = _answer(add(), {"name": "W", "use_1": song, "use_2": song})
    assert problem == "The same Art is named twice."


# -- bound beings --


def test_add_a_bound_being_then_edit_it_and_delete_it():
    singer, trad = _singer(), _galdor()
    ops = tf.bond_ops(Saga(id="s", name="S"), singer, trad)
    assert ops.add is not None and ops.edit is not None and ops.remove is not None
    form = ops.add()
    assert isinstance(form, commands.Form) and form.save_label == "Add"
    values, _ = _answer(form, {"name": "Lord", "kind": galdor.DEAL})
    assert {"service", "vis_yearly", "favour"} <= set(values)
    _save(
        form,
        {
            "name": "The Ol lord",
            "kind": galdor.DEAL,
            "bonus": 3,
            "applies_to": "casting",
            "service": "A song each Yule",
            "vis_yearly": 2,
        },
    )
    lord = singer.bound_beings[-1]
    assert (lord.name, lord.kind, lord.bonus, lord.applies_to) == (
        "The Ol lord",
        galdor.DEAL,
        3,
        "casting",
    )
    assert (lord.service, lord.vis_yearly) == ("A song each Yule", 2)
    assert ops.rows() == ["The Ol lord"]

    edit = ops.edit(0)
    assert isinstance(edit, commands.Form) and edit.save_label == "Save"
    _save(edit, {"kind": None, "bonus": 0, "applies_to": "none"})
    edited = singer.bound_beings[1]
    assert (edited.kind, edited.applies_to, edited.service, edited.vis_yearly) == (
        "",
        "",
        "",
        0,
    )

    _yes(ops.remove(0))
    assert [b.name for b in singer.bound_beings] == ["Stranger"]


def test_a_bound_being_refuses_a_bonus_to_nothing_or_negative_vis():
    add = tf.bond_ops(Saga(id="s", name="S"), _singer(), _galdor()).add
    assert add is not None
    _, problem = _answer(add(), {"name": "B", "bonus": 2, "applies_to": "none"})
    assert problem == "Say what the bonus adds to."
    _, problem = _answer(add(), {"name": "B", "kind": galdor.DEAL, "vis_yearly": -1})
    assert problem == "Pawns of vis can't be fewer than 0."
