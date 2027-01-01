"""The Settings window the title bar's gear opens: the theme the desktop
is drawn in, light or dark, its sounds and movements, and its cautions.

It stays open beside the page without blocking it. The theme is chosen in
a selector over the registry (style.liveries.THEMES): closed, it shows the
theme in use, its small page sample with its House's mark, its name and a
few words under it; open, every theme so drawn under its group's heading,
Scriptorum first. Beside it the Light | Dark switch chooses the brightness
of every theme at once, and the samples are drawn in it. Choosing either
applies it at once, with nothing to confirm, and with the selector closed
the arrow keys step from theme to theme, each applied as it is reached.
One delegate draws a row in both the closed box and the list. The window
decides nothing itself: it calls back to the main window, which applies
the theme and brightness and remembers them.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

import shiboken6
from PySide6.QtCore import (
    QEvent,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QRectF,
    QSignalBlocker,
    QSize,
    Qt,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QKeyEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
)

from .. import paths
from . import image_cache, pictures
from .cautions import CautionsPart
from .choices import OwnRows, paint_choice
from .plain_text import set_plain_tooltip
from .sound_and_motion import SoundAndMotionPart
from .style.frame import CLOSE
from .style.liveries import GROUPS, THEMES, Theme
from .style.pieces import heading as heading_font
from .style.pieces import light_chip, serif, set_ink, text
from .style.tokens import HEADING, HINT, MEDIUM, VALUE, XS, S
from .style.window_frame import Window
from .themes import Palette

TITLE = "Settings"
#: A sample's size, in pixels, as a theme's row shows it.
SAMPLE = QSize(72, 44)
#: The data role a theme's row keeps its theme's name under.
NAME_ROLE = Qt.ItemDataRole.UserRole
#: The heights of a theme's row and of a group's heading, in pixels.
ROW_HEIGHT, HEADING_HEIGHT = 56, 28


def sample(theme: Theme, dark: bool = False, ratio: float = 2.0) -> QPixmap:
    """A small picture of `theme`'s page, light or `dark`: its paper, a
    heading in its heading colour over a rule, two lines of ink, and its
    House's mark."""

    def draw() -> QPixmap:
        p = theme.palette_for(dark)
        width, height = SAMPLE.width(), SAMPLE.height()
        picture = QPixmap(round(width * ratio), round(height * ratio))
        picture.setDevicePixelRatio(ratio)
        picture.fill(QColor(p["background"]))
        painter = QPainter(picture)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(p["accent"]), 1))
        painter.drawRect(QRectF(0.5, 0.5, width - 1, height - 1))
        heading = QFont(pictures.SERIF)
        heading.setPixelSize(13)
        heading.setBold(True)
        painter.setFont(heading)
        painter.setPen(QColor(p["heading"]))
        painter.drawText(QRectF(6, 3, width - 12, 16), "Aa")
        painter.setPen(QPen(QColor(p["rule"]), 1))
        painter.drawLine(6, 20, width - 6, 20)
        painter.setPen(QPen(QColor(p["foreground"]), 1.6))
        painter.drawLine(6, 27, width - 24, 27)
        painter.drawLine(6, 34, width - 32, 34)
        if theme.mark is not None:
            side = 18
            mark = pictures.pixmap(theme.mark, p["heading"], side, ratio)
            painter.drawPixmap(round(width - side - 4), 3, mark)
        painter.end()
        return picture

    return image_cache.IMAGES.kept((sample, theme.name, dark, ratio), draw)


def _theme_model(current: Theme, dark: bool) -> tuple[QStandardItemModel, int]:
    """The selector's rows: each group's heading (which can't be chosen),
    then its themes, each with its sample light or `dark`; and the row of
    `current`."""
    model = QStandardItemModel()
    at = 0
    for group in GROUPS:
        members = [theme for theme in THEMES if theme.group == group]
        if not members:
            continue
        heading = QStandardItem(group)
        heading.setFlags(Qt.ItemFlag.NoItemFlags)
        model.appendRow(heading)
        for theme in members:
            row = QStandardItem(theme.name)
            row.setData(theme.name, NAME_ROLE)
            row.setData(theme.blurb, Qt.ItemDataRole.ToolTipRole)
            row.setData(sample(theme, dark), Qt.ItemDataRole.DecorationRole)
            row.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            model.appendRow(row)
            if theme.name == current.name:
                at = model.rowCount() - 1
    return model, at


class ThemeRow(QStyledItemDelegate):
    """Draws a row of the theme selector, in the closed box and in its
    list: a theme's sample, its name, and its few words under the name
    in a quieter ink, cut short if they don't fit; or a group's heading,
    in italics, which can't be chosen."""

    def __init__(self, p: Palette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.p = p

    def sizeHint(
        self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex
    ) -> QSize:
        heading = not index.flags() & Qt.ItemFlag.ItemIsSelectable
        return QSize(320, HEADING_HEIGHT if heading else ROW_HEIGHT)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        self.draw(painter, QRectF(option.rect), index, option.state)

    def draw(
        self,
        painter: QPainter,
        rect: QRectF,
        index: QModelIndex | QPersistentModelIndex,
        state: QStyle.StateFlag = QStyle.StateFlag.State_None,
    ) -> None:
        """Draw `index`'s row filling `rect` (highlighted when `state`
        says it is under the pointer or chosen in the list)."""
        p = self.p
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not index.flags() & Qt.ItemFlag.ItemIsSelectable:
            painter.setFont(serif(VALUE, italic=True))
            painter.setPen(QColor(p["label"]))
            painter.drawText(
                rect.adjusted(10, 0, -10, 0),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom,
                str(index.data()),
            )
            painter.restore()
            return
        if state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver):
            painter.fillRect(rect, QColor(p["selection"]))
        picture = index.data(Qt.ItemDataRole.DecorationRole)
        left = rect.left() + 8
        if isinstance(picture, QPixmap):
            top = rect.top() + (rect.height() - SAMPLE.height()) / 2
            painter.drawPixmap(round(left), round(top), picture)
            left += SAMPLE.width() + 10
        words = rect.adjusted(left - rect.left(), 0, -8, 0)
        name, blurb = serif(VALUE), serif(HINT, italic=True)
        name_height = QFontMetrics(name).height()
        blurb_height = QFontMetrics(blurb).height()
        top = words.top() + (words.height() - name_height - blurb_height) / 2
        painter.setFont(name)
        painter.setPen(QColor(p["foreground"]))
        painter.drawText(
            QRectF(words.left(), top, words.width(), name_height),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            str(index.data()),
        )
        painter.setFont(blurb)
        painter.setPen(QColor(p["label"]))
        few = QFontMetrics(blurb).elidedText(
            str(index.data(Qt.ItemDataRole.ToolTipRole) or ""),
            Qt.TextElideMode.ElideRight,
            round(words.width()),
        )
        painter.drawText(
            QRectF(words.left(), top + name_height, words.width(), blurb_height),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            few,
        )
        painter.restore()


class ThemeSelector(OwnRows):
    """A drop-down drawn as the app's inked blank (choices.py), whose
    closed blank shows its chosen theme's row as the list does
    (ThemeRow): sample, name and words."""

    def __init__(self, row: ThemeRow, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.row = row
        self.setItemDelegate(row)
        self.setMinimumHeight(ROW_HEIGHT + 8)

    def sizeHint(self) -> QSize:
        return QSize(super().sizeHint().width(), ROW_HEIGHT + 8)

    def paint_choice_row(self, painter: QPainter, room: QRectF) -> None:
        index = self.model().index(self.currentIndex(), 0)
        if index.isValid():
            self.row.draw(painter, room, index)

    def paintEvent(self, event: QPaintEvent) -> None:
        # Where the app's drop-down painter isn't installed, the same blank.
        painter = QPainter(self)
        paint_choice(painter, self, self.row.p)
        painter.end()


#: The keys a button in an exclusive group moves between its buttons by.
_ARROWS = frozenset({Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down})


class BrightnessSwitch(QWidget):
    """Light | Dark: two lit pills (pieces.light_chip) in an exclusive
    group, one Tab stop (the one chosen), the Left and Right keys moving
    between them; `flip` gets whether Dark was chosen."""

    def __init__(self, p: Palette, dark: bool, flip: Callable[[bool], None]) -> None:
        super().__init__()
        self.p, self.flip = p, flip
        self.setAccessibleName("Light or dark")
        set_plain_tooltip(self, "Every theme, light or dark")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(XS)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.light_button = QPushButton("Light")
        self.dark_button = QPushButton("Dark")
        for at, button in enumerate((self.light_button, self.dark_button)):
            button.setCheckable(True)
            # The switch never takes the keyboard itself, so each pill names
            # it: "Light or dark: Light", then its checked state.
            button.setAccessibleName(f"{self.accessibleName()}: {button.text()}")
            button.setAccessibleDescription(self.toolTip())
            button.installEventFilter(self)
            self.group.addButton(button, at)
            row.addWidget(button)
        self._dark = dark
        self._show()
        self.group.idClicked.connect(self._clicked)

    def _clicked(self, at: int) -> None:
        self.choose(bool(at))

    def chosen_dark(self) -> bool:
        """Whether Dark is the one chosen."""
        return self._dark

    def choose(self, dark: bool) -> None:
        """Choose Light or `dark`, as a click does, and pass it on (last: the
        window may be drawn again in the new palette)."""
        self._dark = dark
        self._show()
        self.flip(dark)

    def set_palette(self, p: Palette, dark: bool) -> None:
        """Update the switch's palette and brightness selection in place."""
        self.p, self._dark = p, dark
        self._show()

    def _show(self) -> None:
        for button, on in (
            (self.light_button, not self._dark),
            (self.dark_button, self._dark),
        ):
            light_chip(button, on, self.p["label"], self.p)
            # Only the one chosen takes Tab; the arrows reach the other.
            button.setFocusPolicy(
                Qt.FocusPolicy.StrongFocus if on else Qt.FocusPolicy.ClickFocus
            )

    def focus_chosen(self) -> None:
        """Put the keyboard on the one chosen."""
        (self.dark_button if self._dark else self.light_button).setFocus()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        # The arrows are all the switch's, so the buttons' own arrow keys
        # (which would move to the other pill and choose it) never act: a
        # bare Left or Right chooses; a held arrow, one with Alt or Ctrl,
        # and Up and Down do nothing (the keypad's arrows carry their own
        # modifier). Shortcuts are taken before the key press, so still work.
        if (
            not isinstance(event, QKeyEvent)
            or event.type() != QEvent.Type.KeyPress
            or Qt.Key(event.key()) not in _ARROWS
        ):
            return super().eventFilter(watched, event)
        to_dark = {Qt.Key.Key_Left: False, Qt.Key.Key_Right: True}.get(
            Qt.Key(event.key())
        )
        if (
            to_dark is not None
            and not event.isAutoRepeat()
            and not event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        ):
            (self.dark_button if to_dark else self.light_button).setFocus()
            self.choose(to_dark)
        return True


class SettingsWindow(Window):
    """The Settings window (see the module's docstring). `choose` applies
    a theme by name, light or dark; `current` and `dark` are the ones in
    use."""

    controls = (CLOSE,)

    def __init__(
        self,
        p: Palette,
        current: Theme,
        choose: Callable[[str, bool], None],
        parent: QWidget | None = None,
        *,
        dark: bool = False,
    ) -> None:
        super().__init__(TITLE, p, parent)
        self.add_heading(TITLE)
        self.setModal(False)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.choose = choose
        #: Whether the window and its samples were drawn dark (the switch
        #: says what is chosen now; the main window draws it again).
        self.dark = dark
        self._theme_heading = text("Theme", p["heading"], heading_font(HEADING, p))
        self.column.addWidget(self._theme_heading)
        self._theme_blurb = text(
            "The look the app is drawn in, light or dark. Choose one to "
            "see it at once; with the box chosen, the arrow keys step "
            "from theme to theme.",
            p["label"],
            serif(VALUE, italic=True),
            wrap=True,
        )
        self.column.addWidget(self._theme_blurb)
        self.themes = ThemeSelector(ThemeRow(p))
        self.themes.setAccessibleName("Theme")
        model, at = _theme_model(current, dark)
        self.themes.setModel(model)
        self.themes.setCurrentIndex(at)
        # Tall enough to show most of the themes without scrolling.
        self.themes.setMaxVisibleItems(12)
        self.themes.activated.connect(self._picked)
        self.brightness = BrightnessSwitch(p, dark, self._flipped)
        beside = QHBoxLayout()
        beside.setSpacing(S)
        beside.addWidget(self.themes, 1)
        beside.addWidget(self.brightness, 0, Qt.AlignmentFlag.AlignVCenter)
        self.column.addLayout(beside)
        self.sound_and_motion = SoundAndMotionPart(
            p, partial(self._unsaved, "This Choice Wasn't Saved")
        )
        self.column.addWidget(self.sound_and_motion)
        self.cautions = CautionsPart(
            p, partial(self._unsaved, "The Cautions Weren't Reset")
        )
        self.column.addWidget(self.cautions)
        self.column.addStretch(1)
        self.add_close_row()
        self.resize(MEDIUM, self.sizeHint().height())
        # Drawn again in a new theme as the arrows step through them, the
        # window keeps the selector ready for the next step.
        self.themes.setFocus()

    def chosen(self) -> str | None:
        """The name of the theme chosen in the selector."""
        name = self.themes.currentData(NAME_ROLE)
        return name if isinstance(name, str) else None

    def names(self) -> list[str | None]:
        """Each row's theme name in the selector, top to bottom; None for
        a group's heading."""
        model = self.themes.model()
        return [model.index(i, 0).data(NAME_ROLE) for i in range(model.rowCount())]

    def pick(self, name: str) -> None:
        """Choose the theme called `name` in the selector (as a click does)."""
        at = self.themes.findData(name, NAME_ROLE)
        if at >= 0:
            self.themes.setCurrentIndex(at)
            self.themes.activated.emit(at)

    def set_palette(self, p: Palette, theme: Theme, dark: bool) -> None:
        """Update the Settings window in place for a new theme, brightness or
        drafting palette without destroying or recreating the window."""
        self.set_frame_palette(p)
        set_ink(self._theme_heading, p["heading"])
        self._theme_heading.setFont(heading_font(HEADING, p))
        set_ink(self._theme_blurb, p["label"])
        self.themes.row.p = p
        if self.dark != dark:
            self.dark = dark
            model, at = _theme_model(theme, dark)
            with QSignalBlocker(self.themes):
                self.themes.setModel(model)
                self.themes.setCurrentIndex(at)
        elif self.chosen() != theme.name:
            at = self.themes.findData(theme.name, NAME_ROLE)
            if at >= 0:
                with QSignalBlocker(self.themes):
                    self.themes.setCurrentIndex(at)
        self.brightness.set_palette(p, dark)
        self.sound_and_motion.set_palette(p)
        self.cautions.set_palette(p)
        self.themes.update()
        self.resize(self.width(), self.sizeHint().height())
        self.update()

    def _unsaved(self, title: str, error: OSError) -> None:
        # start-up: load the notice only on a settings write failure.
        from .notice import Notice, reason

        why = reason(error, paths.settings_file())
        Notice(title, why, self.p, self).exec()

    def _picked(self, at: int) -> None:
        name = self.themes.itemData(at, NAME_ROLE)
        if isinstance(name, str):
            self.choose(name, self.brightness.chosen_dark())

    def _flipped(self, dark: bool) -> None:
        name = self.chosen()
        if name is not None:
            self.choose(name, dark)


def open_settings_window(
    current: SettingsWindow | None,
    p: Palette,
    theme: Theme,
    dark: bool,
    choose: Callable[[str, bool], None],
    parent: QWidget,
    *,
    activate: bool = True,
) -> SettingsWindow:
    """Bring `current` forward if still open, or open a new SettingsWindow,
    which takes the keyboard only if `activate`."""
    if current is not None and shiboken6.isValid(current) and current.isVisible():
        current.raise_()
        current.activateWindow()
        return current
    shown = SettingsWindow(p, theme, choose, parent, dark=dark)
    shown.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, not activate)
    shown.show()
    if activate:
        shown.raise_()
        shown.activateWindow()
    return shown
