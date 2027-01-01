"""Pictures drawn again, so that what is kept or sent holds nothing else of the
file they came from."""

from __future__ import annotations

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QImage, QImageWriter

from ..remote.picture_up import OpenedKind
from .pictures import opened

_NO_COPY = "The picture can't be copied."
#: High enough that a photograph saved again looks the same.
_QUALITY = 90


def fresh_copy(data: bytes, kind: OpenedKind) -> bytes:
    """A seat's picture of `kind`, drawn and saved again as one.
    ValueError, in words, if it can't be. It may be called on any thread."""
    drawn = opened(data, kind)
    if isinstance(drawn, str):
        raise ValueError(drawn)
    return _saved(drawn, kind)


def to_send(data: bytes) -> bytes:
    """A picture as a host takes one: a WebP drawn again as a JPEG, or as a PNG
    if some of it is clear, and any other as it is. ValueError, in words, if it
    can't be drawn."""
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return data
    drawn = opened(data, "webp")
    if isinstance(drawn, str):
        raise ValueError(drawn)
    return _saved(drawn, "png" if drawn.hasAlphaChannel() else "jpg")


def _saved(drawn: QImage, kind: OpenedKind) -> bytes:
    formats = QImage.Format
    clear = kind == "png" and drawn.hasAlphaChannel()
    plain = drawn.convertToFormat(
        formats.Format_ARGB32 if clear else formats.Format_RGB32
    )
    if plain.isNull():
        raise ValueError(_NO_COPY)
    # Made from the pixels alone: a converted picture keeps the file's words and
    # colour profile, and would save them.
    bare = QImage(
        plain.constBits(),
        plain.width(),
        plain.height(),
        plain.bytesPerLine(),
        plain.format(),
    )
    out = QBuffer()
    out.open(QIODevice.OpenModeFlag.WriteOnly)
    writer = QImageWriter(out, kind.encode())
    if kind == "jpg":
        writer.setQuality(_QUALITY)
    if not writer.write(bare):
        raise ValueError(_NO_COPY)
    return bytes(out.data().data())
