"""The saga page's Saga Settings chapter: saga details, medallion style,
Content in Play with local Saved Saga Settings, and the five Definitive Edition
optional rules.

Every setting, heading, sample list, option label and action availability comes
from `port/saga_settings.py`; this module binds them to Qt widgets, local
settings confirmation boxes and `Picks` for the Inspector.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import date
from functools import partial
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from .. import artwork, paths
from ..commands import Applied, NeedsConfirmation, Refused
from ..port import (
    MEDALLIONS_KEY,
    NOTHING_SAVED,
    OUT_OF_DATE,
    SAVED_SETTINGS_KEY,
    SAVED_TITLE,
    SETTINGS_SECTION,
    Act,
    ClearSettingsPlan,
    Entry,
    FormRequest,
    LoadSettingsPlan,
    LocalActionKey,
    LocalActionView,
    SagaSettingsView,
    SavedSettingsView,
    SaveSettingsPlan,
    SettingView,
    clear_settings_form,
    load_settings_form,
    save_settings_form,
)
from ..records import Season
from ..settings import (
    SavedSagaSettings,
    clear_saga_settings,
    save_saga_settings,
    saved_saga_settings,
)
from .cards import ClickableCard, edit_button
from .form_window import FormWindow
from .medallions import Medallion
from .notice import reason
from .picks import Pick, Picks, Shown, mark_among
from .places import at
from .plain_text import set_plain_tooltip
from .sections import fact_grid
from .style.pieces import (
    CARDS_ACROSS,
    SETTING,
    card_grid,
    chapter_title,
    pill,
    scrolling_page,
    serif,
    text,
)
from .style.tokens import HEADING, HINT, LABEL, VALUE, XS, S
from .themes import Palette
from .widgets.layouts import FlowBlock
from .widgets.switches import StateSwitch

if TYPE_CHECKING:
    from .window import MainWindow

#: Two stops on `StateSwitch` show state by both knob position and track tone.
RULE_TONES: Final = {"Off": "dim", "On": "text-success"}
SAMPLE_RADIUS: Final = 20
#: UI hint kept in gui/ because `port/` names no desktop panes.
SEE_INSPECTOR: Final = "See Inspector for details"
_LOCAL_ICONS: Final[dict[LocalActionKey, artwork.Concept]] = {
    "save": "in_play",
    "load": "import",
    "clear": "delete",
}


class SettingsChapter:
    """Builds the Saga Settings chapter and supplies its Inspector entries."""

    def __init__(
        self,
        settings: SagaSettingsView,
        season: Season,
        year: int,
        p: Palette,
        ask: Callable[[Act], object],
        content_card: Callable[[], QWidget],
        *,
        save_settings: Callable[[], None] | None = None,
        load_settings: Callable[[SavedSagaSettings], None] | None = None,
        clear_settings: Callable[[SavedSagaSettings], None] | None = None,
    ) -> None:
        self.settings, self.year, self.p = settings, year, p
        self.season: Season = season
        self.ask, self.content_card = ask, content_card
        self.save_settings = save_settings
        self.load_settings = load_settings
        self.clear_settings = clear_settings
        self.picks: Picks | None = None
        self._rules = {
            item.key: item for group in settings.rule_groups for item in group.items
        }

    def bind(self, picks: Picks) -> None:
        self.picks = picks

    def entries(self) -> dict[Pick, Entry]:
        found: dict[Pick, Entry] = {
            Pick(SETTINGS_SECTION, self.settings.medallion.key): (
                self.settings.medallion.entry
            )
        }
        if self.settings.saved is not None:
            found[Pick(SETTINGS_SECTION, SAVED_SETTINGS_KEY)] = (
                self.settings.saved.entry
            )
        for item in self._rules.values():
            found[Pick(SETTINGS_SECTION, item.key)] = item.entry
        return found

    def shown(self) -> dict[str, Shown]:
        return {
            SETTINGS_SECTION: Shown(
                action=self._inspect_action,
                extra=self._inspect_extra,
            )
        }

    def page(self) -> QWidget:
        p, settings = self.p, self.settings
        cards: dict[str, ClickableCard] = {}

        details = fact_grid(settings.details, p, 3)
        edit_row = QWidget()
        along = QHBoxLayout(edit_row)
        along.setContentsMargins(0, 0, 0, 0)
        if (edit := settings.edit_saga) is not None:
            shown = edit_button(edit.label, p, partial(self.ask, edit), "edit")
            along.addWidget(at(shown, SETTINGS_SECTION, edit.label))
        along.addStretch(1)

        medallion_card = self._setting_card(settings.medallion)
        cards[settings.medallion.key] = medallion_card

        content_cards: list[QWidget] = [self.content_card()]
        if settings.saved is not None:
            saved_card = self._saved_card(settings.saved)
            cards[SAVED_SETTINGS_KEY] = saved_card
            content_cards.append(saved_card)

        rules = QWidget()
        column = QVBoxLayout(rules)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(S)
        column.addWidget(
            text(settings.rules_lead, p["label"], serif(VALUE, italic=True), wrap=True)
        )
        for group in settings.rule_groups:
            column.addWidget(
                text(group.heading, p["heading"], serif(HEADING, caps=True, bold=True))
            )
            group_cards = [self._setting_card(item) for item in group.items]
            for item, drawn in zip(group.items, group_cards, strict=True):
                cards[item.key] = drawn
            column.addWidget(card_grid(group_cards, CARDS_ACROSS))

        if self.picks is not None:
            self.picks.listed(SETTINGS_SECTION, mark_among(cards))

        return scrolling_page(
            p,
            chapter_title(settings.details_heading, p),
            details,
            edit_row,
            chapter_title(settings.seasons_heading, p),
            card_grid([medallion_card], CARDS_ACROSS),
            chapter_title(settings.content_heading, p),
            card_grid(content_cards, 2),
            chapter_title(settings.rules_heading, p),
            rules,
        )

    def _choose(self, key: str) -> None:
        if self.picks is not None:
            self.picks.choose(SETTINGS_SECTION, key)

    def _change(self, item: SettingView) -> None:
        self._choose(item.key)
        if item.act is not None:
            self.ask(item.act)

    def _dropdown(
        self, item: SettingView, *, place: str = SETTINGS_SECTION
    ) -> QPushButton:
        chosen = pill(
            SETTING,
            item.choice,
            self.p["text-accent"] if item.act is not None else self.p["dim"],
            self.p,
            on_click=partial(self._change, item),
        )
        chosen.setEnabled(item.act is not None)
        set_plain_tooltip(
            chosen, "Click to change it." if item.act is not None else item.refused
        )
        return at(chosen, place, item.key, "choice")

    def _opener(self, item: SettingView, *, place: str = SETTINGS_SECTION) -> QWidget:
        words = item.act.label if item.act is not None else item.title
        button = edit_button(words, self.p, partial(self._change, item), "edit")
        button.setEnabled(item.act is not None)
        return at(button, place, item.key, "open")

    def _switch(
        self, item: SettingView, *, place: str = SETTINGS_SECTION
    ) -> StateSwitch:
        state = "On" if item.on else "Off"
        switch = StateSwitch(
            ("Off", "On"),
            state,
            RULE_TONES,
            self.p,
            lambda _stop: self._change(item),
        )
        tip = "Click to turn it off." if item.on else "Click to turn it on."
        set_plain_tooltip(switch, tip)
        switch.setAccessibleName(f"{item.title}: {state}")
        return at(switch, place, item.key, "switch")

    def _setting_card(self, item: SettingView) -> ClickableCard:
        p = self.p
        lit = item.on or bool(item.choice)
        drawn = ClickableCard(p, pad=8, edge=p["text-success"] if lit else p["dim"])
        drawn.column.setSpacing(XS)
        top = QHBoxLayout()
        top.addWidget(
            text(item.title, p["foreground"], serif(VALUE, bold=True), wrap=True), 1
        )
        drawn.column.addLayout(top)
        if item.choice:
            drawn.column.addWidget(self._dropdown(item), 0, Qt.AlignmentFlag.AlignLeft)
            drawn.setAccessibleName(f"{item.title}: {item.choice}")
        elif item.opens:
            drawn.column.addWidget(self._opener(item), 0, Qt.AlignmentFlag.AlignLeft)
            drawn.setAccessibleName(f"{item.title}: {item.summary}")
        else:
            top.addWidget(self._switch(item))
            drawn.setAccessibleName(f"{item.title}: {'On' if item.on else 'Off'}")
        drawn.column.addWidget(
            text(item.summary, p["foreground"], serif(HINT), wrap=True)
        )
        drawn.column.addStretch(1)
        drawn.clicked = partial(self._choose, item.key)
        return at(drawn, SETTINGS_SECTION, item.key)

    def _saved_card(self, saved: SavedSettingsView) -> ClickableCard:
        p = self.p
        drawn = ClickableCard(
            p, pad=8, edge=p["text-success"] if saved.has_saved else p["dim"]
        )
        drawn.column.setSpacing(XS)
        drawn.column.addWidget(
            text(SAVED_TITLE, p["foreground"], serif(VALUE, bold=True))
        )
        if saved.has_saved:
            drawn.column.addWidget(
                text(saved.saved_label, p["label"], serif(HINT, italic=True))
            )
            lines = QWidget()
            column = QVBoxLayout(lines)
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(0)
            for line in saved.counts:
                column.addWidget(text(line, p["foreground"], serif(HINT)))
            column.addWidget(text(SEE_INSPECTOR, p["label"], serif(HINT, italic=True)))
            drawn.column.addWidget(lines)
        else:
            drawn.column.addWidget(
                text(NOTHING_SAVED, p["foreground"], serif(HINT), wrap=True)
            )
        drawn.column.addWidget(self._saved_buttons(saved))
        drawn.column.addStretch(1)
        drawn.setAccessibleName(SAVED_TITLE)
        drawn.clicked = partial(self._choose, SAVED_SETTINGS_KEY)
        return at(drawn, SETTINGS_SECTION, SAVED_SETTINGS_KEY)

    def _local_handler(
        self, action: LocalActionView, preset: SavedSagaSettings | None
    ) -> Callable[[], None]:
        if action.key == "save" and self.save_settings is not None:
            return self.save_settings
        if action.key == "load" and preset is not None and self.load_settings:
            return partial(self.load_settings, preset)
        if action.key == "clear" and preset is not None and self.clear_settings:
            return partial(self.clear_settings, preset)
        return lambda: None

    def _saved_buttons(self, saved: SavedSettingsView) -> QWidget:
        block = FlowBlock()
        for action in saved.actions:
            handler = self._local_handler(action, saved.preset)
            button = edit_button(
                action.label, self.p, handler, _LOCAL_ICONS[action.key]
            )
            at(button, SETTINGS_SECTION, action.label)
            if action.tooltip:
                set_plain_tooltip(button, action.tooltip)
            button.setEnabled(action.enabled)
            block.flow.addWidget(button)
        return block

    def _inspect_action(self, entry: Entry) -> QWidget | None:
        if entry.key == MEDALLIONS_KEY:
            return self._dropdown(self.settings.medallion, place="Inspector")
        if (item := self._rules.get(entry.key)) is None:
            return None
        if item.opens:
            return None
        if item.choice:
            return self._dropdown(item, place="Inspector")
        return self._switch(item, place="Inspector")

    def _inspect_extra(self, entry: Entry) -> QWidget | None:
        if entry.key == MEDALLIONS_KEY:
            return self._medallion_sets()
        if entry.key == SAVED_SETTINGS_KEY:
            return self._saved_details()
        item = self._rules.get(entry.key)
        return self._opener(item, place="Inspector") if item and item.opens else None

    def _saved_details(self) -> QWidget | None:
        saved = self.settings.saved
        if saved is None or not saved.has_saved:
            return None
        p = self.p
        listed = QWidget()
        column = QVBoxLayout(listed)
        column.setContentsMargins(0, S, 0, 0)
        column.setSpacing(0)
        column.addWidget(
            text(saved.details_heading, p["heading"], serif(LABEL, bold=True))
        )
        for line in saved.general_lines:
            column.addWidget(text(f"• {line}", p["foreground"], serif(HINT), wrap=True))
        return listed

    def _medallion_sets(self) -> QWidget:
        p = self.p
        sets = QWidget()
        column = QVBoxLayout(sets)
        column.setContentsMargins(0, S, 0, 0)
        column.setSpacing(S)
        for sample in self.settings.medallion_samples:
            row = QHBoxLayout()
            row.setSpacing(S)
            row.addWidget(
                Medallion(
                    self.season, self.year, p, radius=SAMPLE_RADIUS, drawn_as=sample.key
                )
            )
            words = QVBoxLayout()
            words.setSpacing(0)
            words.addStretch(1)
            ink = p["heading" if sample.active else "foreground"]
            words.addWidget(text(sample.label, ink, serif(LABEL, bold=True), wrap=True))
            words.addWidget(
                text(sample.looks, p["label"], serif(HINT, italic=True), wrap=True)
            )
            words.addStretch(1)
            row.addLayout(words, 1)
            column.addLayout(row)
        return sets


def _try_settings_write(write: Callable[[], bool]) -> bool | Refused:
    try:
        saved = write()
    except OSError as error:
        return Refused("invalid", reason(error, paths.settings_file()))
    return True if saved else Refused("stale", OUT_OF_DATE)


def save_current_settings(window: MainWindow) -> None:
    """Save the open saga's settings as the local default preset, asking before
    replacing an existing one."""
    if window.saga is None:
        return
    saga = window.saga.reader

    def make() -> FormRequest[SaveSettingsPlan] | None:
        info = window.reading(saga.info)
        return None if info is None else save_settings_form(info, saved_saga_settings())

    def apply(plan: SaveSettingsPlan) -> bool | Refused:
        return _try_settings_write(
            lambda: save_saga_settings(plan.info, date.today(), expected=plan.expected)
        )

    _run_local_settings(window, "Save Current Settings", make, apply)


def load_saved_settings(window: MainWindow, expected: SavedSagaSettings) -> None:
    """Confirm and apply the local saved preset onto the open saga, refusing if
    either the local preset or the saga's settings changed."""
    if window.saga is None:
        return
    saga, writer = window.saga.reader, window.saga.writer
    if saved_saga_settings() != expected:
        window.redraw_in_place()
        window.tell("Load Saved Settings", OUT_OF_DATE)
        return

    def make() -> FormRequest[LoadSettingsPlan] | None:
        info, preset = window.reading(saga.info), saved_saga_settings()
        return (
            None if info is None or preset is None else load_settings_form(info, preset)
        )

    def apply(plan: LoadSettingsPlan) -> Applied | NeedsConfirmation | Refused:
        if saved_saga_settings() != plan.expected:
            return Refused("stale", OUT_OF_DATE)
        result = writer.submit(plan.command).result()
        if isinstance(result, Refused) and result.reason == "stale":
            return replace(result, words=OUT_OF_DATE)
        return result

    _run_local_settings(window, "Load Saved Settings", make, apply)


def clear_saved_settings(window: MainWindow, expected: SavedSagaSettings) -> None:
    """Forget the saved default preset on this computer, after asking."""
    if saved_saga_settings() != expected:
        window.redraw_in_place()
        window.tell("Clear Saved Settings", OUT_OF_DATE)
        return

    def make() -> FormRequest[ClearSettingsPlan] | None:
        preset = saved_saga_settings()
        return clear_settings_form(preset) if preset is not None else None

    def apply(plan: ClearSettingsPlan) -> bool | Refused:
        return _try_settings_write(lambda: clear_saga_settings(expected=plan.expected))

    _run_local_settings(window, "Clear Saved Settings", make, apply)


def _run_local_settings[Plan, Done](
    window: MainWindow,
    title: str,
    make: Callable[[], FormRequest[Plan] | None],
    apply: Callable[[Plan], Done | NeedsConfirmation | Refused],
) -> None:
    if (request := make()) is None:
        if window.saga is not None:
            window.redraw_in_place()
            window.tell(title, OUT_OF_DATE)
        return
    asked = request.asked()
    if not (asked.questions or asked.says or asked.problem or asked.passages):
        outcome = apply(request.command({}))
        if isinstance(outcome, Refused):
            if outcome.reason == "stale" and (fresh := make()) is not None:
                box = FormWindow[Plan, Done](
                    fresh, make, apply, window.palette_, window, window.ask
                )
                window.ask(box)
                if box.outcome is not None:
                    window.redraw_in_place()
                return
            window.tell(request.title, outcome.words)
            return
        if not isinstance(outcome, NeedsConfirmation):
            window.redraw_in_place()
        return
    box = FormWindow[Plan, Done](
        request, make, apply, window.palette_, window, window.ask, initial=asked
    )
    window.ask(box)
    if box.outcome is not None:
        window.redraw_in_place()
