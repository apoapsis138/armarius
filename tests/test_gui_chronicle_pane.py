"""The desktop's Chronicle pane (gui/chronicle_pane.py), the Virtual
Tabletop preview: docked on the right while a Session is Under way, a card
per entry the reader may see, collapsing to a strip that counts what came
and pulses once for a Blind result (not with Reduce motion)."""

from __future__ import annotations

import os
import random

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from chronicle_support import evening_with_damage, line_of, whole, written
from gui_steps import answering
from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QColor, QTextDocumentFragment
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QStyle,
    QStyleOptionComboBox,
    QStyleOptionToolButton,
    QToolButton,
    QWidget,
)

from ars_magica_manager import (
    chronicle,
    chronicle_commands,
    commands,
    fights,
    references,
    settings,
    storage,
    viewing,
    virtual_tabletop,
)
from ars_magica_manager.gui import motion, pictures, sounds
from ars_magica_manager.gui.chronicle_foot import ARROW
from ars_magica_manager.gui.chronicle_pane import (
    LINK_RECORD,
    ROLL_REQUEST,
    ChroniclePane,
    DiceRow,
    Die,
)
from ars_magica_manager.gui.style.liveries import THEMES, Theme
from ars_magica_manager.gui.style.sheet import style_sheet
from ars_magica_manager.gui.style.tokens import VALUE, XL
from ars_magica_manager.gui.themes import PALETTES, SCRIPTORUM, Palette
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import (
    Ability,
    Casting,
    Character,
    Characteristics,
    Combatant,
    Fight,
    FightSide,
    Neighbour,
    Player,
    Saga,
    Session,
)
from ars_magica_manager.remote import events
from ars_magica_manager.style import fonts
from ars_magica_manager.style import palettes as pal

HOST = viewing.HOST


class Faces(random.Random):
    def __init__(self, *faces: int) -> None:
        super().__init__()
        self.faces = list(faces)

    def randrange(self, *_args: object, **_kwargs: object) -> int:  # type: ignore[override]
        return self.faces.pop(0)


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


@pytest.fixture(autouse=True)
def quiet(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    played: list[str] = []
    monkeypatch.setattr(sounds, "play", played.append)
    return played


def _saga() -> Saga:
    saga = Saga(id="fengheld", name="Fengheld")
    saga.players = [Player("ana", "Ana")]
    saga.characters = [Character(id="aelfric", name="Aelfric", type="magus")]
    saga.sessions = [
        Session("s1", castings=[Casting(player_id="ana", character_id="aelfric")])
    ]
    return saga


def _pane(
    who: str = HOST,
) -> tuple[ChroniclePane, Saga, Session, chronicle.Chronicle, list[commands.Command]]:
    saga = _saga()
    session = saga.sessions[0]
    book = chronicle.begin(saga, session, by=HOST)
    ran: list[commands.Command] = []
    pane = ChroniclePane(SCRIPTORUM, ran.append)
    pane.attach(saga, session, book, who)
    return pane, saga, session, book, ran


def _roll(
    saga: Saga,
    session: Session,
    book: chronicle.Chronicle,
    *faces: int,
    **asked: object,
) -> None:
    request = chronicle.RollRequest(**asked)  # type: ignore[arg-type]
    chronicle.free_roll(book, saga, session, request, by=HOST, rng=Faces(*faces))


@pytest.mark.usefixtures("app")
def test_a_roll_is_a_card_of_who_what_the_dice_and_the_outcome(
    quiet: list[str],
) -> None:
    pane, saga, session, book, _ran = _pane()

    _roll(
        saga,
        session,
        book,
        1,
        1,
        5,
        modifier=9,
        ease_factor=12,
        character_id="aelfric",
        for_what="Climb the wall",
    )

    assert pane.lines()[-1] == (
        "Aelfric (Climb the wall): Stress die 1, 1, 5 → 5 × 4 = 20, +9 = 29 "
        "vs 12: succeeds by 17"
    )
    card = pane.card_list()[-1]
    assert _text(card, "who") == "Aelfric" and _text(card, "what") == "Climb the wall"
    assert [d.face for d in card.findChildren(Die, "die")] == [1, 1, 5]
    assert [t.text() for t in card.findChildren(QLabel, "doubled")] == ["×2", "×4"]
    assert "die 5 × 4 = 20 + 9" in _text(card, "verdict")
    assert _text(card, "total") == "29"
    assert "vs 12: succeeds by 17" in _text(card, "verdict")  # as the line says
    assert _text(card, "verdict-line") == "Succeeds, 17 over"
    # A Free roll of a modifier alone shows no terms line: the working says it.
    assert card.findChild(QLabel, "terms") is None
    assert quiet == ["tock"]


@pytest.mark.usefixtures("app")
def test_a_roll_kept_before_its_record_keeps_its_old_card() -> None:
    pane, saga, session, book, _ran = _pane()
    _roll(saga, session, book, 0, 3, 0, botch_dice=2, modifier=4, ease_factor=6)
    body = {k: v for k, v in book.entries[-1].body.items() if k != "rolls"}

    book.add(chronicle.ROLL, HOST, chronicle.table(), body)

    card = pane.card_list()[-1]
    assert "botch, 1 zero" in _text(card, "verdict")
    assert card.findChild(QLabel, "verdict-line") is None


@pytest.mark.usefixtures("app")
def test_the_storyguides_act_at_the_host_saves_the_saga() -> None:
    """At the host the turn changes the window's saga, so the action card
    runs as a saga change (the window saves it after)."""
    pane, _saga, _session, book, ran = _pane()
    saved: list[commands.Command] = []
    pane.run_saga = saved.append
    book.add(
        chronicle.TURN,
        HOST,
        chronicle.chosen("ana"),
        {
            "fight_id": "f1",
            "fight": "At the ford",
            "round": 1,
            "unit_id": "c-a",
            "unit": "Aelfric",
            "controller": "ana",
            "actions": ["Attack"],
            "foes": [["Grey Wolf", "c-wolf"]],
            "spells": [],
            "effects": [],
        },
    )

    (mark,) = pane.card_list()[-1].findChildren(QToolButton, "turn-act")
    mark.click()
    assert isinstance(saved[-1], commands.Form) and ran == []


def _text(card: QWidget, name: str) -> str:
    found = card.findChild(QLabel, name)
    assert isinstance(found, QLabel), name
    return found.text()


@pytest.mark.usefixtures("app")
def test_a_players_roll_names_the_player_in_smaller_type() -> None:
    pane, saga, session, book, _ran = _pane()

    chronicle.free_roll(
        book,
        saga,
        session,
        chronicle.RollRequest(character_id="aelfric"),
        by="ana",
        rng=Faces(4),
    )

    assert _text(pane.card_list()[-1], "player") == "Ana"


@pytest.mark.usefixtures("app")
def test_botch_dice_show_as_tiles_of_their_own() -> None:
    pane, saga, session, book, _ran = _pane()

    _roll(saga, session, book, 0, 3, 0, botch_dice=2)

    card = pane.card_list()[-1]
    assert [d.face for d in card.findChildren(Die, "botch")] == [3, 0]
    assert _text(card, "verdict") == "botch"
    assert _text(card, "verdict-line") == "Botch: 1 zero on 2 botch dice"


@pytest.mark.usefixtures("app")
def test_the_pane_shows_only_what_its_reader_may_see() -> None:
    pane, saga, session, book, _ran = _pane("ana")

    _roll(saga, session, book, 5, character_id="aelfric", visibility=chronicle.BLIND)

    assert pane.lines()[-1] == "Aelfric: the storyguide rolled."
    assert not pane.feed.findChildren(Die, "die")


@pytest.mark.usefixtures("app")
def test_the_storyguide_sees_a_blind_roll_once() -> None:
    pane, saga, session, book, _ran = _pane()

    _roll(saga, session, book, 5, character_id="aelfric", visibility=chronicle.BLIND)

    assert [c.line for c in pane.card_list()][1:] == [
        "Aelfric: Stress die 5, +0 = 5 [Blind]"
    ]


@pytest.mark.usefixtures("app")
def test_a_struck_roll_is_struck_through_with_the_reason_beneath() -> None:
    pane, saga, session, book, _ran = _pane()
    _roll(saga, session, book, 5)

    chronicle.strike(book, session, 2, "Wrong grog", by=HOST)

    card = pane.card_list()[-1]
    dice = card.findChild(DiceRow, "dice")
    assert isinstance(dice, DiceRow) and dice.struck
    assert _text(card, "reason") == "Struck: Wrong grog"
    assert card.line.startswith("STRUCK (Wrong grog)")


@pytest.mark.usefixtures("app")
def test_collapsed_it_counts_what_came_and_never_opens_itself(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(motion, "moving", lambda: True)
    pane, saga, session, book, _ran = _pane("ana")
    pane.set_collapsed(True)

    _roll(saga, session, book, 5)
    _roll(saga, session, book, 6, character_id="aelfric", visibility=chronicle.BLIND)

    assert pane.collapsed and pane.unseen == 2
    assert pane.pulses == 1  # the Blind line for Ana, not the public roll
    assert pane.strip.count == 2
    pane.strip.click()
    assert not pane.collapsed and pane.unseen == 0


@pytest.mark.usefixtures("app")
def test_a_blind_answer_to_a_roll_request_pulses_the_storyguides_strip(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An answer is gathered on its request's card rather than drawn as one
    of its own, but a Blind answer's number is still for the storyguide."""
    monkeypatch.setattr(motion, "moving", lambda: True)
    pane, saga, session, book, _ran = _pane()
    call = chronicle.RollCall(("aelfric",), "Perception", visibility=chronicle.BLIND)
    request = chronicle.request_rolls(book, saga, session, call, by=HOST)
    pane.set_collapsed(True)

    chronicle.answer(book, saga, session, request.number, "aelfric", by="ana")

    assert pane.pulses == 1


@pytest.mark.usefixtures("app")
def test_no_pulse_with_reduce_motion(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(motion, "moving", lambda: False)
    pane, saga, session, book, _ran = _pane("ana")
    pane.set_collapsed(True)

    _roll(saga, session, book, 6, character_id="aelfric", visibility=chronicle.BLIND)

    assert pane.pulses == 0 and pane.unseen == 1


@pytest.mark.usefixtures("app")
def test_open_or_collapsed_is_remembered() -> None:
    pane, *_rest = _pane()

    pane.set_collapsed(True)

    again = ChroniclePane(SCRIPTORUM, lambda _c: None)
    assert not again.collapsed  # the window decides when to restore it
    again.restore()
    assert again.collapsed


@pytest.mark.usefixtures("app")
def test_free_roll_runs_the_cores_form() -> None:
    pane, *_rest, ran = _pane()

    pane.roll_button.click()

    assert isinstance(ran[0], commands.Form) and ran[0].title == "Free Roll"


@pytest.mark.usefixtures("app")
def test_the_free_roll_button_offers_the_dice_choice_as_the_saga_says() -> None:
    pane, saga, *_rest, ran = _pane()
    for setting, offered in (("app", False), ("allowed", True), ("every", False)):
        saga.who_rolls = setting
        ran.clear()

        pane.roll_button.click()

        form = ran[0]
        assert isinstance(form, commands.Form)
        assert ("dice" in {f.key for f in form.fields()}) is offered


@pytest.mark.usefixtures("app")
def test_begin_session_opens_the_pane_in_the_saga_window() -> None:
    virtual_tabletop.set_on(True)
    saga = _saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    assert not window.chronicle_pane.isVisibleTo(window)
    assert window.saga is not None

    chronicle.begin(window.saga, window.saga.sessions[0], by=HOST)
    window.redraw()

    assert window.chronicle_pane.isVisibleTo(window)
    assert not window.chronicle_pane.collapsed
    assert window.chronicle_button.isVisibleTo(window)
    window.chronicle_button.click()
    assert window.chronicle_pane.collapsed
    window.close()


@pytest.mark.usefixtures("app")
def test_no_pane_with_the_preview_off() -> None:
    saga = _saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    assert window.saga is not None
    chronicle.begin(window.saga, window.saga.sessions[0], by=HOST)

    window.redraw()

    assert not window.chronicle_pane.isVisibleTo(window)
    assert not window.chronicle_button.isVisibleTo(window)
    window.close()


# -- found in review --


@pytest.mark.usefixtures("app")
def test_the_sessions_storyguide_strikes_a_roll_from_its_dice() -> None:
    pane, saga, session, book, ran = _pane()
    _roll(saga, session, book, 5)
    dice = pane.card_list()[-1].findChild(DiceRow, "dice")
    assert isinstance(dice, DiceRow) and dice.can_strike
    menu = dice.menu()
    assert [a.text() for a in menu.actions()] == ["Strike this roll…"]

    dice.strike_mark.click()

    form = ran[-1]
    assert isinstance(form, commands.Form) and form.title == "Strike Roll 2"
    form.apply({"reason": "Wrong grog"})
    assert chronicle.voided(book) == {2: "Wrong grog"}
    again = pane.card_list()[-1].findChild(DiceRow, "dice")
    assert isinstance(again, DiceRow) and not again.can_strike


def _blow(book: chronicle.Chronicle, text: str, **more: object) -> None:
    body = {"fight_id": "f", "round": 1, "text": text, "actor": "Aelfric", **more}
    book.add(chronicle.BLOW, HOST, chronicle.table(), body)


@pytest.mark.usefixtures("app")
def test_the_storyguide_strikes_a_spells_blow_but_not_a_sword_blow() -> None:
    pane, _saga, _session, book, ran = _pane()
    # Striking a spell's blow changes wounds: the saga is saved and redrawn.
    saved: list[commands.Command] = []
    pane.run_saga = saved.append
    _blow(book, "Aelfric hits Brigand.")
    _blow(book, "The Wound that Weeps strikes Brigand.", effects=True)

    sword, spell = pane.card_list()[-2:]
    assert sword.findChild(QToolButton, "strike") is None
    mark = spell.findChild(QToolButton, "strike")
    assert mark is not None
    mark.click()
    assert not ran
    form = saved[-1]
    assert isinstance(form, commands.Form) and form.title == "Strike Roll 3"
    form.apply({"reason": "Wrong spell"})
    struck = pane.card_list()[-1]
    assert struck.findChild(QToolButton, "strike") is None
    # The reason is said once, in the line itself.
    words = [label.text() for label in struck.findChildren(QLabel)]
    assert sum("Wrong spell" in w for w in words) == 1
    assert any(w.startswith("STRUCK (Wrong spell)") for w in words)


@pytest.mark.usefixtures("app")
def test_the_storyguide_confirms_a_blows_waiting_effects_from_its_card() -> None:
    pane, saga, session, book, ran = _pane()
    brigand = Combatant("Brigand", id="brigand")
    side = FightSide("Theirs", combatants=[brigand])
    saga.fights = [Fight("Fray", id="f", sides=[side], round=1, session_id=session.id)]
    saved: list[commands.Command] = []
    pane.run_saga = saved.append
    harm = {"wound": "light", "fatigue": 0, "text": "takes a Light Wound"}
    waiting = {"effects": True, "victim": "brigand", "pending": [harm]}
    _blow(book, "Aelfric strikes Brigand, for the storyguide to confirm.", **waiting)

    mark = pane.card_list()[-1].findChild(QToolButton, "confirm-effects")
    assert mark is not None
    assert mark.toolTip() == "Say which of the spell's effects land"
    mark.click()
    # Confirming changes wounds: the saga is saved and redrawn.
    assert saved and not ran
    landed = {"fight_id": "f", "roll": 2, "text": fights.NO_EFFECTS, "applied": []}
    book.add(chronicle.SPELL_EFFECTS, HOST, chronicle.table(), landed)
    blow = pane.card_list()[-2]
    assert blow.findChild(QToolButton, "confirm-effects") is None


@pytest.mark.usefixtures("app")
def test_a_blow_on_one_who_cannot_be_harmed_by_mundane_means_says_so() -> None:
    pane, saga, session, book, _ran = _pane()
    air = Combatant("Air", id="air", defence=None)
    side = FightSide("Theirs", combatants=[air])
    saga.fights = [Fight("Fray", id="f", sides=[side], round=1, session_id=session.id)]
    harm = {"wound": "light", "fatigue": 0, "text": "takes a Light Wound"}
    waiting = {"victim": "air", "pending": [harm], "undefended": True}
    _blow(book, "Aelfric hits Air.", **waiting)

    mark = pane.card_list()[-1].findChild(QToolButton, "confirm-effects")
    assert mark is not None
    assert mark.toolTip() == (
        "Say whether this blow harms one who cannot be harmed by mundane means"
    )
    assert "n/a" not in mark.toolTip()


@pytest.mark.usefixtures("app")
def test_the_storyguide_confirms_a_cast_spells_waiting_effects_from_its_card() -> None:
    pane, saga, session, book, ran = _pane()
    saved: list[commands.Command] = []
    pane.run_saga = saved.append
    harm: chronicle.PendingHarm = {
        "wound": "",
        "fatigue": 1,
        "text": "loses 1 Fatigue level",
    }
    chronicle.form_roll(
        book,
        saga,
        session,
        form="Cast a Spell",
        character_id="aelfric",
        visibility=chronicle.PUBLIC,
        faces=[4],
        lines=["Weight of a Thousand Hells takes Aelfric."],
        by=HOST,
        kept={"target": "aelfric", "pending": [harm]},
    )

    mark = pane.card_list()[-1].findChild(QToolButton, "confirm-effects")
    assert mark is not None
    mark.click()
    # Confirming changes Fatigue: the saga is saved and redrawn.
    assert not ran
    form = saved[-1]
    assert isinstance(form, commands.Form) and form.title == "Spell Effects"
    form.apply({"effect_0": True})
    assert saga.characters[0].fatigue_level == "winded"
    assert pane.card_list()[-2].findChild(QToolButton, "confirm-effects") is None


@pytest.mark.usefixtures("app")
def test_a_player_has_no_confirm_on_a_blows_waiting_effects() -> None:
    pane, _saga, _session, book, _ran = _pane("ana")
    harm = {"wound": "light", "fatigue": 0, "text": "takes a Light Wound"}
    _blow(book, "Aelfric strikes.", effects=True, victim="b", pending=[harm])
    assert pane.card_list()[-1].findChild(QToolButton, "confirm-effects") is None


@pytest.mark.usefixtures("app")
def test_a_player_has_no_void_and_rolls_only_with_a_character_tonight() -> None:
    pane, saga, session, book, _ran = _pane("ana")
    _roll(saga, session, book, 5)

    dice = pane.card_list()[-1].findChild(DiceRow, "dice")
    assert isinstance(dice, DiceRow) and not dice.can_strike
    assert pane.icon_ink() == SCRIPTORUM["label"]
    pane.attach(saga, session, book, "")  # the table: no one in particular
    # Drawn faint as a switched-off control, but its menu still opens: a
    # click says why.
    assert pane.roll_button.isEnabled()
    assert pane.icon_ink() == SCRIPTORUM["disabled"]


@pytest.mark.usefixtures("app")
def test_a_session_already_under_way_comes_back_as_it_was_left() -> None:
    virtual_tabletop.set_on(True)
    saga = _saga()
    chronicle.begin(saga, saga.sessions[0], by=HOST)
    storage.save_saga(saga)
    settings.update_settings(chronicle_pane_collapsed=True)
    chronicle.forget_open()

    window = MainWindow(saga_ids=[saga.id])

    assert window.chronicle_pane.isVisibleTo(window)
    assert window.chronicle_pane.collapsed
    window.close()


@pytest.mark.usefixtures("app")
def test_a_damaged_chronicle_hides_the_pane_and_the_page_still_works(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    virtual_tabletop.set_on(True)
    saga = _saga()
    book = chronicle.begin(saga, saga.sessions[0], by=HOST)
    book.path.write_text("not json\n{}\n", encoding="utf-8")
    storage.save_saga(saga)
    chronicle.forget_open()
    told: list[str] = []
    monkeypatch.setattr(MainWindow, "tell", lambda _w, title, _why: told.append(title))

    window = MainWindow(saga_ids=[saga.id])
    window.redraw()

    assert not window.chronicle_pane.isVisibleTo(window)
    assert told and told[-1] == "Chronicle"
    window.close()


@pytest.mark.usefixtures("app")
def test_entries_caught_up_together_each_draw_one_card() -> None:
    """Another process (the listener for a seat) wrote a Strike and then a
    Message: caught up at once, the Strike redraws the cards, already
    holding the Message, and the Message isn't drawn a second time."""
    pane, saga, session, book, _ran = _pane()
    _roll(saga, session, book, 5)
    other = chronicle.Chronicle(book.path, [])
    other.refresh()
    chronicle.strike(other, session, 2, "Typo", by=HOST, saga=saga)
    chronicle.message(other, saga, session, "Evening.", by="ana")

    book.refresh()

    assert pane.lines().count("Ana: Evening.") == 1


def _cards(who: str, extra: str) -> list[str]:
    """The pane's cards, as `who` reads an evening with one entry of each
    kind and then its damaged variants: all of them (`extra` "all"), only
    those still whole ("whole"), or all of them told one by one as they
    come ("told")."""
    saga, session, book, variants = evening_with_damage()
    written(saga, session, book, variants if extra == "all" else whole(variants))
    if extra != "told":
        pane = ChroniclePane(SCRIPTORUM, lambda _command: None)
        pane.attach(saga, session, chronicle.read(saga, session), who)
        return pane.lines()
    written(saga, session, book, [])
    book = chronicle.read(saga, session)
    pane = ChroniclePane(SCRIPTORUM, lambda _command: None)
    pane.attach(saga, session, book, who)
    with book.path.open("a", encoding="utf-8") as out:
        out.write("".join(f"{line_of(e)}\n" for e in variants))
    book.refresh()
    return pane.lines()


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("who", [HOST, "ana"])
def test_the_pane_passes_over_a_damaged_entry_of_any_kind(who: str) -> None:
    """Drawn whole or told as it comes, a damaged entry of any kind draws
    no card and breaks none: the cards are those of the whole entries."""
    expected = _cards(who, "whole")

    assert _cards(who, "all") == expected
    assert _cards(who, "told") == expected


@pytest.mark.usefixtures("app")
def test_the_pane_follows_the_theme(monkeypatch: pytest.MonkeyPatch) -> None:
    pane, saga, session, book, _ran = _pane()
    _roll(saga, session, book, 5)
    dark = THEMES[0].palette_for(dark=True)

    pane.set_palette(dark)

    assert pane.p is dark and pane.strip.p is dark
    dice = pane.card_list()[-1].findChild(DiceRow, "dice")
    assert isinstance(dice, DiceRow) and dice.p is dark


# -- found in review of the design pass --


@pytest.mark.usefixtures("app")
def test_the_smaller_name_is_the_player_of_the_character_tonight() -> None:
    pane, saga, session, book, _ran = _pane()

    _roll(saga, session, book, 5, character_id="aelfric")  # rolled by the host

    assert _text(pane.card_list()[-1], "player") == "Ana"


@pytest.mark.usefixtures("app")
def test_many_botch_dice_go_on_a_line_of_their_own() -> None:
    pane, saga, session, book, _ran = _pane()

    _roll(saga, session, book, 0, 1, 2, 3, 4, 5, 6, 7, botch_dice=7)

    card = pane.card_list()[-1]
    assert len(card.findChildren(Die, "botch")) == 7
    assert card.sizeHint().width() <= 340


@pytest.mark.usefixtures("app")
def test_a_reader_who_scrolled_up_keeps_their_place() -> None:
    pane, saga, session, book, _ran = _pane()
    pane._scrolled(0)  # as if they scrolled to the top of a long feed
    pane.follow = False

    _roll(saga, session, book, 5)

    assert not pane.follow


@pytest.mark.usefixtures("app")
def test_a_roll_from_the_pane_is_not_a_saga_save(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    virtual_tabletop.set_on(True)
    saga = _saga()
    chronicle.begin(saga, saga.sessions[0], by=HOST)
    storage.save_saga(saga)
    chronicle.forget_open()
    window = MainWindow(saga_ids=[saga.id])
    saved: list[bool] = []
    monkeypatch.setattr(MainWindow, "save_saga", lambda _w: saved.append(True))
    monkeypatch.setattr(MainWindow, "_answer", lambda _w, step: {})

    window.chronicle_pane.roll_button.click()

    assert saved == []
    assert window.chronicle_pane.lines()[-1].startswith("Storyguide: Stress die")
    window.close()


@pytest.mark.usefixtures("app")
def test_a_free_roll_from_the_pane_s_die_is_the_standard_card() -> None:
    virtual_tabletop.set_on(True)
    saga = _saga()
    chronicle.begin(saga, saga.sessions[0], by=HOST)
    storage.save_saga(saga)
    chronicle.forget_open()
    window = MainWindow(saga_ids=[saga.id])
    answering(window, {"ease_factor": 30, "modifier": 4})

    window.chronicle_pane.roll_button.click()

    card = window.chronicle_pane.card_list()[-1]
    assert card.findChild(DiceRow, "dice") is not None
    assert card.findChild(QLabel, "terms") is None  # the working says the 4
    assert " + 4 · vs 30: " in _text(card, "verdict")
    assert _text(card, "verdict-line").startswith(("Fails by", "Succeeds", "Botch"))
    window.close()


# -- for a reader who can't tell the colours apart --


def _luminance(colour: str) -> float:
    def channel(value: int) -> float:
        c = value / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    found = QColor(colour)
    return (
        0.2126 * channel(found.red())
        + 0.7152 * channel(found.green())
        + 0.0722 * channel(found.blue())
    )


def _contrast(one: str, other: str) -> float:
    high, low = sorted((_luminance(one), _luminance(other)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def test_the_dice_are_inked_dark_enough_in_every_theme() -> None:
    """WCAG: 4.5:1 for the numeral, 3:1 for the die's outline; both are
    drawn in the theme's ink."""
    own = {t.name: t.palette_for(t.own_dark) for t in THEMES}
    weak = [
        name
        for name, p in own.items()
        if _contrast(p["foreground"], p["background"]) < 4.5
    ]
    assert not weak, weak


@pytest.mark.usefixtures("app")
def test_a_zero_die_shows_by_its_shape_not_colour_alone() -> None:
    pane, saga, session, book, _ran = _pane()

    _roll(saga, session, book, 0, 3, 0, botch_dice=2)

    card = pane.card_list()[-1]
    dice = card.findChildren(Die)
    assert [(d.face, d.marked) for d in dice] == [(0, True), (3, False), (0, True)]
    assert "botch" in _text(card, "verdict")


@pytest.mark.usefixtures("app")
def test_an_exploding_one_shows_by_its_shape_not_colour_alone() -> None:
    pane, saga, session, book, _ran = _pane()

    _roll(saga, session, book, 1, 1, 5)

    dice = pane.card_list()[-1].findChildren(Die, "die")
    assert [(d.face, d.doubled) for d in dice] == [(1, True), (1, True), (5, False)]
    assert len({d.colour for d in dice}) == 1  # the same ink: only the rim differs


@pytest.mark.usefixtures("app")
def test_a_sheet_roll_shows_how_it_was_made_and_takes_confidence() -> None:
    pane, saga, session, book, ran = _pane("ana")
    aelfric = saga.characters[0]
    aelfric.characteristics = Characteristics(dexterity=2)
    aelfric.abilities = [Ability("Athletics", xp=30)]
    aelfric.background.confidence_score = 1
    aelfric.background.confidence_points = 2
    request = chronicle.RollRequest(
        character_id="aelfric", sheet=chronicle.SheetRoll("Dexterity", "Athletics")
    )
    chronicle.free_roll(book, saga, session, request, by="ana", rng=Faces(5))
    card = pane.card_list()[-1]

    assert _text(card, "terms") == "Dexterity +2, Athletics +3"
    dice = card.findChild(DiceRow, "dice")
    assert isinstance(dice, DiceRow) and dice.can_spend and not dice.can_strike
    assert [a.text() for a in dice.menu().actions()] == [
        "Spend Confidence…",
        "Strike this roll…",
    ]

    dice.confidence_mark.click()

    form = ran[-1]
    assert isinstance(form, commands.Form)
    assert form.title == "Spend Confidence on Roll 2"
    assert form.apply({"points": 1}) == []
    assert book.entries[-1].kind == chronicle.CONFIDENCE
    again = pane.card_list()[-2].findChild(DiceRow, "dice")
    assert isinstance(again, DiceRow) and not again.can_spend  # the Score is 1


def _labels(card: QWidget, name: str) -> list[str]:
    return [w.text() for w in card.findChildren(QLabel, name)]


@pytest.mark.usefixtures("app")
def test_a_roll_request_gathers_its_answers_on_one_card() -> None:
    pane, _saga_shown, _session, book, ran = _pane()
    assert pane.more_action(ROLL_REQUEST).isVisible()

    pane.request_rolls()
    form = ran[-1]
    assert isinstance(form, commands.Form) and form.title == "Roll Request"
    assert (
        form.apply(
            {
                "roll:aelfric": True,
                "characteristic": "Perception",
                "ability": "",
                "die": "simple",
                "ease_factor": 6,
                "hide_ease": True,
                "for_what": "Spot the ambush",
                "visibility": chronicle.PUBLIC,
                "hand_to": "",
            }
        )
        == []
    )
    card = pane.card_list()[-1]
    assert _labels(card, "result") == ["…"]
    assert _labels(card, "kept") == ["Ease Factor 6, kept from the players."]

    answer = card.findChild(QToolButton, "answer")
    assert isinstance(answer, QToolButton)
    answer.click()
    assert commands.drive(ran[-1], _asks_nothing) == commands.Finished([])

    card = next(c for c in pane.card_list() if c.line.startswith("Roll request"))
    assert len(chronicle.answers(book, 2)) == 1
    # The answer is drawn as a standard roll, read against the kept 6.
    assert _labels(card, "result") == []
    assert " · vs 6: " in _text(card, "verdict")
    assert card.findChild(DiceRow, "dice") is not None
    assert card.findChild(QToolButton, "answer") is None
    outcome = card.findChild(QToolButton, "outcome")
    assert isinstance(outcome, QToolButton)


@pytest.mark.usefixtures("app")
def test_an_answer_is_a_standard_roll_against_the_ease_factor_its_reader_may_see() -> (
    None
):
    host, saga, session, book, ran = _pane()
    player = ChroniclePane(SCRIPTORUM, ran.append)
    player.attach(saga, session, book, "ana")
    call = chronicle.RollCall(
        characters=("aelfric",),
        characteristic="Perception",
        ease_factor=9,
        hide_ease=True,
        visibility=chronicle.PUBLIC,
    )
    request = chronicle.request_rolls(book, saga, session, call, by=HOST)

    chronicle.answer(
        book, saga, session, request.number, "aelfric", by=HOST, rng=Faces(6)
    )

    kept, seen = (
        next(c for c in pane.card_list() if c.line.startswith("Roll request"))
        for pane in (host, player)
    )
    assert _text(kept, "verdict-line") == "Fails by 3"
    assert _text(kept, "total") == "6"
    # The player isn't told the Ease Factor, so their card says no verdict.
    assert _text(seen, "total") == "6"
    assert seen.findChild(QLabel, "verdict-line") is None
    assert "vs" not in _text(seen, "verdict")


@pytest.mark.usefixtures("app")
def test_a_struck_answer_is_struck_on_its_request_s_card() -> None:
    pane, saga, session, book, _ran = _pane()
    call = chronicle.RollCall(
        characters=("aelfric",), characteristic="Perception", ease_factor=6
    )
    request = chronicle.request_rolls(book, saga, session, call, by=HOST)
    answer = chronicle.answer(
        book, saga, session, request.number, "aelfric", by=HOST, rng=Faces(7)
    )

    chronicle.strike(book, session, answer.number, "Wrong die", by=HOST, saga=saga)

    card = next(c for c in pane.card_list() if c.line.startswith("Roll request"))
    assert _text(card, "reason") == "Struck: Wrong die"
    assert _text(card, "total") == "<s>7</s>"  # struck through


@pytest.mark.usefixtures("app")
def test_a_player_answers_for_their_own_character_and_asks_for_nothing() -> None:
    pane, saga, session, book, ran = _pane("ana")
    assert not pane.more_action(ROLL_REQUEST).isVisible()
    chronicle.request_rolls(
        book,
        saga,
        session,
        chronicle.RollCall(
            characters=("aelfric",),
            characteristic="Perception",
            visibility=chronicle.PUBLIC,
        ),
        by=HOST,
    )
    card = pane.card_list()[-1]

    answer = card.findChild(QToolButton, "answer")
    assert isinstance(answer, QToolButton)
    answer.click()
    commands.drive(ran[-1], _asks_nothing)  # the app rolls: nothing asked

    roll = chronicle.answers(book, 2)[0]
    assert roll.author == "ana"
    assert card_outcome_hidden(pane)


def _asks_nothing(question: commands.Question) -> object:
    raise AssertionError(f"nothing to ask, asked {question}")


def card_outcome_hidden(pane: ChroniclePane) -> bool:
    card = next(c for c in pane.card_list() if c.line.startswith("Roll request"))
    return card.findChild(QToolButton, "outcome") is None


# -- Table rolls made from a form --


def _form_roll(
    saga: Saga,
    session: Session,
    book: chronicle.Chronicle,
    *,
    cancelled: bool = False,
    visibility: str = chronicle.PUBLIC,
) -> None:
    chronicle.form_roll(
        book,
        saga,
        session,
        form="Roll: Aelfric",
        character_id="aelfric",
        visibility=visibility,
        faces=[1, 4],
        lines=["die 8 against 6: it holds."],
        by=HOST,
        cancelled=cancelled,
    )


@pytest.mark.usefixtures("app")
def test_a_form_roll_is_a_card_of_the_form_its_dice_and_its_result(
    quiet: list[str],
) -> None:
    pane, saga, session, book, _ran = _pane()

    _form_roll(saga, session, book)

    card = pane.card_list()[-1]
    labels = {w.objectName(): w.text() for w in card.findChildren(QLabel)}
    assert labels["who"] == "Aelfric"
    assert labels["player"] == "Ana"
    assert labels["what"] == "Roll: Aelfric"
    assert labels["result"] == "die 8 against 6: it holds."
    assert [d.face for d in card.findChildren(Die)] == [1, 4]
    assert quiet == ["tock"]


@pytest.mark.usefixtures("app")
def test_lone_botch_dice_draw_no_die_and_loose_faces_stay_out_of_the_line() -> None:
    pane, saga, session, book, _ran = _pane()

    chronicle.form_roll(
        book,
        saga,
        session,
        form="Lab accident",
        character_id="aelfric",
        visibility=chronicle.PUBLIC,
        faces=[4, 0, 7],
        thrown=chronicle.Thrown(
            [
                {"stress": False, "faces": [], "botch_faces": [4, 0]},
                {"face": 7},
            ]
        ),
        lines=["Something goes wrong."],
        by=HOST,
    )

    card = pane.card_list()[-1]
    assert [d.face for d in card.findChildren(Die, "die")] == [7]
    assert [d.face for d in card.findChildren(Die, "botch")] == [4, 0]
    assert _text(card, "dice-line") == "2 botch dice 4, 0: 1 zero"


@pytest.mark.usefixtures("app")
def test_a_form_rolls_whole_dice_show_their_doublings_and_botch_dice() -> None:
    pane, saga, session, book, _ran = _pane()

    chronicle.form_roll(
        book,
        saga,
        session,
        form="Hunting",
        character_id="aelfric",
        visibility=chronicle.PUBLIC,
        faces=[1, 4, 0, 0],
        thrown=chronicle.Thrown(
            [
                {"stress": True, "faces": [1, 4], "botch_faces": []},
                {"stress": True, "faces": [0], "botch_faces": [0]},
            ]
        ),
        lines=["The quarry gets away."],
        by=HOST,
    )

    card = pane.card_list()[-1]
    assert [(d.face, d.doubled) for d in card.findChildren(Die, "die")] == [
        (1, True),
        (4, False),
        (0, False),
    ]
    assert [d.face for d in card.findChildren(Die, "botch")] == [0]
    assert [t.text() for t in card.findChildren(QLabel, "doubled")] == ["×2"]
    assert _text(card, "dice-line") == (
        "Stress die 1, 4 → 4 × 2 = 8; Stress die 0; 1 botch die 0: botch, 1 zero"
    )


@pytest.mark.usefixtures("app")
def test_a_form_roll_s_entered_dice_are_marked_on_its_dice_line() -> None:
    pane, saga, session, book, _ran = _pane()

    chronicle.form_roll(
        book,
        saga,
        session,
        form="Defend",
        character_id="aelfric",
        visibility=chronicle.PUBLIC,
        faces=[5],
        thrown=chronicle.Thrown(
            [{"stress": True, "faces": [5], "botch_faces": []}], entered_by="Ana"
        ),
        lines=["Rules: Defence."],
        by=HOST,
    )

    card = pane.card_list()[-1]
    assert _text(card, "dice-line") == "Stress die 5 (entered by Ana)"
    assert _text(card, "result") == "Rules: Defence."


@pytest.mark.usefixtures("app")
def test_other_dice_entered_are_marked_on_their_dice_line() -> None:
    pane, saga, session, book, _ran = _pane()

    chronicle.dice_roll(
        book,
        saga,
        session,
        chronicle.DiceRequest(2, 6),
        by=HOST,
        faces=(6, 2),
        entered_by="Ana",
    )

    card = pane.card_list()[-1]
    assert _text(card, "dice-line") == "2d6: 6, 2 (entered by Ana)"


def _cast_roll(**kw: object) -> dict[str, object]:
    from ars_magica_manager import roll_record
    from ars_magica_manager.rules.dice import DieResult

    fields: dict[str, object] = {
        "who": "Aelfric",
        "what": "Pilum of Fire",
        "terms": (("Creo", 10), ("Ignem", 8), ("Fatigue", -1)),
        "score": 17,
        "die": DieResult(value=4, faces=(4,), stress=True),
        "total": 21,
        "against": 20,
        "verdict": "Cast, 1 over",
    }
    return dict(roll_record.Roll(**fields | kw).as_body())  # type: ignore[arg-type]


def _standard_roll(
    saga: Saga,
    session: Session,
    book: chronicle.Chronicle,
    *rolls: dict[str, object],
    lines: tuple[str, ...] = (
        "Casting Score 17 + stress die 4 = Casting Total 21",
        "The bolt strikes home.",
    ),
    extra: tuple[dict[str, object], ...] = ({"face": 7},),
    entered_by: str = "",
) -> None:
    dice = [r["die"] for r in rolls if r["die"] is not None] + list(extra)
    chronicle.form_roll(
        book,
        saga,
        session,
        form="Cast a Spell",
        character_id="aelfric",
        visibility=chronicle.PUBLIC,
        faces=[f for d in dice for f in d.get("faces", [d.get("face")])],  # type: ignore[union-attr]
        thrown=chronicle.Thrown(dice, entered_by=entered_by, rolls=rolls),  # type: ignore[arg-type]
        lines=list(lines),
        by=HOST,
    )


@pytest.mark.usefixtures("app")
def test_a_roll_with_its_record_is_drawn_as_the_standard_card() -> None:
    pane, saga, session, book, _ran = _pane()

    _standard_roll(saga, session, book, _cast_roll())

    card = pane.card_list()[-1]
    assert _text(card, "what") == "Cast Pilum of Fire (20)"
    assert _text(card, "terms") == "Creo +10, Ignem +8, Fatigue −1"
    assert [d.face for d in card.findChildren(Die, "die")] == [4, 7]
    assert _text(card, "total") == "21"
    assert _text(card, "verdict") == "die 4 + 17 · vs 20: succeeds by 1"
    assert _text(card, "verdict-line") == "Cast, 1 over"
    # The Casting Total's line is the card's own now; the story stays.
    assert [w.text() for w in card.findChildren(QLabel, "result")] == [
        "The bolt strikes home."
    ]
    # A face drawn outside the die helpers is drawn, and left to the words.
    assert card.findChild(QLabel, "dice-line") is None


@pytest.mark.usefixtures("app")
def test_a_roll_without_a_die_says_so_and_an_entered_die_is_marked() -> None:
    pane, saga, session, book, _ran = _pane()

    _standard_roll(
        saga,
        session,
        book,
        _cast_roll(die=None, divisor=5, total=3, against=3, verdict="Cast"),
        _cast_roll(what="Second", entered_by="Ana"),
    )

    card = pane.card_list()[-1]
    assert [w.text() for w in card.findChildren(QLabel, "no-die")] == ["no die"]
    assert [w.text() for w in card.findChildren(QLabel, "entered")] == [
        "(entered by Ana)"
    ]
    assert [w.text() for w in card.findChildren(QLabel, "verdict")] == [
        "17 × ⅕ · vs 3: succeeds by 0",
        "die 4 + 17 · vs 20: succeeds by 1",
    ]
    assert [w.text() for w in card.findChildren(QLabel, "verdict-line")] == [
        "Cast",
        "Cast, 1 over",
    ]
    # Two rolls: the form's own name stays its title.
    assert _text(card, "what") == "Cast a Spell"
    # A row for each roll, the Strike on the first, and one for the 7 left over.
    rows = card.findChildren(DiceRow, "dice")
    assert [row.can_strike for row in rows] == [True, False, False]


@pytest.mark.usefixtures("app")
def test_a_joined_result_line_loses_only_its_casting_total() -> None:
    # A form may join its results with "; ": the Penetration stays.
    pane, saga, session, book, _ran = _pane()

    _standard_roll(
        saga,
        session,
        book,
        _cast_roll(),
        lines=("Casting Score 17 + stress die 4 = Casting Total 21; penetration 1",),
    )

    card = pane.card_list()[-1]
    assert [w.text() for w in card.findChildren(QLabel, "result")] == ["Penetration 1"]


@pytest.mark.usefixtures("app")
def test_the_form_s_words_the_card_says_itself_go_and_its_story_stays() -> None:
    pane, saga, session, book, _ran = _pane()

    _standard_roll(
        saga,
        session,
        book,
        _cast_roll(),
        lines=(
            "Casting Score 17 + stress die 4 = Casting Total 21",
            "Short of the level: it costs Fatigue.",
            "Aelfric casts Pilum of Fire: 21 against level 20. Aelfric is now Dazed.",
        ),
    )

    card = pane.card_list()[-1]
    assert [w.text() for w in card.findChildren(QLabel, "result")] == [
        "Aelfric is now Dazed."
    ]


@pytest.mark.usefixtures("app")
def test_dice_no_roll_names_keep_who_entered_them() -> None:
    pane, saga, session, book, _ran = _pane()
    aim = {"stress": False, "faces": [6], "botch_faces": []}

    _standard_roll(
        saga,
        session,
        book,
        _cast_roll(entered_by="Ana"),
        extra=(aim,),
        entered_by="Ana",
    )

    card = pane.card_list()[-1]
    assert _text(card, "dice-line") == "Simple die 6 (entered by Ana)"
    assert [row.can_strike for row in card.findChildren(DiceRow, "dice")] == [
        True,
        False,
    ]


@pytest.mark.usefixtures("app")
def test_a_struck_standard_card_writes_its_words_dim() -> None:
    pane, saga, session, book, _ran = _pane()
    _standard_roll(saga, session, book, _cast_roll())
    number = book.entries[-1].number

    chronicle.strike(book, session, number, "Wrong spell", by=HOST)

    card = pane.card_list()[-1]
    for name in ("terms", "verdict", "verdict-line", "total"):
        shown = card.findChild(QLabel, name)
        assert isinstance(shown, QLabel)
        assert SCRIPTORUM["dim"] in shown.styleSheet(), name


@pytest.mark.usefixtures("app")
def test_a_botched_roll_s_total_is_inked_as_an_error() -> None:
    pane, saga, session, book, _ran = _pane()
    botched = _cast_roll(total=0, verdict="Botch: 1 zero on 1 botch die")
    botched["die"] = {"stress": True, "faces": [0], "botch_faces": [0]}

    _standard_roll(saga, session, book, botched)

    total = pane.card_list()[-1].findChild(QLabel, "total")
    assert isinstance(total, QLabel)
    assert SCRIPTORUM["text-error"] in total.styleSheet()


@pytest.mark.usefixtures("app")
def test_the_standard_card_s_words_read_in_every_theme() -> None:
    """WCAG 4.5:1 for every ink the standard card writes in, a botch's
    total included, on each theme's paper."""
    weak: list[str] = []
    checked: set[str] = set()
    for theme in THEMES:
        for p in theme.palettes:
            pane = ChroniclePane(p, lambda _c: None)
            saga = _saga()
            session = saga.sessions[0]
            book = chronicle.begin(saga, session, by=HOST)
            pane.attach(saga, session, book, HOST)
            botched = _cast_roll(total=0, verdict="Botch: 1 zero on 1 botch die")
            botched["die"] = {"stress": True, "faces": [0], "botch_faces": [0]}
            _standard_roll(saga, session, book, _cast_roll(), botched)
            card = pane.card_list()[-1]
            for name in ("terms", "verdict", "verdict-line", "total", "result"):
                for label in card.findChildren(QLabel, name):
                    ink = label.styleSheet().split("color:")[1].split(";")[0]
                    checked.add(name)
                    if _contrast(ink.strip(), p["background"]) < 4.5:
                        weak.append(f"{p.name} {name}")
    assert checked == {"terms", "verdict", "verdict-line", "total", "result"}
    assert not weak, weak


@pytest.mark.usefixtures("app")
def test_a_roll_kept_before_its_record_keeps_the_text_card() -> None:
    pane, saga, session, book, _ran = _pane()

    _standard_roll(saga, session, book)

    card = pane.card_list()[-1]
    assert card.findChild(QLabel, "terms") is None
    assert "Casting Score 17 + stress die 4 = Casting Total 21" in [
        w.text() for w in card.findChildren(QLabel, "result")
    ]


@pytest.mark.usefixtures("app")
def test_a_cancelled_form_roll_says_so() -> None:
    pane, saga, session, book, _ran = _pane()

    _form_roll(saga, session, book, cancelled=True)

    card = pane.card_list()[-1]
    results = [
        w.text() for w in card.findChildren(QLabel) if w.objectName() == "result"
    ]
    assert results == ["Drawn, then cancelled."]


@pytest.mark.usefixtures("app")
def test_the_storyguide_strikes_a_form_roll_from_its_dice() -> None:
    pane, saga, session, book, ran = _pane()
    _form_roll(saga, session, book)
    dice = pane.card_list()[-1].findChild(DiceRow, "dice")
    assert isinstance(dice, DiceRow) and dice.can_strike

    dice.strike_mark.click()
    form = ran[-1]
    assert isinstance(form, commands.Form)
    form.apply({"reason": "Wrong trait"})

    card = pane.card_list()[-1]
    labels = {w.objectName(): w.text() for w in card.findChildren(QLabel)}
    assert labels["reason"] == "Struck: Wrong trait"


@pytest.mark.usefixtures("app")
def test_a_blind_form_roll_is_marked_blind_for_the_storyguide() -> None:
    pane, saga, session, book, _ran = _pane()

    _form_roll(saga, session, book, visibility=chronicle.BLIND)

    card = pane.card_list()[-1]
    labels = {w.objectName(): w.text() for w in card.findChildren(QLabel)}
    assert labels["visibility"] == "Blind"


@pytest.mark.usefixtures("app")
def test_other_dice_typed_on_the_line_are_a_card_of_their_faces_and_total(
    quiet: list[str],
) -> None:
    pane, _saga, _session, book, _ran = _messages_pane("ana")

    _send(pane, "/roll 3d6+2 for the road")

    entry = book.entries[-1]
    assert entry.kind == chronicle.DICE_ROLL
    card = pane.card_list()[-1]
    faces = entry.body["faces"]
    assert isinstance(faces, list)
    assert _text(card, "who") == "Aelfric"  # the character Ana speaks as
    assert _text(card, "player") == "Ana"
    assert _text(card, "what") == "the road"
    assert _text(card, "dice-line") == (
        f"3d6+2: {', '.join(str(f) for f in faces)}, +2"
    )
    assert _text(card, "total") == str(entry.body["total"])
    assert card.findChildren(Die) == []  # a d10 drawn for a d6 would mislead
    assert quiet[-1] == "tock"
    assert pane.line.toPlainText() == ""


@pytest.mark.usefixtures("app")
def test_under_every_die_entered_a_typed_roll_asks_for_its_die() -> None:
    pane, saga, _session, book, ran = _pane()
    saga.who_rolls = "every"
    before = len(book.entries)

    _send(pane, "/roll +3 for the wall")

    assert len(book.entries) == before
    (prompt,) = ran
    assert isinstance(prompt, commands.Form) and prompt.title == "The wall"
    assert pane.line.toPlainText() == ""
    prompt.apply({"face": 6, "again_1": None})
    entry = book.entries[-1]
    assert entry.body["total"] == 9
    assert "= 9 (entered by the storyguide)" in pane.lines()[-1]
    card = pane.card_list()[-1]
    assert _text(card, "entered") == "(entered by the storyguide)"


@pytest.mark.usefixtures("app")
def test_a_d_percent_is_a_hundred_sided_die_with_no_sum_to_show() -> None:
    pane, _saga, _session, book, _ran = _messages_pane("ana")

    _send(pane, "/roll d%")

    entry = book.entries[-1]
    card = pane.card_list()[-1]
    assert _text(card, "dice-line") == f"1d100: {entry.body['faces'][0]}"


@pytest.mark.usefixtures("app")
def test_the_storyguide_strikes_other_dice_and_a_blind_roll_is_marked() -> None:
    pane, _saga, _session, book, ran = _messages_pane(HOST)

    _send(pane, "/roll 2d10 blind")
    card = pane.card_list()[-1]
    assert _text(card, "visibility") == "Blind"
    strike = card.findChild(QToolButton, "strike")
    assert isinstance(strike, QToolButton)
    strike.click()
    form = ran[-1]
    assert isinstance(form, commands.Form)
    form.apply({"reason": "Wrong die"})

    card = pane.card_list()[-1]
    assert _text(card, "reason") == "Struck: Wrong die"
    assert book.entries[-1].kind == chronicle.VOID


@pytest.mark.usefixtures("app")
def test_a_player_has_no_strike_on_their_own_dice() -> None:
    pane, *_rest = _messages_pane("ana")

    _send(pane, "/roll d6")

    assert pane.card_list()[-1].findChild(QToolButton, "strike") is None


@pytest.mark.usefixtures("app")
def test_at_a_seat_a_blind_roll_for_your_character_pulses_the_strip(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A seat is sent each entry as the host frames it, with no Players
    chosen but told which are for it; the line that the storyguide rolled
    for Ana's character calls Ana's collapsed pane."""
    monkeypatch.setattr(motion, "moving", lambda: True)
    saga = _saga()
    session = saga.sessions[0]
    book = chronicle.begin(saga, session, by=HOST)
    _roll(saga, session, book, 6, character_id="aelfric", visibility=chronicle.BLIND)
    held = chronicle.SeatChronicle()
    pane = ChroniclePane(SCRIPTORUM, lambda _c: None)
    pane.attach(saga, session, held, "ana")
    pane.set_collapsed(True)

    found = chronicle.feed(saga, "ana", session.id, 0)
    assert found is not None
    for entry in found.entries:
        held.take(*events.entry_of(events.frame(session.id, entry).body))

    assert [e.kind for e in held.entries] == ["begin", "rolled"]
    assert pane.pulses == 1


# -- Messages and Whispers --


def _messages_pane(
    who: str,
) -> tuple[ChroniclePane, Saga, Session, chronicle.Chronicle, list[commands.Command]]:
    """Ana and Ben at the Session; the players know the abbey."""
    saga = _saga()
    saga.players.append(Player("ben", "Ben"))
    saga.neighbours = [Neighbour(id="abbey", name="St Gall")]
    session = saga.sessions[0]
    book = chronicle.begin(saga, session, by=HOST)
    ran: list[commands.Command] = []
    pane = ChroniclePane(SCRIPTORUM, ran.append)
    pane.attach(saga, session, book, who)
    return pane, saga, session, book, ran


def _type(pane: ChroniclePane, words: str) -> None:
    """Type `words` into the Chronicle line, as someone at it does."""
    pane.line.setFocus()
    pane.line.clear()
    QTest.keyClicks(pane.line, words)


def _press(pane: ChroniclePane, key: Qt.Key, *, shift: bool = False) -> None:
    held = (
        Qt.KeyboardModifier.ShiftModifier if shift else Qt.KeyboardModifier.NoModifier
    )
    QTest.keyClick(pane.line, key, held)


def _send(pane: ChroniclePane, words: str) -> None:
    _type(pane, words)
    _press(pane, Qt.Key.Key_Return)


@pytest.mark.usefixtures("app")
def test_enter_sends_the_line_as_a_message_to_the_table() -> None:
    pane, _saga, _session, book, ran = _messages_pane("ana")
    assert pane.line.isEnabled()
    assert pane.line.accessibleName() == "Chronicle line"

    _send(pane, "Hail, all.")

    entry = book.entries[-1]
    assert entry.kind == chronicle.MESSAGE and entry.body["words"] == "Hail, all."
    assert entry.audience == chronicle.table()
    assert pane.line.toPlainText() == ""
    assert ran == []


@pytest.mark.usefixtures("app")
def test_shift_enter_breaks_the_line_and_sends_nothing() -> None:
    pane, _saga, _session, book, _ran = _messages_pane("ana")
    before = len(book.entries)

    _type(pane, "First,")
    _press(pane, Qt.Key.Key_Return, shift=True)
    QTest.keyClicks(pane.line, "second.")

    assert len(book.entries) == before
    assert pane.line.toPlainText() == "First,\nsecond."
    _press(pane, Qt.Key.Key_Return)
    assert book.entries[-1].body["words"] == "First,\nsecond."


@pytest.mark.usefixtures("app")
def test_up_on_an_empty_line_brings_back_the_last_and_esc_clears() -> None:
    pane, *_rest = _messages_pane("ana")
    _send(pane, "Once.")
    _send(pane, "Twice.")

    _press(pane, Qt.Key.Key_Up)
    assert pane.line.toPlainText() == "Twice."
    _press(pane, Qt.Key.Key_Escape)
    assert pane.line.toPlainText() == ""
    _type(pane, "half")
    _press(pane, Qt.Key.Key_Up)
    assert pane.line.toPlainText() == "half"  # Up moves within a line typed


@pytest.mark.usefixtures("app")
def test_the_line_says_who_will_read_it() -> None:
    pane, *_rest = _messages_pane("ana")

    assert pane.to_label.text() == "To: The Table: everyone at the Session"
    _type(pane, "/w Ben: psst")
    assert pane.to_label.text() == (
        "To: A Whisper to Ben, which the storyguide also sees"
    )


@pytest.mark.usefixtures("app")
def test_a_whisper_typed_reaches_only_those_named() -> None:
    pane, _saga, _session, book, _ran = _messages_pane("ana")

    _send(pane, "/w ben: Meet me at the gate.")

    entry = book.entries[-1]
    assert entry.body["words"] == "Meet me at the gate."
    assert set(entry.audience.players) == {"ana", "ben"}


@pytest.mark.usefixtures("app")
def test_typing_slash_lists_the_commands_with_a_line_on_each() -> None:
    pane, *_rest = _messages_pane("ana")
    assert not pane.command_list.isVisibleTo(pane)

    _type(pane, "/")
    assert pane.command_list.isVisibleTo(pane)
    listed = pane.command_list.text()
    assert "/w Name: words" in listed and "/as Name" in listed
    assert "Whisper" in listed

    _type(pane, "/a")
    assert "/as Name" in pane.command_list.text()
    assert "/w Name" not in pane.command_list.text()

    _type(pane, "/as Ae")
    assert not pane.command_list.isVisibleTo(pane)


@pytest.mark.usefixtures("app")
def test_the_command_list_shows_roll_written_as_typed() -> None:
    pane, *_rest = _messages_pane("ana")

    _type(pane, "/r")

    shown = QTextDocumentFragment.fromHtml(pane.command_list.text()).toPlainText()
    assert chronicle_commands.ROLL_USAGE in shown


@pytest.mark.usefixtures("app")
def test_a_mistyped_command_says_why_under_the_line_and_sends_nothing() -> None:
    pane, _saga, _session, book, _ran = _messages_pane("ana")
    before = len(book.entries)
    assert not pane.line_error.isVisibleTo(pane)

    _send(pane, "/w Ben meet me")

    assert len(book.entries) == before
    assert pane.line_error.isVisibleTo(pane)
    assert pane.line_error.text() == "Write /w Name: words."
    assert pane.line.toPlainText() == "/w Ben meet me"  # kept, to mend
    QTest.keyClicks(pane.line, "!")
    assert not pane.line_error.isVisibleTo(pane)


@pytest.mark.usefixtures("app")
def test_as_in_the_line_changes_speaking_as_and_sends_nothing() -> None:
    pane, _saga, _session, book, _ran = _messages_pane("ana")
    _choose_speaker(pane, "")
    before = len(book.entries)

    _send(pane, "/as aelf")

    assert pane.speaking_as.currentData() == "aelfric"
    assert len(book.entries) == before
    assert pane.line.toPlainText() == ""
    _send(pane, "Hm.")
    assert chronicle.speaker_of(book.entries[-1].body) == "Aelfric"
    _send(pane, "/as me")
    assert pane.speaker() == ""


def _laid_out(pane: ChroniclePane) -> QWidget:
    """The pane's leaf, laid out at its width, as on screen."""
    leaf = pane.body
    leaf.resize(leaf.width(), 600)
    layout = leaf.layout()
    assert layout is not None
    layout.activate()
    return leaf


def _top(widget: QWidget, leaf: QWidget) -> int:
    return widget.mapTo(leaf, QPoint(0, 0)).y()


@pytest.mark.usefixtures("app")
def test_the_line_has_a_row_of_its_own_under_speaking_as() -> None:
    pane, *_rest = _messages_pane("ana")
    leaf = _laid_out(pane)

    chooser_foot = _top(pane.speaking_as, leaf) + pane.speaking_as.height()
    assert _top(pane.to_label, leaf) >= chooser_foot
    assert _top(pane.line, leaf) > _top(pane.to_label, leaf)
    # The leaf's width less its margins: the whole row.
    assert pane.line.width() == leaf.contentsRect().width() - 2 * XL


@pytest.mark.usefixtures("app")
def test_speaking_as_shows_a_long_name_whole_at_the_pane_s_width() -> None:
    pane, saga, session, book, _ran = _messages_pane("ana")
    # Longer than the seven letters the chooser used to cut names to.
    saga.characters[0].name = "Brother Wolfram"
    pane.attach(saga, session, book, "ana")
    pane.resize(340, 600)
    _laid_out(pane)
    box = pane.speaking_as
    _choose_speaker(pane, "aelfric")

    assert box.currentText() == "Brother Wolfram"
    option = QStyleOptionComboBox()
    box.initStyleOption(option)
    field = box.style().subControlRect(
        QStyle.ComplexControl.CC_ComboBox,
        option,
        QStyle.SubControl.SC_ComboBoxEditField,
        box,
    )
    assert box.fontMetrics().horizontalAdvance(box.currentText()) <= field.width()


@pytest.mark.usefixtures("app")
def test_as_names_speaking_as_and_alt_a_reaches_it() -> None:
    pane, *_rest = _messages_pane("ana")

    assert pane.foot.as_label.text() == "&As"
    assert pane.foot.as_label.buddy() is pane.speaking_as


def _focused_after_tab(start: QWidget) -> QWidget | None:
    start.setFocus()
    QApplication.processEvents()
    QTest.keyClick(start, Qt.Key.Key_Tab)
    QApplication.processEvents()
    return QApplication.focusWidget()


def _active(pane: ChroniclePane) -> None:
    """Shown in an active window, so focus lands."""
    window = pane.window()
    window.show()
    window.activateWindow()
    QTest.qWaitForWindowActive(window)


@pytest.mark.usefixtures("app")
def test_tab_goes_from_speaking_as_to_the_die_to_the_line() -> None:
    pane, *_rest = _messages_pane("ana")
    _active(pane)

    assert _focused_after_tab(pane.speaking_as) is pane.roll_button
    assert _focused_after_tab(pane.roll_button) is pane.line


@pytest.mark.usefixtures("app")
def test_opening_the_pane_puts_you_in_the_line() -> None:
    pane, *_rest = _messages_pane("ana")
    _active(pane)
    pane.set_collapsed(True)

    pane.set_collapsed(False)
    QApplication.processEvents()

    assert QApplication.focusWidget() is pane.line


@pytest.mark.usefixtures("app")
def test_one_line_fits_the_line_with_its_padding_and_no_scroll_bar() -> None:
    pane, *_rest = _messages_pane("ana")
    line = pane.line
    # The app's style sheet pads every text box so.
    line.setStyleSheet("QPlainTextEdit { border: 1px solid; padding: 3px 6px; }")
    _active(pane)

    room = line.viewport().height()
    assert (
        room >= line.fontMetrics().lineSpacing() + 2 * line.document().documentMargin()
    )
    assert not line.verticalScrollBar().isVisible()


@pytest.mark.usefixtures("app")
def test_the_die_s_arrow_is_its_own_narrow_part_in_full_ink() -> None:
    pane, saga, session, book, _ran = _messages_pane("ana")
    pane.attach(saga, session, book, "")  # no character to roll for
    _active(pane)
    die = pane.roll_button
    option = QStyleOptionToolButton()
    die.initStyleOption(option)
    arrow = die.style().subControlRect(
        QStyle.ComplexControl.CC_ToolButton,
        option,
        QStyle.SubControl.SC_ToolButtonMenu,
        die,
    )

    assert arrow.width() == ARROW
    # Only the die is drawn faint: its menu still works.
    assert pane.foot.die.ink == SCRIPTORUM["label"]


@pytest.mark.usefixtures("app")
def test_the_pane_appearing_on_begin_session_puts_you_in_the_line() -> None:
    saga = _saga()
    session = saga.sessions[0]
    book = chronicle.begin(saga, session, by=HOST)
    window = QWidget()
    pane = ChroniclePane(SCRIPTORUM, lambda _c: None)
    pane.setParent(window)
    window.show()
    window.activateWindow()
    QTest.qWaitForWindowActive(window)

    pane.attach(saga, session, book, "ana")
    QApplication.processEvents()

    assert QApplication.focusWidget() is pane.line


@pytest.mark.usefixtures("app")
def test_alt_down_on_the_die_opens_its_menu() -> None:
    pane, *_rest = _messages_pane("ana")
    _active(pane)
    shown: list[bool] = []

    def seen() -> None:
        shown.append(True)
        QTimer.singleShot(0, pane.more_menu.close)

    pane.more_menu.aboutToShow.connect(seen)
    pane.roll_button.setFocus()
    QTest.keyClick(pane.roll_button, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)

    assert shown == [True]


@pytest.mark.usefixtures("app")
def test_the_line_fits_again_when_it_widens() -> None:
    pane, *_rest = _messages_pane("ana")
    line = pane.line
    line.resize(80, line.height())
    line.setPlainText("The abbot's ring is missing from St Gall")
    narrow = line.height()

    line.resize(900, narrow)
    QApplication.processEvents()

    assert line.height() < narrow


@pytest.mark.usefixtures("app")
def test_the_line_is_set_as_a_messages_words_are() -> None:
    pane, *_rest = _messages_pane("ana")
    # The window's own style sheet, as the desktop dresses it.
    pane.setStyleSheet(style_sheet(SCRIPTORUM, fonts.SERIF))
    pane.line.ensurePolished()

    assert pane.line.font().family() == fonts.SERIF
    assert pane.line.font().pointSizeF() == VALUE.size
    assert pane.line.placeholderText() == "Say something, or type / for commands"


@pytest.mark.parametrize("p", PALETTES[:2], ids=["light", "dark"])
def test_speaking_as_opens_its_list_on_the_themes_paper(
    app: QApplication, p: Palette
) -> None:
    before = app.styleSheet()
    app.setStyleSheet(style_sheet(p, fonts.SERIF))
    pane, *_rest = _messages_pane("ana")
    box = pane.speaking_as
    try:
        _active(pane)
        box.showPopup()
        QApplication.processEvents()
        view = box.view()
        assert view.isVisible()
        image = view.viewport().grab().toImage()
        paper = image.pixelColor(image.width() - 3, image.height() - 3)
        assert paper.alpha() == 255
        assert paper.name() == QColor(p["surface"]).name()
    finally:
        box.hidePopup()
        pane.window().close()
        app.setStyleSheet(before)


@pytest.mark.usefixtures("app")
def test_the_die_says_why_when_you_may_not_roll_and_its_menu_still_opens() -> None:
    pane, saga, session, book, ran = _messages_pane("ana")
    pane.attach(saga, session, book, "")  # the table: no one in particular

    pane.roll_button.click()

    assert ran == []
    assert pane.line_error.isVisibleTo(pane)
    assert (
        pane.line_error.text() == "You have no character at this Session to roll for."
    )
    assert pane.roll_button.toolTip() == pane.line_error.text()
    assert pane.roll_button.isEnabled()


@pytest.mark.usefixtures("app")
def test_roll_is_a_d10_icon_button_that_opens_a_free_roll() -> None:
    pane, *_rest, ran = _messages_pane("ana")

    assert pane.roll_button.accessibleName() == "Roll"
    assert pane.roll_button.toolTip() == "Roll (Free roll)"
    assert not pane.roll_button.icon().isNull()
    assert pane.roll_button.text() == ""
    pane.roll_button.click()

    assert isinstance(ran[-1], commands.Form) and ran[-1].title == "Free Roll"


@pytest.mark.usefixtures("app")
def test_roll_typed_in_the_line_rolls_for_whoever_is_spoken_as() -> None:
    pane, _saga, _session, book, ran = _messages_pane("ana")
    _choose_speaker(pane, "aelfric")
    assert pane.to_label.text() == "To: The Table: everyone at the Session"

    _type(pane, "/roll stress +3")
    assert pane.to_label.text() == "To: everyone at the Session (a Public roll)"
    _press(pane, Qt.Key.Key_Return)

    entry = book.entries[-1]
    assert entry.kind == chronicle.ROLL
    assert entry.body["character_id"] == "aelfric"
    assert entry.body["terms"] == [["Modifier", 3]]
    assert pane.line.toPlainText() == ""
    assert ran == []


@pytest.mark.usefixtures("app")
def test_roll_typed_out_of_character_says_to_choose_a_character() -> None:
    pane, _saga, _session, book, _ran = _messages_pane("ana")
    _choose_speaker(pane, "")
    before = len(book.entries)

    _send(pane, "/roll")

    assert len(book.entries) == before
    assert pane.line_error.text() == "Choose a character in Speaking as to roll for."


@pytest.mark.usefixtures("app")
def test_request_typed_by_the_storyguide_opens_roll_request() -> None:
    pane, _saga, _session, book, ran = _messages_pane(HOST)
    before = len(book.entries)

    _send(pane, "/request")

    assert isinstance(ran[-1], commands.Form) and ran[-1].title == "Roll Request"
    assert len(book.entries) == before
    assert pane.line.toPlainText() == ""


@pytest.mark.usefixtures("app")
def test_show_typed_by_the_storyguide_opens_show() -> None:
    virtual_tabletop.set_on(True)
    pane, *_rest, ran = _messages_pane(HOST)

    _send(pane, "/show")

    assert isinstance(ran[-1], commands.Form) and ran[-1].title == "Show"


@pytest.mark.usefixtures("app")
def test_scene_typed_with_no_scene_loaded_says_why_under_the_line() -> None:
    virtual_tabletop.set_on(True)
    pane, *_rest, ran = _messages_pane(HOST)

    _send(pane, "/scene")

    assert ran == []
    assert pane.line_error.text() == "Load a Scene into the Session first."
    assert pane.line.toPlainText() == "/scene"


@pytest.mark.usefixtures("app")
def test_a_player_is_told_the_storyguides_commands_are_not_theirs() -> None:
    pane, *_rest, ran = _messages_pane("ana")

    _send(pane, "/show")

    assert ran == []
    assert pane.line_error.text() == "Only the Session's storyguide shows something."


def _menu(pane: ChroniclePane) -> list[str]:
    return [a.text() for a in pane.more_menu.actions() if a.isVisible()]


@pytest.mark.usefixtures("app")
def test_the_dies_menu_holds_link_a_record_for_a_player() -> None:
    pane, *_rest = _messages_pane("ana")

    # The die's face is the Free roll: it isn't offered twice.
    assert pane.roll_button.menu() is pane.more_menu
    assert (
        pane.roll_button.popupMode() == QToolButton.ToolButtonPopupMode.MenuButtonPopup
    )
    assert _menu(pane) == ["Link a record…"]


@pytest.mark.usefixtures("app")
def test_the_dies_menu_holds_the_roll_request_for_the_storyguide_on_the_host() -> None:
    pane, *_rest, ran = _messages_pane(HOST)

    # Show and Set Scene are Now playing's, not the line's.
    assert _menu(pane) == ["Link a record…", "Roll Request…"]
    pane.more_action(ROLL_REQUEST).trigger()
    assert isinstance(ran[-1], commands.Form) and ran[-1].title == "Roll Request"


def _link_st_gall(pane: ChroniclePane, ran: list[commands.Command]) -> None:
    pane.more_action(LINK_RECORD).trigger()
    chooser = ran[-1]
    assert isinstance(chooser, commands.Choose)
    [abbey] = [c for c in chooser.choices() if "St Gall" in c.label]
    chooser.apply(abbey.value)


@pytest.mark.usefixtures("app")
def test_link_a_record_puts_its_name_in_the_line_and_links_it() -> None:
    pane, _saga, _session, book, ran = _messages_pane("ana")
    _type(pane, "We ride to")

    _link_st_gall(pane, ran)

    assert pane.line.toPlainText() == "We ride to St Gall"
    _press(pane, Qt.Key.Key_Return)
    entry = book.entries[-1]
    assert entry.body["words"] == "We ride to St Gall"
    assert ["neighbours", "abbey", "St Gall"] in [list(x) for x in entry.body["links"]]


@pytest.mark.usefixtures("app")
def test_a_link_goes_with_the_line_it_was_made_in() -> None:
    pane, _saga, _session, book, ran = _messages_pane("ana")
    _type(pane, "We ride to")
    _link_st_gall(pane, ran)
    _press(pane, Qt.Key.Key_Escape)

    _send(pane, "St Gall is far.")

    assert book.entries[-1].body.get("links", []) == []


@pytest.mark.usefixtures("app")
def test_a_linked_name_is_set_apart_from_the_words_around_it() -> None:
    pane, _saga, _session, book, ran = _messages_pane("ana")
    _type(pane, "fromhere")
    cursor = pane.line.textCursor()
    cursor.setPosition(len("from"))
    pane.line.setTextCursor(cursor)

    _link_st_gall(pane, ran)

    assert pane.line.toPlainText() == "from St Gall here"
    _press(pane, Qt.Key.Key_Return)
    assert book.entries[-1].body["links"]


@pytest.mark.usefixtures("app")
def test_tab_writes_out_the_command_that_fits() -> None:
    pane, *_rest = _messages_pane("ana")
    _type(pane, "/a")

    _press(pane, Qt.Key.Key_Tab)

    assert pane.line.toPlainText() == "/as "


@pytest.mark.usefixtures("app")
def test_words_under_and_above_the_line_are_plain_text() -> None:
    pane, *_rest = _messages_pane("ana")

    _send(pane, "/w <b>Ben</b>: hi")

    assert pane.line_error.textFormat() == Qt.TextFormat.PlainText
    assert pane.line_error.text() == "<b>Ben</b> isn't at the Session."
    assert pane.to_label.textFormat() == Qt.TextFormat.PlainText
    assert pane.to_label.text() == "To: <b>Ben</b> isn't at the Session"


@pytest.mark.usefixtures("app")
def test_who_the_line_reaches_is_said_again_when_the_session_changes() -> None:
    pane, saga, session, book, _ran = _messages_pane("ana")
    _type(pane, "/w Ben: psst")

    session.away = ["ben"]
    pane.attach(saga, session, book, "ana")

    assert pane.to_label.text() == "To: Ben isn't at the Session"


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("theme", THEMES, ids=lambda t: t.name)
def test_the_roll_icon_stands_out_on_the_pane_in_every_theme(theme: Theme) -> None:
    for p in theme.palettes:
        pane = ChroniclePane(p, lambda _c: None)
        leaf = pane.body
        leaf.resize(leaf.width(), 600)
        leaf.layout().activate()
        image = leaf.grab().toImage()
        button = pane.roll_button
        at = button.mapTo(leaf, button.rect().center())
        # The leaf just above the button, where nothing else is drawn.
        ground = image.pixelColor(at.x(), at.y() - button.height())
        ink = QColor(pane.icon_ink())
        ratio = pal.contrast(ink.name(), ground.name())
        assert ratio >= pal.VISIBLE, f"{p.name}: {ratio:.2f}"


@pytest.mark.usefixtures("app")
def test_a_message_is_a_card_of_who_and_the_words_with_its_links() -> None:
    pane, saga, session, book, _ran = _messages_pane("ben")
    link = references.Ref("neighbours", "abbey", "St Gall")
    chronicle.message(book, saga, session, "To St Gall!", links=(link,), by="ana")

    card = pane.card_list()[-1]
    assert card.line == "Ana: To St Gall!"
    words = card.findChild(QLabel, "message-words")
    assert words is not None and "St Gall" in words.text()
    assert 'href="' in words.text()
    followed: list[references.Ref] = []
    pane.open_record = followed.append
    words.linkActivated.emit(words.text().split('href="')[1].split('"')[0])
    assert followed == [link]


@pytest.mark.usefixtures("app")
def test_a_whisper_to_you_pulses_the_strip_and_a_message_to_all_does_not(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(motion, "moving", lambda: True)
    pane, saga, session, book, _ran = _messages_pane("ben")
    pane.set_collapsed(True)

    chronicle.message(book, saga, session, "Hello all.", by="ana")
    chronicle.message(book, saga, session, "Psst.", to=("ben",), by="ana")

    assert pane.unseen == 2 and pane.pulses == 1


def _speakers(pane: ChroniclePane) -> list[str]:
    box = pane.speaking_as
    return [str(box.itemData(i)) for i in range(box.count())]


def _choose_speaker(pane: ChroniclePane, speaker: str) -> None:
    """Choose `speaker` in the pane's Speaking as, as a click does."""
    index = pane.speaking_as.findData(speaker)
    pane.speaking_as.setCurrentIndex(index)
    pane.speaking_as.activated.emit(index)


@pytest.mark.usefixtures("app")
def test_a_message_is_spoken_as_the_character_chosen_in_speaking_as() -> None:
    pane, _saga, _session, book, _ran = _messages_pane("ana")
    assert pane.speaking_as.accessibleName() == "Speaking as"
    assert _speakers(pane) == ["aelfric", ""]

    _choose_speaker(pane, "aelfric")
    _send(pane, "Hm.")

    assert chronicle.speaker_of(book.entries[-1].body) == "Aelfric"
    card = pane.card_list()[-1]
    assert card.line == "Aelfric (Ana): Hm."
    named = card.findChild(QLabel, "speaker")
    assert named is not None and "Aelfric" in named.text()


@pytest.mark.usefixtures("app")
def test_out_of_character_a_message_has_no_speaker_on_its_card() -> None:
    pane, _saga, _session, book, _ran = _messages_pane("ana")
    _choose_speaker(pane, "")
    _send(pane, "Snacks?")

    assert chronicle.speaker_of(book.entries[-1].body) == ""
    assert pane.card_list()[-1].findChild(QLabel, "speaker") is None


@pytest.mark.usefixtures("app")
def test_speaking_as_follows_the_open_sheet() -> None:
    pane, *_rest = _messages_pane("ana")
    _choose_speaker(pane, "")

    pane.open_sheet("aelfric")

    assert pane.speaking_as.currentData() == "aelfric"


@pytest.mark.usefixtures("app")
def test_a_redraw_keeps_the_speaking_as_chosen_while_a_sheet_is_open() -> None:
    pane, saga, session, book, _ran = _messages_pane("ana")
    pane.open_sheet("aelfric")
    _choose_speaker(pane, "")

    pane.attach(saga, session, book, "ana")

    assert pane.speaking_as.currentData() == ""


@pytest.mark.usefixtures("app")
def test_a_line_sent_as_someone_no_longer_offered_is_out_of_character() -> None:
    pane, _saga, session, book, _ran = _messages_pane("ana")
    _choose_speaker(pane, "aelfric")
    session.castings = []

    _send(pane, "Hm.")

    assert book.entries[-1].body["words"] == "Hm."
    assert chronicle.speaker_of(book.entries[-1].body) == ""
    assert pane.speaking_as.currentData() == ""


@pytest.mark.usefixtures("app")
def test_a_speaker_no_longer_offered_falls_back_out_of_character_not_to_another() -> (
    None
):
    pane, saga, session, book, _ran = _messages_pane("ana")
    saga.characters.append(Character(id="brigit", name="Brigit", type="grog"))
    session.castings.append(Casting(player_id="ana", character_id="brigit"))
    pane.attach(saga, session, book, "ana")
    _choose_speaker(pane, "aelfric")
    session.castings = [Casting(player_id="ana", character_id="brigit")]

    _send(pane, "Hm.")

    assert pane.speaker() == ""


@pytest.mark.usefixtures("app")
def test_speaking_as_is_off_for_someone_not_at_the_session() -> None:
    pane, saga, session, book, _ran = _messages_pane("ana")

    pane.attach(saga, session, book, "carl")

    assert not pane.line.isEnabled()
    assert not pane.speaking_as.isEnabled()


@pytest.mark.usefixtures("app")
def test_speaking_as_ignores_a_sheet_not_offered() -> None:
    pane, *_rest = _messages_pane("ben")
    before = pane.speaking_as.currentData()

    pane.open_sheet("aelfric")

    assert pane.speaking_as.currentData() == before == ""


@pytest.mark.usefixtures("app")
def test_speaking_as_starts_from_the_last_choice_kept_here() -> None:
    pane, saga, session, book, _ran = _messages_pane("ana")
    _choose_speaker(pane, "")
    pane.detach()

    again = ChroniclePane(SCRIPTORUM, lambda _c: None)
    again.attach(saga, session, book, "ana")

    assert again.speaking_as.currentData() == ""


@pytest.mark.usefixtures("app")
def test_opening_a_sheet_in_the_window_speaks_as_its_character() -> None:
    virtual_tabletop.set_on(True)
    saga = _saga()
    saga.characters.append(Character(id="brigit", name="Brigit", type="grog"))
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    assert window.saga is not None
    chronicle.begin(window.saga, window.saga.sessions[0], by=HOST)
    window.redraw()
    assert window.chronicle_pane.speaker() == ""

    window.open_ref(references.Ref("characters", "brigit", "Brigit"))

    assert window.chronicle_pane.speaker() == "brigit"
    window.close()


@pytest.mark.usefixtures("app")
def test_a_storyguide_may_speak_as_any_character() -> None:
    pane, *_rest = _messages_pane(HOST)

    assert _speakers(pane) == ["", "aelfric"]


@pytest.mark.usefixtures("app")
def test_a_messages_line_breaks_show_on_its_card() -> None:
    pane, saga, session, book, _ran = _messages_pane("ben")
    chronicle.message(book, saga, session, "First,\nsecond.", by="ana")

    words = pane.card_list()[-1].findChild(QLabel, "message-words")

    assert words is not None and "First,<br>second." in words.text()
