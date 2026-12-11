"""Undo Last Season (undo_season.py): the saga put back to the backup
taken before the last advance, whole, one advance at a time."""

from __future__ import annotations

import json
import random

from ars_magica_manager import storage, undo_season
from ars_magica_manager.commands import Confirm, Form, Refuse, Then
from ars_magica_manager.forms import advance as advance_forms
from ars_magica_manager.models import Character, Saga


def _saga() -> Saga:
    saga = Saga(id="u", name="Undo")
    saga.characters.append(Character(id="mag1", name="Leandro", type="magus"))
    storage.save_saga(saga)
    return saga


def _advance(saga: Saga, season: str, year: int | None = None) -> None:
    """As Advance Season does: backed up, played (here only the date moves
    and Leandro's season leaves a mark), then the after-copy kept."""
    storage.backup_saga(saga)
    saga.current_season = season
    if year is not None:
        saga.current_year = year
    saga.characters[0].name = f"Leandro ({season})"
    storage.remember_after(saga)
    storage.save_saga(saga)


class _LeavingHost:
    """A host that leaves the undo to its own computer."""

    def undo_offer(self) -> undo_season.Undo | None:
        raise undo_season.LeftToHost

    def undo_season(self, now: str) -> str:
        raise undo_season.LeftToHost


def test_a_seat_is_told_when_the_host_leaves_the_undo_to_itself() -> None:
    undo_season.use_host(_LeavingHost())
    try:
        refused = undo_season.undo_command(_saga())
    finally:
        undo_season.use_host(None)
    assert refused == Refuse(undo_season.TITLE, undo_season.LEFT_TO_HOST)
    assert undo_season.LEFT_TO_HOST == (
        "Undo Last Season is left to the host's computer while another "
        "storyguide runs some of the saga's stories."
    )


class _LeavingMeanwhile(_LeavingHost):
    """A host that offered the undo, then left it to itself."""

    def undo_offer(self) -> undo_season.Undo | None:
        return undo_season.Undo(0, "Spring 1220", "Summer 1220", ())


def test_a_seat_is_told_when_the_undo_was_left_to_the_host_meanwhile() -> None:
    undo_season.use_host(_LeavingMeanwhile())
    try:
        asked = undo_season.undo_command(_saga())
    finally:
        undo_season.use_host(None)
    assert isinstance(asked, Confirm)
    assert asked.apply() == Refuse(undo_season.TITLE, undo_season.LEFT_TO_HOST)


def test_nothing_to_undo_before_any_advance() -> None:
    saga = _saga()
    assert undo_season.offer(saga) is None
    assert isinstance(undo_season.undo_command(saga), Refuse)


def test_an_advance_is_undone_whole_and_the_saga_as_it_was_is_kept() -> None:
    saga = _saga()
    _advance(saga, "Summer")
    saga.characters.append(Character(id="grog", name="Hob", type="grog"))
    found = undo_season.offer(saga)
    assert found is not None
    assert (found.back_to, found.now) == ("Spring 1220", "Summer 1220")
    assert found.lost == ("Hob",)  # changed since the advance, by name
    asked = undo_season.undo_command(saga)
    assert isinstance(asked, Confirm) and "Hob" in asked.question
    done = asked.apply()
    assert isinstance(done, undo_season.Undone)
    assert saga.current_season == "Spring" and saga.characters[0].name == "Leandro"
    assert [c.id for c in saga.characters] == ["mag1"]
    assert storage.undone_path("u").exists()
    assert undo_season.offer(saga) is None  # the one advance is used up


def test_one_advance_at_a_time_as_far_as_the_backups_go() -> None:
    saga = _saga()
    _advance(saga, "Summer")
    _advance(saga, "Autumn")
    first = undo_season.offer(saga)
    assert first is not None and first.back_to == "Summer 1220"
    undo_season.undo(saga, first)
    second = undo_season.offer(saga)
    assert second is not None and second.back_to == "Spring 1220"


def test_a_set_date_since_the_advance_means_nothing_to_undo() -> None:
    saga = _saga()
    _advance(saga, "Summer")
    saga.current_season = "Winter"  # Set Date
    assert undo_season.offer(saga) is None


def test_an_advance_cancelled_part_way_is_passed_over() -> None:
    saga = _saga()
    _advance(saga, "Summer")
    storage.backup_saga(saga)  # a second advance, cancelled before its end
    found = undo_season.offer(saga)
    assert found is not None and found.back_to == "Spring 1220"


def test_undoing_to_a_backup_with_an_unknown_word_says_what_was_reset() -> None:
    saga = _saga()
    _advance(saga, "Summer")
    path = storage.backup_path(saga.id)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["characters"][0]["type"] = "Archmage"
    path.write_text(json.dumps(data), encoding="utf-8")
    found = undo_season.offer(saga)
    assert found is not None
    done = undo_season.undo(saga, found)
    assert saga.characters[0].type == "magus"
    assert 'Leandro: type "Archmage" was reset to "magus".' in done.message


def test_advancing_through_several_seasons_undoes_the_last_only() -> None:
    saga = _saga()
    form = advance_forms.advance_season(
        saga, storage.backup_saga, lambda: random.Random(1)
    )
    step = form.apply({"through": "2", "roster": None})
    while not isinstance(step, advance_forms.Played):
        if isinstance(step, Then):
            storage.save_saga(saga)  # as the desktop keeps each season
            step = step.step
            continue
        assert isinstance(step, Form)
        step = step.apply({f.key: f.value for f in step.fields() if f.kind != "info"})
    storage.save_saga(saga)
    assert saga.current_season == "Autumn"
    found = undo_season.offer(saga)
    assert found is not None and found.back_to == "Summer 1220"


def test_a_downtime_run_undoes_as_one() -> None:
    saga = _saga()
    storage.backup_saga(saga)  # the run's one backup
    for season in ("Summer", "Autumn", "Winter"):
        saga.current_season = season
    storage.remember_after(saga)  # at the run's end
    found = undo_season.offer(saga)
    assert found is not None and found.back_to == "Spring 1220"
    undo_season.undo(saga, found)
    assert saga.current_season == "Spring"
