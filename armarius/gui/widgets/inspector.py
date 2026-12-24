"""The inspector: what a chosen row says, beside its list."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QPaintEvent, QPixmap, QResizeEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import motion, pictures
from ..markup_html import to_html
from ..style import gilding, liveries
from ..style.paper import lift
from ..style.pieces import heading as heading_font
from ..style.pieces import own_sheet, serif, text
from ..style.tokens import HEADING, HINT, VALUE, XL
from ..themes import Palette
from .layouts import discard, rule

#: What the inspector shows beside a title: an SVG symbol, or a picture.
Symbol = Path | QPixmap | None


class InkingIn(QWidget):
    """Laid over the inspector while a new item inks in: the bare leaf,
    fading away to show the words on it (for the first part of `at`, 0
    to 1), and a band of light crossing the gilt from left to right. It
    takes no clicks."""

    def __init__(self, inspector: QWidget, p: Palette) -> None:
        super().__init__(inspector)
        self.p, self.at = p, 1.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        rect = QRectF(self.rect())
        bare = 1 - min(1.0, self.at * 1.5)
        if bare > 0:
            painter.setOpacity(bare)
            gilding.gilt_leaf(painter, rect, self.p)
            painter.setOpacity(1.0)
        gilding.sheen(painter, rect, self.at)
        painter.end()


#: Where the inspector's text starts, from its left and right edges.
INSPECTOR_MARGIN = 26


#: The setting that remembers the inspector folded away.
INSPECTOR_FOLDED = "inspector_pane_collapsed"


class Inspector(QFrame):
    """The panel beside every chapter that shows what was last chosen: a
    symbol, a title, a line under it and the details (app markup) in the
    serif, on a gilt leaf (gilding.gilt_leaf). A new item inks in."""

    #: How far a new item's title drifts up as it inks in, in pixels.
    DRIFT = 4

    #: Told each time an item is shown (show_item), so what was chosen
    #: before can let go of its outline.
    shown = Signal()

    def __init__(self, p: Palette) -> None:
        super().__init__()
        self.p = p
        self.setObjectName("inspector")
        self.setStyleSheet(
            "QFrame#inspector { background:transparent; border:none; }"
            " QFrame#inspector QLabel { background:transparent; }"
        )
        lift(self, p, blur=24, drop=0)
        self.setMinimumWidth(280)
        column = QVBoxLayout(self)
        column.setContentsMargins(INSPECTOR_MARGIN, XL, INSPECTOR_MARGIN, XL)
        top = self.top = QHBoxLayout()
        self.action: QWidget | None = None
        #: The control that folds the Inspector away, on a record's page.
        self.fold: QWidget | None = None
        self.symbol = QLabel()
        top.addWidget(self.symbol)
        self.title = text("", p["heading"], heading_font(HEADING, p), wrap=True)
        self.title.setContentsMargins(0, 0, 0, self.DRIFT)
        top.addWidget(self.title, 1)
        column.addLayout(top)
        self.subtitle = text("", p["label"], serif(HINT, italic=True), wrap=True)
        column.addWidget(self.subtitle)
        column.addWidget(rule(p))
        self.body = QLabel()
        self.body.setFont(serif(VALUE))
        self.body.setTextFormat(Qt.TextFormat.RichText)
        self.body.setWordWrap(True)
        self.body.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        words = QWidget()
        self.under = QVBoxLayout(words)
        self.under.setContentsMargins(0, 0, 0, 0)
        self.under.addWidget(self.body)
        self.under.addStretch(1)
        #: What `show_item` put under the words.
        self.extra: QWidget | None = None
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(words)
        area.setStyleSheet(own_sheet("background:transparent"))
        column.addWidget(area, 1)
        self.ink = InkingIn(self, p)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        gilding.gilt_leaf(painter, QRectF(self.rect()), self.p)
        # A House theme's mark, watermarked faintly at the leaf's foot.
        liveries.look(self.p).inspector_mark(
            painter, QRectF(self.rect()).adjusted(14, 14, -14, -14), self.p
        )
        painter.end()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.ink.setGeometry(self.rect())

    def _ink_in(self) -> None:
        """The new item inks in on the leaf, its title drifting up a few
        pixels, as a sheen of light crosses the gilt."""
        if not self.isVisible():
            return
        ink = self.ink
        ink.setGeometry(self.rect())

        def step(value: float) -> None:
            ink.at = value
            drift = round(self.DRIFT * (1 - min(1.0, value * 1.5)))
            self.title.setContentsMargins(0, drift, 0, self.DRIFT - drift)
            ink.update()

        ink.show()
        ink.raise_()
        motion.tween(ink, step, motion.SLOW, name="ink", done=ink.hide)

    def show_item(
        self,
        title: str,
        subtitle: str,
        markup: str,
        symbol: Symbol = None,
        action: QWidget | None = None,
        extra: QWidget | None = None,
    ) -> None:
        """Show an item: `symbol` is an Art's or House's SVG, drawn small in
        the heading colour, or a picture already drawn (an Ability's mark),
        shown at its own size; `action` goes at the top right (a switch),
        and `extra` under the words (pictures of the choices)."""
        self._ink_in()
        self._drop_extras()
        self.extra = extra
        if extra is not None:
            self.under.insertWidget(1, extra)
        self.action = action
        if action is not None:
            # Left of the fold (set_fold), which stays at the corner.
            at = self.top.count() - (self.fold is not None)
            self.top.insertWidget(at, action, 0, Qt.AlignmentFlag.AlignTop)
        self.title.setText(title)
        self.subtitle.setText(subtitle)
        self.subtitle.setVisible(bool(subtitle))
        self.body.setText(to_html(markup, self.p))
        if symbol is None:
            self.symbol.hide()
        else:
            if isinstance(symbol, Path):
                symbol = pictures.pixmap(symbol, self.p["heading"], 34, 2.0)
            self.symbol.setPixmap(symbol)
            self.symbol.show()
        self.shown.emit()

    def _drop_extras(self) -> None:
        """Take away the last item's switch and pictures."""
        for widget in (self.extra, self.action):
            if widget is not None:
                discard(widget)
        self.extra = self.action = None

    def set_fold(self, button: QWidget) -> None:
        """Put `button` (FoldingPane.fold_button) at the top right corner,
        right of any switch an item brings."""
        self.fold = button
        self.top.addWidget(button, 0, Qt.AlignmentFlag.AlignTop)

    def showing(self, title: str, subtitle: str) -> bool:
        """Whether the item shown has this title and line."""
        return (self.title.text(), self.subtitle.text()) == (title, subtitle)

    def clear(self) -> None:
        """Show nothing, as when the item shown has gone from its list:
        no ink, and nothing told (`shown`), as nothing new is shown."""
        self._drop_extras()
        self.title.setText("")
        self.subtitle.setText("")
        self.subtitle.hide()
        self.body.setText("")
        self.symbol.hide()
