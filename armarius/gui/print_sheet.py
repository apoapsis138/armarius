"""A printed sheet (print_layout.Document) drawn to a PDF: real text in the
app's faces on a theme's textured paper (or plain white, to save ink),
each page framed with a gilt rule, a fleuron at each corner and a band
down the binding edge, in the theme's colours, with its House's mark
beside the title and in the running head.

Pattern: an interpreter over the blocks (a measure and a painter for each
kind), given the theme as arguments; the builders never see it.

Each block is measured at the column width with the PDF's own font
metrics, print_layout.paginate decides the pages, and each block is drawn
where it was placed, so nothing is drawn past the page's printed area.
"""

from __future__ import annotations

import html
from bisect import bisect_left
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path
from typing import ClassVar

from PySide6.QtCore import (
    QBuffer,
    QByteArray,
    QIODevice,
    QMarginsF,
    QPointF,
    QRectF,
    QSizeF,
    Qt,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetricsF,
    QPageLayout,
    QPageSize,
    QPainter,
    QPdfWriter,
    QPen,
    QPixmap,
    QTextDocument,
)
from PySide6.QtSvg import QSvgRenderer

from .. import artwork, markup
from .. import print_layout as pl
from ..pdf_outline import add_outline
from ..style.palettes import CARD_OPACITY, in_brightness
from . import marks, pictures
from .image_cache import cached_image
from .style import liveries
from .style.paper import paper
from .style.vellum import shade
from .themes import Palette

#: The page's printed area, in points from its edges: room for the frame
#: and the band on the binding (left) side.
LEFT, RIGHT, TOP, BOTTOM = 62.0, 50.0, 58.0, 58.0
#: Room for a chapter's heading and a section's above what they head.
UNDER_HEADINGS = 60.0
#: How many letters back from a page's end to look for a space to break at:
#: more than a line holds, so a word that fits on a line is never broken.
LAST_WORD = 300
#: The frame's outer and inner rules, in points from the page's edges.
OUTER, INNER = 22.0, 26.0
#: The space after each kind of block.
GAP = 8.0

Align = Qt.AlignmentFlag
LEFT_ALIGN, RIGHT_ALIGN, CENTRE = Align.AlignLeft, Align.AlignRight, Align.AlignHCenter
ALIGN = {"l": LEFT_ALIGN, "c": CENTRE, "r": RIGHT_ALIGN}


def _font(
    size: float,
    *,
    bold: bool = False,
    italic: bool = False,
    caps: bool = False,
    family: str = pictures.SERIF,
) -> QFont:
    font = QFont(family)
    font.setPointSizeF(size)
    font.setBold(bold)
    font.setItalic(italic)
    # Hinting snaps each glyph to the writer's coarse 72-dpi grid, which on
    # paper reads as uneven gaps inside words: set the outlines as drawn.
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    font.setKerning(True)
    if caps:
        font.setCapitalization(QFont.Capitalization.SmallCaps)
    return font


#: The side, in pixels, an Art's symbol is drawn at for paper: sharp at
#: the size a table row shows it.
SYMBOL_PIXELS = 96


@cached_image
def _picture(svg_path: Path, colour: str, pixels: int = SYMBOL_PIXELS) -> QPixmap:
    """An SVG drawn in `colour` (for its currentColor) as a picture, once;
    a picture that isn't an SVG (the Order's sigil) as it is."""
    if svg_path.suffix.lower() != ".svg":
        return QPixmap(str(svg_path)).scaledToWidth(
            pixels, Qt.TransformationMode.SmoothTransformation
        )
    svg = svg_path.read_text(encoding="utf-8")
    renderer = QSvgRenderer(
        QByteArray(svg.replace("currentColor", colour).encode("utf-8"))
    )
    size = renderer.defaultSize()
    tall = pixels * size.height() / size.width() if size.width() > 0 else pixels
    picture = QPixmap(pixels, round(tall))
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, pixels, tall))
    painter.end()
    return picture


def _art_picture(art: str, colour: str) -> QPixmap:
    return _picture(artwork.art_symbol(art.lower()), colour)


def _plain(text: str) -> str:
    """The book's words without their Markdown marks."""
    return markup.plain(markup.markdown_text(text))


#: The side, in points, of the House's mark beside the title, in the
#: running head, and of the faint sigil behind the first page's title.
MARK, HEAD_MARK, SIGIL = 34.0, 11.0, 150.0
#: How strongly the sigil shows through, out of 1.
SIGIL_OPACITY = 0.07
#: The wash inside a ruled panel on light paper: a faint warm cream.
CREAM_WASH = QColor(255, 250, 240, 70)


def _card_wash(palette: Palette) -> QColor:
    """The wash inside a ruled panel on dark paper: the palette's surface at
    the opacity of the app's cards, the ground its contrast floors check."""
    wash = QColor(palette["surface"])
    wash.setAlpha(CARD_OPACITY)
    return wash


class Sheet:
    """Draws one Document onto a PDF, in the theme `options` gives it: its
    colours, paper and House mark. On the theme's paper it is drawn in the
    app's brightness (`options.dark`), on plain white in the theme's light
    palette (PrintOptions.prints_dark)."""

    def __init__(
        self, doc: pl.Document, options: pl.PrintOptions, writer: QPdfWriter
    ) -> None:
        self.doc = doc
        theme = pl.theme_for(doc, options)
        self.p = in_brightness(theme, options.prints_dark)
        found = liveries.named(theme)
        look = found.look if found is not None else liveries.SCRIPTORUM_LOOK
        #: The House's mark, or None (Scriptorum has none).
        self.mark: Path | None = look.mark
        #: The picture faint behind the first page's title: the House's
        #: mark, or the Order's sigil.
        self.sigil: Path | None = look.mark or look.watermark
        self.textured = options.textured
        #: The page's colour where the frame's corners clear it.
        self.page_colour = QColor(self.p["background"] if options.textured else "white")
        width, height = pl.PAPER_POINTS[options.paper]
        self.page_size = QSizeF(width, height)
        #: The PDF drawn on, which may hold several sheets.
        self.writer = writer
        self.width = width - LEFT - RIGHT
        self.height = height - TOP - BOTTOM
        #: Where the printed area starts on each page, in points.
        self.left, self.top = LEFT, TOP
        self.painter: QPainter | None = None
        self.ink = QColor(self.p["foreground"])
        self.red = QColor(self.p["heading"])
        self.gold = QColor(self.p["accent"])
        self.rule = QColor(self.p["rule"])
        self.label = QColor(self.p["label"])
        self.tint = shade(self.p["panel"], 90)
        self.band = shade(self.p["panel"], 45)
        #: The wash inside a ruled panel: cream over light paper, the app's
        #: card ground over dark paper (a cream would grey it).
        self.wash = _card_wash(self.p) if self.p.dark else QColor(CREAM_WASH)
        self._measures: dict[type, Callable[..., float]] = {
            pl.Heading: self._heading_h,
            pl.Facts: self._facts_h,
            pl.Paragraph: self._paragraph_h,
            pl.Table: self._table_h,
            pl.Entry: self._entry_h,
            pl.Flow: self._flow_h,
            pl.Columns: self._columns_h,
            pl.Condition: self._condition_h,
            pl.Spell: self._spell_h,
        }
        self._painters: dict[type, Callable[..., None]] = {
            pl.Title: self._title,
            pl.Heading: self._heading,
            pl.ScoreBoxes: self._boxes,
            pl.Facts: self._facts,
            pl.Paragraph: self._paragraph,
            pl.Entry: self._entry,
            pl.Condition: self._condition,
            pl.CombatSummary: self._combat,
            pl.Weapons: self._weapons,
            pl.Equipment: self._equipment,
            pl.GrimoireTitle: self._grimoire_title,
            pl.Blanks: self._blanks,
        }
        #: The document's blocks, a paragraph longer than a page in parts.
        self.blocks = [part for block in doc.blocks for part in self._parted(block)]

    # ------------------------------------------------------------ text

    @property
    def qp(self) -> QPainter:
        assert self.painter is not None
        return self.painter

    def text_height(self, words: str, font: QFont, width: float) -> float:
        metrics = QFontMetricsF(font, self.writer)
        flags = int(Qt.TextFlag.TextWordWrap)
        return metrics.boundingRect(QRectF(0, 0, width, 100000), flags, words).height()

    def parts(
        self, words: str, font: QFont, width: float, above: float = 0.0
    ) -> list[str]:
        """`words` in parts broken between words, or between letters where
        there are no spaces, each short enough for one page under its headings
        and what else is `above` it; all of them together if they fit."""
        found: list[str] = []
        room = self.height - UNDER_HEADINGS - above
        while self.text_height(words, font, width) > room:
            past = bisect_left(
                range(1, len(words)),
                True,
                key=lambda end: self.text_height(words[:end], font, width) > room,
            )
            cut = max(past, 1)
            for back in range(cut, max(cut - LAST_WORD, 0), -1):
                if words[back].isspace():
                    cut = back
                    break
            found.append(words[:cut].rstrip())
            words = words[cut:].lstrip()
        return [*found, words]

    def _parted(self, block: pl.Block) -> list[pl.Block]:
        if not isinstance(block, pl.Paragraph):
            return [block]
        parts = self.parts(block.text, self._paragraph_font(block), self.width)
        return [replace(block, text=part) for part in parts]

    def text(
        self,
        rect: QRectF,
        words: str,
        font: QFont,
        colour: QColor | None = None,
        align: Qt.AlignmentFlag = LEFT_ALIGN,
    ) -> None:
        self.qp.setFont(font)
        self.qp.setPen(colour or self.ink)
        self.qp.drawText(rect, int(align | Qt.TextFlag.TextWordWrap), words)

    def line(
        self, colour: QColor, width: float, x1: float, y1: float, x2: float, y2: float
    ) -> None:
        self.qp.setPen(QPen(colour, width))
        self.qp.drawLine(QPointF(x1, y1), QPointF(x2, y2))

    def blank(self, x: float, y: float, width: float) -> None:
        """A line to pencil something in on."""
        self.line(self.label, 0.4, x, y, x + width, y)

    def box(self, x: float, y: float) -> None:
        self.qp.setPen(QPen(self.ink, 0.7))
        self.qp.drawRect(QRectF(x, y, 9, 9))

    def symbol(
        self, symbol: pl.Symbol, rect: QRectF, colour: str | None = None
    ) -> None:
        """An Art's symbol or an Ability's mark, drawn once as a picture and
        reused, so a sheet with fifty of them stays small."""
        ink = colour or self.p["foreground"]
        if symbol.kind == "art":
            picture = _art_picture(symbol.name, ink)
        else:
            picture = marks.pixmap(symbol.name, symbol.category, ink, 40, 2.0)
        self.qp.drawPixmap(rect, picture, QRectF(picture.rect()))

    def panel(self, x: float, y: float, w: float, h: float, title: str) -> QRectF:
        """A ruled box with its title, as the printed sheet boxes each part;
        the area inside it."""
        self.qp.setPen(QPen(self.gold, 0.9))
        self.qp.setBrush(self.wash)
        self.qp.drawRoundedRect(QRectF(x, y, w, h), 3, 3)
        self.qp.setBrush(Qt.BrushStyle.NoBrush)
        self.text(
            QRectF(x + 8, y + 4, w, 18),
            title,
            _font(12, bold=True, caps=True),
            self.red,
        )
        return QRectF(x + 8, y + 24, w - 16, h - 28)

    # ------------------------------------------------------------ measures

    #: The height of each kind of block that is always as tall.
    HEIGHTS: ClassVar[dict[type[pl.Block], float]] = {
        pl.Title: 64.0,
        pl.ScoreBoxes: 42.0,
        pl.CombatSummary: 64.0,
        pl.GrimoireTitle: 62.0,
    }
    #: The height of each kind of block with lines to pencil in: with none,
    #: and what each adds.
    LINED: ClassVar[dict[type[pl.Block], tuple[float, int]]] = {
        pl.Weapons: (46.0, 15),
        pl.Equipment: (24.0, 14),
        pl.Blanks: (4.0, 14),
    }

    def measure(self, block: pl.Block, width: float) -> float:
        if isinstance(block, pl.Weapons | pl.Equipment | pl.Blanks):
            least, line = self.LINED[type(block)]
            return least + block.lines * line
        if (fixed := self.HEIGHTS.get(type(block))) is not None:
            return fixed
        return self._measures[type(block)](block, width)

    def _heading_h(self, block: pl.Heading, width: float) -> float:
        return 30.0 if block.level == 1 else 18.0

    def _fact_rows(self, block: pl.Facts) -> list[tuple[tuple[str, str], ...]]:
        n = block.columns
        return [block.facts[i : i + n] for i in range(0, len(block.facts), n)]

    def _fact_row_h(self, row: tuple[tuple[str, str], ...], cell: float) -> float:
        return 10 + max(self.text_height(v, _font(10), cell - 6) for _, v in row)

    def _facts_h(self, block: pl.Facts, width: float) -> float:
        cell = width / block.columns
        return sum(self._fact_row_h(r, cell) + 3 for r in self._fact_rows(block))

    def _paragraph_font(self, block: pl.Paragraph) -> QFont:
        return _font(8.5, italic=True) if block.note else _font(10.5)

    def _paragraph_h(self, block: pl.Paragraph, width: float) -> float:
        return self.text_height(block.text, self._paragraph_font(block), width)

    ROW, HEAD, GROUP = 16.0, 15.0, 13.0

    def _cell_setting(self, cell: pl.Cell, width: float) -> tuple[QFont, float]:
        """How a cell's words are set in a column `width` wide, and the
        row height that needs: on one line, a little smaller if that fits
        them, else wrapped over as many lines as they take; never cut."""
        if cell.symbol is not None:
            width -= self.ROW - 1
        room = width - 6
        for size in (9.5, 8.5):
            font = _font(size, bold=cell.style == "bold", italic=cell.style == "italic")
            if QFontMetricsF(font, self.writer).horizontalAdvance(cell.text) <= room:
                return font, self.ROW
        return font, max(self.ROW, self.text_height(cell.text, font, room) + 4)

    def _part_width(self, block: pl.Table, width: float) -> float:
        """The width each part of the table is set in: half, two-up."""
        return (width - 16) / 2 if block.two_up else width

    def _row_heights(self, block: pl.Table, width: float) -> list[float]:
        """Each row's height in a table `width` wide (with its group's
        name above it, where one starts)."""
        groups = dict(block.groups)
        part = self._part_width(block, width)
        return [
            max(
                self._cell_setting(cell, column.width * part)[1]
                for cell, column in zip(row, block.columns, strict=True)
            )
            + (self.GROUP if i in groups else 0)
            for i, row in enumerate(block.rows)
        ]

    def _table_piece(self, block: pl.Table, width: float) -> pl.Piece:
        """The table as the paginator sees it, `width` wide."""
        rows = tuple(self._row_heights(block, width))
        piece = pl.Piece(
            self.HEAD + sum(rows),
            GAP,
            header=self.HEAD,
            rows=rows,
            two_up=block.two_up,
            breaks=tuple(i for i, _ in block.groups),
            cont=self.GROUP if block.groups else 0.0,
        )
        if block.two_up:
            piece = replace(piece, height=pl.two_up_height(piece))
        return piece

    def _table_h(self, block: pl.Table, width: float) -> float:
        return self._table_piece(block, width).height

    def _run_in(self, block: pl.Entry, width: float) -> QTextDocument:
        """An entry as one paragraph `width` wide: its name in
        semibold, its tier and category in small capitals, its summary."""
        doc = QTextDocument()
        doc.documentLayout().setPaintDevice(self.writer)
        doc.setDocumentMargin(0)
        doc.setDefaultFont(_font(9))
        doc.setTextWidth(width)
        label, words = self.p["label"], html.escape(_plain(block.summary))
        note = (
            f'&nbsp; <span style="font-family:{pictures.SERIF}; font-size:6.5pt; '
            f"font-variant:small-caps; "
            f'color:{label}">{html.escape(block.note)}</span>'
            if block.note
            else ""
        )
        summary = f'&nbsp; <span style="color:{label}">{words}</span>' if words else ""
        doc.setHtml(
            f'<span style="font-size:10pt; font-weight:600; '
            f'color:{self.p["foreground"]}">{html.escape(block.name)}</span>'
            f"{note}{summary}"
        )
        return doc

    def _entry_h(self, block: pl.Entry, width: float) -> float:
        return self._run_in(block, width - 6).size().height()

    def _flow_units(self, block: pl.Flow, width: float) -> list[tuple[int, int, float]]:
        """A flow's blocks as the units its columns break between (first,
        last exclusive, height at a column's width): a heading with the
        block after it, every other block alone."""
        column = (width - 16) / 2
        units: list[tuple[int, int, float]] = []
        k = 0
        while k < len(block.blocks):
            last = k + 1
            if isinstance(block.blocks[k], pl.Heading) and last < len(block.blocks):
                last += 1
            tall = sum(self.measure(b, column) + GAP for b in block.blocks[k:last])
            units.append((k, last, tall))
            k = last
        return units

    def _flow_piece(self, block: pl.Flow, width: float) -> pl.Piece:
        rows = tuple(tall for _, _, tall in self._flow_units(block, width))
        piece = pl.Piece(sum(rows), GAP, rows=rows, two_up=True)
        return replace(piece, height=pl.two_up_height(piece))

    def _flow_h(self, block: pl.Flow, width: float) -> float:
        return self._flow_piece(block, width).height

    def _flow(
        self,
        block: pl.Flow,
        x: float,
        y: float,
        w: float,
        part: pl.Placement | None = None,
    ) -> None:
        units = self._flow_units(block, w)
        spans = part.spans if part and part.spans else ()
        if not spans:
            split = pl.balance(self._flow_piece(block, w), 0, len(units))
            spans = ((0, split), (split, len(units)))
        column = (w - 16) / 2
        for k, (first, last) in enumerate(spans):
            if first < last:
                shown = block.blocks[units[first][0] : units[last - 1][1]]
                self._run(shown, x + k * (column + 16), y, column)

    def _run_h(self, blocks: tuple[pl.Block, ...], width: float) -> float:
        return sum(self.measure(b, width) + GAP for b in blocks)

    def _columns_h(self, block: pl.Columns, width: float) -> float:
        left = (width - 16) * block.split
        right = width - 16 - left
        return max(self._run_h(block.left, left), self._run_h(block.right, right)) - GAP

    def _condition_h(self, block: pl.Condition, width: float) -> float:
        return 28.0 + max(len(block.fatigue), len(block.wounds) + 1) * 13

    #: A spell's name, Arts, parameters and Casting Total, above its words.
    SPELL_HEAD = 43.0
    #: The space between a spell's paragraphs.
    SPELL_GAP = 4.0

    def _spell_parts(self, block: pl.Spell, width: float) -> list[str]:
        """A spell's description, paragraph by paragraph, one longer than a
        page in parts unless the spell fits on one page whole."""
        told = [p.strip() for p in _plain(block.description).split("\n\n")]
        told, font = [p for p in told if p], _font(9.5)
        tall = sum(self.SPELL_GAP + self.text_height(p, font, width - 10) for p in told)
        if self.SPELL_HEAD + tall <= self.height:
            return told
        head = self.SPELL_HEAD + self.SPELL_GAP
        return [part for p in told for part in self.parts(p, font, width - 10, head)]

    def _spell_rows(self, block: pl.Spell, width: float) -> tuple[float, ...]:
        """Each paragraph's height, with the space before it."""
        return tuple(
            self.SPELL_GAP + self.text_height(part, _font(9.5), width - 10)
            for part in self._spell_parts(block, width)
        )

    def _spell_h(self, block: pl.Spell, width: float) -> float:
        return self.SPELL_HEAD + sum(self._spell_rows(block, width))

    # ------------------------------------------------------------ painters

    def paint(
        self,
        block: pl.Block,
        x: float,
        y: float,
        w: float,
        part: pl.Placement | None = None,
    ) -> None:
        if isinstance(block, pl.Table):
            self._table(block, x, y, w, part)
        elif isinstance(block, pl.Columns):
            self._columns(block, x, y, w, part)
        elif isinstance(block, pl.Spell):
            self._spell(block, x, y, w, part)
        elif isinstance(block, pl.Flow):
            self._flow(block, x, y, w, part)
        else:
            self._painters[type(block)](block, x, y, w)

    def _title(self, block: pl.Title, x: float, y: float, w: float) -> None:
        if self.mark is not None:
            picture = _picture(self.mark, self.p["heading"])
            tall = MARK * picture.height() / picture.width()
            where = QRectF(x + w - MARK, y + (56 - tall) / 2, MARK, tall)
            self.qp.drawPixmap(where, picture, QRectF(picture.rect()))
            w -= MARK + 8
        self.text(
            QRectF(x, y, w, 40),
            block.name,
            _font(30, family=pictures.DISPLAY),
            self.red,
        )
        self.text(
            QRectF(x + 2, y + 40, w, 16),
            block.subtitle,
            _font(11.5, italic=True),
            self.label,
        )
        self.line(self.gold, 1, x, y + 62, x + w, y + 62)

    def _heading(self, block: pl.Heading, x: float, y: float, w: float) -> None:
        if block.symbol is not None:
            self.symbol(block.symbol, QRectF(x, y + 1, 13, 13), self.p["heading"])
            x, w = x + 18, w - 18
        if block.level == 1:
            self.text(
                QRectF(x, y, w, 22),
                block.text,
                _font(16, bold=True, caps=True),
                self.red,
            )
            self.line(self.gold, 0.8, x, y + 23, x + w, y + 23)
            self.line(self.rule, 0.4, x, y + 25, x + w, y + 25)
            return
        font = _font(11.5, bold=True, caps=True)
        self.text(QRectF(x, y, w, 16), block.text, font)
        advance = QFontMetricsF(font, self.writer).horizontalAdvance(block.text)
        self.line(self.rule, 0.6, x + advance + 8, y + 10, x + w, y + 10)

    def _boxes(self, block: pl.ScoreBoxes, x: float, y: float, w: float) -> None:
        gap = 5.0
        n = len(block.items)
        side = (w - gap * (n - 1)) / n
        for i, (label, value) in enumerate(block.items):
            bx = x + i * (side + gap)
            self.qp.setPen(QPen(self.gold, 0.8))
            self.qp.setBrush(self.tint)
            self.qp.drawRoundedRect(QRectF(bx, y, side, 38), 3, 3)
            self.qp.setBrush(Qt.BrushStyle.NoBrush)
            colour = self.red if value.startswith("−") else self.ink
            self.text(
                QRectF(bx, y + 2, side, 22), value, _font(15, bold=True), colour, CENTRE
            )
            self.text(
                QRectF(bx, y + 24, side, 12),
                label,
                _font(7, caps=True),
                self.label,
                CENTRE,
            )

    def _facts(self, block: pl.Facts, x: float, y: float, w: float) -> None:
        cell = w / block.columns
        for row in self._fact_rows(block):
            h = self._fact_row_h(row, cell)
            for i, (label, value) in enumerate(row):
                cx = x + i * cell
                self.text(
                    QRectF(cx, y, cell - 6, 10),
                    label,
                    _font(7.5, caps=True),
                    self.label,
                )
                self.text(QRectF(cx, y + 9, cell - 6, h), value, _font(10))
            y += h + 3

    def _paragraph(self, block: pl.Paragraph, x: float, y: float, w: float) -> None:
        colour = self.label if block.note else self.ink
        self.text(
            QRectF(x, y, w, 100000), block.text, self._paragraph_font(block), colour
        )

    def _cell(self, cell: pl.Cell, rect: QRectF, align: str) -> None:
        font, tall = self._cell_setting(cell, rect.width())
        if cell.symbol is not None:
            side = self.ROW - 4
            self.symbol(cell.symbol, QRectF(rect.x() + 3, rect.y() + 2, side, side))
            rect = rect.adjusted(side + 3, 0, 0, 0)
        self.qp.setFont(font)
        self.qp.setPen(self.ink)
        flags = int(ALIGN[align] | Align.AlignVCenter)
        if tall > self.ROW:
            # Wrapped only where measured to need it, so a line that fits
            # never breaks onto one the row has no room for.
            flags |= int(Qt.TextFlag.TextWordWrap)
        self.qp.drawText(rect.adjusted(3, 0, -3, 0), flags, cell.text)

    def _table(
        self,
        block: pl.Table,
        x: float,
        y: float,
        w: float,
        part: pl.Placement | None = None,
    ) -> None:
        if block.two_up:
            spans = part.spans if part and part.spans else ()
            if not spans:
                n = len(block.rows)
                split = pl.balance(self._table_piece(block, w), 0, n)
                spans = ((0, split), (split, n))
            half = (w - 16) / 2
            heights = self._row_heights(block, w)
            for k, (first, last) in enumerate(spans):
                if first < last:
                    self._rows(
                        block, x + k * (half + 16), y, half, first, last, heights
                    )
            return
        first, last = (
            (part.first, part.last) if part and part.last else (0, len(block.rows))
        )
        self._rows(block, x, y, w, first, last, self._row_heights(block, w))

    def _rows(
        self,
        block: pl.Table,
        x: float,
        y: float,
        w: float,
        first: int,
        last: int,
        heights: list[float],
    ) -> None:
        """The table's header, then its rows `first` to `last` (`heights`
        each, with any group name); a part starting inside a group sets the
        group's name again atop it."""
        xs, at = list[float](), x
        for column in block.columns:
            xs.append(at)
            at += column.width * w
        self.qp.fillRect(QRectF(x, y, w, self.HEAD - 1), self.tint)
        self.line(self.gold, 0.8, x, y + self.HEAD - 1, x + w, y + self.HEAD - 1)
        head = _font(7.5, bold=True, caps=True)
        for cx, column in zip(xs, block.columns, strict=True):
            rect = QRectF(cx + 3, y, column.width * w - 6, self.HEAD - 1)
            self.qp.setFont(head)
            self.qp.setPen(self.label)
            self.qp.drawText(
                rect, int(ALIGN[column.align] | Align.AlignVCenter), column.title
            )
        y += self.HEAD
        groups = dict(block.groups)
        if block.two_up and first not in groups and (name := block.group_of(first)):
            groups[first] = f"{name} (continued)"
        named = dict(block.groups)
        for i in range(first, last):
            row = heights[i] - (self.GROUP if i in named else 0)
            if i in groups:
                self.text(
                    QRectF(x + 3, y, w, self.GROUP),
                    groups[i],
                    _font(8.5, bold=True, caps=True),
                    self.red,
                )
                y += self.GROUP
            if i % 2:
                self.qp.fillRect(QRectF(x, y, w, row), self.band)
            for cx, column, cell in zip(xs, block.columns, block.rows[i], strict=True):
                self._cell(cell, QRectF(cx, y, column.width * w, row), column.align)
            self.line(shade(self.p["rule"], 140), 0.4, x, y + row, x + w, y + row)
            y += row

    def _entry(self, block: pl.Entry, x: float, y: float, w: float) -> None:
        h = self._entry_h(block, w)
        self.line(self.gold, 1.2, x, y + 2, x, y + h - 1)
        doc = self._run_in(block, w - 6)
        self.qp.save()
        self.qp.translate(x + 6, y)
        doc.drawContents(self.qp)
        self.qp.restore()

    def _run(self, blocks: tuple[pl.Block, ...], x: float, y: float, w: float) -> None:
        for block in blocks:
            self.paint(block, x, y, w)
            y += self.measure(block, w) + GAP

    def _column_widths(self, block: pl.Columns, w: float) -> tuple[float, float]:
        left = (w - 16) * block.split
        return left, w - 16 - left

    def _columns(
        self,
        block: pl.Columns,
        x: float,
        y: float,
        w: float,
        part: pl.Placement | None = None,
    ) -> None:
        left, right = self._column_widths(block, w)
        runs = (block.left, block.right)
        if part and part.spans:
            runs = tuple(run[a:b] for run, (a, b) in zip(runs, part.spans, strict=True))
        self._run(runs[0], x, y, left)
        self._run(runs[1], x + left + 16, y, right)

    def _blanks(self, block: pl.Blanks, x: float, y: float, w: float) -> None:
        half = (w - 16) / 2
        for k in range(block.lines * 2):
            column, row = divmod(k, block.lines)
            self.blank(x + column * (half + 16), y + 14 + row * 14, half)

    def _condition(self, block: pl.Condition, x: float, y: float, w: float) -> None:
        h = self._condition_h(block, w)
        left = w * 0.38
        inside = self.panel(x, y, left, h, "Fatigue Levels")
        small = _font(7.5)
        for i, row in enumerate(block.fatigue):
            ry = inside.y() + i * 13
            self.box(inside.x(), ry + 2)
            self.text(
                QRectF(inside.x() + 14, ry, 22, 13),
                row.penalty,
                _font(9.5),
                None,
                RIGHT_ALIGN,
            )
            self.text(
                QRectF(inside.x() + 40, ry + 1.5, 40, 13),
                row.recovery,
                small,
                self.label,
            )
            self.text(
                QRectF(inside.x() + 80, ry, inside.width() - 80, 13),
                row.name,
                _font(9.5),
            )
        inside = self.panel(x + left + 10, y, w - left - 10, h, "Wounds")
        ix, iw = inside.x(), inside.width()
        at = (0.0, 0.32, 0.50, 0.74, 0.88)
        for title, share in zip(
            ("", "Range", "Number", "Penalty", "Notes"), at, strict=True
        ):
            self.text(
                QRectF(ix + share * iw, inside.y() - 2, 60, 10),
                title,
                _font(7.5, caps=True),
                self.label,
            )
        for i, row in enumerate(block.wounds):
            ry = inside.y() + 10 + i * 13
            name = f"{row.name} Wounds" if row.penalty else row.name
            self.text(QRectF(ix, ry, iw * 0.32, 13), name, _font(9.5))
            self.text(QRectF(ix + at[1] * iw, ry, 50, 13), row.range, _font(9.5))
            for k in range(1 if row.name == "Dead" else 5):
                self.box(ix + at[2] * iw + k * 11, ry + 2)
            self.text(QRectF(ix + at[3] * iw, ry, 30, 13), row.penalty, _font(9.5))
            self.blank(ix + at[4] * iw, ry + 11, iw * 0.12)

    def _combat(self, block: pl.CombatSummary, x: float, y: float, w: float) -> None:
        inside = self.panel(x, y, w, 64, "Combat")
        ix, iy, iw = inside.x(), inside.y(), inside.width()
        label = _font(7.5, caps=True)
        for k, title in enumerate(("Armor Worn", "Modifiers")):
            ry = iy + k * 18
            self.text(QRectF(ix, ry, 70, 12), title, label, self.label)
            self.blank(ix + 70, ry + 10, iw * 0.5)
        for k, (title, value) in enumerate(
            (
                ("Soak", block.soak),
                ("Load", ""),
                ("Encumbrance", block.encumbrance),
            )
        ):
            bx, bw = ix + iw * 0.66 + k * iw * 0.115, iw * 0.11
            self.text(QRectF(bx, iy - 2, bw, 12), title, label, self.label, CENTRE)
            self.text(
                QRectF(bx, iy + 10, bw, 16), value, _font(13, bold=True), None, CENTRE
            )
            self.blank(bx + 6, iy + 28, bw - 12)

    #: The Weapons table's columns: the weapon, the four sums, Load, Range.
    WEAPON_SHARES = (0.22, 0.17, 0.17, 0.17, 0.13, 0.07, 0.07)

    def _weapons(self, block: pl.Weapons, x: float, y: float, w: float) -> None:
        h = self.measure(block, w)
        inside = self.panel(x, y, w, h, "Weapons")
        ix, iy, iw = inside.x(), inside.y(), inside.width()
        xs, at = list[float](), ix
        for share in self.WEAPON_SHARES:
            xs.append(at)
            at += share * iw
        titles = (
            [("Weapon", "")]
            + [(t, s) for t, s, _ in pl.WEAPON_SUMS]
            + [("Load", ""), ("Range", "")]
        )
        for cx, share, (title, sums) in zip(
            xs, self.WEAPON_SHARES, titles, strict=True
        ):
            self.text(
                QRectF(cx, iy - 2, share * iw, 10),
                title,
                _font(8, bold=True, caps=True),
                None,
                CENTRE,
            )
            self.text(
                QRectF(cx, iy + 7, share * iw, 9), sums, _font(6.5), self.label, CENTRE
            )
        for r in range(block.lines):
            ry = iy + 22 + r * 15
            self.blank(xs[0], ry + 11, self.WEAPON_SHARES[0] * iw - 6)
            for i, (_, _, ops) in enumerate(pl.WEAPON_SUMS, start=1):
                step = self.WEAPON_SHARES[i] * iw / (len(ops) + 1.6)
                for k, op in enumerate(ops):
                    rect = QRectF(xs[i] + (k + 0.6) * step, ry, step, 13)
                    self.text(rect, op, _font(8), self.label, CENTRE)
                self.blank(xs[i] + (len(ops) + 0.5) * step, ry + 11, step * 1.1)
            for i in (5, 6):
                self.blank(xs[i] + 4, ry + 11, self.WEAPON_SHARES[i] * iw - 8)

    def _equipment(self, block: pl.Equipment, x: float, y: float, w: float) -> None:
        inside = self.panel(x, y, w, self.measure(block, w), "Equipment")
        half = (inside.width() - 16) / 2
        for k in range(block.lines * 2):
            column, row = divmod(k, block.lines)
            gx, gy = inside.x() + column * (half + 16), inside.y() + row * 14
            self.blank(gx, gy + 11, half)

    def _grimoire_title(
        self, block: pl.GrimoireTitle, x: float, y: float, w: float
    ) -> None:
        self.text(
            QRectF(x, y, w, 30),
            "Grimoire",
            _font(22, family=pictures.DISPLAY),
            self.red,
            CENTRE,
        )
        words = f"the formulaic spells of {block.owner}"
        self.text(
            QRectF(x, y + 30, w, 14),
            words,
            _font(10.5, italic=True),
            self.label,
            CENTRE,
        )
        self.text(QRectF(x, y + 44, w, 16), "❧  ✠  ☙", _font(12), self.gold, CENTRE)

    def _spell(
        self,
        block: pl.Spell,
        x: float,
        y: float,
        w: float,
        part: pl.Placement | None = None,
    ) -> None:
        """A spell: its head, then its paragraphs; a part of one longer than
        a page sets its head again, its name marked continued."""
        parts = self._spell_parts(block, w)
        first, last = (part.first, part.last) if part and part.last else (0, len(parts))
        name = block.name + (" (continued)" if first else "")
        self.text(QRectF(x, y, w, 16), name, _font(11.5, bold=True, caps=True))
        self.text(
            QRectF(x, y, w, 16),
            block.arts,
            _font(10.5, bold=True),
            self.red,
            RIGHT_ALIGN,
        )
        self.text(QRectF(x + 10, y + 16, w - 10, 13), block.parameters, _font(9.5))
        self.text(
            QRectF(x + 10, y + 29, w - 10, 13),
            block.casting,
            _font(9, italic=True),
            self.label,
        )
        rows = self._spell_rows(block, w)
        at = y + self.SPELL_HEAD
        for k in range(first, last):
            top = at + self.SPELL_GAP
            self.text(QRectF(x + 10, top, w - 10, rows[k]), parts[k], _font(9.5))
            at += rows[k]

    # ------------------------------------------------------------ pages

    def frame(self, number: int) -> None:
        """The page's paper, its edge and its foot; from the second page,
        the name at its head."""
        qp = self.qp
        page = QRectF(0, 0, self.page_size.width(), self.page_size.height())
        if self.textured:
            qp.drawTiledPixmap(page, paper(self.p))
        else:
            qp.fillRect(page, QColor("white"))
        outer = page.adjusted(OUTER, OUTER, -OUTER, -OUTER)
        inner = page.adjusted(INNER, INNER, -INNER, -INNER)
        qp.setPen(QPen(self.gold, 1.4))
        qp.drawRect(outer)
        qp.setPen(QPen(self.rule, 0.5))
        qp.drawRect(inner)
        band = QRectF(outer.left() + 6, inner.top() + 30, 9, inner.height() - 60)
        qp.fillRect(band, self.red)
        for k in range(int(band.top()) + 8, int(band.bottom()) - 4, 14):
            self.line(self.gold, 0.6, band.left() + 1.5, k, band.right() - 1.5, k + 5)
        for cx, cy in (
            (outer.left(), outer.top()),
            (outer.right(), outer.top()),
            (outer.left(), outer.bottom()),
            (outer.right(), outer.bottom()),
        ):
            qp.fillRect(QRectF(cx - 6, cy - 6, 12, 12), self.page_colour)
            self.text(
                QRectF(cx - 8, cy - 9, 16, 18),
                "❦",
                _font(13),
                self.gold,
                Align.AlignCenter,
            )
        foot = QRectF(LEFT, page.height() - 46, self.width, 12)
        self.text(
            foot,
            f"{self.doc.title}  ·  {self.doc.subtitle}",
            _font(8, italic=True),
            self.label,
        )
        self.text(foot, str(number), _font(8.5), self.label, RIGHT_ALIGN)
        if number == 1:
            self._sigil()
            return
        head = QRectF(LEFT, 34, self.width, 16)
        font = _font(10, family=pictures.DISPLAY)
        self.text(head, self.doc.title, font, self.red, RIGHT_ALIGN)
        if self.mark is not None:
            # The House's mark before the name in the running head.
            wide = QFontMetricsF(font, self.writer).horizontalAdvance(self.doc.title)
            picture = _picture(self.mark, self.p["heading"])
            tall = HEAD_MARK * picture.height() / picture.width()
            at = QRectF(
                LEFT + self.width - wide - HEAD_MARK - 6,
                34 + (14 - tall) / 2,
                HEAD_MARK,
                tall,
            )
            self.qp.drawPixmap(at, picture, QRectF(picture.rect()))

    def _sigil(self) -> None:
        """The House's mark (or the Order's sigil), large and faint behind
        the first page's title; left off plain white, to save ink."""
        if self.sigil is None or not self.textured:
            return
        picture = _picture(self.sigil, self.p["heading"], 400)
        tall = SIGIL * picture.height() / picture.width()
        self.qp.setOpacity(SIGIL_OPACITY)
        where = QRectF(LEFT + self.width - SIGIL - 30, TOP - 20, SIGIL, tall)
        self.qp.drawPixmap(where, picture, QRectF(picture.rect()))
        self.qp.setOpacity(1.0)

    def pieces(self) -> list[pl.Piece]:
        pieces: list[pl.Piece] = []
        for block in self.blocks:
            if isinstance(block, pl.NewPage):
                pieces.append(pl.Piece(0, new_page=True, soft=block.soft))
            elif isinstance(block, pl.Table):
                pieces.append(self._table_piece(block, self.width))
            elif isinstance(block, pl.Flow):
                pieces.append(self._flow_piece(block, self.width))
            elif isinstance(block, pl.Spell):
                # Whole on one page, from a new one if need be; split
                # between its paragraphs only when longer than a page.
                rows = self._spell_rows(block, self.width)
                pieces.append(
                    pl.Piece(
                        self.SPELL_HEAD + sum(rows),
                        GAP,
                        header=self.SPELL_HEAD,
                        rows=rows,
                        whole=True,
                    )
                )
            elif isinstance(block, pl.Columns):
                widths = self._column_widths(block, self.width)
                runs = tuple(
                    tuple(self.measure(b, width) + GAP for b in run)
                    for run, width in zip(
                        (block.left, block.right), widths, strict=True
                    )
                )
                pieces.append(
                    pl.Piece(
                        self.measure(block, self.width),
                        GAP,
                        runs=runs,
                        run_keeps=tuple(
                            tuple(pl.keeps_with_next(b) for b in run)
                            for run in (block.left, block.right)
                        ),
                    )
                )
            else:
                keep = pl.keeps_with_next(block)
                gap = 3.0 if isinstance(block, pl.Heading) else GAP
                tall = self.measure(block, self.width)
                if isinstance(block, pl.Blanks) and pieces and pieces[-1].rows:
                    pieces[-1] = replace(pieces[-1], tail=GAP + tall)
                pieces.append(pl.Piece(tall, gap, keep))
        return pieces

    def draw(self, painter: QPainter, *, new_page: bool = False) -> int:
        """Draw the document with `painter` (on this sheet's writer),
        starting a new page first when `new_page` (one after another sheet);
        how many pages it took."""
        pages = pl.paginate(self.pieces(), self.height)
        self.painter = painter
        self.qp.setRenderHint(QPainter.RenderHint.Antialiasing)
        try:
            for number, page in enumerate(pages, start=1):
                if number > 1 or new_page:
                    self.writer.newPage()
                self.frame(number)
                for place in page:
                    block = self.blocks[place.index]
                    self.paint(
                        block, self.left, self.top + place.top, self.width, place
                    )
        finally:
            self.painter = None
        return len(pages)


def print_documents(
    title: str,
    docs: Sequence[pl.Document],
    options: pl.PrintOptions = pl.DEFAULT_OPTIONS,
    bookmarks: bool = False,
) -> tuple[bytes, int]:
    """One PDF of `docs`, each from a fresh page, and how many pages it has;
    with `bookmarks`, one for each."""
    if pictures.DISPLAY not in QFontDatabase.families():
        pictures.register_fonts()
    held = QBuffer()
    held.open(QIODevice.OpenModeFlag.WriteOnly)
    writer = QPdfWriter(held)
    writer.setTitle(title)
    writer.setCreator("Armarius")
    writer.setResolution(72)
    letter = options.paper == pl.LETTER
    size = QPageSize.PageSizeId.Letter if letter else QPageSize.PageSizeId.A4
    # No margins: each sheet draws its own.
    upright, none = QPageLayout.Orientation.Portrait, QMarginsF(0, 0, 0, 0)
    writer.setPageLayout(QPageLayout(QPageSize(size), upright, none))
    painter = QPainter(writer)
    starts, pages = list[tuple[str, int]](), 0
    try:
        for doc in docs:
            starts.append((doc.title, pages))
            pages += Sheet(doc, options, writer).draw(painter, new_page=pages > 0)
    finally:
        painter.end()
    pdf = bytes(held.data().data())
    return (add_outline(pdf, starts) if bookmarks else pdf), pages
