"""Opening a saga that holds magi a content pack generated before the
packs built them by the creation rules asks, once, which to replace."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering
from PySide6.QtWidgets import QApplication

from ars_magica_manager import corrected_magi, packs, storage, transfer
from ars_magica_manager.forms.corrected_magi import DONT_ASK, MAGUS_KEY
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.forms import FieldsDialog
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Saga

RHINE_TITLE = "Guardians of the Forests: The Rhine Tribunal"


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _saga() -> Saga:
    """The Rhine pack imported, Murion and Caprea as the packs built them
    before the correction."""
    saga = Saga(id="corrected", name="Corrected")
    data = transfer.read(packs.SHIPPED_DIR / "rhine.amm.json")
    transfer.apply(saga, transfer.plan_import(saga, data))
    for character in saga.characters:
        if character.name in {"Murion", "Caprea"}:
            character.creation_xp = []
            character.arts = {}
    storage.save_saga(saga)
    return saga


def _murion_key(saga: Saga) -> str:
    return MAGUS_KEY + next(c.id for c in saga.characters if c.name == "Murion")


def _open(saga: Saga, *answers: object) -> Iterator[tuple[MainWindow, list]]:
    window = MainWindow(saga_ids=[saga.id])
    asked = answering(window, *answers)
    window.show()
    QApplication.processEvents()
    yield window, asked
    window.close()
    window.deleteLater()
    QApplication.processEvents()


@pytest.fixture
def saga(app: QApplication) -> Saga:
    return _saga()


def test_the_offer_lists_the_old_magi_under_their_book_none_ticked(saga: Saga):
    shown: list[FieldsDialog] = []

    def look(dialog: FieldsDialog) -> int:
        shown.append(dialog)
        return 0

    for _, asked in _open(saga, look):
        assert len(asked) == 1
    dialog = shown[0]
    assert dialog.windowTitle() == "Corrected magi from your content packs"
    texts = [f"{f.label} {f.value}" for f in dialog.fields]
    assert any(RHINE_TITLE in text for text in texts)
    magi = [f for f in dialog.fields if f.key.startswith(MAGUS_KEY)]
    assert sorted(f.label for f in magi) == ["Caprea", "Murion"]
    assert not any(f.value for f in magi)
    assert dialog.live is not None
    assert (
        dialog.live({}) == "0 of 2 will be replaced. The rest keep the copy you have."
    )
    assert dialog.live({_murion_key(saga): True}).startswith("1 of 2 ")


def test_replace_ticked_swaps_only_the_ticked_magus(saga: Saga):
    for window, _ in _open(saga, {_murion_key(saga): True}):
        assert window.saga is not None
    saved = storage.load_saga(saga.id)
    by_name = {c.name: c for c in saved.characters}
    assert by_name["Murion"].creation_xp
    assert "Murion (before correction)" in by_name
    assert not by_name["Caprea"].creation_xp
    assert saved.corrected_magi_answered == corrected_magi.OFFER


def test_not_now_changes_nothing_and_asks_again_next_time(saga: Saga):
    for _ in _open(saga, None):
        pass
    saved = storage.load_saga(saga.id)
    assert saved.corrected_magi_answered == 0
    assert len(corrected_magi.offered(saved)) == 2
    for _, asked in _open(saga, None):
        assert len(asked) == 1


def test_dont_ask_again_alone_replaces_nothing_and_stops_the_offer(saga: Saga):
    for _ in _open(saga, {DONT_ASK: True}):
        pass
    saved = storage.load_saga(saga.id)
    assert saved.corrected_magi_answered == corrected_magi.OFFER
    assert not any(c.name.endswith(corrected_magi.BEFORE) for c in saved.characters)
    for _, asked in _open(saga):
        assert asked == []
