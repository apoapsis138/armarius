"""The right-click menu and `Delete` key on the lists of a character's sheet
and of Saga Content."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from conftest import new_saga
from gui_kit import (
    FLAMMA,
    NO_PACKS,
    answers,
    app_fixture,  # noqa: F401
    click_rail,
    menu_of,
    pick_in_menu,
    row_menu,
    saga,
    sagas_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMenu, QWidget
from sources_kit import CITED, MARSH_BORN, pack, with_sources

from armarius.gui.content_page import SAGA_CONTENT, SagaContentPage
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.port import saga_content_view
from armarius.records import PersonalityTrait, Reputation, Secret, TakenEntry
from armarius.seats import Viewer
from armarius.store import SagaReader

LINE = "---"
ANA = Viewer("ana", "player")
FROST = {
    **CITED,
    "id": "practice:readers",
    "kind": "magical_tradition",
    "name": "Frost-Readers",
    "text": "Seers who read the coming year in the ice.",
}
AEGIS = {
    **CITED,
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
    "text": "Wards the well for a year.",
}


def _keys_to(shown: QWidget, name: str) -> QWidget:
    """Open the menu of the row called `name`: what takes its keys."""
    menu = row_menu(shown, name)
    assert menu is not None
    owner = menu.parentWidget()
    menu.close()
    return owner


def _delete_asks(window: MainWindow, shown: QWidget, name: str) -> None:
    target = _keys_to(shown, name)
    target.setFocus()
    asked = answers(window, lambda box: box.reject())
    QTest.keyClick(target, Qt.Key.Key_Delete)
    assert len(asked) == 1, name


def _chapter(window: MainWindow, name: str) -> QWidget:
    codex = window.page().findChild(Codex)
    assert codex is not None
    click_rail(codex, name)
    shown = codex.pages.currentWidget()
    assert shown is not None
    return shown


def test_every_list_on_a_sheet_has_a_row_menu_and_the_delete_key(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    held = replace(
        FLAMMA,
        owner="ana",
        virtues_and_flaws=(
            TakenEntry(id="vf_tough", copy_id="a"),
            TakenEntry(id="vf_weak_characteristics", copy_id="b"),
        ),
        personality_traits=(PersonalityTrait(name="Brave", score=2),),
        reputations=(Reputation(content="Wise", type="local", bad=False, xp=15),),
        secrets=(Secret(id="s-1", title="Debt", text="Owes the miller."),),
    )
    path = saga(sagas, records=(held,))
    window.open_saga(path)
    window.open_character(held.id)

    def menus() -> dict[str, list[str]]:
        found: dict[str, list[str]] = {}
        for chapter, name in (
            ("Description", "Brave"),
            ("Description", "Wise"),
            ("Abilities", "Awareness"),
            ("Virtues & Flaws", "Tough"),
            ("Virtues & Flaws", "Weak Characteristics"),
            ("Hermetic Magic", "Pilum of Fire"),
            ("Secrets", "Debt"),
        ):
            if window.page().findChild(Codex).chapters().count(chapter):
                found[name] = menu_of(_chapter(window, chapter), name)
        return found

    assert menus() == {
        "Brave": ["Edit", "Delete", "Roll", LINE, "Add"],
        "Wise": ["Edit", "Delete", "Roll", LINE, "Add", "Note a Deed"],
        "Awareness": ["Edit", "Delete", LINE, "Add"],
        "Tough": ["Delete", LINE, "Add"],
        "Weak Characteristics": ["Delete", LINE, "Add"],
        "Pilum of Fire": ["Delete"],
        "Debt": ["Edit", "Delete", "Reveal", LINE, "Add"],
    }

    for chapter, name in (
        ("Description", "Brave"),
        ("Description", "Wise"),
        ("Abilities", "Awareness"),
        ("Virtues & Flaws", "Tough"),
        ("Virtues & Flaws", "Weak Characteristics"),
        ("Hermetic Magic", "Pilum of Fire"),
        ("Secrets", "Debt"),
    ):
        _delete_asks(window, _chapter(window, chapter), name)

    for chapter, name in (("Description", "Brave"), ("Virtues & Flaws", "Tough")):
        target = _keys_to(_chapter(window, chapter), name)
        for key, held_down in (
            (Qt.Key.Key_Menu, Qt.KeyboardModifier.NoModifier),
            (Qt.Key.Key_F10, Qt.KeyboardModifier.ShiftModifier),
        ):
            QTest.keyClick(target, key, held_down)
            menu = QApplication.activePopupWidget()
            assert isinstance(menu, QMenu), name
            menu.close()

    asked = answers(window, lambda box: box.reject())
    pick_in_menu(_chapter(window, "Description"), "Brave", "Roll")
    assert len(asked) == 1

    assert window.saga is not None
    window.saga.writer.admit("ana", "player")
    monkeypatch.setattr(window, "viewer", Viewer("ana", "player"))
    window.redraw()
    assert menus() == {
        "Brave": ["Edit", "Delete", "Roll", LINE, "Add"],
        "Wise": ["Roll"],
        "Awareness": ["Edit", "Delete", LINE, "Add"],
        "Tough": [],
        "Weak Characteristics": [],
        "Pilum of Fire": ["Delete"],
    }


def test_every_list_on_saga_content_has_a_row_menu_and_the_delete_key(
    window: MainWindow, sagas: Path
):
    path = new_saga(sagas)
    held = pack(sagas, MARSH_BORN, AEGIS, FROST)
    with_sources(path, sagas, ("PP", "Practice Pack", held))
    window.open_saga(path)
    window.open_page(SAGA_CONTENT)
    rows_of = {
        "Books": ("Practice Pack", "Remove", "New Source"),
        "House Rules": ("Marsh-Born", "Delete", "Add"),
        "Spells": ("Aegis of the Old Well", "Delete", "Add"),
        "Traditions": ("Frost-Readers", "Delete", "Add"),
    }
    for chapter, (name, takes_off, add) in rows_of.items():
        shown = _chapter(window, chapter)
        assert menu_of(shown, name) == ["Edit", takes_off, LINE, add], chapter
        _delete_asks(window, shown, name)
    # A second pass: offscreen, an Add box keeps the keyboard after it closes.
    for chapter, (name, _, add) in rows_of.items():
        asked = answers(window, lambda box: box.reject())
        pick_in_menu(_chapter(window, chapter), name, add)
        assert len(asked) == 1, chapter
    assert menu_of(_chapter(window, "Traditions"), "Beast Masters") == ["Add"]

    with SagaReader.open(path) as reader:
        view = saga_content_view(reader, ANA, window.loaded_catalog())
    seated = SagaContentPage(view, window.palette_, lambda _: None, NO_PACKS)
    for chapter, (name, _, _) in rows_of.items():
        assert seated.codex.open_chapter(chapter)
        shown = seated.codex.pages.currentWidget()
        assert shown is not None
        assert menu_of(shown, name) == [], chapter
