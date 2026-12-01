"""A card's facts are one-line label–value pairs that wrap whole: a
label never ends a line with its value on the next (gui/figures.py's
card_facts in the widget tree's FlowLayout)."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import QApplication
from support import everything_saga

from ars_magica_manager import storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.figures import FactPair, card_facts
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.gui.widgets import Card
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.references import Fact


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    assert isinstance(application, QApplication)
    return application


def _settle() -> None:
    for _ in range(6):
        QApplication.processEvents()


def _first_line(pair: FactPair, width: int) -> str:
    """The words on the first line of `pair` set `width` pixels wide."""
    document = QTextDocument()
    document.setDefaultFont(pair.font())
    document.setDocumentMargin(0)
    document.setHtml(pair.text())
    document.setTextWidth(width)
    assert document.size().width() > 0  # lays the text out
    block = document.begin()
    layout = block.layout()
    assert layout.lineCount() > 0
    line = layout.lineAt(0)
    words = block.text()[line.textStart() : line.textStart() + line.textLength()]
    return words.replace("\xa0", " ")


@pytest.mark.usefixtures("app")
def test_cards_facts_never_split_a_label_from_its_value_at_1366x768() -> None:
    saga = everything_saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(1366, 768)
    window.show()
    window.open_saga(saga.id)
    page = window.page()
    assert page is not None
    pairs: list[FactPair] = []
    for chapter in ("The Covenants", "The Region"):
        page.codex.open_chapter(chapter)  # type: ignore[attr-defined]
        _settle()
        shown = [w for w in page.findChildren(FactPair) if w.isVisible()]
        assert shown, chapter
        pairs += shown
    for pair in pairs:
        card = pair.parentWidget()
        while card is not None and not isinstance(card, Card):
            card = card.parentWidget()
        assert card is not None, pair.text()
        inside = card.contentsRect()
        where = pair.mapTo(card, pair.rect().topLeft())
        label = pair.fact_label
        assert where.x() + pair.width() <= inside.right() + 1, label
        one_line = pair.fontMetrics().lineSpacing() * 1.6
        if pair.sizeHint().width() <= pair.width():
            assert pair.height() < one_line, label
        assert _first_line(pair, pair.width()).startswith(label)
        assert len(_first_line(pair, pair.width())) > len(label) + 1, label
    window.close()


@pytest.mark.usefixtures("app")
def test_the_saga_pages_seasons_and_content_cards_use_fact_pairs() -> None:
    saga = everything_saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(1366, 768)
    window.show()
    window.open_saga(saga.id)
    page = window.page()
    assert page is not None
    for chapter, card in (("Seasons", "seasons"), ("Saga Settings", "content")):
        page.codex.open_chapter(chapter)  # type: ignore[attr-defined]
        _settle()
        pairs = getattr(page, card).findChildren(FactPair)
        assert pairs, chapter
    window.close()


@pytest.mark.usefixtures("app")
def test_a_long_value_wraps_after_its_first_word_beside_the_label() -> None:
    box = card_facts(
        [Fact("Found at", "The Black Forest, beyond the old Roman road to Mainz")],
        PALETTES[0],
    )
    pair = box.findChild(FactPair)
    assert pair is not None
    box.resize(160, 400)
    box.show()
    _settle()
    assert pair.width() <= 160
    first = _first_line(pair, 160)
    assert first.startswith("Found at") and "The" in first
    box.close()


@pytest.mark.usefixtures("app")
def test_a_pair_asks_for_its_one_line_width_in_its_new_font() -> None:
    pair = FactPair(Fact("Aura", "Magic 5"), PALETTES[0])
    before = pair.sizeHint().width()
    larger = pair.font()
    larger.setPointSizeF(larger.pointSizeF() * 2)
    pair.setFont(larger)
    assert pair.sizeHint().width() > before * 1.5


@pytest.mark.usefixtures("app")
def test_a_pair_asks_for_its_one_line_width_with_its_new_words() -> None:
    pair = FactPair(Fact("Aura", "Magic 5"), PALETTES[0])
    before = pair.sizeHint().width()
    pair.setText(pair.text() + " and a long run of further words besides")
    assert pair.sizeHint().width() > before * 1.5


@pytest.mark.usefixtures("app")
def test_a_missing_value_is_a_dim_dash() -> None:
    box = card_facts([Fact("Aura", "")], PALETTES[0])
    pair = box.findChild(FactPair)
    assert pair is not None
    assert "—" in pair.text() and PALETTES[0]["dim"] in pair.text()


@pytest.mark.usefixtures("app")
def test_a_value_of_several_lines_keeps_its_line_breaks() -> None:
    box = card_facts([Fact("Concerns", "A <rival>\nA debt")], PALETTES[0])
    pair = box.findChild(FactPair)
    assert pair is not None
    assert "A &lt;rival&gt;<br>A debt" in pair.text()
