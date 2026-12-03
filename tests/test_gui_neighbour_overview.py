"""Every neighbour on the desktop opens on its Overview: its Summary and
Arms beside what its kind works out, its Links as cards with Add Link,
Edit, Delete and Open, then cards for the records Linked from it and the
stories it is In, each opening its record with a click. Standing keeps
its Attitude and Favours; its kind's chapter keeps its lists."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, click, section_buttons
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget
from sagas import everything_saga

from ars_magica_manager import seat, storage
from ars_magica_manager.commands import Command
from ars_magica_manager.forms import threshold as threshold_forms
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.forms import MenuDrop
from ars_magica_manager.gui.region import NeighbourPage
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.gui.widgets import ClickableCard
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Link, Neighbour, Saga


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _texts(widget: QWidget) -> list[str]:
    return [label.text() for label in widget.findChildren(QLabel)]


def _card(page: QWidget, name: str) -> ClickableCard:
    return next(
        card
        for card in page.findChildren(ClickableCard)
        if any(label.text() == name for label in card.findChildren(QLabel))
    )


def _coven_saga() -> Saga:
    """everything_saga, its coven linked to Soest, a book and the
    Drachenfels; linked from the Keep; and in a story."""
    saga = everything_saga()
    coven = saga.neighbour("coven")
    assert coven is not None
    coven.links = [
        Link("neighbours", "soest", "Its market"),
        Link("books", "b-cov"),
        Link("places", "drachenfels"),
    ]
    keep = saga.covenant("cov1")
    assert keep is not None
    keep.links.append(Link("neighbours", "coven", "watches us"))
    crown = saga.neighbour("crown")
    assert crown is not None
    crown.links.append(Link("neighbours", "coven", "the culprits"))
    return saga


def _window(saga: Saga, neighbour_id: str) -> MainWindow:
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_neighbour(neighbour_id)
    return window


def _page(window: MainWindow) -> NeighbourPage:
    page = window.page()
    assert isinstance(page, NeighbourPage)
    return page


def _saved(window: MainWindow, neighbour_id: str) -> Neighbour:
    assert window.saga is not None
    found = storage.load_saga(window.saga.id).neighbour(neighbour_id)
    assert found is not None
    return found


def _links(window: MainWindow) -> dict[str, QPushButton]:
    return section_buttons(_page(window).codex.chapter(0), "Links")


def test_a_lord_opens_on_its_overview_with_its_fief_and_arms(
    app: QApplication,
) -> None:
    saga = everything_saga()
    gottfried = saga.neighbour("gottfried")
    assert gottfried is not None
    page = NeighbourPage(saga, gottfried, PALETTES[0])
    assert page.chapters()[0] == "Overview"
    overview = _texts(page.codex.chapter(0))
    assert {"Summary", "Arms", "Fief", "Seat", "Links"} <= set(overview)
    # The Fief chapter keeps its lists, not the facts drawn on the Overview.
    fief = _texts(page.codex.chapter(page.chapters().index("Fief")))
    assert "Seat" not in fief and "Summary" not in fief


def test_standing_holds_attitude_and_favours_only(app: QApplication) -> None:
    saga = everything_saga()
    gottfried = saga.neighbour("gottfried")
    assert gottfried is not None
    page = NeighbourPage(saga, gottfried, PALETTES[0])
    titles = {
        t.split(" (")[0]
        for t in _texts(page.codex.chapter(page.chapters().index("Standing")))
    }
    assert {"Attitude", "Favours"} <= titles
    assert not titles & {"Summary", "Arms", "Links"}


def test_a_place_s_standing_has_its_favours_and_no_attitude(app: QApplication) -> None:
    saga = everything_saga()
    place = saga.neighbour("siebengebirge")
    assert place is not None
    page = NeighbourPage(saga, place, PALETTES[0])
    assert "Found Here" not in page.chapters()
    titles = {
        t.split(" (")[0]
        for t in _texts(page.codex.chapter(page.chapters().index("Standing")))
    }
    assert "Favours" in titles and "Attitude" not in titles


def test_favours_edit_on_standing_still_works(app: QApplication) -> None:
    window = _window(everything_saga(), "gottfried")
    page = _page(window)
    standing = page.codex.chapter(page.chapters().index("Standing"))
    answering(window, {"what": "Kept the ford"})
    click(section_buttons(standing, "Favours")["Edit"])
    assert [f.what for f in _saved(window, "gottfried").favours] == ["Kept the ford"]


def test_the_header_names_no_linked_from_nor_in_stories(app: QApplication) -> None:
    saga = _coven_saga()
    coven = saga.neighbour("coven")
    assert coven is not None
    page = NeighbourPage(saga, coven, PALETTES[0])
    layout = page.layout()
    assert layout is not None
    item = layout.itemAt(1)
    header = item.widget() if item is not None else None
    assert header is not None
    words = _texts(header)
    assert "Linked from" not in words and "In stories" not in words
    assert {"Linked from", "In stories"} <= set(_texts(page.codex.chapter(0)))


def test_add_link_on_a_neighbour_s_overview_links_a_place(app: QApplication) -> None:
    window = _window(everything_saga(), "coven")
    asked = answering(window, "Place", {"target_id": "drachenfels", "note": "lair"})
    click(_links(window)["Add Link"])
    assert isinstance(asked[0], MenuDrop)
    added = _saved(window, "coven").links[-1]
    assert (added.kind, added.target_id, added.note) == (
        "places",
        "drachenfels",
        "lair",
    )


def test_edit_and_delete_act_on_the_chosen_card_s_link(app: QApplication) -> None:
    window = _window(_coven_saga(), "coven")
    verbs = _links(window)
    assert set(verbs) == {"Add Link", "Edit", "Delete", "Open"}
    click(_card(_page(window), "Soest"))
    answering(window, {"note": "its fair"})
    click(_links(window)["Edit"])
    assert _saved(window, "coven").links[0].note == "its fair"
    click(_card(_page(window), "The Drachenfels"))
    answering(window, True)
    click(_links(window)["Delete"])
    assert [k.target_id for k in _saved(window, "coven").links] == ["soest", "b-cov"]


def test_open_on_links_opens_the_chosen_card_s_record(app: QApplication) -> None:
    window = _window(_coven_saga(), "coven")
    verbs = _links(window)
    assert not verbs["Open"].isEnabled()
    click(_card(_page(window), "Soest"))
    assert verbs["Open"].isEnabled()
    click(verbs["Open"])
    assert window.crumb_names()[-1] == "Soest"


def test_a_book_s_card_has_no_page_to_open(app: QApplication) -> None:
    window = _window(_coven_saga(), "coven")
    verbs = _links(window)
    book = _card(_page(window), "Summa")
    click(book)
    assert not verbs["Open"].isEnabled()
    # Its Link can still be edited.
    assert verbs["Edit"].isEnabled()
    QTest.mouseDClick(book, Qt.MouseButton.LeftButton)
    assert window.crumb_names()[-1] == "The Black Pool Coven"


def test_a_card_linked_from_opens_its_record_with_a_click(app: QApplication) -> None:
    window = _window(_coven_saga(), "coven")
    click(_card(_page(window), "Keep"))
    assert window.crumb_names()[-1] == "Keep"


def test_a_story_it_is_in_opens_with_a_click(app: QApplication) -> None:
    window = _window(_coven_saga(), "coven")
    click(_card(_page(window), "The Hollow Crown"))
    assert window.crumb_names()[-1] == "The Hollow Crown"


def test_a_story_it_is_in_shows_the_note_on_its_link(app: QApplication) -> None:
    window = _window(_coven_saga(), "coven")
    assert "the culprits" in _texts(_card(_page(window), "The Hollow Crown"))


def test_a_double_click_on_a_link_s_card_opens_its_record(app: QApplication) -> None:
    window = _window(_coven_saga(), "coven")
    QTest.mouseDClick(_card(_page(window), "Soest"), Qt.MouseButton.LeftButton)
    assert window.crumb_names()[-1] == "Soest"


def test_a_place_opens_on_its_overview_with_its_regio(app: QApplication) -> None:
    saga = everything_saga()
    place = saga.neighbour("siebengebirge")
    assert place is not None
    page = NeighbourPage(saga, place, PALETTES[0])
    assert page.chapters()[0] == "Overview"
    assert {"Summary", "Regio", "Links"} <= set(_texts(page.codex.chapter(0)))


def test_rows_pointing_back_have_no_verbs(app: QApplication) -> None:
    saga = _coven_saga()
    coven = saga.neighbour("coven")
    assert coven is not None
    page = NeighbourPage(saga, coven, PALETTES[0])
    overview = page.codex.chapter(0)
    for title in ("Linked from", "In stories"):
        with pytest.raises(AssertionError):
            section_buttons(overview, title)


def test_a_seat_that_may_only_read_sees_no_verbs_on_a_neighbour_s_overview(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    saga = _coven_saga()
    coven = saga.neighbour("coven")
    assert coven is not None
    monkeypatch.setattr(seat, "read_only", lambda part="": True)
    page = NeighbourPage(saga, coven, PALETTES[0])
    overview = page.codex.chapter(0)
    assert "Links" in _texts(overview)
    assert [
        b.text().strip()
        for b in overview.findChildren(QPushButton)
        if b.objectName() == "edit"
    ] == []


def test_cross_the_threshold_sits_on_a_place_s_overview(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    saga = everything_saga()
    place = saga.neighbour("siebengebirge")
    assert place is not None
    monkeypatch.setattr(threshold_forms, "offers", lambda _saga, _place: True)
    ran: list[Command] = []
    page = NeighbourPage(saga, place, PALETTES[0], ran.append)
    crossing = section_buttons(page.codex.chapter(0), "Regio")[threshold_forms.TITLE]
    click(crossing)
    assert ran, "Cross the Threshold runs its form"
    regio = page.codex.chapter(page.chapters().index("Regio"))
    assert threshold_forms.TITLE not in [
        b.text().strip() for b in regio.findChildren(QPushButton)
    ]


def test_a_custom_has_no_empty_chapter_of_its_kind(app: QApplication) -> None:
    saga = everything_saga()
    custom = saga.neighbour("weavers_peace")
    assert custom is not None
    page = NeighbourPage(saga, custom, PALETTES[0])
    assert page.chapters()[:2] == ["Overview", "Standing"]
    assert "Custom" not in page.chapters()
