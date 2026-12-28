"""The desktop main window: one page at a time, with a trail across the top
back to the pages above it and a printer's headpiece over every page.

This is the shell the ported pages go into. It opens on the Saga list; a
saga's page is under that, and a character's sheet or a feature's page
(slots.py) under the saga's.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, Qt
from PySide6.QtGui import QCloseEvent, QKeySequence, QResizeEvent, QShortcut, QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QMainWindow,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import paths
from ..catalog import Catalog
from ..paths import APP_NAME
from ..port import (
    PageView,
    Picked,
    SheetView,
    WorksheetView,
    character_sheet,
    character_worksheet,
    saga_content_view,
    saga_view,
)
from ..saga_list import SAGA_SUFFIX
from ..seats import DESKTOP
from ..store import StoreError
from . import joined, pictures, settings_window, widgets
from .changes import Changes
from .character_sheet import CharacterSheet
from .content_page import SAGA_CONTENT, SagaContentPage
from .dress import dress_application
from .help_over import HelpOver
from .icon import app_icon
from .medallions import SeasonHeadpiece
from .notice import Notice, reason
from .open_saga import OpenSaga
from .print_record import exports
from .saga_page import SagaPage
from .settings_window import SettingsWindow
from .slots import SHELL_PAGES
from .steps import Steps
from .style import snapping, tab_order
from .style.frame import (
    DragStrip,
    Grips,
    WindowButtons,
    native_frame_event,
    window_state_changed,
)
from .style.paper import Paper
from .style.tokens import XS, M, S
from .themes import Palette, liveries, remember_theme, saved_choice
from .trail import draw_trail
from .worksheet import WorksheetPage


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        # The window draws its own title bar (frame.py).
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        #: The theme the desktop is drawn in (liveries.THEMES), and whether
        #: in its dark palette: one switch for every theme.
        self.theme, self.dark = saved_choice()
        #: The saga on show; None on the Saga list.
        self.saga: OpenSaga | None = None
        #: The active joined Remote-seat session and whether it is on show.
        self.joined: joined.JoinedSession | None = None
        self.in_joined = False
        self.remote = joined.RemoteHooks()
        #: The character whose sheet is on show, by id; None on any other page.
        self._character: str | None = None
        #: Their Creation Worksheet is on show in place of the sheet.
        self._making = False
        #: The page on show is a record In Creation, or its Worksheet.
        self._drafting = False
        #: The page on show by its key (`open_page`); None on any other.
        self._slot: str | None = None
        #: The books' entries each saga is opened with; None for the Definitive
        #: Edition's. A saga's own sources are added by its writer.
        self.catalog: Catalog | None = None
        #: The Settings window, once opened.
        self._settings: SettingsWindow | None = None
        self.steps = Steps(self)
        #: Shows a step as a window and waits for it (a test answers it).
        self.ask: Callable[[QDialog], int] = self.steps.present
        #: The chapter each page was last left on in this sitting, by `_shown`;
        #: the saga's own page is on show with nothing else named.
        self._chapters: dict[tuple[str | None, str | None, bool], str] = {}
        #: Asks for each change to the open saga, and has it made.
        self.changes = Changes(self)
        #: The window is short (under COMPACT_BELOW): the rail draws short rows.
        self.compact = False
        self._page: QWidget = QScrollArea()

        self.body = Paper(self.palette_)
        layout = QVBoxLayout(self.body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(self._top_bar())
        self.headpiece = SeasonHeadpiece(self.palette_)
        layout.addWidget(self.headpiece)
        self.sheet_layout = QVBoxLayout()
        layout.addLayout(self.sheet_layout, 1)
        self.setCentralWidget(self.body)
        self.grips = Grips(self)
        self._bind_keys()

        self._apply_theme()
        self.redraw()

    def _top_bar(self) -> QHBoxLayout:
        """The window's title bar: the trail on the left, the app's name in
        the middle (drag it to move the window), and Help, the settings gear
        and the window's own buttons on the right."""
        self.crumbs = QHBoxLayout()
        self.crumbs.setSpacing(XS)
        bar = QHBoxLayout()
        bar.setContentsMargins(M, XS, S, 0)
        bar.addLayout(self.crumbs)
        self.drag = DragStrip(self, self.palette_, APP_NAME)
        bar.addWidget(self.drag, 1)
        self.help = HelpOver(self)
        bar.addWidget(self.help.button)
        bar.addWidget(self.help.rule)
        self.settings = settings_window.settings_button(self.open_settings)
        bar.addWidget(self.settings)
        bar.addSpacing(10)
        self.controls = WindowButtons(self, self.palette_)
        bar.addWidget(self.controls, 0, Qt.AlignmentFlag.AlignTop)
        return bar

    # Keys

    def _bind_keys(self) -> None:
        QShortcut(QKeySequence("Esc"), self).activated.connect(self.back)
        QShortcut(QKeySequence("q"), self).activated.connect(self._quit_key)

    def _quit_key(self) -> None:
        """Quit, unless q was meant for a field or a step is open."""
        if not widgets.typing_in_a_field() and not self.steps.open():
            self.close()

    def back(self) -> None:
        """Esc: cancel the step on top, else close Help, else go up a page."""
        if steps := self.steps.open():
            steps[-1].reject()
        elif not self.help.close() and len(self._trail) > 1:
            self._up_to(len(self._trail) - 2)

    def flush_page(self) -> bool:
        """Commit any open in-place edit on the page on show; False if refused."""
        if isinstance(self._page, WorksheetPage):
            return self._page.flush_edit()
        return True

    def hold_worksheet_ability(
        self, character_id: str, stage_id: str, picked: Picked
    ) -> None:
        """Hold a newly added 0-xp Ability on the open Worksheet step and redraw."""
        if (
            isinstance(self._page, WorksheetPage)
            and self._page.sheet.id == character_id
            and self._page.hold_added(stage_id, picked)
        ):
            self.redraw_in_place()

    def _up_to(self, level: int) -> None:
        """Show the page `level` crumbs along the trail: the Saga list is 0,
        which closes the saga, the saga's own page 1, and a character's sheet
        2, under their Worksheet. The last is the page Help is over."""
        if level == len(self._trail) - 1 and self.help.close():
            return
        self.flush_page()
        self._remember_chapter()
        self._slot, self._making = None, False
        if level < 2:
            self._character = None
        if level == 0:
            self._close_saga()
            self.in_joined = False
        self.redraw_in_place(keep_place=False)

    def open_character(self, character_id: str) -> None:
        """Show the sheet of the open saga's character with that id."""
        self.flush_page()
        self._remember_chapter()
        self._character, self._slot, self._making = character_id, None, False
        self.redraw_in_place(keep_place=False)

    def open_worksheet(self, character_id: str) -> None:
        """Show the Creation Worksheet of the open saga's character with that
        id; their sheet if they have none."""
        self.flush_page()
        self._remember_chapter()
        self._character, self._slot, self._making = character_id, None, True
        self.redraw_in_place(keep_place=False)

    def open_page(self, key: str) -> None:
        """Show, over the open saga, `SAGA_CONTENT` or the page a feature added
        to `SHELL_PAGES` under `key`; the saga's own page if there is none."""
        self.flush_page()
        self._remember_chapter()
        self._character, self._slot, self._making = None, key, False
        self.redraw_in_place(keep_place=False)

    def focusNextPrevChild(self, next: bool) -> bool:
        """Tab and Shift+Tab go through the page before the window's own
        buttons: rail, chapter and Inspector first (tab_order.py)."""
        page = self.page()
        codex = widgets.codex_of(page)
        parts = codex.tab_parts() if codex is not None else []
        return tab_order.move(self, next, [*parts, page], [self.controls])

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        compact = self.height() < widgets.COMPACT_BELOW
        if compact != self.compact:
            self.compact = compact
            widgets.set_page_compact(self.page(), compact)

    # The window's frame

    def showEvent(self, event: QShowEvent) -> None:
        snapping.make_snappable(self)
        super().showEvent(event)

    def nativeEvent(
        self, eventType: QByteArray | bytes | bytearray | memoryview, message: int
    ) -> tuple[bool, int]:
        """Windows Snap for the drawn title bar (snapping.py)."""
        result = native_frame_event(self, eventType, message)
        if result is not None:
            return True, result
        return super().nativeEvent(eventType, message)  # pyright: ignore[reportReturnType]

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.WindowStateChange:
            window_state_changed(self, self.controls)
        super().changeEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        self.flush_page()
        self.steps.cancel()
        self._close_saga()
        joined.close_session(self)
        super().closeEvent(event)

    # The saga

    def open_saga(self, path: Path) -> None:
        """Open the saga at `path` and show its page; if it can't be opened
        or its page can't be read, say why over the Saga list."""
        self.flush_page()
        self._close_saga()
        self.in_joined = False
        try:
            self.saga = OpenSaga(path, self, catalog=self.catalog)
            self.saga.changed.connect(self._saga_changed)
            self.redraw()
        except (StoreError, OSError) as error:
            self._give_up(error, path)

    def _give_up(self, error: Exception, path: Path) -> None:
        """Close the saga at `path`, and any step open over it, and say why
        over the Saga list. The saga goes first: a step may do anything as
        it is cancelled, and mustn't read it again."""
        self._close_saga()
        self.steps.cancel()
        self.redraw()
        self.tell("This Saga Can't Be Opened", reason(error, path))

    def choose_file(self) -> None:
        """Open a saga saved outside the save folder."""
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "Open a Saga File",
            str(paths.sagas_dir()),
            f"Armarius sagas (*{SAGA_SUFFIX})",
        )
        if chosen:
            self.open_saga(Path(chosen))

    def _saga_changed(self) -> None:
        """Draw the page again. A step open over it is a window of its own,
        so it keeps what is typed in it."""
        self.redraw_in_place()

    def redraw_in_place(self, *, keep_place: bool = True) -> None:
        """Draw the page on show again, as far down as it was with
        `keep_place`; a saga that can no longer be read is closed."""
        self.reading(lambda: self.redraw(keep_place=keep_place))

    def reading[T](self, read: Callable[[], T]) -> T | None:
        """What `read` gives from the open saga. One that can no longer be
        read is closed, and gives None."""
        try:
            return read()
        except StoreError as error:
            if self.saga is None:
                raise
            self._give_up(error, self.saga.reader.path)
            return None

    def _close_saga(self) -> None:
        self._character, self._slot, self._making = None, None, False
        self._chapters.clear()
        self.changes.let_go()
        if self.saga is not None:
            self.saga.close()
            self.saga.deleteLater()
            self.saga = None

    def tell(self, title: str, words: str) -> None:
        """Show a notice and wait for its OK."""
        self.ask(Notice(title, words, self.palette_, self))

    # Drawing

    def page(self) -> QWidget:
        """The page on show: Help, while it is open over another."""
        return self.help.page or self._page

    def _remember_chapter(self) -> None:
        if chapter := widgets.chapter_of(self._page):
            self._chapters[self._shown()] = chapter

    def redraw(self, *, keep_place: bool = False) -> None:
        """Draw the trail and the page on show, from the saga as it is now:
        at the top, or, once Help closes, at the same place with `keep_place`."""
        if keep_place and self.help.redraw():
            return
        self.help.drop()
        chapter = widgets.chapter_of(self._page) if keep_place else None
        scrolled = widgets.scrolled(self._page) if keep_place else 0
        shown = self._shown()
        built = self._build(self._page if keep_place else None)
        wanted = (
            chapter
            if keep_place and self._shown() == shown
            else self._chapters.get(self._shown())
        )
        widgets.prepare_codex(built, wanted, compact=self.compact)
        self._show(built, turned=not keep_place)
        if (shown, chapter) == (self._shown(), widgets.chapter_of(self._page)):
            widgets.scroll_to(self._page, scrolled)
        self.draw_trail()
        self.headpiece.update()

    def _shown(self) -> tuple[str | None, str | None, bool]:
        """Which page is on show."""
        return self._character, self._slot, self._making

    def _build(self, before: QWidget | None) -> QWidget:
        """The page to show, drawn from what is saved now; `before` is the one it
        is drawn again in place of."""
        if self.in_joined and self.joined is not None:
            self._draft(False)
            name, page = joined.build_page(self)
            self._trail = ["Sagas", name]
            return page
        if self.saga is not None:
            reader = self.saga.reader
            with reader.snapshot():
                made = self._worksheet()
                sheet = self._sheet() if made is None else None
                mode = sheet.play_state if sheet else None
                self._draft(made is not None or mode == "In Creation")
                added = None if self._slot is None else SHELL_PAGES.get(self._slot)
                if added is not None:
                    view, page = added.build(self.saga, DESKTOP, self.palette_)
                    self._head(view, added.title)
                    return page
                p, changes, catalog = self.palette_, self.changes, self.loaded_catalog()
                portrait = self.saga.portrait
                if self._slot == SAGA_CONTENT:
                    content = saga_content_view(reader, DESKTOP, catalog)
                    self._head(content, "Saga Content")
                    acts = changes.ask_act, changes.bring_in
                    return SagaContentPage(content, p, *acts, before)
                self._slot = None
                if made is None and sheet is None:
                    front = saga_view(reader, DESKTOP, catalog)
                    self._head(front)
                    acts = self.open_character, changes.ask_new, portrait
                    to_content = partial(self.open_page, SAGA_CONTENT)
                    return SagaPage(front, p, *acts, to_content)
                transient = (
                    before.transient_state()
                    if made is not None
                    and isinstance(before, WorksheetPage)
                    and before.sheet.id == made.id
                    else {}
                )
                tables = (
                    changes.evaluate_tables(made, reader, catalog, transient)
                    if made
                    else {}
                )
            if made is not None:
                self._head(made, made.name, "Creation Worksheet")
                ask = partial(changes.ask_making, made)
                actions = changes.table_actions(made.id, tables)
                return WorksheetPage(made, p, ask, actions, before)
            assert sheet is not None
            self._head(sheet, sheet.name)
            asks = changes.switch_mode, changes.ask_act, changes.change_portrait
            writes = exports(self)
            return CharacterSheet(
                sheet, p, *asks, self.open_worksheet, portrait, writes, before
            )
        self._draft(False)
        self._trail = ["Sagas"]
        self.headpiece.date = None
        return joined.shelf_page(self, paths.sagas_dir())

    def _head(self, view: PageView, *under: str) -> None:
        """Put the season `view` was read in at the head of the window, and its
        saga on the trail, with the pages `under` it."""
        self._trail = ["Sagas", view.saga_name, *under]
        self.headpiece.date = view.season, view.year

    def _worksheet(self) -> WorksheetView | None:
        """The Worksheet on show as the host may have it now. None on any other
        page, and once its character is made, which shows their sheet."""
        if self.saga is None or self._character is None or not self._making:
            return None
        made = character_worksheet(
            self.saga.reader, DESKTOP, self._character, self.loaded_catalog()
        )
        self._making = made is not None
        return made

    def _sheet(self) -> SheetView | None:
        """The sheet on show as the host may have it now. None on any other
        page, and once its character is gone or hidden, which shows the
        saga's page again."""
        if self.saga is None or self._character is None:
            return None
        sheet = character_sheet(
            self.saga.reader, DESKTOP, self._character, self.loaded_catalog()
        )
        if sheet is None:
            self._character = None
        return sheet

    def loaded_catalog(self) -> Catalog:
        """The entries the open saga is played by, as its reader reads it."""
        assert self.saga is not None
        return self.saga.writer.catalog_for(self.saga.reader)

    def _show(self, page: QWidget, *, turned: bool = False) -> None:
        """Put `page` in place of the one on show. The keyboard stays on what it
        was on, unless the page is `turned`, or no longer has it."""
        lost = widgets.has_focus(self._page)
        place = widgets.Place() if turned else widgets.focused(self._page)
        if isinstance(self._page, WorksheetPage):
            self._page.detach()
        widgets.clear_layout(self.sheet_layout)
        self._page = page
        self.sheet_layout.addWidget(page)
        if (turned or lost) and not widgets.refocus(page, place):
            widgets.focus_rail(page)

    def crumb_names(self) -> list[str]:
        """The trail's pages, the one on show last."""
        return [*self._trail, "Help"] if self.help.page else self._trail

    def draw_trail(self) -> None:
        draw_trail(self.crumbs, self.crumb_names(), self.palette_, self._up_to)

    # The theme

    @property
    def palette_(self) -> Palette:
        return self.theme.palette_for(self.dark, self._drafting)

    def choose_theme(self, name: str, dark: bool) -> None:
        """Draw the desktop in the theme called `name`, light or `dark`, and
        remember both; a name no theme has changes nothing, nor do the ones
        in use, unless they are yet to be saved."""
        theme = liveries.named(name)
        if theme is None or (theme, dark) == (self.theme, self.dark) == saved_choice():
            return
        self.theme, self.dark = theme, dark
        self._apply_theme()
        self.redraw_in_place()
        # Last, so a theme that can't be saved is still drawn.
        try:
            remember_theme(theme, dark)
        except OSError as error:
            self.tell("This Theme Wasn't Saved", reason(error, paths.settings_file()))

    def _draft(self, drafting: bool) -> None:
        """Put the window on drafting vellum, or take it off."""
        if drafting != self._drafting:
            self._drafting = drafting
            self._apply_theme()

    def _apply_theme(self) -> None:
        p = self.palette_
        self.body.p = self.headpiece.p = p
        self.body.update()
        self.headpiece.update()
        self.drag.set_palette(p)
        self.controls.set_palette(p)
        self.help.set_palette(p)
        self.settings.setIcon(pictures.gear_icon(p["label"]))
        app = QApplication.instance()
        if isinstance(app, QApplication):
            dress_application(app, p)
        args = (self.palette_, self.theme, self.dark, self.choose_theme, self)
        self._settings = settings_window.redraw_settings_window(self._settings, *args)

    def open_settings(self) -> None:
        """Open the Settings window beside the page (or bring it forward)."""
        args = (self.palette_, self.theme, self.dark, self.choose_theme, self)
        self._settings = settings_window.open_settings_window(self._settings, *args)
