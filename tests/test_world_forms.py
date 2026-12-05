"""The world's shared forms (forms/world.py) at the core: an attitude's
reasons, favours, a sketch covenant's own fields, What Matters, its magi
and the links table, each through its Command."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import commands, form_spec
from ars_magica_manager.forms import world as world_forms
from ars_magica_manager.models import SKETCH, Character, Covenant, Link, Saga
from ars_magica_manager.sections import WHAT_MATTERS_SECTION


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


def _saga() -> tuple[Saga, Covenant, Covenant]:
    ours = Covenant(id="ours", saga_id="s", name="Fengheld", played=True)
    theirs = Covenant(id="theirs", saga_id="s", name="Arnhaven", detail=SKETCH)
    saga = Saga(
        id="s",
        name="S",
        current_year=1220,
        current_season="Summer",
        covenants=[ours, theirs],
    )
    return saga, ours, theirs


def test_a_reason_moves_an_attitude_and_is_never_nothing():
    saga, ours, theirs = _saga()
    ops = world_forms.attitude_ops(saga, theirs)
    assert ops.add is not None and ops.edit is not None
    add = ops.add()
    assert isinstance(add, commands.Form)
    starts = {f.key: f.value for f in add.fields()}
    assert (starts["covenant"], starts["year"], starts["season"]) == (
        "ours",
        1220,
        "Summer",
    )
    _, problem = _answer(add, {"what": "Nothing much", "change": "0"})
    assert problem == "The change can't be 0: say how far it moved, +1 or −1."
    _save(add, {"what": "Helped at the ford", "change": "2"})
    assert ops.rows() == ["where it started toward Fengheld", "Helped at the ford"]
    edit = ops.edit(1)
    assert isinstance(edit, commands.Form) and edit.title == "Edit a Reason"
    assert "covenant" not in {f.key for f in edit.fields()}
    _save(edit, {"change": "-1", "season": None})
    [reason] = theirs.attitudes[0].reasons
    assert (reason.what, reason.change, reason.season) == ("Helped at the ford", -1, "")
    assert theirs.attitudes[0].covenant_id == ours.id


def test_a_favour_is_owed_repaid_and_deleted():
    saga, _, theirs = _saga()
    ops = world_forms.favour_ops(saga, theirs)
    assert ops.add is not None and ops.edit is not None and ops.remove is not None
    _save(
        ops.add(), {"what": "Hid a grog", "owed_by": "Arnhaven", "owed_to": "Fengheld"}
    )
    [favour] = theirs.favours
    assert (favour.year, favour.season, favour.repaid_year) == (1220, "Summer", None)
    _save(ops.edit(0), {"repaid_year": "1221", "repaid_season": "Winter"})
    assert (favour.repaid_year, favour.repaid_season) == (1221, "Winter")
    confirm = ops.remove(0)
    assert isinstance(confirm, commands.Confirm)
    assert confirm.question == "Delete the favour Hid a grog?"
    confirm.apply()
    assert theirs.favours == []


def test_a_sketch_covenant_cant_have_fewer_than_no_unnamed_magi():
    saga, _, theirs = _saga()
    form = world_forms.sketch_covenant_form(saga, theirs)
    _, problem = _answer(form, {"unnamed_magi": "-1"})
    assert problem == "Unnamed magi can't be fewer than none."
    _save(form, {"unnamed_magi": "4", "summary": "Rivals at the ford"})
    assert (theirs.unnamed_magi, theirs.summary) == (4, "Rivals at the ford")


def test_what_matters_is_written_through_its_sections_edit():
    saga, _, theirs = _saga()
    ops = world_forms.covenant_ops(saga, theirs)[WHAT_MATTERS_SECTION]
    assert ops.edit is not None
    _save(ops.edit(0), {"what_matters": "Vis: Vim 6 a year"})
    assert theirs.what_matters == "Vis: Vim 6 a year"
    assert world_forms.what_matters_text(theirs) == "• [b]Vis:[/] Vim 6 a year"


def test_a_named_magus_is_deleted_with_what_goes_with_them():
    saga, _, theirs = _saga()
    saga.characters = [
        Character(id="m", name="Tancred", type="magus", covenant_id="theirs")
    ]
    ops = world_forms.magus_ops(saga, theirs)
    assert ops.remove is not None
    confirm = ops.remove(0)
    assert isinstance(confirm, commands.Confirm)
    assert confirm.question.startswith("Delete Tancred?")
    confirm.apply()
    assert saga.characters == []


def test_the_links_table_names_each_target_and_a_gone_one():
    saga, _, theirs = _saga()
    saga.characters = [Character(id="m", name="Tancred", type="magus")]
    theirs.links = [
        Link("characters", "m", "their founder"),
        Link("characters", "gone"),
    ]
    table = world_forms.link_table(saga, theirs)
    assert table.rows == [
        ["Tancred", "Character", "their founder"],
        ["(gone)", "Character", ""],
    ]
    assert table.keys == [0, 1]
