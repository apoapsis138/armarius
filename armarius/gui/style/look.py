"""How a theme paints a page: Scriptorum's look, and the base the
House families' are built on.

`Look.paint_page` is a Template Method: it lays down the steps every page
is painted in (the paper with its texture, the margins, the shading
toward the edges, the frame and its corners) and each step is a method a
family or a House fills in; `Look.tailpiece` is another, closing each
chapter on the House's sign between the family's rules (`tail_flank`).
Scriptorum's own look is the base class. A House family (True Lineage,
Mystery Cult, Societas) gives its Houses one form: the frame, its corners,
the rules under headings, the headpiece, the rules flanking the sign, the
heading type and the initials. A House theme is a family's subclass that
adds only its texture, and is given its colours (a Palette, data in
style.palettes) and its mark.

A texture is drawn from a seeded random, so it is the same every time.

Text keeps its contrast on a House's texture: the texture is drawn
fainter behind the text, as faint as it must be for every text colour to
stand READABLE against the darkest of the page (vellum.worst_ground), and
whole in the margins round the page.
"""

from __future__ import annotations

import random
from collections import OrderedDict
from collections.abc import Callable, Mapping
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetricsF,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
    QRegion,
)

from ...style import fonts
from ...style.palettes import (
    PIGMENTS,
    READABLE,
    TEXT,
    Palette,
    contrast,
    for_mode,
    in_brightness,
    mixed,
    theme_of,
)
from .. import image_cache, pictures
from . import flourish
from .flourish import fading
from .vellum import TILE, laid_paper, shade, worst_ground

#: The width of gilt_hairline's gold line, and how far across a letter
#: (as a fraction of its width, from its left) the gold fades out.
_HAIRLINE, _HAIRLINE_REACH = 1.7, 0.55


def gilt_hairline(painter: QPainter, shape: QPainterPath, p: Palette) -> None:
    """Gild the outline of `shape`, one filled letter, with a gold hairline
    along its left edges that fades out across it, as light catches
    raised gold. It shines up to white gold; on a dark page, where the
    letter is gold already, it starts at white to show."""
    gold = QColor(PIGMENTS["gold"])
    gold_light = QColor(PIGMENTS["gold-light"])
    white = QColor(PIGMENTS["lead-white"])
    box = shape.boundingRect()
    edge = QLinearGradient(box.left(), 0, box.left() + box.width() * _HAIRLINE_REACH, 0)
    edge.setColorAt(0.0, white if p.dark else gold_light)
    edge.setColorAt(0.4, gold_light)
    edge.setColorAt(0.7, gold)
    edge.setColorAt(1.0, QColor(gold.red(), gold.green(), gold.blue(), 0))
    painter.strokePath(shape, QPen(QBrush(edge), _HAIRLINE))


#: The kinds of page: the main window's body, a dialog's sheet, and a
#: page with no frame (a card's, a picture's).
WINDOW, DIALOG, PLAIN = "window", "dialog", "plain"


#: How far in from a page's edge its frame is drawn, and how wide the
#: margin a texture is kept whole in.
FRAME_INSET, MARGIN = 4.0, 30


#: The House's sign closing a chapter: the side it is drawn at, and how far
#: down the tailpiece its centre sits, in pixels.
MARK_SIDE, TAIL_Y = 30, 24


#: The Inspector's watermark: its widest side in pixels, and the most it
#: is let through (0 to 1).
WATERMARK_SIDE, WATERMARK = 220, 0.35

#: Maximum cached custom watermark opacities retained per Look instance.
_MAX_WATERMARKS = 16

type _PaletteKey = tuple[str, bool, bool, tuple[tuple[str, str], ...]]


def _palette_key(p: Palette) -> _PaletteKey:
    return (p.name, p.dark, p.ruled, tuple(p.colours.items()))


def wrapped(
    painter: QPainter, draw_at: QPointF, draw: Callable[[QPainter, QPointF], None]
) -> None:
    """Call `draw(painter, origin)` at `draw_at` and again a tile across
    each edge, so a texture's strokes meet seamlessly from tile to tile."""
    for dx in (-TILE, 0, TILE):
        for dy in (-TILE, 0, TILE):
            draw(painter, draw_at + QPointF(dx, dy))


class Look:
    """Scriptorum's look: laid paper and printer's ornaments in gilt, no
    frame on the window, a ruled edge and corner flourishes on a dialog.
    The base the House families vary step by step."""

    #: The section headings' typeface.
    heading_family: str = fonts.SERIF
    #: The big titles' typeface (a sheet's name, a dialog's title).
    title_family: str = fonts.SERIF
    #: Whether a heading asked for in small capitals is set in them (not
    #: blackletter, whose made-up small capitals are hard to read).
    small_caps = True
    #: Whether every section heading is set in small capitals, asked or not.
    always_small_caps = False
    #: The palette key a section heading is inked in.
    heading_ink = "foreground"
    #: Whether the form's own pieces (its frame) are drawn on the window.
    frames_window = False
    #: Whether a passage opens on its initial painted as a name's is
    #: (paint_initial), not on a plain letter in the display face.
    paints_passage_initials = False

    def __init__(
        self,
        mark: Path | None = None,
        watermark: Path | None = None,
        *,
        sign_mark: Path | None = None,
    ) -> None:
        #: The House's mark (an SVG), shown in Settings and printed sheets, or None.
        self.mark = mark
        #: The borderless House sign SVG closing each chapter and watermarked
        #: in the Inspector, falling back to `mark` when omitted, or None.
        self.sign_mark = sign_mark if sign_mark is not None else mark
        #: A picture watermarked in the Inspector by its light parts when
        #: there is no House mark (Scriptorum's: the Order's sigil), or
        #: None.
        self.watermark = watermark
        self._watermarks: OrderedDict[_PaletteKey, float] = OrderedDict()
        self._builtin_theme: str = ""
        self._builtin_faded: dict[str, float] = {}

    def register_builtin(
        self, theme_name: str, faded: Mapping[str, float] | None = None
    ) -> None:
        """Bind this shipped Look instance to `theme_name` so its verified
        built-in palettes skip runtime contrast scans."""
        self._builtin_theme = theme_name
        self._builtin_faded = dict(faded or {})

    def _is_builtin(self, p: Palette) -> bool:
        if not self._builtin_theme or theme_of(p) != self._builtin_theme:
            return False
        return p == for_mode(in_brightness(self._builtin_theme, p.dark), p.ruled)

    # -- the template method -------------------------------------------------

    def paint_page(
        self, painter: QPainter, rect: QRectF, p: Palette, kind: str
    ) -> None:
        """Paint a page of `kind` (WINDOW, DIALOG or PLAIN) filling `rect`:
        the paper, its margins, the shade toward its edges, then (unless
        it is PLAIN) the frame and its corners. The House's sign is not on
        the frame: it closes each chapter, in the tailpiece."""
        painter.drawTiledPixmap(rect.toRect(), self.tile(p))
        self.paint_margins(painter, rect, p)
        self.paint_edges(painter, rect, p)
        if kind == PLAIN or (kind == WINDOW and not self.frames_window):
            return
        inside = rect.adjusted(FRAME_INSET, FRAME_INSET, -FRAME_INSET, -FRAME_INSET)
        self.frame(painter, inside, p)
        self.corners(painter, inside, p, 18)

    def paint_initial(
        self, painter: QPainter, letter: str, font: QFont, baseline: QPointF, p: Palette
    ) -> None:
        """Paint a name's initial `letter` in `font` (a passage's too, in a
        Societas House), its line starting at `baseline`: the
        letter filled in the heading's ink, then the edge on its outline
        (initial_edge). `letter` may be a whole word: each letter is
        filled and edged in turn, so each catches the light on its own."""
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        metrics = QFontMetricsF(font)
        for i, one in enumerate(letter):
            if one.isspace():
                continue
            shape = QPainterPath()
            x = baseline.x() + metrics.horizontalAdvance(letter[:i])
            shape.addText(QPointF(x, baseline.y()), font, one)
            painter.fillPath(shape, QColor(p["heading"]))
            self.initial_edge(painter, shape, p)
        painter.restore()

    def initial_advance(self, letter: str, font: QFont) -> float:
        """How far paint_initial's `letter` in `font` reaches along its
        line before the rest of the name: the letter's own advance, as
        its edge lies on its outline."""
        return QFontMetricsF(font).horizontalAdvance(letter)

    def initial_box(self, letter: str, font: QFont) -> QRectF:
        """What paint_initial's `letter` in `font` covers, its line
        starting at the origin: the letter's advance, from the font's
        ascent to its descent."""
        metrics = QFontMetricsF(font)
        return QRectF(
            0,
            -metrics.ascent(),
            self.initial_advance(letter, font),
            metrics.ascent() + metrics.descent(),
        )

    # -- the steps -----------------------------------------------------------

    def initial_edge(self, painter: QPainter, shape: QPainterPath, p: Palette) -> None:
        """The edge on a letter's outline `shape`, drawn over the filled
        letter in `p`: Scriptorum's is a gold hairline (`gilt_hairline`)."""
        gilt_hairline(painter, shape, p)

    def tile(self, p: Palette) -> QPixmap:
        """A tile of this look's paper in `p`, with its texture as strong
        as text allows."""
        return image_cache.IMAGES.kept(
            (Look.tile, self, _palette_key(p)), lambda: QPixmap.fromImage(self.paper(p))
        )

    def paper(self, p: Palette) -> QImage:
        """The paper's image: laid paper, and the texture over it at the
        strongest that keeps every text colour readable on it."""
        base = laid_paper(p)
        if not self.textured():
            return base
        if self._is_builtin(p):
            strength = self._builtin_faded.get(p.name, 1.0)
            return self._apply_texture(base, p, strength)
        strength = 1.0
        while strength >= 0.05:
            image = self._apply_texture(base.copy(), p, strength)
            if readable(image, p):
                return image
            strength *= 0.7
        # No strength is faint enough: the texture stays in the margins.
        return base

    def _apply_texture(self, image: QImage, p: Palette, strength: float) -> QImage:
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.texture(painter, p, strength)
        painter.end()
        return image

    def textured(self) -> bool:
        """Whether this look lays a texture over its paper."""
        return type(self).texture is not Look.texture

    def texture(self, painter: QPainter, p: Palette, strength: float) -> None:
        """The House's texture over one tile, at `strength` (1 whole, less
        fainter). Scriptorum has none."""

    def paint_margins(self, painter: QPainter, rect: QRectF, p: Palette) -> None:
        """The texture whole, in the margins round the page (where no
        text sits)."""
        if not self.textured():
            return
        margins = image_cache.IMAGES.kept(
            (Look.paint_margins, self, _palette_key(p)), lambda: self._margin_tile(p)
        )
        whole = rect.toRect()
        inner = whole.adjusted(MARGIN, MARGIN, -MARGIN, -MARGIN)
        painter.save()
        painter.setClipRegion(QRegion(whole).subtracted(QRegion(inner)))
        painter.drawTiledPixmap(whole, margins)
        painter.restore()

    def _margin_tile(self, p: Palette) -> QPixmap:
        image = QImage(TILE, TILE, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.texture(painter, p, 1.0)
        painter.end()
        return QPixmap.fromImage(image)

    def paint_edges(self, painter: QPainter, rect: QRectF, p: Palette) -> None:
        """The page darker toward its edges."""
        edges = QRadialGradient(rect.center(), max(rect.width(), rect.height()) * 0.75)
        edges.setColorAt(0.6, shade(p["shadow"], 0))
        edges.setColorAt(1.0, shade(p["shadow"], 120 if p.dark else 60))
        painter.fillRect(rect, edges)

    def frame(self, painter: QPainter, rect: QRectF, p: Palette) -> None:
        """The frame ruled round a page: one fine rule."""
        painter.setPen(QPen(QColor(p["rule"]), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(rect.adjusted(-3.5, -3.5, 3.5, 3.5))

    def corners(self, painter: QPainter, rect: QRectF, p: Palette, arm: float) -> None:
        """The ornament in each corner of `rect` (a frame's, a card's)."""
        flourish.corner_flourishes(painter, rect, p, arm)

    def worn(self, frame: QRectF) -> QRegion | None:
        """What a frame ruled on `frame` (the Inspector's, a page's) keeps
        of itself where the House's page is worn, as a clip; None, kept
        whole, unless the House's frames are scraped."""
        return None

    def sign(self, colour: str, side: int) -> QPixmap:
        """The House's borderless sign SVG in `colour`, `side` pixels square.
        Only a look with a mark has one."""
        assert self.sign_mark is not None
        return pictures.pixmap(self.sign_mark, colour, side, 2.0)

    def inspector_mark(self, painter: QPainter, rect: QRectF, p: Palette) -> None:
        """The House's mark watermarked large at the foot of the Inspector
        (`rect` inside its frame), as a watermark shows in a sheet held to
        the light: paler than the page on a light theme, deeper on a dark
        one, so text over it only stands out the more. Scriptorum, with no
        House, shows the Order's sigil the same way."""
        if self.sign_mark is None and self.watermark is None:
            return
        side = round(min(rect.width() * 0.6, WATERMARK_SIDE))
        opacity = self.watermark_opacity(p)
        if side < 60 or opacity <= 0:
            return
        # start-up: load sign watermark helpers only when painting the Inspector.
        from .signs import lit_sign, watermark_ink

        if self.sign_mark is not None:
            sign = self.sign(watermark_ink(p), WATERMARK_SIDE)
        else:
            assert self.watermark is not None
            sign = lit_sign(self.watermark, watermark_ink(p), WATERMARK_SIDE, 2.0)
        corner = QPointF(rect.center().x() - side / 2, rect.bottom() - side - 26)
        painter.save()
        painter.setOpacity(opacity)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(
            QRectF(corner.x(), corner.y(), side, side), sign, QRectF(sign.rect())
        )
        painter.restore()

    def watermark_opacity(self, p: Palette) -> float:
        """How strongly the Inspector's watermark is drawn on `p`'s page:
        WATERMARK, or less if a text colour would fall short of READABLE
        over it (0 when even a trace would)."""
        key = _palette_key(p)
        cached = self._watermarks.get(key)
        if cached is not None:
            self._watermarks.move_to_end(key)
            return cached
        if self._is_builtin(p):
            found = WATERMARK
        else:
            # start-up: load watermark ink only for non-builtin palettes.
            from .signs import watermark_ink

            # The Inspector's leaf: the page's paper with the panel over it.
            ground = mixed(
                worst_ground(self.tile(p).toImage(), p.dark), p["panel"], 70 / 255
            )
            found = 0.0
            for step in range(round(WATERMARK * 100), 0, -1):
                under = mixed(ground, watermark_ink(p), step / 100)
                if all(contrast(p[key_name], under) >= READABLE for key_name in TEXT):
                    found = step / 100
                    break
        self._watermarks[key] = found
        if len(self._watermarks) > _MAX_WATERMARKS:
            self._watermarks.popitem(last=False)
        return found

    def heading_rule(
        self, painter: QPainter, width: float, cy: float, p: Palette
    ) -> None:
        """The rule under a heading."""
        flourish.heading_rule(painter, width, cy, p)

    def short_rule(
        self, painter: QPainter, width: float, cy: float, p: Palette
    ) -> None:
        """The short rule under a title."""
        flourish.short_rule(painter, width, cy, p)

    def headpiece_centre(
        self, painter: QPainter, width: float, cy: float, p: Palette
    ) -> None:
        """The headpiece's centre, when nothing (a medallion) sits there."""
        flourish.headpiece_centre(painter, width, cy, p)

    def band(
        self, painter: QPainter, width: float, cy: float, inner: float, p: Palette
    ) -> None:
        """The headpiece's band, running out from `inner` beside the centre."""
        flourish.band(painter, width, cy, inner, p)

    def tailpiece(self, painter: QPainter, width: float, p: Palette) -> None:
        """The ornament closing a chapter: the House's sign in its heading
        ink between the family's rules (tail_flank), or, with no House
        (Scriptorum), three leaves narrowing to a point."""
        if self.sign_mark is None:
            flourish.tailpiece(painter, width, p)
            return
        cx = width / 2
        self.tail_flank(painter, cx, TAIL_Y, MARK_SIDE / 2 + 8, p)
        self.tail_sign(painter, QPointF(cx, TAIL_Y), p)

    def tail_flank(
        self, painter: QPainter, cx: float, cy: float, inner: float, p: Palette
    ) -> None:
        """The rules either side of the sign in the tailpiece, running out
        from `inner` beside its centre: fine rules fading."""
        for side in (-1, 1):
            near, far = cx + side * inner, cx + side * (inner + 130)
            painter.setPen(fading(p["accent"], near, far, 1.0))
            painter.drawLine(QPointF(near, cy), QPointF(far, cy))

    def tail_sign(self, painter: QPainter, centre: QPointF, p: Palette) -> None:
        """The House's sign closing a chapter, centred on `centre`."""
        side = MARK_SIDE
        painter.drawPixmap(
            centre - QPointF(side / 2, side / 2), self.sign(p["heading"], side)
        )


def readable(image: QImage, p: Palette) -> bool:
    """Whether every text colour of `p` stands READABLE against the worst
    ground of `image`."""
    ground = worst_ground(image, p.dark)
    return all(contrast(p[key], ground) >= READABLE for key in TEXT)


def wrapped_marks(
    painter: QPainter,
    chance: random.Random,
    count: int,
    draw: Callable[[QPainter, QPointF, random.Random], None],
) -> None:
    """`draw` `count` times at random over a tile, each wrapped across its
    edges; `draw` takes its own random choices from a generator seeded
    once per mark, so its copies across the edges match."""
    for _ in range(count):
        centre = QPointF(chance.uniform(0, TILE), chance.uniform(0, TILE))
        seed = chance.random()

        def mark(at_painter: QPainter, at: QPointF, seed: float = seed) -> None:
            draw(at_painter, at, random.Random(seed))

        wrapped(painter, centre, mark)
