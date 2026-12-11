"""Editing the desktop Character sheet beyond its Description chapter:
the header's Edit buttons, Abilities, Virtues & Flaws, the Arts, Known
Spells, Research Goals and Personal Gear, each answered without showing
its dialogs (gui_steps.answering)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

pytest.importorskip("PySide6")

from gui_steps import answering, section_buttons
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from sagas import _sample_saga_with_covenant

from ars_magica_manager import catalog, deeds, seat, storage
from ars_magica_manager.forms import ability as ability_forms
from ars_magica_manager.forms import cast_ritual as cast_ritual_forms
from ars_magica_manager.forms import cast_spell as cast_spell_forms
from ars_magica_manager.forms import row_cast as row_cast_forms
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.forms import ChooseDialog, ConfirmDialog, FieldsDialog
from ars_magica_manager.gui.markup_html import plain
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import KnownSpell, Saga, Spell, VirtueFlawInstance
from ars_magica_manager.rules import vf_change as vc


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _window(
    prepare: Callable[[Saga], object] | None = None,
) -> tuple[MainWindow, str]:
    """A window on the sample magus's sheet, `prepare` run on the saga
    before it is saved and opened."""
    saga = _sample_saga_with_covenant()
    if prepare is not None:
        prepare(saga)
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    assert window.saga is not None
    window.show_character(window.saga.characters[0].id)
    return window, saga.id


def _page(window: MainWindow) -> CharacterSheet:
    page = window.page()
    assert isinstance(page, CharacterSheet)
    return page


def _saved(saga_id: str):
    return storage.load_saga(saga_id).characters[0]


def test_the_header_edits_character_info_and_characteristics(app: object):
    # The cards' Characteristics button shows only In Creation.
    window, saga_id = _window(
        lambda saga: setattr(saga.characters[0], "in_creation", True)
    )
    asked = answering(window, {"name": "Leandro the Elder"})
    _page(window).info_edit.click()
    assert asked[0].windowTitle() == "Edit Character Info"
    assert _saved(saga_id).name == "Leandro the Elder"
    asked = answering(window, {"presence": "-1"})
    _page(window).characteristics_edit.click()
    assert asked[0].windowTitle() == "Edit Characteristics"
    assert _saved(saga_id).characteristics.presence == -1


def test_adding_a_templated_ability_then_editing_and_deleting_it(app: object):
    window, saga_id = _window()
    page = _page(window)
    page.open_chapter("Abilities")
    craft = catalog.load_ability_catalog_by_id()["ab_craft"]
    asked = answering(
        window,
        plain(ability_forms.ability_choice(craft).label),
        {"craft": "Smith"},
        {"xp": "5"},
    )
    section_buttons(page, "Abilities")["Add"].click()
    assert isinstance(asked[0], ChooseDialog)
    assert [d.windowTitle() for d in asked[1:]] == ["Craft: (Craft)", "Craft: Smith"]
    names = [a.name for a in _saved(saga_id).abilities]
    assert "Craft: Smith" in names
    # Choosing its row, then Edit and Delete act on it.
    page = _page(window)
    page.open_chapter("Abilities")
    index = names.index("Craft: Smith")
    page.ability_table.on_choose(index)
    answering(window, {"xp": "15"})
    section_buttons(page, "Abilities")["Edit"].click()
    assert _saved(saga_id).abilities[index].xp == 15
    page = _page(window)
    page.ability_table.on_choose(index)
    asked = answering(window, True)
    section_buttons(page, "Abilities")["Delete"].click()
    assert isinstance(asked[0], ConfirmDialog)
    assert asked[0].question == "Delete Craft: Smith?"
    assert "Craft: Smith" not in [a.name for a in _saved(saga_id).abilities]


def test_adding_and_deleting_a_flaw_from_its_card(app: object):
    def prepare(saga: Saga) -> None:
        saga.characters[0].virtues_flaws = [VirtueFlawInstance("vf_the_gift")]

    window, saga_id = _window(prepare)
    page = _page(window)
    page.open_chapter("Virtues & Flaws")
    flaws = section_buttons(page, "Flaws  ·  0 points")
    assert not flaws["Edit"].isEnabled() and not flaws["Delete"].isEnabled()
    # What the tongue is, left blank.
    answering(window, "Afflicted Tongue  [Minor Flaw, General]  (needs: detail)", {})
    flaws["Add"].click()
    saved = _saved(saga_id).virtues_flaws
    assert saved[-1].vf_id == "vf_afflicted_tongue"
    page = _page(window)
    asked = answering(window, True)
    controls = section_buttons(page, "Flaws  ·  1 point")
    # The only Flaw: Delete acts on it without choosing.
    controls["Delete"].click()
    assert isinstance(asked[0], ConfirmDialog)
    assert asked[0].question == "Delete Afflicted Tongue?"
    assert _saved(saga_id).virtues_flaws == [VirtueFlawInstance("vf_the_gift")]


def test_a_flaw_s_typed_detail_shows_as_typed_in_its_row(app: object):
    def prepare(saga: Saga) -> None:
        saga.characters[0].virtues_flaws = [VirtueFlawInstance("vf_the_gift")]

    window, saga_id = _window(prepare)
    page = _page(window)
    page.open_chapter("Virtues & Flaws")
    flaws = section_buttons(page, "Flaws  ·  0 points")
    fear = "Fear  [Minor Flaw, Personality]  (needs: detail)"
    asked = answering(window, fear, {"detail": "the Infernal"})
    flaws["Add"].click()
    assert asked[1].windowTitle() == "Fear"
    assert _saved(saga_id).virtues_flaws[-1] == VirtueFlawInstance(
        "vf_fear", {"detail": "the Infernal"}
    )
    shown = [plain(label.text()) for label in _page(window).findChildren(QLabel)]
    assert any("Fear (the Infernal)" in text for text in shown), shown


def test_editing_a_flaw_can_clear_its_typed_detail(app: object):
    def prepare(saga: Saga) -> None:
        saga.characters[0].virtues_flaws = [
            VirtueFlawInstance("vf_fear", {"detail": "spiders"})
        ]

    window, saga_id = _window(prepare)
    page = _page(window)
    page.open_chapter("Virtues & Flaws")
    answering(window, {"detail": ""})
    section_buttons(page, "Flaws  ·  1 point")["Edit"].click()
    assert _saved(saga_id).virtues_flaws == [VirtueFlawInstance("vf_fear", {})]


def test_editing_a_virtue_keeps_a_typed_name_as_typed(app: object):
    def prepare(saga: Saga) -> None:
        saga.characters[0].virtues_flaws = [
            VirtueFlawInstance("vf_minor_magical_focus", {"focus": "Crafter of Herbam"})
        ]

    window, saga_id = _window(prepare)
    page = _page(window)
    page.open_chapter("Virtues & Flaws")
    answering(window, {})
    section_buttons(page, "Virtues  ·  1 point")["Edit"].click()
    [focus] = _saved(saga_id).virtues_flaws
    assert focus.params["focus"] == "Crafter of Herbam"


def test_a_focus_s_misspelt_art_is_refused_then_the_fix_saves(app: object):
    def prepare(saga: Saga) -> None:
        saga.characters[0].virtues_flaws = [
            VirtueFlawInstance("vf_major_magical_focus", {"focus": "weather"})
        ]

    window, saga_id = _window(prepare)
    page = _page(window)
    page.open_chapter("Virtues & Flaws")
    virtues = section_buttons(page, "Virtues  ·  3 points")
    asked = answering(window, {"arts": "Auram, Animl"})
    virtues["Edit"].click()
    assert plain(asked[0].error.text()) == "Animl isn't an Art: did you mean Animal?"
    assert "arts" not in _saved(saga_id).virtues_flaws[0].params
    answering(window, {"arts": "Auram, Animal"})
    virtues["Edit"].click()
    assert _saved(saga_id).virtues_flaws[0].params["arts"] == "auram, animal"


def test_a_focus_saved_with_a_misspelt_art_shows_the_mark(app: object):
    def prepare(saga: Saga) -> None:
        saga.characters[0].virtues_flaws = [
            VirtueFlawInstance(
                "vf_major_magical_focus", {"focus": "weather", "arts": "auram, animl"}
            )
        ]

    window, _ = _window(prepare)
    page = _page(window)
    page.open_chapter("Virtues & Flaws")
    shown = [plain(label.text()) for label in page.findChildren(QLabel)]
    assert (
        "✘ Animl isn't an Art: did you mean Animal? Its Arts count as none"
        " recorded until it's fixed." in shown
    ), shown


def test_editing_a_virtue_changes_what_it_names(app: object):
    def prepare(saga: Saga) -> None:
        saga.characters[0].virtues_flaws = [
            VirtueFlawInstance("vf_puissant_ability", {"ability": "magic theory"})
        ]

    window, saga_id = _window(prepare)
    page = _page(window)
    page.open_chapter("Virtues & Flaws")
    virtues = section_buttons(page, "Virtues  ·  1 point")
    answering(window, {"ability": "finesse"})
    # The only Virtue: Edit acts on it without choosing.
    virtues["Edit"].click()
    assert _saved(saga_id).virtues_flaws == [
        VirtueFlawInstance("vf_puissant_ability", {"ability": "finesse"})
    ]


def test_editing_the_arts_and_a_known_spells_mastery(app: object):
    window, saga_id = _window()
    page = _page(window)
    page.open_chapter("Hermetic Magic")
    answering(window, {"art_vim": "21"})
    section_buttons(page, "Magical Arts")["Edit"].click()
    assert _saved(saga_id).arts["vim"].xp == 21
    page = _page(window)
    spells = section_buttons(page, "Known Spells")
    assert set(spells) == {"Add", "Edit", "Delete", "Cast a Spell"}
    assert set(section_buttons(page, "Current Location")) == {
        "Current Location",
        "Stay as Guest",
    }
    others = section_buttons(page, "Magic Outside the Lab")
    assert set(others) == {"Craft by Magic", "Cast in a Lacuna"}
    # Their forms open as windows over the page, not in place.
    asked = answering(window, None)
    others["Craft by Magic"].click()
    assert len(asked) == 1 and asked[0].isWindow()
    page = _page(window)
    spells = section_buttons(page, "Known Spells")
    if _saved(saga_id).spells_known:
        page.spell_view.selectRow(0)
        source = page.spell_view.model().index(0, 0)
        index = source.data(Qt.ItemDataRole.UserRole)  # the known spell's
        answering(window, {"mastery_score": "3"})
        spells["Edit"].click()
        assert _saved(saga_id).spells_known[index].mastery_score == 3


def _knows_a_spell_and_a_ritual(saga: Saga) -> None:
    saga.spells += [
        Spell("bolt", "Pilum of Fire", "Creo", "Ignem", level=20),
        Spell("wall", "The Stone Wall", "Creo", "Terram", level=30, ritual=True),
        Spell("flame", "Lamp Without Flame", "Creo", "Ignem", level=10),
        Spell("ward", "Ward of Stones", "Rego", "Terram", level=20, ritual=True),
    ]
    saga.characters[0].spells_known = [
        KnownSpell(spell) for spell in ("bolt", "wall", "flame", "ward")
    ]


def _head(section: Any) -> Any:
    """The layout of `section`'s heading: its title's line, then the rest."""
    return section.layout().itemAt(0).layout()


def _row_of(section: Any, button: QPushButton) -> int:
    """Which line of `section`'s heading `button` sits on (0: the title's)."""
    head = _head(section)
    lines = [head.itemAt(i).layout() for i in range(head.count())]
    return next(n for n, line in enumerate(lines) if line and line.indexOf(button) >= 0)


def test_known_spells_casts_sit_side_by_side_on_their_own_row(app: object):
    window, _saga_id = _window(_knows_a_spell_and_a_ritual)
    page = _page(window)
    page.open_chapter("Hermetic Magic")
    spells = section_buttons(page, "Known Spells")
    assert "Share Spell" not in spells
    section = spells["Add"].parentWidget()
    assert {_row_of(section, spells[w]) for w in ("Add", "Edit", "Delete")} == {0}
    cast, ritual = spells["Cast a Spell"], spells["Cast a Ritual"]
    row = _row_of(section, cast)
    assert row > 0 and _row_of(section, ritual) == row
    line = _head(section).itemAt(row).layout()
    assert line.indexOf(cast) < line.indexOf(ritual)


def test_a_placer_splits_off_the_own_row_buttons_and_keeps_all_in_buttons(
    app: object,
):
    window, _saga_id = _window(_knows_a_spell_and_a_ritual)
    _page(window)
    placer = window._placer()
    beside, own = placer.split("Known Spells")
    assert words(own) == ["Cast a Spell", "Cast a Ritual"]
    assert not set(words(beside)) & set(words(own))
    assert sorted(words(placer.buttons("Known Spells"))) == sorted(
        words(beside) + words(own)
    )


def words(buttons: list[QPushButton]) -> list[str]:
    return [button.text().strip() for button in buttons]


def _choose_known(page: CharacterSheet, index: int) -> None:
    """Choose the Known Spells row of known spell `index`."""
    model = page.spell_view.model()
    for row in range(model.rowCount()):
        if model.index(row, 0).data(Qt.ItemDataRole.UserRole) == index:
            page.spell_view.selectRow(row)
            return
    raise AssertionError(f"No row for known spell {index}")


def _opened_on(window: MainWindow, button: QPushButton, key: str) -> str:
    """The spell the form `button` opens starts on (the form then closed)."""
    asked = answering(window, None)
    button.click()
    dialog = asked[0]
    assert isinstance(dialog, FieldsDialog)
    return dialog.inputs[key].currentData()  # pyright: ignore[reportAttributeAccessIssue]


def test_each_cast_button_opens_on_the_chosen_spell_of_its_kind(app: object):
    window, _saga_id = _window(_knows_a_spell_and_a_ritual)
    page = _page(window)
    page.open_chapter("Hermetic Magic")
    magus = page.character
    ritual_key = cast_ritual_forms.spell_key(magus)
    spell_key = cast_spell_forms.spell_key(magus)

    def opened(index: int, words: str, key: str) -> str:
        page = _page(window)
        page.open_chapter("Hermetic Magic")
        _choose_known(page, index)
        return _opened_on(window, section_buttons(page, "Known Spells")[words], key)

    assert opened(3, "Cast a Ritual", ritual_key) == "ward"
    assert opened(2, "Cast a Spell", spell_key) == "flame"
    # Not of its kind: each starts on its first.
    assert opened(3, "Cast a Spell", spell_key) == "bolt"
    assert opened(2, "Cast a Ritual", ritual_key) == "wall"


def _row_casts(page: CharacterSheet) -> dict[str, QPushButton]:
    """Known Spells' row Cast buttons, by the spell name of their row as
    the table now shows it."""
    view = page.spell_view
    model = view.model()
    found: dict[str, QPushButton] = {}
    for row in range(model.rowCount()):
        button = view.indexWidget(model.index(row, model.columnCount() - 1))
        if isinstance(button, QPushButton):
            found[str(model.index(row, 0).data())] = button
    return found


def _asked_by(window: MainWindow, press: Callable[[], object]) -> Any:
    """The dialog `press` opens first (closed unanswered)."""
    asked = answering(window, None)
    press()
    return asked[0]


def _page_on_magic(window: MainWindow) -> CharacterSheet:
    page = _page(window)
    page.open_chapter("Hermetic Magic")
    return page


def test_each_row_s_cast_opens_the_form_of_its_kind_with_caster_and_spell_settled(
    app: object, monkeypatch: pytest.MonkeyPatch
):
    cast: list[str] = []
    real = row_cast_forms.row_cast

    def recorded(saga: Any, magus: Any, spell_id: str) -> Any:
        cast.append(spell_id)
        return real(saga, magus, spell_id)

    monkeypatch.setattr(row_cast_forms, "row_cast", recorded)
    window, _saga_id = _window(_knows_a_spell_and_a_ritual)
    page = _page_on_magic(window)
    # Sorted by name, so each button must follow its own row.
    page.spell_view.sortByColumn(0, Qt.SortOrder.AscendingOrder)
    casts = _row_casts(page)
    assert set(casts) >= {"Ward of Stones", "Lamp Without Flame"}
    for name, title, settled in (
        ("Ward of Stones", "Cast a Ritual", "cast_from"),
        ("Lamp Without Flame", "Cast a Spell", "how"),
    ):
        dialog = _asked_by(window, _row_casts(_page_on_magic(window))[name].click)
        assert isinstance(dialog, FieldsDialog)
        assert plain(dialog.windowTitle()).startswith(title)
        assert not {"caster", settled} & set(dialog.inputs)
    assert cast == ["ward", "flame"]


def test_a_row_the_filters_hid_has_its_cast_again_when_shown(app: object):
    window, _saga_id = _window(_knows_a_spell_and_a_ritual)
    page = _page_on_magic(window)
    every = set(_row_casts(page))
    proxy = page.spell_view.model()
    proxy.show_only({0})  # pyright: ignore[reportAttributeAccessIssue]
    assert len(_row_casts(page)) == 1
    proxy.show_only(set(range(len(page.character.spells_known))))  # pyright: ignore[reportAttributeAccessIssue]
    assert set(_row_casts(page)) == every


def test_the_cast_column_does_not_sort(app: object):
    window, _saga_id = _window(_knows_a_spell_and_a_ritual)
    page = _page_on_magic(window)
    view = page.spell_view
    view.sortByColumn(0, Qt.SortOrder.AscendingOrder)
    names = list(_row_casts(page))
    header = view.horizontalHeader()
    last = view.model().columnCount() - 1
    QTest.mouseClick(
        header.viewport(),
        Qt.MouseButton.LeftButton,
        pos=QPoint(header.sectionViewportPosition(last) + 5, 5),
    )
    assert header.sortIndicatorSection() == 0
    assert list(_row_casts(page)) == names


def test_a_row_s_cast_is_named_for_its_spell_and_pressed_from_the_keyboard(
    app: object,
):
    window, _saga_id = _window(_knows_a_spell_and_a_ritual)
    page = _page_on_magic(window)
    window.show()
    button = _row_casts(page)["Pilum of Fire"]
    assert button.accessibleName() == "Cast Pilum of Fire"
    assert button.focusPolicy() & Qt.FocusPolicy.TabFocus
    for key in (Qt.Key.Key_Return, Qt.Key.Key_Space):
        button = _row_casts(_page_on_magic(window))["Pilum of Fire"]
        button.setFocus()

        def press(button: QPushButton = button, key: Qt.Key = key) -> None:
            QTest.keyClick(button, key)

        dialog = _asked_by(window, press)
        assert plain(dialog.windowTitle()).startswith("Cast a Spell")


def test_a_spell_cast_at_the_table_shows_its_working_on_the_roll_card(
    app: object, monkeypatch: pytest.MonkeyPatch
):
    from ars_magica_manager import chronicle, table_rolls, viewing, virtual_tabletop
    from ars_magica_manager.models import Casting, Player, Session
    from tests.test_chronicle import Faces

    virtual_tabletop.set_on(True)
    saga = _sample_saga_with_covenant()
    _knows_a_spell_and_a_ritual(saga)
    magus = saga.characters[0]
    saga.players = [Player("ana", "Ana")]
    saga.sessions = [Session("s1", coming=["ana"], castings=[Casting("ana", magus.id)])]
    chronicle.begin(saga, saga.sessions[0], by=viewing.HOST)
    storage.save_saga(saga)
    chronicle.forget_open()
    monkeypatch.setattr(table_rolls, "host_source", lambda: Faces(*[4] * 8))
    window = MainWindow(saga_ids=[saga.id])
    window.show_character(magus.id)
    page = _page_on_magic(window)
    answering(
        window,
        {
            cast_spell_forms.spell_key(magus): "bolt",
            table_rolls.VISIBILITY: chronicle.PUBLIC,
        },
    )

    section_buttons(page, "Known Spells")["Cast a Spell"].click()

    card = window.chronicle_pane.card_list()[-1]
    terms = card.findChild(QLabel, "terms")
    assert isinstance(terms, QLabel) and terms.text().startswith("Creo +")
    what = card.findChild(QLabel, "what")
    assert isinstance(what, QLabel) and what.text().startswith("Cast ")
    verdict = card.findChild(QLabel, "verdict")
    assert isinstance(verdict, QLabel) and verdict.text().startswith("die 4 + ")
    assert " · vs " in verdict.text()
    said = card.findChild(QLabel, "verdict-line")
    assert isinstance(said, QLabel) and said.text().startswith("Cast")
    window.close()


def test_a_botched_cast_asks_about_twilight_and_enters_it_when_chosen(
    app: object, monkeypatch: pytest.MonkeyPatch
):
    from ars_magica_manager import table_rolls
    from ars_magica_manager.forms import warping_response
    from tests.test_chronicle import Faces

    # The casting's 0 and two botch 0s: two Warping Points, Twilight risked
    # (DE p. 228); then Twilight's own dice, no roll to avoid it.
    faces = Faces(0, 0, 0, *[3] * 20)
    monkeypatch.setattr(table_rolls, "plain_source", lambda: faces)
    monkeypatch.setattr(cast_spell_forms.rules, "botch_dice", lambda *_: 2)
    window, _saga_id = _window(_knows_a_spell_and_a_ritual)
    page = _page_on_magic(window)
    assert window.saga is not None
    caster = window.saga.characters[0]
    asked = answering(
        window,
        {cast_spell_forms.spell_key(caster): "bolt"},
        {"answer": warping_response.ENTER},
    )

    section_buttons(page, "Known Spells")["Cast a Spell"].click()

    assert [plain(d.windowTitle()) for d in asked][1] == "Wizard's Twilight"
    assert window.saga is not None
    magus = window.saga.character(caster.id)
    assert magus is not None
    assert magus.diary[-1].name == "Wizard's Twilight"
    assert "The magus chooses to enter Twilight." in magus.diary[-1].details
    assert "Avoiding Twilight" not in magus.diary[-1].details
    window.close()


def test_saving_two_warping_points_asks_about_twilight_and_enters_it(
    app: object, monkeypatch: pytest.MonkeyPatch
):
    from ars_magica_manager import table_rolls
    from ars_magica_manager.forms import warping_response
    from tests.test_chronicle import Faces

    # Two points at once risk Twilight (DE p. 228); entered, its own dice
    # make no roll to avoid it.
    monkeypatch.setattr(table_rolls, "plain_source", lambda: Faces(*[3] * 20))
    window, saga_id = _window()
    page = _page(window)
    page.open_chapter("Description")
    asked = answering(
        window,
        {"gain_warping": 2, "warping_aura": 5},
        {"answer": warping_response.ENTER},
    )

    section_buttons(page, "Aging")["Edit"].click()

    assert [plain(d.windowTitle()) for d in asked][1] == "Wizard's Twilight"
    magus = _saved(saga_id)
    assert magus.diary[-1].name == "Wizard's Twilight"
    assert "The magus chooses to enter Twilight." in magus.diary[-1].details
    assert "Avoiding Twilight" not in magus.diary[-1].details
    window.close()


def test_a_read_only_seat_sees_no_row_cast(
    app: object, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(seat, "read_only", lambda _part="": True)
    window, _saga_id = _window(_knows_a_spell_and_a_ritual)
    page = _page_on_magic(window)
    assert _row_casts(page) == {}
    # Nor an empty column where the Casts would be.
    view = page.spell_view
    assert view.isColumnHidden(view.model().columnCount() - 1)


def test_a_read_only_seat_sees_no_cast_buttons(
    app: object, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(seat, "read_only", lambda _part="": True)
    window, _saga_id = _window(_knows_a_spell_and_a_ritual)
    page = _page(window)
    page.open_chapter("Hermetic Magic")
    words = {b.text().strip() for b in page.findChildren(QPushButton)}
    assert not words & {"Cast a Spell", "Cast a Ritual"}


def test_adding_a_research_goal_and_an_item_of_personal_gear(app: object):
    window, saga_id = _window()
    page = _page(window)
    page.open_chapter("Research")
    answering(window, {"name": "Penetrating the Aegis"})
    section_buttons(page, "Research Goals")["Add"].click()
    assert _saved(saga_id).breakthroughs[-1].name == "Penetrating the Aegis"
    page = _page(window)
    page.open_chapter("Inventory")
    asked = answering(window, "Item", {"name": "Lantern"})
    section_buttons(page, "Personal Gear")["Add"].click()
    assert asked[1].windowTitle() == "Add an Item"
    assert _saved(saga_id).inventory[-1].name == "Lantern"


def test_gain_or_lose_in_play_sits_across_both_sides_and_keeps_the_diary(app: object):
    window, saga_id = _window()
    page = _page(window)
    page.open_chapter("Virtues & Flaws")
    strip = section_buttons(page, "During the Saga")
    assert list(strip) == ["Gain or Lose in Play"]
    virtues = next(t for t in _titles(page) if t.startswith("Virtues  ·"))
    flaws = next(t for t in _titles(page) if t.startswith("Flaws  ·"))
    assert set(section_buttons(page, virtues)) == set(section_buttons(page, flaws))
    answering(
        window,
        {
            "change": vc.GAIN_FLAW,
            "flaw_cause": vc.MISHAP,
            "flaw": VirtueFlawInstance("vf_missing_hand"),
            "story": "lost his hand at the ford",
        },
    )
    strip["Gain or Lose in Play"].click()
    saved = _saved(saga_id)
    assert saved.virtues_flaws[-1].vf_id == "vf_missing_hand"
    assert saved.diary[-1].name == "Gain a Flaw: Missing Hand"
    assert "lost his hand at the ford" in saved.diary[-1].details


def _titles(page: CharacterSheet) -> list[str]:
    return [label.text() for label in page.findChildren(QLabel)]


def test_the_deeds_chapter_sets_out_each_interest(app: object):
    window, _ = _window()
    page = _page(window)
    assert "Deeds" in page.chapters()
    page.open_chapter("Deeds")
    shown = page.codex.pages.currentWidget()
    assert shown is not None
    titles = {label.text() for label in shown.findChildren(QLabel)}
    assert deeds.SESSION in titles
    buttons = {b.text().strip() for b in shown.findChildren(QPushButton)}
    assert "Confidence for the Evening" in buttons
    page.open_chapter("Abilities")
    assert "Turbulence" not in section_buttons(page, "Abilities")


def test_a_row_s_botched_cast_asks_about_twilight_and_closing_it_resists(
    app: object, monkeypatch: pytest.MonkeyPatch
):
    """A spell row's own Cast asks as the section's does; closing the
    question resists (DE p. 228)."""
    from ars_magica_manager import table_rolls
    from tests.test_chronicle import Faces

    # The casting's 0 and two botch 0s; then 9 and 0 to avoid Twilight.
    faces = Faces(0, 0, 0, 9, 0, *[3] * 20)
    monkeypatch.setattr(table_rolls, "plain_source", lambda: faces)
    monkeypatch.setattr(cast_spell_forms.rules, "botch_dice", lambda *_: 2)
    window, saga_id = _window(_knows_a_spell_and_a_ritual)
    page = _page_on_magic(window)
    asked = answering(window, {}, None)

    _row_casts(page)["Pilum of Fire"].click()

    assert [plain(d.windowTitle()) for d in asked][1] == "Wizard's Twilight"
    magus = _saved(saga_id)
    assert magus.diary[-1].name == "Warping +2"
    assert "The magus regains control in two minutes." in magus.diary[-1].details
    window.close()
