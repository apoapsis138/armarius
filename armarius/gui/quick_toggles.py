"""The switches of what is so of a character or isn't: each in the form that
changes them all, with a tick for showing it on their sheet too, and the few
ticked on the sheet itself.

Which are ticked is kept with this computer's own settings, never in a saga.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from functools import partial

from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QWidget

from .. import paths, settings
from ..port import Act, Entry, Question, SectionView
from .form_fields import Field, Said
from .plain_text import set_plain_tooltip
from .style.pieces import serif, set_ink, text
from .style.tokens import LABEL, VALUE, L, S
from .themes import Palette
from .widgets.switches import StateSwitch

#: How many a sheet has room for.
MOST = 3
QUICK_HINT = "Up to three Quick toggles show on the card."
_ON, _OFF = "On", "Off"
_TONES = {_OFF: "label", _ON: "text-success"}


class QuickTick(QCheckBox):
    """Whether the switch of that name shows on the sheet."""

    def __init__(self, toggle: str, name: str) -> None:
        super().__init__()
        self.names = toggle
        #: What keeps them to as many as a sheet has room for, once it is placed.
        self.limit: Callable[[], None] | None = None
        self.toggled.connect(self._ticked)
        self.setAccessibleName(f"Quick: {name}")

    def _ticked(self) -> None:
        if self.limit is not None:
            self.limit()


class ToggleSwitch(QWidget):
    """A switch with its state in words after it, or why it can't be switched.
    With no `on_pick` it is only read."""

    def __init__(
        self, name: str, state: str, p: Palette, on_pick: Callable[[str], None] | None
    ) -> None:
        super().__init__()
        self.p, self.name = p, name
        #: Its tick in the form, which goes in a column of its own.
        self.quick: QuickTick | None = None
        self.switch = StateSwitch([_OFF, _ON], state, _TONES, p, on_pick)
        set_plain_tooltip(self.switch, "")
        self.word = text(state, p["foreground"], serif(VALUE))
        self.switch.beside(self.word)
        self.setFocusProxy(self.switch)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(S)
        row.addWidget(self.switch)
        row.addWidget(self.word, 1)
        self.stand(state)

    def stand(self, state: str, why_not: str = "") -> None:
        """Be at `state`, greyed out if there is a reason it can't be changed."""
        self.switch.state = state
        self.switch.setEnabled(not why_not)
        self.switch.setAccessibleName(f"{self.name}: {state}")
        self.switch.setAccessibleDescription(why_not)
        self.switch.update()
        self.word.setText(why_not or state)
        self.word.setFont(serif(VALUE, italic=bool(why_not)))
        set_ink(self.word, self.p["label" if why_not else "foreground"])

    def stops(self) -> list[QWidget]:
        """What Tab goes to in it, in order."""
        return [self.switch, *([self.quick] if self.quick else [])]


def switch_field(question: Question, said: Said, p: Palette) -> Field:
    """What answers a yes or no that may be shown away from its form."""

    def pick(state: str) -> None:
        toggle.stand(state)
        said(state == _ON)

    def show(now: Question) -> None:
        toggle.stand(_ON if now.now else _OFF, now.fixed)

    toggle = ToggleSwitch(question.of, _OFF, p, pick)
    toggle.quick = QuickTick(question.quick, question.of)
    return Field(toggle, show)


def tick_chosen(ticks: Sequence[QuickTick]) -> None:
    """Tick the ones a sheet shows, but for those placed before, which stand as
    they were left, and let no more be ticked than it has room for."""
    shown = _shown([each.names for each in ticks])

    def limit() -> None:
        full = sum(each.isChecked() for each in ticks) >= MOST
        for each in ticks:
            each.setEnabled(each.isChecked() or not full)

    for each in ticks:
        if each.limit is None:
            full = sum(other.isChecked() for other in ticks) >= MOST
            each.setChecked(each.names in shown and not full)
        each.limit = limit
    limit()


def ticked(box: QWidget) -> dict[str, bool]:
    """Whether each one `box` offers is ticked, by what it names."""
    return {each.names: each.isChecked() for each in box.findChildren(QuickTick)}


def keep_ticked(ticks: Mapping[str, bool], tell: Callable[[str, str], None]) -> bool:
    """Keep those ticked, and what is chosen that `ticks` doesn't offer; whether
    that changes anything. `tell` is told if it can't be kept."""
    before = settings.quick_toggles()
    stays = [each for each in before if ticks.get(each, True)]
    chosen = [*stays, *(each for each, on in ticks.items() if on and each not in stays)]
    if chosen == [*before]:
        return False
    try:
        settings.keep_quick_toggles(chosen)
    except OSError as error:
        # start-up: load the notice only on a settings write failure.
        from .notice import reason

        tell("This Choice Wasn't Saved", reason(error, paths.settings_file()))
    return True


def _shown(offered: Sequence[str]) -> list[str]:
    """Those chosen of the ones `offered`, as many as a sheet shows."""
    return [each for each in settings.quick_toggles() if each in offered][:MOST]


def toggle_row(
    listed: SectionView, p: Palette, ask: Callable[[Act], object]
) -> QWidget | None:
    """The switches chosen for the sheet, side by side; None with none."""
    by_key = {entry.key: entry for entry in listed.entries}
    chosen = _shown([*by_key])
    if not chosen:
        return None
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(S)
    for key in chosen:
        name = by_key[key].cells[0]
        row.addWidget(text(name, p["label"], serif(LABEL, caps=True)))
        row.addWidget(_on_sheet(by_key[key], p, ask))
        row.addSpacing(L)
    row.addStretch(1)
    return box


def _on_sheet(entry: Entry, p: Palette, ask: Callable[[Act], object]) -> ToggleSwitch:
    name, state = entry.cells
    act = entry.acts[0] if entry.acts else None
    pick = None if act is None else partial(_ask_it, act, ask)
    toggle = ToggleSwitch(name, state, p, pick)
    if act is not None:
        toggle.stand(state, act.why_not)
    return toggle


def _ask_it(act: Act, ask: Callable[[Act], object], _state: str) -> None:
    ask(act)
