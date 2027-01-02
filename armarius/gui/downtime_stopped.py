"""Where a run of downtime stopped and why, over what the page says of itself."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from PySide6.QtWidgets import QWidget

from ..port import Act
from ..port.downtime import DowntimeStopped
from .acts import act_button
from .sections import fact_rows, section
from .themes import Palette

_TITLE = "Downtime Stopped"


def downtime_stopped_part(
    stopped: DowntimeStopped, p: Palette, ask: Callable[[Act], object]
) -> QWidget:
    act = stopped.act
    buttons = (
        [act_button(act.label, p, partial(ask, act), _TITLE, act.in_full)]
        if act
        else ()
    )
    return section(_TITLE, p, fact_rows(stopped.facts, p), buttons=buttons)
