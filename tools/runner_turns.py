"""Test runs on this computer share a worker budget.

Several checkouts of the repo (git worktrees) may be worked in on one PC
at once. Test runs that together ask for far more workers than there are
cores compete for the CPU: a slice run stops at its limit behind tests
that pass in seconds alone, and the full suite flakes. So this module is
the one place that says how a run uses the computer:

- A full-suite run gets `FULL_WORKERS` pytest workers (half the cores, at
  most FULL_CAP), and at most `RUNS_AT_ONCE` go at once, each holding one
  of the computer's turns (`turn`) while its tests run. Another waits,
  saying whose turns they are, and goes on when one is free.
- A slice run gets `SLICE_WORKERS` (at most SLICE_CAP) and takes no turn:
  slices run alongside the full runs and each other.
- Never `-n auto`, which takes every core.

A turn is an operating-system lock on a file in the repo's shared git
folder (the main checkout's `.git`), which every worktree has in common and
no process's temporary or home folder changes; a run that dies holding it
frees it. Lint, format and type checks don't wait, and nor does a single
test run on its own (`pytest -p no:xdist tests/<file>.py::<test>`).
"""

from __future__ import annotations

import contextlib
import datetime
import json
import os
import subprocess
import sys
import time
from collections.abc import Callable, Generator, Mapping, Sequence
from pathlib import Path
from typing import IO


def _shared_lock() -> Path:
    """The lock file in the git folder every worktree of this repo shares
    (`git rev-parse --git-common-dir`), which no process's environment
    changes; the home folder when there is no git checkout."""
    try:
        common = subprocess.run(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
            cwd=Path(__file__).resolve().parent,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except OSError, subprocess.CalledProcessError:
        return Path.home() / ".armarius-test-runner.lock"
    return Path(common) / "armarius-test-runner.lock"


#: The repo's first test-runner turn, shared by every worktree and process;
#: the others sit beside it (`_turn_locks`).
LOCK = _shared_lock()

#: How many full-suite runs may use the computer at once.
RUNS_AT_ONCE = 2
#: The most workers a full run takes, and a slice run.
FULL_CAP = 12
SLICE_CAP = 4


def full_workers(cores: int | None) -> int:
    """A full run's share of the cores: the full runs at once never ask for
    more workers than there are cores, a run never more than FULL_CAP, and
    always at least one."""
    return max(1, min(FULL_CAP, (cores or 1) // RUNS_AT_ONCE))


def slice_workers(cores: int | None) -> int:
    """A slice run's workers: SLICE_CAP, or a full run's share if smaller."""
    return min(SLICE_CAP, full_workers(cores))


#: The cores this process may use (its affinity), not every core in the box.
CORES = os.process_cpu_count()
#: The pytest workers of a full-suite run and of a slice run on this computer.
FULL_WORKERS = full_workers(CORES)
SLICE_WORKERS = slice_workers(CORES)


def parallel(workers: int) -> list[str]:
    """The pytest options that spread a run over `workers` workers."""
    return ["-n", str(workers), "--dist", "worksteal"]


#: xdist's words for "as many workers as there are cores".
_EVERY_CORE = ("auto", "logical")


def every_core_refusal(args: Sequence[str], env: Mapping[str, str]) -> str | None:
    """Why a pytest run with these command-line `args` may not start, or None.
    Only CI, which has a machine to itself, may take every core."""
    if env.get("CI"):
        return None
    given = [*env.get("PYTEST_ADDOPTS", "").split(), *args]
    workers = ""  # the last count wins, as it does in pytest
    for at, arg in enumerate(given):
        if arg in ("-n", "--numprocesses"):
            workers = given[at + 1] if at + 1 < len(given) else ""
        elif arg.startswith("--numprocesses="):
            workers = arg.partition("=")[2]
        elif arg.startswith("-n"):
            workers = arg[2:].removeprefix("=")
    if workers not in _EVERY_CORE:
        return None
    return (
        f"`-n {workers}` takes every core, which other runs on this computer"
        f" share: use `-n {SLICE_WORKERS}` for a slice or `-n {FULL_WORKERS}`"
        " for the full suite (tools/story_check.py does both)."
    )


def _turn_locks() -> list[Path]:
    """One lock file for each run at once: LOCK, then LOCK-2 and so on."""
    return [LOCK] + [
        LOCK.with_name(f"{LOCK.stem}-{n}{LOCK.suffix}")
        for n in range(2, RUNS_AT_ONCE + 1)
    ]


def _try_lock(handle: IO[bytes]) -> bool:
    """Take the lock on `handle` if it's free; whether it was taken."""
    try:
        if sys.platform == "win32":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _unlock(handle: IO[bytes]) -> None:
    if sys.platform == "win32":
        import msvcrt

        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _holder_file(lock: Path) -> Path:
    return lock.with_suffix(".json")


def holder() -> str:
    """Whose turns they are, as the runs holding them wrote it ("" if
    unknown)."""
    holders = []
    for lock in _turn_locks():
        try:
            found = json.loads(_holder_file(lock).read_text(encoding="utf-8"))
        except OSError, ValueError:
            continue
        holders.append(f"{found.get('what', '?')} since {found.get('started', '?')}")
    return "; ".join(holders)


def _take_a_turn(handles: Sequence[IO[bytes]]) -> int | None:
    """The index of the first free turn among `handles`, now held."""
    for at, handle in enumerate(handles):
        if _try_lock(handle):
            return at
    return None


@contextlib.contextmanager
def turn(
    what: str, *, every: float = 5.0, say: Callable[[str], None] = print
) -> Generator[None]:
    """Wait for one of this computer's test-runner turns, then hold it
    while the block runs. While waiting, `say` once whose turns they are."""
    locks = _turn_locks()
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.ExitStack() as files:
        handles = [files.enter_context(open(lock, "a+b")) for lock in locks]
        waited = False
        while (at := _take_a_turn(handles)) is None:
            if not waited:
                say(f"wait  every test-runner turn is taken: {holder() or 'unknown'}")
                waited = True
            time.sleep(every)
        mine = _holder_file(locks[at])
        started = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        mine.write_text(
            json.dumps({"what": what, "pid": os.getpid(), "started": started}),
            encoding="utf-8",
        )
        try:
            yield
        finally:
            mine.unlink(missing_ok=True)
            _unlock(handles[at])
