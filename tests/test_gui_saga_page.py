"""A saga's own page on the desktop, offscreen: its chapters list what the port
hands over, and a card opens what it can."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from conftest import INFO
from gui_kit import (
    RECORDS,
    app_fixture,  # noqa: F401
    click_rail,
    saga,
    sagas_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QColor, QImage, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from armarius.gui.cards import ClickableCard
from armarius.gui.style.pieces import Card
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.records import Character
from armarius.store import SagaStore

LED = replace(INFO, storyguide="Alex", description="A young covenant.")
LEANDRO = Character(
    id="ch-leandro",
    name="Leandro",
    type="magus",
    house="house_criamon",
    covenant_id="cov-1",
    year_of_birth=1170,
)
RED, BLUE = QColor("#ff0000"), QColor("#0000ff")


def codex(window: MainWindow) -> Codex:
    found = window.page().findChild(Codex)
    assert found is not None
    return found


def chapter(window: MainWindow) -> QWidget:
    """The chapter on show."""
    shown = codex(window).pages.currentWidget()
    assert shown is not None
    return shown


def cards(page: QWidget) -> dict[str, ClickableCard]:
    return {card.accessibleName(): card for card in page.findChildren(ClickableCard)}


def drawn_on(card: QWidget) -> QPixmap:
    """The picture at the head of `card`."""
    return next(
        label.pixmap()
        for label in card.findChildren(QLabel)
        if not label.pixmap().isNull()
    )


def wide_portrait() -> bytes:
    """A PNG three times as wide as it is high, red but for its blue middle."""
    image = QImage(90, 30, QImage.Format.Format_RGB32)
    image.fill(RED)
    for x in range(30, 60):
        for y in range(30):
            image.setPixelColor(x, y, BLUE)
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")  # pyright: ignore[reportArgumentType, reportCallIssue]
    return bytes(buffer.data().data())


@pytest.mark.shows("page/saga")
@pytest.mark.shows("tab/saga/The Troupe")
@pytest.mark.shows("page/saga | Side rail of chapters")
@pytest.mark.shows("page/saga | Inspector panel")
@pytest.mark.shows("page/saga | Inspector fold grip")
@pytest.mark.shows("page/saga | Season panel at the rail's foot: medallion and date")
@pytest.mark.shows("page/saga | Saga header: storyguide and description")
@pytest.mark.shows("page/saga | Saga summary in the Inspector")
@pytest.mark.shows("page/saga | Inspector: storyguide name")
def test_the_troupe_lists_every_character_and_a_card_opens_their_sheet(
    window: MainWindow, sagas: Path
):
    path = saga(sagas, LED, (*RECORDS, LEANDRO))
    window.open_saga(path)

    assert window.crumb_names() == ["Sagas", "Durenmar"]
    assert codex(window).chapters() == ["The Troupe", "The Covenants"]
    shown = words(window.page())
    assert {"Storyguide Alex  ·  Spring 1220", "A young covenant."} <= set(shown)
    listed = words(chapter(window))
    assert "Characters (3)" in listed
    assert {"Magus of House Criamon", "Age 50"} <= set(listed)
    # The Inspector sums the saga up until something is chosen.
    beside = codex(window).inspector
    assert beside.title.text() == "Durenmar"
    assert "Storyguide Alex  ·  Spring 1220" in words(beside)
    QApplication.processEvents()  # a page just put in its layout is shown by it
    assert codex(window).inspector_pane.fold_button.isVisible()
    foot = codex(window).foot
    assert foot is not None and foot.accessibleName() == "Spring 1220"

    people = cards(chapter(window))
    assert list(people) == ["Aodhan", "Brigit", "Leandro"]
    people["Leandro"].setFocus()
    QTest.keyClick(people["Leandro"], Qt.Key.Key_Return)
    assert window.crumb_names() == ["Sagas", "Durenmar", "Leandro"]


@pytest.mark.shows("tab/saga/The Covenants")
@pytest.mark.shows("tab/saga/The Covenants | Covenant cards (listed only)")
@pytest.mark.shows("tab/saga/The Covenants | Unassigned Characters")
def test_the_covenants_lists_who_is_in_none_and_is_come_back_to(
    window: MainWindow, sagas: Path
):
    window.open_saga(saga(sagas, LED, (*RECORDS, LEANDRO)))
    click_rail(codex(window), "The Covenants")
    listed = words(chapter(window))
    assert {"Covenants (1)", "Durenmar", "Unassigned Characters (2)"} <= set(listed)

    # A covenant has no page yet, so its card is no button.
    [held] = [
        card
        for card in chapter(window).findChildren(Card)
        if not isinstance(card, ClickableCard)
    ]
    QTest.mouseClick(held, Qt.MouseButton.LeftButton)
    assert window.crumb_names() == ["Sagas", "Durenmar"]

    people = cards(chapter(window))
    assert list(people) == ["Aodhan", "Brigit"]
    QTest.mouseClick(people["Brigit"], Qt.MouseButton.LeftButton)
    assert window.crumb_names() == ["Sagas", "Durenmar", "Brigit"]
    window.back()
    assert codex(window).rail.currentItem().text() == "The Covenants"


@pytest.mark.shows("tab/saga/The Troupe | Character cards: portrait and detail line")
def test_a_portrait_is_cropped_to_its_middle_and_one_that_wont_draw_is_done_without(
    window: MainWindow, sagas: Path
):
    path = saga(sagas, LED)
    with SagaStore.open(path) as store, store.write() as tx:
        good = tx.keep_picture("portraits", wide_portrait())
        cut_short = tx.keep_picture("portraits", wide_portrait()[:40])
        tx.put(Character(id="ch-good", name="Good", portrait=good))
        tx.put(Character(id="ch-cut", name="Cut Short", portrait=cut_short))
    window.open_saga(path)

    people = cards(chapter(window))
    middle = drawn_on(people["Good"]).toImage()
    assert middle.width() == middle.height()
    assert {middle.pixelColor(x, 5).name() for x in (5, middle.width() - 5)} == {
        BLUE.name()
    }
    figure = drawn_on(people["Aodhan"]).toImage()
    assert drawn_on(people["Cut Short"]).toImage() == figure
