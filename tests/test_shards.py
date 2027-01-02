"""`--shard=K/N` (tests/conftest.py): CI's split of the suite into N runs."""

import argparse
import json
from collections.abc import Iterable, Mapping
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


def _split(tests: Path, names: Iterable[str]) -> dict[str, int]:
    """The shard of six that runs each of these files."""
    left = [conftest.left_to_others.__wrapped__(tests, k, 6) for k in range(1, 7)]
    return {n: k for n in names for k in range(6) if tests / n not in left[k]}


def _make(tests: Path, names: Iterable[str], seconds: Mapping[str, int]) -> None:
    (tests / "shard_seconds.json").write_text(json.dumps(seconds), encoding="utf-8")
    for name in names:
        (tests / name).parent.mkdir(exist_ok=True)
        (tests / name).touch()


def test_the_slow_files_are_spread_evenly_over_the_shards(tmp_path: Path):
    recorded = conftest.TESTS / "shard_seconds.json"
    seconds: dict[str, int] = json.loads(recorded.read_text(encoding="utf-8"))
    _make(tmp_path, seconds, seconds)
    loads = [0] * 6
    for name, shard in _split(tmp_path, seconds).items():
        loads[shard] += seconds[name]
    assert max(loads) - min(loads) <= min(seconds.values())


def test_adding_or_removing_a_test_file_moves_no_other(tmp_path: Path):
    names = [f"test_{letter}.py" for letter in "bcdefgh"]
    _make(tmp_path, names, {"test_c.py": 9, "test_d.py": 7})
    before = _split(tmp_path, names)
    _make(tmp_path, ["test_a.py"], {"test_c.py": 9, "test_d.py": 7})
    (tmp_path / "test_c.py").unlink()  # recorded
    (tmp_path / "test_e.py").unlink()  # not recorded
    kept = [n for n in names if n not in ("test_c.py", "test_e.py")]
    after = _split(tmp_path, kept)
    assert after == {n: before[n] for n in kept}


def test_a_shard_that_does_not_exist_is_refused():
    for value in ("0/6", "7/6", "1"):
        with pytest.raises(argparse.ArgumentTypeError, match="K/N"):
            conftest.shard_value(value)
