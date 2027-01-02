"""`--shard=K/N` (tests/conftest.py): CI's split of the suite into N runs."""

import argparse
import json
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import conftest
import pytest


def _collected(shard: tuple[int, int] | None, files: list[Path]) -> list[Path]:
    config = cast(pytest.Config, SimpleNamespace(getoption=lambda _name: shard))
    return [f for f in files if not conftest.pytest_ignore_collect(f, config)]


def test_every_test_file_is_collected_by_exactly_one_shard():
    files = sorted(conftest.TESTS.rglob("test_*.py"))
    shards = [_collected((k, 6), files) for k in range(1, 7)]
    assert sorted(f for shard in shards for f in shard) == files
    assert _collected(None, files) == files


def test_the_slow_files_are_spread_evenly_over_the_shards():
    seconds = json.loads(
        (conftest.TESTS / "shard_seconds.json").read_text(encoding="utf-8")
    )
    slow = [conftest.TESTS / name for name in seconds]
    loads = [
        sum(seconds[f.relative_to(conftest.TESTS).as_posix()] for f in shard)
        for shard in (_collected((k, 6), slow) for k in range(1, 7))
    ]
    assert max(loads) - min(loads) <= min(seconds.values())


def test_adding_a_test_file_moves_no_other(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(conftest, "TESTS", tmp_path)
    (tmp_path / "shard_seconds.json").write_text('{"test_c.py": 9}')
    files = [tmp_path / f"test_{letter}.py" for letter in "bcdefgh"]

    def split() -> dict[Path, int]:
        conftest.left_to_others.cache_clear()
        return {f: k for k in range(1, 7) for f in _collected((k, 6), files)}

    for f in files:
        f.touch()
    before = split()
    files.append(tmp_path / "test_a.py")
    files[-1].touch()
    after = split()
    conftest.left_to_others.cache_clear()
    assert {f: after[f] for f in before} == before


def test_a_shard_that_does_not_exist_is_refused():
    for value in ("0/6", "7/6", "1"):
        with pytest.raises(argparse.ArgumentTypeError, match="K/N"):
            conftest.shard_value(value)
