"""The desktop main window: one page at a time, with a trail across the top
back to the pages above it and a printer's headpiece over every page.

This is the shell the ported pages go into. It opens on the Saga list; a
saga's page is under that, and a character's sheet or a feature's page
(slots.py) under the saga's.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import shiboken6
from PySide6.QtCore import QByteArray, QEvent, Qt
from PySide6.QtGui import QCloseEvent, QKeySequence, QShortcut, QShowEvent
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .. import paths
from ..catalog import Catalog, load_definitive_edition
from ..paths import APP_NAME
from ..port import FormRequest, SheetView, character_sheet
from ..records import Character, Covenant
from ..saga_list import SAGA_SUFFIX, listed_sagas
from ..seats import DESKTOP, readable
from ..store import StoreError
from . import choices, pictures
from .creation_forms import creation_forms
from .form_window import FormWindow
from .icon import app_icon
from .medallions import SeasonHeadpiece
from .notice import Notice
from .open_saga import OpenSaga
from .saga_pages import saga_list_page, saga_page
from .settings_window import SettingsWindow
from .sheet_page import sheet_page
from .slots import SHELL_PAGES
from .style import focus_ring, gilding, snapping, tab_order
from .style.frame import MAXIMISE, DragStrip, Grips, WindowButtons, native_frame_event
from .style.paper import Paper
from .style.pieces import data_font, own_sheet
from .style.tokens import DATA, XS, M, S
from .themes import Palette, liveries, remember_theme, saved_choice, style_sheet


def dress_application(app: QApplication, p: Palette) -> None:
    """Give the whole app the theme `p`: its font, style sheet, gilding,
    choice marks and focus ring (the window does it on every theme change;
    a probe that draws a window does it too, so its pictures match the
    app)."""
    app.setFont(data_font(DATA))
    app.setStyleSheet(style_sheet(p, pictures.SERIF))
    gilding.gild_application(app, p)
    choices.ink_choices(app, p)
    focus_ring.ring_application(app, p)


def reason(error: Exception, path: Path) -> str:
    """Why `error` happened to the file at `path`, in words for a notice: the
    system's own words and that file, as the error may name a temporary one."""
    if isinstance(error, OSError) and error.strerror:
        return f"{error.strerror}: {path}"
    return str(error)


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
        #: The character whose sheet is on show, by id; None on any other page.
        self._character: str | None = None
        #: The feature's page on show, by its `SHELL_PAGES` key; None on any
        #: other page.
        self._slot: str | None = None
        #: The rules' entries a sheet is read against: the Definitive
        #: Edition's, as the saga's writer has, once a sheet first needs them.
        self.catalog: Catalog | None = None
        #: The Settings window, once opened.
        self._settings: SettingsWindow | None = None
        #: Shows a step as a window and waits for it (a test answers it).
        self.ask: Callable[[QDialog], int] = self._present
        #: The steps open now, each over the one before.
        self._steps: list[QDialog] = []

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
        the middle (drag it to move the window), and the settings gear and
        the window's own buttons on the right."""
        self.crumbs = QHBoxLayout()
        self.crumbs.setSpacing(XS)
        bar = QHBoxLayout()
        bar.setContentsMargins(M, XS, S, 0)
        bar.addLayout(self.crumbs)
        self.drag = DragStrip(self, self.palette_, APP_NAME)
        bar.addWidget(self.drag, 1)
        self.settings = QPushButton()
        self.settings.setFlat(True)
        self.settings.setToolTip("Settings")
        self.settings.setAccessibleName("Settings")
        self.settings.clicked.connect(self.open_settings)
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
        if not self._typing() and not self._steps_open():
            self.close()

    def _typing(self) -> bool:
        """Whether the focus is in a field that takes typing."""
        focus = QApplication.focusWidget()
        if isinstance(focus, QComboBox):
            return focus.isEditable()
        return (
            isinstance(focus, QLineEdit | QTextEdit | QPlainTextEdit | QAbstractSpinBox)
            and not focus.isReadOnly()
        )

    def _steps_open(self) -> list[QDialog]:
        return [step for step in self._steps if shiboken6.isValid(step)]

    def back(self) -> None:
        """Esc: cancel the step on top, else go up to the page above."""
        if steps := self._steps_open():
            steps[-1].reject()
        elif len(self._trail) > 1:
            self._up_to(len(self._trail) - 2)

    def _up_to(self, level: int) -> None:
        """Show the page `level` crumbs along the trail: the Saga list is 0,
        which closes the saga, and the saga's own page 1."""
        self._character = self._slot = None
        if level == 0:
            self._close_saga()
        self._redraw_in_place(keep_place=False)

    def open_character(self, character_id: str) -> None:
        """Show the sheet of the open saga's character with that id."""
        self._character, self._slot = character_id, None
        self._redraw_in_place(keep_place=False)

    def open_page(self, key: str) -> None:
        """Show the page a feature added to `SHELL_PAGES` under `key`, over
        the open saga; the saga's own page if there is none."""
        self._character, self._slot = None, key
        self._redraw_in_place(keep_place=False)

    def focusNextPrevChild(self, next: bool) -> bool:
        """Tab and Shift+Tab go through the page before the window's own
        buttons, though the bar was built first (tab_order.py)."""
        return tab_order.move(self, next, [self.page()], [self.controls])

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
        """Maximise turns to restore (and back) as the window does."""
        if event.type() == QEvent.Type.WindowStateChange:
            snapping.make_snappable(self)
            self.controls.update()
            self.controls.buttons[MAXIMISE].update()
            self.controls.buttons[MAXIMISE].setToolTip(
                "Restore" if self.isMaximized() else "Maximise"
            )
        super().changeEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._cancel_steps()
        self._close_saga()
        super().closeEvent(event)

    # The saga

    def open_saga(self, path: Path) -> None:
        """Open the saga at `path` and show its page; if it can't be opened
        or its page can't be read, say why over the Saga list."""
        self._close_saga()
        try:
            self.saga = OpenSaga(path, self)
            self.saga.changed.connect(self._saga_changed)
            self.redraw()
        except (StoreError, OSError) as error:
            self._give_up(error, path)

    def _give_up(self, error: Exception, path: Path) -> None:
        """Close the saga at `path`, and any step open over it, and say why
        over the Saga list. The saga goes first: a step may do anything as
        it is cancelled, and mustn't read it again."""
        self._close_saga()
        self._cancel_steps()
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
        self._redraw_in_place()

    def _redraw_in_place(self, *, keep_place: bool = True) -> None:
        """Draw the page on show again, as far down as it was with
        `keep_place`; a saga that can no longer be read is closed."""
        try:
            self.redraw(keep_place=keep_place)
        except StoreError as error:
            if self.saga is None:
                raise
            self._give_up(error, self.saga.reader.path)

    def _close_saga(self) -> None:
        self._character = self._slot = None
        if self.saga is not None:
            self.saga.close()
            self.saga.deleteLater()
            self.saga = None

    # Steps

    def _present(self, dialog: QDialog) -> int:
        """Show a step as a window over the page and wait for it. A change
        draws the page again and deletes what it held, so a step opened from
        a widget on it belongs to the window instead."""
        parent = dialog.parentWidget()
        if parent is not self and (parent is None or parent.window() is self):
            dialog.setParent(self, dialog.windowFlags())
        self._steps.append(dialog)
        try:
            return dialog.exec()
        finally:
            if dialog in self._steps:
                self._steps.remove(dialog)

    def _cancel_steps(self) -> None:
        """Cancel every open step, the top one first. Each is forgotten at
        once, as its `exec` may not return until a later notice closes."""
        steps, self._steps = self._steps_open(), []
        for step in reversed(steps):
            step.reject()

    def ask_form(self, make: Callable[[], FormRequest | None]) -> None:
        """Show the pop-up box for a change to the open saga. `make` asks the
        form from the saga as it is, and None shows nothing."""
        if self.saga is None or (request := make()) is None:
            return
        writer = self.saga.writer
        self.ask(
            FormWindow(
                request,
                make,
                lambda command: writer.submit(command).result(),
                self.palette_,
                self,
            )
        )

    def tell(self, title: str, words: str) -> None:
        """Show a notice and wait for its OK."""
        self.ask(Notice(title, words, self.palette_, self))

    # Drawing

    def page(self) -> QScrollArea:
        """The page on show."""
        return self._page

    def redraw(self, *, keep_place: bool = False) -> None:
        """Draw the trail and the page on show, from the saga as it is now:
        at the top, or as far down as it was with `keep_place`."""
        scrolled = self._page.verticalScrollBar().value() if keep_place else 0
        shown = self._character, self._slot
        self._show(self._build())
        if scrolled and (self._character, self._slot) == shown:  # still the same page
            # Its scroll bar has no reach until the page is laid out.
            QApplication.sendPostedEvents(self._page, QEvent.Type.LayoutRequest)
            self._page.verticalScrollBar().setValue(scrolled)
        self._draw_trail()
        self.headpiece.update()

    def _build(self) -> QScrollArea:
        if self.saga is not None:
            reader = self.saga.reader
            with reader.snapshot():
                info = reader.info()
                added = None if self._slot is None else SHELL_PAGES.get(self._slot)
                if added is not None:
                    self._trail = ["Sagas", info.name, added.title]
                    self.headpiece.saga = info
                    return added.build(self.saga, DESKTOP, self.palette_)
                self._slot = None
                sheet = self._sheet()
                covenants = readable(reader, Covenant, DESKTOP) if not sheet else []
                characters = readable(reader, Character, DESKTOP) if not sheet else []
            self._trail = ["Sagas", info.name]
            self.headpiece.saga = info
            if sheet is not None:
                self._trail.append(sheet.name)
                acts = creation_forms(reader, self.catalog, sheet, self.ask_form)
                return sheet_page(sheet, self.palette_, "character", *acts)
            return saga_page(
                info, covenants, characters, self.palette_, self.open_character
            )
        self._trail = ["Sagas"]
        self.headpiece.saga = None
        folder = paths.sagas_dir()
        return saga_list_page(
            listed_sagas(folder),
            folder,
            self.palette_,
            self.open_saga,
            self.choose_file,
        )

    def _sheet(self) -> SheetView | None:
        """The sheet on show as the host may have it now. None on any other
        page, and once its character is gone or hidden, which shows the
        saga's page again."""
        if self.saga is None or self._character is None:
            return None
        if self.catalog is None:
            self.catalog = load_definitive_edition()
        sheet = character_sheet(
            self.saga.reader, DESKTOP, self._character, self.catalog
        )
        if sheet is None:
            self._character = None
        return sheet

    def _show(self, page: QScrollArea) -> None:
        self._clear(self.sheet_layout)
        self._page = page
        self.sheet_layout.addWidget(page)

    @staticmethod
    def _clear(layout: QHBoxLayout | QVBoxLayout) -> None:
        while (item := layout.takeAt(0)) is not None:
            if (old := item.widget()) is not None:
                old.hide()
                old.deleteLater()

    def crumb_names(self) -> list[str]:
        """The trail's pages, the one on show last."""
        return self._trail

    def _draw_trail(self) -> None:
        self._clear(self.crumbs)
        names = self.crumb_names()
        for at, name in enumerate(names):
            if at:
                arrow = QLabel("›")
                arrow.setStyleSheet(
                    own_sheet(f"color:{self.palette_['label']}; background:transparent")
                )
                self.crumbs.addWidget(arrow)
            crumb = QPushButton(name)
            crumb.setObjectName("crumb")
            crumb.setFlat(True)
            crumb.setEnabled(at < len(names) - 1)
            crumb.clicked.connect(lambda _checked=False, at=at: self._up_to(at))
            self.crumbs.addWidget(crumb)

    # The theme

    @property
    def palette_(self) -> Palette:
        return self.theme.palette_for(self.dark)

    def choose_theme(self, name: str, dark: bool) -> None:
        """Draw the desktop in the theme called `name`, light or `dark`, and
        remember both; a name no theme has changes nothing, nor do the ones
        in use, unless they are yet to be saved."""
        theme = liveries.named(name)
        if theme is None or (theme, dark) == (self.theme, self.dark) == saved_choice():
            return
        self.theme, self.dark = theme, dark
        self._apply_theme()
        self._redraw_in_place()
        # Last, so a theme that can't be saved is still drawn.
        try:
            remember_theme(theme, dark)
        except OSError as error:
            self.tell("This Theme Wasn't Saved", reason(error, paths.settings_file()))

    def _apply_theme(self) -> None:
        p = self.palette_
        self.body.p = p
        self.body.update()
        self.headpiece.p = p
        self.headpiece.update()
        self.drag.set_palette(p)
        self.controls.set_palette(p)
        self.settings.setIcon(pictures.gear_icon(p["label"]))
        app = QApplication.instance()
        if isinstance(app, QApplication):
            dress_application(app, p)
        self._redraw_settings()

    def open_settings(self) -> None:
        """Open the Settings window beside the page (or bring it forward):
        it stays open while the app is used."""
        old = self._settings
        if old is not None and shiboken6.isValid(old) and old.isVisible():
            old.raise_()
            old.activateWindow()
            return
        self._show_settings(None)

    def _show_settings(self, where: QWidget | None) -> None:
        """The Settings window, drawn in the theme on show, where `where`
        was (a window it replaces) or beside the page."""
        shown = self._settings = SettingsWindow(
            self.palette_, self.theme, self.choose_theme, self, dark=self.dark
        )
        if where is not None:
            shown.setGeometry(where.geometry())
        shown.show()
        shown.raise_()
        shown.activateWindow()

    def _redraw_settings(self) -> None:
        """An open Settings window drawn again where it was, in the theme
        and brightness now chosen, and after a flip the keyboard still on
        the switch."""
        shown = self._settings
        if shown is None or not shiboken6.isValid(shown) or not shown.isVisible():
            return
        flipped = shown.dark != self.dark
        shown.close()
        self._show_settings(shown)
        if flipped and self._settings is not None:
            self._settings.brightness.focus_chosen()
