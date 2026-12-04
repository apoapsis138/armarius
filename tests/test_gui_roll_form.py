"""The Roll form on the desktop (forms/sheet_roll.py drawn by FieldsDialog):
its Advanced toggle is a filter pill above the fields that shows and hides
the Advanced rows and is kept on this computer; its Die is a row of tiles,
clicked or chosen with the arrows and Space; The roll at its foot follows
both."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from ars_magica_manager import (
    chronicle,
    commands,
    form_spec,
    viewing,
    virtual_tabletop,
)
from ars_magica_manager.form_spec import DialogField
from ars_magica_manager.forms import free_roll, sheet_roll
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.drawn_die import Die
from ars_magica_manager.gui.form_tiles import Tiles
from ars_magica_manager.gui.forms import FieldsDialog
from ars_magica_manager.gui.style.pieces import heading_ink
from ars_magica_manager.gui.themes import PALETTES, Palette
from ars_magica_manager.models import (
    Ability,
    Casting,
    Character,
    Characteristics,
    Saga,
    Session,
)
from ars_magica_manager.style import palettes as pal


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


@pytest.fixture
def dialog(app: QApplication) -> FieldsDialog:
    virtual_tabletop.set_on(True)
    saga = Saga(id="fengheld", name="Fengheld")
    aelfric = Character(id="aelfric", name="Aelfric", type="companion")
    aelfric.characteristics = Characteristics(strength=1)
    aelfric.abilities = [Ability("Athletics", xp=30, specialty="climbing")]
    saga.characters = [aelfric]
    saga.sessions = [
        Session("s1", castings=[Casting(player_id="ana", character_id="aelfric")])
    ]
    chronicle.begin(saga, saga.sessions[0], by=viewing.HOST)
    step = sheet_roll.roll_form(saga, aelfric, ability="Athletics")
    assert isinstance(step, commands.Form)
    shown = FieldsDialog(
        step.title,
        form_spec.with_advanced(step.fields(), step.help_id),
        PALETTES[0],
        validate=step.validate,
        live=step.live,
        inspector=step.inspector,
        save_label=step.save_label,
    )
    shown.show()
    app.processEvents()
    return shown


def _pill(dialog: FieldsDialog) -> QPushButton:
    pill = dialog.inputs["advanced"].findChild(QPushButton)
    assert isinstance(pill, QPushButton)
    return pill


def _tiles(dialog: FieldsDialog) -> Tiles:
    tiles = dialog.inputs["die"]
    assert isinstance(tiles, Tiles)
    return tiles


def _row_shown(dialog: FieldsDialog, key: str) -> bool:
    label, _widget = dialog.rows[key]
    return label.isVisibleTo(dialog)


def test_advanced_is_a_pill_above_the_fields_not_a_row(dialog: FieldsDialog) -> None:
    pill = _pill(dialog)

    assert pill.text() == "Advanced"
    assert "advanced" not in dialog.rows
    assert pill.mapTo(dialog, pill.rect().bottomLeft()).y() < (
        dialog.area.mapTo(dialog, dialog.area.rect().topLeft()).y()
    )


def test_clicking_advanced_shows_its_rows_and_keeps_the_choice(
    dialog: FieldsDialog, app: QApplication
) -> None:
    assert not _row_shown(dialog, "modifier")

    QTest.mouseClick(_pill(dialog), Qt.MouseButton.LeftButton)
    app.processEvents()

    assert _pill(dialog).isChecked()
    for key in ("modifier", "for_what", "visibility"):
        assert _row_shown(dialog, key), key
    assert dialog.read(next(f for f in dialog.fields if f.key == "advanced"))
    assert form_spec.advanced_on(sheet_roll.HELP_ID)


def test_a_die_tile_clicked_is_chosen_and_the_roll_follows(
    dialog: FieldsDialog, app: QApplication
) -> None:
    tiles = _tiles(dialog)
    assert tiles.value == free_roll.STRESS
    assert "Stress die" in dialog.live_line.text()

    QTest.mouseClick(tiles.tile(free_roll.SIMPLE), Qt.MouseButton.LeftButton)
    app.processEvents()

    assert tiles.value == free_roll.SIMPLE
    assert "Simple die" in dialog.live_line.text()


def test_the_arrows_move_between_the_tiles_and_space_picks(
    dialog: FieldsDialog, app: QApplication
) -> None:
    tiles = _tiles(dialog)
    stress = tiles.tile(free_roll.STRESS)
    stress.setFocus()

    QTest.keyClick(stress, Qt.Key.Key_Right)
    app.processEvents()
    simple = tiles.tile(free_roll.SIMPLE)
    assert simple.hasFocus()
    QTest.keyClick(simple, Qt.Key.Key_Space)
    app.processEvents()

    assert tiles.value == free_roll.SIMPLE


def test_the_chosen_tile_is_underlined_and_the_roll_bold(dialog: FieldsDialog) -> None:
    # By shape and weight, not colour alone.
    def underline(tile: QWidget) -> list[int]:
        # Drawn on clear glass, without the page behind it.
        picture = QImage(tile.size(), QImage.Format.Format_ARGB32)
        picture.fill(Qt.GlobalColor.transparent)
        tile.render(picture, renderFlags=QWidget.RenderFlag.DrawChildren)
        edge = picture.height() - 1
        return [picture.pixelColor(x, edge).alpha() for x in range(picture.width())]

    tiles = _tiles(dialog)

    assert max(underline(tiles.tile(free_roll.STRESS))) > 0
    assert max(underline(tiles.tile(free_roll.SIMPLE))) == 0
    said = dialog.live_line.text()
    assert "font-weight:700" in said and "**" not in said


def test_each_tile_is_named_for_a_screen_reader(dialog: FieldsDialog) -> None:
    tiles = _tiles(dialog)

    assert tiles.tile(free_roll.STRESS).accessibleName() == "Stress"
    assert tiles.tile(free_roll.SIMPLE).accessibleName() == "Simple"


def test_enter_on_a_tile_is_left_to_the_forms_roll_button(
    dialog: FieldsDialog, app: QApplication
) -> None:
    tiles = _tiles(dialog)
    simple = tiles.tile(free_roll.SIMPLE)
    simple.setFocus()
    event = QKeyEvent(
        QKeyEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier
    )

    simple.keyPressEvent(event)

    assert not event.isAccepted()
    assert tiles.value == free_roll.STRESS


def test_the_die_label_takes_you_to_the_chosen_tile(
    dialog: FieldsDialog, app: QApplication
) -> None:
    label, _shown = dialog.rows["die"]
    tiles = _tiles(dialog)
    QTest.mouseClick(tiles.tile(free_roll.SIMPLE), Qt.MouseButton.LeftButton)
    app.processEvents()

    buddy = label.buddy()
    assert buddy is not None
    buddy.setFocus()
    app.processEvents()

    assert tiles.tile(free_roll.SIMPLE).hasFocus()


def test_tab_reaches_advanced_before_the_fields(
    dialog: FieldsDialog, app: QApplication
) -> None:
    pill = _pill(dialog)
    pill.setFocus()
    app.processEvents()

    QTest.keyClick(pill, Qt.Key.Key_Tab)
    app.processEvents()

    characteristic = dialog.inputs["characteristic"]
    assert characteristic.hasFocus()


def test_advanced_off_again_gives_back_the_room_it_took(
    dialog: FieldsDialog, app: QApplication
) -> None:
    before = dialog.height()

    QTest.mouseClick(_pill(dialog), Qt.MouseButton.LeftButton)
    app.processEvents()
    assert dialog.height() > before
    QTest.mouseClick(_pill(dialog), Qt.MouseButton.LeftButton)
    app.processEvents()

    assert dialog.height() == before


@pytest.mark.usefixtures("app")
def test_a_tile_with_no_picture_shows_its_caption_alone() -> None:
    spec = DialogField(
        "die",
        "Die",
        "tiles",
        "a",
        options=[("A", "a"), ("B", "b")],
        pictures={"a": "d10"},
    )

    tiles = Tiles(spec, PALETTES[0], lambda: None)

    assert tiles.tile("b").accessibleName() == "B"


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("p", PALETTES)
def test_the_tiles_read_in_every_theme(p: Palette) -> None:
    # Unchosen captions are text; the chosen tile's ink and underline
    # carry its meaning.
    assert pal.contrast(p["dim"], p["background"]) >= pal.READABLE
    assert pal.contrast(heading_ink(p), p["background"]) >= pal.VISIBLE


@pytest.mark.usefixtures("app")
def test_the_stress_tile_is_the_exploding_die_with_no_number() -> None:
    die = Die(None, "#000000", 46, "tile", doubled=True, paper="#ffffff")

    assert die.toolTip() == ""
    assert not die.grab().isNull()
