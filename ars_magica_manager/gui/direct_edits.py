"""The Health section's Direct edits on the desktop (ADR 0034). Each
figure is drawn by gui/figures.py and only says what was clicked, by a Qt
signal; here it is connected to the core's command (health_edits), which
runs through the page's `run` as an Edit button's form does, so the page
saves and redraws. Where the seat may not change the record, the figure
is drawn as before, with nothing to click."""

from __future__ import annotations

from collections.abc import Sequence

from .. import health_edits
from ..commands import Command
from ..models import FATIGUE_LEVELS
from .editing import Run
from .figures import FatigueLadder
from .themes import Palette


def run_direct(run: Run, step: Command | None) -> None:
    """Run a Direct edit's step; None, a click that changes nothing, runs
    (and saves) nothing."""
    if step is not None:
        run(step)


def fatigue_ladder(
    record: health_edits.Tiring,
    levels: Sequence[tuple[str, int, bool]],
    p: Palette,
    run: Run,
    *,
    editable: bool,
) -> FatigueLadder:
    """`record`'s Fatigue ladder (`levels`, Fresh first, as
    sheets.character.fatigue_levels gives them): where `editable`,
    clicking a chip sets its Fatigue Level."""
    ladder = FatigueLadder(levels, p, clickable=editable)
    ladder.level_clicked.connect(
        lambda place: run_direct(
            run, health_edits.set_fatigue(record, FATIGUE_LEVELS[place])
        )
    )
    return ladder
