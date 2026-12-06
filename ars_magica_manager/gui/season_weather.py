"""The seasons' weather on the season dial's gilt leaf: spring's
dandelion seeds and petals, autumn's maple leaves and winter's snow,
drifting from upper right to lower left (the way the wheel turns),
clipped to the leaf and fainter where they pass over the season's name;
and summer's heat shimmer, rippling the lower leaf.

`WEATHER` keys each season to its weather: the shapes that Fall in it,
or a Shimmer. Each makes itself ready for one dial (`weather`), and the
dial draws whichever it is the same way: `paint` lays it over the leaf's
paper, and `through` draws the leaf's painting through it (a falling
weather leaves it as it is; the shimmer ripples it).

Each falling shape is drawn once to a picture when the dial opens, as
its medallions are, then placed, turned and faded on every frame. Each
shape gets its share of the pieces by weight; how they are mixed and
where each piece is come from a random draw seeded by the season, so the
dial looks the same at a given moment every time it turns.

The Season weather setting (`shown`, kept in this computer's settings)
leaves the weather out: the wheel turns on a bare leaf.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass
from itertools import accumulate
from typing import Literal, Protocol

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)

from .. import settings
from ..models import Season
from ..style.palettes import (
    HEAT_HAZE,
    MAPLE_LEAVES,
    PETALS,
    SEED_BODY,
    SEED_EDGE,
    SEED_STALK,
    SEED_TUFT,
    SNOW,
    SNOW_EDGE,
    SNOWFLAKE,
    SNOWFLAKE_EDGE,
)

#: The grid a shape is drawn on: its outline fills the middle 40 x 40,
#: with room round it for a stem or a stroke.
GRID = 48
OUTLINE = 40

#: How many pieces fall in a season's weather.
COUNT = 46
#: How fast a piece falls, in pixels a second on a full-size leaf (a
#: piece's own speed scales it), and how far left it drifts for each
#: pixel down.
FALL = 135.0
DRIFT = 0.8
#: How far a piece sways to each side, in pixels, and how fast.
SWAY = 6.0
SWAY_RATE = 2.4
#: How fast a piece turns, in degrees a second at most.
SPIN = 96.0
#: The width of the leaf the sizes are given for; a smaller leaf (a
#: small window) shrinks them with it.
FULL_LEAF = 440.0
#: The gilt border inside the leaf's edge, which the weather stays within.
BORDER = 14.0
#: How much fainter a piece is over the season's name, once it is shown.
HUSH = 0.65
#: How tall each strip of the shimmering leaf is, in device pixels.
STRIP = 2

Draw = Callable[[QPainter, bool], None]
#: Paints the leaf's painting: the leaf and all on it.
Leaf = Callable[[QPainter], None]
#: A season's own sound, by its cue in artwork.SOUNDS.
SeasonCue = Literal["spring", "summer", "autumn", "winter"]


@dataclass(frozen=True)
class Shape:
    """One kind of piece: how it is drawn on the GRID (on a dark theme or
    a light one), how big it falls (pixels across its outline, on a
    full-size leaf), how often it falls among its weather's shapes, and,
    for a piece that stays upright, how far it rocks to each side in
    degrees (a piece with no rock tumbles)."""

    draw: Draw
    smallest: float
    largest: float
    weight: int = 1
    rock: float = 0.0


# -- the shapes --


def _round_pen(colour: str, width: float) -> QPen:
    """A pen with round ends and corners, as every shape here is drawn."""
    return QPen(
        QColor(colour),
        width,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )


#: A maple leaf, five lobes on a 40 x 40 grid, its stem and veins.
MAPLE_OUTLINE = [
    (20, 36), (13, 38), (15, 33), (6, 33), (9, 28), (3, 24), (8, 22),
    (2, 16), (8, 16), (7, 11), (14, 15),
    (12, 6), (16, 8), (20, 0), (24, 8), (28, 6),
    (26, 15), (33, 11), (32, 16), (38, 16),
    (32, 22), (37, 24), (31, 28), (34, 33), (25, 33), (27, 38),
]  # fmt: skip
MAPLE_VEINS = [
    ((20, 35), (20, 4)), ((20, 22), (16, 16)), ((20, 17), (24, 11)),
    ((20, 35), (5, 17)), ((12, 26), (7, 24)), ((20, 35), (35, 17)),
    ((28, 26), (33, 24)), ((20, 35), (8, 32)), ((20, 35), (32, 32)),
]  # fmt: skip


def _maple(fill: str, vein: str, stem: str) -> Draw:
    """A maple leaf in `fill`, its veins and stem in darker shades."""

    def draw(painter: QPainter, dark: bool) -> None:
        # The leaf's middle (20, 22) at the grid's.
        painter.translate(4, 2)
        painter.setPen(_round_pen(stem, 2.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        stalk = QPainterPath(QPointF(20, 35))
        stalk.quadTo(QPointF(19, 42), QPointF(14, 46))
        painter.drawPath(stalk)
        outline = QPainterPath(QPointF(*MAPLE_OUTLINE[0]))
        for point in MAPLE_OUTLINE[1:]:
            outline.lineTo(QPointF(*point))
        outline.closeSubpath()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(fill))
        painter.drawPath(outline)
        painter.setPen(_round_pen(vein, 1.0))
        for start, end in MAPLE_VEINS:
            painter.drawLine(QPointF(*start), QPointF(*end))

    return draw


def _arms(painter: QPainter, colour: str, width: float) -> None:
    painter.setPen(_round_pen(colour, width))
    painter.save()
    painter.translate(GRID / 2, GRID / 2)
    for _arm in range(6):
        painter.drawLine(QPointF(0, 0), QPointF(0, -18))
        painter.drawLine(QPointF(0, -12), QPointF(-4, -15))
        painter.drawLine(QPointF(0, -12), QPointF(4, -15))
        painter.drawLine(QPointF(0, -7), QPointF(-3, -9.5))
        painter.drawLine(QPointF(0, -7), QPointF(3, -9.5))
        painter.rotate(60)
    painter.setBrush(QBrush(QColor(colour)))
    painter.drawEllipse(QPointF(0, 0), 2.2, 2.2)
    painter.restore()


def _flake(painter: QPainter, dark: bool) -> None:
    """A snowflake: six arms with V branches and a dot at the
    middle, with an under-stroke on a light theme to show on pale paper."""
    if not dark:
        _arms(painter, SNOWFLAKE_EDGE, 3.4)
    _arms(painter, SNOWFLAKE, 1.8)


def _round_flake(painter: QPainter, dark: bool) -> None:
    """A small round flake, white, edged blue-grey on a light theme."""
    edge = QColor(SNOW if dark else SNOW_EDGE)
    edge.setAlpha(170 if dark else 235)
    painter.setPen(QPen(edge, 3.0))
    painter.setBrush(QColor(SNOW))
    painter.drawEllipse(QPointF(GRID / 2, GRID / 2), 18, 18)


def _petal(fill: str, edge: str) -> Draw:
    """A petal notched at its broad end, in `fill`, edged a darker shade."""

    def draw(painter: QPainter, dark: bool) -> None:
        outline = QPainterPath(QPointF(24, 44))
        outline.cubicTo(QPointF(12, 38), QPointF(6, 22), QPointF(10, 12))
        outline.cubicTo(QPointF(13, 4), QPointF(20, 3), QPointF(24, 7))
        outline.cubicTo(QPointF(28, 3), QPointF(35, 4), QPointF(38, 12))
        outline.cubicTo(QPointF(42, 22), QPointF(36, 38), QPointF(24, 44))
        painter.setPen(_round_pen(edge, 2.5))
        painter.setBrush(QColor(fill))
        painter.drawPath(outline)

    return draw


#: A dandelion seed, drawn SEED_TALL units from the top of its tuft to
#: the tip of its seed, its middle at x SEED_MIDDLE: nine rays fanning up
#: from the hub, each ending in a dot, then the stalk from the hub down
#: to the brown seed, which runs from SEED_BODY_TOP to SEED_BODY_TIP.
SEED_TALL = 414.0
SEED_MIDDLE = 200
SEED_HUB = (SEED_MIDDLE, 145)
SEED_RAYS = [
    (91, 99), (111, 69), (126, 31), (161, 15), (200, 10),
    (239, 15), (274, 31), (289, 69), (309, 99),
]  # fmt: skip
SEED_STALK_LINE = ((200, 150), (206, 210), (204, 280), (199, 336))
SEED_BODY_TOP = 328
SEED_BODY_TIP = 410


def _seed_skeleton(painter: QPainter, tuft: str, stalk: str, grow: float) -> None:
    """The stalk in `stalk` and the tuft in `tuft`, every stroke `grow`
    units wider (the grey under-stroke is the same skeleton grown)."""
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(_round_pen(stalk, 11 + grow))
    start, *bends = (QPointF(*point) for point in SEED_STALK_LINE)
    line = QPainterPath(start)
    line.cubicTo(*bends)
    painter.drawPath(line)
    painter.setPen(_round_pen(tuft, 10 + grow))
    for end in SEED_RAYS:
        painter.drawLine(QPointF(*SEED_HUB), QPointF(*end))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(tuft))
    for end in SEED_RAYS:
        painter.drawEllipse(QPointF(*end), 14 + grow / 2, 14 + grow / 2)


def _seed(painter: QPainter, dark: bool) -> None:
    """A dandelion seed, upright: its pale tuft and stalk, outlined grey
    on a light theme to show on pale paper, and its brown seed below."""
    painter.translate(GRID / 2, (GRID - OUTLINE) / 2)
    painter.scale(OUTLINE / SEED_TALL, OUTLINE / SEED_TALL)
    painter.translate(-SEED_MIDDLE, 4)
    if not dark:
        _seed_skeleton(painter, SEED_EDGE, SEED_EDGE, 16)
    _seed_skeleton(painter, SEED_TUFT, SEED_STALK, 0)
    top = QPointF(SEED_MIDDLE, SEED_BODY_TOP)
    tip = QPointF(SEED_MIDDLE, SEED_BODY_TIP)
    swell = (SEED_BODY_TOP + SEED_BODY_TIP) / 2 - 9
    body = QPainterPath(top)
    body.quadTo(QPointF(SEED_MIDDLE + 16, swell), tip)
    body.quadTo(QPointF(SEED_MIDDLE - 16, swell), top)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(SEED_BODY))
    painter.drawPath(body)


class Weather(Protocol):
    """A season's weather made ready for one dial, drawn `ms` into the
    dial's run on the gilt `leaf` at `opacity` (0 to 1, as it comes and
    goes with the turn), and fainter by `hush` (0 to 1) over the season's
    `name`."""

    def paint(
        self,
        painter: QPainter,
        leaf: QRectF,
        ms: float,
        opacity: float,
        name: QRectF,
        hush: float,
    ) -> None:
        """Lay the weather over the leaf's paper."""
        ...

    def through(
        self,
        painter: QPainter,
        leaf: QRectF,
        ms: float,
        opacity: float,
        name: QRectF,
        hush: float,
        inside: Leaf,
    ) -> None:
        """Draw the leaf's painting, `inside`, as seen through the weather."""
        ...


@dataclass(frozen=True)
class Shimmer:
    """Heat rising from the foot of the leaf: the whole leaf, frame and
    all, ripples sideways in waves `wave` pixels apart that climb `rise`
    pixels a second, swinging up to `swing` pixels at the foot and `still`
    of that at the top, over a warm haze that deepens to `haze` (of 255)
    at the foot. Sizes are for a full-size leaf; a smaller one shrinks
    them with it. Nothing falls. `sound` is the season's cue (artwork.SOUNDS)."""

    swing: float = 3.0
    still: float = 0.15
    wave: float = 44.0
    rise: float = 34.0
    haze: int = 38
    sound: SeasonCue | None = None

    def ready(self, season: Season, dark: bool, scale: float) -> Shimmer:
        """The shimmer for one dial: nothing to draw ahead."""
        return self

    def _room(self, leaf: QRectF, scale: float) -> int:
        """How far, in device pixels at `scale`, the leaf's rows may swing."""
        return math.ceil(self.swing * min(1.0, leaf.width() / FULL_LEAF) * scale) + 1

    def _area(self, leaf: QRectF, scale: float) -> QRect:
        """What shimmers: the leaf, with room either side for its edges to
        swing into, in whole device pixels at `scale`, so the strips laid
        on it meet the rest exactly."""
        if leaf.isEmpty():
            return QRect()
        room = self._room(leaf, scale)
        left = math.floor(leaf.left() * scale) - room
        right = math.ceil(leaf.right() * scale) + room
        first, last = math.floor(leaf.top() * scale), math.ceil(leaf.bottom() * scale)
        return QRect(left, first, right - left, last - first)

    def paint(
        self,
        painter: QPainter,
        leaf: QRectF,
        ms: float,
        opacity: float,
        name: QRectF,
        hush: float,
    ) -> None:
        if opacity <= 0 or self.haze <= 0 or leaf.isEmpty():
            return
        # Deepening towards the foot.
        haze = QLinearGradient(leaf.topLeft(), leaf.bottomLeft())
        warm = QColor(HEAT_HAZE)
        warm.setAlpha(0)
        haze.setColorAt(0.0, warm)
        warm.setAlpha(round(self.haze * opacity))
        haze.setColorAt(1.0, warm)
        painter.fillRect(leaf, haze)

    def swing_at(self, leaf: QRectF, y: float, ms: float) -> float:
        """How far the row at `y` swings sideways `ms` into the run, in
        pixels at full strength: a little at the top, most at the foot."""
        if leaf.height() <= 0 or leaf.width() <= 0:
            return 0.0
        down = min(1.0, max(0.0, (y - leaf.top()) / leaf.height()))
        depth = self.still + (1.0 - self.still) * down**3
        fit = min(1.0, leaf.width() / FULL_LEAF)
        # Two waves, the second shorter and quicker, so the ripple never
        # looks like one regular wave; the phase grows downwards, so the
        # crests climb.
        climbed = y - leaf.top() + self.rise * fit * ms / 1000
        across = 0.7 * math.sin(
            math.tau * climbed / (self.wave * fit)
        ) + 0.3 * math.sin(math.tau * 1.7 * climbed / (self.wave * fit) + 1.3)
        return self.swing * fit * depth * across

    def through(
        self,
        painter: QPainter,
        leaf: QRectF,
        ms: float,
        opacity: float,
        name: QRectF,
        hush: float,
        inside: Leaf,
    ) -> None:
        scale = _scale(painter)
        area = self._area(leaf, scale)
        if opacity <= 0 or area.isEmpty():
            inside(painter)
            return
        shown = _logical(area, scale)
        # All but the leaf drawn straight on, as it is (the wheel may reach
        # past the leaf in a small window).
        painter.save()
        painter.setClipPath(
            _without(
                QRectF(-EVERYWHERE, -EVERYWHERE, 2 * EVERYWHERE, 2 * EVERYWHERE), shown
            ),
            Qt.ClipOperation.IntersectClip,
        )
        inside(painter)
        painter.restore()
        # The leaf drawn to a picture, with room either side for the swing,
        # and laid back in strips STRIP device pixels tall, each moved
        # sideways by whole device pixels so it is never blurred.
        room = self._room(leaf, scale)
        picture = QImage(
            area.width() + 2 * room,
            area.height(),
            QImage.Format.Format_ARGB32_Premultiplied,
        )
        picture.fill(Qt.GlobalColor.transparent)
        picture.setDevicePixelRatio(scale)
        drawn = QPainter(picture)
        drawn.setRenderHints(painter.renderHints())
        drawn.setOpacity(painter.opacity())
        drawn.translate(-(area.left() - room) / scale, -area.top() / scale)
        inside(drawn)
        drawn.end()
        painter.save()
        # The picture already carries the dial's fade.
        painter.setOpacity(1.0)
        painter.setClipRect(shown, Qt.ClipOperation.IntersectClip)
        for row in range(0, area.height(), STRIP):
            tall = min(STRIP, area.height() - row)
            y = (area.top() + row + tall / 2) / scale
            dx = round(self.swing_at(leaf, y, ms) * opacity * scale)
            dx = max(-room, min(room, dx))
            painter.drawImage(
                QRectF(
                    shown.left(),
                    (area.top() + row) / scale,
                    shown.width(),
                    tall / scale,
                ),
                picture,
                QRectF(room - dx, row, area.width(), tall),
            )
        painter.restore()


#: Far enough every way to hold all the dial draws.
EVERYWHERE = 100_000.0


def _scale(painter: QPainter) -> float:
    """The scale of the pixels `painter` draws to (a window's backing
    store, or the picture a window is rendered to), not the window's own."""
    engine = painter.paintEngine()
    target = engine.paintDevice() if engine is not None else None
    return (target or painter.device()).devicePixelRatioF()


def _logical(pixels: QRect, scale: float) -> QRectF:
    """A rectangle of device pixels at `scale`, in the painter's units."""
    return QRectF(
        pixels.left() / scale,
        pixels.top() / scale,
        pixels.width() / scale,
        pixels.height() / scale,
    )


def _without(outer: QRectF, hole: QRectF) -> QPainterPath:
    """The rectangle `outer` with `hole` cut out of it."""
    whole, cut = QPainterPath(), QPainterPath()
    whole.addRect(outer)
    cut.addRect(hole)
    return whole.subtracted(cut)


@dataclass(frozen=True)
class Fall:
    """The shapes that fall in a season's weather (none, for a season
    with none), and the season's `sound` cue (artwork.SOUNDS)."""

    shapes: tuple[Shape, ...] = ()
    sound: SeasonCue | None = None

    def ready(self, season: Season, dark: bool, scale: float) -> Falling:
        """The fall made ready for one dial: see Falling."""
        return Falling(self.shapes, season, dark, scale)


#: Each season's weather: the shapes that fall in it, or summer's shimmer;
#: and its sound as the dial turns to it (birdsong, wind chimes, crows
#: over a breeze, a howling wind).
WEATHER: dict[Season, Fall | Shimmer] = {
    "Spring": Fall(
        (
            Shape(_seed, 24, 36, weight=2, rock=18),
            *(Shape(_petal(*shades), 9, 13) for shades in PETALS),
        ),
        sound="spring",
    ),
    "Summer": Shimmer(sound="summer"),
    "Autumn": Fall(
        tuple(Shape(_maple(*shades), 16, 27) for shades in MAPLE_LEAVES),
        sound="autumn",
    ),
    "Winter": Fall(
        (Shape(_flake, 18, 30), Shape(_round_flake, 6, 10, weight=2)),
        sound="winter",
    ),
}


def sound(season: Season) -> SeasonCue | None:
    """The cue heard as the season turns to `season` (artwork.SOUNDS), or
    None for a season with none."""
    return WEATHER.get(season, NO_WEATHER).sound


# -- the weather on one dial --


@dataclass(frozen=True)
class _Piece:
    """One falling piece: where it starts (0 to 1 across and down the
    room it falls through), its size (0 to 1, smallest to largest), its
    speed, its turn, its place in its sway, and which shape it is."""

    x: float
    y: float
    size: float
    speed: float
    spin: float
    phase: float
    shape: int


def _shares(shapes: tuple[Shape, ...], count: int) -> list[int]:
    """Which shape each of `count` pieces is, every shape getting its
    share by weight (rounded), so a weather's mix is the same each time."""
    total = sum(shape.weight for shape in shapes)
    bounds = list(accumulate(shape.weight / total for shape in shapes))
    return [
        next(i for i, bound in enumerate(bounds) if (n + 0.5) / count <= bound)
        for n in range(count)
    ]


def turn(shape: Shape, piece: _Piece, seconds: float) -> float:
    """How far `piece` is turned, in degrees, `seconds` into its fall: a
    piece that stays upright rocks with its sway; any other tumbles."""
    if shape.rock:
        return shape.rock * math.sin(piece.phase + SWAY_RATE * piece.speed * seconds)
    return math.degrees(piece.phase) + SPIN * piece.spin * seconds


def _art(shape: Shape, dark: bool, scale: float) -> QPixmap:
    """`shape` drawn once, large enough for its largest piece at `scale`."""
    side = math.ceil(shape.largest * GRID / OUTLINE * scale)
    art = QPixmap(side, side)
    art.fill(Qt.GlobalColor.transparent)
    painter = QPainter(art)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(side / GRID, side / GRID)
    shape.draw(painter, dark)
    painter.end()
    return art


def shown() -> bool:
    """Whether the Season weather setting is on (it is unless turned off)."""
    return settings.load_settings().get("season_weather", True) is not False


def set_shown(on: bool) -> None:
    """Turn the Season weather setting on or off, and remember it."""
    settings.update_settings(season_weather=on)


#: No weather: nothing falls and nothing shimmers.
NO_WEATHER = Fall()


def weather(season: Season, dark: bool, scale: float, *, on: bool = True) -> Weather:
    """`season`'s weather made ready for one dial, on a dark theme or a
    light one at the screen's `scale`; none unless `on` (the Season
    weather setting, read once by the dial)."""
    kind = WEATHER.get(season, NO_WEATHER) if on else NO_WEATHER
    return kind.ready(season, dark, scale)


class Falling:
    """`season`'s falling `shapes` made ready for one dial: drawn for a
    dark theme or a light one at the screen's `scale`, and their pieces
    placed. With no shapes, nothing falls."""

    def __init__(
        self, shapes: tuple[Shape, ...], season: Season, dark: bool, scale: float
    ) -> None:
        self.shapes = shapes
        self.art = [_art(shape, dark, scale) for shape in self.shapes]
        draw = random.Random(season)
        # Every shape its share, mixed so none always lies under the rest.
        mix = _shares(self.shapes, COUNT if self.shapes else 0)
        draw.shuffle(mix)
        self.pieces = [
            _Piece(
                x=draw.random(),
                y=draw.random(),
                size=draw.random(),
                speed=draw.uniform(0.75, 1.25),
                spin=draw.uniform(-1, 1),
                phase=draw.uniform(0, math.tau),
                shape=shape,
            )
            for shape in mix
        ]

    def paint(
        self,
        painter: QPainter,
        leaf: QRectF,
        ms: float,
        opacity: float,
        name: QRectF,
        hush: float,
    ) -> None:
        """Draw the weather `ms` into the dial's run on the gilt `leaf`,
        at `opacity`, and fainter by `hush` (0 to 1) over the `name`."""
        if opacity <= 0 or not self.pieces or leaf.isEmpty():
            return
        seconds = ms / 1000
        fit = min(1.0, leaf.width() / FULL_LEAF)
        biggest = max(shape.largest for shape in self.shapes) * fit
        room = leaf.adjusted(-biggest, -biggest, biggest, biggest)
        base = painter.opacity()
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setClipRect(
            leaf.adjusted(BORDER, BORDER, -BORDER, -BORDER),
            Qt.ClipOperation.IntersectClip,
        )
        for piece in self.pieces:
            fallen = FALL * fit * piece.speed * seconds
            x = (piece.x * room.width() - DRIFT * fallen) % room.width()
            y = (piece.y * room.height() + fallen) % room.height()
            sway = (
                SWAY * fit * math.sin(piece.phase + SWAY_RATE * piece.speed * seconds)
            )
            spot = QPointF(room.left() + x + sway, room.top() + y)
            shape = self.shapes[piece.shape]
            across = (
                shape.smallest + piece.size * (shape.largest - shape.smallest)
            ) * fit
            side = across * GRID / OUTLINE
            faint = 1.0 - HUSH * hush if name.contains(spot) else 1.0
            painter.save()
            painter.setOpacity(base * opacity * faint)
            painter.translate(spot)
            painter.rotate(turn(shape, piece, seconds))
            painter.drawPixmap(
                QRectF(-side / 2, -side / 2, side, side),
                self.art[piece.shape],
                QRectF(self.art[piece.shape].rect()),
            )
            painter.restore()
        painter.restore()

    def through(
        self,
        painter: QPainter,
        leaf: QRectF,
        ms: float,
        opacity: float,
        name: QRectF,
        hush: float,
        inside: Leaf,
    ) -> None:
        """Falling weather leaves the leaf's painting as it is."""
        inside(painter)
