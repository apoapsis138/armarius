"""Test runs on this computer share its cores, two at a time.

Several checkouts of the repo (git worktrees) may be worked in on one PC
at once. Test runs that together ask for more workers than there are cores
compete for the CPU: a slice run stops at its limit behind tests that pass
in seconds alone, and the full suite flakes. So this module is the one
place that says how a run uses the computer:

- `RUNS_AT_ONCE` test runs may go at once, each holding one of the
  computer's turns (`turn`) while its tests run. Another run waits, saying
  whose turns they are, and goes on when one is free.
- Each run gets `WORKERS` pytest workers (`parallel()`), its share of the
  cores, so the runs at once never ask for more workers than there are
  cores. Never `-n auto`, which takes every core.

Lint, format and type checks don't wait. A turn is an operating-system lock
on a file in the repo's shared git folder (the main checkout's `.git`),
which every worktree has in common and no process's temporary or home
folder changes; a run that dies holding it frees it.

Only story_check's test runs take a turn. A single test run on its own
(`pytest -p no:xdist tests/<file>.py::<test>`) doesn't wait: several may
run side by side.
"""

from __future__ import annotations

import contextlib
import datetime
import json
import os
import subprocess
import sys
import time
from collections.abc import Callable, Generator, Sequence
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

#: How many test runs may use the computer at once.
RUNS_AT_ONCE = 2


def workers_per_run(cores: int | None, runs: int) -> int:
    """Each run's share of the cores: never more workers between the runs
    than there are cores, and always at least one."""
    return max(1, (cores or 1) // runs)


#: The pytest workers every test run on this computer uses.
WORKERS = workers_per_run(os.cpu_count(), RUNS_AT_ONCE)


def parallel(workers: int | None = None) -> list[str]:
    """The pytest options that spread a run over `workers` workers, a run's
    share of the cores (WORKERS) unless given."""
    return ["-n", str(WORKERS if workers is None else workers), "--dist", "worksteal"]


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
