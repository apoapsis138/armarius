"""I'll roll it on the desktop's war, tournament and sheet rolls: Take
Harm on a character's Health, the Roll on their Personality Traits, a
Melee Event and a Reputation Roll among their Deeds, a fight's Morale, a
battle's Roll a Deployment Total among its Muster and Aftermath, and a
siege's Supplies Story or Spell among its Siege Actions, each clicked as
the user does, the die typed in its box and the result marked as entered
(answered without showing the dialogs, gui_steps.answering)."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import test_own_cults
from gui_steps import answering, click, section_buttons
from PySide6.QtWidgets import QApplication, QPushButton, QWidget
from sagas import _sample_saga_with_covenant
from support import everything_saga

from ars_magica_manager import chronicle, siege_actions, storage, viewing
from ars_magica_manager.entered_dice import ALLOWED, ENTER
from ars_magica_manager.forms import warping_response
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.markup_html import plain
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import (
    BattleEvent,
    Combatant,
    Fight,
    FightGroup,
    FightSide,
    Saga,
    ScoredTrait,
    Session,
)
from ars_magica_manager.rules import divine_state, harm, mysticism, options

FACE = {"face": "7"}


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _allowed(saga: Saga) -> MainWindow:
    saga.who_rolls = ALLOWED
    storage.save_saga(saga)
    return MainWindow(saga_ids=[saga.id])


def _marked(window: MainWindow) -> bool:
    return any("(entered by" in words for _title, words in window.told)


def _button(page: QWidget, words: str) -> QPushButton:
    return next(b for b in page.findChildren(QPushButton) if b.text().strip() == words)


def _sheet(window: MainWindow, character_id: str) -> CharacterSheet:
    window.show_character(character_id)
    page = window.page()
    assert isinstance(page, CharacterSheet)
    return page


@pytest.mark.usefixtures("app")
def test_take_harm_takes_the_die_typed_and_marks_the_diary() -> None:
    """A day without food: a Stamina check against 3 (DE p. 407)."""
    saga = _sample_saga_with_covenant()
    window = _allowed(saga)
    page = _sheet(window, saga.characters[0].id)
    starving = {"kind": harm.DEPRIVATION, "deprived": "food", "periods": 1}
    asked = answering(window, {**starving, "dice": ENTER}, FACE, True)
    section_buttons(page, "Health")["Take Harm"].click()
    assert asked[0].windowTitle().startswith("Take Harm")
    diary = storage.load_saga(saga.id).characters[0].diary[-1]
    assert "(entered by" in diary.details


@pytest.mark.usefixtures("app")
def test_the_storyguide_takes_harm_on_an_incapacitated_character_at_a_session() -> None:
    """Harm falls on anyone, in any state (DE pp. 405, 407): at a Session
    Take Harm is made for an Incapacitated character, and kept in the
    Chronicle."""
    saga = _sample_saga_with_covenant()
    harmed = saga.characters[0]
    harmed.wounds.incapacitated = True
    tonight = Session("tonight")
    saga.sessions.append(tonight)
    chronicle.begin(saga, tonight, by=viewing.HOST)
    window = _allowed(saga)
    page = _sheet(window, harmed.id)
    burnt = {"kind": harm.INJURY, "bonus": 5, "coverage": "1"}
    asked = answering(window, {**burnt, "dice": ENTER}, FACE, FACE, True)
    section_buttons(page, "Health")["Take Harm"].click()
    assert asked[0].windowTitle().startswith("Take Harm")
    saved = storage.load_saga(saga.id)
    diary = saved.characters[0].diary[-1]
    assert diary.name.startswith("An injury")
    assert "(entered by" in diary.details
    book = chronicle.read(saved, saved.sessions[-1])
    assert any(e.kind == chronicle.FORM_ROLL for e in book.entries)


@pytest.mark.usefixtures("app")
def test_a_trait_roll_takes_the_die_typed() -> None:
    saga = _sample_saga_with_covenant()
    saga.characters[0].personality_traits = [ScoredTrait("Brave", 2)]
    window = _allowed(saga)
    page = _sheet(window, saga.characters[0].id)
    page.open_chapter("Description")
    asked = answering(window, {"dice": ENTER}, FACE)
    section_buttons(page, "Personality Traits")["Roll"].click()
    assert asked[0].windowTitle().startswith("Roll")
    assert _marked(window)


def _magus(saga: Saga) -> str:
    return next(c.id for c in saga.characters if c.type == "magus")


@pytest.mark.usefixtures("app")
def test_warping_gained_in_edit_aging_takes_the_dice_typed() -> None:
    """Two points at once in an aura of 5, then Resist on the question with
    the dice typed (DE p. 228)."""
    saga = _sample_saga_with_covenant()
    magus_id = _magus(saga)
    window = _allowed(saga)
    page = _sheet(window, magus_id)
    page.open_chapter("Description")
    gained = {"gain_warping": 2, "warping_aura": 5}
    resist = {"answer": warping_response.RESIST, "dice": ENTER}
    asked = answering(window, gained, resist, *[FACE] * 6)
    section_buttons(page, "Aging")["Edit"].click()
    assert asked[0].windowTitle().startswith("Edit Aging")
    assert plain(asked[1].windowTitle()) == warping_response.ROLL
    assert len(asked) > 2  # a die was asked for
    magus = storage.load_saga(saga.id).character(magus_id)
    assert magus is not None and magus.diary[-1].name == "Wizard's Twilight"
    assert "(entered by" in magus.diary[-1].details


@pytest.mark.usefixtures("app")
def test_adding_a_constant_effect_takes_the_dice_typed() -> None:
    """Its first point tests a monist at once (DE p. 390; The Church p. 23)."""
    saga = _sample_saga_with_covenant()
    magus_id = _magus(saga)
    magus = saga.character(magus_id)
    assert magus is not None
    divine_state.set_path(magus, mysticism.MONISTIC)
    window = _allowed(saga)
    page = _sheet(window, magus_id)
    page.open_chapter("Description")
    ring = {"name": "Ring of Flight", "powerful": True, "dice": ENTER}
    asked = answering(window, ring, *[FACE] * 6)
    section_buttons(page, "Constant Effects")["Add"].click()
    assert asked[0].windowTitle() == "Add a Constant Effect"
    assert len(asked) > 1  # a die was asked for
    saved = storage.load_saga(saga.id).character(magus_id)
    assert saved is not None and saved.constant_effects[0].name == "Ring of Flight"
    assert "(entered by" in saved.diary[-1].details


@pytest.mark.usefixtures("app")
def test_a_deployment_total_takes_the_die_typed() -> None:
    saga = everything_saga()
    window = _allowed(saga)
    window.go(window.trail)
    page = window.page()
    assert page is not None
    page.codex.open_chapter("Conflicts")
    who = saga.characters[0].id
    asked = answering(
        window, "Roll a Deployment Total", {"who": who, "dice": ENTER}, FACE
    )
    click(_button(page, "Muster and Aftermath"))
    assert asked[1].windowTitle() == "Roll Deployment"
    assert _marked(window)


@pytest.mark.usefixtures("app")
def test_a_losing_commander_s_morale_takes_the_die_typed() -> None:
    """Presence + Leadership + a stress die against 6 (Lords of Men p. 106)."""
    saga = everything_saga()
    window = _allowed(saga)
    window.go(window.trail)
    page = window.page()
    assert page is not None
    page.codex.open_chapter("Conflicts")
    who = saga.characters[0].id
    event = {"who": who, "commander": who, "dice": ENTER}
    asked = answering(window, event, FACE)  # its rally waits for the next event
    click(_button(page, "Battle Event"))
    assert asked[0].windowTitle().startswith("Battle Event")
    assert len(asked) == 2  # the Morale's die
    assert _marked(window)


@pytest.mark.usefixtures("app")
def test_the_awaited_rally_begins_the_next_event_and_takes_the_die_typed() -> None:
    """The commander failed Morale at the first event: the next opens with
    their rally, Presence + Leadership + a stress die against 9 (Lords of
    Men p. 106)."""
    saga = everything_saga()
    who = saga.characters[0].id
    entry = saga.battles[0]
    entry.events.append(BattleEvent(who, 0, won=True, morale=3))
    entry.rally_due, entry.rally_commander = 1, who
    window = _allowed(saga)
    window.go(window.trail)
    page = window.page()
    assert page is not None
    page.codex.open_chapter("Conflicts")
    asked = answering(window, {"who": who, "dice": ENTER}, FACE)
    click(_button(page, "Battle Event"))
    assert asked[0].windowTitle().startswith("Battle Event")
    assert len(asked) == 2  # the rally's die
    saved = storage.load_saga(saga.id).battles[0]
    assert saved.rally_due is None and len(saved.rallies) == 1
    assert _marked(window)


@pytest.mark.usefixtures("app")
def test_a_player_character_s_rally_takes_the_die_typed() -> None:
    """A disordered army rallied: Presence + Leadership + a stress die
    against 9 (Lords of Men pp. 106, 135)."""
    saga = everything_saga()
    who = saga.characters[0].id
    # The second army's commander failed Morale and the rally: disordered.
    saga.battles[0].events.append(BattleEvent(who, 0, won=True, morale=3, rally=3))
    window = _allowed(saga)
    window.go(window.trail)
    page = window.page()
    assert page is not None
    page.codex.open_chapter("Conflicts")
    event = {"who": who, "rally_by": who, "rally_way": "roll", "dice": ENTER}
    asked = answering(window, event, FACE)
    click(_button(page, "Battle Event"))
    assert asked[0].windowTitle().startswith("Battle Event")
    assert len(asked) == 2  # the rally's die
    assert _marked(window)


@pytest.mark.usefixtures("app")
def test_a_rally_by_in_an_event_played_out_as_a_fight_takes_the_die_typed() -> None:
    """Played out as a fight, the event's rally of a disordered army is
    rolled as the fight is made (Lords of Men pp. 106, 135)."""
    saga = everything_saga()
    who = saga.characters[0].id
    saga.battles[0].events.append(BattleEvent(who, 0, won=True, morale=3, rally=3))
    window = _allowed(saga)
    window.go(window.trail)
    page = window.page()
    assert page is not None
    page.codex.open_chapter("Conflicts")
    event = {
        "who": who,
        "rally_by": who,
        "rally_way": "roll",
        "play_fight": True,
        "dice": ENTER,
    }
    asked = answering(window, event, FACE)
    click(_button(page, "Battle Event"))
    assert asked[0].windowTitle().startswith("Battle Event")
    assert len(asked) == 2  # the rally's die
    saved = storage.load_saga(saga.id).battles[0]
    assert [r.lift for r in saved.rallies] == [True]
    assert len(saved.events) == len(saga.battles[0].events)  # not yet recorded


def _deed(window: MainWindow, character_id: str, words: str) -> QPushButton:
    page = _sheet(window, character_id)
    page.open_chapter("Deeds")
    shown = page.codex.pages.currentWidget()
    assert shown is not None
    return _button(shown, words)


@pytest.mark.usefixtures("app")
def test_a_melee_event_takes_the_die_typed() -> None:
    """A stress die for the grand charge (Lords of Men p. 68)."""
    saga = _sample_saga_with_covenant()
    saga.characters[0].reputations = [ScoredTrait("Prudhomme", 2)]
    window = _allowed(saga)
    button = _deed(window, saga.characters[0].id, "Melee Event")
    asked = answering(window, {"events": 1, "dice": ENTER}, FACE, FACE)
    button.click()
    assert asked[0].windowTitle().startswith("Melee Event")
    diary = storage.load_saga(saga.id).characters[0].diary[-1]
    assert "(entered by" in diary.details


@pytest.mark.usefixtures("app")
def test_a_reputation_roll_takes_the_die_typed() -> None:
    """Has someone heard of them: a stress die (DE p. 28)."""
    saga = _sample_saga_with_covenant()
    saga.characters[0].reputations = [ScoredTrait("Wise", 3)]
    window = _allowed(saga)
    button = _deed(window, saga.characters[0].id, "Reputation Roll")
    asked = answering(window, {"ease": 6, "dice": ENTER}, FACE)
    button.click()
    assert asked[0].windowTitle().startswith("Reputation Roll")
    diary = storage.load_saga(saga.id).characters[0].diary[-1]
    assert "(entered by" in diary.details


@pytest.mark.usefixtures("app")
def test_a_mystagogue_s_experiment_takes_the_dice_typed() -> None:
    """The chart's stress die, then the validity's simple die: 7 + 0 + Int
    3 + Lore 5 = 15 against 9 + 6, so the sympathy follows (TMRE p. 18)."""
    saga = _sample_saga_with_covenant()
    saga.characters.append(
        test_own_cults._person("h", "Hildegund", 5, test_own_cults.AFFINITY)
    )
    saga.custom_cults = [test_own_cults._cult()]
    window = _allowed(saga)
    button = _deed(window, "h", "Experiment on a Script")
    asked = answering(window, {"risk": 0, "dice": ENTER}, FACE, FACE, {"sympathy": 1})
    button.click()
    assert asked[0].windowTitle().startswith("Experiment on a Script")
    assert asked[-1].windowTitle().startswith("The Storyguide's Sympathy")
    assert _marked(window)


@pytest.mark.usefixtures("app")
def test_a_group_s_morale_takes_the_die_typed() -> None:
    """The leader's Presence + Leadership + a stress die (LoM p. 134)."""
    saga = _sample_saga_with_covenant()
    men = [Combatant(f"Levy {n}", leadership=2, id=f"levy{n}") for n in range(3)]
    group = FightGroup("Levies", [m.id for m in men], leader=men[0].id, id="levies")
    sides = [FightSide("Ours", combatants=men, groups=[group]), FightSide("Them")]
    saga.fights.append(Fight("Skirmish", sides=sides, id="skirmish"))
    assert saga.books_in_play is None  # every book in play, Lords of Men too
    saga.rule_options = {options.MORALE_DISCIPLINE: True}
    window = _allowed(saga)
    window.open_fight("skirmish")
    page = window.page()
    assert page is not None
    asked = answering(window, {"group": "levies", "dice": ENTER}, FACE)
    click(_button(page, "Morale"))
    assert asked[0].windowTitle() == "Discipline or Morale"
    fought = storage.load_saga(saga.id).fights[-1]
    assert "(entered by" in fought.log[-1].text


@pytest.mark.usefixtures("app")
def test_a_spell_to_raise_the_siege_takes_the_die_typed() -> None:
    """Its resistance + a simple die against 12 (LoM p. 116)."""
    saga = everything_saga()
    window = _allowed(saga)
    window.open_siege(saga.sieges[0].id)
    page = window.page()
    assert page is not None
    raised = {"story": siege_actions.SPELL_RAISE, "resist": 3, "dice": ENTER}
    asked = answering(window, "A Supplies Story or Spell", raised, FACE)
    click(_button(page, "Siege Actions"))
    assert asked[1].windowTitle().startswith("A Supplies Story or Spell")
    assert _marked(window)
