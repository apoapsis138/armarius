"""Time what a player waits for, on a fixed sample saga, at each release.

    uv run python tools/release_timings.py [--runs N]

Prints a Markdown table of each moment's median, fastest and slowest
seconds: a cold start (the desktop window opening on a small saga in a
fresh process), opening the sample saga, opening a magus's Character
sheet, switching its tabs (one switch, on average) and advancing a season.
Reports only: nothing fails on a slow number (timings vary from machine to
machine and run to run; CONTRIBUTING, "Performance rules").
"""

from __future__ import annotations

import argparse
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import probe_kit  # before any ars_magica_manager import
from gui_steps import answering
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication
from support import everything_saga, quiet

from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Saga

#: The cold start: the desktop window opening on a small saga, in a fresh
#: process (tools/boot_smoke.py).
BOOT = [sys.executable, str(probe_kit.ROOT / "tools" / "boot_smoke.py")]


class Spread(NamedTuple):
    """One moment's seconds over the runs."""

    median: float
    fastest: float
    slowest: float


def cold_start(command: list[str]) -> float:
    """Seconds `command` takes, from starting a fresh process to its end;
    a process that fails raises RuntimeError with what it printed. Bytecode
    is written and read as an installed app's is, whatever the shell says."""
    env = {k: v for k, v in os.environ.items() if k != "PYTHONDONTWRITEBYTECODE"}
    began = time.perf_counter()
    done = subprocess.run(command, env=env, capture_output=True, text=True, check=False)
    seconds = time.perf_counter() - began
    if done.returncode != 0:
        raise RuntimeError(
            f"{' '.join(command)} failed (exit {done.returncode}):\n"
            f"{done.stdout}{done.stderr}"
        )
    return seconds


def summary(runs: list[dict[str, float]]) -> dict[str, Spread]:
    """Each moment's median, fastest and slowest seconds over `runs`."""
    timed = {moment: [run[moment] for run in runs] for moment in runs[0]}
    return {
        moment: Spread(statistics.median(seconds), min(seconds), max(seconds))
        for moment, seconds in timed.items()
    }


def table(summed: dict[str, Spread], runs: int) -> str:
    """`summed` as a Markdown table, for the maintainer's release records."""
    rows = [
        f"| Moment ({runs} runs) | Median s | Fastest s | Slowest s |",
        "| --- | ---: | ---: | ---: |",
    ]
    rows += [
        f"| {moment} | {s.median:.2f} | {s.fastest:.2f} | {s.slowest:.2f} |"
        for moment, s in summed.items()
    ]
    return "\n".join(rows)


def sample_saga() -> Saga:
    """The fixed saga every release is timed on: one of everything, Spring
    1220, a season with nothing planned left to rest."""
    return quiet(everything_saga())


def _settle() -> None:
    """Let the window draw what it was asked to, as a player would see it."""
    for _ in range(8):
        QApplication.processEvents()


def warm_moments(saga_id: str) -> dict[str, float]:
    """Seconds for each moment inside a running app, on the saved saga
    `saga_id`: opening it, opening a magus's Character sheet, switching
    to each of its other tabs (the mean of one switch), and advancing a
    season from the sheet's first tab. An advance that doesn't play
    raises RuntimeError rather than report a time for nothing."""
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
    first, *others = sheet.chapters()
    if not others:
        raise RuntimeError("the sample magus's sheet has no other tab to switch to")
    began = time.perf_counter()
    for name in others:
        sheet.open_chapter(name)
        _settle()
    timed["switch tabs"] = (time.perf_counter() - began) / len(others)

    sheet.open_chapter(first)  # the same page under every release's advance
    _settle()
    was = (window.saga.current_year, window.saga.current_season)
    answering(window, {})  # the Advance Season form, as it comes
    told: list[tuple[str, str]] = vars(window)["told"]  # what it would have shown
    began = time.perf_counter()
    window.advance_season()
    _settle()
    timed["advance a season"] = time.perf_counter() - began
    now = window.saga
    if now is None or (now.current_year, now.current_season) == was:
        raise RuntimeError(f"the season did not advance: {told}")

    window.close()
    window.deleteLater()  # gone before the next run is timed
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    return timed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Time what a player waits for, on a fixed sample saga."
    )
    parser.add_argument("--runs", type=int, default=3, help="timed runs (default 3)")
    runs = parser.parse_args(argv).runs
    if runs < 1:
        parser.error("--runs must be at least 1")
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
