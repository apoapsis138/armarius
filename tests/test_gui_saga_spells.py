"""The Spells chapter on Saga Content: browsing, sorting, filtering, reading in
the Inspector, Help, and adding, editing and deleting the saga's own spells."""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Any

import pytest
from conftest import new_saga, writer_on
from gui_kit import (
    NO_PACKS,
    answers,
    app_fixture,
    button_of,
    buttons_of,
    click_rail,
    click_row,
    pick,
    press,
    press_on,
    rows,
    sagas_fixture,
    typed,
    window_fixture,
    words,
)
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTableView,
    QWidget,
)
from sources_kit import pack, with_sources

from armarius.commands import Applied, Desk, SwitchSource
from armarius.gui.content_page import SAGA_CONTENT, SagaContentPage
from armarius.gui.form_window import FormWindow
from armarius.gui.help import HelpPage
from armarius.gui.notice import Notice
from armarius.gui.window import MainWindow
from armarius.port import saga_content_view
from armarius.records import Character, SagaDate, SagaInfo, TakenEntry
from armarius.seats import Viewer
from armarius.store import SagaReader

__all__ = ["app_fixture", "sagas_fixture", "window_fixture"]

ANA = Viewer("ana", "player")
INFO = SagaInfo(name="Matrix", date=SagaDate(year=1220, month=3, day=1))
LONG_TEXT = "Arcane wards circle the covenant spring for a full year. " * 20
AEGIS: dict[str, Any] = {
    "id": "practice:aegis_old_well",
    "kind": "spell",
    "name": "Aegis of the Old Well",
    "technique": "rego",
    "form": "vim",
    "level": 20,
    "range": "Touch",
    "duration": "Year",
    "target": "Boundary",
    "ritual": True,
    "text": LONG_TEXT.strip(),
    "summary": "Protects the covenant's well for a year.",
    "book": "Practice Pack",
    "page": 12,
    "verified": False,
}
OUT_SPELL: dict[str, Any] = {
    "id": "vale:hidden_tide",
    "kind": "spell",
    "name": "Hidden Tide",
    "technique": "rego",
    "form": "aquam",
    "level": 15,
    "range": "Voice",
    "duration": "Concentration",
    "target": "Individual",
    "ritual": False,
    "text": "Stirs distant waters.",
    "book": "The Vale",
    "verified": False,
}


def _page(window: MainWindow) -> SagaContentPage:
    shown = window.page()
    assert isinstance(shown, SagaContentPage)
    return shown


def _open_spells(window: MainWindow, path: Path) -> SagaContentPage:
    window.open_saga(path)
    window.open_page(SAGA_CONTENT)
    shown = _page(window)
    click_rail(shown.codex, "Spells")
    return shown


def _table(within: QWidget) -> QTableView:
    (table,) = within.findChildren(QTableView)
    return table


def _spell_names(within: QWidget) -> list[str]:
    model = _table(within).model()
    return [str(model.index(r, 0).data()) for r in range(model.rowCount())]


def _combo(within: QWidget, name: str) -> QComboBox:
    return next(
        box for box in within.findChildren(QComboBox) if box.accessibleName() == name
    )


def _search(within: QWidget) -> QLineEdit:
    return next(box for box in within.findChildren(QLineEdit) if box.placeholderText())


def _press_chip(within: QWidget, label: str) -> None:
    button = next(b for b in within.findChildren(QPushButton) if b.text() == label)
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)


def _inspected(page: SagaContentPage) -> str:
    return html.unescape(re.sub(r"<[^>]*>", "", "\n".join(words(page.codex.inspector))))


def _saga_with_in_and_out_sources(sagas: Path) -> Path:
    path = new_saga(sagas, info=INFO)
    pp = pack(sagas, AEGIS)
    vale = pack(sagas, OUT_SPELL, name="vale")
    with_sources(path, sagas, ("PP", "Practice Pack", pp), ("HV", "The Vale", vale))
    with SagaReader.open(path) as saga:
        vale_id = next(s.id for s in saga.saga_sources() if s.prefix == "vale")
    with writer_on(path) as writer:
        off = SwitchSource(actor=Desk(), source_id=vale_id, in_play=False)
        assert isinstance(writer.submit(off).result(10), Applied)
    return path


def _assert_filters_and_sort(
    shown: SagaContentPage, chapter: QWidget, total: int
) -> None:
    _press_chip(chapter, "Ritual")
    assert _spell_names(chapter) == ["Aegis of the Old Well"]
    assert f"1 of {total}" in words(chapter)
    _press_chip(chapter, "Formulaic")
    formulaic = _spell_names(chapter)
    assert "Aegis of the Old Well" not in formulaic and len(formulaic) == total - 1
    _combo(chapter, "Technique").setCurrentText("Muto")
    muto = _spell_names(chapter)
    assert "Aura of Ennobled Presence" in muto and "Agony of the Beast" not in muto
    _combo(chapter, "Form").setCurrentText("Imaginem")
    muim = _spell_names(chapter)
    assert "Aura of Ennobled Presence" in muim and "Lungs of the Fish" not in muim
    _combo(chapter, "Book").setCurrentText("PP")
    assert _spell_names(chapter) == []
    _combo(chapter, "Book").setCurrentText("DE")
    assert "Aura of Ennobled Presence" in _spell_names(chapter)
    press_on(chapter, "Clear filters")
    assert len(_spell_names(chapter)) == total

    search = _search(chapter)
    search.setText("supernatural illumination")
    assert _spell_names(chapter) == ["Aura of Ennobled Presence"]
    assert f"1 of {total}" in words(chapter)
    search.setText("zzznope")
    assert "Nothing matches." in words(chapter) and f"0 of {total}" in words(chapter)
    assert shown.codex.inspector.title.text() == "Saga Content"
    assert "Choose anything" in shown.codex.inspector.body.text()
    search.clear()
    assert len(_spell_names(chapter)) == total

    header = _table(chapter).horizontalHeader()
    level_x = header.sectionViewportPosition(2) + header.sectionSize(2) // 2
    QTest.mouseClick(
        header.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(level_x, 8)
    )
    model = _table(chapter).model()
    levels = [int(model.index(r, 2).data()) for r in range(model.rowCount())]
    assert levels == sorted(levels) or levels == sorted(levels, reverse=True)


@pytest.mark.shows("tab/content/Spells")
@pytest.mark.shows("tab/content/Spells | Spells > Search and filter bar")
@pytest.mark.shows("tab/content/Spells | Spells > Clear filters")
@pytest.mark.shows(
    "tab/content/Spells | Inspector: spell description, parameters and summaries"
)
def test_spells_chapter_lists_sorts_filters_and_inspects_spells(
    window: MainWindow, sagas: Path
) -> None:
    shown = _open_spells(window, _saga_with_in_and_out_sources(sagas))
    chapter = shown.codex.pages.currentWidget()
    assert chapter is not None
    assert not chapter.findChildren(QSpinBox)
    assert all(not cb.isVisibleTo(chapter) for cb in chapter.findChildren(QCheckBox))

    names = _spell_names(chapter)
    total = len(names)
    assert names[0] == "Aegis of the Old Well" and "Aura of Ennobled Presence" in names
    assert "Hidden Tide" not in names and f"{total} of {total}" in words(chapter)
    assert "The Saga's Spells" in words(shown)

    click_row(chapter, "Aura of Ennobled Presence")
    said = _inspected(shown)
    assert "Muto Imaginem 10" in said and "Range: Touch" in said
    assert "Duration: Sun" in said and "Target: Individual" in said
    assert "Source: DE" in said and "more forceful" in said
    assert "Ars Magica Definitive Edition, p. 350" in said
    assert not button_of(shown, "Edit", "spells").isEnabled()
    assert not button_of(shown, "Delete", "spells").isEnabled()

    click_row(chapter, "Aegis of the Old Well")
    said = _inspected(shown)
    assert AEGIS["summary"] in said and "Arcane wards" not in said
    press_on(shown.codex.inspector, "More")
    reading = shown.codex.inspector.reading.window
    assert "Arcane wards" in "\n".join(words(reading))
    reading.close()

    _assert_filters_and_sort(shown, chapter, total)

    window.help.open()
    help_page = window.page()
    assert isinstance(help_page, HelpPage)
    assert "Every spell available in this saga" in help_page.page.toPlainText()
    window.help.close()


def _add_mist_spell(box: QDialog) -> None:
    assert isinstance(box, FormWindow) and "Kind" not in rows(box)
    typed(box, "Name", "Wandering Mist")
    pick(box, "Technique", "creo")
    pick(box, "Form", "auram")
    typed(box, "Level", "10")
    desc = rows(box)["Description"]
    assert isinstance(desc, QPlainTextEdit)
    desc.setPlainText("A pale mist rises over the fen.")
    press(box, "Save")


def _edit_mist_spell(box: QDialog) -> None:
    assert isinstance(box, FormWindow)
    typed(box, "Name", "Drifting Mist")
    typed(box, "Level", "15")
    press(box, "Save")


@pytest.mark.shows("tab/content/Spells | Spells > The spells")
def test_storyguide_adds_edits_and_deletes_saga_spells(
    window: MainWindow, sagas: Path
) -> None:
    magus = Character(
        id="ch-flamma",
        name="Flamma",
        type="magus",
        known=True,
        spells=(TakenEntry(id="practice:aegis_old_well"),),
    )
    path = new_saga(sagas, magus, info=INFO)
    with_sources(path, sagas, ("PP", "Practice Pack", pack(sagas, AEGIS)))
    _open_spells(window, path)

    def refuse_held(box: QDialog) -> None:
        assert isinstance(box, Notice) and "Flamma" in "\n".join(words(box))

    def confirm_delete(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert "No character has it." in "\n".join(words(box))
        press(box, "Delete")

    titles = answers(
        window, _add_mist_spell, _edit_mist_spell, refuse_held, confirm_delete
    )
    press_on(_page(window), "Add")
    chapter = _page(window).codex.pages.currentWidget()
    assert chapter is not None and "Wandering Mist" in _spell_names(chapter)
    header = words(_page(window))
    assert header[header.index("The Saga's Spells") + 1] == "2"

    click_row(chapter, "Wandering Mist")
    assert button_of(_page(window), "Edit", "spells").isEnabled()
    assert button_of(_page(window), "Delete", "spells").isEnabled()
    press_on(_page(window), "Edit", "spells")
    chapter = _page(window).codex.pages.currentWidget()
    assert chapter is not None and "Drifting Mist" in _spell_names(chapter)
    assert "Creo Auram 15" in _inspected(_page(window))

    with SagaReader.open(path) as saga:
        before_counter, before_sources = saga.change_counter, saga.saga_sources()
    click_row(chapter, "Aegis of the Old Well")
    press_on(_page(window), "Delete")
    chapter = _page(window).codex.pages.currentWidget()
    assert chapter is not None and "Aegis of the Old Well" in _spell_names(chapter)
    with SagaReader.open(path) as saga:
        assert (saga.change_counter, saga.saga_sources()) == (
            before_counter,
            before_sources,
        )

    click_row(chapter, "Drifting Mist")
    press_on(_page(window), "Delete")
    chapter = _page(window).codex.pages.currentWidget()
    assert chapter is not None and "Drifting Mist" not in _spell_names(chapter)
    assert titles == [
        "Add a Spell",
        "Edit Wandering Mist",
        "Delete Aegis of the Old Well",
        "Delete Drifting Mist?",
    ]


def test_player_sees_spells_chapter_without_edit_controls(
    window: MainWindow, sagas: Path
) -> None:
    path = new_saga(sagas, info=INFO)
    pp = pack(sagas, AEGIS)
    with_sources(path, sagas, ("PP", "Practice Pack", pp))
    window.open_saga(path)
    tried: list[object] = []
    with SagaReader.open(path) as saga:
        view = saga_content_view(saga, ANA, window.loaded_catalog())
    shown = SagaContentPage(view, window.palette_, tried.append, NO_PACKS)
    assert shown.codex.open_chapter("Spells")
    assert not ({"Add", "Edit", "Delete"} & set(buttons_of(shown, "spells")))
    assert "Clear filters" in buttons_of(shown, "spells")
    chapter = shown.codex.pages.currentWidget()
    assert chapter is not None and "Aegis of the Old Well" in _spell_names(chapter)
    click_row(chapter, "Aegis of the Old Well")
    assert "Rego Vim 20" in _inspected(shown) and not tried
