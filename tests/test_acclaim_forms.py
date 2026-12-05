"""More's House Acclaim (forms/acclaim.py) through its Command at the
core: the figure each award asks shown only for that award, the folio
box only for a text, the award's figure refused out of range, and an
award applied to House Acclaim."""

from __future__ import annotations

import random
from typing import Any

from ars_magica_manager import commands, form_spec
from ars_magica_manager.forms import acclaim as forms
from ars_magica_manager.models import Character, Saga
from ars_magica_manager.rules import acclaim as ac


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


def _magus(house: str) -> tuple[Saga, Character]:
    magus = Character(id="m", name="Ludovicus", type="magus")
    magus.hermetic.house = house
    return Saga(id="s", name="S", characters=[magus]), magus


def _form(saga: Saga, magus: Character) -> commands.Form:
    form = forms.acclaim_form(saga, magus, random.Random(1))
    assert isinstance(form, commands.Form)
    return form


def test_a_bonisagus_tractatus_asks_its_quality_and_may_be_in_a_folio():
    saga, magus = _magus(ac.BONISAGUS)
    form = _form(saga, magus)
    quality = forms.AMOUNT_KEYS["Quality"]
    level = forms.AMOUNT_KEYS["Level"]
    values, problem = _answer(form, {"award": "tractatus"})
    assert quality in values and level not in values and "in_folio" in values
    assert problem == "Give the quality."
    values, _ = _answer(form, {"award": "summa"})
    assert level in values and "in_folio" not in values
    _, problem = _answer(form, {"award": "tractatus", quality: -1})
    assert problem == "The quality can't be below 0."
    _save(form, {"award": "tractatus", quality: 10, "in_folio": True})
    held = ac.acclaim_of(magus)
    assert held is not None and (held.score, held.deeds) == (1, 5)


def test_a_flambeau_deed_is_refused_outside_its_range():
    saga, magus = _magus(ac.FLAMBEAU)
    assert forms.offers_flambeau(magus)
    form = _form(saga, magus)
    experience = forms.AMOUNT_KEYS["Experience"]
    _, problem = _answer(form, {"award": "gauntlet", experience: 6})
    assert problem == "The award is 2 to 5."
    _, problem = _answer(form, {"award": "march"})
    assert problem is None  # a fixed award asks no figure
    _save(form, {"award": "gauntlet", experience: 4})
    held = ac.acclaim_of(magus)
    assert held is not None and (held.score, held.deeds) == (0, 4)  # 4 xp, short of 5
    assert magus.diary[-1].name == "House Acclaim"


def test_a_bonisagus_is_not_kept_by_flambeaus_table():
    _, magus = _magus(ac.BONISAGUS)
    assert not forms.offers_flambeau(magus)
