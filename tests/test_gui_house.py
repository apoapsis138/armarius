"""What a character is in the Order and among the Mythic, chosen on the
desktop: their type, House and status Virtue on the Creation Worksheet, and who
holds their voting sigil on the sheet.

Books cited:
- What a magus begins play with: Ars Magica Fifth Edition: Definitive Edition,
  p. 63
- What each House gives, the kinds of Mythic Companion, and voting sigils: Ars
  Magica Fifth Edition: Definitive Edition, pp. 46, 56 and 224
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import replace
from html import unescape
from pathlib import Path

import pytest
from conftest import taken_as, writer_on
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

from armarius.catalog import (
    DE_BOOK,
    Catalog,
    CreationStage,
    House,
    OutOfPlay,
    load_definitive_edition,
)
from armarius.commands import Applied, ChooseHouse, Desk, Put, RecordsRead
from armarius.gui.cards import ClickableCard
from armarius.gui.form_fields import Rows
from armarius.gui.listed_field import ListedField
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.port import character_sheet, character_worksheet
from armarius.port.biography import AgeForm, ApprenticeshipAgeForm, BiographyForm
from armarius.port.forms import FormRequest
from armarius.port.houses import EditHouseForm, HermeticBackgroundForm
from armarius.records import (
    AbilityXp,
    ArtXp,
    Character,
    CreationSpend,
    Grant,
    TakenEntry,
)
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
        assert box.says.text() == "Next, choose: Ability."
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


GUEST = "Guest of House Criamon"


def test_changing_from_magus_says_what_goes_and_deletes_it(
    window: MainWindow, sagas: Path
):
    otto = replace(OTTO, play_state="In Creation")
    spend = CreationSpend(
        budget="stage_apprenticeship", buys="arts", target="creo", amount=15
    )
    given = Grant(by="allowance_magus", reason="Magus", book=DE_BOOK, page=63)
    darius = replace(
        otto,
        id="ch-darius",
        type="magus",
        arts=(ArtXp(art="creo", xp=15),),
        creation_ledger=(spend,),
        virtues_and_flaws=(
            TakenEntry(id="vf_the_gift", grant=given),
            TakenEntry(id="vf_hermetic_magus", grant=given),
        ),
    )
    path = saga(sagas, records=(otto, darius))
    window.open_saga(path)
    window.open_worksheet(OTTO.id)
    gifts = "A magus begins play with The Gift and Hermetic Magus."

    def to_magus(box: QDialog) -> None:
        assert gifts not in words(box)
        pick(box, "Type", "magus")
        assert gifts in words(box)
        box.show()
        fields = box.findChild(Rows)
        assert fields is not None
        bar = fields.verticalScrollBar()
        assert not bar.isVisible() and bar.maximum() == 0
        press(box, "Save")

    _press(window, "Edit type", to_magus)
    magus = _saved(path, OTTO.id)
    assert {each.grant for each in magus.virtues_and_flaws} == {given}
    window.open_worksheet(darius.id)

    def to_companion(box: QDialog) -> None:
        pick(box, "Type", "companion")
        assert (
            "☞ Changing from Magus removes The Gift, Hermetic Magus, and "
            "everything entered on Apprenticeship." in " ".join(words(box))
        )
        press(box, "Save")

    _press(window, "Edit type", to_companion)
    left = _saved(path, darius.id)
    assert not (left.virtues_and_flaws or left.arts or left.creation_ledger)


def _open_step(window: MainWindow, title: str) -> None:
    codex = window.page().findChild(Codex)
    assert codex is not None and codex.open_chapter(title)


def _take_guest(
    window: MainWindow, line: str, *asked: Callable[[QDialog], None]
) -> None:
    """Add it on the worksheet, `asked` driving what it asks as it is ticked."""

    def tick(box: QDialog) -> None:
        listed_in(box)[GUEST].setCheckState(Qt.CheckState.Checked)
        assert unescape(box.says.text()).split("<br>")[:2] == [GUEST, line]
        press(box, "Add 1")

    _open_step(window, "Virtues and Flaws")
    titles = _press(window, "Add Virtues…", tick, *asked)
    assert titles == ["Add Virtues", *(GUEST for _ in asked)]
    _open_step(window, "Concept")


def _origin(window: MainWindow) -> list[str]:
    """The House and House of Origin the Concept step shows."""
    said = [re.sub("<[^>]*>", "", each) for each in words(_shown(window))]
    return [said[said.index(label) + 1] for label in ("House", "House of Origin")]


def _delete_guest(window: MainWindow, character_id: str) -> str:
    """Delete it on the sheet: what the box says."""
    said: list[str] = []

    def agree(box: QDialog) -> None:
        said.append(unescape(box.says.text()))
        press(box, "Delete")

    window.open_character(character_id)
    _open_step(window, "Virtues & Flaws")
    page = _shown(window)
    cards = {c.accessibleName(): c for c in page.findChildren(ClickableCard)}
    cards[GUEST].clicked()
    offered = {
        each.text().strip(): each
        for each in page.findChildren(QPushButton)
        if each.isVisibleTo(page)
    }
    # Which House they were made in is changed with their House.
    assert not offered["Edit"].isEnabled()
    answers(window, agree)
    offered["Delete"].click()
    return said[0]


def test_a_guest_in_play_is_named_their_house_of_origin(
    window: MainWindow, sagas: Path
):
    """One of Criamon already can't become its guest In Play (DE p. 84)."""
    guest = "vf_guest_of_house_criamon"
    nino, unnamed = (
        replace(
            PIA,
            id=f"ch-{number}",
            play_state="In Play",
            house="house_criamon",
            virtues_and_flaws=(taken_as(guest, origin),),
        )
        for number, origin in enumerate(("house_bonisagus", ""))
    )
    member = replace(nino, id="ch-member", virtues_and_flaws=())
    window.open_saga(saga(sagas, records=(PIA, nino, unnamed, member)))
    # The sheet names it after what it says of Criamon, and nothing for none.
    window.open_character(nino.id)
    _open_step(window, "Description")
    assert _origin(window) == ["Criamon", "Bonisagus"]
    said = words(_shown(window))
    assert said[said.index("House of Origin") - 2] == "Domus Magna"
    window.open_character(unnamed.id)
    _open_step(window, "Description")
    assert "House of Origin" not in words(_shown(window))

    def refused(box: QDialog) -> None:
        listed_in(box)[GUEST].setCheckState(Qt.CheckState.Checked)
        assert box.error.text() == "They are already a member of House Criamon."
        assert listed_in(box)[GUEST].checkState() == Qt.CheckState.Unchecked
        press(box, "Cancel")

    window.open_character(member.id)
    _open_step(window, "Virtues & Flaws")
    adds = _shown(window).findChildren(QPushButton)
    titles = answers(window, refused)
    next(each for each in adds if each.accessibleName() == "Add Virtues").click()
    assert titles == ["Add Virtues"]


def test_a_guest_of_criamon_has_a_house_of_origin(window: MainWindow, sagas: Path):
    """By either road, from another House or from Criamon itself (DE p. 84)."""
    rosa = replace(PIA, id="ch-rosa", name="Rosa", house=None, virtues_and_flaws=())
    path = saga(sagas, records=(PIA, rosa))
    window.open_saga(path)
    window.open_worksheet(PIA.id)
    assert "House of Origin" not in words(_shown(window))
    _take_guest(window, "House: Criamon. House of Origin: Guernicus.")
    assert _origin(window) == ["Criamon", "Guernicus"]

    def keep_criamon(box: QDialog) -> None:
        press(box, "Save")

    def to_bjornaer(box: QDialog) -> None:
        assert box.windowTitle() == "Criamon"
        field = rows(box)["House of Origin"]
        assert isinstance(field, QComboBox) and field.currentText() == "Guernicus"
        assert field.itemText(0) == "(none selected)" and field.findText("Criamon") < 0
        # What that House has them choose is asked under it.
        pick(box, "House of Origin", "house_ex_miscellanea")
        assert "Minor Hermetic Virtue" in rows(box)
        pick(box, "House of Origin", "house_bjornaer")
        press(box, "Save")

    _press(window, "Edit House", keep_criamon, to_bjornaer)
    assert _origin(window) == ["Criamon", "Bjornaer"]
    said = _delete_guest(window, PIA.id).split("<br>")
    assert said[1] == "Their House goes back to Bjornaer."
    assert _saved(path, PIA.id).house == "house_bjornaer"

    def criamon(box: QDialog) -> None:
        _choose_in_list(box, "Criamon")
        press(box, "Save")

    def from_bjornaer(box: QDialog) -> None:
        field = rows(box)["House of Origin"]
        assert isinstance(field, QComboBox)
        assert field.currentText() == "(none selected)" and not box.says.text()
        pick(box, "House of Origin", "house_bjornaer")
        assert unescape(box.says.text()).split("<br>") == [
            "They gain Heartbeast, free from the House, and the Ability Heartbeast.",
            "The Enigma goes, as House Criamon gave it, and so does the Ability "
            "Enigmatic Wisdom.",
        ]
        press(box, "Tick it")

    window.open_worksheet(rosa.id)
    _press(window, "Edit House", criamon)
    _take_guest(window, "House: Criamon. House of Origin: Bjornaer.", from_bjornaer)
    assert _origin(window) == ["Criamon", "Bjornaer"]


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
        assert sigil.font().family() == "EB Garamond"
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
@pytest.mark.shows(
    "tab/character/Description | Description > Hermetic Background: "
    "Edit (Wizard's Sigil and voting sigil)"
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


def _assert_house_inspector(
    window: MainWindow, house_name: str, *, open_more: bool = False
) -> None:
    codex = window.page().findChild(Codex)
    assert codex is not None
    link = next(
        label
        for label in _shown(window).findChildren(QLabel)
        if house_name in label.text() and "<a " in label.text()
    )
    link.linkActivated.emit("House")
    QApplication.processEvents()
    assert codex.inspector.title.text() == f"House {house_name}"
    assert codex.inspector.subtitle.text() == "Hermetic House"
    body = codex.inspector.body.text()
    assert "Muscaria" in body and "Greater Alps Tribunal" in body
    assert "Ars Magica Definitive Edition, p. 13" in body
    more = next(
        b for b in codex.inspector.findChildren(QPushButton) if b.text() == "More"
    )
    if open_more:
        QTest.mouseClick(more, Qt.MouseButton.LeftButton)
        QApplication.processEvents()
        reading = codex.inspector.reading.window
        assert reading is not None and reading.isVisible()
        full = " ".join(label.text() for label in reading.findChildren(QLabel))
        assert "Empedocles" in full and "Ars Magica Definitive Edition, p. 13" in full
        reading.close()


@pytest.mark.shows(
    "tab/character/Description | Description > Hermetic Background: "
    "Prima or Primus, Domus Magna and House book text"
)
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

    window.open_character(criamon.id)
    said = words(_shown(window))
    assert "Prima" in said and "Muscaria" in said
    assert "Domus Magna" in said and "Cave of Twisting Shadows" in said
    assert "Voting Sigil held by" in said and "Self" in said
    assert "Wizard's Sigil" in said and criamon.wizard_sigil in said
    _assert_house_inspector(window, "Criamon", open_more=True)

    window.open_worksheet(criamon.id)
    _assert_house_inspector(window, "Criamon", open_more=True)

    def inspect_picker(box: QDialog) -> None:
        listed = listed_in(box)
        assert "(none selected)" in listed and "Criamon" in listed
        field = box.findChild(ListedField)
        assert field is not None
        assert "Muscaria" in field.facts.text()
        assert "Greater Alps Tribunal" in field.facts.text()
        QTest.mouseClick(field.read, Qt.MouseButton.LeftButton)
        QApplication.processEvents()
        picker_reading = field.reading.window
        assert picker_reading is not None and picker_reading.isVisible()
        picker_full = " ".join(
            label.text() for label in picker_reading.findChildren(QLabel)
        )
        assert (
            "Empedocles" in picker_full
            and "Ars Magica Definitive Edition, p. 13" in picker_full
        )
        picker_reading.close()
        press(box, "Cancel")

    _press(window, "Edit House", inspect_picker)


def _assert_out_unknown_and_bare_houses(
    reader: SagaReader,
    with_bare: Catalog,
    out_id: str,
    unknown_id: str,
    bare_id: str,
) -> None:
    out_sheet = character_sheet(reader, DESKTOP, out_id, with_bare)
    assert out_sheet is not None
    out_hb = next(s for s in out_sheet.sections if s.key == "hermetic_background")
    assert out_hb.entries[0].details is not None
    assert "Out of play" in out_hb.entries[0].details.note
    form = EditHouseForm(character_id=out_id).request(reader, DESKTOP, with_bare)
    assert form is not None and form.asked().problem
    leave = form.command({"house": "(none)"})
    assert isinstance(leave, ChooseHouse) and leave.house is None

    unk_ws = character_worksheet(reader, DESKTOP, unknown_id, with_bare)
    assert unk_ws is not None
    concept_house = next(f for f in unk_ws.steps[0].facts if f.label == "House")
    assert concept_house.value == "gone:house_x" and concept_house.details is None

    bare_sheet = character_sheet(reader, DESKTOP, bare_id, with_bare)
    assert bare_sheet is not None
    bare_hb = next(s for s in bare_sheet.sections if s.key == "hermetic_background")
    assert bare_hb.entries[0].details is not None
    assert not bare_hb.entries[0].details.abridged


def _assert_prefilled_ex_miscellanea(tmp_path: Path, catalog: Catalog) -> None:
    """Pre-filled House gifts are not repeated in Edit House's 'Next, choose'."""
    ex_grant = Grant(
        by="house_ex_miscellanea",
        by_house=True,
        reason="House Ex Miscellanea",
        book="DE",
        page=46,
    )
    ex_magus = replace(
        PIA,
        id="ch-ex",
        name="Ebroin",
        house="house_ex_miscellanea",
        virtues_and_flaws=(
            TakenEntry(
                id="vf_adept_laboratory_student",
                grant=replace(ex_grant, choice="minor_virtue"),
            ),
            TakenEntry(
                id="vf_archieunuch",
                grant=replace(ex_grant, choice="major_virtue"),
            ),
        ),
    )
    ex_dir = tmp_path / "ex"
    ex_dir.mkdir()
    ex_path = saga(ex_dir, records=(ex_magus,))
    with SagaReader.open(ex_path) as reader:
        ex_form = EditHouseForm(character_id=ex_magus.id).request(
            reader, DESKTOP, catalog
        )
        assert ex_form is not None
        assert ex_form.asked().says == "Next, choose: Major Hermetic Flaw."


def test_house_edge_cases_and_sigil_concurrency(tmp_path: Path):
    """Edge cases for House display and Wizard's Sigil editing: disputed
    leadership, non-magi, out-of-play/unknown/bare Houses, and concurrent
    holder changes."""
    catalog = load_definitive_edition()
    tytalus_magus = replace(
        PIA, id="ch-tyt", name="Tyt", house="house_tytalus", owner="ana", known=True
    )
    redcap = replace(RHYS, owner="ana", known=True)
    holder = Character(
        id="ch-holder", name="Leandro", type="magus", house="house_tremere", known=True
    )
    held_magus = replace(
        tytalus_magus, id="ch-held", name="Corvinus", sigil_holder_id=holder.id
    )
    bare_house = House(
        id="ours:house_bare",
        name="Bare",
        citation=catalog.entries["house_criamon"].citation,
    )
    out_house = replace(
        catalog.entries["house_criamon"], id="ours:house_gone", name="Old Criamon"
    )
    out_pack = OutOfPlay(
        source_id="s1",
        prefix="ours",
        title="Old Pack",
        entries={out_house.id: out_house},
    )
    with_bare = Catalog(
        {**catalog.entries, bare_house.id: bare_house}, catalog.packs, (out_pack,)
    )
    out_magus = replace(tytalus_magus, id="ch-out", house=out_house.id)
    unknown_magus = replace(tytalus_magus, id="ch-unk", house="gone:house_x")
    bare_magus = replace(tytalus_magus, id="ch-bare", house=bare_house.id)
    records = (
        tytalus_magus,
        redcap,
        holder,
        held_magus,
        OTTO,
        out_magus,
        unknown_magus,
        bare_magus,
    )
    path = saga(tmp_path, records=records)

    with SagaReader.open(path) as reader:
        # Tytalus's disputed Primus/Prima and Normandy Tribunal (DE p. 17).
        tyt_sheet = character_sheet(reader, DESKTOP, tytalus_magus.id, catalog)
        assert tyt_sheet is not None
        hb = next(s for s in tyt_sheet.sections if s.key == "hermetic_background")
        assert [e.cells for e in hb.entries[:3]] == [
            ("House", "Tytalus"),
            ("Prima / Primus", "disputed: Buliste or Harpax"),
            ("Domus Magna", "Fudarus"),
        ]
        assert hb.entries[0].citation is not None
        assert hb.entries[0].citation.printed == "DE p. 17"
        assert hb.entries[0].details is not None
        assert any(
            f.value == "Fudarus, Normandy Tribunal" for f in hb.entries[0].details.facts
        )

        otto_sheet = character_sheet(reader, DESKTOP, OTTO.id, catalog)
        assert otto_sheet is not None
        assert all(s.key != "hermetic_background" for s in otto_sheet.sections)

        red_sheet = character_sheet(reader, Viewer("ana", "player"), redcap.id, catalog)
        assert red_sheet is not None
        red_hb = next(s for s in red_sheet.sections if s.key == "hermetic_background")
        assert all(e.key != "Wizard's Sigil" for e in red_hb.entries)
        assert red_hb.acts == ()

        _assert_out_unknown_and_bare_houses(
            reader, with_bare, out_magus.id, unknown_magus.id, bare_magus.id
        )

        bg_form = HermeticBackgroundForm(character_id=held_magus.id).request(
            reader, DESKTOP, catalog
        )
        assert bg_form is not None
        holder_version = reader.get(Character, holder.id).version

    # Editing only Wizard's Sigil leaves the holder link untouched, so a
    # concurrent change to the holder's record must not refuse the save.
    with writer_on(path, catalog=catalog) as writer:
        changed_holder = Put(
            actor=Desk(),
            read=RecordsRead({holder.id: holder_version}),
            record=replace(holder, private_notes="Updated notes."),
            words="Updated.",
        )
        assert isinstance(writer.submit(changed_holder).result(10), Applied)
        sigil_cmd = bg_form.command(
            {"wizard_sigil": "Smell of ozone.", "holder": holder.id}
        )
        assert isinstance(writer.submit(sigil_cmd).result(10), Applied)
    assert _saved(path, held_magus.id).wizard_sigil == "Smell of ozone."
    assert _saved(path, held_magus.id).sigil_holder_id == holder.id
    _assert_prefilled_ex_miscellanea(tmp_path, catalog)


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
