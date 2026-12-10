"""A character still In Creation has no seasons of play: advancing the saga
gives it no yearly update and no aging, and does not ask after its
season, until it is moved to In Play. Its years before play are counted
by creation itself (Later Life, DE p. 44)."""

from __future__ import annotations

import json
import random
from dataclasses import asdict

from ars_magica_manager import seasons, storage
from ars_magica_manager.models import (
    Ability,
    Character,
    CharacterType,
    GrogYear,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.rules.xp import ability_xp
from ars_magica_manager.seasons import advance

YEAR = 1220


def _person(key: str, kind: CharacterType, *, in_creation: bool) -> Character:
    person = Character(id=key, name=key.title(), type=kind, in_creation=in_creation)
    person.abilities = [Ability("Single Weapon", xp=ability_xp(3))]
    person.background.year_born = YEAR - 50  # old enough to roll for aging
    return person


def _saga(season: str = "Winter") -> Saga:
    saga = Saga(
        id="s",
        name="S",
        characters=[
            _person("hans", "grog", in_creation=True),
            _person("odo", "grog", in_creation=False),
            _person("bertram", "companion", in_creation=True),
            _person("tiberius", "magus", in_creation=True),
        ],
    )
    saga.current_year, saga.current_season = YEAR, season
    return saga


def _advance(saga: Saga) -> advance.Advanced:
    rng = random.Random(1)
    return advance.finish_season(saga, advance.resolve(saga, rng), {}, rng)


def _who(done: advance.Advanced, activity: str) -> set[str]:
    return {line.character_id for line in done.year_end if line.activity == activity}


def test_an_in_creation_grog_gets_no_yearly_update_but_one_in_play_does():
    saga = _saga()
    hans = saga.characters[0]
    done = _advance(saga)
    assert _who(done, "Yearly update") == {"odo"}
    assert not hans.diary
    assert hans.abilities[0].xp == ability_xp(3)


def test_no_one_in_creation_ages_at_the_years_end():
    done = _advance(_saga())
    assert _who(done, "Aging") == {"odo"}


def test_no_one_in_creation_is_asked_after_an_unplanned_season():
    saga = _saga("Spring")
    assert seasons.unplanned(saga) == []
    assert seasons.advance_list(saga).first == ()


def test_a_character_moved_to_in_play_before_winter_gets_the_update():
    saga = _saga("Autumn")
    _advance(saga)
    saga.characters[0].in_creation = False
    assert "hans" in _who(_advance(saga), "Yearly update")


def test_a_saved_and_reopened_saga_keeps_its_people_in_creation_waiting():
    saved = json.loads(json.dumps(asdict(_saga())))
    done = _advance(storage.saga_from_data(saved))
    assert _who(done, "Yearly update") == {"odo"}


def test_advance_season_leaves_out_who_waits_in_creation():
    found = seasons.advance_list(_saga("Spring"))
    listed = {r.name for r in (*found.first, *found.planned, *found.given)}
    assert not listed & {"Hans", "Bertram", "Tiberius"}


def test_an_in_creation_grogs_awards_are_cleared_with_the_year():
    saga = _saga()
    hans = saga.characters[0]
    hans.grog_year = GrogYear(story_awards=2, copying=1)
    _advance(saga)
    assert (hans.grog_year.story_awards, hans.grog_year.copying) == (0, 0)


def test_a_temporary_virtue_still_ends_while_in_creation():
    saga = _saga("Spring")
    hans = saga.characters[0]
    hans.virtues_flaws.append(
        VirtueFlawInstance(
            "vf_tough", temporary=True, ends_year=YEAR, ends_season="Spring"
        )
    )
    done = _advance(saga)
    assert any(
        line.character_id == "hans" and line.result == "ends" for line in done.year_end
    )


def test_an_in_creation_grogs_planning_tab_says_the_update_waits():
    saga = _saga()
    hans = saga.characters[0]
    hans.grog_year = GrogYear(vocational="Single Weapon")
    said = seasons.plan_text(saga, hans, "Click Plan.")
    assert "Hans is In Creation: the yearly update waits until In Play." in said
