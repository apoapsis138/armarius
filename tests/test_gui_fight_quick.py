"""Next Blow and a seat's action card on the desktop (fights.turn_fields
drawn by FieldsDialog): each opens Quick, its Advanced pill shows the
casting requisites, Indirect and the Arcane Connection, and each keeps
its own choice on this computer."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QPushButton

from ars_magica_manager import catalog, chronicle, fights, form_spec
from ars_magica_manager.forms import action_card
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.forms import FieldsDialog, step_dialog
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.models import (
    ArtScore,
    Character,
    Combatant,
    Fight,
    FightSide,
    KnownSpell,
    Saga,
)
from ars_magica_manager.rules import fight as rules

ADVANCED_ROWS = ("requisite_technique", "requisite_form", "indirect", "arcane")
QUICK_ROWS = ("action", "target", "spell", "spell_damage")


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _shown(app: QApplication, step: object) -> FieldsDialog:
    dialog = step_dialog(step, PALETTES[0], None)  # type: ignore[arg-type]
    assert isinstance(dialog, FieldsDialog)
    dialog.show()
    app.processEvents()
    return dialog


def _next_blow(app: QApplication) -> FieldsDialog:
    pilum = catalog.find_spell_by_name(Saga(id="x", name="x"), "Pilum of Fire")
    assert pilum is not None
    magus = Character(
        id="m",
        name="Murion",
        type="magus",
        arts={"creo": ArtScore(xp=55), "ignem": ArtScore(xp=55)},
        spells_known=[KnownSpell(pilum.id)],
    )
    fight = Fight(
        "At the ford",
        sides=[
            FightSide(
                "Ours", combatants=[Combatant("Murion", "character", "m", id="mu")]
            ),
            FightSide("Theirs", combatants=[Combatant("Wyrm", id="wyrm")]),
        ],
    )
    fight.round = 1
    fight.order = ["mu", "wyrm"]
    saga = Saga(id="s", name="S", fights=[fight], characters=[magus])
    return _shown(app, fights.next_blow(saga, fight))


def _card(app: QApplication) -> FieldsDialog:
    entry = chronicle.Entry(
        5,
        "",
        chronicle.TURN,
        "host",
        chronicle.table(),
        {
            "fight_id": "f1",
            "fight": "At the ford",
            "round": 1,
            "unit_id": "c-a",
            "unit": "Aelfric",
            "controller": "ana",
            "actions": [rules.ATTACK, rules.CAST],
            "foes": [["Grey Wolf", "c-wolf"]],
            "spells": [["Pilum of Fire", "Pilum of Fire"]],
            "effects": [],
        },
    )
    return _shown(app, action_card.action_form(entry, lambda _call: None))


def _cast(app: QApplication, dialog: FieldsDialog) -> None:
    dialog.set_value("action", rules.CAST)
    app.processEvents()


def _pill(dialog: FieldsDialog) -> QPushButton:
    pill = dialog.inputs[form_spec.ADVANCED].findChild(QPushButton)
    assert isinstance(pill, QPushButton)
    return pill


def _row_shown(dialog: FieldsDialog, key: str) -> bool:
    label, _widget = dialog.rows[key]
    return label.isVisibleTo(dialog)


def _quick(dialog: FieldsDialog) -> None:
    for key in QUICK_ROWS:
        assert _row_shown(dialog, key), key
    for key in ADVANCED_ROWS:
        assert not _row_shown(dialog, key), key


def test_next_blow_opens_quick_and_its_pill_shows_the_rest(app: QApplication) -> None:
    blow = _next_blow(app)
    _cast(app, blow)
    _quick(blow)

    QTest.mouseClick(_pill(blow), Qt.MouseButton.LeftButton)
    app.processEvents()
    for key in ADVANCED_ROWS:
        assert _row_shown(blow, key), key
    _leave(blow)

    again = _next_blow(app)
    assert _pill(again).isChecked()
    _leave(again)


def test_the_action_card_keeps_its_own_choice(app: QApplication) -> None:
    blow = _next_blow(app)
    QTest.mouseClick(_pill(blow), Qt.MouseButton.LeftButton)
    _leave(blow)

    card = _card(app)
    _cast(app, card)
    assert not _pill(card).isChecked()
    _quick(card)

    QTest.mouseClick(_pill(card), Qt.MouseButton.LeftButton)
    app.processEvents()
    for key in ADVANCED_ROWS:
        assert _row_shown(card, key), key
    _leave(card)


def _leave(dialog: FieldsDialog) -> None:
    """Close without saving, and without the question an edited form asks."""
    QDialog.done(dialog, QDialog.DialogCode.Rejected)
