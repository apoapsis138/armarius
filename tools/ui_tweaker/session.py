"""The tweaker over one window of the app: its panel, the selection, and what
it asks of the window while it is open.

Pattern: Composite, as a click, "Up a level" and finding a thing again all
walk Qt's one tree of widgets.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import replace
from typing import override

import shiboken6
from PySide6.QtCore import QCoreApplication, QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QMouseEvent, QPixmap
from PySide6.QtWidgets import QAbstractScrollArea, QApplication, QDialog, QWidget

from armarius.gui import joined
from armarius.gui.forms.window import Ask, ConfirmDialog
from armarius.gui.player_view import show_as
from armarius.gui.window import MainWindow
from armarius.seats import DESKTOP, TABLE

from . import puts
from .address import Address, BoxAddress, on_screen, screen_of, words_of
from .address import of as address_of
from .alike import alike, redraws
from .arrange import columns_of
from .arranger import Arranger
from .box import Box
from .boxer import Boxer
from .change_list import (
    Arrangement,
    ChangeList,
    ColourChange,
    GapChange,
    Look,
    Restated,
    SharedChange,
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
from .dresser import Dresser
from .handover import Handover
from .outline import Outline, outlined
from .panel import MODES, WIDTH, Held, TweakerPanel, changes_words
from .snapshot import Place, picture, scroll_back, scrolled
from .tuner import Tuner

#: A window, the address in it of something that scrolls, and how far it is.
type _Scrolled = tuple[QWidget, Address | BoxAddress, Place]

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
        #: The selected thing, named by where the app put it, and how many are
        #: alike there, itself among them.
        self._target: Target | None = None
        self._alike = 0
        self._outline: Outline | None = None
        self._closed = False
        #: Whether it is closing, or asking whether to, and whether the app's
        #: window is being closed as part of it.
        self._leaving = False
        self._closing_app = False
        self.ask: Ask = lambda dialog: dialog.exec()
        self.inspecting = False
        self.panel = panel = TweakerPanel(window.palette_)
        self.changes = ChangeList(self._screens, Dresser(window, panel).dress)
        #: What the panel shows of the selected thing, and whether changes to
        #: it are for it alone.
        self._held = Held()
        self._only = False
        self._stale = False
        self._refreshing = False
        self._arranger = Arranger(panel, self)
        self._boxer = Boxer(panel, self)
        self._tuner = Tuner(panel, self)
        self.handover = Handover(panel, self)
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
        self.select(None)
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
        if (
            self.changes.changes
            and isinstance(watched, QWidget)
            and redraws(watched, event)
            and not self._in_panel(watched)
        ):
            self._go_stale()
        if (
            self._arranger.choosing
            and isinstance(watched, QWidget)
            and not self._in_panel(watched)
        ):
            self._arranger.watch(watched, event)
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
            if self._arranger.choosing:
                self._arranger.click(watched)
            else:
                self.select(watched)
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
        if not self.changes.changes or self.handover.copied:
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

    def _change(self, make: Callable[[Target, QWidget], Look]) -> None:
        """Add the change `make` gives for the selected thing."""
        self.look_again()
        if self.selected is not None and self._target is not None:
            target = replace(self._target, only=self._only)
            self.changes.add(make(target, self.selected))
            self._put_on()

    def arrange(self, make: Callable[[Target], Arrangement]) -> str | None:
        """Add the change `make` gives for the selected thing alone, or say why
        the screen can't take it."""
        self.look_again()
        if self._target is None:
            return None
        self.changes.add(make(replace(self._target, only=True)))
        self._put_on()
        if (refusal := self.changes.refusal) is not None:
            self.changes.undo()
            self._put_on()
        return refusal

    def restate[T](self, make: Callable[[Target], Restated[T]]) -> None:
        """Add the change `make` gives for the selected thing, or have it stand
        for the last one if that was of the same."""
        self.look_again()
        if self._target is not None:
            self.changes.restate(make(replace(self._target, only=True)))
            self._put_on()

    def retune(self, change: SharedChange) -> None:
        """Add `change`, or have it stand for the last one if that was of the
        same shared value."""
        self.changes.restate(change)
        self._put_on()

    def as_built(self, widget: QWidget) -> Target | None:
        """`widget`, named by where the app put it, unless it has gone."""
        if isinstance(widget, Box):
            return target_of(widget) if on_screen(widget) else None
        found: list[Target] = []

        def look() -> None:
            if on_screen(widget):
                found.append(target_of(widget))

        self._refresh(look)
        return found[0] if found else None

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
        if self.selected is not None and self._target is not None:
            target = replace(self._target, only=self._only)
            change = WordsChange(target, f"“{self._held.words}”", words)
            self.changes.rewrite(self.selected, change)
            self._put_on()

    def _aim(self, *, only: bool) -> None:
        self.look_again()
        self._only = only
        if self.selected is not None and self._target is not None:
            self.changes.aim(self.selected, self._target.like, only=only)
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

    def pictures(self) -> tuple[QPixmap, QPixmap]:
        """The app's window without the changes and with them; it is left as it
        was, "Show original" too."""
        self.look_again()
        return self._shown(True, self._picture), self._shown(False, self._picture)

    def with_changes[T](self, read: Callable[[], T]) -> T:
        """What `read` gives while the app shows the changes, each just put on
        what there is for it and the shared values as changed; the app is left
        as it was, "Show original" too."""
        self.look_again()
        return self._shown(False, read)

    def _picture(self) -> QPixmap:
        dialogs = [top for top in self._screens() if isinstance(top, QDialog)]
        return picture(self.window, dialogs)

    def _shown[T](self, original: bool, read: Callable[[], T]) -> T:
        """What `read` gives while the app shows without the changes if
        `original`, else with them."""
        was, now = self.changes.original, scrolled(self._screens())
        # A redraw makes what scrolls anew, so each is known by its address in
        # its own window: two dialogs may be alike.
        places: list[_Scrolled] = []
        self._refresh(
            lambda: places.extend(
                (area.window(), address_of(area), place)
                for area, place in now
                if on_screen(area)
            )
        )
        try:
            self._show_as(original, places)
            return read()
        finally:
            if self.changes.original != was:
                self._show_as(was, places)
            self._show()

    def _show_as(self, original: bool, places: Iterable[_Scrolled]) -> None:
        """Show the app without the changes if `original`, else with them,
        scrolled to `places`."""
        areas: list[tuple[QAbstractScrollArea, Place]] = []

        def look() -> None:
            for top, where, place in places:
                area = where.find(top) if shiboken6.isValid(top) else None
                if isinstance(area, QAbstractScrollArea):
                    areas.append((area, place))

        self.changes.original = original
        self._refresh(look)
        # Qt shows what is added to a page already on show only from its next
        # turn, and that asks for the changes to be put on again.
        QCoreApplication.sendPostedEvents()
        scroll_back(areas)

    def _forget_asked(self) -> None:
        self._arranger.forget()
        self._boxer.forget()
        self.handover.forget()

    def _put_on(self) -> None:
        """Have the screens and the panel show the changes as they are now."""
        self._forget_asked()
        self._stale = True
        self.look_again()

    def _held_by(self, widget: QWidget) -> Held:
        """What the panel offers to change of `widget`."""
        if isinstance(widget, Box):
            return Held(
                fixed=self.changes.original,
                movable=True,
                columns=columns_of(widget),
                hidden=self.changes.hides(widget),
                box=widget.shape,
            )
        p, on = self.window.palette_, self.changes.on
        role = step = colour = words = None
        if puts.takes_type(widget):
            put = on(widget, TypeChange)
            role = put.role if put else role_of(widget, p) or ""
        if puts.takes_gap(widget):
            put = on(widget, GapChange)
            step = put.step if put else step_of(widget)
        if puts.takes_ink(widget):
            put = on(widget, ColourChange)
            colour = put.key if put else colour_key(widget, p) or ""
        if puts.takes_words(widget):
            put = on(widget, WordsChange)
            words = put.words if put else words_of(widget).strip()
        return Held(
            role,
            step,
            colour,
            words,
            self._alike,
            self._only,
            self.changes.original,
            movable=not widget.isWindow(),
            columns=columns_of(widget),
            hidden=self.changes.hides(widget),
        )

    def _go_stale(self) -> None:
        """Have the changes put on again once the app has drawn all it is
        drawing, and before any of it is painted: Qt paints last."""
        if not self._stale and not self._refreshing:
            self._stale = True
            QApplication.postEvent(self, QEvent(_REFRESH))

    @override
    def event(self, event: QEvent) -> bool:
        if event.type() == _REFRESH:
            if self._stale:
                self.look_again()
            return True
        return super().event(event)

    def _refresh(self, as_built: Callable[[], None] = lambda: None) -> None:
        """Put the changes on again, and find the selected thing and call
        `as_built` while they are off."""

        def look() -> None:
            self._seek()
            as_built()

        # Qt scrolls back what gets shorter, even if only until the changes are
        # on again.
        places = scrolled(self._screens())
        self._stale, self._refreshing = False, True
        try:
            self.changes.refresh(self.window.palette_, look)
        finally:
            self._refreshing = False
        scroll_back(places)
        self._seek_box()

    def _seek_box(self) -> None:
        """Find the selected placeholder, if one is, now the changes are on."""
        target = self._target
        if target is None or not isinstance(target.chosen, BoxAddress):
            return
        self.selected = target.chosen.find(self._top) if on_screen(self._top) else None
        if self.selected is not None:
            self._target, self._alike = target_of(self.selected), 0
        elif not self.changes.original:
            self._target = None
            self._forget_asked()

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
        if not self.changes.changes and not self._stale:
            self._seek()
        elif (
            self._stale
            or self.changes.slipped(self.window.palette_)
            or not self._is_there()
        ):
            self._refresh()
        self._show()

    def _is_there(self) -> bool:
        """Whether the selected thing, if any, is still where it was, though a
        change may hide it."""
        selected, target = self.selected, self._target
        if selected is None:
            return True
        return (
            shiboken6.isValid(selected)
            and on_screen(self._top)
            and selected.window() is self._top
            and (target is None or screen_of(self._top) == target.chosen.screen)
            and (selected.isVisible() or self.changes.hides_round(selected))
        )

    def _seek(self) -> None:
        """Find the selected thing on its screen, which shows no changes."""
        if self.selected is None or isinstance(self.selected, Box):
            return
        if not self._is_there():
            target, top = self._target, self._top
            found = target and on_screen(top)
            self.selected = target.chosen.find(top) if target and found else None
        if self.selected is None:
            self._target = None
            self._arranger.forget()
            return
        self._target = target_of(self.selected)
        self._alike = len(alike(self.selected.window(), self._target.like))

    def select(self, widget: QWidget | None) -> None:
        if widget is not None and widget.objectName() == "qt_scrollarea_viewport":
            widget = widget.parentWidget()
        self._forget_asked()
        self.selected, self._target = widget, None
        if isinstance(widget, Box):
            self._target = target_of(widget)
        if widget is not None:
            self._top = widget.window()
            self._refresh()
        # The refresh may have put another widget in its place.
        now = self.selected
        self._only = now is not None and self.changes.only(now)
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
        self._held = (
            Held(fixed=self.changes.original)
            if selected is None
            else self._held_by(selected)
        )
        self.panel.show_held(self._held)
        self._arranger.show()
        self._boxer.show()
        self._tuner.show()
        self.panel.show_changes(
            len(self.changes.changes),
            [change.describe() for change in self.changes.lost],
            original=self.changes.original,
            copied=self.handover.copied,
        )
        self.handover.show()
        seen = selected if selected is not None and selected.isVisible() else None
        self._outline = outlined(self._outline, seen)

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
            self.select(None)
        self._show()

    def _go_up(self) -> None:
        self.look_again()
        if self.selected is None or self.selected.isWindow():
            return
        self.select(self.selected.parentWidget())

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
