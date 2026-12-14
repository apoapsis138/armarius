"""Test runs on one computer share a worker budget (tools/runner_turns.py):
several worktrees may run checks at once, and runs that together ask for
more workers than there are cores stop at their limit and flake."""

import importlib.util
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parent.parent / "tools" / "runner_turns.py"


@pytest.fixture
def turns(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("runner_turns", TOOL)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "LOCK", tmp_path / "runner.lock")
    return module


def _hold(turns, what: str, release: threading.Event) -> threading.Thread:
    """A run in another thread holding a turn until `release` is set."""
    holding = threading.Event()

    def run() -> None:
        with turns.turn(what):
            holding.set()
            release.wait(10)

    thread = threading.Thread(target=run)
    thread.start()
    assert holding.wait(10)
    return thread


def test_two_full_runs_go_at_once_and_a_third_waits_saying_whose(turns) -> None:
    said: list[str] = []
    order: list[str] = []
    release = threading.Event()
    holders = [
        _hold(turns, "story_check --full in armarius-a", release),
        _hold(turns, "story_check --full in armarius-b", release),
    ]

    def third() -> None:
        with turns.turn(
            "story_check --full in armarius-c", every=0.05, say=said.append
        ):
            order.append("third in")

    waiter = threading.Thread(target=third)
    waiter.start()
    time.sleep(0.3)
    assert order == []  # both turns are taken: still waiting
    release.set()
    for thread in holders:
        thread.join(10)
    waiter.join(10)
    assert order == ["third in"]
    assert said and "armarius-a" in said[0] and "armarius-b" in said[0]


def test_one_run_at_a_time_when_the_computer_runs_one(turns, monkeypatch) -> None:
    monkeypatch.setattr(turns, "RUNS_AT_ONCE", 1)
    release = threading.Event()
    holder = _hold(turns, "story_check --full in armarius-a", release)
    order: list[str] = []

    def second() -> None:
        with turns.turn(
            "story_check --full in armarius-b", every=0.05, say=lambda _: None
        ):
            order.append("second in")

    waiter = threading.Thread(target=second)
    waiter.start()
    time.sleep(0.3)
    assert order == []
    release.set()
    holder.join(10)
    waiter.join(10)
    assert order == ["second in"]


@pytest.mark.parametrize(
    ("cores", "full", "slice_"),
    [
        (64, 12, 4),
        (32, 12, 4),
        (24, 12, 4),
        (16, 8, 4),
        (8, 4, 4),
        (4, 2, 2),
        (2, 1, 1),
        (1, 1, 1),
        (None, 1, 1),
    ],
)
def test_each_run_gets_its_share_of_the_cores(turns, cores, full, slice_) -> None:
    # Two full runs at once never ask for more workers than there are
    # cores, a full run never more than twelve, a slice never more than four
    # or a full run's share, and a run always has one.
    assert turns.full_workers(cores) == full
    assert turns.slice_workers(cores) == slice_


def test_the_worker_counts_are_the_ones_every_test_run_uses(turns) -> None:
    assert turns.FULL_WORKERS == turns.full_workers(os.process_cpu_count())
    assert turns.SLICE_WORKERS == turns.slice_workers(os.process_cpu_count())
    assert turns.parallel(3) == ["-n", "3", "--dist", "worksteal"]


def _lock_seen_from(cwd: Path, home: Path) -> str:
    """The lock path a story_check in `cwd` would use, in a process with its
    own temporary and home folders."""
    env = {
        **os.environ,
        **{name: str(home / "tmp") for name in ("TMP", "TEMP", "TMPDIR")},
        **{name: str(home) for name in ("HOME", "USERPROFILE", "LOCALAPPDATA")},
    }
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import importlib.util\n"
            f"spec = importlib.util.spec_from_file_location('t', {str(TOOL)!r})\n"
            "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\n"
            "print(m.LOCK)\n",
        ],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def test_every_process_shares_one_turn(tmp_path) -> None:
    # A process may set its own temporary and home folders: the turn must
    # still be the one this repo's worktrees share, kept in the git folder
    # they have in common.
    one, two = tmp_path / "process-a", tmp_path / "process-b"
    for folder in (one / "tmp", two / "tmp"):
        folder.mkdir(parents=True)
    seen = _lock_seen_from(one, one), _lock_seen_from(two, two)
    assert seen[0] == seen[1]
    common = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
        cwd=TOOL.parent,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert Path(seen[0]).parent == Path(common)


def test_a_free_runner_is_taken_at_once_and_given_back(turns) -> None:
    said: list[str] = []
    with turns.turn("one", say=said.append):
        pass
    with turns.turn("two", say=said.append):
        pass
    assert said == []


def test_a_run_that_died_holding_its_turn_frees_it(turns, monkeypatch) -> None:
    # One turn only, so the next run can't simply take another.
    monkeypatch.setattr(turns, "RUNS_AT_ONCE", 1)
    holder = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import importlib.util, sys, time\n"
            f"spec = importlib.util.spec_from_file_location('t', {str(TOOL)!r})\n"
            "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\n"
            f"m.LOCK = __import__('pathlib').Path({str(turns.LOCK)!r})\n"
            "m.RUNS_AT_ONCE = 1\n"
            "with m.turn('crashing run'):\n"
            "    print('in', flush=True)\n"
            "    time.sleep(60)\n",
        ],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert holder.stdout is not None
        assert holder.stdout.readline().strip() == "in"
    finally:
        holder.kill()
        holder.wait(10)
    done = threading.Event()

    def after() -> None:
        with turns.turn("next run", every=0.05, say=lambda _line: None):
            done.set()

    threading.Thread(target=after, daemon=True).start()
    assert done.wait(10)


@pytest.mark.parametrize(
    "args",
    [
        ["-n", "auto"],
        ["-nauto"],
        ["-n=auto"],
        ["--numprocesses", "logical"],
        ["--numprocesses=auto"],
    ],
)
def test_every_core_is_refused_on_a_shared_computer(turns, args: list[str]) -> None:
    said = turns.every_core_refusal(args, env={})
    assert said is not None
    assert f"-n {turns.SLICE_WORKERS}" in said
    assert f"-n {turns.FULL_WORKERS}" in said


@pytest.mark.parametrize("args", [["-n", "4"], ["-n12"], ["-k", "auto"], []])
def test_a_worker_count_is_not_refused(turns, args: list[str]) -> None:
    assert turns.every_core_refusal(args, env={}) is None


def test_ci_may_take_every_core(turns) -> None:
    assert turns.every_core_refusal(["-n", "auto"], env={"CI": "true"}) is None


def test_every_core_from_the_environment_is_refused(turns) -> None:
    env = {"PYTEST_ADDOPTS": "-q -n auto"}
    assert turns.every_core_refusal([], env=env) is not None


def test_a_later_count_overrides_every_core(turns) -> None:
    env = {"PYTEST_ADDOPTS": "-n auto"}
    assert turns.every_core_refusal(["-n", "4"], env=env) is None
