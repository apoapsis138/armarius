"""What a record's page draws to manage the record itself: its Manage
chapter (Export, Update from a File, Print to PDF, Delete: the record as a
file rather than as part of the saga) and, in its header, the In Creation / In Play
toggle with the Creation Worksheet beside it, and its bookmark.

The chapter is built from the core's list of what the record offers
(menu_forms.manage_items), as each sheet is built from the core's text.
Moving between the modes changes the page's palette (themes.for_mode);
the window cross-fades from how it looked before (motion.fade_from).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGridLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import atlas, picture_files, seat, viewing, world
from ..actions import NodeKind
from ..commands import Command
from ..forms import menu as menu_forms
from ..forms import reveal as reveal_forms
from ..forms.menu import DELETE_RECORD
from ..forms.page import Page
from ..models import FULL, Character, Covenant, Laboratory
from ..picture_files import PictureSource
from . import pictures
from .bookmark import Ribbon, with_seal
from .cards import edit_button
from .markup_html import plain
from .seal import Seal
from .style.pieces import chapter_title, own_sheet, scrolling_page, serif, text
from .style.tokens import HEADING, VALUE, XS, L, M
from .themes import Palette
from .widgets.buttons import set_anchor
from .widgets.layouts import rule

#: Runs a command, then (once its last step is answered) `then` instead
#: of drawing the page again.
RunThen = Callable[[Command, Callable[[], None] | None], None]

#: A record with an In Creation / In Play mode.
Moded = Character | Covenant | Laboratory

#: The icon of each entry of the Manage chapter (artwork.ICON_NAMES).
ICONS: dict[str, str] = {
    "export_record": "export",
    "export_markdown": "export",
    "update_record": "update",
    "edit_interests": "deeds",
    "show_on_map": "atlas",
    DELETE_RECORD: "delete",
}

#: The pages that can be bookmarked, by the kind the bookmark names
#: (troupe.KIND_TITLES).
BOOKMARKED: dict[NodeKind, str] = {
    NodeKind.CHARACTER: "character",
    NodeKind.COVENANT: "covenant",
    NodeKind.LABORATORY: "laboratory",
    NodeKind.FAMILIAR: "familiar",
    NodeKind.TRIBUNAL: "tribunal",
    NodeKind.NEIGHBOUR: "neighbour",
    NodeKind.CREATURE: "creature",
}

#: The records Show on Map finds on the Atlas, by the kind a Ref names.
ON_MAPS: dict[NodeKind, str] = {
    NodeKind.COVENANT: "covenants",
    NodeKind.LABORATORY: "laboratories",
    NodeKind.NEIGHBOUR: "neighbours",
    NodeKind.CREATURE: "creatures",
}

#: Show on Map: the desktop's own, as only it draws the Atlas.
SHOW_ON_MAP = "Show on Map"
SHOW_ON_MAP_DETAIL = "Open the saga's Atlas on the map this shows on, at its pin."

#: The heading over a page's display choices (manage_chapter).
DISPLAY = "Display"

#: Print to PDF: the desktop's own, as only it draws the page for paper.
PRINT = "Print to PDF"
PRINT_DETAIL = (
    "Lay the record out for paper and save it as a PDF to print or send: "
    "choose US Letter or A4, and for a character short or full spells and a "
    "parchment or plain white page."
)


@dataclass(frozen=True)
class RecordControls:
    """The window's side of a record's page: the page as the core's
    menus see it, how to run a command, where to go once the record is
    deleted, how to change its mode, how to open its worksheet and how to
    print it."""

    page: Page
    run: RunThen
    up: Callable[[], None]
    toggle_mode: Callable[[Moded], None]
    worksheet: Callable[[str], None]
    print_pdf: Callable[[], None] | None = None
    #: Open the Atlas on a record's pin: its Ref kind and id.
    show_on_map: Callable[[str, str], None] | None = None
    #: Where the page's pictures are read from (the window's saga store).
    picture: PictureSource = picture_files.local_picture
    #: Where a new picture is kept (the window's saga store: in a Joined
    #: game, sent up to the host).
    keep: picture_files.PictureKeeper = picture_files.keep_local
    #: Whether the host said it hasn't a picture, at a seat, where one not
    #: read yet may still be coming (None: not a seat).
    picture_lacks: Callable[[str, str], bool] | None = None

    def chapter(self, p: Palette, display: Sequence[QWidget] = ()) -> QWidget:
        return manage_chapter(self, p, display)

    def bookmark(self, p: Palette) -> QWidget | None:
        """The record's bookmark (bookmark.py), for its page's header, with
        its seal under it where the players may not know of it: shown to
        the storyguide only, a click revealing or hiding it."""
        page = self.page
        kind = BOOKMARKED.get(page.kind) if page.kind is not None else None
        record = page.record_to_delete()
        if kind is None or record is None:
            return None
        ribbon = Ribbon(page.saga.id, kind, record.id, p)
        if not viewing.can_be_unknown(record) or not viewing.offers("reveal"):
            return ribbon
        known = viewing.is_known(record)
        step = reveal_forms.conceal if known else reveal_forms.reveal
        saga = page.saga
        seal = Seal(known, p, lambda: self.run(step(saga, record), None))
        return with_seal(ribbon, seal)

    def mode(self, p: Palette) -> QWidget | None:
        record = self.page.creation_record()
        if record is None or getattr(record, "detail", FULL) != FULL:
            return None
        if seat.read_only():
            # In Creation / In Play changes the record.
            return None
        return ModeToggle(record, p, self.toggle_mode, self.worksheet)


def manage_chapter(
    controls: RecordControls, p: Palette, display: Sequence[QWidget] = ()
) -> QWidget:
    """A button and a line on what it does for each of the core's Manage
    entries; Delete last, set apart, in the warning colour. Under them,
    under a Display heading, the page's `display` choices: how this kind
    of page is drawn, kept in the app's settings rather than the saga."""
    page = controls.page
    grid_box = QWidget()
    grid = QGridLayout(grid_box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(L)
    grid.setVerticalSpacing(M)
    grid.setColumnStretch(1, 1)
    entries: list[tuple[str, str, str, Callable[[], None]]] = []
    for item in menu_forms.manage_items(page):
        then = controls.up if item.action == DELETE_RECORD else None
        if item.action == "promote":
            then = _worksheet_once_creating(controls)
        entries.append(
            (
                item.action,
                plain(item.label),
                item.detail,
                _runs(controls, item.action, then),
            )
        )
    at_end = len(entries) - (entries[-1][0] == DELETE_RECORD if entries else 0)
    if controls.print_pdf is not None:
        entries.insert(at_end, ("print", PRINT, PRINT_DETAIL, controls.print_pdf))
        at_end += 1
    shown = _show_on_map(controls)
    if shown is not None:
        entries.insert(at_end, ("show_on_map", SHOW_ON_MAP, SHOW_ON_MAP_DETAIL, shown))
    for row, (action, label, detail, go) in enumerate(entries):
        deleting = action == DELETE_RECORD
        # A menu the entry asks drops from here (Choose.anchor).
        button = set_anchor(
            edit_button(label, p, go, ICONS.get(action, "export")), action
        )
        if deleting:
            button.setIcon(pictures.icon("delete", p["text-error"], 16))
            button.setStyleSheet(
                own_sheet(f"color:{p['text-error']}; border-color:{p['text-error']}")
            )
            if row:
                grid.addWidget(rule(p), 2 * row - 1, 0, 1, 2)
        button.setToolTip(label)
        grid.addWidget(button, 2 * row, 0, Qt.AlignmentFlag.AlignTop)
        grid.addWidget(
            text(detail, p["label"], serif(VALUE, italic=True), wrap=True),
            2 * row,
            1,
        )
    parts: list[QWidget] = [chapter_title("Manage", p), grid_box]
    if display:
        parts += [rule(p), text(DISPLAY, p["heading"], serif(HEADING, caps=True))]
        parts += display
    return scrolling_page(p, *parts)


def _show_on_map(controls: RecordControls) -> Callable[[], None] | None:
    """Show on Map, for a record the Atlas shows on one of its maps."""
    page, show = controls.page, controls.show_on_map
    kind = ON_MAPS.get(page.kind) if page.kind is not None else None
    record = page.record_to_delete()
    if show is None or kind is None or record is None:
        return None
    if not atlas.maps_showing(page.saga, kind, record.id):
        return None
    return lambda: show(kind, record.id)


def _runs(
    controls: RecordControls, action: str, then: Callable[[], None] | None
) -> Callable[[], None]:
    """Run the Manage entry `action`, then `then` (or draw the page again)."""
    return lambda: controls.run(menu_forms.command(controls.page, action), then)


def _worksheet_once_creating(controls: RecordControls) -> Callable[[], None] | None:
    """After Promote: a sketch promoted to Full is In Creation, and its
    Creation Worksheet opens on what it already has; any other promotion
    draws the page again (None)."""
    record = controls.page.creation_record()
    if record is None or world.promoted(getattr(record, "detail", FULL)) != FULL:
        return None
    return lambda: controls.worksheet(record.id)


class ModeToggle(QWidget):
    """The record's mode, quietly, in its header: a quill while it is In
    Creation, a seal In Play; clicking moves it to the other (the core
    asks first). While it is In Creation, its Creation Worksheet is a
    click away beside it."""

    def __init__(
        self,
        record: Moded,
        p: Palette,
        toggle: Callable[[Moded], None],
        worksheet: Callable[[str], None],
    ) -> None:
        super().__init__()
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(XS)
        creating = record.in_creation
        self.switch = QPushButton(
            pictures.icon("in_creation" if creating else "in_play", p["label"], 16),
            " In Creation" if creating else " In Play",
        )
        self.switch.setObjectName("crumb")
        self.switch.setFlat(True)
        self.switch.setCursor(Qt.CursorShape.PointingHandCursor)
        self.switch.setToolTip(
            "Move to In Play" if creating else "Move back to In Creation"
        )
        self.switch.clicked.connect(lambda _checked=False: toggle(record))
        column.addWidget(self.switch, 0, Qt.AlignmentFlag.AlignRight)
        self.worksheet: QPushButton | None = None
        if creating:
            self.worksheet = QPushButton(
                pictures.icon("worksheet", p["label"], 16), " Worksheet"
            )
            self.worksheet.setObjectName("crumb")
            self.worksheet.setFlat(True)
            self.worksheet.setCursor(Qt.CursorShape.PointingHandCursor)
            self.worksheet.setToolTip("Open the Creation Worksheet")
            self.worksheet.clicked.connect(lambda _checked=False: worksheet(record.id))
            column.addWidget(self.worksheet, 0, Qt.AlignmentFlag.AlignRight)
        column.addStretch(1)
