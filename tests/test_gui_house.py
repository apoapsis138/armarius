"""What a character is in the Order and among the Mythic, chosen on the
desktop: their House and status Virtue on the Creation Worksheet, and who holds
their voting sigil on the sheet.

Books cited:
- What each House gives, the kinds of Mythic Companion, and voting sigils: Ars
  Magica Fifth Edition: Definitive Edition, pp. 46, 56 and 224
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    buttons_of,
    listed_in,
    pick,
    press,
    press_on,
    rows,
    saga,
    sagas_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtWidgets import QComboBox, QDialog, QWidget

from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.records import AbilityXp, Character, Grant, TakenEntry
from armarius.seats import Viewer
from armarius.store import SagaReader

BY_GUERNICUS = Grant(
    by="house_guernicus", by_house=True, reason="House Guernicus", book="DE", page=46
)
PIA = Character(
    id="ch-pia",
    name="Pia",
    type="magus",
    play_state="In Creation",
    house="house_guernicus",
    virtues_and_flaws=(
        TakenEntry(id="vf_hermetic_prestige", copy_id="p", grant=BY_GUERNICUS),
    ),
)
#: Redcap opens House Mercere, so they are of the Order without being a magus.
RHYS = Character(
    id="ch-rhys", name="Rhys", virtues_and_flaws=(TakenEntry(id="vf_redcap"),)
)
OTTO = Character(id="ch-otto", name="Otto", owner="ana", known=True)


def _saved(path: Path, character_id: str) -> Character:
    with SagaReader.open(path) as reader:
        return reader.get(Character, character_id).record


def _shown(window: MainWindow) -> QWidget:
    codex = window.page().findChild(Codex)
    assert codex is not None
    shown = codex.pages.currentWidget()
    assert shown is not None
    return shown


def _press(
    window: MainWindow,
    label: str,
    *drives: Callable[[QDialog], None],
    section: str = "",
) -> list[str]:
    """Press the button on show; what each box it opens is titled."""
    titles = answers(window, *drives)
    press_on(_shown(window), label, section)
    return titles


@pytest.mark.shows("tab/worksheet/Concept | Edit House")
@pytest.mark.shows("tab/worksheet/Concept | Choose status Virtue")
def test_the_concept_step_chooses_a_house_and_a_status_virtue(
    window: MainWindow, sagas: Path
):
    otto = replace(OTTO, type="Mythic Companion", play_state="In Creation")
    path = saga(sagas, records=(PIA, otto))
    window.open_saga(path)
    window.open_worksheet(PIA.id)

    def bonisagus(box: QDialog) -> None:
        pick(box, "House", "house_bonisagus")
        press(box, "Save")
        assert box.isVisible() and "Free Virtue: choose one." in box.says.text()
        pick(box, "Free Virtue", "Puissant Magic Theory")
        assert box.says.text().split("<br>") == [
            "They gain Puissant Magic Theory, free from the House.",
            "Hermetic Prestige goes, as House Guernicus gave it.",
        ]
        press(box, "Save")

    assert _press(window, "Edit House", bonisagus) == ["Edit House"]
    pia = _saved(path, PIA.id)
    assert [held.id for held in pia.virtues_and_flaws] == ["vf_puissant_ability"]
    assert "Bonisagus" in words(_shown(window))

    def merinita(box: QDialog) -> None:
        pick(box, "House", "house_merinita")
        said = box.says.text()
        # The Virtue isn't in the catalog yet, and is said by its name.
        assert "They gain Faerie Magic, free from the House, and the Ability" in said
        assert "A Warping Point is still to come, unless they have" in said
        press(box, "Save")

    _press(window, "Edit House", merinita)
    pia = _saved(path, PIA.id)
    assert (pia.house, [held.id for held in pia.virtues_and_flaws]) == (
        "house_merinita",
        ["vf_faerie_magic"],
    )
    assert AbilityXp in map(type, pia.abilities)
    assert any("Warping Point" in each for each in words(_shown(window)))
    codex = window.page().findChild(Codex)
    assert codex is not None and codex.open_chapter("Virtues and Flaws")
    said = words(_shown(window))
    assert said[said.index("Free from the House") + 1] == "Faerie Magic"
    assert "Not in the catalog" not in said

    window.open_worksheet(OTTO.id)

    def choices(box: QDialog) -> None:
        assert box.windowTitle() == "Devil Child"
        pick(box, "Free Virtue", "Demonic Might")
        flaw = rows(box)["Flaw"]
        assert isinstance(flaw, QComboBox) and flaw.currentText() == "Tragic Life"
        press(box, "Choose")

    def devil_child(box: QDialog) -> None:
        listed = listed_in(box)
        assert list(listed) == [
            "Devil Child",
            "Faerie Doctor",
            "Nephilim",
            "Spirit Votary",
        ]
        assert "Next, choose: Free Virtue, Flaw." in box.says.text()
        press(box, "Choose")

    titles = _press(window, "Choose status Virtue", devil_child, choices)
    assert titles == ["Choose the Mythic Companion status Virtue", "Devil Child"]
    otto = _saved(path, OTTO.id)
    assert otto.mythic_kind == "kind_devil_child"
    assert {"vf_devil_child", "vf_demonic_might", "vf_tragic_life"} <= {
        held.id for held in otto.virtues_and_flaws
    }


@pytest.mark.shows(
    "tab/character/Description | Description > Hermetic Background: voting sigil holder"
)
def test_a_storyguide_says_who_holds_a_voting_sigil(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    pia = replace(PIA, play_state="In Play", owner="ana", known=True)
    path = saga(sagas, records=(pia, RHYS, OTTO))
    window.open_saga(path)

    def held_by(holder: str) -> Callable[[QDialog], None]:
        def drive(box: QDialog) -> None:
            field = rows(box)["Voting sigil held by"]
            assert isinstance(field, QComboBox)
            said = [field.itemText(at) for at in range(field.count())]
            assert said == ["(they cast it)", "Rhys"]  # Otto isn't of the Order.
            pick(box, "Voting sigil held by", holder)
            press(box, "Save")

        return drive

    def says() -> list[str]:
        said = words(_shown(window))
        at = said.index("Voting sigil")
        return said[at : at + 2]

    window.open_character(pia.id)
    assert says() == ["Voting sigil", "They cast it"]
    _press(window, "Edit", held_by(RHYS.id), section="hermetic_background")
    assert says() == ["Voting sigil", "Rhys holds it"]
    assert _saved(path, pia.id).sigil_holder_id == RHYS.id

    # Their player doesn't know Rhys, so isn't told that someone holds it.
    monkeypatch.setattr("armarius.gui.window.DESKTOP", Viewer("ana", "player"))
    window.open_character(pia.id)
    assert "Voting sigil" not in words(_shown(window))
    assert not buttons_of(_shown(window), "hermetic_background")

    monkeypatch.undo()
    window.open_character(pia.id)
    _press(window, "Edit", held_by("(none)"), section="hermetic_background")
    assert _saved(path, pia.id).sigil_holder_id is None
