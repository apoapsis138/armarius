"""Cast a Ritual's "Who takes part" picker on the desktop: it opens on the
covenant the form names and, while a Scene plays, on those present; both
filters can be cleared, since anyone may take part (DE p. 371)."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, list_add
from PySide6.QtWidgets import QApplication, QCheckBox, QPushButton
from test_participants import _troupe
from test_scene_play import _set

from ars_magica_manager.forms import cast_ritual, participants
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.forms import ChooseDialog, FieldsDialog
from ars_magica_manager.gui.themes import SCRIPTORUM
from ars_magica_manager.models import ArtScore, KnownSpell, Spell
from ars_magica_manager.rules.xp import art_xp

AEGIS = Spell("aegis20", "Aegis of the Hearth (20)", "Rego", "Vim", 20, ritual=True)


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application  # pyright: ignore[reportReturnType]


@pytest.mark.usefixtures("app")
def test_who_takes_part_opens_on_the_covenant_and_the_scene() -> None:
    saga, session, book = _troupe()
    saga.spells.append(AEGIS)
    aelfric = saga.characters[0]
    aelfric.arts = {"rego": ArtScore(xp=art_xp(10)), "vim": ArtScore(xp=art_xp(10))}
    aelfric.spells_known = [KnownSpell("aegis20")]
    # Gerd stayed at home; Ulla, of Durenmar, is at the ford.
    session.scenes[0].present = ["characters:aelfric", "characters:ulla"]
    _set(book, saga, session, "u-ford")
    form = FieldsDialog(
        "Cast a Ritual",
        cast_ritual.fields(saga, aelfric, spell_id="aegis20"),
        SCRIPTORUM,
    )
    seen: list[list[str]] = []

    def look(dialog: ChooseDialog) -> None:
        # Fengheld's, present at the ford: Aelfric alone.
        seen.append(dialog.shown())
        scene = dialog.bar.controls[participants.IN_SCENE]
        assert isinstance(scene, QCheckBox) and scene.isChecked()
        scene.setChecked(False)
        # Fengheld's, wherever they are.
        seen.append(dialog.shown())
        fengheld = next(
            b
            for b in dialog.bar.controls[participants.COVENANT].findChildren(
                QPushButton
            )
            if b.text() == "Fengheld"
        )
        assert fengheld.isChecked()
        fengheld.click()
        # Anyone.
        seen.append(dialog.shown())

    asked = answering(form, look)
    list_add(form, cast_ritual.AEGIS_PARTICIPANTS)
    assert isinstance(asked[0], ChooseDialog)
    assert seen == [["Aelfric"], ["Aelfric", "Gerd"], ["Aelfric", "Gerd", "Ulla"]]
    form.close()
