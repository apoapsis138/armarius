"""A form's "tiles" field on the desktop (form_spec.DialogField): one tile
per option, its picture over its caption, the chosen one in heading ink
and underlined, the others dim. A click picks a tile; the arrows move
between them and Space picks (Enter is the form's: it rolls). The Roll form's Die is one: Stress
is the Chronicle's exploding die (drawn_die.Die, doubled and blank), Simple
the plain ten-sided die."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QKeyEvent, QMouseEvent
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import form_spec
from ..form_spec import DialogField
from . import pictures
from .drawn_die import Die
from .style.pieces import heading_ink, own_sheet
from .style.tokens import LABEL, XS, M
from .themes import Palette
from .widgets import serif

#: A tile's size and its picture's, in pixels: the drawing's own.
TILE_WIDTH, TILE_HEIGHT, PICTURE = 80, 76, 46

_BACK = (Qt.Key.Key_Left, Qt.Key.Key_Up)
_FORWARD = (Qt.Key.Key_Right, Qt.Key.Key_Down)
#: Enter is left to the form, whose Roll it presses.
_PICK = (Qt.Key.Key_Space,)


def _picture(name: str, ink: str, p: Palette) -> QWidget:
    if not name:
        blank = QWidget()  # the caption alone, at the height of the rest
        blank.setFixedSize(PICTURE, PICTURE)
        return blank
    if name == form_spec.STRESS_DIE:
        return Die(
            None, ink, PICTURE, "tile-picture", doubled=True, paper=p["background"]
        )
    label = QLabel()
    label.setPixmap(pictures.icon(name, ink, PICTURE).pixmap(PICTURE, PICTURE))
    label.setFixedSize(PICTURE, PICTURE)
    label.setStyleSheet(own_sheet("background:transparent; border:none"))
    return label


class Tile(QWidget):
    """One option of a Tiles field, focusable and named for a screen
    reader by its caption."""

    def __init__(
        self, value: Any, caption: str, picture: str, row: Tiles, p: Palette
    ) -> None:
        super().__init__()
        self.value, self.row, self.p = value, row, p
        self.picture_name = picture
        #: Whether it is drawn chosen; None until it is first drawn.
        self.chosen: bool | None = None
        self.setObjectName("tile")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedSize(TILE_WIDTH, TILE_HEIGHT)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(caption)
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(0, 0, 0, XS)
        self.column.setSpacing(0)
        self.picture = QWidget()
        self.column.addWidget(self.picture, 0, Qt.AlignmentFlag.AlignHCenter)
        self.caption = QLabel(caption)
        self.caption.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.column.addWidget(self.caption)

    def light(self, chosen: bool) -> None:
        """Draw it chosen (heading ink, bold caption, underlined) or not;
        nothing to do if it is drawn so already."""
        if chosen == self.chosen:
            return
        self.chosen = chosen
        p = self.p
        ink = heading_ink(p) if chosen else p["dim"]
        edge = heading_ink(p) if chosen else "transparent"
        # The tile's own rules, by its name (own_sheet takes no selector).
        # Focus shows by a dotted edge, whichever tile is chosen.
        self.setStyleSheet(
            f"QWidget#tile {{ background:transparent; border:1px solid"
            f" transparent; border-bottom:2px solid {edge}; }}"
            f" QWidget#tile:focus {{ border:1px dotted {p['dim']};"
            f" border-bottom:2px solid {edge}; }}"
        )
        picture = _picture(self.picture_name, ink, p)
        self.column.replaceWidget(self.picture, picture)
        self.picture.deleteLater()
        self.picture = picture
        font = serif(LABEL)
        font.setWeight(QFont.Weight.DemiBold if chosen else QFont.Weight.Normal)
        self.caption.setFont(font)
        self.caption.setStyleSheet(
            own_sheet(f"color:{ink}; background:transparent; border:none")
        )

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(
            event.position().toPoint()
        ):
            self.row.pick(self.value)
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key in _PICK:
            self.row.pick(self.value)
        elif key in _BACK or key in _FORWARD:
            self.row.step_focus(self, -1 if key in _BACK else 1)
        else:
            super().keyPressEvent(event)


class Tiles(QWidget):
    """A "tiles" field: its options side by side; `value` is the chosen
    one's, and `changed` is called when a tile is picked."""

    def __init__(
        self, spec: DialogField, p: Palette, changed: Callable[[], None]
    ) -> None:
        super().__init__()
        self.changed = changed
        options, chosen = form_spec.select_choices(spec)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(M)
        self.tiles = [
            Tile(value, caption, spec.pictures.get(value, ""), self, p)
            for caption, value in options
        ]
        for tile in self.tiles:
            row.addWidget(tile)
        row.addStretch(1)
        self.value: Any = None
        self.put(chosen if chosen is not None else options[0][1])

    def tile(self, value: Any) -> Tile:
        return next(tile for tile in self.tiles if tile.value == value)

    def put(self, value: Any) -> None:
        """Choose `value`'s tile without telling the form."""
        self.value = value
        for tile in self.tiles:
            tile.light(tile.value == value)
            if tile.value == value:
                # The row's label (a buddy) and Tab go to the chosen tile.
                self.setFocusProxy(tile)

    def pick(self, value: Any) -> None:
        """Choose `value`'s tile, as a click does."""
        if value != self.value:
            self.put(value)
            self.changed()

    def step_focus(self, tile: Tile, step: int) -> None:
        at = (self.tiles.index(tile) + step) % len(self.tiles)
        self.tiles[at].setFocus(Qt.FocusReason.TabFocusReason)
