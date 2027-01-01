"""The buttons over a list for what may be done there: with none of its entries
in particular, and with the one chosen in it."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from functools import partial

from PySide6.QtCore import QEvent, QModelIndex, QObject, QPoint, Qt, QTimer
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QHBoxLayout,
    QMenu,
    QPushButton,
    QSpinBox,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from ..artwork import Concept
from ..port import Act, Entry, SectionView
from .cards import edit_button
from .picks import Picks
from .places import at, typing_in_a_field
from .plain_text import set_plain_tooltip
from .sections import section
from .style.tokens import S
from .themes import Palette
from .widgets.ledgers import KEY, mark_key
from .widgets.switches import StateSwitch

#: The icon of a button, by its label or the first word of it.
_ICONS: Mapping[str, Concept] = {
    "Add": "add",
    "Advance": "hourglass",
    "Advance Here": "calendar",
    "Delete": "delete",
    "Export Pack": "export",
    "Give": "give",
    "Import Events": "import",
    "Import Folder": "import",
    "Import Pack": "import",
    "Issue Invite": "players",
    "Move to Source": "open",
    "New": "add",
    "Remove": "delete",
    "Reset": "hourglass",
    "Reveal": "open",
    "Roll": "d10",
    "Set Date": "calendar",
    "Suggest Events": "import",
    "Undo Advance": "hourglass",
    "Hide": "secrets",
}


def act_button(
    label: str,
    p: Palette,
    on_click: Callable[[], object],
    section: str,
    in_full: str = "",
    icon: Concept | None = None,
) -> QPushButton:
    """`in_full` is what a screen reader says in place of `label`."""
    icon = icon or _ICONS.get(label) or _ICONS.get(label.split()[0], "edit")
    button = at(edit_button(label, p, on_click, icon), section, in_full or label)
    if in_full:
        button.setAccessibleName(in_full)
    return button


def act_switch(
    act: Act | None,
    state: str,
    tones: Mapping[str, str],
    p: Palette,
    ask: Callable[[Act], object],
) -> StateSwitch:
    """A switch at `state`, one of the stops `tones` names, that `act` moves
    to the other; read only with no `act`."""

    def pick(_stop: str) -> None:
        if act is not None:
            ask(act)

    return StateSwitch([*tones], state, tones, p, None if act is None else pick)


def table_section(
    listed: SectionView,
    p: Palette,
    picks: Picks,
    ask: Callable[[Act], object],
    *shown: QWidget,
    title: str = "",
) -> QWidget:
    """A section of a page: its heading, in place of which `title` may be
    said, with the buttons for what may be done there, over what is `shown`
    of it."""
    buttons = list_buttons(listed, p, picks, ask, listed.entry_acts)
    return section(title or listed.title, p, *shown, buttons=buttons)


def list_buttons(
    listed: SectionView,
    p: Palette,
    picks: Picks,
    ask: Callable[[Act], object],
    labels: tuple[str, ...] = (),
    within: QWidget | None = None,
) -> list[QPushButton]:
    """A button for each act of `listed`, then one for each label its entries'
    own acts have, which waits for one of them to be chosen, then one for each
    of its `then`. `within` is what the buttons are put in, if those that wait
    are to be hidden until then, and `labels` are those of buttons to have
    though no entry has such an act."""
    buttons = [
        act_button(act.label, p, partial(ask, act), listed.key, act.in_full)
        for act in listed.acts
    ]
    named = names_of(listed.entries)
    then = {act.label for act in listed.then}
    own = (act.label for entry in listed.entries for act in entry.acts)
    for label in dict.fromkeys((*labels, *own)):
        if label not in then:
            acts = acts_called(label, listed.entries)
            buttons.append(
                waiting_button(label, acts, named, p, picks, ask, listed.key, within)
            )
    buttons += [_starting(act, listed, p, picks, ask) for act in listed.then]
    return buttons


def acts_called(label: str, entries: Sequence[Entry]) -> dict[str, Act]:
    """The act of that label each entry has, by its key."""
    return {
        entry.key: act for entry in entries for act in entry.acts if act.label == label
    }


def names_of(entries: Sequence[Entry]) -> dict[str, str]:
    """What each entry is called alone, by its key."""
    return {each.key: each.alone or each.cells[0] for each in entries}


def _starting(
    first: Act,
    listed: SectionView,
    p: Palette,
    picks: Picks,
    ask: Callable[[Act], object],
) -> QPushButton:
    """A button for `first`, or for what the chosen entry has in its place."""
    acts, chosen = acts_called(first.label, listed.entries), ""

    def press() -> None:
        ask(acts.get(chosen, first))

    def choose(key: str) -> None:
        nonlocal chosen
        chosen = key

    picks.listed(listed.key, choose)
    return act_button(first.label, p, press, listed.key, first.in_full)


def waiting_button[Does](
    label: str,
    acts: Mapping[str, Does],
    named: Mapping[str, str],
    p: Palette,
    picks: Picks,
    ask: Callable[[Does], object],
    section: str,
    within: QWidget | None = None,
    also: Sequence[str] = (),
) -> QPushButton:
    """A button that waits for an entry of `section`, or of a section it goes
    for `also`, to be chosen, then asks what `acts` has for it. `named` is what
    each entry is called."""
    chosen = ""

    def press() -> None:
        ask(acts[chosen])

    def choose(key: str) -> None:
        nonlocal chosen
        chosen = key
        button.setEnabled(key in acts)
        why = f"Not for {named[key]}." if key in named else "Choose a row first."
        set_plain_tooltip(button, "" if key in acts else why)
        if within is not None:
            button.setVisible(key in named)

    button = act_button(label, p, press, section)
    # One shown while it is in nothing would be a window of its own.
    button.setParent(within)
    choose("")
    for each in (section, *also):
        picks.listed(each, choose)
    return button


def under_table(
    view: QTableView, adds: Sequence[tuple[str, Callable[[], object]]], step: str
) -> QWidget:
    """A table with the buttons that add to it under it, plain as a dialog's."""
    box = QWidget()
    column = QVBoxLayout(box)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(S)
    column.addWidget(view)
    if adds:
        adding = QHBoxLayout()
        for words, on_click in adds:
            button = at(QPushButton(words), step, words)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(partial(_run, on_click))
            adding.addWidget(button)
        adding.addStretch(1)
        column.addLayout(adding)
    return box


def _run(on_click: Callable[[], object], _checked: bool = False) -> None:
    on_click()


def build_row_menu(
    parent: QWidget,
    own: Sequence[Act],
    add_acts: Sequence[tuple[str, Callable[[], object]]],
    ask: Callable[[Act], object],
) -> QMenu | None:
    """Build a row context menu from the row's own `Act`s in port order, then
    a separator when both sides are non-empty, then the table's Add acts.
    Returns None when neither side has any action."""
    if not own and not add_acts:
        return None
    menu = QMenu(parent)
    menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    for act in own:
        action = menu.addAction(act.label)
        action.triggered.connect(partial(_run_act, ask, act))
    if own and add_acts:
        menu.addSeparator()
    for label, callback in add_acts:
        action = menu.addAction(label)
        action.triggered.connect(partial(_run_callback, callback))
    return menu


def _run_act(ask: Callable[[Act], object], act: Act, _checked: bool = False) -> None:
    ask(act)


def _run_callback(callback: Callable[[], object], _checked: bool = False) -> None:
    callback()


def asks_for_menu(event: QKeyEvent) -> bool:
    return event.key() == Qt.Key.Key_Menu or (
        event.key() == Qt.Key.Key_F10
        and bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
    )


def delete_asked(event: QKeyEvent, own: Sequence[Act]) -> Act | None:
    """The act of `own` that `event` asks for, if it is the `Delete` key
    pressed outside a text or number field."""
    if (
        event.key() != Qt.Key.Key_Delete
        or event.modifiers() != Qt.KeyboardModifier.NoModifier
        or typing_in_a_field()
    ):
        return None
    return next((act for act in own if act.intent == "take_off"), None)


class _RowActions(QObject):
    """Row context menu (right-click, Menu, Shift+F10) and Delete key on a
    table or tree, driven by each row's `Act`s and the table's Add acts."""

    def __init__(
        self,
        view: QAbstractItemView,
        row_acts: Mapping[str, Sequence[Act]],
        add_acts: Sequence[tuple[str, Callable[[], object]]],
        ask: Callable[[Act], object],
        choose: Callable[[str], None],
        boxes: Mapping[str, QSpinBox | QComboBox],
    ) -> None:
        super().__init__(view)
        self._view = view
        self._row_acts = row_acts
        self._add_acts = tuple(add_acts)
        self._ask = ask
        self._choose = choose
        view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        view.customContextMenuRequested.connect(self._on_table_menu)
        view.installEventFilter(self)
        self._picks = [box for box in boxes.values() if isinstance(box, QComboBox)]
        for pick in self._picks:
            pick.installEventFilter(self)
        for key, box in boxes.items():
            typed = [box.lineEdit()] if isinstance(box, QSpinBox) else []
            for widget in (box, *typed):
                widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                widget.customContextMenuRequested.connect(
                    partial(self._on_widget_menu, key, widget)
                )

    def _selected_index(self) -> QModelIndex:
        index = self._view.currentIndex()
        if not index.isValid() or not self._view.selectionModel().isSelected(index):
            return QModelIndex()
        return index

    def _current_key(self) -> str:
        index = self._selected_index()
        if not index.isValid():
            return ""
        return str(index.siblingAtColumn(0).data(KEY) or "")

    def _popup(self, key: str, global_pos: QPoint) -> None:
        own = self._row_acts.get(key, ())
        menu = build_row_menu(self._view, own, self._add_acts, self._ask)
        if menu is not None:
            menu.popup(global_pos)

    def _on_table_menu(self, pos: QPoint) -> None:
        index = self._view.indexAt(pos)
        if index.isValid():
            key = str(index.siblingAtColumn(0).data(KEY) or "")
            # A heading over rows is never chosen.
            if key:
                self._view.setCurrentIndex(index)
                self._choose(key)
            self._popup(key, self._view.viewport().mapToGlobal(pos))
            return
        self._open_for_current()

    def _on_widget_menu(self, key: str, widget: QWidget, pos: QPoint) -> None:
        mark_key(self._view, key)
        self._choose(key)
        self._popup(key, widget.mapToGlobal(pos))

    def _open_for_current(self) -> None:
        index = self._selected_index()
        if not index.isValid():
            return
        key = str(index.siblingAtColumn(0).data(KEY) or "")
        if key:
            self._choose(key)
        rect = self._view.visualRect(index)
        self._popup(key, self._view.viewport().mapToGlobal(rect.center()))

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if (
            not (watched is self._view or watched in self._picks)
            or not isinstance(event, QKeyEvent)
            or event.type() != QEvent.Type.KeyPress
        ):
            return super().eventFilter(watched, event)
        if asks_for_menu(event):
            self._open_for_current()
            return True
        delete = delete_asked(event, self._row_acts.get(self._current_key(), ()))
        if delete is not None:
            self._ask(delete)
            return True
        return super().eventFilter(watched, event)


class _WidgetActions(QObject):
    """The same menu and keys on a row that is a widget of its own, such as a
    card or a bar."""

    def __init__(
        self,
        widget: QWidget,
        own: Sequence[Act],
        adds: Sequence[tuple[str, Callable[[], object]]],
        ask: Callable[[Act], object],
        choose: Callable[[], None],
    ) -> None:
        super().__init__(widget)
        self._widget, self._own, self._adds = widget, tuple(own), tuple(adds)
        self._ask, self._choose = ask, choose
        widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        widget.customContextMenuRequested.connect(self._popup)
        widget.installEventFilter(self)

    def _popup(self, pos: QPoint) -> None:
        self._choose()
        menu = build_row_menu(self._widget, self._own, self._adds, self._ask)
        if menu is not None:
            menu.popup(self._widget.mapToGlobal(pos))

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if isinstance(event, QKeyEvent) and event.type() == QEvent.Type.KeyPress:
            if asks_for_menu(event):
                self._popup(self._widget.rect().center())
                return True
            delete = delete_asked(event, self._own)
            if delete is not None:
                self._choose()
                self._ask(delete)
                return True
        return super().eventFilter(watched, event)


def _adds(
    listed: SectionView, ask: Callable[[Act], object]
) -> list[tuple[str, Callable[[], object]]]:
    return [(act.label, partial(ask, act)) for act in listed.acts]


def wire_listed_view(
    view: QAbstractItemView,
    listed: SectionView,
    picks: Picks,
    ask: Callable[[Act], object],
) -> None:
    """`wire_row_actions` for a table or tree that lists `listed`."""
    wire_row_actions(
        view,
        {entry.key: entry.acts for entry in listed.entries},
        _adds(listed, ask),
        ask,
        picks.chooser(listed.key),
    )


def wire_listed_widgets(
    widgets: Mapping[str, QWidget],
    listed: SectionView,
    picks: Picks,
    ask: Callable[[Act], object],
) -> None:
    """The row menu and `Delete` key on each of `widgets`, by the key of the
    entry of `listed` it shows."""
    adds, choose = _adds(listed, ask), picks.chooser(listed.key)
    for entry in listed.entries:
        widget = widgets[entry.key]
        _WidgetActions(widget, entry.acts, adds, ask, partial(choose, entry.key))


def wire_widget(
    widget: QWidget,
    own: Sequence[Act],
    adds: Sequence[tuple[str, Callable[[], object]]],
    ask: Callable[[Act], object],
) -> None:
    """That menu and key on a widget that stands for one thing alone, which is
    on show already."""
    _WidgetActions(widget, own, adds, ask, lambda: None)


def wire_row_actions(
    view: QAbstractItemView,
    row_acts: Mapping[str, Sequence[Act]],
    add_acts: Sequence[tuple[str, Callable[[], object]]],
    ask: Callable[[Act], object],
    choose: Callable[[str], None],
    *,
    boxes: Mapping[str, QSpinBox | QComboBox] | None = None,
) -> None:
    """Install row context menu (right-click, Menu, Shift+F10) and Delete key
    on `view`, plus right-click row menu on any `boxes` in its
    rows, by the row's key."""
    _RowActions(view, row_acts, add_acts, ask, choose, boxes or {})


class ReleaseWatcher(QObject):
    """Fires a callback once the active mouse press releases, so a `FocusOut`
    mid-click never replaces the pressed control before click delivery."""

    def __init__(self, parent: QObject, on_release: Callable[[], None]) -> None:
        super().__init__(parent)
        self._on_release = on_release
        self._installed = False

    def arm(self) -> None:
        if self._installed:
            return
        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.installEventFilter(self)
            self._installed = True

    def disarm(self) -> None:
        if not self._installed:
            return
        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.removeEventFilter(self)
        self._installed = False

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.MouseButtonRelease:
            self.disarm()
            QTimer.singleShot(0, self._on_release)
        return False
