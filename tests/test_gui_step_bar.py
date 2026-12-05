"""The Meeting page's step bar: the step in hand over the page, Hold (which
with nothing chosen holds it, and with no meeting open calls the roll)
and Abandon; each step's form opening with one line and What happens for
the rest; and the case in hand in the inspector, in a line."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QPushButton,
    QScrollArea,
    QWidget,
)
from support import everything_saga

from ars_magica_manager import meeting, seat, vote_fixes
from ars_magica_manager.commands import Confirm, Form
from ars_magica_manager.gui.forms import FieldsDialog
from ars_magica_manager.gui.style.sheet import style_sheet
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.gui.tribunal import TribunalPage
from ars_magica_manager.gui.widgets import table_view
from ars_magica_manager.markup import plain
from ars_magica_manager.models import Saga, Tribunal
from ars_magica_manager.style import fonts
from ars_magica_manager.tables import Table


@pytest.fixture(scope="module")
def app() -> object:
    return QApplication.instance() or QApplication([])


def _rhine() -> tuple[Saga, Tribunal]:
    saga = everything_saga()
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    rhine.meeting = None
    return saga, rhine


def _chapter(saga: Saga, tribunal: Tribunal, asked: list[object]) -> QWidget:
    page = TribunalPage(saga, tribunal, PALETTES[0], asked.append)
    return page.codex.chapter(page.chapters().index("Meeting"))


def _button(chapter: QWidget, words: str) -> QPushButton | None:
    return next(
        (b for b in chapter.findChildren(QPushButton) if b.text().strip() == words),
        None,
    )


def _save(form: object) -> object:
    assert isinstance(form, Form)
    return form.apply({f.key: f.value for f in form.fields() if f.kind != "info"})


def test_hold_and_abandon_sit_over_the_page_and_act_on_the_step_in_hand(app) -> None:
    saga, rhine = _rhine()
    asked: list[object] = []
    chapter = _chapter(saga, rhine, asked)
    hold = _button(chapter, "Hold")
    assert hold is not None and hold.isEnabled()
    # Over the page: not in the part that scrolls away.
    scrolled = chapter.findChild(QScrollArea)
    assert scrolled is not None and not scrolled.isAncestorOf(hold)
    # No meeting yet: nothing to abandon, and Hold calls the roll.
    assert _button(chapter, "Abandon") is None
    hold.click()
    roll = asked.pop()
    assert isinstance(roll, Form) and roll.title.startswith("Hold Tribunal:")
    _save(roll)
    assert rhine.meeting is not None
    # Open, Hold holds the step in hand and Abandon gives the meeting up.
    chapter = _chapter(saga, rhine, asked)
    in_hand = meeting.current(rhine, rhine.meeting)
    hold = _button(chapter, "Hold")
    assert hold is not None
    hold.click()
    form = asked.pop()
    assert isinstance(form, Form) and in_hand.title in form.title
    scrolled = chapter.findChild(QScrollArea)
    assert scrolled is not None
    bar = " ".join(
        plain(label.text())
        for label in chapter.findChildren(QLabel)
        if not scrolled.isAncestorOf(label)
    )
    assert meeting.step_bar(saga, rhine).words in bar
    abandon = _button(chapter, "Abandon")
    assert abandon is not None and not scrolled.isAncestorOf(abandon)
    abandon.click()
    confirm = asked.pop()
    assert isinstance(confirm, Confirm)
    confirm.apply()
    assert rhine.meeting is None


def test_hold_reads_as_the_main_button_in_the_heading_ink(app) -> None:
    saga, rhine = _rhine()
    _save(meeting.hold(saga, rhine))
    chapter = _chapter(saga, rhine, [])
    p = PALETTES[0]
    chapter.setStyleSheet(style_sheet(p, fonts.SERIF))
    hold, abandon = _button(chapter, "Hold"), _button(chapter, "Abandon")
    assert hold is not None and abandon is not None
    for button in (hold, abandon):
        button.ensurePolished()
    ink = QPalette.ColorRole.ButtonText
    assert hold.palette().color(ink) == QColor(p["heading"])
    assert abandon.palette().color(ink) == QColor(p["label"])


def test_a_read_only_seat_gets_no_hold_or_abandon(
    app, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(seat, "read_only", lambda _part="": True)
    saga, rhine = _rhine()
    _save(meeting.hold(saga, rhine))
    chapter = _chapter(saga, rhine, [])
    for words in ("Hold", "Abandon"):
        button = _button(chapter, words)
        assert button is None or button.isHidden(), words


def test_the_order_of_business_holds_only_the_step_chosen_in_it(app) -> None:
    saga, rhine = _rhine()
    asked: list[object] = []
    chapter = _chapter(saga, rhine, asked)
    again = _button(chapter, "Hold step")
    assert again is not None and not again.isEnabled()


def test_what_happens_shows_the_rest_of_a_step_s_form(app) -> None:
    saga, rhine = _rhine()
    roll = meeting.hold(saga, rhine)
    assert isinstance(roll, Form)
    dialog = FieldsDialog(roll.title, roll.fields(), PALETTES[0])
    rest = [key for key in dialog.rows if key.startswith("_guide_")]
    assert rest

    def shown() -> list[bool]:
        return [not dialog.rows[key][1].isHidden() for key in rest]

    assert not dialog.rows["_where"][1].isHidden()
    assert not any(shown())
    toggle = dialog.inputs[meeting.WHAT_HAPPENS]
    button = toggle.findChild(QPushButton)
    assert button is not None and button.text() == "What happens"
    button.click()
    assert all(shown())
    button.click()
    assert not any(shown())
    dialog.close()


def _alignment(table: Table, row: int, column: int) -> object:
    model = table_view(table, PALETTES[0], lambda _key: None).model()
    return model.index(row, column).data(Qt.ItemDataRole.TextAlignmentRole)


def test_a_tally_row_s_numbers_sit_under_their_columns(app) -> None:
    table = Table(["Covenant", "Votes"], [["Fengheld", "3"], ["Tally", "3"]], [0, None])
    assert (
        _alignment(table, 1, 1)
        == _alignment(table, 0, 1)
        == Qt.AlignmentFlag.AlignCenter
    )


def test_a_heading_spanning_a_column_of_numbers_still_starts_at_the_left(app) -> None:
    table = Table(["Year", "Pounds"], [["1220", ""], ["1220", "3"]], [None, 0])
    assert _alignment(table, 1, 0) == Qt.AlignmentFlag.AlignCenter
    assert _alignment(table, 0, 0) != Qt.AlignmentFlag.AlignCenter


def test_the_case_in_hand_shows_in_a_line_with_the_rest_under_what_happens(
    app,
) -> None:
    saga, rhine = _rhine()
    while meeting.case_in_hand(rhine) is None:
        _save(meeting.hold(saga, rhine))
    case = meeting.case_in_hand(rhine)
    assert case is not None
    page = TribunalPage(saga, rhine, PALETTES[0])
    page.codex.open_chapter("Meeting")
    inspector = page.codex.inspector
    assert inspector.title.text() == case.title
    # One line for the case, then what each bloc asks of it.
    asks = vote_fixes.asks_lines(saga, rhine)
    assert plain(inspector.body.text()) == "<br>".join(
        [meeting.in_hand_line(rhine), *asks]
    )
    toggle = next(
        b for b in page.findChildren(QPushButton) if b.objectName() == "what-happens"
    )
    rest = next(
        w
        for w in toggle.parentWidget().findChildren(QWidget)
        if hasattr(w, "text") and case.charge and case.charge in plain(w.text())
    )
    assert rest.isHidden()
    toggle.click()
    assert not rest.isHidden()
    # The rest reads in the inspector's own face, as the line above it.
    assert rest.font().family() == inspector.body.font().family()
    assert rest.font().pointSizeF() == inspector.body.font().pointSizeF()
