"""The tweaker over one window of the app: its panel, the selection, and what
it asks of the window while it is open.

Pattern: Composite, as a click, "Up a level" and finding a thing again all
walk Qt's one tree of widgets.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import override

import shiboken6
from PySide6.QtCore import QDynamicPropertyChangeEvent, QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QDialog, QWidget

from armarius.gui import joined
from armarius.gui.forms.window import Ask, ConfirmDialog
from armarius.gui.player_view import show_as
from armarius.gui.window import MainWindow
from armarius.seats import DESKTOP, TABLE

from . import address, puts
from .address import words_of
from .alike import STYLES, alike, likeness
from .change_list import (
    Change,
    ChangeList,
    ColourChange,
    GapChange,
    Target,
    TypeChange,
    WordsChange,
    target_of,
)
from .describe import (
    colour_key,
    colour_of,
    describe,
    role_of,
    spacing_of,
    step_of,
    type_words,
)
from .outline import Outline
from .panel import MODES, WIDTH, Held, TweakerPanel, changes_words

#: How often, in ms, the selection is looked for again after a redraw.
_LOOK = 100
_MOUSE = (
    QEvent.Type.MouseButtonPress,
    QEvent.Type.MouseButtonRelease,
    QEvent.Type.MouseButtonDblClick,
    QEvent.Type.ContextMenu,
)
#: Asks the tweaker to put its changes on again.
_REFRESH = QEvent.Type(QEvent.registerEventType())


class Tweaker(QObject):
    """A panel beside `window`, a window of its own."""

    def __init__(self, window: MainWindow) -> None:
        super().__init__()
        self.window = window
        self.selected: QWidget | None = None
        self._where: address.Address | None = None
        self._outline: Outline | None = None
        self._closed = False
        #: Whether it is closing, or asking whether to, and whether the app's
        #: window is being closed as part of it.
        self._leaving = False
        self._closing_app = False
        self.ask: Ask = lambda dialog: dialog.exec()
        self.inspecting = False
        self.changes = ChangeList(self._screens)
        #: What the panel shows of the selected thing, and whether changes to
        #: it are for it alone.
        self._held = Held()
        self._only = False
        self._stale = False
        self.panel = panel = TweakerPanel(window.palette_)
        panel.resize(WIDTH, window.height())
        panel.theme.textActivated.connect(self._choose_theme)
        panel.mode.textActivated.connect(self._choose_mode)
        panel.size_choice.activated.connect(self._choose_size)
        panel.storyguide.clicked.connect(lambda: self._view_as(player=False))
        panel.player.clicked.connect(lambda: self._view_as(player=True))
        panel.inspect.clicked.connect(self._inspect)
        panel.up.clicked.connect(self._go_up)
        panel.role.activated.connect(self._choose_role)
        panel.step.activated.connect(self._choose_step)
        panel.colour.activated.connect(self._choose_colour)
        panel.words.textEdited.connect(self._rewrite)
        panel.all_alike.clicked.connect(lambda: self._aim(only=False))
        panel.only.clicked.connect(lambda: self._aim(only=True))
        panel.undo.clicked.connect(self._undo)
        panel.reset.clicked.connect(self._reset)
        panel.original.clicked.connect(self._show_original)
        self._choose_file, self._join = window.choose_file, joined.join_saga
        window.choose_file = self._refuse_saga
        joined.join_saga = lambda window: self._refuse_saga()
        self._app = QApplication.instance()
        assert self._app is not None
        self._app.installEventFilter(self)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.look_again)
        self._timer.start(_LOOK)
        self._show()
        panel.show()
        panel.move(window.frameGeometry().topRight())

    def close(self) -> None:
        """Close the panel and the app's window, and leave both as found."""
        if self._closed:
            return
        self._closed = True
        self._timer.stop()
        assert self._app is not None
        self._app.removeEventFilter(self)
        self._stale = False
        self.changes.reset()
        self._refresh()
        self._select(None)
        self.window.choose_file, joined.join_saga = self._choose_file, self._join
        self.panel.close()
        if self.window.isVisible():
            self.window.close()

    @override
    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Close and watched in (self.window, self.panel):
            if self._closing_app and watched is self.window:
                return False
            event.ignore()
            if not self._leaving:
                QTimer.singleShot(0, self, self._leave)
            return True
        if (
            event.type() == QEvent.Type.Show
            and isinstance(watched, QDialog)
            and not self._in_panel(watched)
        ):
            _let_the_panel_be(watched)
        if self.changes.changes and self._redraws(watched, event):
            self._go_stale()
        if not (
            self.inspecting
            and event.type() in _MOUSE
            and isinstance(watched, QWidget)
            and not self._in_panel(watched)
        ):
            return False
        if (
            event.type() == QEvent.Type.MouseButtonPress
            and isinstance(event, QMouseEvent)
            and event.button() == Qt.MouseButton.LeftButton
        ):
            self._select(watched)
        return True

    def _leave(self) -> None:
        """Close both windows, unless told to keep the changes or the app's
        own refuses."""
        if self._leaving or self._closed:
            return
        self._leaving = True
        try:
            self._closing_app = self._may_lose_changes()
            closing = self._closing_app and self.window.close()
        finally:
            self._leaving = self._closing_app = False
        if closing:
            self.close()

    def _may_lose_changes(self) -> bool:
        if not self.changes.changes:
            return True
        lost = changes_words(len(self.changes.changes))
        question = ConfirmDialog(
            f"Your {lost} will be lost.",
            self.window.palette_,
            self.panel,
            yes_label="Discard Changes",
            title="Close the UI Tweaker?",
        )
        answer = self.ask(question)
        question.deleteLater()
        return answer == QDialog.DialogCode.Accepted

    def _change(self, make: Callable[[Target, QWidget], Change]) -> None:
        """Add the change `make` gives for the selected thing."""
        self.look_again()
        if (held := self.selected) is None:
            return
        self.changes.add(make(self._target(held), held))
        self._put_on()

    def _target(self, held: QWidget) -> Target:
        return replace(target_of(held), only=self._only)

    def _choose_role(self, index: int) -> None:
        role, p = self.panel.role.itemData(index), self.window.palette_
        if role != self._held.role:
            self._change(lambda to, held: TypeChange(to, type_words(held, p), role))

    def _choose_step(self, index: int) -> None:
        step = self.panel.step.itemData(index)
        if step != self._held.step:
            self._change(lambda to, held: GapChange(to, spacing_of(held), step))

    def _choose_colour(self, index: int) -> None:
        key, p = self.panel.colour.itemData(index), self.window.palette_
        if key != self._held.colour:
            self._change(lambda to, held: ColourChange(to, colour_of(held, p), key))

    def _rewrite(self, words: str) -> None:
        self.look_again()
        if (held := self.selected) is not None:
            was = f"“{self._held.words}”"
            change = WordsChange(self._target(held), was, words)
            self.changes.rewrite(held, change)
            self._put_on()

    def _aim(self, *, only: bool) -> None:
        self.look_again()
        self._only = only
        if self.selected is not None:
            self.changes.aim(self.selected, only=only)
        self._put_on()

    def _undo(self) -> None:
        self.changes.undo()
        self._put_on()

    def _reset(self) -> None:
        self.changes.reset()
        self._put_on()

    def _show_original(self, on: bool) -> None:
        self.changes.original = on
        self._put_on()

    def _put_on(self) -> None:
        """Have the screens and the panel show the changes as they are now."""
        self._stale = True
        self.look_again()

    def _held_by(self, widget: QWidget) -> Held:
        """What the panel offers to change of `widget`."""
        p, on = self.window.palette_, self.changes.on
        role = step = colour = words = None
        if puts.takes_type(widget):
            put = on(widget, TypeChange)
            role = put.role if put else role_of(widget, p) or ""
        if puts.takes_gap(widget):
            step = step_of(widget)
        if puts.takes_ink(widget):
            put = on(widget, ColourChange)
            colour = put.key if put else colour_key(widget, p) or ""
        if puts.takes_words(widget):
            put = on(widget, WordsChange)
            words = put.words if put else words_of(widget).strip()
        count = len(alike(widget.window(), likeness(widget)))
        return Held(role, step, colour, words, count, self._only, self.changes.original)

    def _redraws(self, watched: QObject, event: QEvent) -> bool:
        """Whether `event` brings a thing of the app's onto the screen, takes
        one off it or styles one anew."""
        if isinstance(event, QDynamicPropertyChangeEvent):
            if event.propertyName().toStdString() not in STYLES:
                return False
        elif event.type() not in (QEvent.Type.Show, QEvent.Type.Hide):
            return False
        return (
            isinstance(watched, QWidget)
            and not isinstance(watched, Outline)
            and not self._in_panel(watched)
        )

    def _go_stale(self) -> None:
        """Have the changes put on again once the app has drawn all it is
        drawing, and before any of it is painted: Qt paints last."""
        if not self._stale:
            self._stale = True
            QApplication.postEvent(self, QEvent(_REFRESH))

    @override
    def event(self, event: QEvent) -> bool:
        if event.type() == _REFRESH:
            if self._stale:
                self.look_again()
            return True
        return super().event(event)

    def _refresh(self) -> None:
        self._stale = False
        self.changes.refresh(self.window.palette_)

    def _screens(self) -> list[QWidget]:
        """The app's windows on screen, a menu or a tooltip not among them."""
        kinds = (Qt.WindowType.Window, Qt.WindowType.Dialog)
        return [
            top
            for top in QApplication.topLevelWidgets()
            if top.isVisible() and top.windowType() in kinds and not self._in_panel(top)
        ]

    def look_again(self) -> None:
        """Keep hold of the selected thing through a redraw, or let it go
        once its screen no longer shows it, and say what it is now."""
        if self._stale or self.changes.slipped(self.window.palette_):
            self._refresh()
        selected, where = self.selected, self._where
        if selected is not None and where is not None:
            top = self._top
            if not (shiboken6.isValid(top) and top.isVisible()):
                self._select(None)
                return
            if (
                shiboken6.isValid(selected)
                and selected.isVisible()
                and selected.window() is top
                and address.screen_of(top) == where.screen
            ):
                self._where = address.of(selected)
            else:
                self.selected = where.find(top)
                if self.selected is None:
                    self._where = None
        self._show()

    def _select(self, widget: QWidget | None) -> None:
        if widget is not None and widget.objectName() == "qt_scrollarea_viewport":
            widget = widget.parentWidget()
        self.selected = widget
        self._only = widget is not None and self.changes.only(widget)
        self._where = None if widget is None else address.of(widget)
        if widget is not None:
            self._top = widget.window()
        self._show()

    def _show(self) -> None:
        """Bring the panel and the outline up to date."""
        p, selected = self.window.palette_, self.selected
        theme, dark = self.window.theme.name, self.window.dark
        player = self.window.viewer == TABLE
        self.panel.show_view(theme, dark, player, locked=self._asking())
        if selected is not None and not shiboken6.isValid(selected):
            selected = None
        can_go_up = selected is not None and not selected.isWindow()
        self.panel.show_inspecting(self.inspecting, can_go_up)
        self.panel.show_readout(None if selected is None else describe(selected, p), p)
        self._held = Held() if selected is None else self._held_by(selected)
        self.panel.show_held(self._held)
        self.panel.show_changes(
            len(self.changes.changes),
            [change.describe() for change in self.changes.lost],
            original=self.changes.original,
        )
        outline = self._outline
        if outline is not None and not shiboken6.isValid(outline):
            outline = None
        if outline is not None and (
            selected is None or outline.parentWidget() is not selected.window()
        ):
            outline.hide()
            outline.setParent(None)
            outline.deleteLater()
            outline = None
        if selected is not None:
            outline = outline or Outline(selected.window())
            outline.surround(selected)
        self._outline = outline

    def _in_panel(self, widget: QWidget | None) -> bool:
        """Whether `widget` is the panel's, its drop-down lists included."""
        while widget is not None:
            if widget is self.panel:
                return True
            widget = widget.parentWidget()
        return False

    def _inspect(self, on: bool) -> None:
        self.inspecting = on
        if not on:
            self._select(None)
        self._show()

    def _go_up(self) -> None:
        self.look_again()
        if self.selected is None or self.selected.isWindow():
            return
        self._select(self.selected.parentWidget())

    def _choose_theme(self, name: str) -> None:
        self.window.choose_theme(name, self.window.dark)
        self.look_again()

    def _choose_mode(self, mode: str) -> None:
        self.window.choose_theme(self.window.theme.name, mode == MODES[1])
        self.look_again()

    def _choose_size(self, index: int) -> None:
        width, height = self.panel.size_choice.itemData(index)
        self.window.showNormal()
        self.window.resize(width, height)

    def _asking(self) -> bool:
        """Whether a dialog of the app is waiting for an answer."""
        return any(
            dialog.isVisible() and dialog.isModal()
            for dialog in self.window.findChildren(QDialog)
        )

    def _view_as(self, *, player: bool) -> None:
        # An open form was read for the viewer who asked for it.
        if self._asking():
            self._show()
            return
        show_as(self.window, TABLE if player else DESKTOP)
        self.look_again()

    def _refuse_saga(self) -> None:
        self.window.tell(
            "Not in the UI Tweaker", "It only opens its own copy of the test saga."
        )


def _let_the_panel_be(dialog: QDialog) -> None:
    """Have `dialog`, about to show, shut off its own window alone:
    application-modal, it would shut the panel off too."""
    if dialog.windowModality() == Qt.WindowModality.ApplicationModal:
        # Already visible to Qt's widgets, so only the native window can change.
        dialog.windowHandle().setModality(Qt.WindowModality.WindowModal)
