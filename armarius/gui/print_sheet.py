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
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import (
    QByteArray,
    QMarginsF,
    QPoint,
    QPointF,
    QRectF,
    QSizeF,
    Qt,
    QUrl,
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
    QRegion,
    QTextDocument,
    QTextOption,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget

from .. import artwork
from .. import handout_layout as hl
from .. import print_layout as pl
from ..pdf_outline import add_outline
from ..style.palettes import CARD_OPACITY, in_brightness
from . import handout_page, marks, pictures
from .image_cache import cached_image
from .markup_html import to_html
from .style import liveries
from .style.illumination import IlluminatedInitial
from .style.ornaments import ShortRule
from .style.paper import paper
from .themes import SCRIPTORUM, Palette

#: The palette a sheet is printed in.
PARCHMENT: Palette = SCRIPTORUM

#: The page's printed area, in points from its edges: room for the frame
#: and the band on the binding (left) side.
LEFT, RIGHT, TOP, BOTTOM = 62.0, 50.0, 58.0, 58.0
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
    struck: bool = False,
    family: str = pictures.SERIF,
) -> QFont:
    font = QFont(family)
    font.setPointSizeF(size)
    font.setBold(bold)
    font.setItalic(italic)
    font.setStrikeOut(struck)
    # Hinting snaps each glyph to the writer's coarse 72-dpi grid, which on
    # paper reads as uneven gaps inside words: set the outlines as drawn.
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    font.setKerning(True)
    if caps:
        font.setCapitalization(QFont.Capitalization.SmallCaps)
    return font


def _shade(colour: str, alpha: int) -> QColor:
    shaded = QColor(colour)
    shaded.setAlpha(alpha)
    return shaded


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
    return _picture(artwork.art_symbol(art), colour)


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
    """Draws one Document onto a PDF, in a theme (by name, style.palettes):
    its colours, paper and House mark. On the theme's paper it is drawn in
    the app's brightness (`options.dark`), on plain white in the theme's
    light palette (PrintOptions.prints_dark)."""

    def __init__(
        self,
        path: Path,
        doc: pl.Document,
        options: pl.PrintOptions,
        theme: str = PARCHMENT.name,
        writer: QPdfWriter | None = None,
    ) -> None:
        self.doc = doc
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
        #: The PDF drawn on: its own, or a book's that holds several sheets.
        self.writer = writer or pdf_writer(path, doc.title, options.paper)
        self.width = width - LEFT - RIGHT
        self.height = height - TOP - BOTTOM
        #: Where the printed area starts on each page, in points.
        self.left, self.top = LEFT, TOP
        #: How many pages the document took, once it is being drawn.
        self.page_count = 0
        #: Each picture's pixmap by its bytes, read once while this sheet
        #: is drawn, or why the bytes can't be drawn.
        self._pictures: dict[bytes, handout_page.Drawn] = {}
        self.painter: QPainter | None = None
        self.ink = QColor(self.p["foreground"])
        self.red = QColor(self.p["heading"])
        self.gold = QColor(self.p["accent"])
        self.rule = QColor(self.p["rule"])
        self.label = QColor(self.p["label"])
        self.tint = _shade(self.p["panel"], 90)
        self.band = _shade(self.p["panel"], 45)
        #: The wash inside a ruled panel: cream over light paper, the app's
        #: card ground over dark paper (a cream would grey it).
        self.wash = _card_wash(self.p) if self.p.dark else QColor(CREAM_WASH)
        self._measures: dict[type, Callable] = {
            pl.Title: self._title_h,
            pl.Heading: self._heading_h,
            pl.ScoreBoxes: self._boxes_h,
            pl.Facts: self._facts_h,
            pl.Paragraph: self._paragraph_h,
            pl.Table: self._table_h,
            pl.Entry: self._entry_h,
            pl.Flow: lambda b, w: self._flow_piece(b, w).height,
            pl.Columns: self._columns_h,
            pl.Condition: self._condition_h,
            pl.CombatSummary: lambda b, w: 64.0,
            pl.Weapons: lambda b, w: 46.0 + len(b.rows) * 15,
            pl.Equipment: lambda b, w: 24.0 + b.lines * 14,
            pl.GrimoireTitle: lambda b, w: 62.0,
            pl.Spell: self._spell_h,
            pl.Blanks: lambda b, w: 4.0 + b.lines * 14,
            pl.Passage: lambda b, w: self._passage_doc(b, w).size().height(),
            pl.Flourish: lambda b, w: float(ShortRule.HEIGHT),
            pl.Picture: self._picture_h,
            pl.NewPage: lambda b, w: 0.0,
        }
        self._painters: dict[type, Callable] = {
            pl.Title: self._title,
            pl.Heading: self._heading,
            pl.ScoreBoxes: self._boxes,
            pl.Facts: self._facts,
            pl.Paragraph: self._paragraph,
            pl.Table: self._table,
            pl.Entry: self._entry,
            pl.Flow: self._flow,
            pl.Columns: self._columns,
            pl.Condition: self._condition,
            pl.CombatSummary: self._combat,
            pl.Weapons: self._weapons,
            pl.Equipment: self._equipment,
            pl.GrimoireTitle: self._grimoire_title,
            pl.Spell: self._spell,
            pl.Blanks: self._blanks,
            pl.Passage: self._passage,
            pl.Flourish: self._flourish,
            pl.Picture: self._placed_picture,
            pl.NewPage: lambda *args: None,
        }

    # ------------------------------------------------------------ text

    @property
    def qp(self) -> QPainter:
        assert self.painter is not None
        return self.painter

    def text_height(self, words: str, font: QFont, width: float) -> float:
        metrics = QFontMetricsF(font, self.writer)
        flags = int(Qt.TextFlag.TextWordWrap)
        return metrics.boundingRect(QRectF(0, 0, width, 100000), flags, words).height()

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

    def box(self, x: float, y: float, filled: bool = False, side: float = 9) -> None:
        self.qp.setPen(QPen(self.ink, 0.7))
        self.qp.setBrush(self.ink if filled else Qt.BrushStyle.NoBrush)
        self.qp.drawRect(QRectF(x, y, side, side))
        self.qp.setBrush(Qt.BrushStyle.NoBrush)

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

    def measure(self, block: pl.Block, width: float) -> float:
        return self._measures[type(block)](block, width)

    def _title_h(self, block: pl.Title, width: float) -> float:
        return 64.0

    def _heading_h(self, block: pl.Heading, width: float) -> float:
        return 30.0 if block.level == 1 else 18.0

    def _boxes_h(self, block: pl.ScoreBoxes, width: float) -> float:
        return 42.0

    def _fact_rows(self, block: pl.Facts) -> list[tuple[tuple[str, str], ...]]:
        n = block.columns
        return [block.facts[i : i + n] for i in range(0, len(block.facts), n)]

    def _fact_row_h(self, row: tuple[tuple[str, str], ...], cell: float) -> float:
        return 10 + max(self.text_height(v, _font(10), cell - 6) for _, v in row)

    def _facts_h(self, block: pl.Facts, width: float) -> float:
        cell = width / block.columns
        return sum(self._fact_row_h(r, cell) + 3 for r in self._fact_rows(block))

    def _paragraph_font(self, block: pl.Paragraph) -> QFont:
        size = 8.5 if block.size == "small" else 10.5
        return _font(
            size,
            bold=block.style == "bold",
            italic=block.style == "italic",
            struck=block.style == "struck",
        )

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
            font = _font(
                size,
                bold=cell.style == "bold",
                italic=cell.style == "italic",
                struck=cell.style == "struck",
            )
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

    #: An entry's name: semibold, a little under the body text, so a page
    #: of Virtues or Boons doesn't sit darker than the prose around it.
    ENTRY_NAME, ENTRY_NOTE = _font(10), _font(7.5, caps=True)
    ENTRY_NAME.setWeight(QFont.Weight.DemiBold)

    def _entry_lines(self, block: pl.Entry, width: float) -> tuple[float, bool]:
        """The height of an entry's name, wrapped to the width, and whether
        its note goes on a line of its own (when it doesn't fit beside)."""
        note = QFontMetricsF(self.ENTRY_NOTE, self.writer).horizontalAdvance(block.note)
        wide = QFontMetricsF(self.ENTRY_NAME, self.writer).horizontalAdvance(block.name)
        beside = not block.note or wide + note + 12 <= width - 6
        name = self.text_height(block.name, self.ENTRY_NAME, width - 6)
        return max(14.0, name), not beside

    def _run_in(self, block: pl.Entry, width: float) -> QTextDocument:
        """A run-in entry as one paragraph `width` wide: its name in
        semibold, its tier and category in small capitals, its summary."""
        doc = QTextDocument()
        doc.documentLayout().setPaintDevice(self.writer)
        doc.setDocumentMargin(0)
        doc.setDefaultFont(_font(9))
        doc.setTextWidth(width)
        label = self.p["label"]
        note = (
            f'&nbsp; <span style="font-size:6.5pt; font-variant:small-caps; '
            f'color:{label}">{html.escape(block.note)}</span>'
            if block.note
            else ""
        )
        summary = (
            f'&nbsp; <span style="color:{label}">{html.escape(block.summary)}</span>'
            if block.summary
            else ""
        )
        doc.setHtml(
            f'<span style="font-size:10pt; font-weight:600; '
            f'color:{self.p["foreground"]}">{html.escape(block.name)}</span>'
            f"{note}{summary}"
        )
        return doc

    def _entry_h(self, block: pl.Entry, width: float) -> float:
        if block.run_in:
            return self._run_in(block, width - 6).size().height()
        name, below = self._entry_lines(block, width)
        summary = (
            self.text_height(block.summary, _font(9), width - 8) if block.summary else 0
        )
        return name + (11 if below else 1) + summary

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
        return 28.0 + max(len(block.fatigue.rows), len(block.wounds.rows) + 1) * 13

    #: A spell's name, Arts, parameters and Casting Total, above its words.
    SPELL_HEAD = 43.0
    #: The space between a spell's paragraphs.
    SPELL_GAP = 4.0

    def _spell_parts(self, block: pl.Spell) -> list[str]:
        """A spell's description, paragraph by paragraph."""
        return [p.strip() for p in block.description.split("\n\n") if p.strip()]

    def _spell_rows(self, block: pl.Spell, width: float) -> tuple[float, ...]:
        """Each paragraph's height, with the space before it."""
        return tuple(
            self.SPELL_GAP + self.text_height(part, _font(9.5), width - 10)
            for part in self._spell_parts(block)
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
        elif isinstance(block, pl.Passage):
            self._passage(block, x, y, w, part)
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
        colour = self.label if block.style == "italic" else self.ink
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
        xs, at = [], x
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
        if block.two_up and block.groups and first > 0 and first not in groups:
            groups[first] = f"{block.group_of(first)} (continued)"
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
            self.line(_shade(self.p["rule"], 140), 0.4, x, y + row, x + w, y + row)
            y += row

    def _entry(self, block: pl.Entry, x: float, y: float, w: float) -> None:
        h = self._entry_h(block, w)
        self.line(self.gold, 1.2, x, y + 2, x, y + h - 1)
        if block.run_in:
            doc = self._run_in(block, w - 6)
            self.qp.save()
            self.qp.translate(x + 6, y)
            doc.drawContents(self.qp)
            self.qp.restore()
            return
        name, below = self._entry_lines(block, w)
        self.text(QRectF(x + 6, y, w - 6, name), block.name, self.ENTRY_NAME)
        if below:
            note = QRectF(x + 6, y + name, w - 6, 11)
            self.text(note, block.note, self.ENTRY_NOTE, self.label)
        else:
            note = QRectF(x, y + 1, w, 14)
            self.text(note, block.note, self.ENTRY_NOTE, self.label, RIGHT_ALIGN)
        top = y + name + (11 if below else 1)
        self.text(QRectF(x + 6, top, w - 8, h), block.summary, _font(9), self.label)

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
        for i, row in enumerate(block.fatigue.rows):
            ry = inside.y() + i * 13
            self.box(inside.x(), ry + 2, row.ticked)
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
        for i, row in enumerate(block.wounds.rows):
            ry = inside.y() + 10 + i * 13
            name = f"{row.name} Wounds" if row.penalty else row.name
            self.text(QRectF(ix, ry, iw * 0.32, 13), name, _font(9.5))
            self.text(QRectF(ix + at[1] * iw, ry, 50, 13), row.range, _font(9.5))
            for k in range(row.boxes):
                self.box(ix + at[2] * iw + k * 11, ry + 2, k < row.ticked)
            self.text(QRectF(ix + at[3] * iw, ry, 30, 13), row.penalty, _font(9.5))
            notes = ix + at[4] * iw
            if row.notes:
                self.text(QRectF(notes, ry, iw * 0.12, 13), row.notes, _font(9.5))
            else:
                self.blank(notes, ry + 11, iw * 0.12)

    def _combat(self, block: pl.CombatSummary, x: float, y: float, w: float) -> None:
        inside = self.panel(x, y, w, 64, "Combat")
        ix, iy, iw = inside.x(), inside.y(), inside.width()
        label = _font(7.5, caps=True)
        for k, (title, value) in enumerate(
            (("Armor Worn", block.armour), ("Modifiers", ""))
        ):
            ry = iy + k * 18
            self.text(QRectF(ix, ry, 70, 12), title, label, self.label)
            if value:
                self.text(QRectF(ix + 70, ry - 2, iw * 0.5, 13), value, _font(9.5))
            self.blank(ix + 70, ry + 10, iw * 0.5)
        for k, (title, value) in enumerate(
            (
                ("Soak", block.soak),
                ("Load", block.load),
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
        xs, at = [], ix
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
        value = _font(10, bold=True)
        for r, row in enumerate(block.rows):
            ry = iy + 22 + r * 15
            if row.name:
                self.text(
                    QRectF(xs[0], ry, self.WEAPON_SHARES[0] * iw, 13),
                    row.name,
                    _font(9.5),
                )
                totals = (row.initiative, row.attack, row.defence, row.damage, row.load)
                for i, total in enumerate(totals, start=1):
                    self.text(
                        QRectF(xs[i], ry, self.WEAPON_SHARES[i] * iw, 13),
                        total,
                        value,
                        None,
                        CENTRE,
                    )
                continue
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
            if k < len(block.items):
                self.text(QRectF(gx, gy - 1, half, 13), block.items[k], _font(9.5))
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
        parts = self._spell_parts(block)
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

    # ------------------------------------------------------------ handouts

    #: An illuminated initial's side on paper, in points: about three
    #: lines of a passage.
    INITIAL = 40
    #: The tallest a placed picture is printed, in points, and the room a
    #: picture Handout leaves under its title.
    PICTURE_TALLEST, UNDER_TITLE = 260.0, 90.0
    #: A picture not to hand: a ruled box this tall naming it, or taller
    #: when its words need more room.
    PLACEHOLDER = 54.0
    #: Its words' size, and the room round them, in points.
    PLACEHOLDER_SIZE, PLACEHOLDER_PAD = 10.5, 6.0

    def _passage_doc(self, block: pl.Passage, width: float) -> QTextDocument:
        """A written Handout's passage as one paragraph `width` wide: its
        markup's bold and italic kept, set where it stands, an initial's
        letter illuminated and floated at its left."""
        doc = QTextDocument()
        doc.documentLayout().setPaintDevice(self.writer)
        doc.setDocumentMargin(0)
        doc.setDefaultFont(
            _font(13, bold=True, caps=True) if block.heading else _font(11.5)
        )
        option = QTextOption(ALIGN.get(block.align, LEFT_ALIGN))
        option.setWrapMode(QTextOption.WrapMode.WordWrap)
        doc.setDefaultTextOption(option)
        doc.setTextWidth(width)
        colour = self.p["heading"] if block.heading else self.p["foreground"]
        body = to_html(block.text, self.p)
        if block.initial:
            # An image's size in HTML is in pixels of 96 to the inch.
            side = (self.INITIAL + 2 * round(self.INITIAL * 0.1)) * (
                96 / self.writer.logicalDpiX()
            )
            doc.addResource(
                QTextDocument.ResourceType.ImageResource,
                QUrl("initial:"),
                rendered(IlluminatedInitial(block.initial, self.p, self.INITIAL)),
            )
            body = (
                f'<img src="initial:" width="{side}" height="{side}" align="left">'
                f"{body}"
            )
        doc.setHtml(f'<div style="color:{colour}">{body}</div>')
        return doc

    def _passage_rows(self, block: pl.Passage, width: float) -> tuple[float, ...]:
        """Each of a passage's lines' heights, top to bottom, so one longer
        than a page can run on between its lines."""
        doc = self._passage_doc(block, width)
        layout = doc.documentLayout()
        tops: set[float] = set()
        line_block = doc.begin()
        while line_block.isValid():
            top = layout.blockBoundingRect(line_block).top()
            lines = line_block.layout()
            tops.update(top + lines.lineAt(k).y() for k in range(lines.lineCount()))
            line_block = line_block.next()
        found = sorted(tops) or [0.0]
        ends = [*found[1:], doc.size().height()]
        return tuple(end - top for top, end in zip(found, ends, strict=True))

    def _passage(
        self,
        block: pl.Passage,
        x: float,
        y: float,
        w: float,
        part: pl.Placement | None = None,
    ) -> None:
        """A passage, or the part of its lines (`first` to `last`) that a
        page has room for."""
        doc = self._passage_doc(block, w)
        skip, tall = 0.0, doc.size().height()
        if part is not None and part.last:
            rows = self._passage_rows(block, w)
            skip = sum(rows[: part.first])
            tall = sum(rows[part.first : part.last])
        self.qp.save()
        self.qp.translate(x, y - skip)
        doc.drawContents(self.qp, QRectF(0, skip, w, tall))
        self.qp.restore()

    def _loaded(self, block: pl.Picture) -> handout_page.Drawn:
        """A picture's bytes drawn, once a sheet, or why they can't be
        (handout_page.loaded: bytes not to hand say why by `missing`)."""
        data = block.data
        if data is None:
            return handout_page.loaded(None, block.missing)
        if data not in self._pictures:
            self._pictures[data] = handout_page.loaded(data)
        return self._pictures[data]

    def _placeholder_doc(self, block: pl.Picture, width: float) -> QTextDocument:
        """A picture's box's words (placeholder_lines) set `width` wide,
        centred, its ✘ in the error colour as on screen."""
        doc = QTextDocument()
        doc.documentLayout().setPaintDevice(self.writer)
        doc.setDocumentMargin(0)
        doc.setDefaultFont(_font(self.PLACEHOLDER_SIZE, italic=True))
        doc.setDefaultTextOption(QTextOption(Align.AlignCenter))
        lines = self.placeholder_lines(block)
        doc.setHtml(handout_page.placeholder_html(lines, self.p, self.PLACEHOLDER_SIZE))
        doc.setTextWidth(width)
        return doc

    def _placeholder_h(self, block: pl.Picture, width: float) -> float:
        """A picture's box's height: PLACEHOLDER, or taller when its words
        need more room."""
        words = self._placeholder_doc(block, width - 2 * self.PLACEHOLDER_PAD)
        return max(self.PLACEHOLDER, words.size().height() + 2 * self.PLACEHOLDER_PAD)

    def placeholder_lines(self, block: pl.Picture) -> list[str]:
        """What a picture's box says when it can't be drawn: as on screen
        (handout_layout.box_lines), worded for the Document's author or a
        reader; a picture still on its way is only named."""
        found = self._loaded(block)
        why = found.why() if isinstance(found, pictures.PictureProblem) else None
        return hl.box_lines(block.number, block.caption, why, self.doc.author)

    def _flourish(self, block: pl.Flourish, x: float, y: float, w: float) -> None:
        del block
        wide = min(w, 220.0)
        picture = rendered(ShortRule(self.p), wide, ShortRule.HEIGHT)
        where = QRectF(x + (w - wide) / 2, y, wide, ShortRule.HEIGHT)
        self.qp.drawPixmap(where, picture, QRectF(picture.rect()))

    def _picture_size(self, block: pl.Picture, width: float) -> QSizeF | None:
        """The size a picture is printed at: its own, a pixel a point, or
        smaller to fit the column and its height; None when it can't be
        drawn."""
        found = self._loaded(block)
        if not isinstance(found, QPixmap):
            return None
        tallest = self.height - self.UNDER_TITLE if block.page else self.PICTURE_TALLEST
        scale = min(1.0, width / found.width(), tallest / found.height())
        return QSizeF(found.width() * scale, found.height() * scale)

    def _picture_h(self, block: pl.Picture, width: float) -> float:
        size = self._picture_size(block, width)
        return self._placeholder_h(block, width) if size is None else size.height()

    def _placed_picture(self, block: pl.Picture, x: float, y: float, w: float) -> None:
        size = self._picture_size(block, w)
        found = self._loaded(block)
        if size is None or not isinstance(found, QPixmap):
            box = QRectF(x, y, w, self._placeholder_h(block, w))
            self.qp.setPen(QPen(self.rule, 0.8, Qt.PenStyle.DashLine))
            self.qp.drawRect(box)
            pad = self.PLACEHOLDER_PAD
            words = self._placeholder_doc(block, w - 2 * pad)
            self.qp.save()
            self.qp.translate(x + pad, y + (box.height() - words.size().height()) / 2)
            words.drawContents(self.qp)
            self.qp.restore()
            return
        where = QRectF(x + (w - size.width()) / 2, y, size.width(), size.height())
        self.qp.drawPixmap(where, found, QRectF(found.rect()))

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
        pieces = []
        for block in self.doc.blocks:
            if isinstance(block, pl.NewPage):
                pieces.append(pl.Piece(0, new_page=True, soft=block.soft))
            elif isinstance(block, pl.Table):
                pieces.append(self._table_piece(block, self.width))
            elif isinstance(block, pl.Flow):
                pieces.append(self._flow_piece(block, self.width))
            elif isinstance(block, pl.Passage):
                # Whole on one page, from a new one if need be; run on
                # between its lines only when longer than a page.
                rows = self._passage_rows(block, self.width)
                pieces.append(
                    pl.Piece(
                        sum(rows),
                        GAP,
                        pl.keeps_with_next(block),
                        rows=rows,
                        whole=True,
                    )
                )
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
                pieces.append(pl.Piece(self.measure(block, self.width), gap, keep))
        return pieces

    def print(self) -> int:
        """Draw the document; how many pages it took."""
        painter = QPainter(self.writer)
        try:
            return self.draw(painter)
        finally:
            painter.end()

    def draw(self, painter: QPainter, *, new_page: bool = False) -> int:
        """Draw the document with `painter` (on this sheet's writer),
        starting a new page first when `new_page` (a book's later sheets);
        how many pages it took."""
        pages = pl.paginate(self.pieces(), self.height)
        self.page_count = len(pages)
        self.painter = painter
        self.qp.setRenderHint(QPainter.RenderHint.Antialiasing)
        try:
            for number, page in enumerate(pages, start=1):
                if number > 1 or new_page:
                    self.writer.newPage()
                self.frame(number)
                for place in page:
                    block = self.doc.blocks[place.index]
                    self.paint(
                        block, self.left, self.top + place.top, self.width, place
                    )
        finally:
            self.painter = None
        return len(pages)


#: How many pixels a point an ornament is drawn at before it goes on the
#: page: the PDF writer flattens gradients, so a gilt or glowing ornament
#: goes on as a sharp picture.
PIXELS_PER_POINT = 4


def rendered(widget: QWidget, width: float = 0, height: float = 0) -> QPixmap:
    """`widget` (an ornament, as the screen draws it) as a sharp picture
    on a clear ground, its pixels taken as points: at its own size, or
    `width` by `height`."""
    if width and height:
        widget.resize(round(width), round(height))
    size = widget.size()
    picture = QPixmap(size.width() * PIXELS_PER_POINT, size.height() * PIXELS_PER_POINT)
    picture.setDevicePixelRatio(PIXELS_PER_POINT)
    picture.fill(Qt.GlobalColor.transparent)
    widget.render(picture, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
    return picture


def pdf_writer(path: Path, title: str, paper: str) -> QPdfWriter:
    """A PDF at `path` on `paper` (print_layout.LETTER or A4), in points,
    with no margins: each sheet draws its own."""
    writer = QPdfWriter(str(path))
    writer.setTitle(title)
    writer.setCreator("Armarius")
    writer.setResolution(72)
    size = (
        QPageSize.PageSizeId.Letter if paper == pl.LETTER else QPageSize.PageSizeId.A4
    )
    writer.setPageLayout(
        QPageLayout(
            QPageSize(size), QPageLayout.Orientation.Portrait, QMarginsF(0, 0, 0, 0)
        )
    )
    return writer


def print_book(
    title: str,
    sheets: Sequence[tuple[pl.Document, str]],
    path: Path,
    options: pl.PrintOptions = pl.DEFAULT_OPTIONS,
) -> list[int]:
    """Print several documents, each in its own theme, one after another
    in one PDF at `path` titled `title`, each from a fresh page, with a
    bookmark for each (pdf_outline); the page each starts on, from 0.

    Pattern: Composite: the book is its documents drawn by the same
    renderer, one after another."""
    if pictures.DISPLAY not in QFontDatabase.families():
        pictures.register_fonts()
    writer = pdf_writer(path, title, options.paper)
    painter = QPainter(writer)
    starts: list[int] = []
    at = 0
    try:
        for k, (doc, theme) in enumerate(sheets):
            starts.append(at)
            sheet = Sheet(path, doc, options, theme, writer=writer)
            at += sheet.draw(painter, new_page=k > 0)
    finally:
        painter.end()
    add_outline(path, [(doc.title, start) for (doc, _), start in zip(sheets, starts)])
    return starts


def print_document(
    doc: pl.Document,
    path: Path,
    options: pl.PrintOptions = pl.DEFAULT_OPTIONS,
    theme: str = PARCHMENT.name,
) -> int:
    """Print `doc` to the PDF at `path` in `theme` (by name); how many
    pages it took."""
    if pictures.DISPLAY not in QFontDatabase.families():
        pictures.register_fonts()
    return Sheet(path, doc, options, theme).print()
