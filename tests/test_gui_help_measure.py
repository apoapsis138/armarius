"""The Help page reads as a book page: its body in EB Garamond at the
value size, about 75 characters a line, centred, with code and key names
in the data face (gui/help.py)."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication
from screen_helpers import _sample_saga_with_covenant

from ars_magica_manager import storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.help import HelpPage
from ars_magica_manager.gui.style import tokens
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.style import fonts


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    assert isinstance(application, QApplication)
    return application


def _help_at_1366x768() -> tuple[MainWindow, HelpPage]:
    saga = _sample_saga_with_covenant()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(1366, 768)
    window.show()
    window.open_help()
    page = window.page()
    assert isinstance(page, HelpPage)
    page.show_topic("keys")
    for _ in range(6):
        QApplication.processEvents()
    return window, page


def _lines(page: HelpPage) -> list[str]:
    """Each laid-out line of the page's paragraphs, as text."""
    found: list[str] = []
    block = page.page.document().begin()
    while block.isValid():
        layout = block.layout()
        for i in range(layout.lineCount()):
            line = layout.lineAt(i)
            found.append(
                block.text()[line.textStart() : line.textStart() + line.textLength()]
            )
        block = block.next()
    return found


@pytest.mark.usefixtures("app")
def test_the_help_body_is_the_book_face_about_75_characters_a_line_centred() -> None:
    window, page = _help_at_1366x768()
    font = page.page.document().defaultFont()
    assert (font.family(), font.pointSizeF()) == (fonts.SERIF, tokens.VALUE.size)
    longest = max(len(line.strip()) for line in _lines(page))
    assert 65 <= longest <= 85, longest
    margins = page.page.viewportMargins()
    assert margins.left() > 100
    assert abs(margins.left() - margins.right()) <= 1
    window.close()


@pytest.mark.usefixtures("app")
def test_the_wheel_scrolls_over_the_bands_beside_the_column() -> None:
    window, page = _help_at_1366x768()
    browser = page.page
    bar = browser.verticalScrollBar()
    assert bar.maximum() > 0
    bar.setValue(0)
    band = QPointF(10, browser.height() / 2)
    wheel = QWheelEvent(
        band,
        browser.mapToGlobal(band),
        QPoint(),
        QPoint(0, -120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(browser, wheel)
    assert bar.value() > 0
    window.close()


@pytest.mark.usefixtures("app")
def test_a_code_block_keeps_its_monospace_face() -> None:
    window, page = _help_at_1366x768()
    page.show_topic("guide-self-hosting-files")
    for _ in range(6):
        QApplication.processEvents()
    faces: set[str] = set()
    block = page.page.document().begin()
    while block.isValid():
        if block.blockFormat().nonBreakableLines() and block.text().strip():
            fragments = block.begin()
            while not fragments.atEnd():
                fragment = fragments.fragment()
                if fragment.isValid():
                    faces.add(fragment.charFormat().font().family())
                fragments += 1
        block = block.next()
    assert faces == {"monospace"}
    window.close()


@pytest.mark.usefixtures("app")
def test_code_and_key_names_are_in_the_data_face() -> None:
    window, page = _help_at_1366x768()
    faces: set[str] = set()
    block = page.page.document().begin()
    while block.isValid():
        fragments = block.begin()
        while not fragments.atEnd():
            fragment = fragments.fragment()
            if fragment.isValid() and fragment.text().strip() == "?":
                faces.add(fragment.charFormat().font().family())
            fragments += 1
        block = block.next()
    assert faces == {fonts.UI}
    window.close()
