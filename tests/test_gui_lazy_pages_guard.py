"""Opening each kind of record page builds exactly one chapter, the one
on show, so building every chapter at once can't creep back as chapters
are added (Codex.add, a builder per chapter)."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QWidget
from support import everything_saga

from ars_magica_manager import storage
from ars_magica_manager.gui.widgets import Codex
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Saga

#: Each kind of record page on a Codex, and how to open it. The saga's
#: own page is not a record's (out of scope).
PAGES: dict[str, Callable[[MainWindow, Saga], None]] = {
    "covenant": lambda w, s: w.open_covenant(s.covenants[0].id),
    "character": lambda w, s: w.show_character(s.characters[0].id),
    "laboratory": lambda w, s: w.open_laboratory(s.laboratories[0].id),
    "familiar": lambda w, s: w.open_familiar(s.familiars[0].id),
    "tribunal": lambda w, s: w.open_tribunal(s.tribunals[0].id),
    "neighbour": lambda w, s: w.open_neighbour(s.neighbours[0].id),
    "creature": lambda w, s: w.open_creature(s.creatures[0].id),
    "store": lambda w, _s: w.open_store("armarium"),
    "seasons": lambda w, _s: w.open_seasons(),
    "content": lambda w, _s: w.open_content(),
    "worksheet": lambda w, s: w.open_worksheet(s.characters[0].id),
}


@pytest.fixture(scope="module")
def app() -> QApplication:
    found = QApplication.instance()
    return found if isinstance(found, QApplication) else QApplication([])


@pytest.fixture
def built(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> Iterator[dict[int, list[str]]]:
    """The chapters each Codex has built, by the Codex's id: a chapter
    handed over built counts at once, one handed over as a builder when
    it builds."""
    seen: dict[int, list[str]] = {}
    real = Codex.add

    def counting(
        codex: Codex,
        name: str,
        icon: str | QIcon,
        page: QWidget | Callable[[], QWidget],
        part: str = "",
    ) -> None:
        mine = seen.setdefault(id(codex), [])
        if isinstance(page, QWidget):
            before = codex.rail.count()
            real(codex, name, icon, page, part)
            if codex.rail.count() > before:
                mine.append(name)
            return
        build = page

        def counted() -> QWidget:
            mine.append(name)
            return build()

        real(codex, name, icon, counted, part)

    monkeypatch.setattr(Codex, "add", counting)
    yield seen


@pytest.mark.parametrize("kind", list(PAGES))
def test_opening_a_record_page_builds_only_the_chapter_on_show(
    built: dict[int, list[str]], kind: str
) -> None:
    saga = everything_saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.load(saga)
    PAGES[kind](window, saga)
    codex = getattr(window.page(), "codex", None)
    assert isinstance(codex, Codex), kind
    on_show = codex.chapters()[codex.rail.currentRow()]
    assert built[id(codex)] == [on_show], kind
