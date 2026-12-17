"""The season timeline's kinds read without their colours (DESIGN.md
section 8): each kind's pill and legend key carries its own mark, so a
season can be matched to the key in greyscale or by a colour-blind eye."""

from __future__ import annotations

import dataclasses
import itertools
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRect
from PySide6.QtGui import QImage, QPainter, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QApplication, QLabel, QStyleOptionViewItem

from ars_magica_manager import saga_overview as ov
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.themes import PALETTES, Palette
from ars_magica_manager.gui.timeline import (
    CELL_HEIGHT,
    CELL_WIDTH,
    KIND_LOOKS,
    SEASON,
    SeasonDelegate,
    legend,
)


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _colourless(p: Palette) -> Palette:
    colours = dict(p.colours)
    for fill, _icon in KIND_LOOKS.values():
        colours[fill] = p["season-other"]
        colours[f"on-{fill}"] = p["on-season-other"]
    return dataclasses.replace(p, colours=colours)


def _pill(p: Palette, season: ov.Season) -> QImage:
    model = QStandardItemModel(1, 1)
    item = QStandardItem()
    item.setData(season, SEASON)
    model.setItem(0, 0, item)
    image = QImage(CELL_WIDTH, CELL_HEIGHT, QImage.Format.Format_ARGB32)
    image.fill(0)
    option = QStyleOptionViewItem()
    option.rect = QRect(0, 0, CELL_WIDTH, CELL_HEIGHT)
    painter = QPainter(image)
    SeasonDelegate(p, -1, year_starts=()).paint(painter, option, model.index(0, 0))
    painter.end()
    return image


def _all_apart(images: list[QImage]) -> bool:
    return all(a != b for a, b in itertools.combinations(images, 2))


@pytest.mark.parametrize("planned", [False, True], ids=["done", "planned"])
@pytest.mark.parametrize("dark", [False, True], ids=["light", "dark"])
def test_each_kinds_pill_reads_apart_without_its_colour(
    app: QApplication, planned: bool, dark: bool
) -> None:
    p = _colourless(next(q for q in PALETTES if q.dark == dark))
    pills = [_pill(p, ov.Season(kind, "Season", "", planned)) for kind in ov.KINDS]
    assert _all_apart(pills)


def test_each_kinds_legend_key_reads_apart_without_its_colour(
    app: QApplication,
) -> None:
    key = legend(_colourless(PALETTES[0]))
    key.show()
    swatches = [label for label in key.findChildren(QLabel) if not label.text()]
    keys = [s.grab().toImage() for s in swatches[: len(ov.KINDS)]]
    assert len(keys) == len(ov.KINDS)
    assert _all_apart(keys)
