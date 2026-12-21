"""Run the tests for a slice of work: the fast tier plus the screen tests
of the area the working tree touches.

    uv run python tools/slice_tests.py [--dry-run] [pytest args...]

The fast tier is every test file that isn't a screen test (tiers.py says
which are). Screen tests (Qt) are most of the suite's time, so a slice
runs only those that match what changed since the last commit (tracked
and untracked files):

* a changed test file runs itself;
* a changed source or help file runs the screen tests whose file names
  share a word with its own name, or the name of the folder it is in;
* `AREA_TESTS` adds the tests a cross-cutting file needs whatever its name
  says;
* a change to what every test stands on (`EVERYTHING`) runs every screen test.

The run takes a slice's share of the cores (runner_turns.SLICE_WORKERS),
never `-n auto`.
"""

from __future__ import annotations

import itertools
import subprocess
import sys
from pathlib import Path

import runner_turns
from tiers import is_screen_test_file, test_files

ROOT = Path(__file__).resolve().parent.parent

# Words too common in file names to say which area a file belongs to.
GENERIC_WORDS = {
    "ars",
    "magica",
    "manager",
    "test",
    "tests",
    "screens",
    "screen",
    "sheet",
    "sheets",
    "forms",
    "form",
    "gui",
    "edit",
    "base",
    "init",
    "app",
    "text",
    "widgets",
    "workspace",
    "help",
    "md",
    "py",
}

# Files every screen test depends on.
EVERYTHING = {
    "tests/conftest.py",
    "tools/tiers.py",
    "uv.lock",
}

# Files whose effects reach well past their name, and the screen tests
# that check them. Keys are paths relative to the repo, or a folder ending
# in "/" for everything under it.
AREA_TESTS: dict[str, tuple[str, ...]] = {}


def changed_files() -> list[str]:
    def git(*args: str) -> list[str]:
        out = subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout
        return [line for line in out.splitlines() if line]

    return sorted(
        set(git("diff", "--name-only", "HEAD"))
        | set(git("ls-files", "--others", "--exclude-standard"))
    )


def _words(name: str) -> set[str]:
    return {w for w in name.lower().replace("-", "_").split("_") if w} - GENERIC_WORDS


def _area_words(path: str) -> set[str]:
    parts = Path(path).with_suffix("").parts
    words = _words(parts[-1])
    # A source folder names an area (gui/...); a folder under tests/ only
    # groups test files, so its name picks nothing.
    if len(parts) > 1 and parts[0] != "tests":
        words |= _words(parts[-2])
    return words


def screen_tests_for(changed: list[str]) -> list[Path]:
    screens = [p for p in test_files() if is_screen_test_file(p)]
    if EVERYTHING.intersection(changed):
        return screens
    # AREA_TESTS names test files at the top of tests/.
    by_name = {p.name: p for p in screens if p.parent.name == "tests"}
    by_path = {p.relative_to(ROOT).as_posix(): p for p in screens}
    chosen: set[Path] = set()
    for path in changed:
        if path in by_path:
            chosen.add(by_path[path])
            continue
        for key, tests in AREA_TESTS.items():
            if path == key or (key.endswith("/") and path.startswith(key)):
                chosen.update(by_name[t] for t in tests if t in by_name)
        if path.startswith(("ars_magica_manager/", "tests/")):
            words = _area_words(path)
            chosen.update(p for p in screens if words & _words(p.stem))
    return sorted(chosen)


def _own_workers(extra: list[str]) -> bool:
    """Whether `extra` says how to spread the run itself: a worker count
    (`-n 3`, `-n3`, `--numprocesses=3`) or no workers (`-p no:xdist`)."""
    return any(
        arg.startswith(("-n", "--numprocesses"))
        or arg == "-pno:xdist"
        or (arg, after) == ("-p", "no:xdist")
        for arg, after in itertools.pairwise([*extra, ""])
    )


def pytest_command(extra: list[str], files: list[str]) -> list[str]:
    """The slice's pytest run: on a slice's share of the cores
    (runner_turns.SLICE_WORKERS), unless `extra` says how to spread it."""
    spread = (
        [] if _own_workers(extra) else runner_turns.parallel(runner_turns.SLICE_WORKERS)
    )
    return [sys.executable, "-m", "pytest", "-q", *spread, *extra, *files]


def main(argv: list[str]) -> int:
    dry_run = "--dry-run" in argv
    extra = [a for a in argv if a != "--dry-run"]
    changed = changed_files()
    fast = [p for p in test_files() if not is_screen_test_file(p)]
    screens = screen_tests_for(changed)
    print(f"{len(changed)} changed files; fast tier: {len(fast)} test files")
    print(f"screen tests for this slice ({len(screens)}):")
    for p in screens:
        print(f"  {p.relative_to(ROOT).as_posix()}")
    command = pytest_command(extra, [str(p.relative_to(ROOT)) for p in fast + screens])
    if dry_run:
        return 0
    return subprocess.run(command, cwd=ROOT, check=False).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
