"""Cast a Spell on the desktop (forms/cast_spell.py drawn by FieldsDialog):
it opens Quick, its Advanced pill shows Aimed, Arcane Connection, Aura and
Aura realm, and the choice is kept on this computer for the next time."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

from ars_magica_manager import commands, form_spec
from ars_magica_manager.forms import cast_spell
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.forms import FieldsDialog
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.models import (
    ArtScore,
    Character,
    Covenant,
    KnownSpell,
    Saga,
    Spell,
)
from ars_magica_manager.rules.xp import art_xp

ADVANCED_ROWS = ("aimed", "arcane", "aura", "aura_realm")


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _opened(app: QApplication) -> FieldsDialog:
    magus = Character(
        id="m",
        name="Murion",
        type="magus",
        covenant_id="c",
        arts={"creo": ArtScore(xp=art_xp(5)), "ignem": ArtScore(xp=art_xp(5))},
        spells_known=[KnownSpell("bolt")],
    )
    saga = Saga(
        id="s",
        name="S",
        covenants=[Covenant(id="c", saga_id="s", name="Keep", aura=3)],
        characters=[magus],
        spells=[Spell("bolt", "Pilum of Fire", "Creo", "Ignem", level=20)],
    )
    step = cast_spell.cast_form(saga, magus)
    assert isinstance(step, commands.Form)
    shown = FieldsDialog(
        step.title,
        form_spec.with_advanced(step.fields(), step.help_id or step.title),
        PALETTES[0],
        validate=step.validate,
        live=step.live,
        save_label=step.save_label,
    )
    shown.show()
    app.processEvents()
    return shown


def _pill(dialog: FieldsDialog) -> QPushButton:
    pill = dialog.inputs[form_spec.ADVANCED].findChild(QPushButton)
    assert isinstance(pill, QPushButton)
    return pill


def _row_shown(dialog: FieldsDialog, key: str) -> bool:
    label, _widget = dialog.rows[key]
    return label.isVisibleTo(dialog)


def test_it_opens_quick_and_advanced_shows_the_rest_next_time_too(
    app: QApplication,
) -> None:
    dialog = _opened(app)
    for key in ("caster", "how", "target", "calm"):
        assert _row_shown(dialog, key), key
    for key in ADVANCED_ROWS:
        assert not _row_shown(dialog, key), key
    assert "Casting Score 13 + stress die" in dialog.live_line.text()

    QTest.mouseClick(_pill(dialog), Qt.MouseButton.LeftButton)
    app.processEvents()

    for key in ADVANCED_ROWS:
        assert _row_shown(dialog, key), key
    dialog.close()

    again = _opened(app)
    assert _pill(again).isChecked()
    for key in ADVANCED_ROWS:
        assert _row_shown(again, key), key
    again.close()
