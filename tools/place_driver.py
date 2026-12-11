"""The desktop's driver for a Place's recipe (place_recipes.py): it opens
the Place in a MainWindow on a saga, offscreen, and saves a picture of it.

    png = open_place(index_locorum.find(trail), saga_id, out_folder)

The screen tests run it on a fixture saga; place_shot.py runs it on a
throwaway copy of a real save (probe_kit). Sounds and motion are off
under both. A process window (a More action) is pictured on its own while
open, then closed unanswered, so nothing is saved.
"""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QScrollArea, QWidget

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
    """A section's title as its heading shows it, any count after it (in
    brackets, or after a "·") left off."""
    labels = section.findChildren(QLabel)
    words = labels[0].text() if labels else ""
    return re.split(r" \(|\s+·\s+", words, maxsplit=1)[0].strip()


class Desktop:
    """Runs a recipe's steps on a MainWindow, saving its picture to
    `picture`."""

    def __init__(self, window: w.MainWindow, picture: Path) -> None:
        self.window = window
        self.picture = picture
        #: Whether run_action has pictured a window already.
        self.pictured = False

    def _codex(self) -> Codex:
        codex = getattr(self.window.page(), "codex", None)
        if not isinstance(codex, Codex):
            raise pr.NotFound("the page on show has no tabs")
        return codex

    def open_record(self, page: str) -> None:
        saga = self.window.saga
        if saga is None:
            raise pr.NotFound("no saga is open")
        if page == w.CHARACTER:
            if not saga.characters:
                raise pr.NotFound("the saga has no characters")
            self.window.show_character(saga.characters[0].id)
        elif page == w.FAMILIAR:
            if not saga.familiars:
                raise pr.NotFound("the saga has no familiars")
            self.window.open_familiar(saga.familiars[0].id)
        else:
            raise pr.NotFound(f"the driver can't open a {page} page yet")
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
        shown: list[QDialog] = []
        told: list[str] = []

        def catch(dialog: QDialog) -> int:
            # The first window the action opens is pictured, then closed
            # unanswered, so nothing is saved.
            if not shown:
                dialog.show()
                _settle()
                shown.append(dialog)
                dialog.grab().save(str(self.picture))
                dialog.close()
            return int(QDialog.DialogCode.Rejected)

        asked, tell = self.window.ask, self.window.tell
        self.window.ask = catch
        self.window.tell = lambda title, words: told.append(f"{title}: {words}")
        try:
            self.window.run(registry.STEPS[action](page))
        finally:
            self.window.ask, self.window.tell = asked, tell
        if not shown:
            said = "; ".join(told) or "it opened no window"
            raise pr.NotFound(said)
        self.pictured = True

    def screenshot(self) -> None:
        if self.pictured:
            return  # A process window, pictured while it was open.
        _settle()
        self.window.grab().save(str(self.picture))


def picture_name(place: il.Place) -> str:
    """A file name for a Place's picture, from its Trail below the saga."""
    words = "-".join(place.trail[2:]) or place.trail[-1]
    return re.sub(r"[^a-z0-9]+", "-", words.lower()).strip("-") + ".png"


def open_place(place: il.Place, saga_id: str, out: Path) -> Path:
    """Open `place` in a window on the saga `saga_id` and save its picture
    in the folder `out`; the picture's path. Fails with
    place_recipes.RecipeFailed where a step can't find its target."""
    window = w.MainWindow(saga_ids=[saga_id])
    window.resize(*SIZE)
    window.show()
    _settle()
    picture = out / picture_name(place)
    try:
        pr.run(place, Desktop(window, picture))
    finally:
        window.close()
    return picture
