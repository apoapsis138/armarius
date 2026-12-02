"""Every place the More registry (and menu_forms.PLACES) declares is one a
desktop page asks for: walking each page's every chapter, the page asks
the Placer for each spot (or draws the action itself, asking lives_at), so
no placed action is left without a button."""

from __future__ import annotations

import os
from typing import Any

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
from support import everything_saga

from ars_magica_manager import chronicle, storage, viewing, virtual_tabletop
from ars_magica_manager.actions import NodeKind
from ars_magica_manager.forms import menu as menu_forms
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Session

#: Places the walk can't reach in this saga, each with why.
ONLY_SOMETIMES = {
    # Only a seated player's saga page lists their own characters.
    (NodeKind.SAGA, "Your Characters"),
    # Only a character with covers or personae shows the section.
    (NodeKind.CHARACTER, "Covers"),
    # No page of its own: the desktop's Creatures are the saga page's.
    (NodeKind.BESTIARY, "Creatures"),
}

#: Places the desktop doesn't draw yet, each with what stands in meanwhile.
NOT_DRAWN_YET = {
    # Roll by Characteristics: the sheet's Roll by Abilities chooses any
    # Characteristic meanwhile.
    (NodeKind.CHARACTER, "Characteristics"),
}


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _every_chapter(window: MainWindow) -> None:
    codex = getattr(window.page(), "codex", None)
    if codex is not None:
        for name in codex.chapters():
            codex.open_chapter(name)


def test_every_declared_place_is_asked_for(app: Any, monkeypatch: Any) -> None:
    asked: set[tuple[NodeKind, str]] = set()
    placed, lives_at = menu_forms.placed, menu_forms.lives_at

    def spy_placed(page: Any, spot: str) -> Any:
        asked.add((page.kind, spot))
        return placed(page, spot)

    def spy_lives_at(action: str, kind: NodeKind, spot: str) -> bool:
        asked.add((kind, spot))
        return lives_at(action, kind, spot)

    monkeypatch.setattr(menu_forms, "placed", spy_placed)
    monkeypatch.setattr(menu_forms, "lives_at", spy_lives_at)
    # The preview's Chronicle chapter, and Now playing on a Session under way.
    virtual_tabletop.set_on(True)
    saga = everything_saga()
    saga.sessions.append(Session("tonight"))
    chronicle.begin(saga, saga.sessions[-1], by=viewing.HOST)
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_saga(saga.id)
    _every_chapter(window)
    for covenant_id in [*(c.id for c in saga.covenants), None]:
        window.open_covenant(covenant_id)
        _every_chapter(window)
    for character in saga.characters:
        window.show_character(character.id)
        _every_chapter(window)
    for lab in saga.laboratories:
        window.open_laboratory(lab.id)
        _every_chapter(window)
    declared = {place for places in menu_forms.PLACES.values() for place in places}
    missing = declared - asked - ONLY_SOMETIMES - NOT_DRAWN_YET
    assert sorted(f"{kind.name}: {spot}" for kind, spot in missing) == []
    # An exception that is drawn after all comes off its list.
    assert sorted(f"{k.name}: {s}" for k, s in NOT_DRAWN_YET & asked) == []
