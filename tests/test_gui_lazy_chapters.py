"""A record's page builds only the chapter on show: the one it opens at
(the first, the one reopened after an edit, or Find's spot). Every other
chapter is built when first turned to, and once."""

from __future__ import annotations

import os
from collections.abc import Callable

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel, QWidget
from sagas import _sample_saga_with_covenant
from support import everything_saga

from ars_magica_manager import saga_index, storage
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.covenant import CovenantPage
from ars_magica_manager.gui.help import HelpPage
from ars_magica_manager.gui.laboratory import LaboratoryPage
from ars_magica_manager.gui.region import NeighbourPage
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.gui.tribunal import TribunalPage
from ars_magica_manager.gui.widgets import Codex
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Character
from ars_magica_manager.page_summary import Summary


@pytest.fixture(scope="module")
def app() -> QApplication:
    found = QApplication.instance()
    return found if isinstance(found, QApplication) else QApplication([])


def _counting(built: list[str], name: str) -> Callable[[], QWidget]:
    """A chapter builder that notes each time it builds."""

    def build() -> QWidget:
        built.append(name)
        return QLabel(name)

    return build


def _codex(built: list[str], names: tuple[str, ...]) -> Codex:
    codex = Codex(PALETTES[0], Summary("Page"))
    for name in names:
        codex.add(name, "season", _counting(built, name))
    return codex


def test_a_page_reopened_at_a_chapter_builds_only_that_one(
    app: QApplication,
) -> None:
    built: list[str] = []
    codex = _codex(built, ("Overview", "Diary", "People"))
    codex.open_chapter("Diary")
    codex.show()
    app.processEvents()
    assert built == ["Diary"]
    assert codex.pages.currentWidget() is codex.chapter(1)


def test_a_page_opens_at_its_first_chapter_and_builds_it_alone(
    app: QApplication,
) -> None:
    built: list[str] = []
    codex = _codex(built, ("Overview", "Diary", "People"))
    codex.show()
    app.processEvents()
    assert built == ["Overview"]


def test_opening_a_chapter_builds_it_before_the_page_shows(
    app: QApplication,
) -> None:
    """A page turned to a chapter (an edit reopening it, a test reading it)
    has it built at once, and no other."""
    built: list[str] = []
    codex = _codex(built, ("Overview", "Diary", "People"))
    codex.open_chapter("Diary")
    assert built == ["Diary"]
    shown = codex.pages.currentWidget()
    assert isinstance(shown, QLabel) and shown.text() == "Diary"


def test_a_chapter_is_built_on_its_first_turn_and_only_once(
    app: QApplication,
) -> None:
    built: list[str] = []
    codex = _codex(built, ("Overview", "Diary", "People"))
    codex.show()
    app.processEvents()
    for name in ("People", "Overview", "People"):
        codex.open_chapter(name)
        app.processEvents()
    assert built == ["Overview", "People"]
    shown = codex.pages.currentWidget()
    assert isinstance(shown, QLabel) and shown.text() == "People"


def test_a_chapter_that_fails_to_build_is_tried_again_on_the_next_turn(
    app: QApplication,
) -> None:
    built: list[str] = []
    tries = iter((RuntimeError("stale data"), None))

    def flaky() -> QWidget:
        failed = next(tries)
        if failed is not None:
            raise failed
        built.append("Diary")
        return QLabel("Diary")

    codex = _codex(built, ("Overview",))
    codex.add("Diary", "season", flaky)
    codex.settle()
    with pytest.raises(RuntimeError):
        codex.chapter(1)
    shown = codex.chapter(1)
    assert isinstance(shown, QLabel) and shown.text() == "Diary"


def test_the_chapter_on_show_built_before_the_page_settles_stays_on_show(
    app: QApplication,
) -> None:
    """Find reading the chapter on show of a page not yet settled sees the
    chapter itself, and the page shows it."""
    built: list[str] = []
    codex = _codex(built, ("Overview", "Diary", "People"))
    codex.rail.setCurrentRow(1)
    chapter = codex.chapter(1)
    assert codex.pages.currentWidget() is chapter


def test_a_chapter_asked_for_before_the_page_shows_is_built_then(
    app: QApplication,
) -> None:
    """Find chooses a row on a page not yet shown: its chapter is built
    for it, and no other."""
    built: list[str] = []
    codex = _codex(built, ("Overview", "Diary", "People"))
    codex.open_chapter("People")
    chapter = codex.chapter(2)
    assert isinstance(chapter, QLabel) and chapter.text() == "People"
    codex.show()
    app.processEvents()
    assert built == ["People"]


# The desktop: a lord's and a character's page, opened as the storyguide
# opens them. A chapter not yet turned to has none of its words or lists.


def _words(page: QWidget) -> str:
    return "\n".join(label.text() for label in page.findChildren(QLabel))


def _on_show(page: QWidget) -> str:
    codex = getattr(page, "codex", None)
    assert isinstance(codex, Codex)
    return codex.chapters()[codex.rail.currentRow()]


def _character_window() -> tuple[MainWindow, CharacterSheet]:
    saga = _sample_saga_with_covenant()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.show_character("char1")
    page = window.page()
    assert isinstance(page, CharacterSheet)
    return window, page


def test_a_lord_opens_on_the_overview_and_turns_to_the_rest(app: QApplication) -> None:
    saga = everything_saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_neighbour("gottfried")
    page = window.page()
    assert isinstance(page, NeighbourPage)
    assert _on_show(page) == "Overview"
    assert "Archbishop of Cologne" in _words(page)
    assert "owes the Archbishop" not in _words(page)  # Secrets, not turned to
    page.codex.open_chapter("Secrets")
    assert "owes the Archbishop" in _words(page)


def test_a_character_opens_on_description_and_turns_to_hermetic_magic(
    app: QApplication,
) -> None:
    _window, page = _character_window()
    assert _on_show(page) == "Description"
    assert not hasattr(page, "spell_view")  # Hermetic Magic, not turned to
    page.open_chapter("Hermetic Magic")
    assert page.spell_view.model().rowCount() == 1  # complete when turned to


def test_an_edit_reopens_the_chapter_it_was_on_alone(app: QApplication) -> None:
    window, page = _character_window()
    page.open_chapter("Diary")
    window.redraw()  # as every edit does
    again = window.page()
    assert isinstance(again, CharacterSheet) and again is not page
    assert _on_show(again) == "Diary"
    assert hasattr(again, "calendar")
    assert not hasattr(again, "spell_view") and not hasattr(again, "ability_table")


def test_switching_to_a_character_without_the_chapter_builds_one_chapter(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    """From a magus's Hermetic Magic to a companion, who has none: the
    companion opens where they were last left, and only that is built."""
    saga = _sample_saga_with_covenant()
    saga.characters.append(
        Character(id="comp1", name="Alys", type="companion", covenant_id="cov1")
    )
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.show_character("comp1")
    page = window.page()
    assert isinstance(page, CharacterSheet)
    page.open_chapter("Diary")
    window.show_character("char1")
    page = window.page()
    assert isinstance(page, CharacterSheet)
    page.open_chapter("Hermetic Magic")
    described: list[str] = []
    real = CharacterSheet._description

    def counting(sheet: CharacterSheet) -> QWidget:
        described.append(sheet.character.id)
        return real(sheet)

    monkeypatch.setattr(CharacterSheet, "_description", counting)
    window.switch_to("comp1")
    again = window.page()
    assert isinstance(again, CharacterSheet) and again.character.id == "comp1"
    assert _on_show(again) == "Diary"
    assert described == []  # the first chapter, never on show


def test_find_reaches_a_spell_in_a_chapter_not_yet_built(app: QApplication) -> None:
    window, _page = _character_window()
    window.open_saga("test_saga")
    assert window.saga is not None
    spell = next(e for e in saga_index.entries(window.saga) if e.kind == "Spell")
    window.open_entry(spell)
    page = window.page()
    assert isinstance(page, CharacterSheet)
    assert _on_show(page) == "Hermetic Magic"
    chosen = page.spell_view.selectionModel().selectedRows()
    assert [row.data() for row in chosen] == [spell.name]
    assert not hasattr(page, "calendar")  # the Diary, never turned to


# A covenant, a laboratory and a Tribunal: the same, for the other record
# pages (each passes its chapters to the Codex as builders).


def _covenant_window() -> tuple[MainWindow, CovenantPage]:
    saga = _sample_saga_with_covenant()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_covenant("cov1")
    page = window.page()
    assert isinstance(page, CovenantPage)
    return window, page


def test_a_covenant_opens_on_its_overview_and_turns_to_its_seasons(
    app: QApplication,
) -> None:
    _window, page = _covenant_window()
    assert _on_show(page) == "Overview"
    assert not hasattr(page, "timeline")  # Seasons, not turned to
    page.codex.open_chapter("Seasons")
    assert page.timeline.model().rowCount() > 0  # complete when turned to


def test_a_laboratory_opens_on_its_totals_and_turns_to_its_seasons(
    app: QApplication,
) -> None:
    saga = _sample_saga_with_covenant()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_laboratory("lab1")
    page = window.page()
    assert isinstance(page, LaboratoryPage)
    assert _on_show(page) == "Lab Totals"
    assert page.totals_view is not None
    assert not hasattr(page, "calendar")  # Seasons, not turned to
    page.codex.open_chapter("Seasons")
    assert page.calendar.view.model().rowCount() > 0


def test_a_tribunal_opens_on_its_roster_and_builds_its_treasury_when_turned_to(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    built: list[str] = []
    for name in ("_roster", "_history", "_treasury"):
        real = getattr(TribunalPage, name)

        def counting(
            page: TribunalPage,
            real: Callable[[TribunalPage], QWidget] = real,
            name: str = name,
        ) -> QWidget:
            built.append(name)
            return real(page)

        monkeypatch.setattr(TribunalPage, name, counting)
    saga = everything_saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_tribunal(saga.tribunals[0].id)
    page = window.page()
    assert isinstance(page, TribunalPage)
    assert _on_show(page) == "Roster"
    assert built == ["_roster"]
    page.codex.open_chapter("Treasury")
    page.codex.open_chapter("Roster")
    page.codex.open_chapter("Treasury")
    assert built == ["_roster", "_treasury"]


def test_find_reaches_a_covenant_book_in_a_chapter_not_yet_built(
    app: QApplication,
) -> None:
    """A book's row on its covenant's Library, as Find's spot names it."""
    window, _page = _covenant_window()
    window.open_saga("test_saga")
    assert window.saga is not None
    book = next(b for b in window.saga.books if b.owner_kind == "covenant")
    covenant = window.saga.covenants[0]
    window.open_entry(
        saga_index.Entry(
            saga_index.Ref("covenants", covenant.id, covenant.name),
            book.name,
            "Book",
            spot=saga_index.Spot(saga_index.BOOKS, book.id),
        )
    )
    page = window.page()
    assert isinstance(page, CovenantPage)
    assert _on_show(page) == "Library"
    assert book.name in _words(page)
    assert not hasattr(page, "timeline")  # Seasons, never turned to


def test_an_edit_reopens_the_covenant_chapter_it_was_on_alone(
    app: QApplication,
) -> None:
    window, page = _covenant_window()
    page.codex.open_chapter("Library")
    window.redraw()  # as every edit does
    again = window.page()
    assert isinstance(again, CovenantPage) and again is not page
    assert _on_show(again) == "Library"
    assert not hasattr(again, "timeline")


def test_help_on_a_reopened_chapter_is_that_chapter_s(app: QApplication) -> None:
    window, page = _character_window()
    page.open_chapter("Hermetic Magic")
    window.redraw()
    window.help.click()
    shown = window.page()
    assert isinstance(shown, HelpPage)
    assert shown.topic_id == "tab-hermetic"
