"""`--shard=K/N` (tests/conftest.py): CI's split of the suite into N runs."""

import argparse
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import conftest
import pytest


def _collected(shard: tuple[int, int] | None, files: list[Path]) -> list[Path]:
    config = cast(pytest.Config, SimpleNamespace(getoption=lambda _: shard))
    return [f for f in files if not conftest.pytest_ignore_collect(f, config)]


def test_every_test_file_is_collected_by_exactly_one_shard():
    files = sorted(conftest.TESTS.rglob("test_*.py"))
    shards = [_collected((k, 4), files) for k in range(1, 5)]
    assert sorted(f for shard in shards for f in shard) == files
    screens = [f for f in files if f.name.startswith("test_gui_")]
    held = [sum(f.stat().st_size for f in s if f in screens) for s in shards]
    assert max(held) - min(held) <= max(f.stat().st_size for f in screens)
    assert _collected(None, files) == files


def test_a_shard_that_does_not_exist_is_refused():
    for value in ("0/4", "5/4", "1"):
        with pytest.raises(argparse.ArgumentTypeError, match="K/N"):
            conftest.shard_value(value)
