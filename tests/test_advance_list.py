"""Advance Season's list of who the season will move (seasons.advance_list):
whose plan will go through, whose can't be carried out and why, who has
nothing planned and is asked about it, and the storyguide characters given
the saga's default. Worked out by the code that applies the season, so the
list and the season played agree."""

from __future__ import annotations

import random

from ars_magica_manager import seasons
from ars_magica_manager.commands import Form
from ars_magica_manager.forms import advance as advance_forms
from ars_magica_manager.models import (
    Ability,
    Character,
    Saga,
    SeasonPlan,
    XpAllocation,
)
from ars_magica_manager.rules import activities as rules
from ars_magica_manager.rules.xp import ability_xp
from ars_magica_manager.seasons import advance


def _person(key: str, name: str, kind: str, *, player: str = "") -> Character:
    person = Character(id=key, name=name, type=kind)  # type: ignore[arg-type]
    person.abilities = [
        Ability("Latin", xp=ability_xp(4)),
        Ability("Magic Theory", xp=ability_xp(3)),
    ]
    person.background.player = player
    return person


def _saga() -> Saga:
    """Four magi and a companion in Spring 1220: Murion has a plan that
    works, Horst one that can't (a book that isn't there), Corvinus (a
    player's) nothing planned, Tandaline (the storyguide's) nothing
    planned, and Günther is still In Creation."""
    murion = _person("mu", "Murion", "magus", player="Anna")
    horst = _person("ho", "Horst", "companion", player="Bruno")
    corvinus = _person("co", "Corvinus", "magus", player="Clara")
    tandaline = _person("ta", "Tandaline", "magus")
    gunther = _person("gu", "Günther", "magus", player="Dieter")
    gunther.in_creation = True
    saga = Saga(
        id="test_saga",
        name="List",
        current_year=1220,
        current_season="Spring",
        characters=[murion, horst, corvinus, tandaline, gunther],
    )
    seasons.set_plan(
        saga,
        SeasonPlan("mu", 1220, "Spring", rules.EXPOSURE, [_ability("Magic Theory")]),
    )
    seasons.set_plan(saga, SeasonPlan("ho", 1220, "Spring", rules.READ, book_id="x"))
    return saga


def _ability(name: str) -> XpAllocation:
    return XpAllocation(f"ability:{name}")


def _names(rows: tuple[advance.Upcoming, ...]) -> list[str]:
    return [row.name for row in rows]


def test_the_list_sorts_who_to_look_at_first_from_the_planned_and_the_given():
    found = seasons.advance_list(_saga())
    assert [(r.name, r.state) for r in found.first] == [
        ("Horst", advance.BROKEN),
        ("Corvinus", advance.ASKED),
    ]
    assert _names(found.planned) == ["Murion"]
    assert _names(found.given) == ["Tandaline"]


def test_each_row_says_what_the_season_does_for_them():
    found = seasons.advance_list(_saga())
    horst, corvinus = found.first
    assert horst.words.startswith("Read")
    assert horst.words.endswith("Choose the book to study.")
    assert corvinus.words == "Work / Exposure in Magic Theory"
    assert found.planned[0].words.startswith("Work / Exposure: Magic Theory")
    assert found.given[0].words == "Work / Exposure in Magic Theory"


def test_no_one_in_creation_is_listed():
    found = seasons.advance_list(_saga())
    everyone = [*found.first, *found.planned, *found.given]
    assert "Günther" not in _names(tuple(everyone))


def _played(saga: Saga) -> advance_forms.Played:
    """Advance a season, every question answered as it stands (the
    unplanned take the saga's default; a broken plan is left)."""
    step = advance_forms.play_season(saga, rng=lambda: random.Random(1))
    while isinstance(step, Form):
        values = {f.key: f.value for f in step.fields() if f.kind != "info"}
        step = step.apply(values)
    assert isinstance(step, advance_forms.Played)
    return step


def test_the_list_is_what_advancing_then_does():
    saga = _saga()
    found = seasons.advance_list(saga)
    moved = {r.character_id for r in (*found.planned, *found.given)}
    moved |= {r.character_id for r in found.first if r.state == advance.ASKED}
    played = _played(saga)
    assert {c.id for c in played.advanced.applied} == moved
    # Horst's plan can't be carried out, so the season leaves him be.
    assert "ho" not in moved


def test_a_saga_with_no_covenant_lists_its_people_all_the_same():
    saga = _saga()
    assert saga.covenants == []
    found = seasons.advance_list(saga)
    assert len(found.first) + len(found.planned) + len(found.given) == 4
