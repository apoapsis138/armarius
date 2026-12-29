"""Status pills, filter chips, setting values and tier badges."""

from __future__ import annotations

from collections.abc import Callable
from typing import Final, Literal, overload

from PySide6.QtCore import QPointF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QShowEvent
from PySide6.QtWidgets import QLabel, QPushButton, QWidget

from ...style import palettes as pal
from ...style.palettes import Palette
from ..plain_text import PlainLabel
from .sheet import card_edge_token, repolish
from .tokens import DATA, S
from .typography import own_sheet

#: Every tier pill's size, wide enough for Minor and Major.
TIER_BADGE = QSize(72, 24)

#: The three kinds of pill (`pill`): a status, read and never clicked; a
#: filter chip, outlined and filled when chosen; a setting's value, drawn
#: as a form's dropdown.
STATUS: Final = "status"
FILTER: Final = "filter"
SETTING: Final = "setting"
#: How far a status pill's tint goes from the page towards its colour.
TINT = 0.15
#: A pill's type: small, in the data face, so it reads as a mark, not prose.
_PILL_TYPE = f"font-family:'{DATA.face}'; font-size:{DATA.size}pt"


def status_tint(colour: str, p: Palette) -> tuple[str, str]:
    """A soft status pill's (ground, ink): `colour` laid faintly on the
    page, and `colour` made as dark or light as it must be to read there."""
    ground = pal.mixed(p["background"], colour, TINT)
    return ground, pal.retuned(colour, ground, pal.READABLE)


class SettingValue(QPushButton):
    """A setting's value, as a form's dropdown draws it: the value on the
    field's ground in a ruled box, with a caret at the right."""

    CARET = 4.0

    def __init__(self, words: str, colour: str, p: Palette | None = None) -> None:
        super().__init__(words)
        self.colour = colour
        self.setObjectName("picker")
        self.setProperty("setting", True)
        if p is not None:
            self.setProperty("draft", p.ruled)
            if (token := card_edge_token(colour, p)) is not None:
                self.setProperty("tone", token)

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self.colour))
        x, y, c = self.width() - S - self.CARET, self.height() / 2, self.CARET
        painter.drawPolygon(
            [
                QPointF(x - c, y - c / 2),
                QPointF(x + c, y - c / 2),
                QPointF(x, y + c / 2),
            ]
        )
        painter.end()


class StatusPill(PlainLabel):
    """A status pill's label: the arrow cursor, as a click on it does
    nothing; inside something a click opens (a clickable card), the click
    goes on to that, so the pill shows its hand instead."""

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if _opens_on_click(self.parentWidget()):
            self.unsetCursor()
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)


def _opens_on_click(widget: QWidget | None) -> bool:
    """Whether `widget` or one it lies in shows the hand: a click there
    does something."""
    while widget is not None:
        if (
            widget.testAttribute(Qt.WidgetAttribute.WA_SetCursor)
            and widget.cursor().shape() == Qt.CursorShape.PointingHandCursor
        ):
            return True
        widget = widget.parentWidget()
    return False


@overload
def pill(
    kind: Literal["status"], words: str, colour: str, p: Palette, *, solid: bool = ...
) -> QLabel: ...
@overload
def pill(
    kind: Literal["filter"],
    words: str,
    colour: str,
    p: Palette,
    *,
    on_click: Callable[[], None],
    chosen: bool = ...,
) -> QPushButton: ...
@overload
def pill(
    kind: Literal["setting"],
    words: str,
    colour: str,
    p: Palette,
    *,
    on_click: Callable[[], None],
) -> QPushButton: ...
def pill(
    kind: str,
    words: str,
    colour: str,
    p: Palette,
    *,
    solid: bool = False,
    on_click: Callable[[], None] | None = None,
    chosen: bool = False,
) -> QLabel | QPushButton:
    """A pill of one of three kinds, each looking like what it does:

    - STATUS (Fresh, In play, a Virtue's tier): a label, never a button, with
      the arrow cursor (StatusPill: on a clickable card, the card's hand, and
      a click goes on to the card); a soft tint of `colour` with no border, or with
      `solid` filled with `colour`, its words in the page colour or whatever
      reads there (palettes.words_on).
    - FILTER (Ahead's Show, a history's records): outlined in `colour`,
      filled in heading ink when `chosen`, with a hand cursor; clicking it
      runs `on_click`.
    - SETTING (a saga setting's value): drawn as a form's dropdown, its
      words in `colour`; clicking it runs `on_click`."""
    if kind == STATUS:
        label = StatusPill(words)
        if solid:
            ground, ink = colour, pal.words_on(colour, p)
        else:
            ground, ink = status_tint(colour, p)
        label.setStyleSheet(
            own_sheet(
                f"color:{ink}; background:{ground}; border:none; border-radius:9px;"
                f" padding:1px {S}px; font-weight:600; {_PILL_TYPE}"
            )
        )
        return label
    if on_click is None:
        raise TypeError(f"a {kind} pill needs on_click")
    if kind == SETTING:
        button: QPushButton = SettingValue(words, colour, p)
    else:
        assert kind == FILTER, kind
        button = QPushButton(words)
        button.setObjectName("chip")
        button.setCheckable(True)
        light_chip(button, chosen, colour, p)
        # Qt toggles it on a click; it says what it's drawn as until the page
        # chooses it and draws it again, or lights it (light_chip).
        button.toggled.connect(
            lambda: button.setChecked(bool(button.property(_CHOSEN)))
        )
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.clicked.connect(lambda _checked=False: on_click())
    return button


#: The property a FILTER pill keeps whether it is lit in.
_CHOSEN = "chosen"


def light_chip(button: QPushButton, chosen: bool, colour: str, p: Palette) -> None:
    """Draw a FILTER pill (`pill`) lit, filled in heading ink, or not,
    outlined in `colour`: as it is made, and again by a page that keeps its
    chips when the choice changes."""
    token = card_edge_token(colour, p)
    tone = token if token and token != "label" else None
    if (
        button.property("chip") is True
        and button.property(_CHOSEN) is chosen
        and button.property("draft") is p.ruled
        and button.property("tone") == tone
        and button.property("paletteName") == p.name
        and button.isChecked() is chosen
    ):
        return
    button.setProperty("chip", True)
    button.setProperty("draft", p.ruled)
    button.setProperty(_CHOSEN, chosen)
    button.setProperty("tone", tone)
    button.setProperty("paletteName", p.name)
    button.setChecked(chosen)
    repolish(button)


def badge(words: str, colour: str, p: Palette) -> QLabel:
    """A solid status pill (`pill`): a book's abbreviation, a power's level."""
    return pill(STATUS, words, colour, p, solid=True)


def tier_badge(tier: str, colour: str, p: Palette) -> QLabel:
    """A Virtue's, Flaw's, Boon's or Hook's tier, as a solid status pill of
    one size whatever its word or the card beside it; a Free one is dimmed."""
    label = badge(tier, p["dim"] if tier == "Free" else colour, p)
    label.setFixedSize(TIER_BADGE)
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return label
