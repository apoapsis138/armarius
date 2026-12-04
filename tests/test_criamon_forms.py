"""The Enigma tab's Commands (forms/criamon.py) at the core: Change Path,
More's Follow an Avenue and the stigmata's Add, Edit and Delete, each
built for a sample saga, filled and applied, its change to the saga
checked; and the stations' and stigmata's titles and entries."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from ars_magica_manager import commands, form_spec
from ars_magica_manager.forms import criamon as cf
from ars_magica_manager.markup import plain
from ars_magica_manager.models import (
    Ability,
    Character,
    Characteristics,
    Saga,
    Stigma,
    VirtueFlawInstance,
)
from ars_magica_manager.models.criamon import GHOST_GUIDE
from ars_magica_manager.rules import criamon as cr
from ars_magica_manager.rules.xp import ability_xp
from ars_magica_manager.seasons.plans import plan_for
from ars_magica_manager.sections import CRIAMON_PATH_SECTION, STIGMATA_SECTION

YEAR = 1220
SEEMING = cr.PATHS["seeming"]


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


def _magus(*vf_ids: str, lore: int = 0) -> Character:
    magus = Character(id="k", name="Kyrillos", type="magus")
    magus.hermetic.house = cr.HOUSE
    magus.characteristics = Characteristics(presence=1)
    magus.virtues_flaws = [VirtueFlawInstance(v) for v in (cr.THE_ENIGMA, *vf_ids)]
    if lore:
        magus.abilities.append(Ability(cr.CULT_LORE, xp=ability_xp(lore)))
    return magus


def _saga(magus: Character) -> Saga:
    return Saga(
        id="s",
        name="S",
        current_year=YEAR,
        current_season="Spring",
        characters=[magus],
    )


# -- Change Path --


def test_change_path_sets_the_path_guide_and_head_binding():
    magus = _magus(lore=2)
    magus.enigma.notes = "Old"
    saga = _saga(magus)
    ops = cf.ops(saga, magus)[CRIAMON_PATH_SECTION]
    assert ops.rows() == ["The Winding Path"]
    assert ops.edit is not None
    _save(
        ops.edit(0),
        {
            "path": "seeming",
            "guide": GHOST_GUIDE,
            "primus_presence": 3,
            "aptitude": "seeming",
            "notes": "",
        },
    )
    enigma = magus.enigma
    assert (enigma.path, enigma.guide_id) == ("seeming", GHOST_GUIDE)
    assert (enigma.primus_presence, enigma.aptitude_path, enigma.notes) == (
        3,
        "seeming",
        "",
    )
    assert ops.rows() == [SEEMING.title]


# -- More: Follow an Avenue --


def test_mores_follow_an_avenue_plans_the_first_station_of_the_path_chosen():
    magus = _magus(lore=2)
    saga = _saga(magus)
    form = cf.avenue_step(saga, magus)
    assert isinstance(form, commands.Form) and form.save_label == "Plan"
    first = cr.script_key(SEEMING, 1)
    values, _ = _answer(form, {"station": first, "season": "Summer", "year": YEAR})
    assert "talisman" not in values  # only the Seeming's third station asks it
    said = _save(form, {"station": first, "season": "Summer", "year": YEAR})
    assert said[0].startswith(f"Planned for Summer {YEAR}:")
    plan = plan_for(saga, magus, "Summer", YEAR)
    assert plan is not None and plan.hedge_script == first
    assert magus.enigma.path == "seeming"


def test_the_talisman_is_asked_only_at_the_seemings_third_station():
    magus = _magus(
        "vf_station_of_differentiation_of_seeming",
        "vf_station_of_true_sight",
        lore=4,
    )
    magus.enigma.path = "seeming"
    form = cf.avenue_form(_saga(magus), magus)
    third = cr.script_key(SEEMING, 3)
    values, _ = _answer(form, {"station": third, "talisman": True})
    assert values["talisman"] is True


# -- the stations --


def test_the_stations_title_and_empty_words_follow_the_path(
    monkeypatch: pytest.MonkeyPatch,
):
    unprinted = replace(SEEMING, key="unprinted", stations=type(SEEMING.stations)())
    monkeypatch.setitem(cr.PATHS, unprinted.key, unprinted)
    magus = _magus()
    assert cf.stations_title(magus) == "Stations"
    assert "On no path yet" in plain(cf.stations_empty(magus))
    magus.virtues_flaws.append(
        VirtueFlawInstance("vf_station_of_differentiation_of_seeming")
    )
    magus.enigma.path = "seeming"
    assert cf.stations_title(magus) == f"Stations (1 of {len(SEEMING.stations)})"
    magus.enigma.path = unprinted.key
    assert cf.stations_title(magus) == "Stations"
    assert "stations aren't printed" in plain(cf.stations_empty(magus))


# -- the stigmata --


def test_add_a_stigma_then_edit_it_and_delete_it():
    magus = _magus()
    saga = _saga(magus)
    ops = cf.ops(saga, magus)[STIGMATA_SECTION]
    assert ops.add is not None and ops.edit is not None and ops.remove is not None
    form = ops.add()
    assert isinstance(form, commands.Form) and form.save_label == "Add"
    fields = {f.key: f.value for f in form.fields()}
    assert (fields["season"], fields["year"]) == ("Spring", YEAR)
    _save(form, {"where": "Eyelids", "mark": "A spiral", "why": "twilight"})
    [stigma] = magus.enigma.stigmata
    assert (stigma.where, stigma.mark, stigma.why) == (
        "Eyelids",
        "A spiral",
        "twilight",
    )
    assert ops.rows() == ["A spiral"]

    edit = ops.edit(0)
    assert isinstance(edit, commands.Form) and edit.save_label == "Save"
    _save(edit, {"detail": "Enigmatic Wisdom 4", "season": None, "year": None})
    [edited] = magus.enigma.stigmata
    assert edited is stigma
    assert (edited.detail, edited.season, edited.year) == (
        "Enigmatic Wisdom 4",
        "",
        None,
    )

    step = ops.remove(0)
    assert isinstance(step, commands.Confirm)
    step.apply()
    assert magus.enigma.stigmata == []


def test_the_stigmata_title_and_entries():
    magus = _magus()
    magus.enigma.stigmata = [
        Stigma("Eyelids", "A spiral", why="twilight", season="Autumn", year=1214),
        Stigma("Palm", "", why="other", detail="The first riddle"),
    ]
    assert cf.stigmata_title(magus) == "Stigmata (2)"
    twilight, other = cf.stigma_entries(magus)
    assert (twilight.title, twilight.rubric) == ("A spiral", "∞")
    assert twilight.meta == "Eyelids, Autumn 1214"
    assert twilight.subtitle == "Eyelids · Autumn 1214"
    assert "Another Criamon" in plain(twilight.info)
    assert (other.title, other.rubric) == ("(a mark)", "¶")
    assert other.badge == ("The first riddle", "label")
