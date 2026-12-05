"""The Chronicle pane draws each casting and lab form's roll on the
standard roll card: a form from each family (casting, the lab, Certamen,
the Goetic arts) is rolled at a Session, and the card read back."""

from __future__ import annotations

import os
from typing import Any

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel, QWidget

from ars_magica_manager import chronicle, roll_record
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.chronicle_pane import ChroniclePane
from ars_magica_manager.gui.themes import SCRIPTORUM
from ars_magica_manager.models import Saga
from ars_magica_manager.viewing import HOST
from tests import test_entered_dice_forms as forms
from tests.test_roll_card_casting import _entry


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _rolls(entry: chronicle.Entry) -> list[roll_record.Roll]:
    rolls = roll_record.rolls_of(entry.body)
    assert rolls, entry.body
    return rolls


def _card(saga: Saga, opened: Any, monkeypatch: Any, *faces: int, **more: Any):
    """The card the pane draws for `opened`'s roll, and the entry."""
    entry = _entry(saga, opened, monkeypatch, *faces, **more)
    session = saga.sessions[0]
    pane = ChroniclePane(SCRIPTORUM, lambda _command: None)
    pane.attach(saga, session, chronicle.read(saga, session), HOST)
    return pane.card_list()[-1], entry


def _texts(card: QWidget, name: str) -> list[str]:
    return [w.text() for w in card.findChildren(QLabel, name)]


@pytest.mark.usefixtures("app")
def test_a_lacuna_cast_is_drawn_with_its_spell_as_the_title(monkeypatch: Any):
    card, entry = _card(
        forms._magus_saga(), forms._lacuna, monkeypatch, 7, spell="bolt"
    )
    [roll] = _rolls(entry)
    assert _texts(card, "what") == [roll_record.title(roll)]
    assert _texts(card, "terms") == [roll_record.terms_line(roll)]
    assert _texts(card, "total") == [str(roll.total)]
    assert _texts(card, "verdict-line") == [roll.verdict]
    assert not _texts(card, "roll-heading")


@pytest.mark.usefixtures("app")
def test_craft_by_magic_keeps_the_form_s_name_as_its_title(monkeypatch: Any):
    # A single check is no spell: the form's own name stays the title.
    card, entry = _card(forms._magus_saga(), forms._craft, monkeypatch, 7)
    [roll] = _rolls(entry)
    assert roll.kind == roll_record.CHECK
    assert _texts(card, "what") == [str(entry.body["form"])]
    assert _texts(card, "verdict-line") == [roll.verdict]
    assert not _texts(card, "roll-heading")


@pytest.mark.usefixtures("app")
def test_a_held_galdor_song_heads_each_hour_s_roll(monkeypatch: Any):
    card, entry = _card(
        forms._witch_saga(), forms._conjure_held, monkeypatch, 7, 7, 7, 3, *[5] * 4
    )
    song, *hours = _rolls(entry)
    # Among several rolls each has a heading: the song's names the spell
    # and its level, each hour's what it was for.
    assert _texts(card, "roll-heading") == [
        f"Einar: {roll_record.title(song)}",
        *(f"Einar: {h.what}" for h in hours),
    ]
    assert _texts(card, "verdict-line") == [song.verdict, *(h.verdict for h in hours)]


@pytest.mark.usefixtures("app")
def test_a_certamen_duel_is_one_card_with_both_sides(monkeypatch: Any):
    card, entry = _card(
        forms._duel_saga(), forms._certamen, monkeypatch, 5, 3, 4, 8, *[5] * 300
    )
    rolls = _rolls(entry)
    headings = _texts(card, "roll-heading")
    assert headings[:4] == [
        "Moratamis: Initiative",
        "Carolus: Initiative",
        "Moratamis: Round 1: attacks with Rego",
        "Carolus: Round 1: defends with Terram",
    ]
    assert len(headings) == len(rolls)
    assert "Tie: Carolus wins" in _texts(card, "verdict-line")
    # The rounds' own lines stay under the rolls.
    assert _texts(card, "result")


@pytest.mark.usefixtures("app")
def test_a_goetic_summoning_is_drawn_on_the_standard_card(monkeypatch: Any):
    card, entry = _card(forms._goetic_saga(), forms._goetic, monkeypatch, 7)
    [roll] = _rolls(entry)
    assert _texts(card, "what") == [str(entry.body["form"])]
    assert _texts(card, "terms") == [roll_record.terms_line(roll)]
    assert _texts(card, "verdict-line") == [roll.verdict]
