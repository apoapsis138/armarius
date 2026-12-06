"""A covenant's own page names its aura (DE pp. 179, 183): the header's
aura seal carries its figure and realm in words as well as paint, so the
page read as text finds it, whatever the realm and with no aura set."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
from support import everything_saga

from ars_magica_manager.gui.covenant import CovenantPage
from ars_magica_manager.gui.figures import Seal
from ars_magica_manager.gui.themes import PALETTES

P = PALETTES[0]


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    return application


def _seal_names(realm: str, aura: int) -> list[str]:
    saga = everything_saga()
    covenant = saga.covenants[0]
    covenant.aura_realm, covenant.aura, covenant.boons_hooks = realm, aura, []
    covenant.in_creation = False
    page = CovenantPage(saga, covenant.id, P, lambda _id: None, lambda _id: None)
    return [seal.accessibleName() for seal in page.header.findChildren(Seal)]


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize(
    ("realm", "aura", "named"),
    [
        ("Magic", 4, "Magic Aura 4"),
        ("Faerie", 2, "Faerie Aura 2"),
        ("Magic", 0, "Magic Aura 0"),
    ],
)
def test_the_covenant_page_names_its_aura_in_words(
    realm: str, aura: int, named: str
) -> None:
    assert named in _seal_names(realm, aura)
