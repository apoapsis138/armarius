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
from ars_magica_manager.models import SKETCH, Attitude, Covenant, Saga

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
        # An older save's blank realm is Magic, as the rules take it.
        ("", 0, "Magic Aura 0"),
    ],
)
def test_the_covenant_page_names_its_aura_in_words(
    realm: str, aura: int, named: str
) -> None:
    assert named in _seal_names(realm, aura)


@pytest.mark.usefixtures("app")
def test_its_loyalty_and_season_seals_are_named_in_words_too() -> None:
    saga = everything_saga()
    covenant = saga.covenants[0]
    page = CovenantPage(saga, covenant.id, P, lambda _id: None, lambda _id: None)
    names = [seal.accessibleName() for seal in page.header.findChildren(Seal)]
    assert any(name.startswith("Loyalty ") for name in names), names
    assert f"{covenant.covenant_season} covenant" in names
    covenant.covenant_season = ""
    page = CovenantPage(saga, covenant.id, P, lambda _id: None, lambda _id: None)
    names = [seal.accessibleName() for seal in page.header.findChildren(Seal)]
    assert "No covenant season" in names


@pytest.mark.usefixtures("app")
def test_a_sketch_covenant_s_attitude_seal_names_whom_it_is_toward() -> None:
    arnhaven = Covenant(id="arn", saga_id="s", name="Arnhaven")
    fengheld = Covenant(
        id="fen",
        saga_id="s",
        name="Fengheld",
        detail=SKETCH,
        played=False,
        attitudes=[Attitude("arn", 2)],
    )
    saga = Saga(id="s", name="S", covenants=[arnhaven, fengheld])
    page = CovenantPage(saga, "fen", P, lambda _id: None, lambda _id: None)
    toward = [
        seal
        for seal in page.header.findChildren(Seal)
        if seal.accessibleName().startswith("Toward Arnhaven: ")
    ]
    assert len(toward) == 1
    assert toward[0].accessibleDescription() == toward[0].toolTip()
