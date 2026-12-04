"""A printed PDF sets bold text in a real bold face. Where the bundled font
has none (a variable font alone), Qt's PDF writer either drops the bold
(Windows) or fakes it by drawing each line twice, hiding the second pass
behind an empty `/ActualText` (elsewhere, and offscreen); many viewers
ignore that, so copied bold text comes out with doubled letters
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
from sagas import _sample_saga_with_covenant

from ars_magica_manager import print_layout as pl
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.print_sheet import print_document
from ars_magica_manager.style import fonts


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _with_streams_inflated(path: Path) -> bytes:
    """The PDF at `path`, followed by each of its compressed streams
    inflated."""
    data = path.read_bytes()
    inflated = [data]
    for stream in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.DOTALL):
        try:
            inflated.append(zlib.decompressobj().decompress(stream.group(1)))
        except zlib.error:
            pass
    return b"\n".join(inflated)


def _bold_faces(data: bytes, family: str) -> list[bytes]:
    """The embedded faces of `family` at weight 600 or more: named by
    style ("EBGaramond-Bold") or by weight ("EBGaramond-0-700"), by
    platform."""
    stem = re.escape(family.replace(" ", "").encode())
    return re.findall(rb"/BaseFont /(\S*" + stem + rb"\S*(?:Bold|-[6-9]00)\S*)", data)


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("family", [fonts.SERIF, fonts.INSCRIPTION])
@pytest.mark.parametrize("italic", [False, True], ids=["upright", "italic"])
@pytest.mark.parametrize(
    "weight",
    [QFont.Weight.DemiBold, QFont.Weight.Bold],
    ids=["semibold", "bold"],
)
def test_bold_text_prints_in_a_real_bold_face(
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

    data = _with_streams_inflated(path)
    assert b"ActualText" not in data
    assert _bold_faces(data, family)


@pytest.mark.usefixtures("app")
def test_a_printed_sheets_bold_headings_copy_cleanly(tmp_path: Path) -> None:
    saga = _sample_saga_with_covenant()
    options = pl.PrintOptions()
    path = tmp_path / "Leandro.pdf"
    print_document(
        pl.character_document(saga, saga.characters[0], options), path, options
    )

    data = _with_streams_inflated(path)
    assert b"ActualText" not in data
    assert _bold_faces(data, fonts.SERIF)
