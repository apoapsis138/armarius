"""The Chronicle pane draws each Divine and Church form's roll on the
standard roll card: a form from each family (influence, invocation and
threat, exorcism and petition, polemic, disputatio) is rolled at a
Session, and the card read back."""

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
from tests.test_roll_card_divine import _entry, _rolls


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _card(saga: Saga, opened: Any, monkeypatch: Any, *faces: int, **more: Any):
    """The card the pane draws for `opened`'s roll (the last with a
    verdict: an invocation's secret die comes after it), and the entry."""
    entry = _entry(saga, opened, monkeypatch, *faces, **more)
    session = saga.sessions[0]
    pane = ChroniclePane(SCRIPTORUM, lambda _command: None)
    pane.attach(saga, session, chronicle.read(saga, session), HOST)
    drawn = [c for c in pane.card_list() if _texts(c, "verdict-line")]
    return drawn[-1], entry


def _texts(card: QWidget, name: str) -> list[str]:
    return [w.text() for w in card.findChildren(QLabel, name)]


def _single(card: QWidget, entry: chronicle.Entry) -> roll_record.Roll:
    """The card's one roll, drawn under the form's own name."""
    [roll] = _rolls(entry)
    assert _texts(card, "what") == [str(entry.body["form"])]
    assert _texts(card, "terms") == [roll_record.terms_line(roll)]
    assert _texts(card, "total") == [str(roll.total)]
    assert _texts(card, "verdict-line") == [roll.verdict]
    assert not _texts(card, "roll-heading")
    return roll


@pytest.mark.usefixtures("app")
def test_holy_influence_is_drawn_with_its_trait(monkeypatch: Any):
    card, entry = _card(forms._priest_saga(), forms._holy_influence, monkeypatch, 7)
    _single(card, entry)


@pytest.mark.usefixtures("app")
def test_an_invocation_is_drawn_heard_or_not(monkeypatch: Any):
    card, entry = _card(forms._petitioner_saga(), forms._invoke, monkeypatch, 7, 1)
    roll = _single(card, entry)
    assert roll.verdict in (roll_record.HEARD, roll_record.NOT_HEARD)


@pytest.mark.usefixtures("app")
def test_an_exorcism_is_drawn_against_the_might(monkeypatch: Any):
    card, entry = _card(forms._clerk_saga(), forms._exorcism, monkeypatch, 7, might=5)
    roll = _single(card, entry)
    assert roll.verdict.endswith("the demon is exorcised")


@pytest.mark.usefixtures("app")
def test_a_petition_heads_each_argument_s_roll(monkeypatch: Any):
    card, entry = _card(forms._clerk_saga(), forms._petition_made, monkeypatch, 7, 2)
    rolls = _rolls(entry)
    assert _texts(card, "roll-heading") == [f"Leandro: {r.what}" for r in rolls]
    assert _texts(card, "verdict-line") == [r.verdict for r in rolls]


@pytest.mark.usefixtures("app")
def test_a_circulation_is_drawn_against_its_audience(monkeypatch: Any):
    card, entry = _card(forms._tribunal_saga(), forms._circulate, monkeypatch, 7)
    _single(card, entry)


@pytest.mark.usefixtures("app")
def test_a_disputatio_heads_each_exchange_and_stamina_check(monkeypatch: Any):
    card, _entry_kept = _card(
        forms._schoolmen_saga(), forms._disputatio, monkeypatch, *[5] * 8, 2, 9
    )
    headings = _texts(card, "roll-heading")
    assert headings[:2] == ["Odo: Question 1: states", "Hugh: Question 1: replies"]
    assert headings[-2:] == [
        "Odo: Stamina after the disputatio",
        "Hugh: Stamina after the disputatio",
    ]
    assert "Tied: answered" in _texts(card, "verdict-line")
    # The exchanges' own lines stay under the rolls.
    assert _texts(card, "result")
