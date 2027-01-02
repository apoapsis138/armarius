"""Who a character is and their Secrets, drawn offscreen: the sheet's Description
and Secrets chapters, its portrait and its Confidence, at the desk and at a
player's seat."""

from __future__ import annotations

from dataclasses import replace
from html import unescape
from pathlib import Path

import fixture_saga
import pytest
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    buttons_of,
    pick,
    press,
    press_on,
    saga,
    sagas_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtCore import QBuffer, QIODevice, QPoint, QSize, Qt
from PySide6.QtGui import QImage, QImageWriter
from PySide6.QtWidgets import QApplication, QDialog, QLabel

from armarius.commands import Applied, Command, Desk, Put, RecordsRead, SetMedics
from armarius.gui.character_sheet import CharacterSheet
from armarius.gui.characteristic_cards import CharacterHeader
from armarius.gui.form_window import FormWindow
from armarius.gui.portrait_frame import Frame
from armarius.gui.score_bars import Pips, ScoreBar
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.records import AbilityXp, Character, Medic, PersonalityTrait, Secret
from armarius.seats import Viewer
from armarius.store import SagaReader, SagaStore

#: Words that would draw a picture or a link if they were taken for markup.
SLY = '<img src="file:///c:/x.png"><a href="x">Sly</a> [b]bold[/b]'
MAGUS = replace(fixture_saga.LEANDRO, id="ch-leandro", covenant_id=None, owner="seat-2")
GROG = Character(id="ch-hound", name="Hound", type="grog", known=True)


def _codex(window: MainWindow) -> Codex:
    found = window.page().findChild(Codex)
    assert found is not None
    return found


def _open(window: MainWindow, character_id: str, chapter: str) -> list[str]:
    """What a chapter of the character's sheet says."""
    window.open_character(character_id)
    codex = _codex(window)
    assert codex.open_chapter(chapter)
    return words(codex.pages.currentWidget())


@pytest.mark.shows("tab/character/Description")
@pytest.mark.shows("tab/character/Description | Description > At a Glance")
@pytest.mark.shows(
    "tab/character/Description | "
    "Description > Hermetic Background: House and Age of Apprenticeship"
)
@pytest.mark.shows("tab/character/Description | Description > Personality Traits")
@pytest.mark.shows("tab/character/Description | Description > Reputations")
@pytest.mark.shows("tab/character/Description | Description > Notes & Goals")
@pytest.mark.shows("tab/character/Description | Description > Biographical Detail")
def test_the_description_chapter_says_what_was_recorded_as_it_was_written(
    window: MainWindow, sagas: Path
):
    traits = (PersonalityTrait(name=SLY, score=-1), *MAGUS.personality_traits[:1])
    sly = replace(
        MAGUS,
        personality_traits=traits,
        player_name=SLY,
        appearance=SLY,
        private_notes=SLY,
        secrets=(Secret(id="s-1", title=SLY, text=SLY),),
    )
    window.open_saga(saga(sagas, records=(sly, GROG)))

    said = _open(window, MAGUS.id, "Description")
    for expected in (
        ("At a Glance", "Age", "50", "Covenant", "—", "Type", "Magus", "Size", "0"),
        ("Personality Traits (2)", SLY, "-1", "Brave", "+2"),
        ("Reputations (2)", "Wise", "+2", "17/30"),
        ("Keeps odd company (bad)", "+1", "7/15"),
        ("Biographical Detail", "Player", SLY, "Birth Name", "Leandro Tintore"),
        ("Handedness", "Left", "Appearance"),
    ):
        first = said.index(expected[0])
        assert tuple(said[first : first + len(expected)]) == expected
    hb = said.index("Hermetic Background")
    assert said[hb : hb + 2] == ["Hermetic Background", "House"]
    assert "Criamon" in said[hb + 2] and "<a " in said[hb + 2]
    assert tuple(said[hb + 3 : hb + 15]) == (
        "Prima",
        "Muscaria",
        "Domus Magna",
        "Cave of Twisting Shadows",
        "Parens",
        "—",
        "Age of Apprenticeship",
        "10",
        "Voting Sigil held by",
        "Self",
        "Wizard's Sigil",
        "—",
    )
    shown = _codex(window).pages.currentWidget()
    assert shown is not None
    bars = [(bar.score, bar.from_middle) for bar in shown.findChildren(ScoreBar)]
    assert bars == [(-1, True), (2, True), (2, True), (1, True)]

    # Words someone wrote are shown as letters, never drawn as markup.
    _open(window, MAGUS.id, "Secrets")
    written = [
        label
        for label in window.page().findChildren(QLabel)
        if "Sly" in label.text() and label.text() != SLY
    ]
    assert len(written) >= 3  # the notes, the appearance and the Secret
    for label in written:
        assert "<img" not in label.text() and "<a " not in label.text()
        assert SLY in unescape(label.text())
    for label in window.page().findChildren(QLabel):
        if label.text() == SLY:
            assert label.textFormat() == Qt.TextFormat.PlainText

    empty = _open(window, GROG.id, "Description")
    assert "Hermetic Background" not in empty
    assert empty.count("None recorded.") == 3  # Goals, Personality Traits, Reputations
    assert empty.count("Nothing recorded yet.") == 3  # Notes, Appearance, Biography
    none = "No secrets yet: add what only you should know, one secret at a time."
    assert none in _open(window, GROG.id, "Secrets")


@pytest.mark.shows("tab/character/Secrets")
@pytest.mark.shows("tab/character/Secrets | Secrets > Secrets")
@pytest.mark.shows("tab/character/Secrets | Secrets > Known secrets")
def test_a_player_sees_only_what_was_revealed_and_no_other_players_notes(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    told, kept = MAGUS.secrets
    window.open_saga(saga(sagas, records=(MAGUS, GROG)))
    said = _open(window, MAGUS.id, "Secrets")
    assert {"Secrets (2)", "Secret", "Revealed", told.title, kept.title} <= set(said)
    assert {"Revealed Autumn 1219", "Not revealed"} <= set(said)
    assert told.text in " ".join(said) and kept.text in " ".join(said)

    for seat, notes in (("seat-2", True), ("seat-3", False)):
        monkeypatch.setattr(window, "viewer", Viewer(seat, "player"))
        said = " ".join(_open(window, MAGUS.id, "Known"))
        assert told.title in said and told.text in said
        assert "Secrets" not in _codex(window).chapters()
        described = _open(window, MAGUS.id, "Description")
        assert ("Notes" in described) is notes
        everything = " ".join(words(window.page()))
        assert kept.title not in everything and kept.text not in everything
        assert ("Still owes the miller" in everything) is notes
        window.open_character(GROG.id)
        assert not {"Secrets", "Known"} & set(_codex(window).chapters())


@pytest.mark.shows("page/character | Header: portrait")
@pytest.mark.shows("page/character | Header: Confidence score and pips")
@pytest.mark.shows(
    "page/character | Inspector at rest: Age, Profession, portrait problem"
)
@pytest.mark.shows("page/character | Inspector: title or Profession")
def test_the_header_shows_a_portrait_and_the_inspector_says_when_it_cannot(
    window: MainWindow, sagas: Path
):
    path = sagas / "Matrix.armarius"
    fixture_saga.build(path)
    large = QImage(4000, 6000, QImage.Format.Format_RGB32)
    large.fill(Qt.GlobalColor.blue)
    kept = QBuffer()
    kept.open(QIODevice.OpenModeFlag.WriteOnly)
    QImageWriter(kept, b"png").write(large)
    gone = replace(GROG, title_profession="Miller", portrait="0" * 64 + ".png")
    with SagaStore.open(path) as store, store.write() as tx:
        tx.keep_missing_picture("portraits", str(gone.portrait))
        tx.put(gone)
        portrait = tx.keep_picture("portraits", bytes(kept.data().data()))
        rich = replace(fixture_saga.LEANDRO, id="rich", portrait=portrait)
        tx.put(replace(rich, confidence_gained=100))
        tx.put(replace(rich, id="spent", confidence_spent=5))
    window.resize(1280, 860)
    window.open_saga(path)

    def shown(character_id: str) -> tuple[Frame, list[Pips], str]:
        window.open_character(character_id)
        QApplication.processEvents()
        header = window.page().findChild(CharacterHeader)
        assert header is not None
        return (
            header.frame,
            header.findChildren(Pips),
            _codex(window).inspector.body.text(),
        )

    frame, pips, resting = shown(fixture_saga.LEANDRO.id)
    assert frame.has_picture() and not frame.marked()
    # Leandro has spent one of the 3 Confidence Points he began with.
    assert [(each.filled, each.total) for each in pips] == [(2, 5)]
    assert "Age:" in resting and "portrait" not in resting

    # A large portrait and a hundred points more leave the window its size.
    frame, pips, resting = shown("rich")
    assert frame.has_picture() and window.size() == QSize(1280, 860)
    assert pips[0].filled == 102 and pips[0].width() == Pips.MOST * Pips.SIZE
    assert [(each.filled, each.total) for each in shown("spent")[1]] == [(0, 5)]

    frame, pips, resting = shown(gone.id)
    assert frame.marked() and not frame.has_picture()
    assert pips == []  # a grog has no Confidence (DE p. 52)
    assert "Profession:" in resting and "Miller" in resting
    said = "The portrait can't be drawn: the picture is missing. Click the portrait"
    assert "✘" in resting and said in unescape(resting)

    # It hangs over the rail, clear of the name, however short the window.
    for height in (860, 640):
        window.resize(1280, height)
        QApplication.processEvents()
        header = window.page().findChild(CharacterHeader)
        assert header is not None
        assert header.rect().contains(header.frame.geometry())
        name = header.title.mapTo(header, QPoint(0, 0))
        assert header.frame.geometry().right() < name.x()


def test_a_hidden_characters_page_lists_who_knows_their_name_and_forgets_one(
    window: MainWindow, sagas: Path
):
    """The page is drawn again after it, though no record changed."""
    hidden = Character(
        id="ch-isolde",
        name="Isolde",
        play_state="In Play",
        abilities=(AbilityXp(id="ab_chirurgy", xp=30),),
    )
    played = {"Sam": "Leandro", "Robin": "Alys"}
    patients = {
        name: Character(id=f"ch-{name.lower()}", name=name, play_state="In Play")
        for name in played.values()
    }
    path = saga(sagas, records=(hidden, *patients.values()))
    window.open_saga(path)
    assert window.saga is not None
    writer = window.saga.writer
    assert "Known by Name" not in " ".join(_open(window, hidden.id, "Description"))

    def think_again(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        pick(box, "Chirurgeon", f"who {hidden.id}")
        QApplication.processEvents()
        assert box.confirm.text() == "Save and Reveal"
        press(box, "Cancel")

    for name, plays in played.items():
        owner = writer.seats.create_player(name, "player").id
        who = replace(patients[plays], owner=owner)
        read = _read(path, who)
        _submit(window, Put(actor=Desk(), read=read, record=who, words="Changed."))
        _open(window, who.id, "Description")
        answers(window, think_again)
        press_on(window, "Edit Care", "care")
        with SagaReader.open(path) as reader:
            assert reader.get(Character, who.id).record.chirurgeon is None
            assert owner not in {each.player_id for each in reader.disclosures()}
        tended = SetMedics(
            actor=Desk(),
            read=_read(path, who),
            character_id=who.id,
            chirurgeon=Medic(character_id=hidden.id),
            agreed=frozenset({(hidden.id, owner)}),
        )
        _submit(window, tended)

    said = _open(window, hidden.id, "Description")
    first = said.index("Known by Name (2)")
    assert said.index("At a Glance") < first < said.index("Personality Traits (0)")
    page = _codex(window).pages.currentWidget()
    assert page is not None
    assert {"Sam", "Leandro", "Robin", "Alys"} <= set(words(page))
    forget = buttons_of(page, "known_by_name")["✘ Forget"]
    assert {each.accessibleName() for each in forget} == {
        "Forget: Sam",
        "Forget: Robin",
    }

    def agree(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert "Sam will no longer know Isolde by name." in unescape(box.says.text())
        assert box.cancel.isDefault()
        press(box, "Forget")

    titles = answers(window, agree)
    next(x for x in forget if x.accessibleName() == "Forget: Sam").click()
    QApplication.processEvents()
    assert titles == ["Forget a Name"]
    said = words(_codex(window).pages.currentWidget())
    assert "Known by Name (1)" in said and "Sam" not in said


def _read(path: Path, who: Character) -> RecordsRead:
    with SagaReader.open(path) as reader:
        return RecordsRead(reader.versions([who.id]))


def _submit(window: MainWindow, asked: Command) -> None:
    assert window.saga is not None
    done = window.saga.writer.submit(asked).result(5)
    assert isinstance(done, Applied), done


@pytest.mark.shows(
    "tab/character/Description | Description > Hermetic Background: Parens and Filii"
)
def test_a_parens_and_a_filius_each_open_the_others_sheet(
    window: MainWindow, sagas: Path
):
    parens = Character(
        id="ch-severinus", name="Severinus & Co", type="magus", known=True
    )
    window.open_saga(saga(sagas, records=(parens, replace(MAGUS, parens_id=parens.id))))

    def link(character_id: str, said: str) -> QLabel:
        _open(window, character_id, "Description")
        shown = _codex(window).pages.currentWidget()
        assert shown is not None
        labels = [each for each in shown.findChildren(QLabel) if "<a " in each.text()]
        (found,) = (each for each in labels if f">{said}</a>" in each.text())
        return found

    background = _open(window, parens.id, "Description")
    at = background.index("Filii")
    assert background[at + 1] == "House Criamon"
    for who, said, then in (
        (MAGUS.id, "Severinus &amp; Co", parens.id),
        (parens.id, MAGUS.name, MAGUS.id),
    ):
        found = link(who, said)
        href = found.text().split('href="')[1].split('"')[0]
        found.linkActivated.emit(href)
        QApplication.processEvents()
        page = window.page()
        assert isinstance(page, CharacterSheet) and page.sheet.id == then
