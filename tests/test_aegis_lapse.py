"""The Aegis of the Hearth lapses after a Year: it lasts until the fourth
equinox or solstice after its casting (DE p. 304), so an Aegis cast in a
season lapses when the saga reaches the same season a year later. The
season before, Advance Season says so; recasting before then keeps it up
(DE p. 304; errata p. 32). A typed Aegis with no date never lapses."""

from __future__ import annotations

import random

from test_cast_aegis import _Dice as Dice
from test_cast_aegis import _saga as cast_saga
from test_cast_aegis import _values as cast_values

from ars_magica_manager import aegis, commands
from ars_magica_manager.commands import Form
from ars_magica_manager.forms import advance as advance_forms
from ars_magica_manager.forms import cast_ritual, downtime
from ars_magica_manager.forms import covenant as covenant_forms
from ars_magica_manager.models import Covenant, Saga


def _saga(season: str = "Winter", year: int = 1220) -> Saga:
    keep = Covenant(
        id="c",
        saga_id="s",
        name="Keep",
        aura=3,
        aegis_of_the_hearth=20,
        aegis_penetration=18,
        aegis_cast_year=1220,
        aegis_cast_season="Winter",
        aegis_participant_ids=["m"],
    )
    return Saga(
        id="s",
        name="S",
        covenants=[keep],
        current_year=year,
        current_season=season,
    )


def _play(saga: Saga) -> advance_forms.Played:
    """Advance one season, answering every question with its default."""
    step = advance_forms.play_season(saga, rng=lambda: random.Random(1))
    while isinstance(step, Form):
        step = step.apply({f.key: f.value for f in step.fields() if f.kind != "info"})
    assert isinstance(step, advance_forms.Played)
    return step


def _keep(saga: Saga) -> Covenant:
    return saga.covenants[0]


def test_it_stands_until_the_season_before():
    saga = _saga(season="Summer", year=1221)
    assert aegis.come_due(saga) == []
    assert _keep(saga).aegis_of_the_hearth == 20


def test_the_season_before_it_lapses_advance_season_says_so():
    saga = _saga(season="Summer", year=1221)
    played = _play(saga)
    assert (saga.current_season, saga.current_year) == ("Autumn", 1221)
    assert "The Aegis of the Hearth at Keep lapses next season" in played.message
    assert _keep(saga).aegis_of_the_hearth == 20


def test_it_lapses_on_the_same_season_a_year_later():
    saga = _saga(season="Autumn", year=1221)
    played = _play(saga)
    keep = _keep(saga)
    assert (saga.current_season, saga.current_year) == ("Winter", 1221)
    assert keep.aegis_of_the_hearth == 0 and keep.aegis_penetration == 0
    assert keep.aegis_cast_year is None and keep.aegis_cast_season == ""
    assert keep.aegis_participant_ids == []
    entry = keep.diary[-1]
    assert (entry.year, entry.season) == (1221, "Winter")
    assert entry.category == aegis.DEFENCE
    assert "its Year is up" in entry.details
    assert "Keep: Its Aegis of the Hearth, level 20, is gone" in played.message
    assert "lapses next season" not in played.message


def test_it_lapses_once():
    saga = _saga(season="Winter", year=1221)
    assert aegis.come_due(saga)
    assert aegis.come_due(saga) == []
    assert len(_keep(saga).diary) == 1


def test_one_cast_long_ago_lapses_at_the_next_advance():
    saga = _saga(season="Spring", year=1225)
    aegis.come_due(saga)
    assert _keep(saga).aegis_of_the_hearth == 0


def test_recasting_before_then_moves_the_date():
    saga, magus = cast_saga()
    keep = _keep(saga)
    keep.aegis_of_the_hearth, keep.aegis_penetration = 20, 18
    keep.aegis_cast_year, keep.aegis_cast_season = 1220, "Winter"
    saga.current_season, saga.current_year = "Autumn", 1221
    cast_ritual.cast(saga, cast_values(saga, magus), Dice(5))
    assert keep.aegis_cast_year == 1221 and keep.aegis_cast_season == "Autumn"
    played = _play(saga)
    assert keep.aegis_of_the_hearth == 20
    assert "Aegis" not in played.message
    # It now lapses at Autumn 1222, and is told on reaching Summer 1222.
    saga.current_season, saga.current_year = "Spring", 1222
    assert "lapses next season" in _play(saga).message


def test_a_typed_aegis_with_no_date_never_lapses():
    saga = _saga(season="Winter", year=1230)
    keep = _keep(saga)
    keep.aegis_cast_year, keep.aegis_cast_season = None, ""
    assert aegis.come_due(saga) == []
    assert keep.aegis_of_the_hearth == 20 and keep.diary == []


def test_a_cast_year_with_no_season_never_lapses():
    saga = _saga(season="Spring", year=1225)
    _keep(saga).aegis_cast_season = ""
    assert aegis.come_due(saga) == []
    assert _keep(saga).aegis_of_the_hearth == 20


def test_setting_it_to_0_in_edit_covenant_forgets_its_date():
    """So a level typed later has no date, and never lapses."""
    saga = _saga(season="Spring", year=1225)
    keep = _keep(saga)
    covenant_forms.apply_covenant(keep, {"aegis_of_the_hearth": 0})
    assert keep.aegis_cast_year is None and keep.aegis_cast_season == ""
    assert keep.aegis_participant_ids == []
    covenant_forms.apply_covenant(keep, {"aegis_of_the_hearth": 25})
    assert aegis.come_due(saga) == [] and keep.aegis_of_the_hearth == 25


def test_correcting_its_level_keeps_its_date():
    saga = _saga(season="Autumn", year=1221)
    covenant_forms.apply_covenant(_keep(saga), {"aegis_of_the_hearth": 25})
    assert _keep(saga).aegis_cast_year == 1220
    assert aegis.come_due(saga)


def test_a_downtime_run_tells_of_the_lapse_at_its_end():
    saga = _saga(season="Summer", year=1221)
    form = downtime.downtime_form(saga)
    filled = {f.key: f.value for f in form.fields()} | {
        "season": "Spring",
        "year": 1222,
    }
    outcome = commands.drive(form.apply(filled), lambda q: True)
    while isinstance(outcome, commands.Then):
        outcome = commands.drive(outcome.step, lambda q: True)
    assert isinstance(outcome, commands.Finished)
    told = str(outcome.end)
    assert "Autumn 1221: The Aegis of the Hearth at Keep lapses next season" in told
    assert "Winter 1221: Keep: Its Aegis of the Hearth, level 20, is gone" in told


def test_a_date_with_no_aegis_says_nothing():
    saga = _saga(season="Autumn", year=1221)
    _keep(saga).aegis_of_the_hearth = 0
    assert aegis.come_due(saga) == []
