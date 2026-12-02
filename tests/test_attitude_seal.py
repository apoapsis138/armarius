"""The attitude seal as each front-end draws it."""

from __future__ import annotations

import os

import pytest

from ars_magica_manager.models import Attitude, Reason

WARY = Attitude("arnhaven", 0, [Reason("Took the ford source", -1)])


def test_the_desktop_draws_the_seal_with_its_reasons():
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from ars_magica_manager.gui.figures import attitude_seal
    from ars_magica_manager.gui.themes import PALETTES

    QApplication.instance() or QApplication([])
    p = PALETTES[0]
    seal = attitude_seal(WARY, p)
    assert (seal.value, seal.caption) == ("−1", "Wary")
    assert seal.colour == p["text-warning"]
    assert seal.toolTip() == "Started at 0; −1 Took the ford source"
