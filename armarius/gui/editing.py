"""A section on the desktop: its heading (`section`, the one builder of
every section's), the line it shows while empty (`empty_line`, from
actions.EMPTY_WORDS), its Add, Edit and Delete buttons, and which row Edit
and Delete act on.

The buttons run a commands.SectionOps' steps through the window. The row
is the one last clicked in the section (a `Chooser`); with none clicked
yet, the only row there is. Edit and Delete stay greyed out until there
is a row to act on.

Every step (a form, a list to choose from, a question) opens as a window
over the page, one after another when a button asks several things.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Sequence
from dataclasses import replace
from functools import partial
from typing import Protocol

from PySide6.QtCore import QModelIndex, QSortFilterProxyModel, Qt, SignalInstance
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import actions, giving, seat, viewing
from ..commands import Act, Command, Go, SectionOps
from ..forms import go_to
from ..models import Saga
from ..references import Ref
from .cards import ClickableCard, edit_button
from .style.ornaments import FleuronRule
from .style.pieces import chapter_title, serif, text
from .style.tokens import HINT, XS, S
from .themes import Palette
from .widgets.buttons import set_anchor

Run = Callable[[Command], None]


class RunRedrawn(Protocol):
    """A page's Run that can also hand `redrawn` the page drawn again
    once the steps are saved (MainWindow.run), to carry on there."""

    def __call__(
        self, command: Command, /, *, redrawn: Callable[[QWidget], None] | None = None
    ) -> None: ...


def run_nothing(
    _command: Command, /, *, redrawn: Callable[[QWidget], None] | None = None
) -> None:
    """A page's run with no window to run it (a page built alone)."""


#: A further button acting on the chosen row: its words, its icon's
#: concept, its first step (for the row) and whether it can act on the
#: row (Instill an Effect only on a device with room for one). That last
#: may give a reason instead of False: the row is one the verb is for, but
#: not now, so the button stays in sight, greyed, saying why.
RowVerb = tuple[str, str, Callable[[int], Command], Callable[[int], bool | str]]


def follower(run: Run) -> Callable[[Ref], None]:
    """What a link to a record does: open it, through the window's steps
    (a commands.Go)."""
    return lambda found: run(Act(lambda: Go(found)))


def open_verb(record_of: Callable[[int], object | None]) -> RowVerb:
    """Open: the record the chosen row names (`record_of(row)`, None for a
    row naming none), offered while it has a page the reader may open."""
    return (
        "Open",
        "open",
        lambda row: go_to.open_record(record_of(row)),
        lambda row: go_to.openable(record_of(row)),
    )


def record_at(
    records: Callable[[], Sequence[object]],
) -> Callable[[int], object | None]:
    """The record a row keyed by its place in `records()` names (None past
    its end: one gone since the table was drawn), for open_verb."""

    def record_of(row: int) -> object | None:
        found = records()
        return found[row] if 0 <= row < len(found) else None

    return record_of


def opener(
    run: Run, record_of: Callable[[int], object | None]
) -> Callable[[int], None]:
    """What a double-click on a row does: open the record it names, as
    open_verb's Open does; nothing for a row naming none."""

    def open_row(row: int) -> None:
        record = record_of(row)
        if go_to.openable(record):
            run(go_to.open_record(record))

    return open_row


def opening(
    run: Run,
    record_of: Callable[[int], object | None] | None,
    more: Sequence[RowVerb] = (),
) -> tuple[list[RowVerb], Callable[[int], None] | None]:
    """A list's Open, when its rows name records (`record_of`, None for a
    list whose rows name none): its row verbs, Open first, then `more`;
    and what a double-click on a row does (opener), None when nothing."""
    if record_of is None:
        return list(more), None
    return [open_verb(record_of), *more], opener(run, record_of)


def give_verb(
    saga: Saga,
    kind: str,
    shown: giving.Holder | None,
    things: Callable[[], Sequence[object]],
) -> RowVerb:
    """Give: the chosen row's thing (row `i` is `things()[i]`, of
    giving's `kind`) to another record, offered while it can be given.
    `shown` is the record whose page lists it (None on a store's page,
    where a book or device is given from whoever holds it, or nobody)."""

    def gift(row: int) -> giving.Gift | None:
        listed = things()
        return (
            giving.gift(saga, kind, shown, listed[row]) if row < len(listed) else None
        )

    def can(row: int) -> bool:
        found = gift(row)
        return (
            viewing.offers("give")
            and found is not None
            and giving.blocked(saga, *found) is None
        )

    return ("Give", "give", lambda row: giving.give_gift(saga, gift(row)), can)


class Chooser:
    """The row of a section that Edit and Delete act on."""

    def __init__(self) -> None:
        self.index: int | None = None
        self.listeners: list[Callable[[int | None], None]] = []

    def choose(self, index: int | None) -> None:
        self.index = index
        for listener in self.listeners:
            listener(index)

    def row(self, count: int) -> int | None:
        """The chosen row, or the only one there is; None with nothing to
        act on."""
        if self.index is not None and self.index < count:
            return self.index
        return 0 if count == 1 else None


def verb_buttons(
    ops: SectionOps,
    chooser: Chooser,
    run: Run,
    p: Palette,
    *,
    nouns: tuple[str, str, str] = ("Add", "Edit", "Delete"),
    more: Sequence[RowVerb] = (),
    part: str = "",
) -> list[QPushButton]:
    """The section's buttons, for character_sheet.section(buttons=...):
    none on a page whoever sits here may not change (seat.read_only, asked
    for the section `part`).
    one per verb `ops` has, named `nouns` (Add, Edit, Delete), then the
    `more` that act on the chosen row. A verb with no row it could act on
    (an empty list, or Give with nobody to take any of it) isn't shown;
    one whose row isn't chosen yet is greyed out, unless `ops.unchosen`
    names the row to act on then."""
    add, edit, remove = nouns
    buttons: list[QPushButton] = []

    def chosen(count: int) -> int | None:
        row = chooser.row(count)
        if row is None and ops.unchosen is not None and count:
            return min(ops.unchosen(), count - 1)
        return row

    if seat.read_only(part):
        return buttons
    if ops.add is not None:
        start = ops.add
        buttons.append(
            set_anchor(edit_button(add, p, lambda: run(start()), "add"), ops.anchor)
        )
    per_row: list[tuple[QPushButton, Callable[[int], bool | str]]] = []
    verbs: list[RowVerb] = [
        (words, concept, step, lambda _row: True)
        for words, concept, step in (
            (edit, "edit", ops.edit),
            (remove, "delete", ops.remove),
        )
        if step is not None
    ]
    for words, concept, step, allowed in [*verbs, *more]:

        def act(step: Callable[[int], Command] = step) -> None:
            row = chosen(len(ops.rows()))
            if row is not None:
                run(step(row))

        button = edit_button(words, p, act, concept)
        per_row.append((button, allowed))
        buttons.append(button)

    def refresh(_index: int | None = None) -> None:
        rows = ops.rows()
        row = chosen(len(rows))
        for button, allowed in per_row:
            verb = button.text().strip()
            # Nothing listed it could act on: not offered at all (a filter
            # that empties the list hides it until the filter changes).
            if not any(allowed(index) for index in range(len(rows))):
                button.setEnabled(False)
                button.hide()
                continue
            if button.isHidden() and button.parentWidget() is not None:
                button.show()
            can = allowed(row) if row is not None else False
            if row is None:
                button.setEnabled(False)
                button.setToolTip("Choose a row first.")
            elif not can:
                button.setEnabled(False)
                button.setToolTip(f"Not for {rows[row]}.")
            elif isinstance(can, str):
                button.setEnabled(False)
                button.setToolTip(can)
            else:
                button.setEnabled(True)
                button.setToolTip(f"{verb} {rows[row]}")

    chooser.listeners.append(refresh)
    refresh()
    return buttons


def empty_line(
    ops: SectionOps, p: Palette, *, part: str = "", otherwise: str = "None yet."
) -> QLabel:
    """What an empty section shows in place of its rows: what it holds and
    the button that adds the first ("No Clauses yet: Add adds the
    first.", actions.empty_sentence), naming no button where none is on
    offer (no Add, or a page whoever sits here may not change). In the
    hint role: italic Garamond. `otherwise` for a section the table has
    no words for (one whose Add is an action, not a row)."""
    if ops.section not in actions.EMPTY_WORDS:
        return hint_line(otherwise, p)
    return empty_list(ops.section, ops.add is not None and not seat.read_only(part), p)


def empty_list(section_id: str, adds: bool, p: Palette) -> QLabel:
    """What the empty list `section_id` (in actions.EMPTY_WORDS) shows,
    naming the button that adds the first when `adds` (one is on offer)."""
    button = actions.EMPTY_WORDS[section_id].button if adds else ""
    return hint_line(actions.empty_sentence(section_id, button), p)


def hint_line(words: str, p: Palette) -> QLabel:
    """`words` in the hint role (italic Garamond), as an empty section's
    line is drawn."""
    return text(words, p["label"], serif(HINT, italic=True), wrap=True)


def choose_cards(
    cards: Sequence[ClickableCard],
    chooser: Chooser,
    shown: SignalInstance | None = None,
    rows: Sequence[int] | None = None,
) -> None:
    """Clicking a card chooses its row (as well as what it did), and the
    chosen card is outlined. Card i is row i, or `rows[i]` for cards shown
    in another order than their rows. Given `shown` (the page's
    Inspector.shown), the chosen card lets go of its outline once the
    inspector shows something else (another section's row, a
    Characteristic)."""
    showing = False
    indexes = list(range(len(cards))) if rows is None else list(rows)

    for index, card in zip(indexes, cards, strict=True):
        before = card.clicked

        def clicked(index: int = index, before: Callable[[], None] = before) -> None:
            nonlocal showing
            chooser.choose(index)
            showing = True
            try:
                before()
            finally:
                showing = False

        card.clicked = clicked

    def outline(chosen: int | None) -> None:
        for index, card in zip(indexes, cards, strict=True):
            card.set_chosen(index == chosen)

    if cards:
        chooser.listeners.append(outline)
        # Cards drawn again (a filter changed) leave the chooser: it
        # would outline cards gone.
        cards[0].destroyed.connect(partial(_stop_listening, chooser, outline))

    def let_go() -> None:
        if not showing and chooser.index is not None:
            chooser.choose(None)

    if shown is not None and cards:
        shown.connect(let_go)
        # The cards may go while the inspector stays (a chapter drawn
        # again): it lets go of them then.
        cards[0].destroyed.connect(partial(_disconnect, shown, let_go))


def _stop_listening(chooser: Chooser, listener: Callable[[int | None], None]) -> None:
    with contextlib.suppress(ValueError):
        chooser.listeners.remove(listener)


def listed_ops(ops: SectionOps, listed: Callable[[], Sequence[int]]) -> SectionOps:
    """`ops` over the rows a filter lets through (Adapter): row i is the
    whole list's `listed()[i]`, so Edit and Delete act on the row clicked
    among those listed, and on none the filter hides."""

    def whole(step: Callable[[int], Command] | None) -> Callable[[int], Command] | None:
        return None if step is None else lambda row: step(listed()[row])

    return replace(
        ops,
        rows=lambda: [ops.rows()[index] for index in listed()],
        edit=whole(ops.edit),
        remove=whole(ops.remove),
    )


def _disconnect(signal: SignalInstance, slot: Callable[[], None]) -> None:
    """Let go of `slot`, unless `signal`'s object (or the link) is gone
    already."""
    with contextlib.suppress(RuntimeError, TypeError):
        signal.disconnect(slot)


def choose_rows(
    view: QAbstractItemView,
    chooser: Chooser,
    to_row: Callable[[int], int | None] | None = None,
) -> None:
    """Choosing a row of a table or list view chooses it for the section;
    `to_row` maps the view's row to the section's (a sorted proxy's
    source row, or None for a heading row). A view with a
    QSortFilterProxyModel is mapped through it."""
    model = view.model()

    def current(index: QModelIndex, _previous: QModelIndex) -> None:
        if not index.isValid():
            chooser.choose(None)
            return
        row = index.row()
        if isinstance(model, QSortFilterProxyModel):
            row = model.mapToSource(index).row()
        chooser.choose(to_row(row) if to_row is not None else row)

    selection = view.selectionModel()
    if selection is not None:
        selection.currentChanged.connect(current)


class Section(QWidget):
    """A titled part of a chapter (section): its title row, then its
    body."""

    def __init__(self, title: str = "") -> None:
        super().__init__()
        #: The title its heading shows.
        self.title = title
        self.column = QVBoxLayout(self)
        # Room above the title, so it sits apart from the section above.
        self.column.setContentsMargins(0, S, 0, 0)
        self.column.setSpacing(S)


#: How many buttons sit beside a section's title, and how wide they and
#: each row under it may be: a chapter at its narrowest, beside the
#: inspector in a 1280-wide window, is about 720 pixels.
SIDE_BUTTONS = 6
SIDE_WIDTH = 440
ROW_WIDTH = 680


def _button_rows(controls: list[QWidget], shown: set[int]) -> list[list[QWidget]]:
    """`controls` in rows: the first beside the title (at most SIDE_BUTTONS
    of those shown, SIDE_WIDTH wide), the rest under it, each ROW_WIDTH
    wide, so a chapter never scrolls sideways. A hidden control keeps its
    place and takes no room."""
    rows: list[list[QWidget]] = [[]]
    count = width = 0
    for control in controls:
        if id(control) in shown:
            size = control.sizeHint().width()
            limit = SIDE_WIDTH if len(rows) == 1 else ROW_WIDTH
            full = len(rows) == 1 and count == SIDE_BUTTONS
            if count and (full or width + size > limit):
                rows.append([])
                count = width = 0
            count += 1
            width += size
        rows[-1].append(control)
    return rows


def section(
    title: str,
    p: Palette,
    *widgets: QWidget,
    edits: dict[str, Callable[[], None]] | None = None,
    buttons: Sequence[QWidget] = (),
    own_row: Sequence[QWidget] = (),
    emblem: QWidget | None = None,
    part: str = "",
) -> Section:
    """A titled part of a chapter, the one builder of every section's
    heading; `edits` (label -> what clicking it
    does) and `buttons` sit beside the title, and their steps open as
    windows over the page. Past SIDE_BUTTONS of them, the
    rest go on a row of their own under the title, so a narrow window
    never scrolls sideways; `own_row` goes on a row of its own after
    those, whatever room is left. `emblem` (a season's medallion) goes
    before the title, and the buttons then stay level with the title's
    words."""
    box = Section(title)
    column = box.column
    if seat.read_only(part):
        edits, buttons, own_row = None, (), ()
    controls = [
        edit_button(words, p, on_click) for words, on_click in (edits or {}).items()
    ] + list(buttons)
    if controls or own_row:
        # The buttons sit on the title's own line, above its rule, so they
        # read as the section's and not the one above.
        # Count only the buttons on offer (verb_buttons hides those with
        # nothing to act on).
        shown = [
            c
            for c in controls
            if not (
                c.testAttribute(Qt.WidgetAttribute.WA_WState_ExplicitShowHide)
                and c.isHidden()
            )
        ]
        rows = _button_rows(controls, set(map(id, shown)))
        beside, under = rows[0], rows[1:] + ([list(own_row)] if own_row else [])
        head = QVBoxLayout()
        head.setSpacing(XS)
        row = QHBoxLayout()
        row.setSpacing(XS)
        row.addWidget(chapter_title(title, p, rule=False, emblem=emblem), 1)
        level = (
            Qt.AlignmentFlag.AlignBottom
            if emblem is None
            else Qt.AlignmentFlag.AlignVCenter
        )
        for control in beside:
            row.addWidget(control, 0, level)
        head.addLayout(row)
        for line in under:
            more = QHBoxLayout()
            more.setSpacing(XS)
            more.addStretch(1)
            for control in line:
                more.addWidget(control)
            head.addLayout(more)
        head.addWidget(FleuronRule(p))
        column.addLayout(head)
    else:
        column.addWidget(chapter_title(title, p, emblem=emblem))
    for widget in widgets:
        column.addWidget(widget)
    return box
