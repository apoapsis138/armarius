"""The Arguments tab's Commands (forms/polemic.py) at the core: Edit
Argument on the chosen argument, a text's Edit and Delete and their
refusals, and the titles, grid and details the tab draws, each for a
sample Tribunal, filled and applied, the change to the saga checked."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import commands, form_spec
from ars_magica_manager import polemic as pl
from ars_magica_manager.forms import polemic as pf
from ars_magica_manager.markup import plain
from ars_magica_manager.models import (
    Argument,
    Book,
    Character,
    PolemicText,
    Saga,
    Tribunal,
)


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


def _saga() -> tuple[Saga, Tribunal, Argument]:
    """The Rhine Tribunal's argument for charters, its polemic out and a
    diatribe against it waiting."""
    saga = Saga(id="s", name="S")
    tribunal = Tribunal(id="rhine", name="The Rhine Tribunal", next_year=1221)
    saga.tribunals.append(tribunal)
    saga.characters += [
        Character(id="corvinus", name="Corvinus", type="magus"),
        Character(id="benedek", name="Benedek of Tremere", type="magus"),
    ]
    saga.books += [
        Book(
            id="b1",
            name="On Charters",
            type="Ability Summa",
            ability="Code of Hermes",
            level=4,
            quality=11,
            author_id="corvinus",
        ),
        Book(
            id="b2",
            name="Against Charters",
            type="Tractatus",
            ability="Code of Hermes",
            quality=9,
            author_id="benedek",
        ),
    ]
    argument = Argument(
        "Covenants may hold charters", ideal="Charters", proponent_id="corvinus"
    )
    argument.texts = [
        PolemicText(book_id="b1", author_id="corvinus", circulated=True),
        PolemicText(kind="diatribe", book_id="b2", author_id="benedek"),
    ]
    tribunal.arguments.append(argument)
    return saga, tribunal, argument


# -- the arguments and the chosen one --


def test_the_titles_follow_the_chosen_argument():
    _, tribunal, argument = _saga()
    assert pf.arguments_title(tribunal) == "Arguments (1)"
    assert pf.argument_title(tribunal, lambda: None) == argument.topic
    assert pf.texts_title(tribunal, lambda: 0) == "Texts (2)"
    tribunal.arguments.clear()
    assert pf.argument_title(tribunal, lambda: None) == "No argument chosen"
    assert pf.texts_title(tribunal, lambda: None) == "Texts (0)"


def test_edit_argument_changes_the_chosen_argument():
    saga, tribunal, argument = _saga()
    ops = pf.argument_ops(saga, tribunal, lambda: 0)
    assert ops.rows() == [argument.topic] and ops.edit is not None
    form = ops.edit(0)
    assert isinstance(form, commands.Form) and form.save_label == "Save"
    _save(form, {"topic": " Charters for all ", "reach": "covenant"})
    assert (argument.topic, argument.reach) == ("Charters for all", "covenant")
    assert tribunal.arguments == [argument]
    _, problem = _answer(ops.edit(0), {"reach": "magus", "magus_reputation": -1})
    assert problem == "A Reputation is 0 or more."


def test_edit_argument_needs_an_argument():
    saga, tribunal, _ = _saga()
    tribunal.arguments.clear()
    edit = pf.argument_ops(saga, tribunal, lambda: None).edit
    assert edit is not None
    step = edit(0)
    assert isinstance(step, commands.Refuse)
    assert step.why == "Add an argument first."


def test_the_argument_details_list_its_facts():
    saga, tribunal, argument = _saga()
    info = plain(pf.argument_info(saga, tribunal, 0))
    head, *facts = info.splitlines()
    assert head == argument.topic
    assert "Reach: a Tribunal: Prevailing Wisdom 9" in facts
    assert "Proponent: Corvinus" in facts


# -- the texts --


def test_the_texts_grid_lists_the_chosen_arguments_texts():
    saga, tribunal, argument = _saga()
    argument.texts[1].circulated_by_id = "corvinus"
    grid = pf.texts_grid(saga, tribunal, lambda: 0)
    assert grid.columns == ["Kind", "Author", "Book", "Circulation"]
    assert [row[0] for row in grid.rows] == ["Polemic", "Diatribe"]
    assert grid.rows[1][1] == "Benedek of Tremere (by Corvinus)"
    assert grid.rows[1][3] == "Not out"
    assert grid.styles[(0, 3)] == "$text-success"
    assert grid.styles[(1, 3)] == "$text-warning"
    assert grid.empty.startswith("No text yet")
    tribunal.arguments.clear()
    empty = pf.texts_grid(saga, tribunal, lambda: None)
    assert (empty.rows, empty.empty) == ([], "Add an argument first.")


def test_edit_a_text_then_delete_it():
    saga, tribunal, argument = _saga()
    ops = pf.texts_ops(saga, tribunal, lambda: 0)
    assert ops.edit is not None and ops.remove is not None
    assert ops.rows() == [pl.book_words(saga, t) for t in argument.texts]
    form = ops.edit(1)
    assert isinstance(form, commands.Form) and form.save_label == "Save"
    values, _ = _answer(form, {})
    assert "studied" in values  # a diatribe asks whether its author studied
    _save(form, {"studied": True, "seasons_spent": 2})
    diatribe = argument.texts[1]
    assert (diatribe.studied, diatribe.seasons_spent) == (True, 2)

    step = ops.remove(1)
    assert isinstance(step, commands.Confirm)
    assert "The book stays in the library." in step.question
    step.apply()
    assert [t.kind for t in argument.texts] == ["polemic"]


def test_a_polemics_form_does_not_ask_whether_it_was_studied():
    saga, tribunal, _ = _saga()
    edit = pf.texts_ops(saga, tribunal, lambda: 0).edit
    assert edit is not None
    values, _ = _answer(edit(0), {})
    assert "studied" not in values


def test_editing_or_deleting_a_text_needs_one():
    saga, tribunal, _ = _saga()
    ops = pf.texts_ops(saga, tribunal, lambda: 0)
    assert ops.edit is not None and ops.remove is not None
    for step in (ops.edit(5), ops.remove(5)):
        assert isinstance(step, commands.Refuse) and step.why == "Choose a text first."
    tribunal.arguments.clear()
    assert ops.rows() == []
    assert isinstance(ops.remove(0), commands.Refuse)
