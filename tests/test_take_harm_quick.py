"""Take Harm opens in Quick (health.harm_fields): an injury asks its Kind,
From the tables and Damage bonus; What it comes from, How much it covers
and Armour protects wait behind the Advanced pill, and leaving them hidden
takes the harm as their defaults would."""

import random

from ars_magica_manager import form_spec, health
from ars_magica_manager.commands import Confirm, Form
from ars_magica_manager.models import Character, Characteristics, Saga

ADVANCED_ROWS = {"harm_from", "coverage", "armour"}


def _saga() -> Saga:
    pia = Character(
        id="p", name="Pia", type="companion", characteristics=Characteristics()
    )
    return Saga(id="s", name="S", characters=[pia])


def test_an_injury_s_rarely_needed_rows_are_advanced() -> None:
    advanced = {f.key for f in health.harm_fields(_saga()) if f.advanced}
    assert advanced == ADVANCED_ROWS


def test_quick_shows_kind_the_tables_and_the_bonus_for_an_injury() -> None:
    fields = health.harm_fields(_saga())
    values = {f.key: f.value for f in fields}
    shown = [f.key for f in fields if form_spec.shown(f, values)]
    assert shown == ["kind", "preset", "bonus"]


def _rolled(values: dict) -> str:
    saga = _saga()
    form = health.take_harm_form(saga, saga.characters[0], random.Random(7))
    assert isinstance(form, Form)
    done = form.apply(values)
    assert isinstance(done, Confirm)
    return done.question


def test_hidden_advanced_rows_take_the_harm_as_their_defaults() -> None:
    fields = health.harm_fields(_saga())
    defaults = {f.key: f.value for f in fields}
    quick = form_spec.result(fields, lambda f: {**defaults, "bonus": 6}[f.key])
    assert ADVANCED_ROWS.isdisjoint(quick)
    everything = {**defaults, "bonus": 6}
    assert _rolled(quick) == _rolled(everything)
