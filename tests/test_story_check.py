"""`tools/story_check.py --full` records the commit it tested and pytest's summary."""

import subprocess
from pathlib import Path

import pytest

from tools import story_check


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def test_a_full_run_records_the_commit_and_the_summary_of_the_suite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _git(tmp_path, "init", "--quiet")
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    _git(tmp_path, "add", "a.txt")
    author = ["-c", "user.name=T", "-c", "user.email=t@example.invalid"]
    _git(tmp_path, *author, "commit", "--quiet", "--no-gpg-sign", "-m", "a")
    head = _git(tmp_path, "rev-parse", "HEAD")
    real_run = story_check._run

    def run(command: list[str]) -> tuple[int, str]:
        if command[0] == "git":
            return real_run(command)
        return 0, "....\n12 passed, 3 skipped in 1.50s\n" if "pytest" in command else ""

    monkeypatch.setattr(story_check, "ROOT", tmp_path)
    monkeypatch.setattr(story_check, "_run", run)

    record = tmp_path / ".git" / "story-check-passed" / head
    assert story_check.main([]) == 0
    assert not record.exists()
    assert story_check.main(["--full"]) == 0
    assert record.read_text(encoding="utf-8").splitlines() == [
        head,
        "12 passed, 3 skipped in 1.50s",
    ]
