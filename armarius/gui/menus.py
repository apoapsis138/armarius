"""The desktop's New and More buttons: each New and More action the
core offers on a page (menu_forms, and so more.available), set out where menu_forms.PLACES puts it, as a button
in a chapter or section or a New card at the end of the cards it adds to
(a Placer draws them). A record's page offers the rest itself
(menu_forms.ON_THE_PAGE: its Manage chapter, with Delete, and its mode
toggle). Choosing one runs its steps through the window, which then shows
where the change leaves the reader: a new record's page, or the same page
again.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace

from PySide6.QtCore import QSize
from PySide6.QtWidgets import QPushButton

from ..actions import MenuItem
from ..commands import Command
from ..forms import menu as menu_forms
from ..forms import menu_refresh, more
from ..forms.page import Page, row_in
from . import pictures
from .cards import edit_button
from .markup_html import plain
from .themes import Palette
from .widgets.buttons import set_anchor
from .widgets.decks import NewCard

#: Runs a command, then (once its last step is answered) `then` instead
#: of drawing the page again.
RunThen = Callable[[Command, Callable[[], None] | None], None]


def _choose(
    page: Page,
    action: str,
    run: RunThen,
    show: Callable[[str, str], None],
    command: Command | None = None,
) -> Callable[[], None]:
    """What choosing `action` on `page` does: run its steps (`command`, or
    the action's own), then show the record a New entry made (or the page
    again)."""

    def steps() -> Command:
        return command if command is not None else menu_forms.command(page, action)

    refresh = more.REFRESH.get(action)
    kind = refresh.made if refresh is not None else None
    if kind is None:
        return lambda: run(steps(), None)
    saga = page.saga

    def made() -> None:
        before = set(menu_refresh.listed(saga, kind))

        def then() -> None:
            fresh = menu_refresh.made_since(saga, kind, before)
            if fresh is not None:
                show(action, fresh)

        run(steps(), then)

    return made


#: The icon of each action a page sets out as a button.
ICONS: dict[str, str] = {
    "create_familiar": "familiar",
    "edit_saga": "edit",
    "import_data": "update",
    "pass_days": "season",
    "set_date": "season",
    "undo_season": "season",
    "downtime_run": "season",
    "previously_on": "season",
    "lab_text_access": "lab_text",
    "perform_ritual": "magic",
    "cast_ritual": "magic",
    "cast_spell": "magic",
    "research_bonuses": "library",
    "export_saga": "export",
    "export_cult": "export",
    "export_pack": "export",
    "merge_doubles": "region",
    "host_saga": "players",
    "stop_hosting": "players",
    "give_silver": "silver",
}

#: The actions set out as their icon alone, by the icon: the action's
#: label is the button's tooltip and accessible name.
ICON_ONLY: dict[str, str] = {
    "sheet_roll": "d10",
}

#: An icon-only button's icon, in pixels.
ICON_ONLY_SIZE = 18

#: What each New card makes, as artwork.ICON_NAMES has it.
NEW_ICONS: dict[str, str] = {
    "create_covenant": "covenant",
    "create_tribunal": "tribunal",
    "create_neighbour": "region",
    "create_story": "story",
    "create_creature": "familiar",
    "create_character": "character",
    "create_laboratory": "laboratory",
    "create_familiar": "familiar",
}


@dataclass(frozen=True)
class Placer:
    """The window's side of what a page sets out itself (menu_forms.
    PLACES): its buttons in a chapter or section, and the New card at the
    end of the cards a New action adds to."""

    page: Page | None
    p: Palette
    run: RunThen
    show: Callable[[str, str], None]

    def items(self, spot: str) -> list[MenuItem]:
        return [] if self.page is None else menu_forms.placed(self.page, spot)

    def placed_buttons(self, spot: str) -> list[tuple[MenuItem, QPushButton]]:
        """The actions at `spot`, each as a section button."""
        page = self.page
        if page is None:
            return []
        placed = []
        for item in self.items(spot):
            button = edit_button(
                plain(item.label),
                self.p,
                _choose(page, item.action, self.run, self.show),
                ICONS.get(item.action, "edit"),
            )
            icon = ICON_ONLY.get(item.action)
            if icon is not None:
                words = plain(item.label)
                button.setText("")
                button.setIcon(pictures.icon(icon, self.p["label"], ICON_ONLY_SIZE))
                button.setIconSize(QSize(ICON_ONLY_SIZE, ICON_ONLY_SIZE))
                button.setToolTip(words)
                button.setAccessibleName(words)
            # A menu the action asks drops from here (Choose.anchor).
            placed.append((item, set_anchor(button, item.action)))
        return placed

    def offers(self, spot: str, action: str) -> bool:
        """Whether the page sets `action` out at `spot`."""
        return any(item.action == action for item in self.items(spot))

    def acting(self, action: str, section: str, row: int) -> Callable[[], None] | None:
        """What choosing `action` does with `row` as `section`'s chosen
        row: for a control drawn on the row it acts on, so no other
        section's chosen row counts."""
        page = self.page
        if page is None:
            return None
        page = replace(page, rows=row_in(section, row))
        return _choose(page, action, self.run, self.show)

    def buttons(self, spot: str) -> list[QPushButton]:
        """Every button at `spot`, for a section that draws them in one row."""
        return [button for _item, button in self.placed_buttons(spot)]

    def split(self, spot: str) -> tuple[list[QPushButton], list[QPushButton]]:
        """`spot`'s buttons as (beside the title, on a row of their own): the
        second holds those whose action asks for it (MoreAction.own_row),
        for section(buttons=..., own_row=...)."""
        beside: list[QPushButton] = []
        own: list[QPushButton] = []
        for item, button in self.placed_buttons(spot):
            (own if item.action in more.OWN_ROW else beside).append(button)
        return beside, own

    def choosing(self, section: str, chosen: Callable[[], int | None]) -> Placer:
        """This Placer, its steps seeing `chosen()` as `section`'s chosen
        row (Page.chosen_row) when they run."""
        page = self.page
        if page is None:
            return self

        def rows(asked: str) -> int | None:
            return chosen() if asked == section else page.chosen_row(asked)

        return replace(self, page=replace(page, rows=rows))

    def new_card(
        self,
        spot: str,
        words: str | None = None,
        command: Command | None = None,
        hint: str = "",
    ) -> NewCard | None:
        """The New card at `spot` (its New action's own words and steps,
        or `words` and `command`), or None if nothing is made there."""
        page = self.page
        if page is None:
            return None
        item = next(
            (i for i in self.items(spot) if i.action in NEW_ICONS),
            None,
        )
        if item is None:
            return None
        return NewCard(
            words or plain(item.label),
            NEW_ICONS[item.action],
            self.p,
            _choose(page, item.action, self.run, self.show, command),
            hint,
        )
