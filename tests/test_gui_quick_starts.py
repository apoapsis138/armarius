"""The quick starts on the desktop, clicked through offscreen: each window asks
what the book leaves open, and the Creation Worksheet shows what comes of it."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import INFO
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    click_rail,
    listed_in,
    pick,
    picks_in_a_list,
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
from PySide6.QtWidgets import QCheckBox, QDialog, QListWidget, QPushButton
from test_gui_saga_page import characters, new_card

from armarius.gui.form_window import FormWindow
from armarius.gui.window import MainWindow
from armarius.gui.worksheet import WorksheetPage
from armarius.records import Character, CreationSpend

LED = replace(INFO, storyguide="Alex")
NOVA = Character(id="ch-nova", name="Nova", type="companion", play_state="In Creation")


def chosen(name: str) -> Callable[[QDialog], None]:
    """Tick or pick that one in a list, and agree."""

    def drive(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        listed = box.findChild(QListWidget)
        assert listed is not None
        item = listed_in(box)[name]
        listed.setCurrentItem(item)
        if item.flags() & Qt.ItemFlag.ItemIsUserCheckable:
            item.setCheckState(Qt.CheckState.Checked)
        press(box, "Choose")

    return drive


@pytest.mark.shows("dialog/quick-virtues-flaws")
def test_a_quick_set_asks_its_choices_and_opens_the_worksheet(
    window: MainWindow, sagas: Path
) -> None:
    """The martial companion of DE p. 47, with a Virtue and a Flaw besides."""
    path = saga(sagas, LED, ())
    window.open_saga(path)
    new_card(window).setFocus()

    def who(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Name", "Morwen")
        pick(box, "Type", "companion")
        name = "Martial companion (DE quick)"
        assert picks_in_a_list(window, box, "Template", name) == "Choose Template"
        assert list(rows(box)) == ["Name", "Type", "Template", "Covenant"]
        assert box.says.text().startswith(f"{name} (Definitive Edition, page 47)")
        press(box, "Create")

    def choices(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert list(rows(box)) == [
            *("Martial Ability", "Major Personality or Story Flaw", "Social Status"),
            *("More Virtues (up to 2)", "More Flaws (up to 3)"),
        ]
        pick(box, "Martial Ability", "ab_bows")
        press(box, "Use")
        assert box.isVisible()
        # What the book says of it stays, under what is still to be chosen.
        said = box.says.text().split("<br>")
        assert said[1] == "Martial companion (DE quick) (Definitive Edition, page 47)"
        assert said[0] == "Major Personality or Story Flaw: choose one."
        for label, name in (
            ("Major Personality or Story Flaw", "Enemies"),
            ("More Virtues (up to 2)", "Tough"),
            ("More Flaws (up to 3)", "Minor Pious"),
        ):
            before, box.ask = (
                box.ask,
                lambda each, name=name: (
                    each.show(),
                    chosen(name)(each),
                    each.result(),
                )[-1],
            )
            button = rows(box)[label]
            assert isinstance(button, QPushButton)
            button.click()
            box.ask = before
            assert button.text() == name
        press(box, "Use")

    asked = answers(window, who, choices)
    QTest.keyClick(new_card(window), Qt.Key.Key_Return)
    assert asked == ["New Character", "Martial companion (DE quick)"]
    assert isinstance(window.page(), WorksheetPage)
    [made] = characters(path)
    assert (made.name, made.play_state) == ("Morwen", "In Creation")
    assert {each.id for each in made.virtues_and_flaws} == {
        *("vf_warrior", "vf_puissant_ability", "vf_affinity_with_ability"),
        *("vf_enemies", "vf_covenfolk", "vf_tough", "vf_minor_pious"),
    }


@pytest.mark.shows("dialog/mythic-companion-templates")
def test_a_mythic_companion_is_made_with_their_least_abilities(
    window: MainWindow, sagas: Path
) -> None:
    """The Nephilim of DE p. 58."""
    path = saga(sagas, LED, ())
    window.open_saga(path)
    new_card(window).setFocus()

    def who(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Name", "Morwen")
        pick(box, "Type", "Mythic Companion")
        picks_in_a_list(window, box, "Template", "Nephilim")
        press(box, "Create")

    def choices(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        least = rows(box)["The book's minimum Abilities"]
        assert isinstance(least, QCheckBox) and least.isChecked()
        press(box, "Use")

    asked = answers(window, who, choices)
    QTest.keyClick(new_card(window), Qt.Key.Key_Return)
    assert asked == ["New Character", "Nephilim"]
    assert isinstance(window.page(), WorksheetPage)
    [made] = characters(path)
    assert made.mythic_kind == "kind_nephilim" and made.creation_ledger


@pytest.mark.shows("tab/worksheet/Early Childhood | Use a sample childhood")
@pytest.mark.parametrize(
    ("name", "said"),
    [
        ("Athletic: Athletics 15, Brawl 15, Swim 15", {}),
        (
            "Exploring: Area Lore: (area) 15, Athletics 5, Awareness 5, Stealth 5, "
            "Survival 15",
            {"Area": "Rhine"},
        ),
    ],
)
def test_a_sample_childhood_fills_the_step_in(
    window: MainWindow, sagas: Path, name: str, said: dict[str, str]
):
    path = saga(sagas, LED, (NOVA,))
    window.open_saga(path)
    window.open_worksheet(NOVA.id)
    page = window.page()
    assert isinstance(page, WorksheetPage)
    click_rail(page.codex, "Early Childhood")

    def choose(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert "5 of 5" in words(box)
        listed = box.findChild(QListWidget)
        assert listed is not None
        listed.setCurrentItem(listed_in(box)[name])
        press(box, "Choose")

    def answer(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        for label, words_said in said.items():
            typed(box, label, words_said)
        press(box, "Use")

    asked = answers(window, choose, *([answer] if said else []))
    press_on(page, "Use a sample childhood")
    title = "Use a sample childhood (replaces the childhood xp)"
    assert asked == [title, *(["Exploring"] if said else [])]
    [saved] = characters(path)
    ledger = [x for x in saved.creation_ledger if isinstance(x, CreationSpend)]
    paid = {x.target for x in ledger if x.budget == "stage_childhood"}
    assert "ab_athletics" in paid and len(paid) == (5 if said else 3)
    assert sum(x.amount for x in ledger if x.budget == "stage_childhood") == 45
