"""Bound to (Realm) on the desktop: what the sheet says under its header, and a
move of the date that stops at the roll to stay well.

Book cited: Ars Magica Fifth Edition: Definitive Edition, pp. 120-121
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from ann_kit import saved
from conftest import Falls
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    sagas_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel, QVBoxLayout
from test_bound_to_realm import ANN, GROVE, HOME, KEEP, SUMMER, check, saga_in

from armarius.calendarium import first_morning, last_night, next_season
from armarius.gui.season_panel import SeasonPanel
from armarius.gui.window import MainWindow
from armarius.records import Record
from armarius.store import SagaReader

SHORT = (
    "☞ Bound to Faerie: Keep's usual aura won't keep them well. "
    "A Stamina roll falls due as Summer ends."
)
NOWHERE = "☞ Bound to Faerie: no Place to go by, so nothing will be rolled."


def under_the_header(window: MainWindow) -> str:
    """What the sheet says between its header and its chapters."""
    column = window.page().layout()
    assert isinstance(column, QVBoxLayout)
    items = [column.itemAt(at) for at in range(1, column.count() - 1)]
    between = [item.widget() for item in items if item is not None]
    assert all(isinstance(each, QLabel) for each in between)
    return "\n".join(each.text() for each in between if isinstance(each, QLabel))


def end_season(window: MainWindow) -> str:
    """Press Advance Season; what the Inspector then says."""
    panel = window.page().findChild(SeasonPanel)
    assert panel is not None
    panel.card.setFocus()
    QTest.keyClick(panel.card, Qt.Key.Key_Return)
    return "\n".join(words(window.page()))


@pytest.mark.shows("page/character | Bound to (Realm) line under the header")
@pytest.mark.parametrize(
    ("home", "says"),
    [
        (KEEP, SHORT),
        (None, NOWHERE),
        (GROVE, ""),
    ],
)
def test_the_sheet_says_when_a_season_wont_keep_them_well(
    window: MainWindow, sagas: Path, home: Record | None, says: str
) -> None:
    where = replace(HOME, place_id=home and home.id)
    window.open_saga(saga_in(sagas, SUMMER, *([home] if home else []), where, ANN))
    window.open_character(ANN.id)
    assert under_the_header(window) == says


@pytest.mark.parametrize(
    ("info", "die", "why", "asks"),
    [
        ({}, [6], "A roll was made that can take Confidence", "Spend Confidence?"),
        (
            {"who_rolls": "every"},
            [],
            "A roll fell due and waits for its dice",
            "Staying Well: Ann",
        ),
    ],
)
def test_a_season_ended_on_the_sheet_stops_at_the_roll(
    window: MainWindow,
    sagas: Path,
    monkeypatch: pytest.MonkeyPatch,
    info: dict[str, Any],
    die: list[int],
    why: str,
    asks: str,
) -> None:
    monkeypatch.setattr("armarius.gui.open_saga.SystemDice", lambda: Falls(*die))
    ann = replace(ANN, type="companion")
    path = saga_in(sagas, SUMMER, KEEP, HOME, ann, **info)
    window.open_saga(path)
    window.open_character(ann.id)
    asked = answers(window, lambda box: box.reject())
    assert why in end_season(window)
    assert asked == [asks]
    with SagaReader.open(path) as reader:
        assert reader.info().date == last_night(SUMMER)
    made = check("Summer") if die else None
    assert saved(path).last_bound_check == made
    assert under_the_header(window) == ("" if die else SHORT)
    if die:
        end_season(window)
        with SagaReader.open(path) as reader:
            assert reader.info().date == first_morning(next_season(SUMMER))
