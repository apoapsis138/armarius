"""Managing the sagas on the desktop's shelf: New Saga, a card's Delete
and Change Save Folder run the core's steps (saga_forms); answered
without showing the dialogs (gui_steps.answering)."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answer_row, answering, buttons
from PySide6.QtWidgets import QApplication, QPushButton
from support import everything_saga

from ars_magica_manager import catalog, commands, form_spec, paths, storage
from ars_magica_manager.gui import pictures, themes
from ars_magica_manager.gui.forms import ConfirmDialog, FieldsDialog, step_dialog
from ars_magica_manager.gui.pages import SagaPage, SagaShelf
from ars_magica_manager.gui.window import CONTENT, SAGA, SHELF, MainWindow, Place
from ars_magica_manager.models import VirtueFlawDef


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _shelf() -> MainWindow:
    saga = everything_saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.go([Place(SHELF)])
    assert isinstance(window.page(), SagaShelf)
    return window


def test_new_saga_creates_and_opens_it(app):
    window = _shelf()
    answering(
        window,
        {
            "name": "The Tremere Schism",
            "storyguide": "Hedda",
            "year": 1230,
            "description": "A covenant on the border.",
        },
    )
    window.page().new_saga.click()
    assert isinstance(window.page(), SagaPage)
    assert window.saga is not None
    assert window.saga.name == "The Tremere Schism"
    assert window.saga.current_year == 1230
    assert window.saga.id in storage.list_sagas()


def _click(label: str):
    def act(dialog: FieldsDialog) -> int:
        dialog.set_value("name", "Fengheld")
        dialog.set_value("storyguide", "Hedda")
        (found,) = [b for b in dialog.findChildren(QPushButton) if b.text() == label]
        found.click()
        return dialog.result()

    return act


def test_new_saga_offers_set_up_beside_start(app):
    window = _shelf()
    asked = answering(window, None)
    window.page().new_saga.click()
    assert answer_row(asked[0]) == ["Cancel", "Set up", "Start"]


def test_start_opens_the_new_saga_on_its_page(app):
    window = _shelf()
    answering(window, _click("Start"))
    window.page().new_saga.click()
    assert isinstance(window.page(), SagaPage)
    assert window.saga is not None and window.saga.name == "Fengheld"


def _held_form(**changes) -> FieldsDialog:
    form = commands.Form(
        "Begin",
        lambda: [form_spec.DialogField("name", "Name", "text", "")],
        lambda _values: None,
        validate=lambda values: None if values["name"] else "Give a name.",
        alternative="Set up",
        **changes,
    )
    dialog = step_dialog(form, themes.THEMES[0].palette_for(False), None)
    assert isinstance(dialog, FieldsDialog) and dialog.alternative is not None
    return dialog


def test_a_held_save_holds_the_alternative_too(app):
    dialog = _held_form(hold_save=True)
    assert dialog.alternative is not None
    assert not dialog.alternative.isEnabled()
    dialog.set_value("name", "Fengheld")
    assert dialog.alternative.isEnabled()


def test_enter_never_presses_the_alternative(app):
    for dialog in (_held_form(), _held_form(cancel_by_default=True)):
        assert dialog.alternative is not None
        assert not dialog.alternative.autoDefault()


def test_a_form_with_cards_cant_offer_an_alternative():
    with pytest.raises(ValueError, match="alternative"):
        commands.Form(
            "Begin",
            list,
            lambda _values: None,
            cards=list,
            alternative="Set up",
        )


def test_set_up_opens_the_new_saga_on_its_books(app):
    window = _shelf()
    answering(window, _click("Set up"))
    window.page().new_saga.click()
    assert window.saga is not None and window.saga.name == "Fengheld"
    assert [place.kind for place in window.trail] == [SHELF, SAGA, CONTENT]
    assert window._chapter_on_show() == "Books"
    window.go(window.trail[:2])
    assert window._chapter_on_show() == "Saga Settings"


def test_cancel_makes_no_saga(app):
    window = _shelf()
    before = storage.list_sagas()
    answering(window, None)
    window.page().new_saga.click()
    assert storage.list_sagas() == before


def test_start_a_tutorial_copies_the_guides_saga_and_opens_it(app):
    window = _shelf()
    answering(window, {"tutorial": "2"})
    window.page().start_tutorial.click()
    assert isinstance(window.page(), SagaPage)
    assert window.saga is not None
    assert window.saga.name == "The Covenfolk"
    assert window.saga.id in storage.list_sagas()


def test_a_cards_delete_asks_then_deletes_the_saga(app):
    window = _shelf()
    saga_id = window.saga_ids[0]
    asked = answering(window, False)
    buttons(window.page(), "Delete")[0].click()
    assert isinstance(asked[0], ConfirmDialog)
    assert "cannot be undone" in asked[0].question
    assert saga_id in storage.list_sagas()
    answering(window, True)
    buttons(window.page(), "Delete")[0].click()
    assert storage.list_sagas() == []
    page = window.page()
    assert isinstance(page, SagaShelf)
    assert buttons(page, "Delete") == []


def test_change_save_folder_moves_the_saves_there(app, tmp_path):
    # The saves start in the data folder, as the app keeps them.
    paths.use_data_dir(paths.data_dir())
    window = _shelf()
    saga_id = window.saga_ids[0]
    folder = tmp_path / "elsewhere"
    folder.mkdir()
    window.choose_folder = lambda _start: str(folder)
    answering(window, {"move": True})
    window.page().change_folder.click()
    assert paths.data_dir().resolve() == folder.resolve()
    assert storage.list_sagas() == [saga_id]
    assert (folder / paths.SAGAS).is_dir()
    assert window.told[0][0] == "Change Save Folder"
    assert "Moved" in window.told[0][1]
    assert isinstance(window.page(), SagaShelf)


def test_choosing_no_folder_changes_nothing(app):
    window = _shelf()
    before = paths.data_dir()
    window.choose_folder = lambda _start: ""
    answering(window)
    window.page().change_folder.click()
    assert paths.data_dir() == before


def test_opening_a_saga_makes_its_own_entries_part_of_the_catalogs(app):
    """As in the terminal: a saga's house-rule Virtues and Flaws are
    offered as soon as it is open, not only once one is edited."""
    saga = everything_saga()
    saga.custom_virtues_flaws.append(
        VirtueFlawDef(
            id="custom_vf_storm_touched",
            name="Storm-Touched",
            type="Virtue",
            category="General",
            tier="Minor",
            cost=1,
        )
    )
    storage.save_saga(saga)
    catalog.use_saga(None)
    window = MainWindow(saga_ids=[saga.id])
    window.open_saga(saga.id)
    assert "custom_vf_storm_touched" in catalog.load_virtue_flaw_catalog_by_id()
