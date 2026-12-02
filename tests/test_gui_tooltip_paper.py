"""A tooltip keeps the theme's paper wherever it is shown from: a record
link's "Open …" on a Story page was drawn black, because the label's own
style sheet reached the tooltip and beat the theme's QToolTip rule."""

from __future__ import annotations

import os
import time

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QLabel, QToolTip, QVBoxLayout, QWidget

from ars_magica_manager import references
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.figures import linked_value
from ars_magica_manager.gui.style.pieces import own_sheet
from ars_magica_manager.gui.style.sheet import style_sheet
from ars_magica_manager.gui.themes import PALETTES, Palette


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    assert isinstance(application, QApplication)
    return application


def _tip_shown_from(widget: QWidget) -> QLabel:
    """The tooltip Qt shows for `widget`, once it is up."""
    QToolTip.showText(widget.mapToGlobal(QPoint(2, 2)), "Open Dammärstein", widget)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        QApplication.processEvents()
        for tip in QApplication.allWidgets():
            if tip.metaObject().className() == "QTipLabel":
                assert isinstance(tip, QLabel)
                return tip
    raise AssertionError("the tooltip never showed")


def _paper_of(tip: QLabel) -> QColor:
    image = tip.grab().toImage()
    return image.pixelColor(3, image.height() // 2)


@pytest.mark.parametrize("p", PALETTES[:2], ids=["light", "dark"])
def test_a_record_links_tooltip_is_on_the_themes_paper(
    app: QApplication, p: Palette
) -> None:
    before = app.styleSheet()
    app.setStyleSheet(style_sheet(p, "EB Garamond"))
    # The page's own sheet reaches its children's tooltips too, as the
    # Inspector's scroll area's did.
    page = QWidget()
    page.setStyleSheet(own_sheet("background:transparent"))
    try:
        fact = references.Fact(
            "Started",
            "Spring 1220, in Dammärstein's Diary",
            refs=(references.Ref("characters", "c1", "Dammärstein"),),
        )
        column = QVBoxLayout(page)
        link = linked_value(fact, p, lambda _ref: None)
        column.addWidget(link)
        page.show()
        tip = _tip_shown_from(link)
        paper = _paper_of(tip)
        assert paper.alpha() == 255
        assert paper.name() == QColor(p["surface"]).name()
        assert (
            tip.palette().windowText().color().name() == QColor(p["foreground"]).name()
        )
    finally:
        QToolTip.hideText()
        page.close()
        page.deleteLater()
        app.setStyleSheet(before)
