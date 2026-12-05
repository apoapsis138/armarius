"""The Agents tab's own form (forms/agents.py) at the core: Add, Edit and
Delete an agent through the tab's ops, with the form's live line; the
tab's title and inspector heading; Spend Agency Experience's preview; and
Resolve the Task's refusal of a negative Ease Factor (LoM pp. 22-25)."""

from __future__ import annotations

import random
from typing import Any

from ars_magica_manager import commands, form_spec
from ars_magica_manager.forms import agents as agent_forms
from ars_magica_manager.markup import plain
from ars_magica_manager.models import Ability, Agent, Character, Saga
from ars_magica_manager.rules.xp import ability_xp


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


def _lord() -> Character:
    """Presence +2, Leadership 3; Sir Konrad his agent, Bond +2, and Udo
    being won."""
    lord = Character(id="lord", name="Lord Robert", type="companion")
    lord.characteristics.presence = 2
    lord.abilities = [Ability("Leadership", xp=ability_xp(3))]
    lord.agents = [
        Agent("Sir Konrad", resistance=0, impressed=True, bond_trait="Owes", bond=2),
        Agent("Udo", status="minor_virtue", impressed=True, resistance=2),
    ]
    lord.agency_xp = 7
    return lord


def test_add_an_agent_says_the_resistance_live_and_adds_them():
    lord = _lord()
    ops = agent_forms.ops(lord)
    assert ops.add is not None and agent_forms.title(lord) == "Agents (2)"
    form = ops.add()
    assert isinstance(form, commands.Form) and form.save_label == "Add"
    typed = {"name": "Magister Hartwig", "status": "minor_virtue", "mod_rival": True}
    values, _ = _answer(form, typed)
    assert "not_agents" not in values  # the info line saves nothing
    assert form.live is not None
    shown = plain(form.live(values))
    assert shown.startswith("Magister Hartwig  Minor Social Virtue")
    assert "Being recruited, not yet counted" in shown
    _save(form, typed)
    hartwig = lord.agents[-1]
    assert (hartwig.name, hartwig.status, hartwig.modifiers) == (
        "Magister Hartwig",
        "minor_virtue",
        ["rival"],
    )
    assert agent_forms.title(lord) == "Agents (3)"
    assert agent_forms.inspector_title(lord, 2) == (
        "Magister Hartwig",
        "Being recruited  ·  Minor Social Virtue",
    )


def test_edit_an_agent_to_recruited_then_delete_the_last():
    lord = _lord()
    ops = agent_forms.ops(lord)
    assert ops.edit is not None and ops.remove is not None
    form = ops.edit(1)
    assert isinstance(form, commands.Form) and form.save_label == "Save"
    # Typed as the desktop's box holds it: an optional number's 0 is text.
    values, _ = _answer(form, {"resistance": "0", "notes": ""})
    assert form.live is not None
    assert "An agent: counted against your limit." in plain(form.live(values))
    _save(form, {"resistance": "0", "impressed": False})
    udo = lord.agents[1]
    assert udo.resistance == 0 and udo.impressed  # recruited is impressed
    assert agent_forms.inspector_title(lord, 1) == (
        "Udo",
        "An agent  ·  Minor Social Virtue",
    )
    first = ops.remove(0)
    assert isinstance(first, commands.Confirm)
    first.apply()
    assert [agent.name for agent in lord.agents] == ["Udo"]
    last = ops.remove(0)
    assert isinstance(last, commands.Confirm)
    last.apply()
    assert lord.agents == [] and ops.rows() == []


def test_spending_previews_what_it_buys():
    lord = _lord()
    wear = agent_forms.spend(lord, 1)
    assert isinstance(wear, commands.Form) and wear.live is not None
    values, problem = _answer(wear, {})
    assert problem is None and values["how"] == "resistance"
    shown = plain(wear.live(values))
    assert "Resistance 2 to 0, for 3 Agency experience" in shown
    assert "They become an agent, with a Bond of 0." in shown
    bond = agent_forms.spend(lord, 0)
    assert isinstance(bond, commands.Form) and bond.live is not None
    values, _ = _answer(bond, {"xp": 4})
    assert "Bond +2 to +2 (4 of 15 xp to +3)." in plain(bond.live(values))
    values, _ = _answer(bond, {"how": "pounds", "pounds": 3})
    assert (
        plain(bond.live(values)).splitlines()[1] == "Bond +2 to +3 (0 of 20 xp to +4)."
    )


def test_resolving_refuses_a_negative_ease_factor():
    lord = _lord()
    saga = Saga(id="s", name="S", characters=[lord])
    form = agent_forms.resolve(saga, lord, 0, random.Random(3))
    assert isinstance(form, commands.Form)
    _, problem = _answer(form, {"ease": -1})
    assert problem == "The Ease Factor cannot be below 0."
    _, problem = _answer(form, {"total": 6})
    assert problem is None
