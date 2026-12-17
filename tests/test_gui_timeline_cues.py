"""The season timeline's kinds read without their colours (DESIGN.md
section 8): each kind's pill and legend key carries its own mark, so a
season can be matched to the key in greyscale or by a colour-blind eye."""

from __future__ import annotations

import dataclasses
import itertools
import os
from collections.abc import Callable

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRect
from PySide6.QtGui import QImage, QPainter, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemDelegate,
    QApplication,
    QLabel,
    QStyleOptionViewItem,
    QWidget,
)

from ars_magica_manager import saga_overview as ov
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.themes import PALETTES, Palette
from ars_magica_manager.gui.timeline import (
    CELL_HEIGHT,
    CELL_WIDTH,
    KIND_LOOKS,
    SEASON,
    Calendar,
    SeasonTimeline,
    legend,
)
from ars_magica_manager.models import Saga

# A drawn season view, kept alive beside the delegate that paints its pills.
Delegate = Callable[[Palette], tuple[QWidget, QAbstractItemDelegate]]


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _colourless(p: Palette) -> Palette:
    colours = dict(p.colours)
    for look in KIND_LOOKS.values():
        colours[look.colour] = p["season-other"]
        colours[look.ink] = p["on-season-other"]
    return dataclasses.replace(p, colours=colours)


def _timeline_delegate(p: Palette) -> tuple[QWidget, QAbstractItemDelegate]:
    view = SeasonTimeline(ov.Timeline([("Spring", 1220)], 0, []), p, print)
    return view, view.itemDelegate()


def _calendar_delegate(p: Palette) -> tuple[QWidget, QAbstractItemDelegate]:
    calendar = Calendar([], p, print, who="", saga=Saga(id="s", name="S"))
    return calendar, calendar.view.itemDelegate()


def _pill(delegate: QAbstractItemDelegate, season: ov.Season) -> QImage:
    model = QStandardItemModel(1, 1)
    item = QStandardItem()
    item.setData(season, SEASON)
    model.setItem(0, 0, item)
    image = QImage(CELL_WIDTH, CELL_HEIGHT, QImage.Format.Format_ARGB32)
    image.fill(0)
    option = QStyleOptionViewItem()
    option.rect = QRect(0, 0, CELL_WIDTH, CELL_HEIGHT)
    painter = QPainter(image)
    delegate.paint(painter, option, model.index(0, 0))
    painter.end()
    return image


def _all_apart(images: list[QImage]) -> bool:
    return all(a != b for a, b in itertools.combinations(images, 2))


@pytest.mark.parametrize("planned", [False, True], ids=["done", "planned"])
@pytest.mark.parametrize(
    "delegate",
    [_timeline_delegate, _calendar_delegate],
    ids=["timeline", "calendar"],
)
def test_each_kinds_pill_reads_apart_without_its_colour(
    app: QApplication, delegate: Delegate, planned: bool
) -> None:
    for palette in PALETTES:
        _view, drawn = delegate(_colourless(palette))
        pills = [_pill(drawn, ov.Season(k, "Season", "", planned)) for k in ov.KINDS]
        assert _all_apart(pills), palette.name


def test_each_kinds_legend_key_reads_apart_without_its_colour(
    app: QApplication,
) -> None:
    for palette in PALETTES:
        key = legend(_colourless(palette))
        swatches = [label for label in key.findChildren(QLabel) if not label.text()]
        keys = [s.grab().toImage() for s in swatches[: len(ov.KINDS)]]
        assert len(keys) == len(ov.KINDS)
        assert _all_apart(keys), palette.name
        key.deleteLater()
