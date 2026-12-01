"""The last page polish: a drop cap only on text long enough for one,
Seasons Ahead across the page, Characteristic cards at the heading size,
readable spine titles, italic hints and the timeline's wider seasons."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QGridLayout, QLabel, QWidget
from screen_helpers import _sample_saga_with_covenant

from ars_magica_manager import ahead
from ars_magica_manager.commands import Command
from ars_magica_manager.gui import pictures, timeline
from ars_magica_manager.gui.ahead import ahead_section
from ars_magica_manager.gui.figures import DROP_CAP_LENGTH, BookSpine, prose, trait_list
from ars_magica_manager.gui.sheet_header import CharacteristicCards
from ars_magica_manager.gui.style import tokens
from ars_magica_manager.gui.style.sheet import style_sheet
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.gui.widgets import serif
from ars_magica_manager.models import Characteristics

P = PALETTES[0]


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    assert isinstance(application, QApplication)
    return application


@pytest.mark.usefixtures("app")
def test_short_text_has_no_drop_cap_and_long_text_has_one() -> None:
    assert DROP_CAP_LENGTH == 120
    short = prose("A nice place", P)
    assert isinstance(short, QLabel) and short.text().startswith("A nice")
    long_ = prose("A" + " nice place by the river" * 6, P)
    assert not isinstance(long_, QLabel)
    assert long_.findChildren(QLabel)[0].text() == "A"


@pytest.mark.usefixtures("app")
def test_seasons_ahead_drops_empty_season_columns_at_either_end() -> None:
    saga = _sample_saga_with_covenant()
    # Only the yearly step is ahead, in Winter: Spring to Autumn stay empty.
    seasons = {season for _year, season, _entries in ahead.by_season(ahead.shown(saga))}
    assert seasons == {"Winter"}

    def ignore(_command: Command) -> None:
        pass

    section = ahead_section(saga, P, ignore, lambda *_args: None)
    box = section.findChild(QWidget, "calendar")
    assert box is not None
    calendar = box.layout()
    assert isinstance(calendar, QGridLayout)
    columns = {
        column
        for row in range(calendar.rowCount())
        for column in range(calendar.columnCount())
        if calendar.itemAtPosition(row, column) is not None
    }
    assert columns == {0}
    assert calendar.columnCount() == 1


@pytest.mark.usefixtures("app")
def test_characteristic_cards_show_their_score_at_the_heading_size() -> None:
    cards = CharacteristicCards(Characteristics(), P, None, 4, lambda *_a: None)
    for card in cards.cards.values():
        assert card.number.font().pointSizeF() == tokens.HEADING.size


@pytest.mark.usefixtures("app")
def test_a_spine_title_is_at_the_label_size_at_least() -> None:
    assert BookSpine.TITLE_SIZE == tokens.LABEL


def test_a_tooltip_hint_is_italic_and_small_data_text_stays_upright(
    app: QApplication,
) -> None:
    tooltip = style_sheet(P, "EB Garamond").split("QToolTip {", 1)[1].split("}", 1)[0]
    assert "font-style: italic;" in tooltip
    # Dice lines, PINs and XP figures share the hint size but aren't hints.
    assert not serif(tokens.HINT).italic()


@pytest.mark.usefixtures("app")
def test_running_text_is_at_the_value_size_not_the_label_size() -> None:
    box = trait_list([], P)
    (note,) = [
        label for label in box.findChildren(QLabel) if label.text() == "None recorded."
    ]
    assert note.font().pointSizeF() == tokens.VALUE.size


def test_the_timeline_season_cell_is_104_pixels_wide() -> None:
    assert timeline.CELL_WIDTH == 104
