"""A character's Health on their sheet: what it shows, and every control of it
clicked; and their Death once they have died.

Book cited: Ars Magica Fifth Edition: Definitive Edition, pp. 403-408
"""

from __future__ import annotations

import re
from dataclasses import replace
from html import unescape
from pathlib import Path

import pytest
from conftest import INFO, Falls
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    button_of,
    buttons_of,
    click_row,
    menu_of,
    press,
    press_on,
    saga,
    sagas_fixture,  # noqa: F401
    typed,
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QApplication, QDialog, QLabel, QWidget
from rules_kit import wound

from armarius.gui.characteristic_cards import StateLabels
from armarius.gui.form_window import FormWindow
from armarius.gui.health_figures import WoundBox
from armarius.gui.portrait_frame import Frame
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.records import Character, Condition, TakenEntry
from armarius.store import SagaReader

GUNNAR = Character(
    id="ch-gunnar",
    name="Gunnar",
    play_state="In Play",
    type="grog",
    known=True,
    stamina=2,
    short_term_fatigue=1,
    long_term_fatigue=1,
    wounds=(wound("Light"), wound("Medium", "w-2")),
    travelling_hard=True,
    virtues_and_flaws=(TakenEntry(id="vf_berserk", copy_id="c0"),),
    conditions=(
        Condition(id="blind", name="Blinded", note="A spell."),
        Condition(id="vow", name="Vow of Silence"),
    ),
)
DEAD = replace(
    GUNNAR,
    wounds=(wound("Heavy"),),
    dead_on=replace(INFO.date, month=4, day=25),
    death_cause="injury",
    death_past_soak=23,
    epitaph="Held the bridge.",
)
LEFT = Qt.MouseButton.LeftButton


def _opened(window: MainWindow, sagas: Path, who: Character = GUNNAR) -> Path:
    path = saga(sagas, records=(who,))
    window.open_saga(path)
    window.open_character(who.id)
    return path


def _saved(path: Path) -> Character:
    with SagaReader.open(path) as reader:
        return reader.get(Character, GUNNAR.id).record


def _shown(window: MainWindow) -> QWidget:
    codex = window.page().findChild(Codex)
    assert codex is not None
    return codex.pages.currentWidget()


def _inspected(window: MainWindow) -> str:
    codex = window.page().findChild(Codex)
    assert codex is not None
    said = "\n".join(words(codex.inspector))
    return unescape(re.sub(r"<[^>]+>", "", said))


def _labels(window: MainWindow) -> list[str]:
    labels = window.page().findChild(StateLabels)
    return [] if labels is None else words(labels)


def _click(window: MainWindow, name: str) -> None:
    """Click the box or chip called `name`."""
    (found,) = [
        each
        for each in _shown(window).findChildren(QAbstractButton)
        if each.accessibleName() == name
    ]
    QTest.mouseClick(found, LEFT)
    QApplication.processEvents()  # the page is drawn again once it is saved


def _follow(window: MainWindow, key: str) -> None:
    """Follow the link that chooses `key`."""
    (link,) = [
        each
        for each in _shown(window).findChildren(QLabel)
        if f'href="{key}"' in each.text()
    ]
    link.linkActivated.emit(key)


def _hurt(box: QDialog) -> None:
    assert isinstance(box, FormWindow)
    typed(box, "Damage Total", "12")
    press(box, "Record")


@pytest.mark.shows("dialog/take-harm")
@pytest.mark.shows("tab/character/Description | Description > Health")
@pytest.mark.shows("tab/character/Description | Description > Health: wound track")
@pytest.mark.shows(
    "tab/character/Description | Description > Health: take_harm (More action)"
)
def test_a_wound_is_recorded_by_its_button_or_its_box(
    window: MainWindow, sagas: Path
) -> None:
    path = _opened(window, sagas)
    boxes = _shown(window).findChildren(WoundBox)
    assert [each.count for each in boxes] == [1, 1, 0, 0, 0]
    said = words(_shown(window))
    for each in ("Health", "1–5 · -1", "21+", "Next Roll", "Medium", "Injury"):
        assert each in said, each

    titles = answers(window, _hurt, lambda box: press(box, "Record"))
    press_on(_shown(window), "Record a Wound", "wounds")
    _click(window, "Record a Heavy Wound")
    assert titles == ["Record a Wound: Gunnar"] * 2
    levels = [each.level for each in _saved(path).wounds]
    assert levels == ["Light", "Medium", "Medium", "Heavy"]

    answers(window, lambda box: box.reject())
    _click(window, "Record a Light Wound")
    assert len(_saved(path).wounds) == 4


def test_a_wound_is_taken_off_from_the_heading_or_its_row(
    window: MainWindow, sagas: Path
) -> None:
    path = _opened(window, sagas)
    assert not button_of(_shown(window), "Delete", "wounds").isEnabled()
    click_row(_shown(window), "Medium")
    assert "Stamina" in _inspected(window)
    assert menu_of(_shown(window), "Light") == [
        "Delete",
        "---",
        "Record a Wound",
        "Overdid It",
    ]
    click_row(_shown(window), "Medium")
    answers(window, lambda box: press(box, "Delete"))
    press_on(_shown(window), "Delete", "wounds")
    assert [each.level for each in _saved(path).wounds] == ["Light"]


@pytest.mark.shows(
    "tab/character/Description | Description > Health: edit_fatigue (More action)"
)
def test_fatigue_is_set_rested_and_rolled_for(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("armarius.gui.open_saga.SystemDice", lambda: Falls(2))
    path = _opened(window, sagas)
    lit = [
        each.text()
        for each in _shown(window).findChildren(QLabel)
        if each.property("step") == "lit"
    ]
    assert lit == ["Weary -1"]
    assert "1 Long-Term" in words(_shown(window))

    _click(window, "Set Fatigue to Dazed")
    assert (_saved(path).short_term_fatigue, _saved(path).long_term_fatigue) == (3, 1)
    press_on(_shown(window), "Rest", "fatigue")
    assert (_saved(path).short_term_fatigue, _saved(path).long_term_fatigue) == (0, 1)
    rest = button_of(_shown(window), "Rest", "fatigue")
    assert (rest.isEnabled(), rest.toolTip()) == (False, "No Short-Term Fatigue")

    told: list[str] = []

    def read(box: QDialog) -> None:
        told.extend(words(box))
        box.accept()

    answers(window, lambda box: press(box, "Roll"), read)
    press_on(_shown(window), "Fatigue Roll", "fatigue")
    assert any("One Fatigue level is lost." in each for each in told)
    assert _saved(path).short_term_fatigue == 1


@pytest.mark.shows("page/character | Header: condition label for wounds and Fatigue")
@pytest.mark.shows("page/character | Inspector: saved conditions")
def test_what_weighs_on_them_is_in_the_header_and_explained(
    window: MainWindow, sagas: Path
) -> None:
    path = _opened(window, sagas)
    assert _labels(window) == ["-5 to rolls", "Travelling Hard", "Blinded +1 more"]
    _follow(window, "Total Penalty")
    said = _inspected(window)
    for each in ("Total Penalty", "-5", "Medium Wound: -3", "p. 403"):
        assert each in said, each
    _follow(window, "travelling_hard")
    assert "Costs one Long-Term Fatigue level each day." in _inspected(window)
    _follow(window, "own blind")
    assert "A spell." in _inspected(window)

    answers(window, lambda box: press(box, "Save"))
    press_on(_shown(window), "Edit Care", "care")
    assert _saved(path).chirurgeon is None


def test_a_roll_used_up_for_tonight_keeps_its_place_and_says_so(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("armarius.gui.open_saga.SystemDice", lambda: Falls(5))
    sleeps_ill = TakenEntry(id="vf_sleep_disorder", copy_id="c1")
    _opened(window, sagas, replace(GUNNAR, virtues_and_flaws=(sleeps_ill,)))
    answers(window, lambda box: press(box, "Roll"), lambda box: box.accept())
    press_on(_shown(window), "Roll Tonight's Sleep", "fatigue")
    assert not button_of(_shown(window), "Roll Tonight's Sleep").isEnabled()
    assert "Rolled for tonight" in words(_shown(window))


def test_nothing_of_it_shows_while_they_are_still_being_made(
    window: MainWindow, sagas: Path
) -> None:
    making = replace(GUNNAR, play_state="In Creation")
    _opened(window, sagas, making)
    assert _labels(window) == []
    assert "Health" not in words(_shown(window))


def test_the_dead_are_shown_as_dead_and_the_death_taken_back(
    window: MainWindow, sagas: Path
) -> None:
    path = _opened(window, sagas, DEAD)
    shown, said = _shown(window), words(_shown(window))
    assert _labels(window) == ["Dead"]
    assert any("Died 25 April 1220" in each for each in words(window.page()))
    for each in ("Death", "“Held the bridge.”", "Injury, 23 past Soak"):
        assert each in said, each
    assert "Health" not in said
    assert [each.count for each in shown.findChildren(WoundBox)] == [0, 0, 1, 0, 1]
    frame = window.page().findChild(Frame)
    assert frame is not None
    assert all(QColor(each).saturation() == 0 for each in frame.inks)
    offered = {*buttons_of(shown, "death"), *buttons_of(shown, "wound_track")}
    assert offered == {"Edit Epitaph", "Take Back the Death"}

    titles = answers(
        window, lambda box: press(box, "Save"), lambda box: press(box, "Take Back")
    )
    press_on(_shown(window), "Edit Epitaph", "death")
    press_on(_shown(window), "Take Back the Death", "death")
    assert titles == ["Epitaph: Gunnar", "Take back the death?"]
    assert _saved(path).dead_on is None
    assert "Health" in words(_shown(window))
