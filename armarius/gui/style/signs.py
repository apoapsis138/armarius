"""Watermark ink and light-part extraction for raster sigils."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPixmap

from ...style.palettes import Palette
from ..image_cache import cached_image

#: Linear luminance weights scaled to 0..255 so byte math stays in integers.
_R_WEIGHT = tuple(0.2126 * c / 255 for c in range(256))
_G_WEIGHT = tuple(0.7152 * c / 255 for c in range(256))
_B_WEIGHT = tuple(0.0722 * c / 255 for c in range(256))


def watermark_ink(p: Palette) -> str:
    """The colour a watermark is drawn in on `p`'s page: the paper's sheen
    on a light page, its shade on a dark one, away from the text's ink."""
    return p["shadow"] if p.dark else p["paper-sheen"]


@cached_image
def lit_sign(path: Path, colour: str, side: int, ratio: float) -> QPixmap:
    """The light parts of the picture at `path` (the Order's sigil: gold
    serpents on a dark ground) as one colour, `colour`, `side` pixels
    square: each pixel let through as far as it is light, so the dark
    ground and the outlines fall away and only the figure is left."""
    full = round(side * ratio)
    picture = (
        QImage(str(path))
        .scaled(
            full,
            full,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        .convertToFormat(QImage.Format.Format_ARGB32)
    )
    width, height = picture.width(), picture.height()
    stride, raw = picture.bytesPerLine(), bytes(picture.constBits())
    ink = QColor(colour)
    blue, green, red = ink.blue(), ink.green(), ink.red()
    little = sys.byteorder == "little"
    pixel = bytes((blue, green, red, 0) if little else (0, red, green, blue))
    pixels = bytearray(pixel * (width * height))
    rw, gw, bw = _R_WEIGHT, _G_WEIGHT, _B_WEIGHT
    alphas = bytearray(width * height)
    row_len = width * 4
    for y in range(height):
        row = raw[y * stride : y * stride + row_len]
        if little:
            bs, gs, rs, a_in = row[0::4], row[1::4], row[2::4], row[3::4]
        else:
            a_in, rs, gs, bs = row[0::4], row[1::4], row[2::4], row[3::4]
        base = y * width
        for x, (r, g, b, a) in enumerate(zip(rs, gs, bs, a_in, strict=True)):
            if a == 0:
                continue
            light = rw[r] + gw[g] + bw[b]
            if light <= 0.3:
                continue
            lit = 1.0 if light >= 0.75 else (light - 0.3) / 0.45
            alphas[base + x] = round(a * lit)
    pixels[3 if little else 0 :: 4] = alphas
    sign = QImage(bytes(pixels), width, height, 4 * width, QImage.Format.Format_ARGB32)
    result = QPixmap.fromImage(sign.copy())
    result.setDevicePixelRatio(ratio)
    return result
