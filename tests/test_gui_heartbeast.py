from __future__ import annotations

import pytest
from chronicle_support import Faces
from gui_steps import answering, open_chapter, section_buttons
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QApplication,
    QComboBox,
    QLabel,
    QPushButton,
    QWidget,
)

from ars_magica_manager import (
    chronicle,
    seat,
    storage,
    table_rolls,
    traditions,
    viewing,
    virtual_tabletop,
)
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.forms import FieldsDialog
from ars_magica_manager.gui.menus import NewCard
from ars_magica_manager.gui.widgets import ClickableCard
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import (
    IN_HEARTBEAST,
    INNER_HEARTBEAST,
    Ability,
    Character,
    Characteristics,
    Covenant,
    Saga,
    Session,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import bjornaer as bj
from ars_magica_manager.rules.xp import ability_xp


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _open(*, heartbeast: int) -> tuple[MainWindow, CharacterSheet]:
    ulf = Character(id="u", name="Ulf of Bjornaer", type="magus", covenant_id="c")
    ulf.characteristics = Characteristics(stamina=4, dexterity=3)
    if heartbeast:
        ulf.virtues_flaws = [VirtueFlawInstance(bj.HEARTBEAST)]
        ulf.abilities = [Ability(bj.ABILITY, xp=ability_xp(heartbeast))]
    saga = Saga(
        id="heartbeast",
        name="S",
        characters=[ulf],
        covenants=[Covenant(id="c", saga_id="heartbeast", name="C")],
    )
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.show_character(ulf.id)
    page = window.page()
    assert isinstance(page, CharacterSheet)
    return window, page


def _sheet() -> tuple[MainWindow, CharacterSheet]:
    window, page = _open(heartbeast=4)
    [cult] = [t for t in traditions.of(page.character) if t.id == bj.CULT_TRADITION]
    open_chapter(page, cult.title)
    return window, page


@pytest.mark.parametrize(("heartbeast", "offered"), [(0, True), (4, False)])
def test_a_magus_with_a_heartbeast_is_not_offered_a_familiar(
    app: object, heartbeast: int, offered: bool
) -> None:
    _window, page = _open(heartbeast=heartbeast)
    open_chapter(page, "Description")

    words = [c.words for c in page.findChildren(NewCard)]

    assert ("Bind Familiar" in words) is offered


def _words(widget: QWidget) -> str:
    return "\n".join(label.text() for label in widget.findChildren(QLabel))


def _page(window: MainWindow) -> CharacterSheet:
    page = window.page()
    assert isinstance(page, CharacterSheet)
    return page


def test_add_heartbeast_from_the_bestiary_then_read_it_and_edit_it(
    app: object,
) -> None:
    window, page = _sheet()
    [add] = [c for c in page.findChildren(NewCard) if c.words == "Add heartbeast"]
    answering(window, {"from_book": "wolf"})

    add.on_click()

    page = _page(window)
    [card] = [c for c in page.findChildren(ClickableCard) if "Wolf" in _words(c)]
    assert "Heartbeast 4  ·  Size -1  ·  Wolf Nature +2" in _words(card)

    card.clicked()

    pane = _words(window)
    assert "Ulf's heartbeast" in pane
    assert "Characteristics in wolf shape" in pane
    assert "Casting in this shape" in pane

    answering(window, {"species": "Grey wolf"})
    section_buttons(_page(window), "Heartbeast")["Edit"].click()

    animal = _page(window).character.heartbeast
    assert animal is not None
    assert animal.species == "Grey wolf"
    assert [a.name for a in animal.attacks] == ["Teeth"]
    assert animal.soak == 4
    saved = storage.load_saga("heartbeast").characters[0].heartbeast
    assert saved == animal


def test_cancelling_add_heartbeast_keeps_no_animal(app: object) -> None:
    window, page = _sheet()
    [add] = [c for c in page.findChildren(NewCard) if c.words == "Add heartbeast"]
    answering(window, None)

    add.on_click()

    assert _page(window).character.heartbeast is None


def test_a_read_only_seat_is_offered_no_heartbeast_changes(
    app: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(seat, "read_only", lambda _part="": True)

    _window, page = _sheet()

    assert "Add heartbeast" not in [c.words for c in page.findChildren(NewCard)]


def _with_wolf() -> MainWindow:
    window, page = _sheet()
    [add] = [c for c in page.findChildren(NewCard) if c.words == "Add heartbeast"]
    answering(window, {"from_book": "wolf"})
    add.on_click()
    return window


def _named(widget: QWidget, name: str) -> list[QWidget]:
    return [w for w in widget.findChildren(QWidget) if w.accessibleName() == name]


def test_take_heartbeast_form_from_the_banner_then_return(app: object) -> None:
    window = _with_wolf()
    human = _page(window).header.cards_widget().cards["quickness"].score
    [take] = _named(_page(window), "Take Heartbeast Form")
    assert isinstance(take, QAbstractButton)

    take.click()

    page = _page(window)
    assert storage.load_saga("heartbeast").characters[0].shape == IN_HEARTBEAST
    assert _named(page, "In Wolf Shape, casting at −15")
    assert not _named(page, "Take Heartbeast Form")
    assert page.header.cards_widget().cards["quickness"].score != human

    assert "Return" not in section_buttons(page, "Heartbeast")
    [leave] = _named(page, "Leave Heartbeast Form")
    assert isinstance(leave, QAbstractButton)

    leave.click()

    page = _page(window)
    assert storage.load_saga("heartbeast").characters[0].shape == ""
    assert not _named(page, "In Wolf Shape, casting at −15")
    assert page.header.cards_widget().cards["quickness"].score == human


def _with_inner_wolf(mystery: str = bj.EPITOME) -> MainWindow:
    window = _with_wolf()
    page = _page(window)
    page.character.virtues_flaws.append(VirtueFlawInstance(mystery))
    storage.save_saga(page.saga)
    window.show_character("u")
    [cult] = [
        t for t in traditions.of(_page(window).character) if t.id == bj.CULT_TRADITION
    ]
    open_chapter(_page(window), cult.title)
    return window


def _click(window: MainWindow, name: str) -> None:
    [button] = _named(_page(window), name)
    assert isinstance(button, QAbstractButton)
    button.click()


def _banners(window: MainWindow) -> set[str]:
    return {
        name
        for name in (
            "Take Heartbeast Form",
            "Leave Heartbeast Form",
            "Take Inner Heartbeast Form",
            "Leave Inner Heartbeast Form",
        )
        if _named(_page(window), name)
    }


def _shape() -> str:
    return storage.load_saga("heartbeast").characters[0].shape


def test_the_inner_wolf_s_card_and_its_banners_take_and_leave_each_form(
    app: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(table_rolls, "dice", lambda: Faces(5))
    window = _with_inner_wolf()
    [inner] = [
        c
        for c in _page(window).findChildren(ClickableCard)
        if "Inner Wolf" in _words(c)
    ]
    assert "Mystery of the Epitome" in _words(inner)
    assert _banners(window) == {"Take Heartbeast Form"}

    _click(window, "Take Heartbeast Form")

    assert _shape() == IN_HEARTBEAST
    assert _banners(window) == {"Leave Heartbeast Form", "Take Inner Heartbeast Form"}
    assert "Return" not in section_buttons(_page(window), "Heartbeast")
    answering(window, {})

    _click(window, "Take Inner Heartbeast Form")

    assert _shape() == INNER_HEARTBEAST
    assert _named(_page(window), "In Inner Wolf Shape, casting at −15")
    assert _banners(window) == {"Take Heartbeast Form", "Leave Inner Heartbeast Form"}

    _click(window, "Take Heartbeast Form")

    assert _shape() == IN_HEARTBEAST
    answering(window, {})
    _click(window, "Take Inner Heartbeast Form")

    _click(window, "Leave Inner Heartbeast Form")

    assert _shape() == ""
    assert _banners(window) == {"Take Heartbeast Form"}


def test_a_failed_inner_roll_leaves_the_wolf_with_its_banners(
    app: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Ulf's Stamina + Heartbeast is 4 here: 4 + 2 misses 9 (HoH:MC p. 32).
    monkeypatch.setattr(table_rolls, "dice", lambda: Faces(2))
    window = _with_inner_wolf()
    _click(window, "Take Heartbeast Form")
    answering(window, {})

    _click(window, "Take Inner Heartbeast Form")

    assert _shape() == IN_HEARTBEAST
    assert _banners(window) == {"Leave Heartbeast Form", "Take Inner Heartbeast Form"}


def test_the_inner_shape_banner_returns_to_the_outer_or_to_human(
    app: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(table_rolls, "dice", lambda: Faces(5))
    window = _with_inner_wolf()
    _click(window, "Take Heartbeast Form")
    answering(window, {})
    _click(window, "Take Inner Heartbeast Form")
    [banner] = _named(_page(window), "In Inner Wolf Shape, casting at −15")
    words = {b.text().strip(): b for b in banner.findChildren(QAbstractButton)}
    assert set(words) == {"Return", "Return to Heartbeast Form"}

    words["Return to Heartbeast Form"].click()

    assert _shape() == IN_HEARTBEAST


def test_in_wolf_form_the_inventory_shows_its_teeth_and_sets_gear_aside(
    app: object,
) -> None:
    window = _with_wolf()
    open_chapter(_page(window), "Inventory")
    assert "Natural Weapons" not in _words(_page(window))
    [take] = _named(_page(window), "Take Heartbeast Form")
    assert isinstance(take, QAbstractButton)

    take.click()

    open_chapter(_page(window), "Inventory")
    words = _words(_page(window))
    assert "Natural Weapons · Wolf shape" in words
    cells = [
        view.model().index(row, 0).data()
        for view in _page(window).findChildren(QAbstractItemView)
        for row in range(view.model().rowCount())
    ]
    assert "Teeth" in cells
    assert "Personal Gear (0) · Unavailable in Wolf form" in words


def test_roll_to_change_rolls_stamina_and_heartbeast(app: object) -> None:
    virtual_tabletop.set_on(True)
    window = _with_wolf()
    saga = _page(window).saga
    saga.sessions = [Session("s1")]
    chronicle.begin(saga, saga.sessions[0], by=viewing.HOST)
    window.show_character("u")
    [cult] = [
        t for t in traditions.of(_page(window).character) if t.id == bj.CULT_TRADITION
    ]
    open_chapter(_page(window), cult.title)
    asked = answering(window, None)

    section_buttons(_page(window), "Heartbeast")["Roll to change"].click()

    [dialog] = asked
    assert isinstance(dialog, FieldsDialog)
    chosen = {}
    for key in ("characteristic", "ability"):
        box = dialog.inputs[key]
        assert isinstance(box, QComboBox)
        chosen[key] = box.currentData()
    assert chosen == {"characteristic": "Stamina", "ability": bj.ABILITY}


def test_inner_card_edit_opens_epitome_form_and_inspector_shows_inner_figures(
    app: object,
) -> None:
    window = _with_inner_wolf()
    page = _page(window)
    page.character.virtues_flaws.append(VirtueFlawInstance("vf_lame"))
    storage.save_saga(page.saga)
    window.show_character("u")
    page = _page(window)
    [cult] = [t for t in traditions.of(page.character) if t.id == bj.CULT_TRADITION]
    open_chapter(page, cult.title)

    inner_card = next(
        card
        for card in page.findChildren(ClickableCard)
        if any(lbl.text() == "Inner Wolf" for lbl in card.findChildren(QLabel))
    )
    edit_btn = next(
        btn
        for btn in inner_card.findChildren(QAbstractButton)
        if btn.text().strip() == "Edit"
    )
    answering(window, {"characteristic": "perception", "already_entered": False})
    edit_btn.click()

    page = _page(window)
    open_chapter(page, cult.title)
    inner_card = next(
        card
        for card in page.findChildren(ClickableCard)
        if any(lbl.text() == "Inner Wolf" for lbl in card.findChildren(QLabel))
    )
    card_words = " ".join(lbl.text() for lbl in inner_card.findChildren(QLabel))
    assert "Perception" in card_words
    assert "+1 human" in card_words

    inner_card.clicked()
    inspector_words = " ".join(
        lbl.text() for lbl in page.codex.inspector.findChildren(QLabel)
    )
    assert "Inner Wolf" in inspector_words
    assert "Lame" in inspector_words


def test_a_chimera_s_inner_card_edit_opens_the_chimera_form_and_names_the_chimera(
    app: object,
) -> None:
    window = _with_wolf()
    page = _page(window)
    page.character.virtues_flaws.append(VirtueFlawInstance(bj.CHIMERA))
    storage.save_saga(page.saga)
    window.show_character("u")
    page = _page(window)
    [cult] = [t for t in traditions.of(page.character) if t.id == bj.CULT_TRADITION]
    open_chapter(page, cult.title)

    def inner_card(title: str) -> ClickableCard:
        return next(
            card
            for card in _page(window).findChildren(ClickableCard)
            if any(lbl.text() == title for lbl in card.findChildren(QLabel))
        )

    edit_btn = next(
        btn
        for btn in inner_card("Inner Wolf").findChildren(QAbstractButton)
        if btn.text().strip() == "Edit"
    )
    seen: dict[str, str] = {}

    def fill_in(dialog: FieldsDialog) -> int:
        # Added creature opens the creature's form: the bear from the Bestiary.
        added = dialog.inputs["added"]
        assert isinstance(added, QWidget)
        [button] = [b for b in added.findChildren(QPushButton) if b.text() != "Clear"]
        button.click()
        strength = dialog.inputs["strength"]
        assert isinstance(strength, QComboBox)
        seen["option"] = strength.itemText(1)
        seen["label"] = dialog.rows["added_kept"][0].text().replace("&", "")
        dialog.set_value("strength", "added")
        dialog.set_value("stamina", "added")
        dialog.try_save()
        return dialog.result()

    asked = answering(window, fill_in, {"from_book": "bear"})
    edit_btn.click()

    dialog = asked[0]
    assert dialog.windowTitle() == "Inner Heartbeast: Mystery of the Chimera"
    assert asked[1].windowTitle() == "Added creature"
    assert seen == {"option": "Bear +6", "label": "Kept from the bear"}
    open_chapter(_page(window), cult.title)
    card_words = " ".join(
        lbl.text() for lbl in inner_card("Wolf-Bear Chimera").findChildren(QLabel)
    )
    assert "Mystery of the Chimera" in card_words
    assert "Size +2" in card_words


def test_mythic_feat_button_on_banner_spends_confidence_and_draws_chronicle_card(
    app: object,
) -> None:
    from ars_magica_manager.models import INNER_HEARTBEAST, InnerHeartbeast

    virtual_tabletop.set_on(True)
    window = _with_inner_wolf()
    saga = _page(window).saga
    ulf = saga.character("u")
    assert ulf is not None
    ulf.inner_heartbeast = InnerHeartbeast(
        epitome_characteristic="perception", epitome_checked=True
    )
    ulf.shape = INNER_HEARTBEAST
    ulf.background.confidence_score = 1
    ulf.background.confidence_points = 3
    saga.sessions = [Session("s1")]
    book = chronicle.begin(saga, saga.sessions[0], by=viewing.HOST)
    window.show_character("u")

    [mf_btn] = _named(_page(window), "Mythic Feat")
    assert isinstance(mf_btn, QAbstractButton)
    answering(window, {"feat": "Hear grass grow"})
    mf_btn.click()

    assert chronicle.confidence_left(book, ulf) == 2
    assert any(
        e.kind == chronicle.MYTHIC_FEAT and e.body["feat"] == "Hear grass grow"
        for e in book.entries
    )
    pane = window.chronicle_pane
    assert pane is not None
    pane_words = " ".join(lbl.text() for lbl in pane.findChildren(QLabel))
    assert "Hear grass grow" in pane_words
    assert "Perception" in pane_words
    assert "1 Confidence spent" in pane_words


def test_edit_anima_inner_card_sample_and_homebrew(app: object) -> None:
    from ars_magica_manager.gui.state_banner import StateBanner

    window = _with_inner_wolf(mystery=bj.ANIMA)
    page = _page(window)
    [cult] = [t for t in traditions.of(page.character) if t.id == bj.CULT_TRADITION]
    open_chapter(page, cult.title)

    def inner_card() -> ClickableCard:
        return next(
            card
            for card in _page(window).findChildren(ClickableCard)
            if any(lbl.text() == "Inner Wolf" for lbl in card.findChildren(QLabel))
        )

    def edit_button() -> QAbstractButton:
        return next(
            btn
            for btn in inner_card().findChildren(QAbstractButton)
            if btn.text().strip() == "Edit"
        )

    answering(window, {"element": "stone"})
    edit_button().click()
    open_chapter(_page(window), cult.title)
    assert "Stone (Terram)" in _words(inner_card())

    inner_card().clicked()
    pane_text = _words(window)
    assert "Anima: Stone" in pane_text
    assert "affected by Terram" in pane_text

    prefilled: dict[str, object] = {}

    def fill_homebrew(dialog: FieldsDialog) -> int:
        dialog.set_value("element", "custom")
        dialog.set_value("base", "air")
        dialog.set_value("name", "Smoke")
        dialog.try_save()
        prefilled["form"] = dialog.values["form"]
        prefilled["modifiers"] = dialog.values["modifiers"]
        return dialog.result()

    answering(window, fill_homebrew)
    edit_button().click()
    assert prefilled["form"] == "Auram"
    assert prefilled["modifiers"] == list(bj.ANIMA_ELEMENT_SPECS["air"].modifiers)

    ulf = _page(window).saga.character("u")
    assert ulf is not None
    ulf.shape = INNER_HEARTBEAST
    window.show_character("u")
    banner = _page(window).findChild(StateBanner)
    assert banner is not None
    assert any("Smoke: affected by Auram" in f.note for f in banner.held)


def test_add_edit_delete_refinements_on_house_bjornaer_chapter(app: object) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QTableView

    window = _with_inner_wolf(mystery=bj.ANIMA)
    page = _page(window)
    [cult] = [t for t in traditions.of(page.character) if t.id == bj.CULT_TRADITION]
    open_chapter(page, cult.title)

    def refinements_table(p: QWidget) -> QTableView:
        return next(
            t
            for t in p.findChildren(QTableView)
            if t.model().headerData(0, Qt.Orientation.Horizontal) == "Refinement"
        )

    answering(
        window, {"kind": "characteristic", "characteristic": "stamina", "amount": 1}
    )
    section_buttons(_page(window), "Refinements")["Add"].click()

    open_chapter(_page(window), cult.title)
    page = _page(window)
    assert page.character.inner_heartbeast is not None
    assert page.character.inner_heartbeast.refinements[0].characteristic == "stamina"

    table = refinements_table(page)
    table.setCurrentIndex(table.model().index(0, 0))
    answering(window, {"kind": "size", "amount": 1})
    section_buttons(page, "Refinements")["Edit"].click()

    open_chapter(_page(window), cult.title)
    page = _page(window)
    assert page.character.inner_heartbeast is not None
    assert page.character.inner_heartbeast.refinements[0].kind == "size"

    table = refinements_table(page)
    table.setCurrentIndex(table.model().index(0, 0))
    answering(window, True)
    section_buttons(page, "Refinements")["Delete"].click()

    open_chapter(_page(window), cult.title)
    page = _page(window)
    assert page.character.inner_heartbeast is not None
    assert page.character.inner_heartbeast.refinements == []
