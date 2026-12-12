"""Opening a saga that holds magi a content pack generated before the
packs built them by the creation rules asks, once, whether to convert
them all or pick which."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel

from ars_magica_manager import corrected_magi, packs, storage, transfer
from ars_magica_manager.form_spec import DialogField
from ars_magica_manager.forms.corrected_magi import MAGUS_KEY, SELECT_KEY, TITLE
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.forms import ConfirmDialog, FieldsDialog
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Saga

RHINE_TITLE = "Guardians of the Forests: The Rhine Tribunal"
PICK = "Pick who to convert"
DONT_ASK = "Don't ask again"
KEEP = "Keep them"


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


def _by_name(saga: Saga) -> dict:
    return {c.name: c for c in storage.load_saga(saga.id).characters}


@pytest.fixture
def saga(app: QApplication) -> Saga:
    return _saga()


def test_the_offer_asks_to_convert_all_or_pick_saying_how_many(saga: Saga):
    shown: list[ConfirmDialog] = []

    def look(dialog: ConfirmDialog) -> int:
        shown.append(dialog)
        return 0

    for _ in _open(saga, look):
        pass
    dialog = shown[0]
    assert dialog.windowTitle() == TITLE
    text = dialog.question
    assert "There are 2 NPCs from 1 book that aren't current." in text
    assert "You can't undo a conversion." in text
    assert [b.text() for b in dialog.others] == [DONT_ASK, PICK]


def test_convert_all_converts_every_old_magus_and_keeps_the_old_copies(saga: Saga):
    for _ in _open(saga, "Convert all", KEEP):
        pass
    by_name = _by_name(saga)
    assert by_name["Murion"].creation_xp and by_name["Caprea"].creation_xp
    assert "Murion (before correction)" in by_name
    assert storage.load_saga(saga.id).corrected_magi_answered == corrected_magi.OFFER


def test_after_converting_it_asks_whether_to_keep_the_old_copies(saga: Saga):
    shown: list[ConfirmDialog] = []

    def look(dialog: ConfirmDialog) -> int:
        shown.append(dialog)
        return 0

    for _ in _open(saga, "Convert all", look):
        pass
    assert shown[0].question.startswith("Keep the 2 old copies?")
    assert [b.text() for b in shown[0].others] == [KEEP]
    assert "Murion (before correction)" in _by_name(saga)


def test_delete_them_removes_the_old_copies(saga: Saga):
    for _ in _open(saga, "Convert all", "Delete them"):
        pass
    by_name = _by_name(saga)
    assert by_name["Murion"].creation_xp
    assert not any(n.endswith(corrected_magi.BEFORE) for n in by_name)


def test_pick_lists_the_magi_under_their_book_with_select_all(saga: Saga):
    shown: list[FieldsDialog] = []

    def look(dialog: FieldsDialog) -> int:
        shown.append(dialog)
        return 0

    for _ in _open(saga, PICK, look):
        pass
    dialog = shown[0]
    texts = [f"{f.label} {f.value}" for f in dialog.fields]
    assert any(RHINE_TITLE in text for text in texts)
    select = [f for f in dialog.fields if f.key.startswith(SELECT_KEY)]
    assert [f.label for f in select] == ["[b]Select all[/]"]
    magi = [f for f in dialog.fields if f.key.startswith(MAGUS_KEY)]
    assert sorted(f.label for f in magi) == ["Caprea", "Murion"]
    assert not any(f.value for f in magi)
    assert select[0].fills is not None
    assert set(select[0].fills({select[0].key: True}).values()) == {True}
    assert dialog.live is not None
    assert dialog.live({}) == (
        "0 of 2 will be converted. The rest keep the copy you have."
    )


def test_convert_selected_converts_only_the_ticked_magus(saga: Saga):
    for _ in _open(saga, PICK, {_murion_key(saga): True}, "Keep it"):
        pass
    by_name = _by_name(saga)
    assert by_name["Murion"].creation_xp
    assert not by_name["Caprea"].creation_xp
    assert storage.load_saga(saga.id).corrected_magi_answered == 0, (
        "Caprea is offered again next time"
    )


def test_cancel_changes_nothing_and_asks_again_next_time(saga: Saga):
    for _ in _open(saga, None):
        pass
    saved = storage.load_saga(saga.id)
    assert saved.corrected_magi_answered == 0
    for _, asked in _open(saga, None):
        assert len(asked) == 1


def test_dont_ask_again_converts_nothing_and_stops_the_offer(saga: Saga):
    for _ in _open(saga, DONT_ASK):
        pass
    saved = storage.load_saga(saga.id)
    assert saved.corrected_magi_answered == corrected_magi.OFFER
    assert not any(c.name.endswith(corrected_magi.BEFORE) for c in saved.characters)
    for _, asked in _open(saga):
        assert asked == []


def test_an_info_field_draws_markup_only_when_it_asks(app: QApplication):
    dialog = FieldsDialog(
        "Test",
        [
            DialogField("plain", "", "info", "[dim]as typed[/]"),
            DialogField("rich", "", "info", "[b]Bold[/]", rich=True),
        ],
        PALETTES[0],
    )
    formats = [
        (label.text(), label.textFormat())
        for label in dialog.findChildren(QLabel)
        if "typed" in label.text() or "Bold" in label.text()
    ]
    assert [f for t, f in formats if t == "as typed"] != [Qt.TextFormat.RichText]
    assert [t for t, _ in formats if "typed" in t] == ["as typed"]
    assert [f for t, f in formats if "Bold" in t] == [Qt.TextFormat.RichText]
    dialog.close()
