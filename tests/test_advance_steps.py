"""Two of Advance Season's steps at the core: Interruptions refuses months
or days past the season, and Contested Resources keeps a source ticked
secured for five years, and one left unticked gives no harvest."""

from __future__ import annotations

import random
from typing import Any

from sagas import _sample_saga_with_covenant
from support import literate

from ars_magica_manager import form_spec
from ars_magica_manager.commands import Form
from ars_magica_manager.forms import advance as advance_forms
from ars_magica_manager.forms import season as season_forms
from ars_magica_manager.models import Possession, Saga
from ars_magica_manager.rules import activities as rules
from ars_magica_manager.seasons import repeat


def _first_step(saga: Saga) -> Form:
    step = advance_forms.play_season(saga, rng=lambda: random.Random(1))
    assert isinstance(step, Form)
    return step


def _answer(form: Form, typed: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    """The values `form` saves with `typed` over its fields' own, shown
    fields only, and its validation's refusal (or None)."""
    fields = form.fields()
    raw = {f.key: f.value for f in fields} | typed
    shown = [f for f in fields if f.kind != "info" and form_spec.shown(f, raw)]
    values = form_spec.result(shown, lambda f: raw[f.key])
    problem = form.validate(values) if form.validate else None
    return values, problem


def _play(saga: Saga, answers: dict[str, dict[str, Any]]) -> list[str]:
    """Advance a season, each step answered from `answers` by its title
    over its own values; the titles of the steps asked."""
    asked: list[str] = []
    step: Any = _first_step(saga)
    while isinstance(step, Form):
        asked.append(step.title)
        values, problem = _answer(step, answers.get(step.title, {}))
        assert problem is None, problem
        step = step.apply(values)
    assert isinstance(step, advance_forms.Played)
    return asked


def _reading_until_done() -> Saga:
    """Leandro reads a Magic Theory summa until it's done."""
    saga = _sample_saga_with_covenant()
    reader = saga.characters[0]
    reader.abilities += literate()
    season_forms.save_season(
        saga,
        reader,
        {"activity": rules.READ, "book_id": "book1", repeat.FOR: repeat.UNTIL_DONE},
    )
    return saga


def _contested_well(saga: Saga) -> Possession:
    """A contested vis source in the covenant, harvested this season, its
    security lapsed last year."""
    well = Possession(
        "well",
        "vis_source",
        name="Healing Well",
        art="Corpus",
        pawns=4,
        season=saga.current_season,
        contested=True,
        secured_until=saga.current_year - 1,
    )
    saga.covenants[0].possessions.append(well)
    return well


def test_interruptions_refuse_more_than_a_season_of_months():
    step = _first_step(_reading_until_done())
    assert step.title == "Interruptions"
    _, problem = _answer(step, {"months_0": 4})
    assert problem == "Months lost must be 0 to 3."
    _, problem = _answer(step, {"months_0": -1})
    assert problem == "Months lost must be 0 to 3."
    _, problem = _answer(step, {"months_0": 3})
    assert problem is None


def test_interruptions_refuse_more_days_away_than_a_season_has():
    step = _first_step(_reading_until_done())
    assert step.validate is not None
    # Days away are a lab plan's box; the check is the same for any plan.
    assert step.validate({"days_0": 93}) == "Days away must be 0 to 92."
    assert step.validate({"days_0": 92}) is None


def test_a_contested_source_ticked_secured_is_kept_five_years():
    saga = _sample_saga_with_covenant()
    well = _contested_well(saga)
    year = saga.current_year
    asked = _play(saga, {"Contested Resources": {"secured_0": True}})
    assert "Contested Resources" in asked
    assert well.secured_until == year + 4


def test_a_contested_source_left_unticked_gives_no_harvest():
    saga = _sample_saga_with_covenant()
    well = _contested_well(saga)
    lapsed = well.secured_until
    _play(saga, {})
    assert saga.covenants[0].diary[-1].name == "Healing Well not harvested"
    assert well.secured_until == lapsed
