"""What rules.fatigue promises its callers: resting gives back the
short-term levels at once and, overnight, one long-term level, and a
record whose level isn't one of the six tires from Fresh."""

from __future__ import annotations

from ars_magica_manager.models import Character
from ars_magica_manager.models.common import FatigueLevel
from ars_magica_manager.rules import fatigue


def _tired(level: FatigueLevel, long_term: int) -> Character:
    person = Character(id="p", name="Pia", type="companion")
    person.fatigue_level = level
    person.long_term_fatigue = long_term
    return person


def test_a_rest_gives_back_the_short_term_levels_only():
    pia = _tired("weary", 1)
    assert fatigue.rest(pia, night=False, unregainable=0) == 1
    assert pia.fatigue_level == "winded"


def test_a_night_gives_back_one_long_term_level_too():
    pia = _tired("weary", 1)
    assert fatigue.rest(pia, night=True, unregainable=0) == 2
    assert pia.fatigue_level == "fresh"


def test_a_record_with_no_known_level_tires_from_fresh():
    pia = _tired("fresh", 0)
    # Deliberately malformed, as a hand-edited save might leave it.
    pia.fatigue_level = ""  # type: ignore[assignment]
    assert fatigue.tire(pia, 1) == 1
    assert pia.fatigue_level == "winded"
