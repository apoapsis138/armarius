"""The checks after each slice of a story, in one call.

    uv run python tools/story_check.py          # a slice
    uv run python tools/story_check.py --full   # once per story

Runs `pytest -n 8 --dist worksteal`, ruff's import sorting (applied),
`ruff format`, `ruff check` and `pyright`. A `--full` run that passes on a
clean tree writes `<git-common-dir>/story-check-passed/<HEAD>`: the commit, then
pytest's summary line.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UV = ["uv", "run"]
PASSED_COMMITS_DIR = "story-check-passed"


def _run(command: list[str]) -> tuple[int, str]:
    result = subprocess.run(
        command,
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return result.returncode, result.stdout


def _git(*args: str) -> str | None:
    code, output = _run(["git", "-C", str(ROOT), *args])
    return output.strip() if code == 0 else None


def committed_head() -> str | None:
    """HEAD's commit, or None when tracked files differ from it."""
    status = _git("status", "--porcelain", "--untracked-files=no")
    head = _git("rev-parse", "HEAD")
    return head if status == "" and head else None


def record_pass(tested: str | None, summary: str) -> str:
    """Record `tested` and pytest's `summary` if the tree still holds it, or say why not."""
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
    (folder / tested).write_text(f"{tested}\n{summary}\n", encoding="utf-8")
    return f"ok    recorded {tested[:9]} as passing"


def main(argv: list[str]) -> int:
    full = "--full" in argv
    tested = committed_head() if full else None
    steps: list[tuple[str, list[str], int, bool]] = [
        (
            "pytest",
            [*UV, "python", "-m", "pytest", "-n", "8", "--dist", "worksteal", "-q"],
            1600,
            True,
        ),
        (
            "ruff sort imports",
            [*UV, "ruff", "check", "--select", "I", "--fix", "."],
            400,
            False,
        ),
        ("ruff format", [*UV, "ruff", "format", "."], 400, False),
        ("ruff check", [*UV, "ruff", "check", "."], 800, False),
        ("pyright", [*UV, "pyright"], 800, False),
    ]
    bad = 0
    summary = ""
    for name, command, keep, show_tail in steps:
        code, output = _run(command)
        if code == 0:
            tail = (
                output.strip().splitlines()[-1] if show_tail and output.strip() else ""
            )
            summary = tail or summary
            print(f"ok    {name}" + (f" ({tail})" if tail else ""))
        else:
            bad += 1
            print(f"FAIL  {name}\n{output.strip()[-keep:]}")
    if bad:
        return 1
    if full:
        print(record_pass(tested, summary))
    else:
        print("\nAll clear. Story done? Run it once with --full.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
