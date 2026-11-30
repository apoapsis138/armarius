"""Keyboard focus on the desktop: Tab goes rail, chapter, Inspector, then
the window's own buttons; the control Tab lands on wears a ring in heading
ink; a form's labels are their fields' buddies."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QPushButton, QWidget
from screen_helpers import _sample_saga_with_covenant

from ars_magica_manager import storage
from ars_magica_manager.form_spec import DialogField
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.forms import FieldsDialog, mnemonic_labels
from ars_magica_manager.gui.style import focus_ring
from ars_magica_manager.gui.style.frame import CLOSE
from ars_magica_manager.gui.style.liveries import THEMES
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.gui.widgets import Codex
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.style.palettes import contrast


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _character_page(app) -> MainWindow:
    saga = _sample_saga_with_covenant()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(1366, 768)
    window.show()
    window.activateWindow()
    QTest.qWaitForWindowActive(window)
    window.show_character(saga.characters[0].id)
    app.processEvents()
    return window


def _tab(window: QWidget, back: bool = False) -> QWidget | None:
    focus = QApplication.focusWidget() or window
    QTest.keyClick(focus, Qt.Key.Key_Backtab if back else Qt.Key.Key_Tab)
    QApplication.processEvents()
    return QApplication.focusWidget()


def _round(window: QWidget) -> list[QWidget]:
    """Every stop Tab reaches, from the first until it comes round again."""
    stops: list[QWidget] = []
    for _ in range(400):
        widget = _tab(window)
        assert widget is not None
        if stops and widget is stops[0]:
            return stops
        stops.append(widget)
    raise AssertionError("Tab never came round")


def _codex(window: MainWindow) -> Codex:
    codex = getattr(window.page(), "codex", None)
    assert isinstance(codex, Codex)
    return codex


def test_a_fresh_page_starts_at_its_rail(app):
    window = _character_page(app)
    assert QApplication.focusWidget() is _codex(window).rail
    window.close()


def test_tab_goes_rail_chapter_inspector_then_chrome(app):
    window = _character_page(app)
    codex = _codex(window)
    # Round from the rail's next stop: the rail comes round last.
    stops = _round(window)
    stops = [stops[-1], *stops[:-1]]
    assert stops[0] is codex.rail

    def region(widget: QWidget) -> int:
        for place, part in enumerate((codex.side, codex.pages, codex.inspector)):
            if part is widget or part.isAncestorOf(widget):
                return place
        page = window.page()
        return 3 if page is not None and page.isAncestorOf(widget) else 4

    regions = [region(stop) for stop in stops]
    assert regions == sorted(regions), regions
    assert {0, 1, 2, 4} <= set(regions)
    # The window's own buttons come last, Close the very last.
    assert stops[-1] is window.controls.buttons[CLOSE]
    assert window.help in stops and window.settings in stops
    window.close()


def test_shift_tab_from_the_rail_goes_back_to_the_window_buttons(app):
    window = _character_page(app)
    assert QApplication.focusWidget() is _codex(window).rail
    assert _tab(window, back=True) is window.controls.buttons[CLOSE]
    assert _tab(window) is _codex(window).rail
    window.close()


def _ring() -> focus_ring.Ring | None:
    rings = [
        w
        for w in QApplication.allWidgets()
        if isinstance(w, focus_ring.Ring) and w.isVisible()
    ]
    assert len(rings) <= 1
    return rings[0] if rings else None


def test_a_control_tabbed_to_wears_a_ring_in_heading_ink(app):
    window = _character_page(app)
    stops = _round(window)
    button = next(s for s in stops if isinstance(s, QPushButton))
    while QApplication.focusWidget() is not button:
        _tab(window)
    ring = _ring()
    assert ring is not None and ring.target is button
    assert ring.colour == QColor(window.palette_["heading"])
    assert ring.geometry() == button.rect()
    window.close()


@pytest.mark.parametrize("theme", THEMES, ids=lambda t: t.name)
def test_the_ring_stands_out_from_the_page_in_every_theme(theme):
    # DESIGN.md, Colour vision: a focus ring is a mark, at least 3:1.
    p = theme.palette
    assert contrast(p["heading"], p["background"]) >= 3


def test_the_rail_rings_its_current_chapter(app):
    window = _character_page(app)
    rail = _codex(window).rail
    _tab(window, back=True)
    assert _tab(window) is rail
    ring = _ring()
    assert ring is not None and ring.target is rail
    assert ring.area().toRect() == rail.visualRect(rail.currentIndex())
    window.close()


def test_a_click_leaves_no_ring(app):
    window = _character_page(app)
    _tab(window)
    assert _ring() is not None
    QTest.mouseClick(window.help, Qt.MouseButton.LeftButton)
    app.processEvents()
    assert _ring() is None
    window.close()


def _fields() -> list[DialogField]:
    return [
        DialogField("name", "Name", "text", "Ash"),
        DialogField("notes", "Notes", "area", ""),
        DialogField("age", "Age", "int", 30),
    ]


def test_a_forms_labels_are_buddies_of_their_fields(app):
    dialog = FieldsDialog("Test", _fields(), PALETTES[0])
    dialog.show()
    QTest.qWaitForWindowActive(dialog)
    for key, (label, _shown) in dialog.rows.items():
        assert isinstance(label, QLabel)
        assert label.buddy() is dialog.inputs[key]
    # Its shortcut letter (Alt and the underlined letter) jumps there.
    age = dialog.inputs["age"]
    QTest.keyClick(dialog, Qt.Key.Key_A, Qt.KeyboardModifier.AltModifier)
    app.processEvents()
    assert QApplication.focusWidget() is age
    dialog.close()


def test_mnemonics_take_each_labels_first_free_letter():
    assert mnemonic_labels(["Name", "Notes", "Age", "Virtues & Flaws", "N"]) == [
        "&Name",
        "N&otes",
        "&Age",
        "&Virtues && Flaws",
        "N",
    ]


def test_a_form_opens_on_its_first_field_and_tabs_to_its_buttons_last(app):
    dialog = FieldsDialog("Test", _fields(), PALETTES[0])
    dialog.show()
    QTest.qWaitForWindowActive(dialog)
    app.processEvents()
    assert QApplication.focusWidget() is dialog.inputs["name"]
    # Round from the second field: the first comes round last, after Close.
    stops = _round(dialog)
    close = dialog.window_buttons.buttons[CLOSE]
    assert stops[-2:] == [close, dialog.inputs["name"]]
    assert stops.index(dialog.inputs["age"]) < stops.index(dialog.save)
    assert stops.index(dialog.save) < stops.index(close)
    assert all(
        not isinstance(s, QLineEdit) or s in dialog.inputs.values() for s in stops
    )
    dialog.close()


def test_a_form_with_no_field_to_type_in_never_opens_on_a_button(app):
    # Enter on a button would press it, not Save.
    dialog = FieldsDialog(
        "Test", [DialogField("about", "About", "info", "Words.")], PALETTES[0]
    )
    dialog.show()
    QTest.qWaitForWindowActive(dialog)
    app.processEvents()
    assert not isinstance(QApplication.focusWidget(), QPushButton)
    dialog.close()


def test_drawn_again_the_page_leaves_the_focus_on_the_bar(app):
    window = _character_page(app)
    window.help.setFocus(Qt.FocusReason.TabFocusReason)
    window.redraw()
    app.processEvents()
    assert QApplication.focusWidget() is window.help
    window.close()


def test_a_page_opened_from_the_bar_starts_at_its_rail(app):
    window = _character_page(app)
    window.help.setFocus(Qt.FocusReason.TabFocusReason)
    window.open_seasons()
    app.processEvents()
    assert QApplication.focusWidget() is _codex(window).rail
    window.close()


def test_tab_from_a_clicked_label_goes_on_to_the_next_stop(app):
    window = _character_page(app)
    stops = _round(window)
    after = stops[3]
    parent = after.parentWidget()
    assert parent is not None
    label = QLabel("<a href='x'>a link</a>", parent)
    label.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
    label.show()
    QWidget.setTabOrder(label, after)
    label.setFocus(Qt.FocusReason.MouseFocusReason)
    assert _tab(window) is after
    window.close()


def test_focus_moved_by_a_click_drops_the_ring(app):
    # Even when another filter took the press itself.
    window = _character_page(app)
    _tab(window)
    assert _ring() is not None
    window.help.setFocus(Qt.FocusReason.MouseFocusReason)
    app.processEvents()
    assert _ring() is None
    window.close()
