"""A magus's sheet has a Tribunal section, after Hermetic Background, that
says whose hand casts their sigil; its Edit opens the proxy form."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import section_buttons
from PySide6.QtWidgets import QApplication, QWidget

from ars_magica_manager import commands
from ars_magica_manager.forms import proxy
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.themes import SCRIPTORUM
from ars_magica_manager.models import Character, Saga
from ars_magica_manager.sections import PROXY_SECTION


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


@pytest.mark.usefixtures("app")
def test_the_tribunal_section_s_edit_opens_the_proxy_form() -> None:
    magus = Character(id="m", name="Custos", type="magus")
    saga = Saga(id="s", name="Saga", characters=[magus])
    ran: list[commands.Command] = []
    sheet = CharacterSheet(saga, magus, SCRIPTORUM, run=ran.append)
    sheet.open_chapter("Description")
    assert sheet.findChild(QWidget, PROXY_SECTION) is not None
    section_buttons(sheet, "Tribunal")["Edit"].click()
    [form] = ran
    assert isinstance(form, commands.Form) and form.title == proxy.TITLE


@pytest.mark.usefixtures("app")
def test_a_companion_has_no_tribunal_section() -> None:
    companion = Character(id="c", name="Wulf", type="companion")
    saga = Saga(id="s", name="Saga", characters=[companion])
    sheet = CharacterSheet(saga, companion, SCRIPTORUM, run=lambda _command: None)
    sheet.open_chapter("Description")
    assert sheet.findChild(QWidget, PROXY_SECTION) is None
