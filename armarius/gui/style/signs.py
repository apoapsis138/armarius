"""A House's sign, cut from its mark: as it is drawn, in ink, or lit from
the upper left.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from ...style.palettes import Palette
from ..image_cache import cached_image


def watermark_ink(p: Palette) -> str:
    """The colour a watermark is drawn in on `p`'s page: the paper's sheen
    on a light page, its shade on a dark one, away from the text's ink."""
    return p["shadow"] if p.dark else p["paper-sheen"]


@cached_image
def _mark(path: Path, colour: str, side: int, ratio: float) -> QPixmap:
    """The SVG mark at `path` in `colour`, `side` pixels square."""
    svg = path.read_text(encoding="utf-8").replace("currentColor", colour)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    full = round(side * ratio)
    picture = QPixmap(full, full)
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, full, full))
    painter.end()
    picture.setDevicePixelRatio(ratio)
    return picture


@cached_image
def cut_sign(path: Path, colour: str, side: int, ratio: float) -> QPixmap:
    """The sign cut into the SVG mark at `path`, without the stone it is
    cut from, in `colour`, `side` pixels square. Each House's mark is a
    tile with its sign cut through it; the watermark wants only the sign,
    so the tile's ground goes and its holes are filled: the transparent
    pixels the outside cannot reach (a flood from the edge through every
    pixel short of solid) are the sign, less a border round the tile's
    edge and a ground lying along it."""
    tile = (
        _mark(path, colour, side, ratio)
        .toImage()
        .convertToFormat(QImage.Format.Format_ARGB32)
    )
    width, height = tile.width(), tile.height()
    # ARGB32 rows hold four bytes a pixel, blue first and alpha last.
    stride, raw = tile.bytesPerLine(), bytes(tile.constBits())
    alphas = [raw[y * stride + 4 * x + 3] for y in range(height) for x in range(width)]
    outside = bytearray(width * height)
    reach = [i for i in range(width * height) if _on_edge(i, width, height)]
    for i in reach:
        outside[i] = 1
    while reach:
        i = reach.pop()
        x, y = i % width, i // width
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < width and 0 <= ny < height:
                j = ny * width + nx
                if not outside[j] and alphas[j] < 250:
                    outside[j] = 1
                    reach.append(j)
    # A border cut round the tile's edge (Criamon's square) is the stone's
    # edging, not its sign: a cut-out piece lying wholly in the band round
    # the tile's edge goes.
    inset_x, inset_y = width * 0.2, height * 0.2
    # Most marks are a solid tile with the sign cut out; Mercere's is drawn
    # the other way, in dark lines on a light tile, mostly unfilled.
    line_drawn = sum(1 for a in alphas if a >= 250) < width * height * 0.5
    for start in range(width * height):
        if outside[start] or alphas[start] >= 250:
            continue
        piece, reach = [start], [start]
        outside[start] = 2
        while reach:
            i = reach.pop()
            x, y = i % width, i // width
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if 0 <= nx < width and 0 <= ny < height:
                    j = ny * width + nx
                    if not outside[j] and alphas[j] < 250:
                        outside[j] = 2
                        piece.append(j)
                        reach.append(j)
        central = any(
            inset_x <= i % width <= width - inset_x
            and inset_y <= i // width <= height - inset_y
            for i in piece
        )
        # On a mark drawn in dark lines on a light tile (Mercere's), a
        # piece lying largely along the tile's edge is the ground the sign
        # is drawn on, parted by the sign, not the sign.
        edging = sum(
            1
            for i in piece
            if not (
                inset_x <= i % width <= width - inset_x
                and inset_y <= i // width <= height - inset_y
            )
        )
        ground = line_drawn and edging > len(piece) * 0.3
        for i in piece:
            outside[i] = 3 if central and not ground else 1
    ink = QColor(colour)
    blue, green, red = ink.blue(), ink.green(), ink.red()
    pixels = bytearray(4 * width * height)
    for i, a in enumerate(alphas):
        if outside[i] != 1 and a < 255:
            pixels[4 * i : 4 * i + 4] = bytes((blue, green, red, 255 - a))
    sign = QImage(bytes(pixels), width, height, 4 * width, QImage.Format.Format_ARGB32)
    picture = QPixmap.fromImage(sign.copy())
    picture.setDevicePixelRatio(ratio)
    return picture


#: How far in from a mark's edge the frame scored round its tile reaches,
#: as a fraction of its side: a mark drawn in ink loses all it draws there.
TILE_FRAME = 0.065


@cached_image
def drawn_sign(path: Path, colour: str, side: int, ratio: float) -> QPixmap:
    """The sign drawn in ink on the light tile of the SVG mark at `path`
    (Merinita's oak in its round, Verditius's ringed hand), without the
    frame scored round the tile: the ink as drawn, less every stroke within
    TILE_FRAME of the tile's edge, in `colour`, `side` pixels square."""
    tile = (
        _mark(path, colour, side, ratio)
        .toImage()
        .convertToFormat(QImage.Format.Format_ARGB32)
    )
    width, height = tile.width(), tile.height()
    band = TILE_FRAME * min(width, height)
    ink = QColor(colour)
    blue, green, red = ink.blue(), ink.green(), ink.red()
    stride, raw = tile.bytesPerLine(), bytes(tile.constBits())
    pixels = bytearray(4 * width * height)
    alphas = [raw[y * stride + 4 * x + 3] for y in range(height) for x in range(width)]

    def edge_distance(i: int) -> int:
        x, y = i % width, i // width
        return min(x, y, width - 1 - x, height - 1 - y)

    # The frame: its strokes near the edge, and all the ink joined to them
    # within reach of the edge (where the hand's wrist meets the frame).
    # Only solid ink joins: Merinita's round all but touches the frame,
    # parted from it by a soft pixel or two.
    solid = 235
    reach = [
        i
        for i in range(width * height)
        if alphas[i] >= solid and edge_distance(i) < band * 0.9
    ]
    frame = set(reach)
    while reach:
        i = reach.pop()
        x, y = i % width, i // width
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            j = ny * width + nx
            if (
                0 <= nx < width
                and 0 <= ny < height
                and j not in frame
                and alphas[j] >= solid
                and edge_distance(j) < band * 0.9
            ):
                frame.add(j)
                reach.append(j)
    # And the frame's soft edge, a pixel round it.
    for i in list(frame):
        x, y = i % width, i // width
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < width and 0 <= ny < height:
                frame.add(ny * width + nx)
    for i in frame:
        alphas[i] = 0
    # The frame's corner pieces and its inner rule reach further in where
    # the tile is not square-cut: a stroke lying wholly near the edge goes
    # too.
    corner = 2.4 * band
    for start in range(width * height):
        if alphas[start] <= 0:
            continue
        piece, reach = [start], [start]
        alphas[start] = -alphas[start]
        while reach:
            i = reach.pop()
            x, y = i % width, i // width
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                j = ny * width + nx
                if 0 <= nx < width and 0 <= ny < height and alphas[j] > 0:
                    alphas[j] = -alphas[j]
                    piece.append(j)
                    reach.append(j)
        cornered = all(edge_distance(i) < corner for i in piece)
        for i in piece:
            if not cornered:
                pixels[4 * i : 4 * i + 4] = bytes((blue, green, red, -alphas[i]))
    sign = QImage(bytes(pixels), width, height, 4 * width, QImage.Format.Format_ARGB32)
    picture = QPixmap.fromImage(sign.copy())
    picture.setDevicePixelRatio(ratio)
    return picture


#: The least side a sign is cut out at: smaller, a mark's thin edges blur
#: into gaps the cut leaks through, so a small sign is cut at this size
#: and scaled down.
CUT_SIDE = 120


@cached_image
def scaled_sign(
    cut: Callable[[Path, str, int, float], QPixmap], path: Path, colour: str, side: int
) -> QPixmap:
    """The sign `cut` from the mark at `path`, scaled smoothly down to
    `side` pixels square."""
    sign = cut(path, colour, CUT_SIDE, 2.0)
    ratio = sign.devicePixelRatio()
    full = round(side * ratio)
    small = sign.scaled(
        full,
        full,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    small.setDevicePixelRatio(ratio)
    return small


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
    pixels = bytearray(4 * width * height)
    for y in range(height):
        for x in range(width):
            b, g, r, a = raw[y * stride + 4 * x : y * stride + 4 * x + 4]
            light = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255
            lit = min(1.0, max(0.0, (light - 0.3) / 0.45))
            i = 4 * (y * width + x)
            pixels[i : i + 4] = bytes((blue, green, red, round(a * lit)))
    sign = QImage(bytes(pixels), width, height, 4 * width, QImage.Format.Format_ARGB32)
    result = QPixmap.fromImage(sign.copy())
    result.setDevicePixelRatio(ratio)
    return result


def _on_edge(i: int, width: int, height: int) -> bool:
    x, y = i % width, i // width
    return x in (0, width - 1) or y in (0, height - 1)
