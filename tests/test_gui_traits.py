"""Personality Traits and Reputations on the desktop: written on the Creation
Worksheet, then changed and rolled with on the Character sheet.

Books cited:
- Personality rolls, Reputations and their rolls: Ars Magica Fifth Edition:
  Definitive Edition, pp. 28-29 and 386
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    button_of,
    buttons_of,
    click_rail,
    click_row,
    pick,
    press,
    press_on,
    rows,
    saga,
    sagas_fixture,  # noqa: F401
    typed,
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QCheckBox, QDialog, QLabel, QWidget

from armarius.gui.score_bars import Band
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.records import Character, PersonalityTrait, Reputation, TakenEntry
from armarius.seats import Viewer
from armarius.store import SagaReader

#: Words that would draw a picture or be bold if they were taken for markup.
SLY = "<b>Sly</b> [b]one[/b]"
PIA = Character(
    id="ch-pia",
    name="Pia",
    type="magus",
    owner="ana",
    known=True,
    play_state="In Creation",
    personality_traits=(PersonalityTrait(name=SLY, score=-1),),
    virtues_and_flaws=(TakenEntry(id="vf_hermetic_prestige", copy_id="p"),),
)
TRAITS, REPUTATIONS = "personality_traits", "reputations"
type Drive = Callable[[QDialog], None]


class Faces:
    """Dice that fall on what they are told to; a 10 is the 0."""

    def __init__(self) -> None:
        self.next: list[int] = []

    def face(self, sides: int) -> int:
        return self.next.pop(0)


def _codex(window: MainWindow) -> Codex:
    codex = window.page().findChild(Codex)
    assert codex is not None
    return codex


def _shown(window: MainWindow) -> QWidget:
    shown = _codex(window).pages.currentWidget()
    assert shown is not None
    return shown


def _press(window: MainWindow, label: str, section: str, *drives: Drive) -> list[str]:
    """Press a section's button; what each box it opens is titled."""
    titles = answers(window, *drives)
    press_on(_shown(window), label, section)
    assert len(titles) == len(drives)
    return titles


def _choose(window: MainWindow, name: str) -> None:
    (band,) = [
        band
        for band in _shown(window).findChildren(Band)
        if band.accessibleName() == name
    ]
    QTest.mouseClick(band, Qt.MouseButton.LeftButton)
    assert band.chosen


def _write(confirm: str = "Save", bad: bool = False, **said: str) -> Drive:
    """Type `said` in the lines so named, then press `confirm`."""

    def drive(box: QDialog) -> None:
        for label, words_ in said.items():
            typed(box, label, words_)
        if bad:
            tick = rows(box).get("Bad Reputation?") or box.findChild(QCheckBox)
            assert isinstance(tick, QCheckBox)
            tick.click()
        press(box, confirm)

    return drive


def _reads(*expected: str) -> Drive:
    """A result box that says so."""

    def drive(box: QDialog) -> None:
        said = "\n".join(words(box))
        assert all(each in said for each in expected), said
        press(box, "OK")

    return drive


def _saved(path: Path) -> Character:
    with SagaReader.open(path) as reader:
        return reader.get(Character, PIA.id).record


@pytest.mark.shows("tab/worksheet/Finishing Touches | Add a Personality Trait")
@pytest.mark.shows("tab/worksheet/Finishing Touches | Add a Reputation")
@pytest.mark.shows("tab/worksheet/Finishing Touches | Edit")
@pytest.mark.shows("tab/worksheet/Finishing Touches | Delete")
@pytest.mark.shows(
    "tab/character/Description | Personality Traits: Add, Edit and Remove"
)
@pytest.mark.shows("tab/character/Description | Reputations: Add, Edit and Remove")
@pytest.mark.shows(
    "tab/character/Description | "
    "Description > Personality Traits: trait_roll (More action)"
)
@pytest.mark.shows("dialog/trait-roll | Personality Trait roll")
@pytest.mark.shows("page/character | reputation_roll (More action)")
@pytest.mark.shows(
    "page/character | Inspector: Reputation reach and the name it replaces"
)
def test_traits_and_reputations_are_written_on_the_worksheet_and_rolled_on_the_sheet(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    dice = Faces()
    monkeypatch.setattr("armarius.gui.open_saga.SystemDice", lambda: dice)
    path = saga(sagas, records=(PIA,))
    window.open_saga(path)
    window.open_worksheet(PIA.id)
    click_rail(_codex(window), "Finishing Touches")

    # On the Worksheet, both are in one list.
    _press(window, "Add a Personality Trait", "finishing", _write(Name="Brave"))
    _press(window, "Add a Reputation", "finishing", _write(Name="Rash", bad=True))
    click_row(_shown(window), "Brave: 0")
    _press(window, "Edit", "finishing", _write(Score="3"))
    click_row(_shown(window), f"{SLY}: -1")

    def as_written(box: QDialog) -> None:
        heads = [each for each in box.findChildren(QLabel) if SLY in each.text()]
        assert heads and heads[0].textFormat() == Qt.TextFormat.PlainText
        press(box, "Delete")

    assert _press(window, "Delete", "finishing", as_written) == [f"Delete {SLY}?"]
    pia = _saved(path)
    assert pia.personality_traits == (PersonalityTrait(name="Brave", score=3),)
    rash = Reputation(content="Rash", type="table_reputation_local", bad=True, xp=5)
    assert pia.reputations == (rash,)

    # On the sheet, each has its own part, and its roll.
    window.open_character(PIA.id)

    def mended(box: QDialog) -> None:
        pick(box, "Type", "table_reputation_hermetic")
        pick(box, "Replaces", "Rash")
        _write(Name="Steady", Score="2", Reaches="the Rhine Tribunal")(box)

    _press(window, "Add", REPUTATIONS, mended)
    _choose(window, "Steady")
    told = " ".join(words(_codex(window).inspector))
    assert "the Rhine Tribunal" in told and "Rash" in told
    _choose(window, "Rash (bad)")
    _press(window, "Edit", REPUTATIONS, _write(Name="Reckless"))
    assert [held.replaces for held in _saved(path).reputations] == ["", "Reckless"]

    dice.next = [1, 4]
    line = "Stress die 1, 4 → 4 × 2 = 8, Brave +3 = 11 vs 9: succeeds by 2."
    rolled = _write("Roll", **{"Ease Factor": "9"})
    _press(window, "Roll", TRAITS, rolled, _reads(line, "It holds."))
    # The one a Virtue gives can be rolled with, and isn't theirs to change.
    _choose(window, "Hermetic Prestige")
    assert not button_of(_shown(window), "Edit", REPUTATIONS).isEnabled()
    assert not button_of(_shown(window), "Delete", REPUTATIONS).isEnabled()
    dice.next = [10, 5]

    def far(box: QDialog) -> None:
        pick(box, "Where the listener is", "9")
        press(box, "Roll")

    _press(window, "Roll", REPUTATIONS, far, _reads("vs 9", "They haven't heard of"))

    # A player changes the Traits, and rolls, but not their Reputations.
    monkeypatch.setattr("armarius.gui.window.DESKTOP", Viewer("ana", "player"))
    window.open_character(PIA.id)
    _choose(window, "Brave")
    _press(window, "Delete", TRAITS, lambda box: press(box, "Cancel"))
    assert _saved(path).personality_traits == pia.personality_traits
    assert list(buttons_of(_shown(window), REPUTATIONS)) == ["Roll"]
