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
from conftest import writer_on
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    buttons_of,
    listed_in,
    pick,
    picks_in_a_list,
    press,
    press_on,
    rows,
    saga,
    sagas_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QLineEdit,
    QPushButton,
    QWidget,
)

from armarius.catalog import Catalog, CreationStage, load_definitive_edition
from armarius.commands import Applied
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.port.biography import AgeForm, ApprenticeshipAgeForm, BiographyForm
from armarius.port.forms import FormRequest
from armarius.records import AbilityXp, Character, Grant, TakenEntry
from armarius.seats import DESKTOP, Viewer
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


def _leaves_merinita_for_jerbiton(window: MainWindow) -> None:
    def jerbiton(box: QDialog) -> None:
        pick(box, "House", "house_jerbiton")
        picks_in_a_list(window, box, "Minor Virtue", "Puissant Ability")
        pick(box, "Ability", "ab_awareness")
        assert "gave it, and so does the Ability" in box.says.text()
        press(box, "Save")

    def as_chosen(box: QDialog) -> None:
        # What the House gave them already is still there to choose.
        field = rows(box)["Ability"]
        assert isinstance(field, QComboBox) and field.currentData() == "ab_awareness"
        press(box, "Cancel")

    _press(window, "Edit House", jerbiton)
    _press(window, "Edit House", as_chosen)


def _joins_merinita(window: MainWindow, path: Path) -> None:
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

    _joins_merinita(window, path)

    codex = window.page().findChild(Codex)
    assert codex is not None and codex.open_chapter("Virtues and Flaws")
    said = words(_shown(window))
    assert said[said.index("Free from the House") + 1] == "Faerie Magic"
    assert "Not in the catalog" not in said

    assert codex.open_chapter("Concept")
    _leaves_merinita_for_jerbiton(window)

    window.open_worksheet(OTTO.id)

    def choices(box: QDialog) -> None:
        assert box.windowTitle() == "Devil Child"
        pick(box, "Free Virtue", "Demonic Might")
        flaw = rows(box)["Flaw"]
        assert isinstance(flaw, QPushButton) and flaw.text() == "Tragic Life"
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

    def again(box: QDialog) -> None:
        assert len(listed_in(box)) == 4 and list(rows(box)) == []
        press(box, "Cancel")

    _press(window, "Choose status Virtue", again)


@pytest.mark.shows(
    "tab/character/Description | Description > Hermetic Background: voting sigil holder"
)
def test_a_storyguide_says_who_holds_a_voting_sigil(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    pia = replace(PIA, play_state="In Play", owner="ana", known=True)
    namesake = replace(RHYS, id="ch-rhys-2")
    path = saga(sagas, records=(pia, RHYS, namesake, OTTO))
    window.open_saga(path)

    def held_by(holder: str) -> Callable[[QDialog], None]:
        def drive(box: QDialog) -> None:
            field = rows(box)["Voting sigil held by"]
            assert isinstance(field, QComboBox)
            said = [field.itemText(at) for at in range(field.count())]
            assert said == [
                "(they cast it)",
                "Rhys",
                "Rhys",
            ]  # Otto isn't of the Order.
            pick(box, "Voting sigil held by", holder)
            if holder == namesake.id:
                pick(box, "Voting sigil held by", RHYS.id)
                QTest.keyClicks(field, "rhys")
                popup = field.completer().popup()
                assert popup is not None
                popup.setCurrentIndex(popup.model().index(1, 0))
                QTest.keyClick(popup, Qt.Key.Key_Return)
                QApplication.processEvents()
                assert field.currentData() == namesake.id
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
    _press(window, "Edit", held_by(namesake.id), section="hermetic_background")
    assert _saved(path, pia.id).sigil_holder_id == namesake.id

    # Their player doesn't know Rhys, so isn't told that someone holds it.
    monkeypatch.setattr("armarius.gui.window.DESKTOP", Viewer("ana", "player"))
    window.open_character(pia.id)
    assert "Voting sigil" not in words(_shown(window))
    assert not buttons_of(_shown(window), "hermetic_background")

    monkeypatch.undo()
    window.open_character(pia.id)
    _press(window, "Edit", held_by("(none)"), section="hermetic_background")
    assert _saved(path, pia.id).sigil_holder_id is None


@pytest.mark.shows("tab/worksheet/Concept")
def test_the_concept_step_sets_the_age_an_apprenticeship_began(
    window: MainWindow, sagas: Path
):
    otto = replace(OTTO, play_state="In Creation")
    ada = replace(PIA, id="ch-ada", name="Ada", play_state="In Play")
    pia = replace(PIA, apprenticed_at=10, year_of_birth=1200)
    path = saga(sagas, records=(pia, otto, ada))
    window.open_saga(path)
    label, button = "Age of Apprenticeship", "Edit Age of Apprenticeship"
    # No box for one with no apprenticeship ahead, nor for one In Play.
    with SagaReader.open(path) as reader:
        for form in (
            ApprenticeshipAgeForm(character_id=otto.id),
            ApprenticeshipAgeForm(character_id=ada.id),
            AgeForm(character_id=ada.id),
        ):
            assert form.request(reader, DESKTOP, load_definitive_edition()) is None
        # Nor for a player whose character it isn't.
        theirs = AgeForm(character_id=otto.id)
        ben = Viewer("ben", "player")
        assert theirs.request(reader, ben, load_definitive_edition()) is None
        detail = BiographyForm(character_id=PIA.id)
        asked = detail.request(reader, DESKTOP, load_definitive_edition())
        assert asked is not None and not asked.asks({"age": "1210"}).problem
        assert "in the future" in asked.asks({"age": "1211"}).problem

    window.open_worksheet(otto.id)
    assert label not in words(_shown(window))
    assert button not in buttons_of(_shown(window))

    def says() -> str:
        said = words(_shown(window))
        return said[said.index(label) + 1]

    def types(age: str, saves: bool = True) -> Callable[[QDialog], None]:
        def drive(box: QDialog) -> None:
            field = rows(box)[label]
            assert isinstance(field, QLineEdit)
            field.selectAll()
            QTest.keyClick(field, Qt.Key.Key_Delete)
            QTest.keyClicks(field, age)
            press(box, "Save")
            assert box.isVisible() is not saves

        return drive

    window.open_worksheet(PIA.id)
    assert says() == "10"
    with SagaReader.open(path) as reader:
        before = reader.change_counter
    _press(window, button, types("-1", saves=False))
    _press(window, button, types("21", saves=False))
    with SagaReader.open(path) as reader:
        assert reader.change_counter == before
    _press(window, button, types("12"))
    assert (says(), _saved(path, PIA.id).apprenticed_at) == ("12", 12)
    _press(window, button, types(""))
    assert (says(), _saved(path, PIA.id).apprenticed_at) == ("(not set)", None)


def test_a_player_says_when_their_own_companion_was_apprenticed(tmp_path: Path):
    # The apprenticeship stage, opened to a companion as a Redcap's would be.
    catalog = load_definitive_edition()
    stage = catalog.entries["stage_apprenticeship"]
    assert isinstance(stage, CreationStage)
    opened = replace(stage, character_types=(*stage.character_types, "companion"))
    catalog = Catalog({**catalog.entries, stage.id: opened}, catalog.packs)
    mine = replace(OTTO, play_state="In Creation", owner="ana")
    theirs = replace(mine, id="ch-bea", owner="bea")
    played = replace(mine, id="ch-old", play_state="In Play")
    path = saga(tmp_path, records=(mine, theirs, played))
    ana = Viewer("ana", "player")

    with SagaReader.open(path) as reader, writer_on(path) as writer:
        writer.admit("ana", "player")

        def box(who: str) -> FormRequest | None:
            form = ApprenticeshipAgeForm(character_id=who)
            return form.request(reader, ana, catalog)

        assert box(theirs.id) is None and box(played.id) is None
        for typed_age, saved in (("9", 9), ("", None)):
            form = box(mine.id)
            assert form is not None
            command = form.command({"apprenticed_at": typed_age})
            assert isinstance(writer.submit(command).result(10), Applied)
            assert reader.get(Character, mine.id).record.apprenticed_at == saved
