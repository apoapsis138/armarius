"""The saga page's Saga Settings chapter: saga details, medallion style,
Content in Play with local Saved Saga Settings, and the five Definitive Edition
optional rules.

Every displayed string, choice and action comes from `port/saga_settings.py`.
Clicking a card opens its full details in the Inspector through `Picks`, with
its own switch or style dropdown and sample medallions or saved lines.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from functools import partial
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from .. import paths
from ..commands import Refused
from ..port import (
    MEDALLIONS_KEY,
    NOTHING_SAVED,
    OUT_OF_DATE,
    SAVE_TIP,
    SAVED_SETTINGS_KEY,
    SAVED_TITLE,
    SETTINGS_SECTION,
    Act,
    ClearSettingsPlan,
    Entry,
    FormRequest,
    SagaSettingsView,
    SavedSettingsView,
    SaveSettingsPlan,
    SettingView,
    clear_settings_form,
    save_settings_form,
)
from ..records import MEDALLION_SETS, MEDALLION_STYLES, Season
from ..settings import clear_saga_settings, save_saga_settings, saved_saga_settings
from .cards import ClickableCard, edit_button
from .form_window import FormWindow
from .medallions import Medallion
from .picks import Pick, Picks, Shown, mark_among
from .places import at
from .plain_text import set_plain_tooltip
from .sections import fact_grid
from .style.pieces import (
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

#: Cards across a section of settings.
ACROSS: Final = 3
#: What an optional rule switch stands at, and its track colour there.
RULE_TONES: Final = {"Off": "dim", "On": "text-success"}
#: How large the Inspector draws each sample medallion.
SAMPLE_RADIUS: Final = 20
#: Line shown on the Saved Saga Settings card pointing to the Inspector.
SEE_INSPECTOR: Final = "See Inspector for details"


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
        save_settings: Callable[[], None],
        clear_settings: Callable[[], None],
    ) -> None:
        self.settings, self.year, self.p = settings, year, p
        self.season: Season = season
        self.ask = ask
        self.content_card = content_card
        self.save_settings = save_settings
        self.clear_settings = clear_settings
        self.picks: Picks | None = None
        self._rules = {
            item.key: item for group in settings.rule_groups for item in group.items
        }

    def bind(self, picks: Picks) -> None:
        """Attach the page's `Picks` mediator so cards and Inspector stay in step."""
        self.picks = picks

    def entries(self) -> dict[Pick, Entry]:
        """Every inspectable setting entry on this chapter."""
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
        """How the Inspector draws actions and extra details for each setting."""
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
        edit_btn = at(
            edit_button(
                settings.edit_saga.label,
                p,
                partial(self.ask, settings.edit_saga),
                "edit",
            ),
            SETTINGS_SECTION,
            settings.edit_saga.label,
        )
        along.addWidget(edit_btn)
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
            group_cards: list[QWidget] = []
            for item in group.items:
                drawn = self._setting_card(item)
                cards[item.key] = drawn
                group_cards.append(drawn)
            column.addWidget(card_grid(group_cards, ACROSS))

        if self.picks is not None:
            self.picks.listed(SETTINGS_SECTION, mark_among(cards))

        return scrolling_page(
            p,
            chapter_title("Saga Details", p),
            details,
            edit_row,
            chapter_title("Seasons", p),
            card_grid([medallion_card], ACROSS),
            chapter_title("Content in Play", p),
            card_grid(content_cards, 2),
            chapter_title("Optional Rules", p),
            rules,
        )

    def _choose(self, key: str) -> None:
        if self.picks is not None:
            self.picks.choose(SETTINGS_SECTION, key)

    def _change(self, item: SettingView) -> None:
        self._choose(item.key)
        self.ask(item.act)

    def _dropdown(
        self, item: SettingView, *, place: str = SETTINGS_SECTION
    ) -> QPushButton:
        chosen = pill(
            SETTING,
            item.choice,
            self.p["text-accent"],
            self.p,
            on_click=partial(self._change, item),
        )
        set_plain_tooltip(chosen, "Click to change it.")
        return at(chosen, place, item.key, "choice")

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
        set_plain_tooltip(
            switch, "Click to turn it off." if item.on else "Click to turn it on."
        )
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
        else:
            top.addWidget(self._switch(item), 0, Qt.AlignmentFlag.AlignTop)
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

    def _saved_buttons(self, saved: SavedSettingsView) -> QWidget:
        p = self.p
        block = FlowBlock()
        save_btn = at(
            edit_button("Save Current Settings", p, self.save_settings, "in_play"),
            SETTINGS_SECTION,
            "Save Current Settings",
        )
        set_plain_tooltip(save_btn, SAVE_TIP)
        load_act = saved.load_act
        load_btn = at(
            edit_button(
                "Load Saved Settings",
                p,
                partial(self.ask, load_act) if load_act is not None else lambda: None,
                "import",
            ),
            SETTINGS_SECTION,
            "Load Saved Settings",
        )
        load_btn.setEnabled(load_act is not None)
        clear_btn = at(
            edit_button("Clear Saved Settings", p, self.clear_settings, "delete"),
            SETTINGS_SECTION,
            "Clear Saved Settings",
        )
        clear_btn.setEnabled(saved.has_saved)
        for button in (save_btn, load_btn, clear_btn):
            block.flow.addWidget(button)
        return block

    def _inspect_action(self, entry: Entry) -> QWidget | None:
        if entry.key == MEDALLIONS_KEY:
            return self._dropdown(self.settings.medallion, place="Inspector")
        if (item := self._rules.get(entry.key)) is not None:
            return self._switch(item, place="Inspector")
        return None

    def _inspect_extra(self, entry: Entry) -> QWidget | None:
        if entry.key == MEDALLIONS_KEY:
            return self._medallion_sets()
        if entry.key == SAVED_SETTINGS_KEY:
            return self._saved_details()
        return None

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
            text("General settings", p["heading"], serif(LABEL, bold=True))
        )
        for line in saved.general_lines:
            column.addWidget(text(f"• {line}", p["foreground"], serif(HINT), wrap=True))
        return listed

    def _medallion_sets(self) -> QWidget:
        p, in_use = self.p, self.settings.medallions
        sets = QWidget()
        column = QVBoxLayout(sets)
        column.setContentsMargins(0, S, 0, 0)
        column.setSpacing(S)
        for key in MEDALLION_SETS:
            style = MEDALLION_STYLES[key]
            active = key == in_use
            row = QHBoxLayout()
            row.setSpacing(S)
            row.addWidget(
                Medallion(
                    self.season,
                    self.year,
                    p,
                    radius=SAMPLE_RADIUS,
                    drawn_as=key,
                )
            )
            words = QVBoxLayout()
            words.setSpacing(0)
            words.addStretch(1)
            words.addWidget(
                text(
                    f"{style.name} (in use)" if active else style.name,
                    p["heading" if active else "foreground"],
                    serif(LABEL, bold=True),
                    wrap=True,
                )
            )
            words.addWidget(
                text(style.looks, p["label"], serif(HINT, italic=True), wrap=True)
            )
            words.addStretch(1)
            row.addLayout(words, 1)
            column.addLayout(row)
        return sets


def save_current_settings(window: MainWindow) -> None:
    """Save the open saga's settings as the local default preset, asking before
    replacing an existing one."""
    if window.saga is None:
        return
    saga = window.saga.reader

    def make() -> FormRequest[SaveSettingsPlan] | None:
        info = window.reading(saga.info)
        if info is None:
            return None
        return save_settings_form(info, saved_saga_settings())

    def apply(plan: SaveSettingsPlan) -> bool | Refused:
        try:
            saved = save_saga_settings(
                plan.info,
                date.today(),
                expected=plan.expected,
                check_expected=True,
            )
        except OSError as error:
            from .notice import reason

            return Refused("invalid", reason(error, paths.settings_file()))
        return True if saved else Refused("stale", OUT_OF_DATE)

    _run_local_settings(window, make, apply)


def clear_saved_settings(window: MainWindow) -> None:
    """Forget the saved default preset on this computer, after asking."""

    def make() -> FormRequest[ClearSettingsPlan] | None:
        preset = saved_saga_settings()
        return clear_settings_form(preset) if preset is not None else None

    def apply(plan: ClearSettingsPlan) -> bool | Refused:
        try:
            cleared = clear_saga_settings(expected=plan.expected, check_expected=True)
        except OSError as error:
            from .notice import reason

            return Refused("invalid", reason(error, paths.settings_file()))
        return True if cleared else Refused("stale", OUT_OF_DATE)

    _run_local_settings(window, make, apply)


def _run_local_settings[Plan](
    window: MainWindow,
    make: Callable[[], FormRequest[Plan] | None],
    apply: Callable[[Plan], bool | Refused],
) -> None:
    request = make()
    if request is None:
        return
    asked = request.asked()
    if not (asked.questions or asked.says or asked.problem or asked.passages):
        outcome = apply(request.command({}))
        if isinstance(outcome, Refused):
            if outcome.reason == "stale" and (fresh := make()) is not None:
                box = FormWindow[Plan, bool](
                    fresh, make, apply, window.palette_, window, window.ask
                )
                window.ask(box)
                if box.outcome:
                    window.redraw_in_place()
                return
            window.tell(request.title, outcome.words)
            return
        window.redraw_in_place()
        return
    box = FormWindow[Plan, bool](
        request,
        make,
        apply,
        window.palette_,
        window,
        window.ask,
        initial=asked,
    )
    window.ask(box)
    if box.outcome:
        window.redraw_in_place()
