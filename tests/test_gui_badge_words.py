"""A badge's words read on its solid fill: each badge here is drawn in a
palette whose mark and grey are a mid purple that the page colour does not
read on, so the words must take a colour that does."""

from __future__ import annotations

import os
import re

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel, QWidget
from support import everything_saga

from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.familiar import FamiliarPage
from ars_magica_manager.gui.figures import FatigueLadder
from ars_magica_manager.gui.research import research_chapter
from ars_magica_manager.gui.saga_content import SagaContentPage
from ars_magica_manager.gui.widgets import ClickableCard, tier_badge
from ars_magica_manager.models import BondPower, Breakthrough
from ars_magica_manager.style import palettes as pal

#: A fill the dark page colour stands only about 2:1 against.
FILL = "#7A3A8A"
#: A dark House palette with that fill as its mark and its grey.
P = pal.Palette(
    "Badged", dark=True, colours={**pal.TREMERE.colours, "mark": FILL, "dim": FILL}
)
#: The text floor (WCAG 2.2 AA, Success Criterion 1.4.3) and its margin.
FLOOR = 4.5 + pal.FLOOR_MARGIN


@pytest.fixture(scope="module", autouse=True)
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def test_the_page_colour_does_not_read_on_the_fill() -> None:
    """So each test below draws words that must leave the page colour."""
    assert pal.contrast(P["background"], FILL) < FLOOR


def _drawn(label: QLabel) -> tuple[str, str]:
    """The (words, fill) colours `label`'s style sheet draws it in."""
    sheet = label.styleSheet()
    words = re.search(r"(?<![-\w])color:\s*(#[0-9A-Fa-f]{6})", sheet)
    fill = re.search(r"background:\s*(#[0-9A-Fa-f]{6})", sheet)
    assert words and fill, sheet
    return words.group(1), fill.group(1)


def _reads_on_its_fill(label: QLabel) -> None:
    words, fill = _drawn(label)
    assert fill.upper() == FILL, "the fill is left as it was"
    assert pal.contrast(words, fill) >= FLOOR, (label.text(), words, fill)


def _badge(page: QWidget, words: str) -> QLabel:
    [label] = [label for label in page.findChildren(QLabel) if label.text() == words]
    return label


def test_a_free_tiers_words_read_on_its_grey() -> None:
    _reads_on_its_fill(tier_badge("Free", P["text-success"], P))


def test_a_bond_powers_level_reads_on_its_badge() -> None:
    saga = everything_saga()
    familiar = saga.familiars[0]
    familiar.bond_powers = [BondPower("b1", "Silent Wings", 10, "Perdo", "Imaginem")]
    page = FamiliarPage(saga, familiar, P, run=lambda _c: None)
    powers = page.codex.chapter(page.codex.chapters().index("Bond Powers"))
    _reads_on_its_fill(_badge(powers, "Level 10"))


def test_a_research_goals_kind_reads_on_its_badge() -> None:
    saga = everything_saga()
    goal = Breakthrough("A Breakthrough", reached=True)
    chapter = research_chapter(
        saga, saga.characters[0], P, None, lambda *_: None, only=[goal]
    )
    [card] = chapter.findChildren(ClickableCard)
    _reads_on_its_fill(_badge(card, goal.kind))


def test_the_core_books_abbreviation_reads_on_its_badge() -> None:
    page = SagaContentPage(everything_saga(), P)
    books = page.codex.chapter(page.codex.chapters().index("Books"))
    marked = [c for c in books.findChildren(ClickableCard) if c.edge == FILL]
    assert marked
    for card in marked:
        [label] = [
            label
            for label in card.findChildren(QLabel)
            if f"background:{FILL}" in label.styleSheet()
        ]
        _reads_on_its_fill(label)


def test_the_current_fatigue_steps_words_read_on_its_fill() -> None:
    ladder = FatigueLadder([("Fresh", 0, False), ("Winded", 0, True)], P)
    _reads_on_its_fill(ladder.chip("Winded"))
