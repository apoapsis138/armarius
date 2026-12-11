"""The desktop's driver for a Place's recipe (place_recipes.py): it opens
the Place in a MainWindow on a saga, offscreen, and saves a picture of it.

    png = open_place(index_locorum.find(trail), saga_id, out_folder)

The screen tests run it on a fixture saga; place_shot.py runs it on a
throwaway copy of a real save (probe_kit). Sounds and motion are off
under both. A process window (a More action) is pictured on its own while
open, then closed unanswered, so nothing is saved.
"""

from __future__ import annotations

import contextlib
import re
from pathlib import Path
from unittest import mock

from PySide6.QtCore import QPoint
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication, QDialog, QScrollArea, QWidget

from ars_magica_manager import index_locorum as il
from ars_magica_manager import place_recipes as pr
from ars_magica_manager.forms.more import registry
from ars_magica_manager.gui import window as w
from ars_magica_manager.gui.editing import Section
from ars_magica_manager.gui.widgets import Codex

#: The window's size for a picture: room for the rail, a chapter and the
#: inspector.
SIZE = (1400, 900)


def _settle() -> None:
    for _ in range(8):
        QApplication.processEvents()


def section_title(section: Section) -> str:
    """A section's title, any count after it (in brackets, or after a
    "·") left off."""
    return re.split(r" \(|\s+·\s+", section.title, maxsplit=1)[0].strip()


class Desktop:
    """Runs a recipe's steps on a MainWindow, on its `record`th record of
    the page's kind, saving its picture to `picture`."""

    def __init__(self, window: w.MainWindow, picture: Path, record: int = 0) -> None:
        self.window = window
        self.picture = picture
        self.record = record
        #: The process window a More action opened, as it looked while open.
        self.held: QPixmap | None = None

    def _codex(self) -> Codex:
        codex = getattr(self.window.page(), "codex", None)
        if not isinstance(codex, Codex):
            raise pr.NotFound("the page on show has no tabs")
        return codex

    def open_record(self, page: str) -> None:
        saga = self.window.saga
        if saga is None:
            raise pr.NotFound("no saga is open")
        records = {w.CHARACTER: saga.characters, w.FAMILIAR: saga.familiars}
        if page not in records:
            raise pr.NotFound(f"the driver can't open a {page} page yet")
        if self.record >= len(records[page]):
            raise pr.NotFound(f"the saga has no {page} number {self.record + 1}")
        record_id = records[page][self.record].id
        if page == w.CHARACTER:
            self.window.show_character(record_id)
        else:
            self.window.open_familiar(record_id)
        _settle()

    def open_tab(self, title: str) -> None:
        codex = self._codex()
        chapters = codex.chapters()
        if title not in chapters:
            raise pr.NotFound(f"no tab {title!r} among {', '.join(chapters)}")
        codex.open_chapter(title)
        _settle()

    def show_section(self, title: str) -> None:
        chapter = self._codex().pages.currentWidget()
        sections = chapter.findChildren(Section) if chapter is not None else []
        titles = [section_title(s) for s in sections]
        if title not in titles:
            raise pr.NotFound(f"no section {title!r} among {', '.join(titles)}")
        found: QWidget = sections[titles.index(title)]
        parent = found.parentWidget()
        while parent is not None and not isinstance(parent, QScrollArea):
            parent = parent.parentWidget()
        inner = parent.widget() if isinstance(parent, QScrollArea) else None
        if isinstance(parent, QScrollArea) and inner is not None:
            # Its heading at the top of the view, as far as the page goes.
            top = found.mapTo(inner, QPoint(0, 0)).y()
            parent.verticalScrollBar().setValue(top)
        _settle()

    def run_action(self, action: str) -> None:
        page = self.window.menu_page()
        if page is None:
            raise pr.NotFound("no page with actions is on show")
        told: list[str] = []

        def catch(dialog: QDialog) -> int:
            # The first window the action opens is held as it looks, then
            # closed unanswered: the action ends cancelled.
            if self.held is None:
                dialog.show()
                _settle()
                self.held = dialog.grab()
                dialog.close()
            return int(QDialog.DialogCode.Rejected)

        window = self.window
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(window, "ask", catch))
            stack.enter_context(
                mock.patch.object(
                    window,
                    "tell",
                    lambda title, words: told.append(f"{title}: {words}"),
                )
            )
            # Nothing the action does is saved, nor waits on a window it
            # opens past `ask` (offscreen, nobody could answer it).
            stack.enter_context(mock.patch.object(window, "save_saga", lambda: None))
            stack.enter_context(mock.patch.object(QDialog, "exec", catch))
            window.run(registry.STEPS[action](page))
        if self.held is None:
            raise pr.NotFound("; ".join(told) or "it opened no window")

    def screenshot(self) -> None:
        _settle()
        picture = self.held if self.held is not None else self.window.grab()
        picture.save(str(self.picture))


def picture_name(place: il.Place) -> str:
    """A file name for a Place's picture, from its Trail below the saga
    and its kind (two Places may share a Trail)."""
    words = "-".join((*place.trail[2:], place.kind))
    return re.sub(r"[^a-z0-9]+", "-", words.lower()).strip("-") + ".png"


def open_place(place: il.Place, saga_id: str, out: Path) -> Path:
    """Open `place` in a window on the saga `saga_id` and save its picture
    in the folder `out`; the picture's path. Each record is tried in turn
    (a Place some records lack opens on the first that has it); fails with
    the first record's place_recipes.RecipeFailed if none has it."""
    window = w.MainWindow(saga_ids=[saga_id])
    window.resize(*SIZE)
    window.show()
    _settle()
    picture = out / picture_name(place)
    saga = window.saga
    records = max(len(saga.characters), len(saga.familiars), 1) if saga else 1
    failed: pr.RecipeFailed | None = None
    try:
        for record in range(records):
            try:
                pr.run(place, Desktop(window, picture, record))
            except pr.RecipeFailed as why:
                failed = failed or why
            else:
                return picture
    finally:
        window.close()
    assert failed is not None
    raise failed
