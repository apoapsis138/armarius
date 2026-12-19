"""Take Harm opens in Quick (health.harm_fields): an injury asks its Kind,
From the tables and Damage bonus; What it comes from, How much it covers
and Armour protects wait behind the Advanced pill, and leaving them hidden
takes the harm as their defaults would."""

import random

from ars_magica_manager import form_spec, health
from ars_magica_manager.commands import Confirm, Form
from ars_magica_manager.models import ArtScore, Character, Characteristics, Saga
from ars_magica_manager.rules import disease, options
from ars_magica_manager.rules.xp import art_xp

ADVANCED_ROWS = {"harm_from", "coverage", "armour"}


def _saga() -> Saga:
    pia = Character(
        id="p", name="Pia", type="companion", characteristics=Characteristics()
    )
    return Saga(
        id="s", name="S", characters=[pia], rule_options={disease.OPTION: False}
    )


def test_an_injury_s_rarely_needed_rows_are_advanced() -> None:
    advanced = {f.key for f in health.harm_fields(_saga()) if f.advanced}
    assert advanced == ADVANCED_ROWS


def test_quick_shows_kind_the_tables_and_the_bonus_for_an_injury() -> None:
    fields = health.harm_fields(_saga())
    values = {f.key: f.value for f in fields}
    shown = [f.key for f in fields if form_spec.shown(f, values)]
    assert shown == ["kind", "preset", "bonus"]


def test_quick_asks_where_an_injury_struck_with_lasting_damage() -> None:
    saga = _saga()
    saga.books_in_play = ["A&A"]
    saga.rule_options = {options.ART_ACADEME_LASTING_DAMAGE: True}
    fields = health.harm_fields(saga)
    values = {f.key: f.value for f in fields}
    shown = [f.key for f in fields if form_spec.shown(f, values)]
    assert shown == ["kind", "preset", "bonus", "location", "crushing"]


def _magus_saga() -> Saga:
    """A magus whose Ignem Form Bonus (+2) soaks fire."""
    murion = Character(id="m", name="Murion", type="magus")
    murion.arts["ignem"] = ArtScore(xp=art_xp(10))
    return Saga(id="s", name="S", characters=[murion])


def _rolled(values: dict) -> str:
    saga = _magus_saga()
    form = health.take_harm_form(saga, saga.characters[0], random.Random(7))
    assert isinstance(form, Form)
    done = form.apply(values)
    assert isinstance(done, Confirm)
    return done.question


def test_hidden_advanced_rows_take_the_harm_as_their_defaults() -> None:
    """Boiling oil in Quick: the table's fire is soaked by Ignem, it covers
    a hand or foot, and armour counts, as the Advanced rows would say."""
    fields = health.harm_fields(_magus_saga())
    chosen = {f.key: f.value for f in fields} | {"preset": "Boiling oil"}
    quick = form_spec.result(fields, lambda f: chosen[f.key])
    assert ADVANCED_ROWS.isdisjoint(quick)
    assert "Ignem Form Bonus +2" in _rolled(quick)
    assert _rolled(quick) == _rolled({**chosen, form_spec.ADVANCED: True})
    assert _rolled(quick) != _rolled({**chosen, "coverage": "4"})
