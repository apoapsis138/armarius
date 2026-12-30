"""A character's magical tradition on the desktop: asked by Edit House on the
Creation Worksheet and by Choose tradition on their sheet, whose chapter for it
shows its text and Abilities.

Books cited:
- The traditions of House Ex Miscellanea: Ars Magica Fifth Edition: Definitive
  Edition, pp. 46 and 243-246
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
    click_rail,
    listed_in,
    menu_of,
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
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QLabel,
    QListWidget,
    QPushButton,
    QWidget,
)

from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.records import AbilityXp, Character, TakenEntry
from armarius.seats import Viewer
from armarius.store import SagaReader

EX_MISC, BEASTS = "house_ex_miscellanea", "tradition_beast_masters"
ULFHILD = Character(
    id="ch-ulfhild",
    name="Ulfhild",
    owner="ana",
    type="magus",
    known=True,
    play_state="In Creation",
)
JOCOSA = replace(ULFHILD, id="ch-jocosa", name="Jocosa", type="companion")


def _held(path: Path, who: Character) -> Character:
    with SagaReader.open(path) as reader:
        return reader.get(Character, who.id).record


def _codex(window: MainWindow) -> Codex:
    codex = window.page().findChild(Codex)
    assert codex is not None
    return codex


def _shown(window: MainWindow) -> QWidget:
    shown = _codex(window).pages.currentWidget()
    assert shown is not None
    return shown


def _ask(window: MainWindow, label: str, *drives: Callable[[QDialog], None]) -> None:
    answers(window, *drives)
    press_on(_shown(window), label)


def _as_player(window: MainWindow, monkeypatch: pytest.MonkeyPatch, who: str) -> None:
    monkeypatch.setattr(window, "viewer", Viewer(who, "player"))


def _choosing(name: str, then: str = "Save") -> Callable[[QDialog], None]:
    def choose(box: QDialog) -> None:
        listed = box.findChild(QListWidget, "chooseList")
        assert listed is not None
        listed.setCurrentItem(listed_in(box)[name])
        QApplication.processEvents()
        press(box, then)

    return choose


@pytest.mark.shows("tab/worksheet/Concept | Tradition line")
@pytest.mark.shows("tab/worksheet/Concept | Choose tradition")
@pytest.mark.shows("tab/worksheet/Concept | Add the tradition's Virtues")
def test_edit_house_asks_for_a_tradition(window: MainWindow, sagas: Path):
    path = saga(sagas, records=(ULFHILD,))
    window.open_saga(path)
    window.open_worksheet(ULFHILD.id)
    assert "Tradition" not in words(_shown(window))

    def beast_masters(box: QDialog) -> None:
        assert next(iter(rows(box))) == "Tradition"
        picks_in_a_list(window, box, "Tradition", "Beast Masters")
        assert list(rows(box)) == ["Tradition", "Minor Magical Focus"]
        typed(box, "Minor Magical Focus", "wolves")
        assert "Summon Animals" in box.says.text()
        press(box, "Save")

    _ask(window, "Edit House", _choosing("Ex Miscellanea"), beast_masters)
    ulfhild = _held(path, ULFHILD)
    assert (ulfhild.house, ulfhild.tradition_id) == (EX_MISC, BEASTS)
    assert len(ulfhild.virtues_and_flaws) == 6
    said = words(_shown(window))
    assert "Beast Masters" in said[said.index("Tradition") + 1]


@pytest.mark.shows("tab/character/Abilities | edit_traditions (More action)")
def test_a_companion_chooses_a_tradition_on_their_sheet(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    """Their player may, and nobody else's."""
    path = saga(sagas, records=(JOCOSA,))
    window.open_saga(path)
    assert window.saga is not None
    window.saga.writer.admit("ana", "player")
    _as_player(window, monkeypatch, "ana")
    window.open_character(JOCOSA.id)
    before = _codex(window).chapters()

    def named(box: QDialog) -> None:
        typed(box, "Name", "Secrets")
        press(box, "Save")

    _ask(window, "Choose tradition", _choosing("Beast Masters", "Cancel"))
    assert _held(path, JOCOSA) == JOCOSA and _codex(window).chapters() == before
    _ask(window, "Choose tradition", _choosing("A tradition of my own…"), named)
    assert _held(path, JOCOSA).tradition_name == "Secrets"
    said = words(_shown(window))
    assert said[said.index("Tradition") + 1] == "Secrets"

    # A name of their own may be a chapter's, so theirs says it is a tradition.
    # Help opens on its topic.
    chapter = "Secrets (tradition)"
    assert set(_codex(window).chapters()) == {*before, chapter}
    click_rail(_codex(window), chapter)
    assert "A tradition of their own." in words(_shown(window))
    window.help.open()
    assert window.help.page is not None
    assert window.help.page.here[0] == "tradition-chapter"
    window.help.close()

    _as_player(window, monkeypatch, "ben")
    window.open_character(JOCOSA.id)
    click_rail(_codex(window), "Description")
    assert "Secrets" in words(_shown(window))
    assert "Choose tradition" not in buttons_of(_shown(window))


def test_in_play_only_their_storyguide_has_them_leave(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    """Its name opens what the book says of it, for their player too."""
    beasts = replace(JOCOSA, play_state="In Play", tradition_id=BEASTS)
    path = saga(sagas, records=(beasts,))
    window.open_saga(path)

    def opened() -> None:
        link = next(
            label
            for label in _shown(window).findChildren(QLabel)
            if "Beast Masters" in label.text() and "<a " in label.text()
        )
        link.linkActivated.emit("Tradition")
        QApplication.processEvents()
        inspector = _codex(window).inspector
        assert inspector.title.text() == "Beast Masters"
        assert inspector.subtitle.text() == "Magical Tradition"
        assert "More" in buttons_of(inspector)

    _as_player(window, monkeypatch, "ana")
    window.open_character(beasts.id)
    opened()
    assert "Choose tradition" not in buttons_of(_shown(window))

    monkeypatch.undo()
    window.open_character(beasts.id)
    opened()
    _ask(window, "Choose tradition", _choosing("(none)"))
    assert _held(path, beasts).tradition_id is None
    assert "Beast Masters" not in _codex(window).chapters()


@pytest.mark.shows("dialog/read-in-full | Read a tradition's chapter")
@pytest.mark.shows("tab/character/Embitterment")
@pytest.mark.shows("tab/character/Summon Animals")
@pytest.mark.shows("tab/character/Whistle Up the Wind")
@pytest.mark.shows("tab/character/Embitterment | Embitterment > Chapter (Nemthengacha)")
@pytest.mark.shows(
    "tab/character/Summon Animals | Summon Animals > Chapter (Beast Masters)"
)
@pytest.mark.shows(
    "tab/character/Whistle Up the Wind | Whistle Up the Wind > Chapter (Tempestaria)"
)
def test_each_of_the_books_traditions_has_its_chapter(window: MainWindow, sagas: Path):
    brought = {
        BEASTS: ("Beast Masters", "vf_summon_animals"),
        "tradition_nemthengacha": ("Nemthengacha", "vf_embitterment"),
        "tradition_tempestaria": ("Tempestaria", "vf_whistle_up_the_wind"),
    }
    people = [
        replace(
            JOCOSA,
            id=f"ch-{key}",
            tradition_id=key,
            virtues_and_flaws=(TakenEntry(id=virtue),),
            abilities=(AbilityXp(id=virtue.replace("vf_", "ab_"), xp=5),),
        )
        for key, (_, virtue) in brought.items()
    ]
    window.open_saga(saga(sagas, records=people))
    for who, (name, _) in zip(people, brought.values(), strict=True):
        window.open_character(who.id)
        click_rail(_codex(window), name)
        said = words(_shown(window))
        assert "Abilities (1)" in said
        if who.tradition_id == BEASTS:
            assert menu_of(_shown(window), "Summon Animals") == ["Edit", "Delete"]
        press_on(_shown(window), "Read in full")
        (reading,) = window.findChildren(QDialog, "reading")
        assert reading.windowTitle() == name
        shut = next(b for b in reading.findChildren(QPushButton) if b.text() == "Close")
        shut.click()
        QApplication.processEvents()
