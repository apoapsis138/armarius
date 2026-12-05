"""Opening a saga that held a word the app doesn't know tells the
storyguide, once the saga is on show, which values were reset."""

from __future__ import annotations

import json
import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
from support import everything_saga

from ars_magica_manager import storage
from ars_magica_manager.gui.window import MainWindow


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    return application


@pytest.mark.usefixtures("app")
def test_opening_a_saga_with_a_word_reset_says_which(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga = everything_saga()
    storage.save_saga(saga)
    path = storage.saga_path(saga.id)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["characters"][0]["type"] = "Archmage"
    path.write_text(json.dumps(data), encoding="utf-8")
    name = data["characters"][0]["name"]
    # No saga on the shelf, so the window doesn't open it on its own.
    window = MainWindow(saga_ids=[])
    told: list[tuple[str, str]] = []
    monkeypatch.setattr(
        window, "tell", lambda title, words: told.append((title, words))
    )
    window.open_saga(saga.id)
    assert told == []  # not before the saga is on show
    QApplication.processEvents()
    [(title, words)] = told
    assert title == "Values Reset"
    assert f'{name}: type "Archmage" was reset to "magus".' in words.splitlines()
    window.close()
