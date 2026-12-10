"""Take Harm on the desktop (health.harm_fields drawn by FieldsDialog): an
injury opens Quick, its Advanced pill shows What it comes from, How much it
covers and Armour protects, and the choice is kept on this computer for the
next time."""

from __future__ import annotations

import os
import random

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

from ars_magica_manager import form_spec, health
from ars_magica_manager.commands import Form
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.forms import FieldsDialog
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.models import Character, Saga

ADVANCED_ROWS = ("harm_from", "coverage", "armour")


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _opened(app: QApplication) -> FieldsDialog:
    murion = Character(id="m", name="Murion", type="magus")
    saga = Saga(id="s", name="S", characters=[murion])
    step = health.take_harm_form(saga, murion, random.Random(1))
    assert isinstance(step, Form)
    shown = FieldsDialog(
        step.title,
        form_spec.with_advanced(step.dialog_fields(), step.help_id or step.title),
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


def test_an_injury_opens_quick_and_advanced_shows_the_rest_next_time_too(
    app: QApplication,
) -> None:
    dialog = _opened(app)
    for key in ("kind", "preset", "bonus"):
        assert _row_shown(dialog, key), key
    for key in ADVANCED_ROWS:
        assert not _row_shown(dialog, key), key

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
