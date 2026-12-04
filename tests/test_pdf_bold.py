"""A printed PDF sets bold text in a real bold face. Where the bundled font
has none (a variable font alone), Qt's PDF writer fakes bold by drawing each
line twice, hiding the second pass behind an empty `/ActualText`; many
viewers ignore that, so copied bold text comes out with doubled letters
("Whhaatt hhaappppeenneedd")."""

from __future__ import annotations

import os
import re
import zlib
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF
from PySide6.QtGui import QFont, QPainter, QPdfWriter
from PySide6.QtWidgets import QApplication

from ars_magica_manager.gui import pictures
from ars_magica_manager.style import fonts


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _page_text(path: Path) -> bytes:
    """The PDF at `path`, its compressed streams inflated."""
    data = path.read_bytes()
    inflated = [data]
    for stream in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.DOTALL):
        try:
            inflated.append(zlib.decompress(stream.group(1)))
        except zlib.error:
            pass
    return b"\n".join(inflated)


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("family", [fonts.SERIF, fonts.INSCRIPTION])
@pytest.mark.parametrize("italic", [False, True], ids=["upright", "italic"])
@pytest.mark.parametrize(
    "weight",
    [QFont.Weight.DemiBold, QFont.Weight.Bold],
    ids=["semibold", "bold"],
)
def test_bold_text_prints_without_a_synthetic_second_pass(
    tmp_path: Path, family: str, italic: bool, weight: QFont.Weight
) -> None:
    path = tmp_path / "bold.pdf"
    writer = QPdfWriter(str(path))
    font = QFont(family, 14)
    font.setWeight(weight)
    font.setItalic(italic)
    painter = QPainter(writer)
    painter.setFont(font)
    painter.drawText(QPointF(100, 100), "What happened.")
    painter.end()

    assert b"ActualText" not in _page_text(path)
