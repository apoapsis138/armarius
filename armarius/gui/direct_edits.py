"""The Health section's Direct edits on the desktop (ADR 0034). Each
figure is drawn by gui/health_figures.py and only says what was clicked, by a Qt
signal; here it is connected to the core's command (health_edits), which
runs through the page's `run` as an Edit button's form does, so the page
saves and redraws. Where the seat may not change the record, the figure
is drawn as before, with nothing to click."""

from __future__ import annotations

from collections.abc import Sequence

from .. import health_edits
from ..commands import Command
from ..models import FATIGUE_LEVELS, FatigueLevel
from ..models.character import WOUND_SEVERITIES
from ..models.checked import one_of
from ..rules.body import SagaDate
from ..sheets import character as cs
from .editing import Run
from .health_figures import FatigueLadder, WoundTrack
from .themes import Palette

#: Each Fatigue level by the name its chip shows (sheets.character's
#: fatigue_levels titles them).
_FATIGUE_BY_NAME: dict[str, FatigueLevel] = {
    level.title(): level for level in FATIGUE_LEVELS
}


def run_direct(run: Run, step: Command | None) -> None:
    """Run a Direct edit's step; None, a click that changes nothing, runs
    (and saves) nothing."""
    if step is not None:
        run(step)


def fatigue_ladder(
    record: health_edits.HasFatigue,
    levels: Sequence[tuple[str, int, bool]],
    p: Palette,
    run: Run,
    *,
    editable: bool,
) -> FatigueLadder:
    """`record`'s Fatigue ladder (`levels` as
    sheets.character.fatigue_levels gives them): where `editable`,
    clicking a chip sets the Fatigue Level it shows."""
    ladder = FatigueLadder(levels, p, clickable=editable)
    ladder.level_clicked.connect(
        lambda name: run_direct(
            run, health_edits.set_fatigue(record, _FATIGUE_BY_NAME[name])
        )
    )
    return ladder


def wound_track(
    record: health_edits.NamedWithWounds,
    bands: Sequence[cs.WoundBand],
    p: Palette,
    run: Run,
    *,
    editable: bool,
    when: SagaDate | None,
) -> WoundTrack:
    """`record`'s wound track (`bands` as sheets.character.damage_table
    gives them). When editable, clicking a counted box adds one wound and
    its − badge or a right-click heals one. Dead asks before marking, a
    character's death dated `when`."""
    track = WoundTrack(bands, p, clickable=editable)

    def clicked(name: str, add: bool) -> None:
        change = health_edits.add_wound if add else health_edits.heal_wound
        severity = one_of(name.lower(), WOUND_SEVERITIES, "a wound box")
        run_direct(run, change(record, severity))

    track.wound_clicked.connect(clicked)
    track.mark_clicked.connect(
        lambda name: run(health_edits.MARKED_WOUNDS[name].toggle(record, when))
    )
    return track
