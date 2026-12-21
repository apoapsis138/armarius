"""Paying a Longevity Ritual's vis (rules/longevity_payment.py): which Art
the rest is paid in, and other vis of none."""

from __future__ import annotations

from ars_magica_manager.models import Saga
from ars_magica_manager.rules import longevity_payment, options


def _substitutes_allowed() -> Saga:
    return Saga(id="s", name="S", rule_options={options.LONGEVITY_SUBSTITUTE_VIS: True})


def test_the_rest_can_t_be_paid_in_an_art_the_book_doesn_t_name():
    problem, cost = longevity_payment.payment(None, 3, "Ignem", {})
    assert (problem, cost) == ("Choose the vis to pay with: Creo, Corpus or Vim.", {})


def test_with_substitutes_any_art_is_asked_for():
    problem, _cost = longevity_payment.payment(_substitutes_allowed(), 3, "", {})
    assert problem == "Choose the vis to pay with: an Art."


def test_none_of_another_art_pays_nothing():
    found = longevity_payment.payment(None, 3, "Creo", {"Vim": 0})
    assert found == (None, {"Creo": 3})
