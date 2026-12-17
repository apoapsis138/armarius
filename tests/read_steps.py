from __future__ import annotations

from ars_magica_manager.commands import Read
from ars_magica_manager.handout_layout import Reading


def reading_of(step: object) -> Reading:
    assert isinstance(step, Read), step
    assert isinstance(step.page, Reading), step.page
    return step.page


def read_of(step: object) -> Read:
    assert isinstance(step, Read), step
    return step
