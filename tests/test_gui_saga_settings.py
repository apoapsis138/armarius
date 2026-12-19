"""The saga page's Saga Settings chapter: sections of cards, a switch that
changes the saga at once, and the inspector that explains a card."""

from __future__ import annotations

import os
from datetime import date

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, buttons
from PySide6.QtWidgets import QApplication, QLabel, QListWidget
from support import everything_saga

from ars_magica_manager import (
    medallions,
    ruling_templates,
    saved_settings,
    seat,
    storage,
)
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.forms import FieldsDialog
from ars_magica_manager.gui.medallions import Medallion
from ars_magica_manager.gui.saga_settings import SAVED_BUTTONS, SAVED_CARD
from ars_magica_manager.gui.style.pieces import StatusPill
from ars_magica_manager.gui.widgets import ClickableCard, TitledRows, ToggleSwitch
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.rules import options as rule_options
from ars_magica_manager.sheets.saga_settings import SettingCard


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _open() -> MainWindow:
    saga = everything_saga()
    saga.books_in_play = None
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_saga(saga.id)
    _codex(window).open_chapter("Saga Settings")
    return window


def _codex(window: MainWindow):
    return window.page().codex  # type: ignore[union-attr]


def _cards(window: MainWindow) -> dict[str, ClickableCard]:
    return window.page().settings.cards  # type: ignore[union-attr]


def _inspector_words(window: MainWindow) -> str:
    inspector = _codex(window).inspector
    return " ".join(label.text() for label in inspector.findChildren(QLabel))


def test_the_chapter_has_its_sections_and_edit_saga(app):
    window = _open()
    area = _codex(window).pages.currentWidget()
    column = area.widget().layout()
    parts = [column.itemAt(i).widget() for i in range(column.count())]
    firsts = [w.findChild(QLabel) for w in parts if w is not None]
    words = [label.text().casefold() for label in firsts if label is not None]
    headings = ("Saga Details", "Seasons", "Content in Play", "Optional Rules")
    assert [
        w for w in words if w in {h.casefold() for h in (*headings, "Tribunal")}
    ] == [h.casefold() for h in (*headings, "Tribunal")]
    assert buttons(window.page(), "Edit Saga")
    # Content in Play's card opens Saga Content.
    window.page().content.clicked()  # type: ignore[union-attr]
    assert window.crumb_names()[-1] == "Saga Content"


def test_saved_saga_settings_save_load_and_clear(app):
    window = _open()
    page = window.page()
    assert "Nothing saved yet" in _page_words(window)
    assert not buttons(page, "Load Saved Settings")[0].isEnabled()
    assert not buttons(page, "Clear Saved Settings")[0].isEnabled()
    save = buttons(page, "Save Current Settings")[0]
    assert save.toolTip() == (
        "Saves current settings as a preset that can be used in new sagas"
    )
    answering(window)
    save.click()
    found = saved_settings.saved()
    assert found is not None
    words = _page_words(window)
    assert f"Saved {found.saved_on.day}" in words
    assert "Books (In play):" in words
    _cards(window)[SAVED_CARD].clicked()
    assert "General settings" in _inspector_words(window)

    saga = window.saga
    assert saga is not None
    saga.who_rolls = "every"
    asked = answering(window, True)
    buttons(window.page(), "Load Saved Settings")[0].click()
    assert len(asked) == 1
    assert window.saga is not None and window.saga.who_rolls == "app"

    window.saga.books_in_play = []
    asked = answering(window, True)
    buttons(window.page(), "Save Current Settings")[0].click()
    assert len(asked) == 1
    assert "Books (In play): 0" in _page_words(window)

    asked = answering(window, True)
    buttons(window.page(), "Clear Saved Settings")[0].click()
    assert len(asked) == 1
    assert saved_settings.saved() is None
    assert "Nothing saved yet" in _page_words(window)


def test_a_read_only_seat_has_no_saved_settings_card(app, monkeypatch):
    saved_settings.save(everything_saga(), date(2026, 12, 9))
    monkeypatch.setattr(seat, "read_only", lambda _part="": True)
    window = _open()
    assert SAVED_CARD not in _cards(window)
    assert "Saved Saga Settings" not in _page_words(window)
    for words in SAVED_BUTTONS:
        assert not buttons(window.page(), words)


def _page_words(window: MainWindow) -> str:
    area = _codex(window).pages.currentWidget()
    return " ".join(label.text() for label in area.findChildren(QLabel))


def test_the_optional_rules_lead_links_to_the_books(app):
    window = _open()
    area = _codex(window).pages.currentWidget()
    lead = next(
        label for label in area.findChildren(QLabel) if 'href="books"' in label.text()
    )
    lead.linkActivated.emit("books")
    assert window.crumb_names()[-1] == "Saga Content"
    codex = _codex(window)
    assert codex.chapters()[codex.rail.currentRow()] == "Books"


def test_edit_saga_asks_only_the_details(app):
    window = _open()
    saga = window.saga
    assert saga is not None
    answering(window, {"name": "Renamed", "storyguide": "Alex"})
    buttons(window.page(), "Edit Saga")[0].click()
    assert saga.name == "Renamed"


def test_clicking_a_card_shows_it_in_full_in_the_inspector(app):
    window = _open()
    _cards(window)["longevity_substitute_vis"].clicked()
    assert "strongly associated" in _inspector_words(window)


def test_a_switch_saves_at_once_and_the_card_stays_in_the_inspector(app):
    window = _open()
    saga = window.saga
    assert saga is not None
    _cards(window)["longevity_substitute_vis"].clicked()
    window.page().codex.inspector.action.click()  # type: ignore[union-attr]
    assert rule_options.is_on(saga, "longevity_substitute_vis")
    assert storage.load_saga(saga.id).rule_options.get("longevity_substitute_vis")
    assert "strongly associated" in _inspector_words(window)
    action = window.page().codex.inspector.action  # type: ignore[union-attr]
    assert isinstance(action, ToggleSwitch) and action.isChecked()


def test_who_rolls_the_dice_is_a_three_way_choice_saved_by_the_host(app):
    window = _open()
    saga = window.saga
    assert saga is not None
    _cards(window)["who_rolls"].clicked()
    assert "Every die entered" in _inspector_words(window)
    answering(window, {"who_rolls": "every"})
    window.page().codex.inspector.action.click()  # type: ignore[union-attr]
    assert storage.load_saga(saga.id).who_rolls == "every"


def test_a_choice_that_cant_be_used_is_a_status_not_a_dropdown(app):
    window = _open()
    refused = "Put the book in play to change it."
    card = SettingCard(
        "medallions", "Medallion Style", "", "", "", choice="Seasons",
        usable=False, refused=refused,
    )  # fmt: skip
    control = window.page().settings._control(card)  # type: ignore[union-attr]
    assert isinstance(control, StatusPill)
    assert control.toolTip() == refused


def test_the_medallions_card_shows_every_set_in_the_inspector(app):
    window = _open()
    _cards(window)["medallions"].clicked()
    inspector = window.page().codex.inspector  # type: ignore[union-attr]
    drawn = [m.drawn_as for m in inspector.extra.findChildren(Medallion)]
    assert drawn == list(medallions.KEYS)
    _cards(window)["keep_season_records"].clicked()
    assert inspector.extra is None


def test_the_ruling_templates_list_is_wide_and_long(app):
    window = _open()
    assert window.saga is not None
    field = ruling_templates.saga_field(window.saga)
    p = window.page().p  # type: ignore[union-attr]
    dialog = FieldsDialog("Ruling Templates", [field], p)
    shown = dialog.findChildren(QListWidget)[0]
    assert shown.minimumWidth() > 800
    assert shown.height() >= min(16, shown.count()) * 22


def test_a_list_rules_its_titles_up_in_a_column_of_their_own(app):
    window = _open()
    p = window.page().p  # type: ignore[union-attr]
    rows = TitledRows(QListWidget(), p)
    rows.measure(["Fined: pays", "Banished: leaves"])
    assert rows.column > TitledRows.GAP
    rows.measure(["Fined: pays", "Bonisagus"])
    assert rows.column == 0
