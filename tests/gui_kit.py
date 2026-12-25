"""What the desktop's tests share: its window over a folder of sagas, the
records a saga is made of and what a page says. A file imports a fixture by its
`_fixture` name, with every fixture it takes."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from conftest import INFO, new_saga

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QWidget,
)

from armarius.gui import pictures
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.records import (
    AbilityXp,
    ArtXp,
    Character,
    Covenant,
    Record,
    SagaInfo,
    TakenEntry,
)

RECORDS = (
    Covenant(id="cov-1", name="Durenmar"),
    Character(id="char-1", name="Aodhan", concept="Theorist"),
    Character(id="char-2", name="Brigit"),
)
#: How long a test waits for the single writer (s).
WAIT = 5
#: Creo 5, Ignem 10 and Stamina 1: a Casting Score of 16 (DE p. 213).
FLAMMA = Character(
    id="ch-flamma",
    name="Flamma",
    concept="Fire maga",
    stamina=1,
    arts=(ArtXp(art="creo", xp=15), ArtXp(art="ignem", xp=55)),
    abilities=(AbilityXp(id="ab_awareness", xp=30, specialty="searching"),),
    spells=(TakenEntry(id="spell_pilum_of_fire"), TakenEntry(id="spell_ember")),
    virtues_and_flaws=(TakenEntry(id="vf_tough"), TakenEntry(id="vf_ash_born")),
)


@pytest.fixture(name="app", scope="session")
def app_fixture() -> QApplication:
    found = QApplication.instance()
    made = found if isinstance(found, QApplication) else QApplication([])
    pictures.register_fonts()
    return made


@pytest.fixture(name="sagas")
def sagas_fixture(tmp_path: Path) -> Path:
    """The save folder, in the test's own data folder."""
    folder = tmp_path / "sagas"
    folder.mkdir()
    return folder


@pytest.fixture(name="window")
def window_fixture(app: QApplication, sagas: Path) -> Iterator[MainWindow]:
    made = MainWindow()
    made.show()
    made.activateWindow()
    assert QTest.qWaitForWindowActive(made)  # or its keys do nothing
    yield made
    made.close()


def saga(
    folder: Path, info: SagaInfo = INFO, records: tuple[Record, ...] = RECORDS
) -> Path:
    return new_saga(folder, *records, info=info)


def words(widget: QWidget | None) -> list[str]:
    """What each of `widget`'s labels says, empty ones left out."""
    assert widget is not None
    return [label.text() for label in widget.findChildren(QLabel) if label.text()]


def click_rail(codex: Codex, name: str) -> None:
    row = codex.chapters().index(name)
    rect = codex.rail.visualItemRect(codex.rail.item(row))
    QTest.mouseClick(
        codex.rail.viewport(), Qt.MouseButton.LeftButton, pos=rect.center()
    )
