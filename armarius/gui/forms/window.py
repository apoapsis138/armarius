"""A form as a window, and the two boxes any window asks or tells with."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QWidget,
)

from .. import sounds
from ..markup_html import plain, to_html
from ..style.frame import CLOSE
from ..style.pieces import serif, text
from ..style.tokens import NARROW, VALUE
from ..style.window_frame import Window
from ..themes import Palette

#: Shows a step's dialog and waits: Accepted or Rejected. The window's
#: `ask`, which tests replace to answer without showing anything.
Ask = Callable[[QDialog], int]


class FormWindow(Window):
    """A form as a window (style/window_frame.py): its title over a hedera
    rule, a body, an error line and its buttons (Cancel, then the
    action), asking before Cancel loses unsaved changes."""

    def __init__(
        self,
        title: str,
        p: Palette,
        action: str,
        parent: QWidget | None,
    ) -> None:
        super().__init__(title, p, parent)
        self.heading = self.add_heading(title)
        self.error = text("", p["text-error"], serif(VALUE, italic=True), wrap=True)
        self.error.hide()
        self.cancel = QPushButton("Cancel")
        self.cancel.clicked.connect(self.reject)
        self.save = QPushButton(action)
        self.save.setDefault(True)
        self.ask: Ask = lambda dialog: dialog.exec()

    def unsaved(self) -> bool:
        """Whether leaving now would lose changes: a window that tracks
        them says so, and Cancel, the X and Esc then ask first."""
        return False

    def reject(self) -> None:
        if self.unsaved() and not self._discards():
            return
        super().reject()

    def _discards(self) -> bool:
        """Ask whether to leave without saving."""
        question = ConfirmDialog(
            "Leave without saving? Your changes won't be kept.",
            self.p,
            self,
            yes_label="Discard Changes",
            title="Unsaved Changes",
        )
        question.cancel.setText("Keep Editing")
        return self.ask(question) == QDialog.DialogCode.Accepted

    def finish(self) -> None:
        """Put the error line and the buttons under the body."""
        self.column.addWidget(self.error)
        buttons = self.buttons_row = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.cancel)
        buttons.addWidget(self.save)
        self.column.addLayout(buttons)

    def refuse(self, words: str) -> None:
        sounds.play("tock")
        self.error.setText(plain(words))
        self.error.show()


#: The lines of a question or notice beyond which it scrolls, so a long
#: one (what a pack adds) leaves its buttons on the screen.
LONG_WORDS_LINES = 30


#: How tall a scrolling question or notice is drawn.
LONG_WORDS_HEIGHT = 520


def _scrolled_if_long(label: QLabel, words: str) -> QWidget:
    """`label`, inside a scrolling area if `words` run long."""
    if words.count("\n") <= LONG_WORDS_LINES:
        return label
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(label)
    area.setMinimumHeight(LONG_WORDS_HEIGHT)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    return area


#: How wide a yes-or-no question's window is.
CONFIRM_WIDTH = NARROW


class ConfirmDialog(FormWindow):
    """A yes-or-no question; Accepted means yes. With `other_labels`, more
    answers, each on its own button between Cancel and Yes (the main
    answer on the right, as on every window): taking one accepts too,
    and `chosen_other` says which (its place among them). Enter takes
    Cancel, or the answer at `default_index` among `answer_buttons()`
    when there is one (commands.Confirm.default_index). Being a window,
    not a menu, a click elsewhere doesn't answer it."""

    controls = (CLOSE,)

    def __init__(
        self,
        question: str,
        p: Palette,
        parent: QWidget | None = None,
        *,
        yes_label: str = "Delete",
        title: str = "",
        other_labels: Sequence[str] = (),
        default_index: int | None = None,
    ) -> None:
        super().__init__(title or "Are you sure?", p, yes_label, parent)
        words = QLabel(to_html(question, p))
        words.setTextFormat(Qt.TextFormat.RichText)
        words.setWordWrap(True)
        words.setFont(serif(VALUE))
        self.question = plain(question)
        self.column.addWidget(_scrolled_if_long(words, question), 1)
        self.save.clicked.connect(self.accept)
        # No by default.
        self.save.setDefault(False)
        self.cancel.setDefault(True)
        self.finish()
        #: Which of the other answers was taken (None: Yes, or none).
        self.chosen_other: int | None = None
        #: The other answers' buttons, in order before Yes (none: a plain
        #: yes-or-no question).
        self.others: list[QPushButton] = []
        for index, label in enumerate(other_labels):
            button = QPushButton(label)
            button.setObjectName("other-answer")
            button.setAutoDefault(False)
            button.clicked.connect(
                lambda _checked=False, index=index: self._take_other(index)
            )
            # Between Cancel and Yes: the main answer stays on the right.
            self.buttons_row.insertWidget(self.buttons_row.indexOf(self.save), button)
            self.others.append(button)
        # The question's safe answer, when it names one, takes Enter in
        # Cancel's place (commands.Confirm.default_index); Escape stays
        # Cancel.
        if default_index is not None:
            safe = self.answer_buttons()[default_index]
            self.cancel.setDefault(False)
            self.cancel.setAutoDefault(False)
            safe.setAutoDefault(True)
            safe.setDefault(True)
            safe.setFocus()
        # Wide enough for every answer, and tall enough for every line of
        # the question at that width: a wrapped question doesn't make its
        # window grow by itself.
        outer = self.layout()
        margins = outer.contentsMargins() if outer is not None else None
        sides = margins.left() + margins.right() if margins is not None else 0
        wide = max(CONFIRM_WIDTH, self.buttons_row.sizeHint().width() + sides)
        tall = outer.totalHeightForWidth(wide) if outer is not None else 0
        self.resize(wide, max(200, tall))

    def answer_buttons(self) -> list[QPushButton]:
        """Yes's button, then the other answers'."""
        return [self.save, *self.others]

    def answers(self) -> list[str]:
        """Every answer's words, in order."""
        return [button.text() for button in self.answer_buttons()]

    def _take_other(self, index: int) -> None:
        self.chosen_other = index
        self.accept()


#: The longest notice title kept on one line.
NOTICE_TITLE_WIDTH = 32


def notice_title(title: str) -> str:
    """A notice's title as it is set: one longer than NOTICE_TITLE_WIDTH
    breaks after its action ("Next Siege Event:" over "The Siege of Burg
    Falkenstein")."""
    action, colon, rest = title.partition(": ")
    if not colon or len(title) <= NOTICE_TITLE_WIDTH:
        return title
    return f"{action}:\n{rest}"


def _fit_heading(heading: QLabel, room: int) -> None:
    """Keep `heading` from widening its window past `room`. Its width is
    the column's, not its own hint (a wrapped label's hint is a guess at a
    pleasing line, which another system's fonts can set wider than the
    room); and a word (or an unwrapped line) wider than the room steps the
    heading's size down until the label's own least width fits, so nothing
    is cut off. Measured by the label, not the font, since it rounds up.
    A wrapped heading is then kept as tall as its lines at the room's
    width: its one-line hint would cut the second line off."""
    heading.setSizePolicy(
        QSizePolicy.Policy.Ignored, heading.sizePolicy().verticalPolicy()
    )
    font = heading.font()
    while heading.minimumSizeHint().width() > room and font.pointSizeF() > 1:
        font.setPointSizeF(font.pointSizeF() - 0.5)
        heading.setFont(font)
    if heading.wordWrap():
        heading.setMinimumHeight(heading.heightForWidth(room))


class NoticeDialog(FormWindow):
    """A message on paper with an OK button: what a step refused, or the
    notes after it."""

    controls = (CLOSE,)

    def __init__(
        self, title: str, words: str, p: Palette, parent: QWidget | None = None
    ) -> None:
        super().__init__(title, p, "OK", parent)
        # A long title ("Spend Agency Experience: Sir Konrad von Elster")
        # breaks after its action, so the name stays whole on the line
        # below, and wraps rather than being cut off at the paper's edge.
        heading = notice_title(plain(title))
        self.heading.setText(heading)
        # Wrapping a short title leaves a gap under it, so only a line
        # still wider than the paper after the break wraps.
        margins = self.column.contentsMargins()
        room = NARROW - margins.left() - margins.right()
        measure = self.heading.fontMetrics()
        self.heading.setWordWrap(
            any(measure.horizontalAdvance(line) > room for line in heading.split("\n"))
        )
        _fit_heading(self.heading, room)
        body = QLabel(to_html(words, p))
        body.setTextFormat(Qt.TextFormat.RichText)
        body.setWordWrap(True)
        body.setFont(serif(VALUE))
        self.words = plain(words)
        self.column.addWidget(_scrolled_if_long(body, words), 1)
        self.save.clicked.connect(self.accept)
        self.cancel.hide()
        self.finish()
        self.setMinimumWidth(NARROW)
