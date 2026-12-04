"""Keyboard focus on the desktop: Tab goes rail, chapter, Inspector, then
the window's own buttons; the control Tab lands on wears a ring in heading
ink; a form's labels are their fields' buddies."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, QRect, Qt
from PySide6.QtGui import QColor, QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QWidget,
)
from sagas import _sample_saga_with_covenant

from ars_magica_manager import familiars as fam
from ars_magica_manager import storage
from ars_magica_manager.commands import FormCard
from ars_magica_manager.form_spec import DialogField
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.forms import CardsDialog, FieldsDialog, mnemonic_labels
from ars_magica_manager.gui.sheet_header import CharacteristicCard
from ars_magica_manager.gui.style import focus_ring
from ars_magica_manager.gui.style.frame import CLOSE
from ars_magica_manager.gui.style.liveries import THEMES
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.gui.widgets import ClickableCard, Codex, NewCard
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
    # The page's header comes before the top bar.
    assert 3 in regions
    # The top bar: Find, the eye, Help, the gear, then the trail's crumbs.
    bar = [
        window.find_button,
        window.view_button.part,
        window.help,
        window.settings,
    ]
    crumbs = [window.crumbs.itemAt(i).widget() for i in range(window.crumbs.count())]
    bar += [c for c in crumbs if c in stops]
    assert len(bar) > 4
    assert [stops.index(s) for s in bar] == sorted(stops.index(s) for s in bar)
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


def test_forgetting_the_keyboard_takes_the_ring_away_until_a_key_is_pressed(app):
    window = _character_page(app)
    button = next(s for s in _round(window) if isinstance(s, QPushButton))
    while QApplication.focusWidget() is not button:
        _tab(window)
    assert _ring() is not None
    focus_ring.forget_keyboard()
    assert _ring() is None
    # Focus moving without a key pressed brings no ring back.
    _codex(window).rail.setFocus()
    app.processEvents()
    assert _ring() is None
    window.close()


@pytest.mark.parametrize("theme", THEMES, ids=lambda t: t.name)
def test_the_ring_stands_out_from_the_page_in_every_theme(theme):
    # DESIGN.md, Colour vision: a focus ring is a mark, at least 3:1.
    for p in theme.palettes:
        assert contrast(p["heading"], p["background"]) >= 3, p.name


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


def test_shortcut_letters_go_only_to_the_rows_shown(app):
    # A hidden row takes no letter from a shown one, and gets its own once
    # it shows.
    fields = [
        DialogField("kind", "Kind", "check", False),
        DialogField("keeper", "Keeper", "text", "", show_if=lambda v: v["kind"]),
        DialogField("kept", "Kept", "text", ""),
    ]
    dialog = FieldsDialog("Test", fields, PALETTES[0])
    dialog.show()
    QTest.qWaitForWindowActive(dialog)
    label = {key: row[0] for key, row in dialog.rows.items()}
    assert label["kept"].text() == "K&ept"
    assert "&" not in label["keeper"].text()
    dialog.inputs["kind"].setChecked(True)  # pyright: ignore[reportAttributeAccessIssue]
    app.processEvents()
    assert label["keeper"].text() == "K&eeper"
    assert label["kept"].text() == "Ke&pt"
    dialog.inputs["kind"].setChecked(False)  # pyright: ignore[reportAttributeAccessIssue]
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


def _show(window: MainWindow, kind: str) -> None:
    saga = window.saga
    assert saga is not None
    if kind == "person":
        window.show_character(saga.characters[0].id)
    elif kind == "covenant":
        window.open_covenant(saga.covenants[0].id)
    elif kind == "laboratory":
        window.open_laboratory(saga.laboratories[0].id)
    else:
        window.open_familiar(saga.familiars[0].id)
    QApplication.processEvents()


def _a_card(window: MainWindow) -> ClickableCard:
    """The last card in the first chapter that shows one, that chapter
    open: the one likeliest to be below the fold."""
    codex = _codex(window)
    for name in codex.chapters():
        codex.open_chapter(name)
        QApplication.processEvents()
        shown = codex.pages.currentWidget()
        cards = [c for c in shown.findChildren(ClickableCard) if c.isVisible()]
        if cards:
            return cards[-1]
    raise AssertionError("no chapter shows a card")


@pytest.mark.parametrize("kind", ["covenant", "person", "laboratory", "familiar"])
def test_tab_reaches_a_card_which_wears_the_ring_and_enter_or_space_open_it(app, kind):
    saga = _sample_saga_with_covenant()
    fam.bind_familiar(
        saga, next(c for c in saga.characters if c.type == "magus"), "Nox"
    )
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(1366, 768)
    window.show()
    window.activateWindow()
    QTest.qWaitForWindowActive(window)
    window.load(saga)
    _show(window, kind)
    card = _a_card(window)
    assert card.focusPolicy() == Qt.FocusPolicy.StrongFocus
    opened: list[str] = []
    card.clicked = lambda: opened.append("open")
    for _ in range(400):
        if _tab(window) is card:
            break
    else:
        raise AssertionError("Tab never reached the card")
    ring = _ring()
    assert ring is not None and ring.target is card
    # Tab brings a card below the fold into view.
    area = card.parentWidget()
    while area is not None and not isinstance(area, QScrollArea):
        area = area.parentWidget()
    assert area is not None
    viewport = area.viewport()
    top = card.mapTo(viewport, card.rect().topLeft())
    shown = viewport.rect().intersected(card.rect().translated(top))
    assert shown.height() == min(card.height(), viewport.height())
    for key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
        QTest.keyClick(card, key)
    assert opened == ["open"] * 3
    window.close()


def test_shift_tab_back_into_a_chapter_scrolls_its_last_stop_into_view(app):
    # From the Inspector, outside the chapter's scroll box, which scrolls
    # only to a stop Tab moves to from inside it.
    saga = _sample_saga_with_covenant()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(1366, 420)
    window.show()
    window.activateWindow()
    QTest.qWaitForWindowActive(window)
    window.load(saga)
    _show(window, "covenant")
    codex = _codex(window)
    area = codex.pages.currentWidget()
    assert isinstance(area, QScrollArea)
    stops = _round(window)
    inside = [s for s in stops if area.isAncestorOf(s)]
    last = inside[-1]
    after = stops[stops.index(last) + 1]
    after.setFocus(Qt.FocusReason.TabFocusReason)
    area.verticalScrollBar().setValue(0)
    QApplication.processEvents()

    def shown() -> int:
        # Asked each time: the box may change its viewport as it redraws.
        viewport = area.viewport()
        top = last.mapTo(viewport, last.rect().topLeft())
        return viewport.rect().intersected(last.rect().translated(top)).height()

    assert shown() == 0, "the chapter's last stop should start out of view"
    assert _tab(window, back=True) is last
    assert shown() == min(last.height(), area.viewport().height())
    window.close()


def _focused(card: ClickableCard) -> ClickableCard:
    card.show()
    card.activateWindow()
    QTest.qWaitForWindowActive(card)
    card.setFocus(Qt.FocusReason.TabFocusReason)
    QApplication.processEvents()
    assert card.hasFocus()
    return card


def test_holding_enter_on_a_card_clicks_it_once(app):
    card = _focused(ClickableCard(PALETTES[0]))
    opened: list[str] = []
    card.clicked = lambda: opened.append("open")
    QTest.keyPress(card, Qt.Key.Key_Space)
    QApplication.sendEvent(
        card,
        QKeyEvent(
            QEvent.Type.KeyPress,
            Qt.Key.Key_Space,
            Qt.KeyboardModifier.NoModifier,
            " ",
            True,
        ),
    )
    assert opened == ["open"]
    card.close()


def test_a_new_record_card_is_a_tab_stop_opened_by_enter_or_space(app):
    opened: list[str] = []
    card = NewCard("New Magus", "add", PALETTES[0], lambda: opened.append("new"))
    assert card.focusPolicy() == Qt.FocusPolicy.StrongFocus
    card.show()
    card.activateWindow()
    QTest.qWaitForWindowActive(card)
    card.setFocus(Qt.FocusReason.TabFocusReason)
    QApplication.processEvents()
    for key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
        QTest.keyClick(card, key)
    assert opened == ["new"] * 3
    card.close()


@pytest.mark.parametrize("make", ["card", "new"])
def test_a_cards_ring_is_drawn_outside_its_edge_so_a_chosen_card_shows_both(app, make):
    p = PALETTES[0]
    focus_ring.ring_application(app, p)
    page = QWidget()
    page.resize(400, 300)
    # A card in a box with no margin, as card_grid lays them: the ring is
    # not cut off by the box's edge.
    box = QWidget(page)
    box.setGeometry(40, 40, 300, 200)
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    card: QWidget
    if make == "card":
        card = ClickableCard(p)
        card.set_chosen(True)
    else:
        card = NewCard("New Magus", "add", p, lambda: None)
    row.addWidget(card)
    page.show()
    page.activateWindow()
    QTest.qWaitForWindowActive(page)
    card.setFocus(Qt.FocusReason.TabFocusReason)
    QTest.keyClick(card, Qt.Key.Key_Shift)
    QApplication.processEvents()
    ring = _ring()
    assert ring is not None and ring.target is card
    assert not box.isAncestorOf(ring)
    edge = focus_ring.OUTSET + focus_ring.WIDTH

    def on_page(widget: QWidget, rect: QRect) -> QRect:
        return rect.translated(widget.mapTo(page, QPoint(0, 0)))

    def ringed() -> QRect:
        return on_page(ring, ring.area().toRect())

    assert ringed() == on_page(card, card.rect()).adjusted(-edge, -edge, edge, edge)
    # It follows the card as the page lays it out again.
    box.move(60, 50)
    QApplication.processEvents()
    assert ringed() == on_page(card, card.rect()).adjusted(-edge, -edge, edge, edge)
    page.close()


def _cards_dialog() -> CardsDialog:
    cards = [
        FormCard(f"k{n}", f"Card {n}", "About it.", "", "Detail.") for n in range(3)
    ]
    fields = [DialogField(card.key, card.title, "check", True) for card in cards]
    dialog = CardsDialog("Test", fields, cards, "Lead.", PALETTES[0])
    dialog.show()
    QTest.qWaitForWindowActive(dialog)
    QApplication.processEvents()
    return dialog


def test_a_cards_dialog_opens_off_its_cards_so_enter_saves(app):
    # Enter on a card would choose it, not press Save; on a card's switch,
    # which passes Enter on, it reaches Save.
    dialog = _cards_dialog()
    assert not isinstance(QApplication.focusWidget(), ClickableCard | QPushButton)
    QTest.keyClick(QApplication.focusWidget() or dialog, Qt.Key.Key_Return)
    app.processEvents()
    assert dialog.result() == QDialog.DialogCode.Accepted


def test_a_click_on_a_cards_dialog_card_leaves_enter_to_save(app):
    # A card takes the focus from Tab only: after a click it is chosen,
    # and Enter still presses Save rather than choosing it again.
    dialog = _cards_dialog()
    card = dialog.cards["Card 1"]
    QTest.mouseClick(card, Qt.MouseButton.LeftButton)
    app.processEvents()
    assert dialog.chosen == "Card 1"
    assert QApplication.focusWidget() is not card
    QTest.keyClick(QApplication.focusWidget() or dialog, Qt.Key.Key_Return)
    app.processEvents()
    assert dialog.result() == QDialog.DialogCode.Accepted


def test_a_click_takes_the_focus_off_a_card_tab_reached(app):
    # Else Enter would go to the tabbed card and undo the click's choice.
    dialog = _cards_dialog()
    first, second = dialog.cards["Card 0"], dialog.cards["Card 1"]
    first.setFocus(Qt.FocusReason.TabFocusReason)
    app.processEvents()
    QTest.mouseClick(second, Qt.MouseButton.LeftButton)
    app.processEvents()
    QTest.keyClick(QApplication.focusWidget() or dialog, Qt.Key.Key_Return)
    app.processEvents()
    assert dialog.chosen == "Card 1"
    assert dialog.result() == QDialog.DialogCode.Accepted


def test_a_cards_dialog_tabs_through_its_cards_not_the_box_round_them(app):
    dialog = _cards_dialog()
    stops = _round(dialog)
    boxes = [s for s in stops if isinstance(s, QScrollArea)]
    assert not any(b.isAncestorOf(c) for b in boxes for c in dialog.cards.values())
    assert sum(isinstance(s, ClickableCard) for s in stops) == 3
    dialog.close()


def test_enter_on_a_characteristic_card_no_one_may_edit_does_what_a_click_does(app):
    card = _focused(CharacteristicCard(PALETTES[0], 2, QLabel("+2"), None))
    assert card.focusPolicy() == Qt.FocusPolicy.StrongFocus
    opened: list[str] = []
    card.clicked = lambda: opened.append("open")
    QTest.keyClick(card, Qt.Key.Key_Return)
    QTest.keyClick(card, Qt.Key.Key_Space)
    assert opened == ["open", "open"]
    card.close()


def test_focus_moved_by_a_click_drops_the_ring(app):
    # Even when another filter took the press itself.
    window = _character_page(app)
    _tab(window)
    assert _ring() is not None
    window.help.setFocus(Qt.FocusReason.MouseFocusReason)
    app.processEvents()
    assert _ring() is None
    window.close()
