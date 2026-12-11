"""tools/release_timings.py: how long a player waits at the moments they
feel, timed on a fixed sample saga at each release. It reports; nothing
here asserts a timing (CONTRIBUTING, "Performance rules")."""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from ars_magica_manager import ROOT, storage
from ars_magica_manager.gui import pictures

_spec = importlib.util.spec_from_file_location(
    "release_timings", ROOT / "tools" / "release_timings.py"
)
assert _spec and _spec.loader
release_timings = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release_timings)


@pytest.fixture(scope="module", autouse=True)
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def test_summary_gives_each_moments_median_fastest_and_slowest() -> None:
    runs = [
        {"cold start": 3.0, "open a saga": 0.5},
        {"cold start": 1.0, "open a saga": 0.75},
        {"cold start": 2.0, "open a saga": 0.25},
    ]
    summed = release_timings.summary(runs)
    assert summed == {
        "cold start": (2.0, 1.0, 3.0),
        "open a saga": (0.5, 0.25, 0.75),
    }
    assert summed["open a saga"].fastest == 0.25


def test_the_table_is_a_markdown_row_per_moment_in_seconds() -> None:
    table = release_timings.table(
        {
            "cold start": release_timings.Spread(2.0, 1.0, 3.0),
            "open a saga": release_timings.Spread(0.5, 0.25, 0.75),
        },
        runs=3,
    )
    assert table.splitlines() == [
        "| Moment (3 runs) | Median s | Fastest s | Slowest s |",
        "| --- | ---: | ---: | ---: |",
        "| cold start | 2.00 | 1.00 | 3.00 |",
        "| open a saga | 0.50 | 0.25 | 0.75 |",
    ]


def test_the_moments_in_the_app_are_timed_on_the_sample_saga() -> None:
    saga = release_timings.sample_saga()
    storage.save_saga(saga)
    assert saga.current_season == "Spring"

    timed = release_timings.warm_moments(saga.id)

    assert list(timed) == [
        "open a saga",
        "open a Character sheet",
        "switch tabs",
        "advance a season",
    ]
    assert all(seconds > 0 for seconds in timed.values())
    # The advance really played: the saved saga is a season on.
    assert storage.load_saga(saga.id).current_season == "Summer"


def test_cold_start_times_a_fresh_process_to_its_end(tmp_path: Path) -> None:
    ran = tmp_path / "ran"
    seconds = release_timings.cold_start(
        [sys.executable, "-c", f"open({str(ran)!r}, 'w').close()"]
    )
    assert ran.exists()
    assert seconds > 0


def test_cold_start_refuses_a_process_that_failed_saying_why() -> None:
    failing = "import sys; sys.stderr.write('no fonts here'); raise SystemExit(3)"
    with pytest.raises(RuntimeError, match="no fonts here"):
        release_timings.cold_start([sys.executable, "-c", failing])


def test_fewer_than_one_run_is_refused_before_anything_starts(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit):
        release_timings.main(["--runs", "0"])
    assert "--runs" in capsys.readouterr().err
