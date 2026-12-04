"""Saga Content's Mystery Cults tab (forms/mystery_cults.py) at the core:
the degrees' Add, Edit and Delete, a Script's components added and
deleted, the cults' and degrees' titles, notes and details, and the
storyguide's sympathy after an Experiment on a Script, each built for a
sample saga, filled and applied, its change to the saga checked."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from chronicle_support import Faces

from ars_magica_manager import catalog, commands, form_spec
from ars_magica_manager import mystery_cults as mc
from ars_magica_manager.forms import mystery_cults as cf
from ars_magica_manager.markup import plain
from ars_magica_manager.models import (
    Ability,
    Attitude,
    Character,
    Characteristics,
    Covenant,
    CultDegree,
    CultScript,
    MysteryCult,
    Saga,
)
from ars_magica_manager.models.mystery_cults import CULT_ANYONE
from ars_magica_manager.rules.xp import ability_xp

LORE = "Spinner's Thread Lore"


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


def _cult() -> MysteryCult:
    """Spinner (a Script of a place and a quest) and Thread-reader (none)."""
    return MysteryCult(
        id="custom_cult_spinners_thread",
        name="The Spinner's Thread",
        lore=LORE,
        realm="Faerie",
        founder_id="h",
        founded=1218,
        description="Weavers of the silk pact under the hill.",
        agenda="Faerie silk for the Order",
        attitudes=[Attitude("cov", 2)],
        degrees=[
            CultDegree(
                "degree_1",
                "Spinner",
                "vf_elemental_magic",
                script=CultScript(
                    "The Silk Hall",
                    [mc.component("place"), mc.component("quest", note="A thread")],
                ),
            ),
            CultDegree("degree_2", "Thread-reader", "vf_second_sight"),
        ],
    )


def _script_of(saga: Saga, degree: int) -> CultScript:
    found = saga.custom_cults[0].degrees[degree].script
    assert found is not None
    return found


@pytest.fixture
def saga() -> Iterator[Saga]:
    """Hildegund (Presence +2, Int +3, the cult's Lore 5) and the cult; the
    catalogs offer it."""
    hildegund = Character(id="h", name="Hildegund", type="magus")
    hildegund.characteristics = Characteristics(presence=2, intelligence=3)
    hildegund.abilities = [Ability(LORE, xp=ability_xp(5))]
    found = Saga(
        id="s",
        name="S",
        characters=[hildegund],
        covenants=[Covenant(id="cov", saga_id="s", name="Keep")],
        custom_cults=[_cult()],
    )
    catalog.use_saga(found)
    yield found
    catalog.use_saga(None)


# -- the cults --


def test_the_cults_title_note_and_details(saga: Saga):
    cult = saga.custom_cults[0]
    assert cf.cults_title(saga) == "The Saga's Mystery Cults (1)"
    note = plain(cf.cult_note(saga, cult))
    assert note.startswith("Its Lore is a new Ability the saga adds")
    assert "Anyone may join" not in note
    cult.who = CULT_ANYONE
    assert "Anyone may join" in plain(cf.cult_note(saga, cult))
    info = plain(cf.cult_info(saga, cult))
    assert info.startswith(f"The Spinner's Thread  ·  Faerie  ·  {LORE}")
    assert f"Who may join: {cf.WHO[CULT_ANYONE]}" in info
    assert "Weavers of the silk pact under the hill." in info
    assert "As a society, it works for: Faerie silk for the Order" in info
    assert "Toward Keep:" in info and "(+2)" in info


# -- the degrees --


def test_the_degrees_title_follows_the_chosen_cult(saga: Saga):
    assert cf.degrees_title(saga, lambda: 0) == "Degrees (2)"
    saga.custom_cults.clear()
    assert cf.degrees_title(saga, lambda: None) == "Degrees (0)"


def test_add_a_degree_then_edit_it_and_delete_it(saga: Saga):
    cult = saga.custom_cults[0]
    ops = cf.degree_ops(saga, lambda: 0)
    assert ops.add is not None and ops.edit is not None and ops.remove is not None
    assert ops.rows() == ["Spinner", "Thread-reader"]
    form = ops.add()
    assert isinstance(form, commands.Form)
    virtue = next(f for f in form.fields() if f.key == "virtue_id")
    assert "vf_premonitions" in {v for _, v in virtue.options}
    _save(form, {"name": " Weaver ", "virtue_id": "vf_premonitions"})
    weaver = cult.degrees[-1]
    assert (weaver.name, weaver.virtue_id, weaver.script) == (
        "Weaver",
        "vf_premonitions",
        None,
    )

    edit = ops.edit(2)
    assert isinstance(edit, commands.Form) and edit.save_label == "Save"
    _save(edit, {"name": "Weaver of Fates"})
    assert cult.degrees[2] is weaver and weaver.name == "Weaver of Fates"

    _yes(ops.remove(2))
    assert [d.name for d in cult.degrees] == ["Spinner", "Thread-reader"]


def test_a_degree_refuses_a_virtue_another_degree_teaches(saga: Saga):
    add = cf.degree_ops(saga, lambda: 0).add
    assert add is not None
    _, problem = _answer(add(), {"name": "Twin", "virtue_id": "vf_second_sight"})
    assert problem == "Another degree of the cult already teaches that Virtue."


def test_editing_or_deleting_a_degree_needs_one_chosen(saga: Saga):
    saga.custom_cults.clear()
    ops = cf.degree_ops(saga, lambda: None)
    assert ops.edit is not None and ops.remove is not None
    assert isinstance(ops.edit(0), commands.Refuse)
    assert isinstance(ops.remove(0), commands.Refuse)
    assert ops.rows() == []


# -- the Script --


def test_add_a_component_to_the_script_then_delete_one(saga: Saga):
    script = _script_of(saga, 0)
    ops = cf.script_ops(saga, lambda: 0, lambda: 0)
    assert ops.add is not None and ops.remove is not None
    form = ops.add()  # the degree has a Script: Add adds a component
    assert isinstance(form, commands.Form)
    values, _ = _answer(form, {"kind": "goods"})
    assert "size" not in values and "flaw" not in values
    _save(form, {"kind": "great_sacrifice", "size": 4, "note": "A silver loom"})
    added = script.components[-1]
    assert (added.key, added.bonus, added.note) == (
        "great_sacrifice",
        4,
        "A silver loom",
    )
    assert ops.rows()[-1] == mc.component_name(added)

    _yes(ops.remove(0))
    assert [c.key for c in script.components] == ["quest", "great_sacrifice"]


def test_deleting_a_component_needs_one(saga: Saga):
    ops = cf.script_ops(saga, lambda: 0, lambda: 1)  # Thread-reader: no Script
    assert ops.remove is not None
    step = ops.remove(0)
    assert isinstance(step, commands.Refuse)
    assert step.why == "Choose a component first."


def test_the_scripts_component_entries(saga: Saga):
    entries = cf.component_entries(saga, lambda: 0, lambda: 0)
    assert [e.title for e in entries] == [
        mc.component_name(c) for c in _script_of(saga, 0).components
    ]
    place = entries[0]
    assert place.badge == "+3" and place.body == mc.KIND_NOTES["place"]
    assert "the whole Script is void" in plain(place.info)
    assert cf.component_entries(saga, lambda: 0, lambda: 1) == []


# -- Experiment on a Script: the storyguide's sympathy --


def test_the_sympathy_inspector_says_whether_the_rite_works(saga: Saga):
    form = cf.experiment_form(saga, lambda: 0, 1, rng=Faces(9, 9))
    assert isinstance(form, commands.Form)
    # Two dice: the chart's 9, a Discovery; then validity 9 + Int 3 + Lore 5
    # = 17 vs 15.
    step = _save(form, {"proposed": 6})
    assert isinstance(step, commands.Form)
    assert step.live is not None
    # Presence 2 + Lore 5 + 6 + sympathy = 13 + sympathy against 18.
    assert "the rite fails" in plain(step.live({"sympathy": 0}))
    assert "Initiation Total: 18 against 18: the rite works" in plain(
        step.live({"sympathy": 5})
    )
