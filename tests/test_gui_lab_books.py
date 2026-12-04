"""A laboratory's Books on the desktop: Add makes a book kept in the lab,
Edit and Delete work on the card clicked, as the Lab Texts' do."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, open_chapter, section_buttons
from PySide6.QtWidgets import QApplication, QLabel
from sagas import _sample_saga_with_covenant

from ars_magica_manager import storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.laboratory import LaboratoryPage
from ars_magica_manager.gui.widgets import ClickableCard
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models.books import TEXT_OTHER


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _stores(window: MainWindow) -> LaboratoryPage:
    page = window.page()
    assert isinstance(page, LaboratoryPage)
    open_chapter(page, "Stores")
    return page


def _card(page: LaboratoryPage, name: str) -> ClickableCard:
    return next(
        card
        for card in page.findChildren(ClickableCard)
        if any(label.text() == name for label in card.findChildren(QLabel))
    )


def test_a_book_is_added_edited_and_deleted_in_a_labs_books(app):
    saga = _sample_saga_with_covenant()
    saga.books = []
    lab = saga.laboratories[0]
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_laboratory(lab.id)
    answering(
        window,
        {
            "name": "De Igne",
            "type": "Tractatus",
            "subject_kind": "Art",
            "art": "Ignem",
            "quality": "7",
        },
    )
    controls = section_buttons(_stores(window), "Books")
    assert "Give" in controls
    controls["Add"].click()
    [added] = storage.load_saga(saga.id).books
    assert (added.name, added.type) == ("De Igne", "Tractatus")
    assert (added.owner_kind, added.owner_id) == ("laboratory", lab.id)

    page = _stores(window)
    _card(page, "De Igne").clicked()
    asked = answering(window, {"name": "De Igne Maior"})
    section_buttons(page, "Books")["Edit"].click()
    assert asked[0].windowTitle() == "Edit De Igne"
    assert [b.name for b in storage.load_saga(saga.id).books] == ["De Igne Maior"]

    page = _stores(window)
    _card(page, "De Igne Maior").clicked()
    asked = answering(window, True)
    section_buttons(page, "Books")["Delete"].click()
    assert asked[0].question == "Delete De Igne Maior?"
    assert storage.load_saga(saga.id).books == []


def test_a_lab_text_added_in_books_is_listed_under_lab_texts(app):
    saga = _sample_saga_with_covenant()
    saga.books = []
    lab = saga.laboratories[0]
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_laboratory(lab.id)
    answering(
        window,
        {
            "name": "Lab Text: Ward",
            "type": "Lab Text",
            "text_kind": TEXT_OTHER,
            "level": "15",
        },
    )
    section_buttons(_stores(window), "Books")["Add"].click()
    [added] = storage.load_saga(saga.id).books
    assert (added.type, added.owner_kind, added.owner_id) == (
        "Lab Text",
        "laboratory",
        lab.id,
    )
    titles = {label.text() for label in _stores(window).findChildren(QLabel)}
    assert {"Lab Texts (1)", "Books (0)"} <= titles
