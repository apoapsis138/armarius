"""The Inspector with nothing chosen: every kind of desktop page with an
Inspector opens with a short summary of its record there, never a stock
line (page_summary.py)."""

from __future__ import annotations

import inspect
import os
import re
from collections.abc import Callable, Iterator

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import QApplication
from support import everything_saga

from ars_magica_manager import page_summary, storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.widgets import Codex
from ars_magica_manager.gui.window import SAGA, MainWindow
from ars_magica_manager.models import Saga

#: Each kind of page with an Inspector: how to open it, and the title its
#: summary has (the record's name, or the page's own).
PAGES: dict[str, tuple[Callable[[MainWindow, Saga], None], Callable[[Saga], str]]] = {
    "saga": (lambda w, _s: w.go(w._up_to(SAGA)), lambda s: s.name),
    "covenant": (
        lambda w, s: w.open_covenant(s.covenants[0].id),
        lambda s: s.covenants[0].name,
    ),
    "unassigned": (lambda w, _s: w.open_covenant(None), lambda _s: "Unassigned"),
    "character": (
        lambda w, s: w.show_character(s.characters[0].id),
        lambda s: s.characters[0].name,
    ),
    "laboratory": (
        lambda w, s: w.open_laboratory(s.laboratories[0].id),
        lambda s: s.laboratories[0].name,
    ),
    "familiar": (
        lambda w, s: w.open_familiar(s.familiars[0].id),
        lambda s: s.familiars[0].name,
    ),
    "tribunal": (
        lambda w, s: w.open_tribunal(s.tribunals[0].id),
        lambda s: s.tribunals[0].name,
    ),
    "neighbour": (
        lambda w, s: w.open_neighbour(s.neighbours[0].id),
        lambda s: s.neighbours[0].name,
    ),
    "creature": (
        lambda w, s: w.open_creature(s.creatures[0].id),
        lambda s: s.creatures[0].name,
    ),
    "store": (lambda w, _s: w.open_store("armarium"), lambda _s: "The Armarium"),
    "seasons": (lambda w, _s: w.open_seasons(), lambda _s: "Seasons"),
    "content": (lambda w, _s: w.open_content(), lambda _s: "Saga Content"),
    "worksheet": (
        lambda w, s: w.open_worksheet(s.characters[0].id),
        lambda s: s.characters[0].name,
    ),
}


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


@pytest.fixture
def window(app: QApplication) -> Iterator[MainWindow]:
    saga = everything_saga()
    storage.save_saga(saga)
    shown = MainWindow(saga_ids=[saga.id])
    shown.show()
    yield shown
    shown.close()
    shown.deleteLater()
    QApplication.processEvents()


#: The pages whose record header already gives the line under the name:
#: their summary has no line of its own.
HEADED = {
    "character",
    "familiar",
    "creature",
    "worksheet",
    "laboratory",
    "covenant",
    "unassigned",
    "tribunal",
    "content",
}


def test_every_page_gives_its_codex_a_summary() -> None:
    """No stand-in summary for a page that gives none."""
    assert not hasattr(page_summary, "NOTHING")
    summary = inspect.signature(Codex).parameters["summary"]
    assert summary.default is inspect.Parameter.empty


@pytest.mark.parametrize("kind", list(PAGES))
def test_the_idle_inspector_summarises_the_page(window: MainWindow, kind: str) -> None:
    open_page, title = PAGES[kind]
    assert window.saga is not None
    open_page(window, window.saga)
    page = window.page()
    assert page is not None
    codices = page.findChildren(Codex)
    assert codices, f"{kind}: a page with an Inspector"
    inspector = codices[0].inspector
    assert inspector.title.text() == title(window.saga)
    # A line under the name, unless the page's header gives it just above.
    assert bool(inspector.subtitle.text()) == (kind not in HEADED)
    # At least one fact ("Label: value") as the reader sees it, then the
    # hint to choose something.
    document = QTextDocument()
    document.setHtml(inspector.body.text())
    lines = [line for line in document.toPlainText().splitlines() if line.strip()]
    assert lines[-1] == page_summary.HINT, lines
    assert any(re.fullmatch(r"[^:]+: \S.*", line) for line in lines[:-1]), lines
