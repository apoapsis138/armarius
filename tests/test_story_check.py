"""story_check's test step (tools/story_check.py): each failure is rerun
alone by its exact id, and a flaky test fails the check as a real one does,
and the full suite's run prints its progress. The runs are faked; nothing
here starts pytest (one test runs a line of Python, to see a run heard
line by line)."""

import importlib.util
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import conftest
import pytest
import rerun_once
from rerun_fakes import FakeRuns
from rerun_once import FAILED_IDS_ENV, Failure, failures

TOOL = Path(__file__).resolve().parent.parent / "tools" / "story_check.py"
SPACED = "tests/test_dialog_contracts_magus.py::test_form_contract[add magus]"


@pytest.fixture
def check(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("story_check", TOOL)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    # A full run asks git about ROOT: never the repository this suite runs in.
    for name in [k for k in os.environ if k.startswith("GIT_")]:
        monkeypatch.delenv(name)
    monkeypatch.setattr(module, "FLAKY_LOG", tmp_path / ".pytest_cache" / "flaky.txt")
    monkeypatch.setattr(module, "RUNNING", tmp_path / "running")
    # The computer's turn, kept apart from the real one: this test may run
    # inside a story_check that holds it.
    monkeypatch.setattr(module.runner_turns, "LOCK", tmp_path / "runner.lock")
    # One full run at a time, so another holding its turn makes this one wait.
    monkeypatch.setattr(module.runner_turns, "RUNS_AT_ONCE", 1)
    return module


def test_the_full_suite_runs_on_a_full_runs_share_of_the_cores(check, monkeypatch):
    # Never `-n auto`: a full run takes its share (runner_turns), so two can
    # share the computer.
    runs = fake_runs(check, monkeypatch, {})
    assert check.main(["--full"]) == 0
    tests = runs.commands[0]
    assert tests[tests.index("-n") + 1] == str(check.runner_turns.FULL_WORKERS)
    assert "auto" not in tests


def test_a_slice_leaves_its_worker_count_to_slice_tests(check, monkeypatch):
    # slice_tests.py alone gives a slice its workers (test_slice_tests.py).
    runs = fake_runs(check, monkeypatch, {})
    assert check.main([]) == 0
    tests = runs.commands[0]
    assert "tools/slice_tests.py" in tests and "-n" not in tests


def fake_runs(check, monkeypatch, failed: dict[str, bool]) -> FakeRuns:
    """Fake every run story_check makes (rerun_fakes.FakeRuns)."""
    runs = FakeRuns(failed)
    monkeypatch.setattr(check, "run", runs)
    return runs


def test_all_green_passes(check, monkeypatch) -> None:
    fake_runs(check, monkeypatch, {})
    assert check.main([]) == 0
    assert not check.FLAKY_LOG.exists()


def test_a_slice_does_not_wait_for_the_full_runs(check, monkeypatch) -> None:
    """Every full-run turn is taken: a slice's tests still start at once."""
    fake_runs(check, monkeypatch, {})
    release = threading.Event()
    holding = threading.Event()

    def other_run() -> None:
        with check.runner_turns.turn("story_check --full in armarius-other"):
            holding.set()
            release.wait(10)

    holder = threading.Thread(target=other_run)
    holder.start()
    try:
        assert holding.wait(10)
        assert check.main([]) == 0
    finally:
        release.set()
        holder.join(10)


def test_the_full_suite_waits_for_a_turn(check, monkeypatch, capsys) -> None:
    """Every full-run turn is taken by other worktrees: the full suite
    starts only once one is given back."""
    runs = fake_runs(check, monkeypatch, {})
    started: list[float] = []
    monkeypatch.setattr(
        check, "run", lambda *a, **k: (started.append(1), runs(*a, **k))[1]
    )
    monkeypatch.setattr(check, "TURN_EVERY", 0.05)
    other = threading.Event()
    release = threading.Event()

    def other_run() -> None:
        with check.runner_turns.turn("story_check --full in armarius-other"):
            other.set()
            release.wait(10)

    holder = threading.Thread(target=other_run)
    holder.start()
    assert other.wait(10)
    result: list[int] = []
    checking = threading.Thread(target=lambda: result.append(check.main(["--full"])))
    checking.start()
    time.sleep(0.3)
    assert started == []
    release.set()
    holder.join(10)
    checking.join(30)
    assert result == [0] and started
    assert "armarius-other" in capsys.readouterr().out


def test_a_flaky_test_fails_the_check_and_is_logged(check, monkeypatch, capsys):
    fake_runs(check, monkeypatch, {"tests/test_a.py::test_b": False})
    assert check.main([]) == 1
    out = capsys.readouterr().out
    assert "FAIL  slice tests" in out
    assert "FLAKY tests/test_a.py::test_b (failed in the run, passed alone)" in out
    assert "a flaky test fails the check" in out
    assert check.FLAKY_LOG.read_text(encoding="utf-8").endswith(
        " tests/test_a.py::test_b\n"
    )


def test_a_real_failure_fails_with_why(check, monkeypatch) -> None:
    fake_runs(check, monkeypatch, {"tests/test_a.py::test_b": True})
    passed, said = check.tests_step(["pytest"], 10)
    assert not passed
    assert "FAILED tests/test_a.py::test_b\n      AssertionError: assert 1 == 2" in said
    assert "FLAKY" not in said


def test_an_id_with_spaces_and_brackets_is_rerun_whole(check, monkeypatch):
    runs = fake_runs(check, monkeypatch, {SPACED: False})
    passed, said = check.tests_step(["pytest"], 10)
    assert not passed and f"FLAKY {SPACED} " in said
    assert runs.reruns() == [SPACED]  # one argument, spaces and all


def test_the_run_notes_failed_ids_only_where_it_reports(tmp_path, monkeypatch):
    """tests/conftest.py writes each failure's phase and id, from xdist's
    controller (or a run without workers), never from a worker too; and
    rerun_once reads them back whole."""
    ids = tmp_path / "failed.txt"
    monkeypatch.setenv(FAILED_IDS_ENV, str(ids))
    monkeypatch.delenv("PYTEST_XDIST_WORKER", raising=False)
    report = SimpleNamespace
    conftest.pytest_runtest_logreport(report(failed=True, nodeid=SPACED, when="call"))
    conftest.pytest_runtest_logreport(report(failed=False, nodeid="x", when="call"))
    conftest.pytest_runtest_logreport(report(failed=True, nodeid="s", when="setup"))
    conftest.pytest_collectreport(report(failed=True, nodeid="tests/t.py"))
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw0")
    conftest.pytest_runtest_logreport(report(failed=True, nodeid="y", when="call"))
    assert failures(ids) == [
        Failure(SPACED, "call"),
        Failure("s", "setup"),
        Failure("tests/t.py", "collect"),
    ]


def test_progress_says_tests_done_and_time_so_far(check) -> None:
    """Each line names the latest count pytest printed and the time since
    the run started; before the first count, that the run is starting."""
    said: list[str] = []
    now = [100.0]
    progress = check.Progress(clock=lambda: now[0], say=said.append)
    now[0] = 130.0
    progress.tick()
    progress.heard("........  [  71/8700]\n")
    progress.heard("bringing up nodes...\n")  # no count: the last one stands
    progress.heard("........  [1200/8700]\n")
    now[0] = 190.0
    progress.tick()
    now[0] = 3700.0
    progress.tick()
    assert said == [
        "tests  starting, 30 s",
        "tests  1200/8700 done, 1 m 30 s",
        "tests  1200/8700 done, 60 m 0 s",
    ]


def test_a_long_full_run_prints_its_progress(check, monkeypatch) -> None:
    """The full suite's run is heard line by line, and a progress line is
    printed every PROGRESS_EVERY seconds while it runs."""
    counted = threading.Event()
    lines: list[str] = []

    def say(line: str) -> None:
        lines.append(line)
        # Again and again, not once: a tick before the count says "starting".
        if sum("4/8 done" in said for said in lines) >= 2:
            counted.set()

    monkeypatch.setattr(check, "_say", say)
    monkeypatch.setattr(check, "PROGRESS_EVERY", 0.01)

    def long_run(command, limit=None, env=None, hear=None):
        assert hear is not None
        assert env is not None and env["PYTHONUNBUFFERED"] == "1"
        hear("....  [  4/8]\n")
        assert counted.wait(10)
        return 0, "8 passed"

    monkeypatch.setattr(check, "run", long_run)
    passed, said = check.tests_step(["pytest"], 10, watched=True)
    assert passed and said == "8 passed"
    assert lines[-1].startswith("tests  4/8 done, ")


def test_a_note_gone_before_it_is_read_is_a_finished_test(
    check: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A worker that finishes between the notes being listed and read takes
    its note with it: that test is no longer running, and the others are
    still named."""
    alive = tmp_path / "gw0.txt"
    alive.write_text("tests/test_a.py::test_slow\n", encoding="utf-8")
    gone = tmp_path / "gw1.txt"
    listed = SimpleNamespace(is_dir=lambda: True, glob=lambda _: [alive, gone])
    monkeypatch.setattr(check, "RUNNING", listed)
    assert check.still_running() == ["tests/test_a.py::test_slow"]


class _Rewritten:
    """A note its worker has open as it is read (Windows: WinError 32)."""

    def read_text(self, encoding: str) -> str:
        raise PermissionError(32, "being used by another process")


def test_a_note_being_rewritten_as_it_is_read_leaves_the_others(
    check: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    alive = tmp_path / "gw0.txt"
    alive.write_text("tests/test_a.py::test_slow\n", encoding="utf-8")
    listed = SimpleNamespace(is_dir=lambda: True, glob=lambda _: [alive, _Rewritten()])
    monkeypatch.setattr(check, "RUNNING", listed)
    assert check.still_running() == ["tests/test_a.py::test_slow"]


def test_a_short_run_prints_no_progress(check, monkeypatch, capsys) -> None:
    """A run over before the first PROGRESS_EVERY prints no progress line."""
    monkeypatch.setattr(check, "PROGRESS_EVERY", 3600.0)
    fake_runs(check, monkeypatch, {})
    assert check.main(["--full"]) == 0
    assert "tests  " not in capsys.readouterr().out


def test_a_watched_run_goes_through_the_runner_it_is_given(check) -> None:
    """The watched suite run uses the injected runner, as the rest do."""
    runs = FakeRuns({})
    assert check.WatchedRerun(runs).check(["pytest"], 10) == (True, "5 passed")
    assert runs.listened == [True]


def test_the_full_suite_prints_its_count_and_a_slice_is_not_watched(
    check, monkeypatch
) -> None:
    """pytest's count style puts "[done/total]" at each line's end, which
    the progress lines read; a slice's run (slice_tests.py) is not heard."""
    runs = fake_runs(check, monkeypatch, {})
    assert check.main(["--full"]) == 0
    assert "console_output_style=count" in runs.commands[0]
    assert runs.listened == [True]
    runs.commands.clear()
    runs.listened.clear()
    assert check.main([]) == 0
    assert runs.listened == [False]


def test_a_heard_run_gives_each_line_and_all_its_output(tmp_path) -> None:
    """rerun_once.run hands each line to `hear` as it comes, and still
    returns the whole output, and still stops a run at its limit."""
    heard: list[str] = []
    code, output = rerun_once.run(
        [sys.executable, "-c", "print('one'); print('two')"], 30, None, heard.append
    )
    assert (code, output, heard) == (0, "one\ntwo\n", ["one\n", "two\n"])
    with pytest.raises(rerun_once.TimedOut):
        rerun_once.run(
            [sys.executable, "-c", "import time; print('x'); time.sleep(60)"],
            1,
            None,
            heard.append,
        )


def test_each_run_has_its_own_running_note(monkeypatch) -> None:
    """Two runs in one folder never share a note (on Windows the second
    couldn't replace or delete the first's while it was open)."""
    monkeypatch.delenv("PYTEST_XDIST_WORKER", raising=False)
    assert conftest._running_file().name == f"main-{os.getpid()}.txt"


def _git(where: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(where), "-c", "core.hooksPath=", *args],
        capture_output=True,
        text=True,
        check=True,
        env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
    ).stdout.strip()


@pytest.fixture
def committed(check: SimpleNamespace, tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.name", "Tester")
    _git(tmp_path, "config", "user.email", "tester@example.invalid")
    (tmp_path / ".gitignore").write_text("*\n", encoding="utf-8")
    _git(tmp_path, "add", "-f", ".gitignore")
    _git(tmp_path, "commit", "-q", "-m", "Start")
    return tmp_path


def _stamped(check: SimpleNamespace, where: Path) -> list[str]:
    folder = where / ".git" / check.PASSED_COMMITS_DIR
    return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []


def test_a_passing_full_run_records_its_commit(
    check: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, committed: Path
) -> None:
    fake_runs(check, monkeypatch, {})
    assert check.main(["--full"]) == 0
    assert _stamped(check, committed) == [_git(committed, "rev-parse", "HEAD")]


def test_a_failing_full_run_records_nothing(
    check: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, committed: Path
) -> None:
    fake_runs(check, monkeypatch, {"tests/test_a.py::test_x": True})
    assert check.main(["--full"]) == 1
    assert _stamped(check, committed) == []


def test_a_slice_records_nothing(
    check: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, committed: Path
) -> None:
    fake_runs(check, monkeypatch, {})
    assert check.main([]) == 0
    assert _stamped(check, committed) == []


def test_uncommitted_work_is_not_recorded(
    check: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    committed: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (committed / ".gitignore").write_text("*\n# more\n", encoding="utf-8")
    fake_runs(check, monkeypatch, {})
    assert check.main(["--full"]) == 0
    assert _stamped(check, committed) == []
    assert "commit" in capsys.readouterr().out


def test_an_untracked_file_does_not_stop_the_record(
    check: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, committed: Path
) -> None:
    (committed / ".gitignore").write_text("*\n!probe.png\n", encoding="utf-8")
    _git(committed, "commit", "-q", "-am", "Let probes show")
    (committed / "probe.png").write_bytes(b"")
    fake_runs(check, monkeypatch, {})
    assert check.main(["--full"]) == 0
    assert _stamped(check, committed) == [_git(committed, "rev-parse", "HEAD")]


def test_a_commit_made_during_the_run_is_not_recorded(
    check: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    committed: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    runs = fake_runs(check, monkeypatch, {})

    def run_then_commit(*args: Any, **kwargs: Any) -> tuple[int, str]:
        if not _git(committed, "log", "--oneline").count("\n"):
            _git(committed, "commit", "-q", "--allow-empty", "-m", "Untested")
        return runs(*args, **kwargs)

    monkeypatch.setattr(check, "run", run_then_commit)
    assert check.main(["--full"]) == 0
    assert _stamped(check, committed) == []
    out = capsys.readouterr().out
    assert "ok    not recorded" not in out and "not recorded" in out
