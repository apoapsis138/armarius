"""The season medallions, drawn: six sets of roundels, each a painter keyed by its set (a Strategy), all drawn in code.

The glass, enamel, wax and illumination keep their own pigments on either
theme, as the illuminated initial does; only the rings and ink of the
quieter sets, and the present season's glow, follow the theme.

Screens draw a season through `paint` or the Medallion widget.
"""

from __future__ import annotations

import math
from collections.abc import Callable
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
    QRadialGradient,
)
from PySide6.QtWidgets import QHBoxLayout, QWidget

from ..records import Season
from .medallion_crafts import ENAMEL, GLASS, enamel, illuminated, stained_glass
from .medallion_emblems import (
    COPPER,
    GOLD,
    GOLD_DARK,
    GOLD_LIGHT,
    INK,
    LAPIS,
    LAPIS_DEEP,
    LATIN,
    LEAD,
    STAINED_GLASS,
    VERDIGRIS,
    VERMILION,
    VERMILION_DEEP,
    WHITE,
    emblem,
    medallion_font,
    roman,
)
from .medallion_seals import (
    MEMBER_WAX,
    SKY,
    WASH,
    WAX,
    book_of_hours,
    empty_seal,
    member_seal,
    pen_and_wash,
    wax_seal,
)
from .plain_text import set_plain_tooltip
from .style.ornaments import Headpiece
from .style.paper import shade
from .style.tokens import LABEL
from .themes import DRAWN, Palette

__all__ = [
    "COPPER",
    "ENAMEL",
    "GLASS",
    "GOLD",
    "GOLD_DARK",
    "GOLD_LIGHT",
    "INK",
    "LAPIS",
    "LAPIS_DEEP",
    "LATIN",
    "LEAD",
    "MEMBER_WAX",
    "PAINTERS",
    "ROOM",
    "ROUNDELS",
    "SKY",
    "STAINED_GLASS",
    "VERDIGRIS",
    "VERMILION",
    "VERMILION_DEEP",
    "WASH",
    "WAX",
    "WHITE",
    "Medallion",
    "Painter",
    "SeasonHeadpiece",
    "beside",
    "book_of_hours",
    "duotone",
    "emblem",
    "empty_seal",
    "enamel",
    "figure_medallion",
    "illuminated",
    "member_seal",
    "numbered",
    "paint",
    "pen_and_wash",
    "roman",
    "stained_glass",
    "wax_seal",
]

Painter = Callable[[QPainter, QPointF, float, Season | Literal[""], int, Palette], None]

PAINTERS: dict[str, Painter] = {
    "stained_glass": stained_glass,
    "illuminated": illuminated,
    "wax_seal": wax_seal,
    "enamel": enamel,
    "book_of_hours": book_of_hours,
    "pen_and_wash": pen_and_wash,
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
    PAINTERS.get(key, stained_glass)(painter, centre, radius, season, year, p)
    painter.restore()


#: The roundel a numbered medallion carries, for each set: the first
#: side's ground, the second side's, the rim, and the number's ink.
ROUNDELS: dict[str, tuple[QColor, QColor, QColor, QColor]] = {
    "stained_glass": (QColor(DRAWN["glass-gold"]), LAPIS.lighter(210), LEAD, INK),
    "illuminated": (VERMILION, LAPIS, GOLD_DARK, WHITE),
    "wax_seal": (VERMILION_DEEP, LAPIS_DEEP, VERMILION_DEEP.darker(140), WHITE),
    "enamel": (LAPIS, VERMILION, COPPER, WHITE),
    "book_of_hours": (LAPIS, VERMILION, GOLD_DARK, WHITE),
    "pen_and_wash": (WHITE, WHITE, INK, INK),
}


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
    paint(painter, key, centre, radius, season, year, p, now=now)
    first, second, rim, ink = ROUNDELS.get(key, ROUNDELS[STAINED_GLASS])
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
        paint(
            painter,
            self.drawn_as,
            QPointF(side / 2, side / 2),
            self.radius,
            self.season,
            self.year,
            self.p,
            now=self.now,
        )
        if self.caption:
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


class SeasonHeadpiece(Headpiece):
    """The window's headpiece band, with the saga's present season at its
    centre in place of the hedera (the plain band while no saga is open).
    The band is tall enough that no set's medallion is clipped: without
    the glow, every set stays within 1.06 r of its centre up and down, and
    the illuminated set's ivy within 1.47 r to the sides, inside the dots."""

    HEIGHT = 46
    RADIUS = 17.0
    #: How far out from the centre the dots sit beside the medallion.
    INNER = math.ceil(RADIUS * 1.47) + 8

    def __init__(self, p: Palette) -> None:
        super().__init__(p)
        #: The open saga's season and year; None while no saga is open.
        self.date: tuple[Season, int] | None = None

    def draw(self, painter: QPainter, width: float, cy: float) -> None:
        if self.date is None:
            super().draw(painter, width, cy)
            return
        paint(
            painter,
            STAINED_GLASS,
            QPointF(width / 2, cy),
            self.RADIUS,
            *self.date,
            self.p,
        )
        self.band(painter, width, cy, self.INNER)
