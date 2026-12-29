"""A score edited where it is shown: the card it is on, and the field that takes
the number's place while it is typed.

A double-click on a card, or Enter or F2 on a focused one, opens its field.
Nothing here saves: the finished edit is told to whoever laid the cards out.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import NamedTuple

import shiboken6
from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QKeyEvent, QMouseEvent, QWheelEvent
from PySide6.QtWidgets import QApplication, QLabel, QSpinBox, QWidget

from .cards import ClickableCard
from .places import at
from .style.pieces import serif, text
from .style.tokens import HEADING
from .themes import Palette

#: The keys an open field answers itself.
FIELD_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape)


class Typing(NamedTuple):
    """A field's typing as it stood: its `text`, where the `cursor` was,
    and the `chosen` (selected) characters from `start`."""

    text: str
    cursor: int
    start: int = -1
    chosen: int = 0


class ScoreField(QSpinBox):
    """A card's score while it is edited: a whole number at most `most` from 0,
    the arrow keys stepping it by 1. Enter, or a click anywhere outside it (and
    outside its own right-click menu), saves, the click then made on what is
    there once saved; Esc cancels; Tab and Shift+Tab save and move on.
    `finished` says how, once: the score (None when cancelled) and the move (+1
    the next card, after Tab; -1 the one before, after Shift+Tab; 0 none)."""

    finished = Signal(object, int)

    def __init__(self, score: int, most: int) -> None:
        super().__init__()
        self.setRange(-most, most)
        self.setValue(score)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._done = False
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def _let_go(self) -> None:
        self._done = True
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)

    def _finish(self, score: int | None, move: int) -> None:
        if not self._done:
            self._let_go()
            self.finished.emit(score, move)

    def save(self, move: int = 0) -> None:
        self.interpretText()
        self._finish(self.value(), move)

    def drop(self) -> Typing:
        """Let the field go unfinished, neither saved nor cancelled (its cards
        are laid out again): what was typed in it, as it stood."""
        self._let_go()
        line = self.lineEdit()
        return Typing(
            line.text(),
            line.cursorPosition(),
            line.selectionStart(),
            len(line.selectedText()),
        )

    def resume(self, typing: Typing) -> None:
        """Take up `typing` where a field dropped it."""
        line = self.lineEdit()
        line.setText(typing.text)
        if typing.chosen:
            line.setSelection(typing.start, typing.chosen)
        else:
            line.setCursorPosition(typing.cursor)

    def event(self, event: QEvent) -> bool:
        # Esc and Enter are the field's while it is open, not the window's
        # shortcuts (Esc goes up a page).
        if (
            isinstance(event, QKeyEvent)
            and event.type() == QEvent.Type.ShortcutOverride
            and event.key() in FIELD_KEYS
        ):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.save()
        elif event.key() == Qt.Key.Key_Escape:
            self._finish(None, 0)
        else:
            super().keyPressEvent(event)

    def focusNextPrevChild(self, next: bool) -> bool:
        self.save(1 if next else -1)
        return True

    def wheelEvent(self, event: QWheelEvent) -> None:
        # The wheel scrolls the sheet, never the score.
        event.ignore()

    def _owns(self, widget: QWidget) -> bool:
        """Whether `widget` is the field or in it, or in a popup opened
        from it (its right-click menu), which is a window of its own."""
        shown: QWidget | None = widget
        while shown is not None:
            if shown is self:
                return True
            shown = shown.parentWidget()
        return False

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if (
            event.type() != QEvent.Type.MouseButtonPress
            or not isinstance(event, QMouseEvent)
            or not isinstance(watched, QWidget)
            or self._owns(watched)
        ):
            return False
        # A box over the page keeps its own clicks, and the field stays open.
        box = QApplication.activeModalWidget()
        if box is not None and not box.isAncestorOf(self):
            return False
        # A click away saves, which draws the page again (or first asks):
        # the click is then made on what is under it now, not on the page
        # that was there. That takes two turns of the event loop: the page is
        # drawn again in the first, and its layout shows it in the second.
        window, spot = watched.window(), event.globalPosition().toPoint()
        click = partial(click_at, window, spot, event.button())
        self.save()
        QTimer.singleShot(0, partial(QTimer.singleShot, 0, click))
        return True


def click_at(window: QWidget, spot: QPoint, button: Qt.MouseButton) -> None:
    """Click `button` on whatever in `window` is at the screen point
    `spot` now, if the window is still open and no other modal dialog is up."""
    modal = QApplication.activeModalWidget()
    if (
        not shiboken6.isValid(window)
        or not window.isVisible()
        or (modal is not None and modal is not window)
    ):
        return
    # The page drawn again is laid out first, to find what is there.
    QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
    target = window.childAt(window.mapFromGlobal(spot)) or window
    local, screen = QPointF(target.mapFromGlobal(spot)), QPointF(spot)
    for kind, held in (
        (QEvent.Type.MouseButtonPress, button),
        (QEvent.Type.MouseButtonRelease, Qt.MouseButton.NoButton),
    ):
        QApplication.sendEvent(
            target,
            QMouseEvent(
                kind, local, screen, button, held, Qt.KeyboardModifier.NoModifier
            ),
        )


def score_label(score: int, words: str, p: Palette) -> QLabel:
    """A score as `words`, coloured by its sign."""
    colour = "text-success" if score > 0 else "text-error" if score < 0 else "dim"
    number = text(words, p[colour], serif(HEADING, bold=True))
    number.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return number


class ScoreCard(ClickableCard):
    """A `score` over its caption, named `place` on its page. With an `edit` (for
    whoever may change it), the score can be typed over in a ScoreField
    (`editing`, the card's one flag), at most `most` from 0. The finished edit
    is handed to `edit` as the score and the move; a cancelled one is not. While
    the field is open, `typed` is told its score as it opens and at each change;
    a cancelled edit shows the card again as a click does."""

    def __init__(
        self,
        p: Palette,
        score: int,
        number: QLabel,
        caption: QWidget,
        edit: Callable[[int, int], None] | None,
        typed: Callable[[int], None] | None = None,
        *,
        most: int,
        place: tuple[str, ...] = (),
    ) -> None:
        super().__init__(p, pad=6)
        self.score, self.number, self.edit = score, number, edit
        self.typed, self.most, self.place = typed, most, place
        self.editing: ScoreField | None = None
        self.column.setSpacing(0)
        self.column.addWidget(number)
        self.column.addWidget(caption)
        at(self, *place)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        # Not Qt's own handling, which is one more press (a click, showing
        # the card plainly over the edit's inspector): the double-click's
        # first press has already clicked it.
        event.accept()
        if event.button() == Qt.MouseButton.LeftButton:
            self.start()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        keys = (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_F2)
        if self.edit is not None and event.key() in keys:
            self.start()
        else:
            super().keyPressEvent(event)

    def start(self) -> None:
        """Edit the score in place, the card chosen and shown in the
        inspector as a click shows it."""
        if self.edit is None or self.editing is not None:
            return
        self.clicked()
        field = at(ScoreField(self.score, self.most), *self.place, "score")
        field.setFont(self.number.font())
        field.setAccessibleName(self.accessibleName())
        field.finished.connect(self._finished)
        self.editing = field
        self.number.hide()
        self.column.insertWidget(0, field)
        field.show()
        field.setFocus()
        field.selectAll()
        if self.typed is not None:
            field.valueChanged.connect(self.typed)
            self.typed(self.score)

    def _finished(self, score: int | None, move: int) -> None:
        field, self.editing = self.editing, None
        if field is not None:
            field.hide()
            field.deleteLater()
        self.number.show()
        self.setFocus()
        if score is None:
            self.clicked()
        elif self.edit is not None:
            self.edit(score, move)
