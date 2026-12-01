"""The desktop's text keeps to its type roles: a field's label in the book
face at the label size or larger, typed text and a table's figures in the
plain UI face (gui/style/tokens.py)."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QStandardItemModel
from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QLineEdit, QSpinBox

from ars_magica_manager.form_spec import DialogField
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.figures import fact_grid
from ars_magica_manager.gui.forms import FieldsDialog
from ars_magica_manager.gui.style import tokens
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.gui.widgets import fill_ledger, ledger_table, table_view
from ars_magica_manager.gui.window import dress_application
from ars_magica_manager.references import Fact
from ars_magica_manager.style import fonts
from ars_magica_manager.tables import Table


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    assert isinstance(application, QApplication)
    dress_application(application, PALETTES[0])
    return application


@pytest.mark.usefixtures("app")
def test_a_field_label_is_the_book_face_at_eleven_points_or_more() -> None:
    dialog = FieldsDialog(
        "Add a Weapon", [DialogField("name", "Name", "text", "")], PALETTES[0]
    )
    label, _shown = dialog.rows["name"]
    assert isinstance(label, QLabel)
    assert label.font().family() == fonts.SERIF
    assert label.font().pointSizeF() >= 11


@pytest.mark.usefixtures("app")
def test_typed_text_and_ledgers_are_the_ui_face() -> None:
    dialog = FieldsDialog(
        "Add a Weapon", [DialogField("name", "Name", "text", "")], PALETTES[0]
    )
    line = dialog.inputs["name"]
    assert isinstance(line, QLineEdit)
    assert line.font().family() == fonts.UI
    view = table_view(
        Table(["Item", "Cost"], [["Sword", "12"]]), PALETTES[0], lambda _key: None
    )
    model = view.model()
    assert isinstance(model, QStandardItemModel)
    assert model.item(0, 0).font().family() == fonts.SERIF  # a name is a value
    assert model.item(0, 1).font().family() == fonts.UI  # a figure is data
    ledger = ledger_table(["Item", "Cost"], PALETTES[0])
    fill_ledger(ledger, [("sword", ["Sword", "12"])])
    name, cost = ledger.item(0, 0), ledger.item(0, 1)
    assert name is not None and name.font().family() == fonts.SERIF
    assert cost is not None and cost.font().family() == fonts.UI


@pytest.mark.usefixtures("app")
def test_typed_numbers_and_choices_show_in_the_data_face() -> None:
    for box in (QSpinBox(), QComboBox()):
        box.ensurePolished()
        font = box.font()
        assert (font.family(), font.pointSizeF(), font.italic()) == (
            fonts.UI,
            tokens.DATA.size,
            False,
        ), type(box).__name__


@pytest.mark.usefixtures("app")
def test_a_small_caps_fact_label_is_the_book_face_at_eleven_points_or_more() -> None:
    grid = fact_grid([Fact("Covenant", "Rabenstein")], PALETTES[0])
    label = next(w for w in grid.findChildren(QLabel) if w.text() == "Covenant")
    assert label.font().family() == fonts.SERIF
    assert label.font().pointSizeF() >= 11
