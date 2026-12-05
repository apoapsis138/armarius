"""I'll roll the covenant, character and town rolls at the table and read
their Chronicle cards: a ship's Stress Check (City & Guild p. 98), the
Disguise Roll (HoH: Societas p. 32), Command the Beast (ArM5 p. 115)
and the town's Court Roll (City & Guild p. 29). Each card shows the
roll's terms, the die and total with the book's verdict, and the form's
own line under it (answered without showing the dialogs,
gui_steps.answering)."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, section_buttons
from PySide6.QtWidgets import QApplication, QLabel, QWidget
from sagas import _sample_saga_with_covenant

from ars_magica_manager import (
    chronicle,
    dice_text,
    roll_record,
    selling,
    storage,
    table_rolls,
    town_court,
    viewing,
    virtual_tabletop,
)
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.chronicle_pane import _without_said
from ars_magica_manager.gui.covenant import CovenantPage
from ars_magica_manager.gui.ships import ShipEntry
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import (
    Ability,
    AnimalForm,
    Character,
    Characteristics,
    DeepCover,
    Neighbour,
    Player,
    Possession,
    Saga,
    Session,
    Ship,
)
from ars_magica_manager.rules.xp import ability_xp
from tests.test_chronicle import Faces


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


@pytest.fixture(autouse=True)
def _at_the_table(monkeypatch: pytest.MonkeyPatch):
    """The table's dice all come up 7."""
    virtual_tabletop.set_on(True)
    monkeypatch.setattr(table_rolls, "host_source", lambda: Faces(*[7] * 8))
    yield
    virtual_tabletop.set_on(False)


def _playing(saga: Saga) -> MainWindow:
    """A session at the table for the saga, then its window."""
    saga.players = [Player("ana", "Ana")]
    saga.sessions = [Session("s1", coming=["ana"])]
    chronicle.begin(saga, saga.sessions[0], by=viewing.HOST)
    storage.save_saga(saga)
    chronicle.forget_open()
    return MainWindow(saga_ids=[saga.id])


def _card(window: MainWindow) -> dict[str, str]:
    """The last Chronicle card's terms, verdict and line under it."""
    card: QWidget = window.chronicle_pane.card_list()[-1]
    shown: dict[str, str] = {}
    for name in ("terms", "verdict", "verdict-line"):
        label = card.findChild(QLabel, name)
        assert isinstance(label, QLabel), f"the card has no {name}"
        shown[name] = label.text()
    return shown


PUBLIC = {table_rolls.VISIBILITY: chronicle.PUBLIC}


def test_a_ships_stress_check_draws_its_roll_card(app: object) -> None:
    saga = _sample_saga_with_covenant()
    saga.covenants[0].possessions.append(
        Possession(
            id="grauwal",
            kind="ship",
            name="Grauwal",
            ship=Ship(ship_type="buss", kind_name="Small cog", quality="Standard"),
        )
    )
    window = _playing(saga)
    window.open_covenant("cov1")
    page = window.page()
    assert isinstance(page, CovenantPage)
    page.codex.open_chapter("Inventory")
    chapter = page.codex.chapter(page.codex.chapters().index("Inventory"))
    chapter.findChildren(ShipEntry)[0].clicked()
    answering(window, PUBLIC)
    section_buttons(page, "Ships")["Stress Check"].click()
    # A ship with no captain rolls the bare die against 15.
    assert _card(window) == {
        "terms": "no captain +0",
        "verdict": "die 7 + 0 · vs 15: fails by 8",
        "verdict-line": "Fails by 8: she loses 1 damage level",
    }
    window.close()


def test_the_disguise_roll_draws_its_roll_card(app: object) -> None:
    saga = _sample_saga_with_covenant()
    saga.characters[0].covers = [DeepCover("Reynard", reputation_xp=15)]
    window = _playing(saga)
    window.show_character(saga.characters[0].id)
    page = window.page()
    assert isinstance(page, CharacterSheet)
    page.open_chapter("Description")
    answering(window, PUBLIC)
    section_buttons(page, "Covers")["Disguise Roll"].click()
    assert _card(window) == {
        "terms": "Intelligence +3, Guile +0",
        "verdict": "die 7 + 3 · vs 7: succeeds by 3",
        "verdict-line": "Succeeds, 3 over: the disguise holds",
    }
    window.close()


def test_command_the_beast_draws_its_roll_card(app: object) -> None:
    saga = _sample_saga_with_covenant()
    handler = saga.characters[0]
    handler.abilities.append(Ability("Animal Handling", xp=ability_xp(4)))
    saga.characters.append(
        Character(
            id="brag", name="Brag", type="companion", animal=AnimalForm("clawed", "Dog")
        )
    )
    window = _playing(saga)
    window.show_character("brag")
    page = window.page()
    assert isinstance(page, CharacterSheet)
    page.open_chapter("Description")
    answering(window, {"commander": handler.id, "task": "unusual", **PUBLIC})
    section_buttons(page, "Personality Traits")["Command the Beast"].click()
    card = _card(window)
    assert card["terms"] == "Presence +0, Animal Handling +4"
    assert card["verdict"].startswith("die 7")
    assert card["verdict-line"]
    window.close()


def test_the_court_roll_draws_its_roll_card(app: object) -> None:
    saga = _sample_saga_with_covenant()
    leandro = Character(id="l", name="Leandro", type="companion")
    leandro.characteristics = Characteristics(communication=2)
    leandro.abilities = [Ability("Civil and Canon Law", xp=ability_xp(3))]
    worms = Neighbour(id="worms", name="Worms", kind="town")
    worms.details = {"court_cases": [{"accused": "Agnes", "charge": "Slander"}]}
    saga.characters.append(leandro)
    saga.neighbours.append(worms)
    window = _playing(saga)
    window.open_neighbour("worms")
    answering(window, {"arguer": "l", "law": "civil", **PUBLIC})
    # The town's Court Cases button runs this on the chosen case.
    window.run(town_court.court_roll(saga, worms, 0))
    assert _card(window) == {
        "terms": "Communication +2, Civil and Canon Law +3",
        "verdict": "die 7 + 5 · vs 6: succeeds by 6",
        "verdict-line": "Succeeds, 6 over: innocent",
    }
    # A check keeps its form's name: only a spell is titled "Cast".
    card = window.chronicle_pane.card_list()[-1]
    what = card.findChild(QLabel, "what")
    assert isinstance(what, QLabel) and not what.text().startswith("Cast")
    window.close()


def test_a_checks_own_words_leave_the_line_wherever_they_stand() -> None:
    said = "Simple die 7: 12 against Ease Factor 9."
    sale = roll_record.check_roll(
        "Wulf", "Selling", (), None, 12, against=9, said=(said,)
    )
    mark = dice_text.entered_mark("Ana")
    lines = [f"Sold 8 shortswords. {said} {mark}", "Written in Wulf's Diary."]
    assert _without_said(lines, [sale]) == [
        "Sold 8 shortswords.",
        "Written in Wulf's Diary.",
    ]
    assert _without_said([said], [sale]) == []


def test_every_phrase_a_card_says_leaves_the_same_line() -> None:
    lymer = "Lymer: 9 against 6."
    quiet = "Quiet: 8 against 5."
    rolls = [
        roll_record.check_roll(
            "Hund", "Tracking", (), None, 9, against=6, said=(lymer,)
        ),
        roll_record.check_roll("Hund", "Quiet", (), None, 8, against=5, said=(quiet,)),
    ]
    assert _without_said([f"The hunt. {lymer} {quiet} The stag runs."], rolls) == [
        "The hunt. The stag runs."
    ]


def test_a_sales_outcome_is_said_by_its_card() -> None:
    saga = _sample_saga_with_covenant()
    wulf = saga.characters[0]
    rolled = selling._sale_roll(
        wulf,
        "8 shortswords",
        None,
        12,
        "typical",
        0,
        "die 7",
        "The standard price: 40 pence.",
    )
    assert "The standard price: 40 pence." in rolled.said
