"""In Creation / In Play: the mode, the creation checks'
machinery, and the top-panel switch."""

from __future__ import annotations

import json

import pytest

from ars_magica_manager import creation, storage
from ars_magica_manager.models import Character, Covenant, Laboratory, Saga
from ars_magica_manager.rules import creation as rules
from ars_magica_manager.rules.creation_base import judged


def _saga() -> Saga:
    return Saga(
        id="test_saga",
        name="Saga",
        covenants=[Covenant(id="cov1", saga_id="test_saga", name="Keep")],
        characters=[
            Character(id="mag1", name="Leandro", type="magus", covenant_id="cov1")
        ],
        laboratories=[Laboratory(id="lab1", covenant_id="cov1", name="Tower")],
    )


@pytest.fixture
def failing_check(monkeypatch):
    """A must every character In Creation breaks."""

    def broken(saga, record):
        return [rules.Check("concept", "Has a concept", "warn", "none", "test")]

    for step in rules.CHARACTER_CHECKS:
        monkeypatch.setitem(rules.CHARACTER_CHECKS, step, [])
    monkeypatch.setitem(rules.CHARACTER_CHECKS, "concept", [broken])


def test_new_records_start_in_creation_and_old_saves_load_in_play():
    saga = Saga(id="s", name="S")
    covenant = creation.add_covenant(saga, "Keep")
    character = creation.add_character(saga, "Ann", "companion", covenant.id)
    lab = creation.add_laboratory(saga, "Tower", 0, covenant.id)
    assert covenant.in_creation and character.in_creation and lab.in_creation
    # An older save has no mode: it loads In Play.
    data = json.loads(storage.save_saga(saga).path.read_text(encoding="utf-8"))
    for key in ("covenants", "characters", "laboratories"):
        for record in data[key]:
            del record["in_creation"]
    loaded = Saga.from_dict(data)
    for record in (*loaded.covenants, *loaded.characters, *loaded.laboratories):
        assert not record.in_creation


def test_checks_run_only_in_creation(failing_check):
    saga = _saga()
    magus = saga.characters[0]
    assert rules.checks(saga, magus) == []
    magus.in_creation = True
    assert [c.label for c in rules.checks(saga, magus)] == ["Has a concept"]
    assert rules.checks(saga, magus, "characteristics") == []


def test_strict_rules_stop_a_broken_must_moving_to_play(failing_check):
    saga = _saga()
    magus = saga.characters[0]
    magus.in_creation = True
    assert rules.can_move_to_play(saga, magus)
    saga.rule_options["strict_creation"] = True
    assert not rules.can_move_to_play(saga, magus)


def test_steps_skip_what_a_record_does_not_go_through():
    saga = _saga()
    companion = Character(id="c", name="C", type="companion")
    magus_steps = [s.key for s in rules.steps_for(saga.characters[0])]
    assert "apprenticeship" in magus_steps and "gauntlet" in magus_steps
    assert "apprenticeship" not in [s.key for s in rules.steps_for(companion)]
    assert [s.key for s in rules.steps_for(saga.covenants[0])][-1] == "finish"


def _check(status: rules.Status) -> rules.Check:
    return rules.Check("concept", "x", status, "", "")


def test_summary_counts_with_the_marks_own_words():
    assert rules.summary([_check("pass")]) == "all checks pass"
    assert rules.summary([]) == "no checks yet"
    found = [_check("warn"), _check("todo"), _check("advice"), _check("pass")]
    assert rules.summary(found) == "1 rule broken, 1 not done yet, 1 advice"
    found = [_check("warn"), _check("warn"), _check("todo"), _check("todo")]
    assert rules.summary(found) == "2 rules broken, 2 not done yet"


def test_a_must_with_nothing_entered_is_not_done_yet():
    assert judged("concept", "x", False, "", "", todo=True).status == "todo"
    assert judged("concept", "x", False, "", "").status == "warn"
    assert judged("concept", "x", True, "", "", todo=True).status == "pass"


def test_a_step_reads_broken_before_not_done_yet_before_advice():
    assert rules.step_status([_check("advice"), _check("todo")]) == "todo"
    assert rules.step_status([_check("todo"), _check("warn")]) == "warn"


def test_strict_rules_stop_a_must_not_done_yet_moving_to_play(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unstarted(saga: Saga, record: rules.Record) -> list[rules.Check]:
        return [_check("todo")]

    for step in rules.CHARACTER_CHECKS:
        monkeypatch.setitem(rules.CHARACTER_CHECKS, step, [])
    monkeypatch.setitem(rules.CHARACTER_CHECKS, "concept", [unstarted])
    saga = _saga()
    magus = saga.characters[0]
    magus.in_creation = True
    assert rules.can_move_to_play(saga, magus)
    saga.rule_options["strict_creation"] = True
    assert not rules.can_move_to_play(saga, magus)
