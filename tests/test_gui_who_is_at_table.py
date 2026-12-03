"""Begin Session's question on the desktop: who is at the table on lines of
their own, and Host now on a button of its own between Cancel and Begin."""

from __future__ import annotations

import os
import time

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel

from ars_magica_manager import storage
from ars_magica_manager.commands import Confirm
from ars_magica_manager.forms import sessions as session_forms
from ars_magica_manager.gui.forms import ConfirmDialog, step_dialog
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.models import Player, Saga, Session
from ars_magica_manager.remote.devices import DeviceBook, devices_path
from ars_magica_manager.remote.invites import Request


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication([])  # pyright: ignore[reportReturnType]


@pytest.mark.usefixtures("app")
def test_begin_session_shows_the_table_and_a_host_now_button() -> None:
    saga = Saga(id="fengheld", name="Fengheld")
    saga.players = [Player("ana", "Ana"), Player("cid", "Cid")]
    saga.sessions = [Session("s1", real_date="2026-11-20", coming=["ana", "cid"])]
    storage.save_saga(saga)
    DeviceBook(devices_path(saga.name)).enrol(
        Request("dev-ana", "ana", "Laptop", "a b c", time.time())
    )
    step = session_forms.begin_session(saga, saga.sessions[0])
    assert isinstance(step, Confirm)

    dialog = step_dialog(step, PALETTES[0], None)

    assert isinstance(dialog, ConfirmDialog)
    words = "\n".join(label.text() for label in dialog.findChildren(QLabel))
    assert "At the table:<br>Ana: seat not connected<br>Cid: no seat" in words
    assert [b.text() for b in dialog.others] == ["Host now"]
    dialog.others[0].click()
    assert dialog.chosen_other == 0
