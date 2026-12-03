"""A story on the desktop: its page opening on its Overview (the records
it Involves as cards that open them, its latest chapter's link to its
Diary), Take Up the Tale and Resolve on its own page, and a covenant
Diary's Story Event line opening the story it names."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, buttons, click, section_buttons
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget
from sagas import _sample_saga_with_covenant, everything_saga

from ars_magica_manager import seat, storage, stories, story_lines, viewing
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.covenant import CovenantPage
from ars_magica_manager.gui.forms import MenuDrop
from ars_magica_manager.gui.overview import _Overview
from ars_magica_manager.gui.region import NeighbourPage
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.gui.widgets import ClickableCard
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import CHAPTER, Favour, Link, Neighbour


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _window() -> tuple[MainWindow, str]:
    """The sample saga, its covenant played, with a Tale begun by a Story
    Event line in its Diary; the Tale's id."""
    saga = _sample_saga_with_covenant()
    covenant = saga.covenants[0]
    covenant.played = True
    story, _line = story_lines.make(saga, covenant, "The Miller's Daughter")
    storage.save_saga(saga)
    return MainWindow(saga_ids=[saga.id]), story.id


def _saved_story(window: MainWindow, story_id: str):
    assert window.saga is not None
    found = storage.load_saga(window.saga.id).neighbour(story_id)
    assert found is not None
    return found


def test_take_up_the_tale_on_a_story_s_page_writes_a_chapter(app: QApplication) -> None:
    window, story_id = _window()
    window.open_neighbour(story_id)
    page = window.page()
    assert isinstance(page, NeighbourPage)
    page.codex.open_chapter("Manage")  # More's actions
    answering(window, {"words": "We met the miller."})
    (take_up,) = buttons(page, "Take Up the Tale")
    take_up.click()
    saved = _saved_story(window, story_id)
    assert saved.details["diary"][-1]["text"] == "We met the miller."
    assert window.saga is not None
    chapter = storage.load_saga(window.saga.id).covenants[0].diary[-1]
    assert (chapter.category, chapter.story_id) == (CHAPTER, story_id)


def test_resolve_on_a_story_s_page_tells_it_and_asks_how_it_ended(
    app: QApplication,
) -> None:
    window, story_id = _window()
    window.open_neighbour(story_id)
    page = window.page()
    assert isinstance(page, NeighbourPage)
    page.codex.open_chapter("Manage")  # More's actions
    asked = answering(window, True, {"words": "She wed the miller."})
    (resolve,) = buttons(page, "Resolve")
    resolve.click()
    assert [d.windowTitle() for d in asked][1].startswith("How the Tale Ended")
    saved = _saved_story(window, story_id)
    assert stories.is_told(saved)
    assert saved.details["diary"][-1]["text"] == "She wed the miller."
    # A told story is resolved no more.
    page = window.page()
    assert page is not None and buttons(page, "Resolve") == []


def _crown_window() -> MainWindow:
    """The Hollow Crown of everything_saga, led by the archbishop and
    involving Soest too, with a chapter written, open on its page."""
    saga = everything_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    crown.links += [Link("neighbours", "soest"), Link("neighbours", "cologne")]
    crown.details["lead"] = "neighbours:cologne"
    crown.details["diary"] = [
        {"year": 1219, "season": "Spring", "text": "They met the king."}
        | {"chapter": True}
    ]
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_neighbour("crown")
    return window


def _card(page: QWidget, name: str) -> ClickableCard:
    return next(
        card
        for card in page.findChildren(ClickableCard)
        if any(label.text() == name for label in card.findChildren(QLabel))
    )


def _texts(widget: QWidget) -> list[str]:
    return [label.text() for label in widget.findChildren(QLabel)]


def test_a_story_opens_on_its_overview_and_stages_has_no_facts_head(
    app: QApplication,
) -> None:
    window = _crown_window()
    page = window.page()
    assert isinstance(page, NeighbourPage)
    assert page.chapters()[0] == "Overview"
    assert page.codex.rail.currentRow() == 0
    overview = page.codex.chapter(0)
    assert "Where it stands" in _texts(overview)
    assert "Antagonist" in _texts(overview)
    stages = page.codex.chapter(page.chapters().index("Stages"))
    assert "Antagonist" not in _texts(stages)
    assert "Movement" not in _texts(stages)


def test_open_on_involves_opens_the_chosen_card_s_record(app: QApplication) -> None:
    window = _crown_window()
    page = window.page()
    assert isinstance(page, NeighbourPage)
    # The Overview's Involves, not the Links chapter's table.
    open_button = section_buttons(page.codex.chapter(0), "Involves")["Open"]
    assert not open_button.isEnabled()
    _card(page, "Soest").clicked()
    assert open_button.isEnabled()
    open_button.click()
    assert window.crumb_names()[-1] == "Soest"


def _saved_crown(window: MainWindow) -> Neighbour:
    assert window.saga is not None
    found = storage.load_saga(window.saga.id).neighbour("crown")
    assert found is not None
    return found


def _involves(window: MainWindow) -> dict[str, QPushButton]:
    page = window.page()
    assert isinstance(page, NeighbourPage)
    return section_buttons(page.codex.chapter(0), "Involves")


def test_a_click_chooses_a_card_for_edit_and_delete_and_shows_it_in_the_inspector(
    app: QApplication,
) -> None:
    window = _crown_window()
    page = window.page()
    assert isinstance(page, NeighbourPage)
    verbs = _involves(window)
    assert set(verbs) == {"Add Link", "Edit", "Delete", "Open"}
    assert not verbs["Edit"].isEnabled() and not verbs["Delete"].isEnabled()
    soest = _card(page, "Soest")
    click(soest)
    assert verbs["Edit"].isEnabled() and verbs["Delete"].isEnabled()
    assert soest.chosen and not _card(page, "Aeolus").chosen
    assert page.codex.inspector.title.text() == "Soest"
    assert "Town" in page.codex.inspector.body.text()


def test_add_link_on_the_overview_links_a_place(app: QApplication) -> None:
    window = _crown_window()
    asked = answering(window, "Place", {"target_id": "drachenfels", "note": "lair"})
    click(_involves(window)["Add Link"])
    assert isinstance(asked[0], MenuDrop)
    added = _saved_crown(window).links[-1]
    assert (added.kind, added.target_id, added.note) == (
        "places",
        "drachenfels",
        "lair",
    )


def test_edit_on_the_overview_changes_the_chosen_card_s_link(app: QApplication) -> None:
    window = _crown_window()
    page = window.page()
    assert isinstance(page, NeighbourPage)
    click(_card(page, "Soest"))
    answering(window, {"note": "its market"})
    click(_involves(window)["Edit"])
    notes = {k.target_id: k.note for k in _saved_crown(window).links}
    assert notes["soest"] == "its market"
    assert notes["cologne"] == ""


def test_delete_on_the_overview_takes_the_chosen_card_s_link_off(
    app: QApplication,
) -> None:
    window = _crown_window()
    page = window.page()
    assert isinstance(page, NeighbourPage)
    # The lead's card is first, though its Link is last: Delete takes the
    # Link of the card chosen.
    click(_card(page, "Archbishop of Cologne"))
    asked = answering(window, True)
    click(_involves(window)["Delete"])
    assert asked, "Delete asks first"
    assert [k.target_id for k in _saved_crown(window).links] == ["aeolus", "soest"]


def _story_linked(*links: Link) -> MainWindow:
    saga = everything_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    crown.links = list(links)
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_neighbour("crown")
    return window


def test_a_link_with_no_card_offers_no_edit_nor_delete(app: QApplication) -> None:
    window = _story_linked(Link("neighbours", "gone_from_the_saga"))
    verbs = _involves(window)
    assert set(verbs) == {"Add Link", "Edit", "Delete", "Open"}
    assert verbs["Edit"].isHidden() and verbs["Delete"].isHidden()


def test_one_card_for_a_record_linked_twice_is_chosen_and_deleted_whole(
    app: QApplication,
) -> None:
    window = _story_linked(
        Link("neighbours", "soest", "ally"), Link("neighbours", "soest", "debt")
    )
    verbs = _involves(window)
    # One card: it is the one, as the help says.
    assert verbs["Edit"].isEnabled() and verbs["Delete"].isEnabled()
    answering(window, True)
    click(verbs["Delete"])
    assert _saved_crown(window).links == []


def test_a_story_has_no_links_chapter_and_no_favours_unless_it_has_some(
    app: QApplication,
) -> None:
    window = _crown_window()
    page = window.page()
    assert isinstance(page, NeighbourPage)
    assert "Links" not in page.chapters()
    assert "Favours" not in [t.split(" (")[0] for t in _texts(page.codex.chapter(0))]


def test_a_story_with_favours_keeps_them_on_its_overview_with_their_verbs(
    app: QApplication,
) -> None:
    saga = everything_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    crown.favours = [Favour("Hid the king's crown")]
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_neighbour("crown")
    page = window.page()
    assert isinstance(page, NeighbourPage)
    favours = section_buttons(page.codex.chapter(0), "Favours")
    assert {"Add", "Edit", "Delete"} <= set(favours)
    answering(window, {"what": "Kept the ford"})
    click(favours["Edit"])
    assert [f.what for f in _saved_crown(window).favours] == ["Kept the ford"]


def test_a_story_s_favours_sit_right_under_involves(app: QApplication) -> None:
    saga = everything_saga()
    crown = saga.neighbour("crown")
    gottfried = saga.neighbour("gottfried")
    assert crown is not None and gottfried is not None
    crown.favours = [Favour("Hid the king's crown")]
    gottfried.links.append(Link("neighbours", "crown", "his doom"))
    page = NeighbourPage(saga, crown, PALETTES[0])
    [body] = page.codex.chapter(0).findChildren(_Overview)
    stack = body.layout()
    assert stack is not None
    parts = [stack.itemAt(i).widget() for i in range(stack.count())]
    titles = [set(_texts(part)) for part in parts if part is not None]

    def at(title: str) -> int:
        return next(i for i, found in enumerate(titles) if title in found)

    assert at("Involves") + 1 == at("Favours (1)")
    assert at("Favours (1)") < at("Linked from")


def test_a_seat_that_may_only_read_sees_no_verbs_on_the_overview(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    saga = everything_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    crown.favours = [Favour("Hid the king's crown")]
    monkeypatch.setattr(seat, "read_only", lambda part="": True)
    page = NeighbourPage(saga, crown, PALETTES[0])
    overview = page.codex.chapter(0)
    # Both sections are drawn, with no buttons beside either.
    assert {"Involves", "Favours (1)"} <= set(_texts(overview))
    assert [
        b.text().strip()
        for b in overview.findChildren(QPushButton)
        if b.objectName() == "edit"
    ] == []


def test_a_double_click_on_a_card_opens_its_record(app: QApplication) -> None:
    window = _crown_window()
    page = window.page()
    assert isinstance(page, NeighbourPage)
    card = _card(page, "Archbishop of Cologne")
    QTest.mouseDClick(card, Qt.MouseButton.LeftButton)
    assert window.crumb_names()[-1] == "Archbishop of Cologne"


def test_the_latest_chapter_s_link_opens_the_diary(app: QApplication) -> None:
    window = _crown_window()
    page = window.page()
    assert isinstance(page, NeighbourPage)
    [line] = [
        label
        for label in page.codex.chapter(0).findChildren(QLabel)
        if "They met the king." in label.text()
    ]
    line.linkActivated.emit("diary")
    assert page.chapters()[page.codex.rail.currentRow()] == "Diary"


def test_a_player_s_overview_has_no_clock_nor_lead_marker(app: QApplication) -> None:
    saga = everything_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    crown.known = True
    crown.links.append(Link("neighbours", "soest"))
    crown.details["lead"] = "neighbours:soest"
    viewing.use(viewing.TABLE_VIEWER, saga)
    try:
        page = NeighbourPage(saga, crown, PALETTES[0])
        words = " ".join(_texts(page.codex.chapter(0)))
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)
    assert "Stage reached" in words
    assert "Soest" in words
    assert "Clock" not in words and "■" not in words
    assert "Next" not in words
    assert "lead" not in words.lower()


def test_a_card_s_note_shows_as_typed(app: QApplication) -> None:
    saga = everything_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    crown.links = [Link("neighbours", "soest", "<old lair> by the river")]
    page = NeighbourPage(saga, crown, PALETTES[0])
    page.codex.open_chapter("Overview")
    [note] = [
        label
        for label in _card(page, "Soest").findChildren(QLabel)
        if "by the river" in label.text()
    ]
    assert note.textFormat() == Qt.TextFormat.PlainText


def test_an_undated_latest_chapter_still_opens_the_diary(app: QApplication) -> None:
    saga = everything_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    crown.details["diary"] = [{"text": "They met the king.", "chapter": True}]
    page = NeighbourPage(saga, crown, PALETTES[0])
    [line] = [
        label
        for label in page.codex.chapter(0).findChildren(QLabel)
        if "met the king." in label.text()
    ]
    assert 'href="diary"' in line.text()


def test_a_story_involving_no_one_says_so_at_any_width(app: QApplication) -> None:
    saga = everything_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    crown.links = []
    page = NeighbourPage(saga, crown, PALETTES[0])
    page.resize(1600, 900)
    page.show()
    QApplication.processEvents()
    page.resize(900, 700)
    QApplication.processEvents()
    assert "Involves no one yet: Add Link names a person, place or covenant." in _texts(
        page.codex.chapter(0)
    )
    page.close()


def test_a_diary_line_opens_the_story_it_names(app: QApplication) -> None:
    window, _story_id = _window()
    assert window.saga is not None
    window.open_covenant(window.saga.covenants[0].id)
    page = window.page()
    assert isinstance(page, CovenantPage)
    page.codex.open_chapter("Diary")
    line = next(
        card
        for card in page.findChildren(ClickableCard)
        if any(
            "The Miller's Daughter" in label.text()
            for label in card.findChildren(type(page.inspector.title))
        )
    )
    line.clicked()
    section_buttons(page, "Diary")["Open the Story"].click()
    assert isinstance(window.page(), NeighbourPage)
    assert window.crumb_names()[-1] == "The Miller's Daughter"
