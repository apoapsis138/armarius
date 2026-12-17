from __future__ import annotations

import os
from typing import Any

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QMenu, QPushButton, QWidget

from ars_magica_manager import form_spec
from ars_magica_manager.form_spec import DialogField, ListEditor
from ars_magica_manager.forms import ability
from ars_magica_manager.gui.forms import FieldsDialog
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.handout_layout import Preview


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    return application


def _fields(*, founder: str = "") -> list[DialogField]:
    return [
        DialogField("name", "Name", "text", "Keepers of the Carved Stones"),
        DialogField("founder", "Founder", "text", founder, optional=True),
        DialogField("culture", "Culture", "text", "", optional=True),
        DialogField(
            "tribunal",
            "Favored Tribunal",
            "select",
            None,
            options=[("Loch Leglean", "loch-leglean"), ("Rhine", "rhine")],
            allow_blank=True,
            optional=True,
        ),
    ]


def _open(app: QApplication, fields: list[DialogField]) -> FieldsDialog:
    dialog = FieldsDialog("New Tradition", fields, PALETTES[0])
    dialog.show()
    app.processEvents()
    return dialog


def _row_shown(dialog: FieldsDialog, key: str) -> bool:
    label, _widget = dialog.rows[key]
    return label.isVisibleTo(dialog)


def _add_button(dialog: FieldsDialog) -> QPushButton:
    button = dialog.findChild(QPushButton, "add-section")
    assert isinstance(button, QPushButton)
    return button


def _remove_button(dialog: FieldsDialog, key: str) -> QPushButton:
    button = dialog.removers[key]
    assert isinstance(button, QPushButton)
    return button


def _menu_labels(dialog: FieldsDialog, app: QApplication) -> list[str]:
    QTest.mouseClick(_add_button(dialog), Qt.MouseButton.LeftButton)
    app.processEvents()
    labels = [action.text() for action in dialog.section_menu.actions()]
    dialog.section_menu.close()
    return labels


def _choose(dialog: FieldsDialog, app: QApplication, label: str) -> None:
    QTest.mouseClick(_add_button(dialog), Qt.MouseButton.LeftButton)
    app.processEvents()
    action = next(a for a in dialog.section_menu.actions() if a.text() == label)
    action.trigger()
    dialog.section_menu.close()
    app.processEvents()


def _buttons(dialog: FieldsDialog) -> list[QWidget]:
    row = dialog.buttons_row
    found: list[QWidget] = []
    for at in range(row.count()):
        item = row.itemAt(at)
        if item is not None and (widget := item.widget()) is not None:
            found.append(widget)
    return found


def test_a_form_with_no_optional_field_has_only_cancel_and_save(
    app: QApplication,
) -> None:
    dialog = _open(app, [DialogField("name", "Name", "text", "Ash")])

    assert dialog.findChild(QPushButton, "add-section") is None
    assert _buttons(dialog) == [dialog.cancel, dialog.save]
    assert dialog.removers == {}
    assert _row_shown(dialog, "name")


def test_add_a_section_sits_at_the_left_of_the_buttons(app: QApplication) -> None:
    dialog = _open(app, _fields())

    assert _buttons(dialog) == [_add_button(dialog), dialog.cancel, dialog.save]
    assert _add_button(dialog).text() == "Add a section…"
    assert not _add_button(dialog).autoDefault()


def test_an_empty_optional_field_is_hidden_and_offered(app: QApplication) -> None:
    dialog = _open(app, _fields())

    assert _row_shown(dialog, "name")
    assert not _row_shown(dialog, "culture")
    assert _menu_labels(dialog, app) == ["Founder", "Culture", "Favored Tribunal"]


def test_an_optional_field_holding_a_value_opens_shown_with_its_remove_mark(
    app: QApplication,
) -> None:
    dialog = _open(app, _fields(founder="Drest of the Mouth"))

    assert _row_shown(dialog, "founder")
    assert _remove_button(dialog, "founder").isVisibleTo(dialog)
    assert _remove_button(dialog, "founder").text() == "×"
    assert _menu_labels(dialog, app) == ["Culture", "Favored Tribunal"]


def test_an_added_section_is_filled_and_saved(app: QApplication) -> None:
    dialog = _open(app, _fields())

    _choose(dialog, app, "Culture")
    assert _row_shown(dialog, "culture")
    culture = dialog.inputs["culture"]
    assert isinstance(culture, QLineEdit)
    assert culture.hasFocus() or dialog.focusWidget() is culture
    QTest.keyClicks(culture, "Pictish")
    QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)

    assert dialog.values["culture"] == "Pictish"
    assert dialog.values["founder"] == ""


def test_removing_a_section_blanks_it_hides_it_and_offers_it_again(
    app: QApplication,
) -> None:
    dialog = _open(app, _fields(founder="Drest of the Mouth"))

    QTest.mouseClick(_remove_button(dialog, "founder"), Qt.MouseButton.LeftButton)
    app.processEvents()

    assert not _row_shown(dialog, "founder")
    assert "Founder" in _menu_labels(dialog, app)
    QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
    assert dialog.values["founder"] == ""


@pytest.mark.parametrize("typed", ["", "-"])
def test_clearing_a_whole_number_that_opened_at_0_is_a_change(
    app: QApplication, typed: str
) -> None:
    dialog = _open(app, [DialogField("bonus", "Bonus", "int", 0)])
    box = dialog.inputs["bonus"]
    assert isinstance(box, QLineEdit)

    box.setText(typed)

    assert dialog.unsaved()


def test_a_section_added_then_removed_leaves_nothing_unsaved(
    app: QApplication,
) -> None:
    dialog = _open(app, _fields())

    _choose(dialog, app, "Favored Tribunal")
    combo_value = dialog.inputs["tribunal"]
    dialog.set_value("tribunal", "rhine")
    assert dialog.unsaved()
    QTest.mouseClick(_remove_button(dialog, "tribunal"), Qt.MouseButton.LeftButton)
    app.processEvents()

    assert combo_value is dialog.inputs["tribunal"]
    assert not dialog.unsaved()


def test_a_list_section_opens_shown_and_removing_it_empties_the_list(
    app: QApplication,
) -> None:
    editor = ListEditor(row=str, entry=lambda _item: None)
    dialog = _open(
        app,
        [
            DialogField("name", "Name", "text", "Keepers"),
            DialogField(
                "virtues",
                "Suggested Virtues",
                "picker",
                ["Second Sight"],
                items=editor,
                optional=True,
            ),
        ],
    )

    assert _row_shown(dialog, "virtues")
    QTest.mouseClick(_remove_button(dialog, "virtues"), Qt.MouseButton.LeftButton)
    app.processEvents()

    assert not _row_shown(dialog, "virtues")
    QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
    assert dialog.values["virtues"] == []


def test_an_existing_form_draws_as_before(app: QApplication) -> None:
    fields = ability.ability_fields(None)
    dialog = _open(app, fields)

    assert _buttons(dialog) == [dialog.cancel, dialog.save]
    assert dialog.findChildren(QMenu) == []
    assert list(dialog.rows) == [f.key for f in fields if f.kind != "toggle"]
    assert all(_row_shown(dialog, f.key) for f in fields if f.show_if is None)


def test_add_a_section_stays_leftmost_beside_a_preview(app: QApplication) -> None:
    def no_preview(_values: dict[str, Any]) -> Preview:
        raise AssertionError("not drawn")

    dialog = FieldsDialog("New Tradition", _fields(), PALETTES[0], preview=no_preview)

    assert _buttons(dialog)[0] is _add_button(dialog)


def test_an_ampersand_in_a_section_s_name_is_listed_as_itself(
    app: QApplication,
) -> None:
    dialog = _open(
        app,
        [
            DialogField("name", "Name", "text", "Keepers"),
            DialogField("arts", "Arts & Abilities", "text", "", optional=True),
        ],
    )

    QTest.mouseClick(_add_button(dialog), Qt.MouseButton.LeftButton)
    action = dialog.section_menu.actions()[0]
    dialog.section_menu.close()

    assert action.iconText() == "Arts & Abilities"


def test_removing_a_section_leaves_the_fields_it_suggests_alone(
    app: QApplication,
) -> None:
    dialog = _open(
        app,
        [
            DialogField("name", "Name", "text", "Keepers"),
            DialogField(
                "founder",
                "Founder",
                "text",
                "Drest",
                optional=True,
                fills=lambda values: {"name": f"House of {values['founder']}"},
            ),
        ],
    )

    QTest.mouseClick(_remove_button(dialog, "founder"), Qt.MouseButton.LeftButton)
    app.processEvents()

    name = dialog.inputs["name"]
    assert isinstance(name, QLineEdit)
    assert name.text() == "Keepers"


def test_after_removing_a_section_the_keyboard_is_on_add_a_section(
    app: QApplication,
) -> None:
    dialog = _open(app, _fields(founder="Drest"))
    dialog.activateWindow()

    QTest.mouseClick(_remove_button(dialog, "founder"), Qt.MouseButton.LeftButton)
    app.processEvents()

    assert dialog.focusWidget() is _add_button(dialog)


def test_an_advanced_section_is_offered_only_with_advanced_on(
    app: QApplication,
) -> None:
    fields = form_spec.with_advanced(
        [
            DialogField("name", "Name", "text", "Keepers"),
            DialogField("lore", "Lore", "text", "", optional=True, advanced=True),
            DialogField("culture", "Culture", "text", "", optional=True),
        ],
        "optional-sections-test",
    )
    dialog = _open(app, fields)

    assert _menu_labels(dialog, app) == ["Culture"]
    dialog.set_value(form_spec.ADVANCED, True)
    assert _menu_labels(dialog, app) == ["Lore", "Culture"]


def test_a_section_emptied_by_hand_opens_hidden_next_time(
    app: QApplication,
) -> None:
    dialog = _open(app, _fields(founder="Drest"))
    founder = dialog.inputs["founder"]
    assert isinstance(founder, QLineEdit)
    founder.clear()
    QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)

    again = _open(app, _fields(founder=dialog.values["founder"]))

    assert _row_shown(dialog, "founder")
    assert not _row_shown(again, "founder")
    assert "Founder" in _menu_labels(again, app)


def test_with_every_section_added_add_a_section_hides(app: QApplication) -> None:
    dialog = _open(app, _fields())

    for label in ("Founder", "Culture", "Favored Tribunal"):
        _choose(dialog, app, label)

    assert not _add_button(dialog).isVisibleTo(dialog)
    QTest.mouseClick(_remove_button(dialog, "culture"), Qt.MouseButton.LeftButton)
    app.processEvents()
    assert _add_button(dialog).isVisibleTo(dialog)
