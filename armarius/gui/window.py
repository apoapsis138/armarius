"""The desktop main window: one page at a time, with a trail across the top
back to the pages above it and a printer's headpiece over every page.

This is the shell the ported pages go into. It opens on the Saga list; a
saga's page is under that, and a character's sheet or a feature's page
(slots.py) under the saga's. Heavy page, dialog and controller modules load
lazily on first use so opening the Saga shelf stays fast.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

import shiboken6
from PySide6.QtCore import QByteArray, QEvent, Qt
from PySide6.QtGui import QCloseEvent, QKeySequence, QResizeEvent, QShortcut, QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QMainWindow,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import paths
from ..catalog import Catalog
from ..paths import APP_NAME
from ..records import Season
from ..saga_list import SAGA_SUFFIX
from ..seats import DESKTOP, Viewer
from ..store import StoreError
from . import joined, widgets
from .dress import dress_application
from .icon import app_icon
from .style.frame import Grips, framed_event, window_state_changed
from .style.ornaments import SeasonHeadpiece
from .style.paper import Paper
from .themes import Palette, liveries, remember_theme, saved_choice
from .trail import build_top_bar, draw_trail

if TYPE_CHECKING:
    from .changes import Changes
    from .help_over import HelpOver
    from .joined_session import JoinedSession
    from .open_saga import OpenSaga
    from .settings_window import SettingsWindow
    from .steps import Steps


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
        #: Who the saga's pages are read for; open saga is None on the Saga list.
        self.viewer: Viewer = DESKTOP
        self.saga: OpenSaga | None = None
        #: The active joined Remote-seat session and whether it is on show.
        self.joined: JoinedSession | None = None
        self.in_joined = False
        self.remote = joined.RemoteHooks()
        #: The character whose sheet is on show, by id; None on any other page.
        self.character_id: str | None = None
        #: Their Creation Worksheet is on show in place of the sheet.
        self.making = False
        #: The page on show is a record In Creation, or its Worksheet.
        self._drafting = False
        #: The page on show by its key (`open_page`); None on any other.
        self.slot: str | None = None
        #: The books' entries each saga is opened with; None for the Definitive
        #: Edition's. A saga's own sources are added by its writer.
        self.catalog: Catalog | None = None
        #: The Settings window, once opened.
        self._settings: SettingsWindow | None = None
        self._steps: Steps | None = None
        #: Shows a step as a window and waits for it (a test answers it).
        self.ask: Callable[[QDialog], int] = lambda step: self.steps.present(step)
        #: Help overlay, loaded on first Help open or access.
        self._help: HelpOver | None = None
        #: The chapter each page was last left on in this sitting, by `_shown`;
        #: the saga's own page is on show with nothing else named.
        self._chapters: dict[tuple[str | None, str | None, bool], str] = {}
        #: Asks for each change to the open saga, and has it made.
        self._changes: Changes | None = None
        #: The window is short (under COMPACT_BELOW): the rail draws short rows.
        self.compact = False
        self._page: QWidget = QScrollArea()

        self.body = Paper(self.palette_)
        layout = QVBoxLayout(self.body)
        layout.setContentsMargins(0, 0, 0, 0)
        top = self._top = build_top_bar(
            self,
            self.palette_,
            lambda: self.help.open(),
            self.open_settings,
            lambda: self.changes.switch_view(),
        )
        self.crumbs, self.drag = top.crumbs, top.drag
        self.settings, self.controls = top.settings, top.controls
        layout.addLayout(top.layout)
        self.headpiece = SeasonHeadpiece(self.palette_)
        layout.addWidget(self.headpiece)
        self.sheet_layout = QVBoxLayout()
        layout.addLayout(self.sheet_layout, 1)
        self.setCentralWidget(self.body)
        self.grips = Grips(self)
        self._bind_keys()

        self._apply_theme()
        self.redraw()

    @property
    def changes(self) -> Changes:
        if self._changes is None:
            # start-up: load Changes only when a saga is used.
            from .changes import Changes

            self._changes = Changes(self)
        return self._changes

    def flush_current_page(self) -> bool:
        return self._changes.flush_page() if self._changes is not None else True

    @property
    def steps(self) -> Steps:
        if self._steps is None:
            # start-up: load Steps only when a dialog opens.
            from .steps import Steps

            self._steps = Steps(self)
        return self._steps

    @property
    def help(self) -> HelpOver:
        if self._help is None:
            # start-up: load HelpOver only when Help is opened or inspected.
            from .help_over import HelpOver

            self._help = HelpOver(
                self, button=self._top.help_button, rule=self._top.help_rule
            )
        return self._help

    # Keys

    def _bind_keys(self) -> None:
        QShortcut(QKeySequence("Esc"), self).activated.connect(self.back)
        QShortcut(QKeySequence("q"), self).activated.connect(self._quit_key)

    def _quit_key(self) -> None:
        """Quit, unless q was meant for a field or a step is open."""
        asking = self._steps is not None and self._steps.open()
        if not asking and not widgets.typing_in_a_field():
            self.close()

    def back(self) -> None:
        """Esc: cancel the step on top, else close Help, else go up a page."""
        if self._steps is not None and (steps := self._steps.open()):
            steps[-1].reject()
        elif (
            not (self._help is not None and self._help.close()) and len(self._trail) > 1
        ):
            self._up_to(len(self._trail) - 2)

    def current_page(self) -> QWidget:
        """The underlying page behind Help, if Help is open."""
        return self._page

    def _go(
        self, character: str | None, slot: str | None, making: bool = False
    ) -> None:
        self.flush_current_page()
        self._remember_chapter()
        self.character_id, self.slot, self.making = character, slot, making
        self.redraw_in_place(keep_place=False)

    def _up_to(self, level: int) -> None:
        if level == len(self._trail) - 1 and self._help and self._help.close():
            return
        if level == 0:
            if not self._may_close("the saga"):
                return
            self.flush_current_page()
            self.close_saga()
            self.in_joined = False
        self._go(self.character_id if level >= 2 else None, None)

    def open_character(self, character_id: str) -> None:
        self._go(character_id, None)

    def open_worksheet(self, character_id: str) -> None:
        self._go(character_id, None, making=True)

    def open_page(self, key: str) -> None:
        self._go(None, key)

    def focusNextPrevChild(self, next: bool) -> bool:
        """Tab and Shift+Tab go through the page before the window's own
        buttons: rail, chapter and Inspector first (tab_order.py)."""
        # start-up: load tab-order traversal only when Tab is pressed.
        from .style import tab_order

        page = self.page()
        codex = widgets.codex_of(page)
        parts = codex.tab_parts() if codex is not None else []
        return tab_order.move(self, next, [*parts, page], [self.controls])

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if (compact := self.height() < widgets.COMPACT_BELOW) != self.compact:
            self.compact = compact
            widgets.set_page_compact(self.page(), compact)

    # The window's frame

    def showEvent(self, event: QShowEvent) -> None:
        # start-up: load Windows snap helper only when the window shows.
        from .style import snapping

        snapping.make_snappable(self)
        super().showEvent(event)

    def nativeEvent(
        self, eventType: QByteArray | bytes | bytearray | memoryview, message: int
    ) -> tuple[bool, int]:
        """Windows Snap for the drawn title bar (snapping.py)."""
        return framed_event(self, eventType, message, super().nativeEvent)

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.WindowStateChange:
            window_state_changed(self, self.controls)
        super().changeEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self._may_close("the app"):
            event.ignore()
            return
        self.flush_current_page()
        if self._steps is not None:
            self._steps.cancel()
        self.close_saga()
        joined.close_session(self)
        super().closeEvent(event)

    # The saga

    def open_saga(self, path: Path) -> None:
        """Open the saga at `path` and show its page; if it can't be opened
        or its page can't be read, say why over the Saga list."""
        # start-up: load OpenSaga only when opening a saga file.
        from .open_saga import OpenSaga

        if not self._may_close("the saga"):
            return
        self.flush_current_page()
        self.close_saga()
        self.in_joined = False
        try:
            self.saga = OpenSaga(path, self, catalog=self.catalog)
            self.saga.changed.connect(self.changes.on_saga_changed)
            self.redraw()
        except (StoreError, OSError) as error:
            self._give_up(error, path)
        except BaseException:
            self.close_saga()
            raise

    def _give_up(self, error: Exception, path: Path) -> None:
        """Close the saga at `path`, and any step open over it, and say why
        over the Saga list. The saga goes first: a step may do anything as
        it is cancelled, and mustn't read it again."""
        # start-up: load Notice wording only when an error notice is shown.
        from .notice import reason

        self.close_saga()
        if self._steps is not None:
            self._steps.cancel()
        self.redraw()
        self.tell("This Saga Can't Be Opened", reason(error, path))

    def new_saga(self) -> None:
        """Start a new saga from the Saga shelf."""
        # start-up: load New Saga dialog only when the user clicks New Saga.
        from .new_saga import start_saga

        start_saga(self)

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

    def _may_close(self, what: str) -> bool:
        """Whether the open saga may close, asked first if it is hosted."""
        return not (self.saga and self.saga.hosting) or self.saga.hosting.may_end(what)

    def close_saga(self) -> None:
        """Let go of the saga on show, and close it if it is open here."""
        self.character_id, self.slot, self.making = None, None, False
        self.viewer = DESKTOP
        self._chapters.clear()
        if self._changes is not None:
            self._changes.let_go()
        if self.saga is not None:
            self.saga.close()
            self.saga.deleteLater()
            self.saga = None

    def tell(self, title: str, words: str) -> None:
        """Show a notice and wait for its OK."""
        # start-up: load Notice dialog only when showing a notice.
        from .notice import Notice

        self.ask(Notice(title, words, self.palette_, self))

    # Drawing

    def page(self) -> QWidget:
        """The page on show: Help, while it is open over another."""
        return (self._help.page if self._help is not None else None) or self._page

    def _remember_chapter(self) -> None:
        if chapter := widgets.chapter_of(self._page):
            self._chapters[self._shown()] = chapter

    def redraw(self, *, keep_place: bool = False) -> None:
        """Draw the trail and the page on show, from the saga as it is now:
        at the top, or, once Help closes, at the same place with `keep_place`."""
        if keep_place and self._help is not None and self._help.redraw():
            return
        if self._help is not None:
            self._help.drop()
        chapter = widgets.chapter_of(self._page) if keep_place else None
        scrolled = widgets.scrolled(self._page) if keep_place else 0
        shown = self._shown()
        built = self._build(self._page if keep_place else None)
        same = keep_place and self._shown() == shown
        wanted = chapter if same else self._chapters.get(self._shown())
        widgets.prepare_codex(built, wanted, compact=self.compact)
        self._show(built, turned=not keep_place)
        if (shown, chapter) == (self._shown(), widgets.chapter_of(self._page)):
            widgets.scroll_to(self._page, scrolled)
        self.draw_trail()
        self.headpiece.update()
        if self.joined is not None:
            self.joined.say_lost()

    def _shown(self) -> tuple[str | None, str | None, bool]:
        """Which page is on show."""
        return self.character_id, self.slot, self.making

    def set_head(self, saga_name: str, date: tuple[Season, int], *under: str) -> None:
        """Put `date` at the head of the window and `saga_name` on the trail."""
        self._trail = ["Sagas", saga_name, *under]
        self.headpiece.date = date

    def _build(self, before: QWidget | None) -> QWidget:
        """The page to show, drawn from what is saved now; `before` is the one it
        is drawn again in place of."""
        if self.in_joined or self.saga is not None:
            # start-up: defer saga routing until a saga opens.
            from .open_saga import build_saga_page

            if (page := build_saga_page(self, before)) is not None:
                return page
            if self.joined is not None:
                self.joined.not_drawn()
        self.set_drafting(False)
        self._trail = ["Sagas"]
        self.headpiece.date = None
        return joined.shelf_page(self, paths.sagas_dir())

    def loaded_catalog(self) -> Catalog:
        """The entries the open saga is played by, as its reader reads it."""
        assert self.saga is not None
        return self.saga.writer.catalog_for(self.saga.reader)

    def _show(self, page: QWidget, *, turned: bool = False) -> None:
        self.setUpdatesEnabled(False)
        try:
            lost = widgets.has_focus(self._page)
            place = widgets.Place() if turned else widgets.focused(self._page)
            fallback = (
                None
                if turned or self._changes is None
                else self._changes.fallback_focus(place)
            )
            if self._changes is not None:
                self._changes.detach_page()
            widgets.clear_layout(self.sheet_layout)
            self._page = page
            self.sheet_layout.addWidget(page)
            if turned or lost:
                found = widgets.refocus(page, place) or (
                    fallback is not None and widgets.refocus(page, fallback)
                )
                if not found:
                    widgets.focus_rail(page)
        finally:
            self.setUpdatesEnabled(True)

    def crumb_names(self) -> list[str]:
        """The trail's pages, the one on show last."""
        helping = self._help is not None and self._help.page
        return [*self._trail, "Help"] if helping else self._trail

    def draw_trail(self) -> None:
        self._top.show_eye(shown=self.saga is not None, on=self.viewer != DESKTOP)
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
            # start-up: load Notice wording only on settings write failure.
            from .notice import reason

            self.tell("This Theme Wasn't Saved", reason(error, paths.settings_file()))

    def dress_again(self) -> None:
        """Draw all of the desktop again in the theme in use, once its scale
        (`style.tokens`) is another."""
        self._apply_theme()
        if self._help is not None:
            self._help.redraw(anew=True)
        self.redraw_in_place()

    def set_drafting(self, drafting: bool) -> None:
        """Put the window on drafting vellum, or take it off."""
        if drafting != self._drafting:
            self._drafting = drafting
            self._apply_theme(restyle=False)

    def _apply_theme(self, *, restyle: bool = True) -> None:
        p = self.palette_
        self.setProperty("draft", self._drafting)
        self.body.p = self.headpiece.p = p
        self.body.update()
        self.headpiece.update()
        self._top.set_palette(p, has_help=self._help is not None, restyle=restyle)
        if self._help is not None:
            self._help.set_palette(p)
        if isinstance(app := QApplication.instance(), QApplication):
            base = self.theme.palette_for(self.dark, False)
            dress_application(app, p, restyle=restyle, sheet_palette=base)
        # A new style sheet puts back the fonts it first found.
        self._top.follow_scale()
        if self._settings is not None:
            if shiboken6.isValid(self._settings) and self._settings.isVisible():
                self._settings.set_palette(p, self.theme, self.dark)
            else:
                self._settings = None

    def open_settings(self) -> None:
        """Open the Settings window beside the page (or bring it forward)."""
        # start-up: load SettingsWindow only when Settings is opened.
        from . import settings_window

        args = (self.palette_, self.theme, self.dark, self.choose_theme, self)
        self._settings = settings_window.open_settings_window(self._settings, *args)
