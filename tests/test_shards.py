"""`--shard=K/N` (tests/conftest.py): CI's split of the suite into N runs."""

import subprocess
import sys
from itertools import chain

from ast_kit import REPO

#: Three files, so the fourth of four shards is empty.
FILES = (
    "tests/test_gui_eval_seam.py",
    "tests/test_notice.py",
    "tests/test_version.py",
)


def _collect(*options: str) -> subprocess.CompletedProcess[str]:
    quiet = ("--collect-only", "-q", "-p", "no:xdist", "-p", "no:cacheprovider")
    return subprocess.run(
        [sys.executable, "-m", "pytest", *quiet, *options],
        cwd=REPO,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def _tests(*options: str) -> list[str]:
    result = _collect(*options)
    assert result.returncode in (0, 5), result.stdout + result.stderr
    return [line for line in result.stdout.splitlines() if "::" in line]


def test_the_shards_share_out_whole_files_and_miss_none():
    shards = [_tests(f"--shard={k}/4", *FILES) for k in range(1, 5)]
    assert sorted(chain(*shards)) == sorted(_tests(*FILES))
    files = [{test.split("::")[0] for test in shard} for shard in shards]
    assert sum(map(len, files)) == len(set().union(*files))
    assert FILES[0] in files[0], "the screen test files are dealt first"
    assert shards[3] == []


def test_a_shard_that_does_not_exist_is_refused():
    for value in ("0/4", "5/4", "1"):
        result = _collect(f"--shard={value}", FILES[-1])
        assert result.returncode == 4, value
        assert "K/N" in result.stderr, value
