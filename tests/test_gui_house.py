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
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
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


def _choose_in_list(box: QDialog, name: str) -> None:
    listed = box.findChild(QListWidget, "chooseList")
    assert listed is not None
    listed.setCurrentItem(listed_in(box)[name])
    QApplication.processEvents()


def _leaves_merinita_for_jerbiton(window: MainWindow) -> None:
    def pick_jerbiton(box: QDialog) -> None:
        _choose_in_list(box, "Jerbiton")
        press(box, "Save")

    def pick_virtue(box: QDialog) -> None:
        assert box.windowTitle() == "Jerbiton"
        _choose_in_list(box, "Puissant Ability")
        press(box, "Save")

    def pick_ability(box: QDialog) -> None:
        assert box.windowTitle() == "Puissant Ability"
        pick(box, "Ability", "ab_awareness")
        assert "gave it, and so does the Ability" in box.says.text()
        press(box, "Save")

    def keep_jerbiton(box: QDialog) -> None:
        press(box, "Save")

    def as_chosen(box: QDialog) -> None:
        # What the House gave them already is still there to choose.
        field = rows(box)["Ability"]
        assert isinstance(field, QComboBox) and field.currentData() == "ab_awareness"
        press(box, "Cancel")

    _press(window, "Edit House", pick_jerbiton, pick_virtue, pick_ability)
    _press(window, "Edit House", keep_jerbiton, as_chosen)


def _joins_merinita(window: MainWindow, path: Path) -> None:
    def merinita(box: QDialog) -> None:
        _choose_in_list(box, "Merinita")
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

    def pick_bonisagus(box: QDialog) -> None:
        _choose_in_list(box, "Bonisagus")
        assert "Next, choose: Free Virtue." in box.says.text()
        press(box, "Save")

    def bonisagus_choices(box: QDialog) -> None:
        assert box.windowTitle() == "Bonisagus"
        press(box, "Save")
        assert box.isVisible() and "Free Virtue: choose one." in box.says.text()
        pick(box, "Free Virtue", "Puissant Magic Theory")
        assert box.says.text().split("<br>") == [
            "They gain Puissant Magic Theory, free from the House.",
            "Hermetic Prestige goes, as House Guernicus gave it.",
        ]
        press(box, "Save")

    assert _press(window, "Edit House", pick_bonisagus, bonisagus_choices) == [
        "Edit House",
        "Bonisagus",
    ]
    pia = _saved(path, PIA.id)
    assert [held.id for held in pia.virtues_and_flaws] == ["vf_puissant_ability"]
    assert any("Bonisagus" in each for each in words(_shown(window)))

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


def _edit_sigil_as_player(
    window: MainWindow,
    path: Path,
    pia_id: str,
    namesake_id: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert window.saga is not None
    window.saga.writer.admit("ana", "player")
    monkeypatch.setattr("armarius.gui.window.DESKTOP", Viewer("ana", "player"))
    monkeypatch.setattr("armarius.gui.changes.DESKTOP", Viewer("ana", "player"))
    window.open_character(pia_id)
    assert "Voting Sigil held by" not in words(_shown(window))

    def edit_sigil(box: QDialog) -> None:
        fields = rows(box)
        assert list(fields) == ["Wizard's Sigil"]
        sigil = fields["Wizard's Sigil"]
        assert isinstance(sigil, QPlainTextEdit)
        sigil.setPlainText("A scent of lavender and ozone.")
        press(box, "Save")

    _press(window, "Edit", edit_sigil, section="hermetic_background")
    saved = _saved(path, pia_id)
    assert saved.wizard_sigil == "A scent of lavender and ozone."
    assert saved.sigil_holder_id == namesake_id

    monkeypatch.setattr("armarius.gui.window.DESKTOP", Viewer("ben", "player"))
    monkeypatch.setattr("armarius.gui.changes.DESKTOP", Viewer("ben", "player"))
    window.open_character(pia_id)
    assert not buttons_of(_shown(window), "hermetic_background")


@pytest.mark.shows(
    "tab/character/Description | Description > Hermetic Background: voting sigil holder"
)
def test_a_storyguide_says_who_holds_a_voting_sigil(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    pia = replace(PIA, play_state="In Play", owner="ana", known=True)
    leandro = Character(
        id="ch-leandro", name="Leandro", type="magus", house="house_tremere"
    )
    namesake = replace(RHYS, id="ch-rhys-2")
    path = saga(sagas, records=(pia, leandro, RHYS, namesake, OTTO))
    window.open_saga(path)

    def held_by(holder: str) -> Callable[[QDialog], None]:
        def drive(box: QDialog) -> None:
            field = rows(box)["Voting Sigil held by"]
            assert isinstance(field, QComboBox)
            said = [field.itemText(at) for at in range(field.count())]
            assert said == [
                "Self",
                "Leandro ex Tremere",
                "Rhys",
                "Rhys",
            ]  # Otto isn't of the Order.
            pick(box, "Voting Sigil held by", holder)
            if holder == namesake.id:
                pick(box, "Voting Sigil held by", RHYS.id)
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
        at = said.index("Voting Sigil held by")
        return said[at : at + 2]

    window.open_character(pia.id)
    assert says() == ["Voting Sigil held by", "Self"]
    _press(window, "Edit", held_by(leandro.id), section="hermetic_background")
    assert says() == ["Voting Sigil held by", "Leandro ex Tremere"]
    assert _saved(path, pia.id).sigil_holder_id == leandro.id
    _press(window, "Edit", held_by(RHYS.id), section="hermetic_background")
    assert says() == ["Voting Sigil held by", "Rhys"]
    assert _saved(path, pia.id).sigil_holder_id == RHYS.id
    _press(window, "Edit", held_by(namesake.id), section="hermetic_background")
    assert _saved(path, pia.id).sigil_holder_id == namesake.id

    _edit_sigil_as_player(window, path, pia.id, namesake.id, monkeypatch)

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


def test_house_text_is_readable_in_picker_sheet_and_worksheet(
    window: MainWindow, sagas: Path
):
    """A House's Prima/Primus, Domus Magna and book text show in Edit House,
    the sheet's Hermetic Background and the Worksheet's Concept step, each
    opening the full text (DE pp. 13-17)."""
    criamon = replace(
        PIA,
        id="ch-leandro",
        name="Leandro",
        house="house_criamon",
        wizard_sigil="The faint sound of distant raven calls.",
    )
    path = saga(sagas, records=(criamon,))
    window.open_saga(path)

    # On the sheet, Hermetic Background names Prima, Domus Magna, Voting Sigil
    # held by, Wizard's Sigil, and links the House name into the Inspector.
    window.open_character(criamon.id)
    codex = window.page().findChild(Codex)
    assert codex is not None
    shown = _shown(window)
    said = words(shown)
    assert "Prima" in said and "Muscaria" in said
    assert "Domus Magna" in said and "Cave of Twisting Shadows" in said
    assert "Voting Sigil held by" in said and "Self" in said
    assert "Wizard's Sigil" in said and criamon.wizard_sigil in said
    house_link = next(
        label
        for label in shown.findChildren(QLabel)
        if "Criamon" in label.text() and "<a " in label.text()
    )
    house_link.linkActivated.emit("House")
    QApplication.processEvents()
    assert codex.inspector.title.text() == "House Criamon"
    assert codex.inspector.subtitle.text() == "Hermetic House"
    body = codex.inspector.body.text()
    assert "Muscaria" in body and "Greater Alps Tribunal" in body
    assert "DE p. 13" in body
    more = next(
        b for b in codex.inspector.findChildren(QPushButton) if b.text() == "More"
    )
    QTest.mouseClick(more, Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    reading = codex.inspector.reading.window
    assert reading is not None and reading.isVisible()
    full = " ".join(label.text() for label in reading.findChildren(QLabel))
    assert "Empedocles" in full and "DE p. 13" in full
    reading.close()

    # On the Worksheet, Concept links the House name into the Inspector too,
    # and Edit House lists the Houses with their summary and Read in full.
    window.open_worksheet(criamon.id)
    ws_codex = window.page().findChild(Codex)
    assert ws_codex is not None
    ws_link = next(
        label
        for label in _shown(window).findChildren(QLabel)
        if "Criamon" in label.text() and "<a " in label.text()
    )
    ws_link.linkActivated.emit("House")
    QApplication.processEvents()
    assert ws_codex.inspector.title.text() == "House Criamon"
    assert any(b.text() == "More" for b in ws_codex.inspector.findChildren(QPushButton))

    def inspect_picker(box: QDialog) -> None:
        listed = listed_in(box)
        assert "(none selected)" in listed and "Criamon" in listed
        press(box, "Cancel")

    _press(window, "Edit House", inspect_picker)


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
