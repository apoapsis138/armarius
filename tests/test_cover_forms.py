"""The Covers section's forms (forms/covers.py) at the core: its title,
table, rows and inspector, the cover form's fields shown by kind, and the
Disguise Roll's live line for each of its two rolls."""

from __future__ import annotations

import random
from typing import Any

from ars_magica_manager import commands, form_spec
from ars_magica_manager.forms import covers
from ars_magica_manager.models import Ability, Character, Saga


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


def _magus() -> Character:
    magus = Character(id="m", name="Carolus", type="magus")
    magus.hermetic.house = covers.TYTALUS
    return magus


def _add(magus: Character) -> commands.Form:
    add = covers.ops(magus).add
    assert add is not None
    form = add()
    assert isinstance(form, commands.Form)
    return form


def test_a_cover_asks_where_and_how_kept_but_a_persona_does_not():
    magus = _magus()
    ops = covers.ops(magus)
    assert ops.add is not None and ops.edit is not None
    add = ops.add()
    values, _ = _answer(add, {"name": "Reynard", "role": "a mercenary"})
    assert {"community", "status", "contact", "last_used"} <= values.keys()
    _save(
        add,
        {
            "name": "Reynard",
            "role": "a mercenary",
            "community": "Hollin",
            "contact": "lives there",
            "reputation_xp": "5",
            "last_used": "1215",
        },
    )
    values, _ = _answer(ops.add(), {"kind": "persona", "name": "Ulrich"})
    assert not {"community", "status", "contact", "last_used"} & values.keys()
    _save(ops.add(), {"kind": "persona", "name": "Ulrich"})
    reynard, ulrich = magus.covers
    assert (reynard.community, reynard.contact, reynard.last_used) == (
        "Hollin",
        "lives there",
        1215,
    )
    assert ulrich.community == "" and ulrich.contact == "visits regularly"
    assert ops.rows() == ["Reynard", "Ulrich"]
    edit = ops.edit(0)
    assert edit.title == "Edit a Cover"
    _save(edit, {"notes": "staged a rescue"})
    assert (
        magus.covers[0].id == reynard.id and magus.covers[0].notes == "staged a rescue"
    )


def test_the_section_lists_covers_and_personae():
    magus = _magus()
    assert covers.title(magus) == "Covers (0)"
    assert covers.rows(magus) == [(None, covers.EMPTY)]
    assert covers.info(magus, None) == covers.EMPTY
    assert covers.personae_line(magus, saga=None) == ""
    _save(_add(magus), {"name": "Reynard", "community": "Hollin", "reputation_xp": "5"})
    _save(_add(magus), {"kind": "persona", "name": "Ulrich"})
    assert covers.title(magus) == "Covers (2)"
    assert covers.table(magus).rows == [
        ["Reynard", "", "Hollin", "1"],
        ["Ulrich", "", "", "1 (persona)"],
    ]
    rows = covers.rows(magus)
    assert rows[0] == (0, "Reynard [dim](cover, Hollin)[/]  ·  Reputation 1")
    assert rows[1] == (1, "Ulrich [dim](persona)[/]  ·  Reputation 1")
    assert covers.personae_line(magus, saga=None) == (
        "Persona 0: one identity for each point (HoH:S p. 89); 1 recorded."
    )
    assert covers.info(magus, 5) == covers.EMPTY


def test_the_inspector_tells_a_cover_from_a_persona():
    magus = _magus()
    _save(
        _add(magus),
        {"name": "Reynard", "reputation_xp": "5", "last_used": "1215", "notes": "x"},
    )
    _save(_add(magus), {"kind": "persona", "name": "Ulrich"})
    cover = covers.info(magus, 0)
    assert cover.startswith("[b]Reynard[/]  [dim]cover[/]")
    assert "[$label]Keeping it[/] visits regularly: +1 xp a season" in cover
    assert "Unused since 1215" in cover and cover.endswith("\nx")
    persona = covers.info(magus, 1)
    assert persona.startswith("[b]Ulrich[/]  [dim]persona[/]")
    assert "no Disguise roll is needed" in persona and "Keeping it" not in persona
    add = _add(magus)
    assert add.live is not None  # the inspector runs before a Name is typed
    assert add.live({"name": ""}).startswith("[b]This identity[/]")


def _disguise(saga: Saga, magus: Character) -> commands.Form:
    form = covers.disguise_form(saga, magus, rng=random.Random(1))
    assert isinstance(form, commands.Form) and form.live is not None
    return form


def test_the_disguise_roll_shows_its_ease_or_whom_it_is_against():
    magus = _magus()
    saga = Saga(id="s", name="S", characters=[magus])
    refused = covers.disguise_form(saga, magus)
    assert isinstance(refused, commands.Refuse)
    _save(_add(magus), {"name": "Reynard", "reputation_xp": "5"})
    magus.abilities.append(Ability("Guile", "General", xp=15))
    form = _disguise(saga, magus)
    assert form.live is not None
    values, _ = _answer(form, {"mod_0": True})
    assert {"questioned", "mod_0"} <= values.keys() and "against" not in values
    looks = form.live(values)
    assert "[$label]Ease Factor[/] 11" in looks  # 9 + 3, less Reputation 1
    values, _ = _answer(form, {"roll": covers.TALKS, "against": "4"})
    assert "questioned" not in values and values["against"] == 4
    talks = form.live(values)
    assert "[$label]against[/] 4 + stress die" in talks
