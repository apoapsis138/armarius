"""The season medallions, drawn: six sets of roundels, each a painter keyed by
its set (a Strategy), all drawn in code.

The glass, enamel, wax and illumination keep their own pigments on either
theme, as the illuminated initial does; only the rings and ink of the
quieter sets, and the present season's glow, follow the theme. Craft and
seal painter modules load lazily on first draw so starting the app on the
Saga shelf does not import them.

Screens draw a season through `paint` or the Medallion widget.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from functools import cache
from typing import Literal

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QImage,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QHBoxLayout, QWidget

from ..records import MEDALLION_SETS, STAINED_GLASS, MedallionSet, Season
from . import image_cache
from .plain_text import set_plain_tooltip
from .style.ornaments import SeasonHeadpiece
from .style.paper import shade
from .style.tokens import LABEL
from .themes import DRAWN, Palette

__all__ = [
    "ROOM",
    "STAINED_GLASS",
    "Medallion",
    "Painter",
    "SeasonHeadpiece",
    "beside",
    "duotone",
    "empty_seal",
    "figure_medallion",
    "member_seal",
    "numbered",
    "paint",
]

Painter = Callable[[QPainter, QPointF, float, Season | Literal[""], int, Palette], None]


def _load_craft(name: str) -> Painter:
    # start-up: load medallion craft painters only when a medallion draws.
    from . import medallion_crafts

    painter: Painter = getattr(medallion_crafts, name)
    return painter


def _load_seal(name: str) -> Painter:
    # start-up: load wax/hours/pen medallion painters only when drawn.
    from . import medallion_seals

    painter: Painter = getattr(medallion_seals, name)
    return painter


_PAINTER_LOADERS: dict[MedallionSet, Callable[[], Painter]] = {
    "stained_glass": lambda: _load_craft("stained_glass"),
    "illuminated": lambda: _load_craft("illuminated"),
    "enamel": lambda: _load_craft("enamel"),
    "wax_seal": lambda: _load_seal("wax_seal"),
    "book_of_hours": lambda: _load_seal("book_of_hours"),
    "pen_and_wash": lambda: _load_seal("pen_and_wash"),
}

_PAINTER_CACHE: dict[MedallionSet, Painter] = {}


def _painter_for(key: str) -> Painter:
    target: MedallionSet = key if key in MEDALLION_SETS else STAINED_GLASS
    found = _PAINTER_CACHE.get(target)
    if found is None:
        found = _PAINTER_CACHE[target] = _PAINTER_LOADERS[target]()
    return found


def member_seal(
    g: QPainter, c: QPointF, r: float, mark: QPixmap | None, initial: str
) -> None:
    """A magus's seal on a charter, pressed in red wax."""
    # start-up: load wax seal painter only when pressing or drawing a seal.
    from .medallion_seals import member_seal as _member_seal

    _member_seal(g, c, r, mark, initial)


def empty_seal(g: QPainter, c: QPointF, r: float, p: Palette) -> None:
    """Where a member who hasn't sworn yet would seal: a dashed ring."""
    # start-up: load wax seal painter only when drawing a charter seal.
    from .medallion_seals import empty_seal as _empty_seal

    _empty_seal(g, c, r, p)


@cache
def _roundels() -> dict[MedallionSet, tuple[QColor, QColor, QColor, QColor]]:
    # start-up: load medallion pigments only when drawing numbered medallions.
    from .medallion_emblems import (
        COPPER,
        LEAD,
    )

    # start-up: load the pigments only when drawing medallions.
    from .style.pigment_colours import (
        GOLD_DARK,
        INK,
        LAPIS,
        LAPIS_DEEP,
        VERMILION,
        VERMILION_DEEP,
        WHITE,
    )

    return {
        "stained_glass": (QColor(DRAWN["glass-gold"]), LAPIS.lighter(210), LEAD, INK),
        "illuminated": (VERMILION, LAPIS, GOLD_DARK, WHITE),
        "wax_seal": (VERMILION_DEEP, LAPIS_DEEP, VERMILION_DEEP.darker(140), WHITE),
        "enamel": (LAPIS, VERMILION, COPPER, WHITE),
        "book_of_hours": (LAPIS, VERMILION, GOLD_DARK, WHITE),
        "pen_and_wash": (WHITE, WHITE, INK, INK),
    }


def paint(
    painter: QPainter,
    key: str,
    centre: QPointF,
    radius: float,
    season: Season | Literal[""],
    year: int,
    p: Palette,
    *,
    now: bool = False,
) -> None:
    """Draw the season's medallion of set `key` (stained glass for an
    unknown one); the present season glows behind it in the theme's gilt."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    if now:
        glow = QRadialGradient(centre, radius * 1.6)
        glow.setColorAt(0.55, shade(p["accent"], 120))
        glow.setColorAt(1, shade(p["accent"], 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(glow))
        painter.drawEllipse(centre, radius * 1.6, radius * 1.6)
    _painter_for(key)(painter, centre, radius, season, year, p)
    painter.restore()


def numbered(
    painter: QPainter,
    key: str,
    centre: QPointF,
    radius: float,
    number: int,
    side: int,
    season: Season | Literal[""],
    year: int,
    p: Palette,
    *,
    now: bool = False,
) -> None:
    """A medallion of set `key` for the season, with a roundel over its
    heart carrying `number`: an Initiative in a fight's order of blows.
    The roundel's ground tells the two sides apart (the second side's
    number is in vermilion where the set has one ground)."""
    # start-up: load medallion font and pigments only when drawing numbered medallions.
    from .medallion_emblems import (
        medallion_font,
    )

    # start-up: load the pigments only when drawing medallions.
    from .style.pigment_colours import (
        VERMILION,
    )

    paint(painter, key, centre, radius, season, year, p, now=now)
    roundels = _roundels()
    style: MedallionSet = key if key in MEDALLION_SETS else STAINED_GLASS
    first, second, rim, ink = roundels[style]
    ground = first if side == 0 else second
    if key == "pen_and_wash" and side:
        ink = VERMILION
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    r = radius * 0.6
    shine = QRadialGradient(centre - QPointF(r * 0.3, r * 0.3), r * 1.4)
    shine.setColorAt(0, ground.lighter(125))
    shine.setColorAt(1, ground)
    painter.setBrush(QBrush(shine))
    painter.setPen(QPen(rim, max(1.0, radius * 0.07)))
    painter.drawEllipse(centre, r, r)
    painter.setPen(ink)
    painter.setFont(medallion_font(max(8.0, radius * 0.5), bold=True))
    painter.drawText(
        QRectF(centre.x() - r, centre.y() - r, 2 * r, 2 * r),
        Qt.AlignmentFlag.AlignCenter,
        str(number),
    )
    painter.restore()


def duotone(image: QImage, tone: QColor) -> QImage:
    """`image` in shades of `tone` alone: deep where it was dark, pale
    where it was light, its own transparency kept."""
    out = image.convertToFormat(QImage.Format.Format_Grayscale8).convertToFormat(
        QImage.Format.Format_ARGB32_Premultiplied
    )
    out.setDevicePixelRatio(image.devicePixelRatio())
    g = QPainter(out)
    g.setCompositionMode(QPainter.CompositionMode.CompositionMode_Screen)
    g.fillRect(out.rect(), tone.darker(260))
    g.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
    g.fillRect(out.rect(), tone.lighter(165))
    g.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
    g.drawImage(QPointF(), image)
    g.end()
    return out


def figure_medallion(
    painter: QPainter,
    key: str,
    centre: QPointF,
    radius: float,
    value: str,
    tone: QColor,
    year: int,
    p: Palette,
) -> None:
    """A figure (an aura, a Loyalty) as a numbered medallion of set `key`
    wholly in `tone`, so its colour says what the figure is or how it
    stands, never the season. The set's Spring medallion gives the shape."""
    # start-up: load medallion font and pigments only when drawing figure medallions.
    from .medallion_emblems import (
        medallion_font,
    )

    # start-up: load the pigments only when drawing medallions.
    from .style.pigment_colours import (
        WHITE,
    )

    scale = max(1.0, painter.device().devicePixelRatioF())
    reach = math.ceil(radius * ROOM / 2)
    art = QImage(
        math.ceil(2 * reach * scale),
        math.ceil(2 * reach * scale),
        QImage.Format.Format_ARGB32_Premultiplied,
    )
    art.fill(0)
    g = QPainter(art)
    g.scale(scale, scale)
    paint(g, key, QPointF(reach, reach), radius, "Spring", year, p)
    g.end()
    art.setDevicePixelRatio(scale)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.drawImage(centre - QPointF(reach, reach), duotone(art, tone))
    r = radius * 0.6
    shine = QRadialGradient(centre - QPointF(r * 0.3, r * 0.3), r * 1.4)
    shine.setColorAt(0, tone.lighter(125))
    shine.setColorAt(1, tone)
    painter.setBrush(QBrush(shine))
    painter.setPen(QPen(tone.darker(150), max(1.0, radius * 0.07)))
    painter.drawEllipse(centre, r, r)
    # A pale tone takes dark ink, so the number keeps its contrast.
    painter.setPen(tone.darker(320) if tone.lightnessF() > 0.6 else WHITE)
    painter.setFont(medallion_font(max(8.0, radius * 0.5), bold=True))
    painter.drawText(
        QRectF(centre.x() - r, centre.y() - r, 2 * r, 2 * r),
        Qt.AlignmentFlag.AlignCenter,
        value,
    )
    painter.restore()


#: The room a medallion needs, in radii across: the illuminated set's ivy
#: reaches 1.47 r from the centre and the present season's glow 1.53 r.
ROOM = 3.35


def _medallion_pixmap(
    drawn_as: str,
    radius: float,
    season: Season | Literal[""],
    year: int,
    p: Palette,
    now: bool,
    side: int,
    ratio: float,
) -> QPixmap:
    key = (
        _medallion_pixmap,
        drawn_as,
        radius,
        season,
        year,
        p.name,
        p.dark,
        p.ruled,
        p["accent"],
        p["foreground"],
        p["background"],
        now,
        side,
        ratio,
    )

    def draw() -> QPixmap:
        picture = QPixmap(round(side * ratio), round(side * ratio))
        picture.fill(Qt.GlobalColor.transparent)
        picture.setDevicePixelRatio(ratio)
        g = QPainter(picture)
        g.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint(
            g, drawn_as, QPointF(side / 2, side / 2), radius, season, year, p, now=now
        )
        g.end()
        return picture

    return image_cache.IMAGES.kept(key, draw)


class Medallion(QWidget):
    """One season's medallion in the set `drawn_as`,
    `radius` across with room round it for any set's ivy and the present
    season's glow; with its name under it when `caption`."""

    def __init__(
        self,
        season: Season | Literal[""],
        year: int,
        p: Palette,
        *,
        radius: float = 31,
        now: bool = False,
        caption: bool = False,
        drawn_as: str = STAINED_GLASS,
    ) -> None:
        super().__init__()
        self.year, self.p = year, p
        self.season: Season | Literal[""] = season
        self.drawn_as, self.now, self.caption = drawn_as, now, caption
        self.set_radius(radius)
        set_plain_tooltip(self, f"{season} {year}" + (" (now)" if now else ""))

    def set_radius(self, radius: float) -> None:
        """Draw it `radius` across, its room round it growing or shrinking
        with it."""
        self.radius = radius
        side = math.ceil(radius * ROOM)
        self.setFixedSize(side, side + 20 if self.caption else side)
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = self.width()
        ratio = max(1.0, self.devicePixelRatioF())
        painter.drawPixmap(
            0,
            0,
            _medallion_pixmap(
                self.drawn_as,
                self.radius,
                self.season,
                self.year,
                self.p,
                self.now,
                side,
                ratio,
            ),
        )
        if self.caption:
            # start-up: load medallion font only when drawing a captioned medallion.
            from .medallion_emblems import medallion_font

            painter.setPen(QColor(self.p["heading"] if self.now else self.p["label"]))
            f = medallion_font(LABEL.size, bold=self.now)
            f.setCapitalization(QFont.Capitalization.SmallCaps)
            painter.setFont(f)
            painter.drawText(
                QRectF(0, side - 4, side, 22),
                Qt.AlignmentFlag.AlignCenter,
                f"{self.season} {self.year}",
            )
        painter.end()


def beside(medallion: QWidget, widget: QWidget, *, gap: int = 8) -> QWidget:
    """A row: `medallion`, then `widget` (a heading), centred on each other."""
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(gap)
    row.addWidget(medallion, 0, Qt.AlignmentFlag.AlignVCenter)
    row.addWidget(widget, 1, Qt.AlignmentFlag.AlignVCenter)
    return box
