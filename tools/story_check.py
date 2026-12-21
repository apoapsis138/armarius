"""The checks after each slice of a story, in one call.

    uv run python tools/story_check.py          # a slice
    uv run python tools/story_check.py --full   # once per story

Runs, in order: the tests (the slice's from `slice_tests.py`, or with
--full the whole suite), ruff's import sorting (applied), `ruff format`,
`ruff check` and `pyright`, and with --full last `boot_smoke.py` (the
desktop starts). Each
prints one line (ok, or the failing test names / the first lines of the
tool's output), and the exit code is nonzero if any failed.

A --full run that passes records the commit it tested, as an empty file
named for it in the git common dir's `story-check-passed` folder, when
nothing tracked was uncommitted from start to end and HEAD never moved.

The folder is marked busy while it runs (`folder_busy.py`), so another run
sharing it waits before a stash, pull, branch switch or reset. Its tests
run on their share of the cores (`runner_turns.py`): a slice on
SLICE_WORKERS at once, the full suite on FULL_WORKERS once it has one of
this computer's full-run turns, so runs from other worktrees don't swamp
the CPU; a wait for a turn doesn't count against the limits.

While the full suite runs, a line every PROGRESS_EVERY seconds says how
far it has got ("tests  1200/8700 done, 1 m 30 s", read from pytest's own
count at each line's end), so a slow run can be told from a stuck one.

A test run past its limit (FULL_LIMIT, SLICE_LIMIT) is stopped with
every worker it started, and said; the conftest also fails a test whose
window waits for an answer no test gives.

A test that fails in the parallel run is run again once, alone, by its
exact id (tools/rerun_once.py, shared with CI). One that then passes is
flaky: it is named, noted (with the date) in FLAKY_LOG, the list of flaky
tests to fix, and the check still fails, since a flaky test is a bug in
its waits (CONTRIBUTING.md, "Checks"). One that fails
again is real, and printed with why (its first `E ` line: a broken help
file or a failed assertion, in full).
"""

from __future__ import annotations

import contextlib
import datetime
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Generator
from pathlib import Path

import runner_turns
from folder_busy import marked
from rerun_once import (
    ROOT,
    Failure,
    Outcome,
    RerunOnce,
    failed_lines,
    run,
    summary,
)

UV = ["uv", "run"]
#: Where flaky tests are noted, one line each (pytest's own ignored cache).
FLAKY_LOG = ROOT / ".pytest_cache" / "flaky_tests.txt"


#: The longest a test run may take (seconds) before it is stopped, every
#: worker with it. On 12 workers the full suite takes about four and a half
#: minutes alone (up to about nine beside another full run); on four, a
#: slice (the fast tier is most of it) takes about four minutes alone.
FULL_LIMIT = 900
SLICE_LIMIT = 600
#: How often a run waiting for another's test-runner turn looks again
#: (seconds); the wait doesn't count against the limits.
TURN_EVERY = 5.0


#: Each pytest worker's test under way, written by tests/conftest.py.
RUNNING = ROOT / ".pytest_cache" / "running"


def still_running() -> list[str]:
    """The tests the workers were in when the run was stopped. A note gone
    before it is read is a worker that finished in between; one its worker
    has open (Windows) is left out, the others still named."""
    if not RUNNING.is_dir():
        return []
    found: list[str] = []
    for note in RUNNING.glob("*.txt"):
        try:
            found.append(note.read_text(encoding="utf-8").strip())
        except OSError:
            continue
    return sorted(found)


def stopped(limit: float) -> str:
    """What to say of a run stopped at its limit: the tests it was in. A
    test seen there again on a rerun is stuck; a long list of different
    ones means the run is simply too big for the limit (run the files in
    smaller groups)."""
    running = still_running()
    lines = [f"stopped after {limit:.0f} s, every test process with it."]
    if running:
        lines.append("Still running then:")
        lines += [f"  {test}" for test in running]
        lines.append(
            "Run those alone with -p no:xdist: one that hangs is stuck (a "
            "window waiting for an answer, a wait that never ends); if each "
            "passes, the slice is too big for the limit."
        )
    return "\n".join(lines)


#: How often a full run says how far its tests have got (seconds).
PROGRESS_EVERY = 30.0
#: The count pytest's `console_output_style=count` ends a line of results
#: with: "[ 1200/8700]".
COUNT = re.compile(r"\[\s*(\d+)/(\d+)\]\s*$")


def _say(line: str) -> None:
    print(line, flush=True)


def _took(seconds: float) -> str:
    """ "30 s", or "1 m 30 s" from a minute on."""
    minutes, seconds = divmod(int(seconds), 60)
    return f"{minutes} m {seconds} s" if minutes else f"{seconds} s"


class Progress:
    """How far a test run has got (an Observer of its output): `heard`
    takes each line pytest prints and keeps the latest count, and `tick`
    says it with the time so far. `ticking` ticks every PROGRESS_EVERY
    seconds while the run lasts, so a run over sooner says nothing, and a
    stuck one says the same count again and again."""

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        say: Callable[[str], None] | None = None,
    ) -> None:
        self.clock = clock
        self.say = say or _say
        self.started = clock()
        self.count = ""

    def heard(self, line: str) -> None:
        found = COUNT.search(line)
        if found:
            self.count = f"{found[1]}/{found[2]}"

    def tick(self) -> None:
        took = _took(self.clock() - self.started)
        where = f"{self.count} done" if self.count else "starting"
        self.say(f"tests  {where}, {took}")

    @contextlib.contextmanager
    def ticking(self) -> Generator[None]:
        done = threading.Event()

        def ticks() -> None:
            while not done.wait(PROGRESS_EVERY):
                self.tick()

        ticker = threading.Thread(target=ticks, daemon=True)
        ticker.start()
        try:
            yield
        finally:
            done.set()
            ticker.join()


class LocalRerun(RerunOnce):
    """On your machine: every failure is tried again, and a flaky test
    fails the check as a real one does."""

    python = (*UV, "python")

    def reruns(self, failure: Failure) -> bool:
        return True

    def stopped(self, limit: float | None) -> str:
        return stopped(limit or 0)

    def verdict(self, outcome: Outcome) -> tuple[bool, str]:
        flaky = [failure.nodeid for failure in outcome.flaky]
        if flaky:
            FLAKY_LOG.parent.mkdir(parents=True, exist_ok=True)
            today = datetime.datetime.now(datetime.UTC).date().isoformat()
            with FLAKY_LOG.open("a", encoding="utf-8") as log:
                log.writelines(f"{today} {test}\n" for test in flaky)
        lines = [f"FLAKY {test} (failed in the run, passed alone)" for test in flaky]
        lines += failed_lines(outcome)
        lines.append(summary(outcome.output))
        if flaky:
            lines.append(
                f"{len(flaky)} flaky: a flaky test fails the check; fix its waits "
                f"(the list to fix: {FLAKY_LOG.relative_to(ROOT).as_posix()})."
            )
        return not outcome.real and not flaky, "\n".join(lines)


class WatchedRerun(LocalRerun):
    """The full suite's run: as LocalRerun, and it prints its progress as
    it goes (Progress). The reruns alone, short, are not watched."""

    def run_suite(
        self, command: list[str], limit: float | None, env: dict[str, str]
    ) -> tuple[int, str]:
        progress = Progress()
        # Unbuffered, so each line of results comes as pytest prints it.
        env = {**env, "PYTHONUNBUFFERED": "1"}
        with progress.ticking():
            return self.runner(command, limit, env, progress.heard)


def tests_step(
    command: list[str], limit: float, watched: bool = False
) -> tuple[bool, str]:
    """Run the tests; rerun each failure alone. (passed, what to print).
    A watched run prints its progress every PROGRESS_EVERY seconds."""
    if RUNNING.is_dir():
        for leftover in RUNNING.glob("*.txt"):
            try:
                leftover.unlink(missing_ok=True)
            except OSError:  # another run's, still open
                pass

    def runner(
        command: list[str],
        limit: float | None,
        env: dict[str, str] | None,
        hear: Callable[[str], None] | None = None,
        /,
    ) -> tuple[int, str]:
        # `run` looked up now, so a test can stand in for it.
        return run(command, limit, env, hear)

    kind = WatchedRerun if watched else LocalRerun
    return kind(runner).check(command, limit)


PASSED_COMMITS_DIR = "story-check-passed"


def _git(*args: str) -> str | None:
    result = subprocess.run(
        ["git", "-C", str(ROOT), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else None


def committed_head() -> str | None:
    """HEAD's commit, or None when tracked files differ from it."""
    status = _git("status", "--porcelain", "--untracked-files=no")
    head = _git("rev-parse", "HEAD")
    return head if status == "" and head else None


def record_pass(tested: str | None) -> str:
    """Record `tested` as passing if the tree still holds it, or say why not."""
    common = _git("rev-parse", "--path-format=absolute", "--git-common-dir")
    if tested is None or not common:
        return (
            "note  not recorded: uncommitted changes when the run began;"
            " commit, then run --full again"
        )
    if committed_head() != tested:
        return (
            "note  not recorded: the commit or its files changed during the run;"
            " run --full again"
        )
    folder = Path(common) / PASSED_COMMITS_DIR
    folder.mkdir(exist_ok=True)
    (folder / tested).touch()
    return f"ok    recorded {tested[:9]} as passing"


def main(argv: list[str]) -> int:
    full = "--full" in argv
    tested = committed_head() if full else None
    bad = 0
    if full:
        # A full run waits for one of the computer's full-run turns
        # (runner_turns.py); the checks after it don't wait.
        spread = runner_turns.parallel(runner_turns.FULL_WORKERS)
        # Each line of results ends with "[done/total]" (Progress reads it).
        count_style = ["-o", "console_output_style=count"]
        tests = [*UV, "python", "-m", "pytest", "-q", *count_style, *spread]
        what = f"story_check --full in {ROOT.name}"
        with runner_turns.turn(what, every=TURN_EVERY):
            # The progress starts once the turn is had and the tests start.
            passed, said = tests_step(tests, FULL_LIMIT, watched=True)
    else:
        # A slice runs at once, beside any full run, on the few workers
        # slice_tests.py gives it (runner_turns.SLICE_WORKERS).
        tests = [*UV, "python", "tools/slice_tests.py"]
        passed, said = tests_step(tests, SLICE_LIMIT)
    label = "full suite" if full else "slice tests"
    if passed:
        print(f"ok    {label}" + (f"\n{said}" if full else ""))
    else:
        bad += 1
        print(f"FAIL  {label}\n{said}")
    tools = [
        # Sorting imports is ruff's one fix applied here: always safe, and
        # otherwise the commonest reason to run the checks twice.
        (
            "ruff sort imports",
            [*UV, "ruff", "check", "--select", "I", "--fix", "."],
            400,
        ),
        ("ruff format", [*UV, "ruff", "format", "."], 400),
        ("ruff check", [*UV, "ruff", "check", "."], 800),
        ("pyright", [*UV, "pyright"], 800),
    ]
    if full and (ROOT / "tools" / "boot_smoke.py").is_file():
        # The desktop starts, as a person would start it.
        tools.append(("boot", [*UV, "python", "tools/boot_smoke.py"], 1600))
    for name, command, keep in tools:
        code, output = run(command)
        if code == 0:
            print(f"ok    {name}")
        else:
            bad += 1
            print(f"FAIL  {name}\n{output.strip()[-keep:]}")
    if bad:
        return 1
    if not full:
        print("\nAll clear. Story done? Run it once with --full.")
    else:
        print(record_pass(tested))
        print(
            "\nAll clear. On commit, the version: MINOR if the story adds or "
            "changes what the app does, PATCH for a fix, code health, tests "
            "or docs; stories committed together take the largest."
        )
    return 0


if __name__ == "__main__":
    # The folder is marked busy for the whole run, so another run
    # sharing it waits before a stash or pull (folder_busy.py).
    with marked("story_check " + " ".join(sys.argv[1:] or ["(slice)"])):
        sys.exit(main(sys.argv[1:]))
