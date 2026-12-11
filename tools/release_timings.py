"""Time what a player waits for, on a fixed sample saga, at each release.

    uv run python tools/release_timings.py [--runs N]

Prints a Markdown table of each moment's median, fastest and slowest
seconds: a cold start, opening a saga, opening a Character sheet,
switching its tabs and advancing a season. Reports only: nothing fails on
a slow number (timings vary from machine to machine and run to run;
CONTRIBUTING, "Performance rules").
"""

from __future__ import annotations

import argparse
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ars_magica_manager.models import Saga

ROOT = Path(__file__).resolve().parents[1]
# The sample saga and the dialog answers are the tests' own (tests/).
if str(ROOT / "tests") not in sys.path:
    sys.path.insert(0, str(ROOT / "tests"))

#: The cold start: the desktop window opening on a small saga, in a fresh
#: process (tools/boot_smoke.py).
BOOT = [sys.executable, str(ROOT / "tools" / "boot_smoke.py")]


def cold_start(command: list[str]) -> float:
    """Seconds `command` takes, from starting a fresh process to its end;
    a process that fails raises CalledProcessError. Bytecode is written
    and read as an installed app's is, whatever the shell says."""
    env = {k: v for k, v in os.environ.items() if k != "PYTHONDONTWRITEBYTECODE"}
    began = time.perf_counter()
    subprocess.run(command, check=True, env=env, capture_output=True)
    return time.perf_counter() - began


def summary(runs: list[dict[str, float]]) -> dict[str, tuple[float, float, float]]:
    """Each moment's median, fastest and slowest seconds over `runs`."""
    timed = {moment: [run[moment] for run in runs] for moment in runs[0]}
    return {
        moment: (statistics.median(seconds), min(seconds), max(seconds))
        for moment, seconds in timed.items()
    }


def table(summed: dict[str, tuple[float, float, float]], runs: int) -> str:
    """`summed` as a Markdown table, for the maintainer's release records."""
    rows = [
        f"| Moment ({runs} runs) | Median s | Fastest s | Slowest s |",
        "| --- | ---: | ---: | ---: |",
    ]
    rows += [
        f"| {moment} | {median:.2f} | {fastest:.2f} | {slowest:.2f} |"
        for moment, (median, fastest, slowest) in summed.items()
    ]
    return "\n".join(rows)


def sample_saga() -> Saga:
    """The fixed saga every release is timed on: one of everything, Spring
    1220, a season with nothing planned left to rest."""
    # start-up: the tests' sample saga loads only for a timing run.
    from support import everything_saga, quiet

    return quiet(everything_saga())


def _settle() -> None:
    """Let the window draw what it was asked to, as a player would see it."""
    # start-up: Qt loads only for a timing run.
    from PySide6.QtWidgets import QApplication

    for _ in range(8):
        QApplication.processEvents()


def warm_moments(saga_id: str) -> dict[str, float]:
    """Seconds for each moment inside a running app, on the saved saga
    `saga_id`: opening it, opening a magus's Character sheet, switching
    to each of its tabs (the mean of one switch), and advancing a season."""
    # start-up: the window loads only for a timing run.
    from gui_steps import answering

    from ars_magica_manager.gui.character_sheet import CharacterSheet
    from ars_magica_manager.gui.window import MainWindow

    timed: dict[str, float] = {}
    began = time.perf_counter()
    window = MainWindow(saga_ids=[saga_id])
    window.resize(1400, 900)
    window.show()
    _settle()
    timed["open a saga"] = time.perf_counter() - began

    assert window.saga is not None
    magus = next(c for c in window.saga.characters if c.type == "magus")
    began = time.perf_counter()
    window.show_character(magus.id)
    _settle()
    timed["open a Character sheet"] = time.perf_counter() - began

    sheet = window.sheet_area.findChild(CharacterSheet)
    assert sheet is not None
    tabs = sheet.chapters()[1:]
    began = time.perf_counter()
    for name in tabs:
        sheet.open_chapter(name)
        _settle()
    timed["switch tabs"] = (time.perf_counter() - began) / len(tabs)

    answering(window, {})  # the Advance Season form, as it comes
    began = time.perf_counter()
    window.advance_season()
    _settle()
    timed["advance a season"] = time.perf_counter() - began
    window.close()
    return timed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Time what a player waits for, on a fixed sample saga."
    )
    parser.add_argument("--runs", type=int, default=3, help="timed runs (default 3)")
    runs = parser.parse_args(argv).runs
    # start-up: sounds and motion off, Qt offscreen, before the app loads.
    import probe_kit

    # Untimed first: the bytecode written, the libraries in the disk
    # cache, as on a player's computer that has run the app before.
    cold_start(BOOT)
    with probe_kit.temp_saga(saga=sample_saga()) as saga_id:
        probe_kit.desktop()
        warm_moments(saga_id)
    timed: list[dict[str, float]] = []
    for _ in range(runs):
        cold = cold_start(BOOT)
        # A fresh copy each run, so each advance is the saga's first.
        with probe_kit.temp_saga(saga=sample_saga()) as saga_id:
            probe_kit.desktop()
            timed.append({"cold start": cold, **warm_moments(saga_id)})
    print(table(summary(timed), runs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
