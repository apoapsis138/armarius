"""The Longevity Ritual form of the Creation Worksheet (Ars Magica
Definitive Edition pp. 51, 126, 261)."""

from __future__ import annotations

from typing import Any

from ars_magica_manager.commands import Form
from ars_magica_manager.forms import worksheet as wf
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Character,
    CharacterType,
    Saga,
    VirtueFlawInstance,
)


def _saga(kind: CharacterType = "magus", age: int = 62) -> Saga:
    who = Character(id="c1", name="Leandro", type=kind, in_creation=True)
    who.background.year_born = 1220 - age
    who.characteristics.intelligence = 3
    who.abilities.append(Ability("Magic Theory", "Arcane", 75))
    who.arts["creo"] = ArtScore(xp=55)
    who.arts["corpus"] = ArtScore(xp=55)
    who.creation_conditions.aura = 3
    return Saga(id="s", name="Saga", characters=[who])


def _who(saga: Saga) -> Character:
    found = saga.character("c1")
    assert found is not None
    return found


def _form(saga: Saga) -> Form:
    form = wf.longevity_ritual(saga, _who(saga))
    assert isinstance(form, Form)
    return form


def _save(saga: Saga, **typed: Any) -> None:
    form = _form(saga)
    values = {f.key: f.value for f in form.fields()} | typed
    assert form.validate is None or form.validate(values) is None
    form.apply(values)


def _shown(saga: Saga) -> dict[str, Any]:
    return {f.key: f.value for f in _form(saga).fields()}


def test_the_lab_total_is_prefilled_from_the_magus_s_own_creo_corpus() -> None:
    """Int 3 + Magic Theory 5 + Creo 10 + Corpus 10 + aura 3."""
    assert _shown(_saga())["total"] == 31


def test_difficult_longevity_ritual_halves_the_prefill_rounding_down() -> None:
    saga = _saga()
    _who(saga).virtues_flaws.append(VirtueFlawInstance("vf_difficult_longevity_ritual"))
    assert _shown(saga)["total"] == 15


def test_the_bonus_is_a_point_per_five_of_the_total_or_fraction() -> None:
    saga = _saga()
    _save(saga, age=40)
    aging = _who(saga).aging
    assert (aging.longevity_modifier, aging.longevity_by) == (7, "Leandro")
    assert aging.longevity_year == 1158 + 40
    assert _who(saga).creation_conditions.lab_seasons == 1


def test_a_typed_bonus_wins_and_editing_charges_no_second_season() -> None:
    saga = _saga()
    _save(saga, bonus=9, age=40)
    assert _who(saga).aging.longevity_modifier == 9
    assert _shown(saga)["bonus"] == 9
    assert _shown(saga)["lab_season"] is False
    _save(saga, bonus=10)
    assert _who(saga).creation_conditions.lab_seasons == 1


def test_nothing_typed_and_no_total_gives_no_ritual_and_no_season() -> None:
    saga = _saga()
    _save(saga, total=None, bonus=None)
    assert _who(saga).aging.longevity_modifier == 0
    assert _who(saga).aging.longevity_year is None
    assert _who(saga).creation_conditions.lab_seasons == 0


def test_a_grog_is_asked_the_bonus_and_the_maker_only() -> None:
    saga = _saga("grog", 45)
    assert list(_shown(saga)) == ["bonus", "by", "age"]
    _save(saga, bonus=7, by="Marcus", age=45)
    aging = _who(saga).aging
    assert (aging.longevity_modifier, aging.longevity_by) == (7, "Marcus")
    assert aging.longevity_year == 1220
    assert _who(saga).creation_conditions.lab_seasons == 0


def test_a_magus_cannot_date_the_ritual_before_gauntlet() -> None:
    form = _form(_saga())
    values = {f.key: f.value for f in form.fields()}
    assert form.validate is not None
    assert form.validate(values | {"age": 24}) is not None
    assert form.validate(values | {"age": 25}) is None
    assert form.validate(values | {"age": 63}) is not None


def test_an_unknown_age_is_refused() -> None:
    saga = _saga()
    _who(saga).background.year_born = None
    assert not isinstance(wf.longevity_ritual(saga, _who(saga)), Form)


def test_a_new_lab_total_works_the_bonus_out_again() -> None:
    saga = _saga()
    _save(saga, age=40)
    _save(saga, total=41)
    assert _who(saga).aging.longevity_modifier == 9


def test_a_magus_younger_than_the_gauntlet_age_can_still_save() -> None:
    _save(_saga(age=20), age=20)
