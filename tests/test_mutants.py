"""The mutation run (tools/mutants.py): which small changes it makes to a
rule's code, and how it sorts what the tests did with each. The runs of
pytest are faked; nothing here mutates the app's own modules."""

from __future__ import annotations

import importlib
import io
import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path

import mutant_hook
import mutants
import mutants_known
import pytest

from ars_magica_manager.rules import rounding

SAMPLE = '''
"""A rule module."""

import math

from . import options
from .rounding import round_down

#: A plain table: its rows are left to the cited cases that state them.
EASE = ((0, "Trivial"), (3, "Simple"))
#: The order of a total's stages.
STAGES = (first, second, third)


def total(score: int, saga: object | None = None, bonus: int = 1) -> int:
    """The total."""
    if score >= 3 and options.is_on(saga, "simple"):
        return score + 2
    label = f"{score if score > 9 else 0} points"
    return max(round_down(score / 2), math.ceil(score * 1.5), bonus)


class Roll:
    WEIGHT = 4

    def doubled(self, die: int) -> int:
        return die * 2 if not die == 1 else die
'''


def _changes(source: str = SAMPLE) -> list[str]:
    return [site.key for site in mutants.sites(source)]


def test_a_threshold_moves_to_its_neighbour():
    assert "total: score >= 3 -> score > 3" in _changes()


def test_a_formula_changes_its_operator_and_its_numbers():
    changes = _changes()
    assert "total: score + 2 -> score - 2" in changes
    assert "total: score + 2 -> score + 3" in changes
    assert "total: score / 2 -> score * 2" in changes


def test_a_default_that_states_a_rule_changes_too():
    assert "total: bonus = 1 -> bonus = 2" in _changes()


def test_rounding_turns_the_other_way():
    changes = _changes()
    assert "total: round_down(score / 2) -> math.ceil(score / 2)" in changes
    assert "total: math.ceil(score * 1.5) -> math.floor(score * 1.5)" in changes


TRUNCATING = """
def whole(total: float, text: str, hits: int, people: int) -> int:
    int(total // people)
    int(total > hits)
    int("42")
    return int(total) + int(text, 16) + int(text, base=2)
"""


def test_a_truncation_rounds_down_and_up_instead():
    changes = _changes(TRUNCATING)
    assert "whole: int(total) -> math.floor(total)" in changes
    assert "whole: int(total) -> math.ceil(total)" in changes


def test_parsing_a_base_or_truncating_a_whole_value_is_left_alone():
    truncated = [c for c in _changes(TRUNCATING) if "-> math." in c]
    assert [c.partition(" -> ")[0] for c in truncated] == ["whole: int(total)"] * 2


def test_a_truncated_float_literal_is_changed_and_a_starred_call_is_not():
    source = "def f(pair: tuple) -> int:\n    return int(3.5) + int(*pair)\n"
    changes = _changes(source)
    assert "f: int(3.5) -> math.ceil(3.5)" in changes
    assert not any("math.ceil(*pair)" in change for change in changes)


@pytest.mark.parametrize(
    ("way", "given", "made"), [("floor", -2.5, -3), ("ceil", 2.5, 3)]
)
def test_a_changed_truncation_rounds_that_way_and_no_longer_parses_text(
    way: str,
    given: float,
    made: int,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    source = "def half(x):\n    return int(x)\n"
    change = f"half: int(x) -> math.{way}(x)"
    changed = _half_with(change, tmp_path, monkeypatch, source)
    assert changed(given) == made
    with pytest.raises(TypeError):
        changed("42")


def test_a_cap_becomes_a_floor():
    assert any(
        change.startswith("total: max(") and "-> min(" in change
        for change in _changes()
    )


def test_a_condition_and_a_book_gate_are_each_turned_round():
    changes = _changes()
    assert (
        "total: options.is_on(saga, 'simple') -> not options.is_on(saga, 'simple')"
        in (changes)
    )
    assert any(
        change.startswith("total: score >= 3 and") and " or " in change
        for change in changes
    )
    assert any("-> not (score >= 3 and" in change for change in changes)


def test_the_order_of_stages_is_swapped_pairwise():
    changes = _changes()
    assert "<module>: (first, second, third) -> (second, first, third)" in changes
    assert "<module>: (first, second, third) -> (first, third, second)" in changes


def test_a_method_is_named_with_its_class():
    changes = _changes()
    assert "Roll.doubled: not die == 1 -> die == 1" in changes
    assert "Roll.doubled: die * 2 -> die / 2" in changes


MORE = """
def share(total: int, people: int, chance: float) -> int:
    if isinstance(total, (int, float)):
        while True:
            return total // people + round(chance, 2)
    return 0


def outer(score: int) -> int:
    if score:
        def inner(n: int) -> int:
            return n + 1
        return inner(score)
    return 0


class Outer:
    class Inner:
        def m(self) -> int:
            return 1 + 1
"""


def test_floor_division_rounds_up_instead():
    assert "share: total // people -> -(-total // people)" in _changes(MORE)


def test_a_rounding_to_places_is_left_alone():
    assert not any("-> math." in change for change in _changes(MORE))


def test_the_types_isinstance_accepts_are_not_an_order():
    assert not any("(int, float) ->" in change for change in _changes(MORE))


def test_a_flag_in_a_loops_test_is_shown_alone():
    assert "share: True -> False" in _changes(MORE)


def test_a_function_defined_in_a_block_is_changed_too():
    assert "outer.inner: n + 1 -> n - 1" in _changes(MORE)


def test_a_nested_class_is_named_with_its_outer_class():
    assert "Outer.Inner.m: 1 + 1 -> 1 - 1" in _changes(MORE)


def test_every_rounding_helper_turns_the_other_way():
    helpers = {
        name
        for name, value in vars(rounding).items()
        if name.startswith("round_") and callable(value)
    }
    assert helpers <= set(mutants.ROUNDINGS)


def test_plain_table_rows_text_and_annotations_are_left_alone():
    touched = " ".join(_changes())
    for untouched in ("Trivial", "EASE", "(0,", "WEIGHT", "points", "| None", "9"):
        assert untouched not in touched


HALF = """
from __future__ import annotations

from math import floor


def half(score: float) -> int:
    return floor(score / 2)
"""


def _half_with(
    change: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    source: str = HALF,
) -> Callable[[object], int]:
    """`half` from `source`, imported through the hook with `change` made."""
    (tmp_path / "sample_rule.py").write_text(source, encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    keys = [site.key for site in mutants.sites(source)]
    finder = mutant_hook.Finder("sample_rule", keys.index(change))
    monkeypatch.setattr(sys, "meta_path", [finder, *sys.meta_path])
    sys.modules.pop("sample_rule", None)
    try:
        return importlib.import_module("sample_rule").half
    finally:
        sys.modules.pop("sample_rule", None)


def test_the_hook_imports_a_module_with_one_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    half = _half_with("half: score / 2 -> score * 2", tmp_path, monkeypatch)
    assert half(5) == 10


def test_a_changed_rounding_is_imported_for_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    change = "half: floor(score / 2) -> math.ceil(score / 2)"
    assert _half_with(change, tmp_path, monkeypatch)(5) == 3


def _site(where: str = "half", was: str = "a", now: str = "b") -> mutants.Site:
    return mutants.Site(where, mutants.FORMULA, was, now, 1)


def _verdicts(book: str, existing: str):
    """A fake test run: what the book tests and the older tests did."""
    asked: list[str] = []

    def run(tests: list[str]) -> str:
        tier = "book" if tests == ["book"] else "existing"
        asked.append(tier)
        return book if tier == "book" else existing

    return run, asked


def test_a_book_test_that_catches_a_mutant_is_enough():
    run, asked = _verdicts(mutants.CAUGHT, mutants.MISSED)
    assert mutants.try_mutant(run, ["book"], ["older"]) == mutants.BY_BOOK
    assert asked == ["book"]


def test_a_mutant_only_an_older_test_catches_says_a_book_test_is_missing():
    run, _ = _verdicts(mutants.MISSED, mutants.CAUGHT)
    assert mutants.try_mutant(run, ["book"], ["older"]) == mutants.BY_EXISTING


def test_a_mutant_that_never_finishes_is_counted_apart():
    run, _ = _verdicts(mutants.HUNG, mutants.MISSED)
    assert mutants.try_mutant(run, ["book"], ["older"]) == mutants.TIMED_OUT


def test_a_mutant_no_test_catches_survives():
    run, _ = _verdicts(mutants.MISSED, mutants.MISSED)
    assert mutants.try_mutant(run, ["book"], ["older"]) == mutants.SURVIVED
    assert mutants.try_mutant(run, ["book"], []) == mutants.SURVIVED


def test_pytests_exit_says_whether_the_tests_caught_it():
    assert mutants.verdict(0) == mutants.MISSED
    assert mutants.verdict(1) == mutants.CAUGHT
    assert mutants.verdict(2) == mutants.CAUGHT


def test_a_mutant_that_breaks_the_test_setup_is_caught():
    assert mutants.verdict(pytest.ExitCode.INTERNAL_ERROR) == mutants.CAUGHT
    assert mutants.verdict(pytest.ExitCode.USAGE_ERROR) == mutants.CAUGHT


def test_a_run_that_found_no_tests_stops_rather_than_counting_a_kill():
    with pytest.raises(mutants.BrokenRun):
        mutants.verdict(pytest.ExitCode.NO_TESTS_COLLECTED)


def _outcome(result: str, where: str = "half") -> mutants.Outcome:
    return mutants.Outcome("rules/half.py", _site(where), result)


def test_a_survivor_not_on_the_known_list_fails_the_run():
    judged = mutants.judge([_outcome(mutants.SURVIVED)], {}, ["rules/half.py"])
    assert judged.unexplained == ["rules/half.py:half: a -> b"]
    assert not judged.passed


def test_a_listed_survivor_is_explained():
    known = {"rules/half.py:half: a -> b": (1, "no caller can see it")}
    judged = mutants.judge([_outcome(mutants.SURVIVED)], known, ["rules/half.py"])
    assert judged.passed


def test_the_known_list_only_shrinks():
    known = {"rules/half.py:half: a -> b": (1, "no caller can see it")}
    judged = mutants.judge([_outcome(mutants.BY_BOOK)], known, ["rules/half.py"])
    assert judged.stale == ["rules/half.py:half: a -> b"]
    assert not judged.passed


def test_a_listed_survivor_of_a_module_not_in_the_run_is_left_alone():
    known = {"rules/other.py:x: a -> b": (1, "no caller can see it")}
    assert mutants.judge([_outcome(mutants.BY_BOOK)], known, ["rules/half.py"]).passed


def test_one_only_an_older_test_catches_is_named_but_passes():
    judged = mutants.judge([_outcome(mutants.BY_EXISTING)], {}, ["rules/half.py"])
    assert judged.missing_book_tests == ["rules/half.py:half: a -> b"]
    assert judged.passed


def test_one_that_never_finished_is_named_but_passes():
    judged = mutants.judge([_outcome(mutants.TIMED_OUT)], {}, ["rules/half.py"])
    line = _outcome(mutants.TIMED_OUT).site.line
    assert judged.never_finished == [f"rules/half.py:half: a -> b (line {line})"]
    assert judged.passed


RULE = "ars_magica_manager/rules/rounding.py"


class _Clock:
    """The run's clock, moved by hand: seconds since the run began."""

    def __init__(self) -> None:
        self.now = 0.0

    def monotonic(self) -> float:
        return self.now


@pytest.fixture
def faked_runs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Clock:
    """Every pytest run passes at once; the clock moves only when a test
    moves it. The computer's turn is this test's own."""
    monkeypatch.setattr(mutants.runner_turns, "LOCK", tmp_path / "runner.lock")
    monkeypatch.setattr(mutants.runner_turns, "RUNS_AT_ONCE", 1)
    monkeypatch.setattr(mutants, "TURN_EVERY", 0.05)
    clock = _Clock()
    monkeypatch.setattr(mutants, "time", clock)
    passing = subprocess.CompletedProcess[bytes]([], pytest.ExitCode.OK)
    monkeypatch.setattr(mutants.subprocess, "run", lambda *_a, **_k: passing)
    return clock


def test_the_time_limit_starts_once_the_run_holds_its_turn(
    faked_runs: _Clock,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """An hour waiting for another run's turn spends none of a one-minute
    limit: every mutant is still tried."""
    holding, release = threading.Event(), threading.Event()
    captured = sys.stdout

    class Heard(io.StringIO):
        def write(self, text: str) -> int:
            if text.startswith("wait"):
                faked_runs.now = 3600.0
                release.set()
            return captured.write(text)

    # The other run gives its turn back once this one says it waits.
    monkeypatch.setattr(sys, "stdout", Heard())

    def other_run() -> None:
        with mutants.runner_turns.turn("story_check --full", say=lambda _: None):
            holding.set()
            release.wait(30)

    other = threading.Thread(target=other_run)
    other.start()
    try:
        assert holding.wait(10)
        mutants.main([RULE, "--minutes", "1"])
    finally:
        release.set()
        other.join(10)
    out = capsys.readouterr().out
    assert "wait  every test-runner turn is taken" in out
    assert "not tried" not in out
    assert f"mutants  {len(mutants._module(RULE).sites)} made" in out


def test_a_run_past_its_time_limit_stops_saying_how_many_were_not_tried(
    faked_runs: _Clock,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    passing = subprocess.CompletedProcess[bytes]([], pytest.ExitCode.OK)

    def slow(*_a: object, **_k: object) -> subprocess.CompletedProcess[bytes]:
        faked_runs.now += 61.0
        return passing

    monkeypatch.setattr(mutants.subprocess, "run", slow)
    assert mutants.main([RULE, "--minutes", "1"]) == 1
    sites = len(mutants._module(RULE).sites)
    assert f"stopped at the 1 min limit: {sites} not tried" in capsys.readouterr().out


def test_a_modules_older_tests_are_those_that_import_it(tmp_path: Path):
    (tmp_path / "rules_books").mkdir()
    files = {
        "test_one.py": "from ars_magica_manager.rules import dice, scores\n",
        "test_two.py": "from ars_magica_manager.rules.dice import roll\n",
        "test_three.py": "import ars_magica_manager.rules.dice as d\n",
        "test_other.py": "from ars_magica_manager.rules import dicey\n",
        "test_gui_roll.py": (
            "from PySide6 import QtWidgets\nfrom ars_magica_manager.rules import dice\n"
        ),
        "rules_books/test_book.py": "from ars_magica_manager.rules import dice\n",
    }
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    older = mutants.older_tests("ars_magica_manager.rules.dice", tmp_path)
    assert [p.name for p in older] == ["test_one.py", "test_three.py", "test_two.py"]


def test_the_book_tests_that_import_a_module_run_first_and_none_is_left_out(
    tmp_path: Path,
):
    (tmp_path / "deeper").mkdir()
    files = {
        "test_one.py": "from ars_magica_manager.rules import casting\n",
        "test_two.py": "from ars_magica_manager.rules import dice\n",
        "deeper/test_three.py": "from ars_magica_manager.rules.dice import roll\n",
        "cases.py": "from ars_magica_manager.rules import dice\n",
    }
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    found = mutants.book_tests("ars_magica_manager.rules.dice", tmp_path)
    assert [p.name for p in found] == ["test_three.py", "test_two.py", "test_one.py"]


def test_no_book_tests_stops_the_run_rather_than_running_every_test(tmp_path: Path):
    with pytest.raises(mutants.BrokenRun):
        mutants.book_tests("ars_magica_manager.rules.dice", tmp_path)


def test_a_test_file_is_parsed_once_however_many_modules_are_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    (tmp_path / "test_one.py").write_text("import os\n", encoding="utf-8")
    parsed: list[str] = []
    parse = mutants.ast.parse
    monkeypatch.setattr(
        mutants.ast,
        "parse",
        lambda text, *args, **kwargs: (
            parsed.append(text) or parse(text, *args, **kwargs)
        ),
    )
    for name in ("a", "b"):
        mutants.book_tests(name, tmp_path)
        mutants.older_tests(name, tmp_path)
    assert len(parsed) == 1


def test_a_module_path_names_its_module():
    assert mutants.module_name("ars_magica_manager/rules/dice.py") == (
        "ars_magica_manager.rules.dice"
    )


#: How many harmless survivors each module may have: a count may fall,
#: never rise. A family's first run adds its module's pin.
KNOWN_PINS = {
    "rules/aging.py": 11,
    "rules/apothecary.py": 4,
    "rules/body.py": 5,
    "rules/chirurgy.py": 1,
    "rules/complexion.py": 1,
    "rules/derived.py": 11,
    "rules/dice.py": 2,
    "rules/disease.py": 2,
    "rules/fatigue.py": 3,
    "rules/harm.py": 5,
    "rules/living.py": 2,
    "rules/realm_warping.py": 1,
    "rules/recovery.py": 4,
    "rules/rounding.py": 2,
    "rules/stages.py": 1,
    "rules/warping.py": 7,
    "rules/xp.py": 1,
}


def test_no_module_gains_a_harmless_survivor():
    counts: dict[str, int] = {}
    for key, (count, _) in mutants_known.KNOWN.items():
        module = key.partition(":")[0]
        counts[module] = counts.get(module, 0) + count
    assert set(counts) <= set(KNOWN_PINS)
    for module, count in counts.items():
        assert count <= KNOWN_PINS[module], module


def test_each_known_survivor_has_its_reason_and_names_a_module():
    root = mutants.ROOT / "ars_magica_manager"
    for key, (count, reason) in mutants_known.KNOWN.items():
        module, _, change = key.partition(":")
        assert count > 0 and reason, key
        assert (root / module).is_file(), key
        assert " -> " in change, key
