"""The one cache every drawn picture goes through: it keeps the pictures used
last, within a budget of bytes, so themes and window sizes don't add up."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from armarius import artwork
from armarius.gui import image_cache, pictures
from armarius.gui.image_cache import ImageCache, cached_image

#: One picture of 100 by 100 pixels, four bytes each.
PICTURE = 40_000


def test_the_picture_used_longest_ago_goes_when_the_budget_is_full(
    monkeypatch: pytest.MonkeyPatch,
):
    images = ImageCache(2 * PICTURE + 1)
    monkeypatch.setattr(image_cache, "IMAGES", images)
    drawn: list[tuple[str, int]] = []

    @cached_image
    def picture(name: str, side: int = 100) -> QImage:
        drawn.append((name, side))
        made = QImage(side, side, QImage.Format.Format_ARGB32)
        made.fill(QColor("black"))
        return made

    picture("oak")
    picture("ash")
    picture("oak")
    assert drawn == [("oak", 100), ("ash", 100)]

    picture("elm")  # the ash was used longest ago
    picture("oak")
    assert drawn[2:] == [("elm", 100)]
    picture("ash")
    assert drawn[3:] == [("ash", 100)]
    assert images.used == 2 * PICTURE

    # A picture too large for the budget is drawn, and pushes nothing out.
    assert picture("map", side=200).width() == 200
    assert images.used == 2 * PICTURE
    picture("ash")
    assert drawn[4:] == [("map", 200)]
    picture("map", side=200)
    assert drawn[5:] == [("map", 200)]

    # What a caller does to its picture isn't done to the one kept.
    mine = picture("ash")
    mine.fill(QColor("red"))
    mine.setDevicePixelRatio(2)
    assert picture("ash").pixelColor(0, 0) != QColor("red")
    assert picture("ash").devicePixelRatio() == 1


def test_the_desktops_own_pictures_stay_within_the_budget(
    monkeypatch: pytest.MonkeyPatch,
):
    app = QApplication.instance() or QApplication([])  # a QPixmap needs one
    assert app
    images = ImageCache(2 * PICTURE)
    monkeypatch.setattr(image_cache, "IMAGES", images)
    for side in (40, 60, 80, 100):
        for colour in ("#102030", "#302010"):  # two themes' ink
            shown = pictures.pixmap(artwork.icon("saga"), colour, side, 1.0)
            assert shown.width() == side
            assert side * side * 4 <= images.used <= 2 * PICTURE
