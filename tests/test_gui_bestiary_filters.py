"""The Bestiary's filter bar on the desktop: its search, Realm, Form and
Region drop-downs, Form hidden and cleared while Realm is Mundane, the
Group by chips and the realm headings, and what is kept for next time."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ars_magica_manager import bestiary_filter as bf
from ars_magica_manager import page_lists as pls
from ars_magica_manager import settings
from ars_magica_manager.commands import Choice
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.filter_bar import FilterBar, page_list_bar
from ars_magica_manager.gui.pages import bestiary_part
from ars_magica_manager.gui.themes import SCRIPTORUM
from ars_magica_manager.gui.widgets import ClickableCard
from ars_magica_manager.models import Creature, Neighbour, Saga


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _combo(bar: FilterBar, name: str) -> QComboBox:
    control = bar.controls[name]
    assert isinstance(control, QComboBox)
    return control


def _choose(combo: QComboBox, value: str) -> None:
    combo.setCurrentIndex(combo.findData(value))


_ENTRIES = [
    Choice("Aeolus", "a", facets=((bf.REALM, "Magic"), (bf.FORM, "Animal"))),
    Choice("Bogle", "b", facets=((bf.REALM, "Faerie"), (bf.FORM, "Mentem"))),
    Choice("Hound", "h", facets=((bf.REALM, "Mundane"),)),
]


@pytest.mark.usefixtures("app")
def test_mundane_hides_and_clears_the_form_and_any_shows_it_at_any() -> None:
    shown: list[list[Choice]] = []
    bar = page_list_bar(
        pls.BESTIARY,
        lambda: _ENTRIES,
        SCRIPTORUM,
        lambda found, _said: shown.append(found),
        rule=bf.rule,
    )
    realm, form = _combo(bar, bf.REALM), _combo(bar, bf.FORM)
    _choose(form, "Mentem")
    assert [c.label for c in shown[-1]] == ["Bogle"]

    _choose(realm, "Mundane")
    assert form.isHidden()
    assert bar.wanted()[bf.FORM] is None
    assert [c.label for c in shown[-1]] == ["Hound"]

    realm.setCurrentIndex(0)
    assert not form.isHidden()
    assert form.currentText() == "Any Form"
    assert [c.label for c in shown[-1]] == ["Aeolus", "Bogle", "Hound"]


@pytest.mark.usefixtures("app")
def test_clear_filters_under_mundane_brings_the_form_back() -> None:
    bar = page_list_bar(
        pls.BESTIARY, lambda: _ENTRIES, SCRIPTORUM, lambda _s, _n: None, rule=bf.rule
    )
    _choose(_combo(bar, bf.REALM), "Mundane")
    bar.clear.click()
    assert not _combo(bar, bf.FORM).isHidden()
    assert _combo(bar, bf.FORM).currentText() == "Any Form"


@pytest.mark.usefixtures("app")
def test_choosing_a_realm_and_a_form_at_once_frees_the_form_from_mundane() -> None:
    bar = page_list_bar(
        pls.BESTIARY, lambda: _ENTRIES, SCRIPTORUM, lambda _s, _n: None, rule=bf.rule
    )
    _choose(_combo(bar, bf.REALM), "Mundane")
    bar.choose({bf.REALM: "Magic", bf.FORM: "Animal"})
    assert bar.wanted() == {bf.REALM: "Magic", bf.FORM: "Animal", bf.REGION: None}
    assert not _combo(bar, bf.FORM).isHidden()


def _saga() -> Saga:
    saga = Saga(id="s", name="S")
    saga.neighbours += [
        Neighbour(id="desert", name="The Great Desert", kind="place"),
        Neighbour(id="oasis", name="An Oasis", kind="place", place_id="desert"),
    ]
    saga.creatures += [
        Creature(id="ghul", name="Ghul", realm="Infernal", might_form="Corpus"),
        Creature(id="demon", name="Demon", realm="Infernal", might_form="Aquam"),
        Creature(
            id="jinn", name="Jinn", realm="Magic", might_form="Auram", place_id="oasis"
        ),
        Creature(id="hound", name="Hound", many=True, how_many="Packs"),
    ]
    return saga


class _Page(QWidget):
    """The Bestiary's part of the Compendium, as the saga page lays it out."""

    def __init__(self, saga: Saga, new: QWidget | None = None) -> None:
        super().__init__()
        column = QVBoxLayout(self)
        for part in bestiary_part(saga, SCRIPTORUM, lambda _id: None, new):
            column.addWidget(part)

    def bar(self) -> FilterBar:
        bar = self.findChild(FilterBar)
        assert bar is not None
        return bar

    def cards(self) -> list[str]:
        """Each card's name (its first words; its picture has none)."""
        return [
            next(w for label in c.findChildren(QLabel) if (w := label.text()))
            for c in self.findChildren(ClickableCard)
            if c.isVisibleTo(self)
        ]

    def words(self) -> list[str]:
        return [
            label.text()
            for label in self.findChildren(QLabel)
            if label.isVisibleTo(self)
        ]

    def headings(self) -> list[str]:
        """The realm headings: the titles, not a card's "Might 5 (Animal)"."""
        on_cards = {
            label.text()
            for card in self.findChildren(ClickableCard)
            for label in card.findChildren(QLabel)
        }
        return [
            w
            for w in self.words()
            if w.endswith(")") and " (" in w and w not in on_cards
        ]

    def chip(self, words: str) -> QPushButton:
        return next(b for b in self.findChildren(QPushButton) if b.text() == words)


@pytest.mark.usefixtures("app")
def test_the_cards_sit_under_the_books_realm_headings() -> None:
    page = _Page(_saga())
    assert page.headings() == ["Mundane Beasts (1)", "Magic (1)", "Infernal (2)"]
    assert page.cards() == ["Hound", "Jinn", "Demon", "Ghul"]
    assert page.bar().count.text() == "4 of 4"


@pytest.mark.usefixtures("app")
def test_each_drop_down_and_the_search_narrow_the_cards_and_the_count() -> None:
    page = _Page(_saga())
    bar = page.bar()
    _choose(_combo(bar, bf.REALM), "Infernal")
    assert page.cards() == ["Demon", "Ghul"]
    assert page.headings() == ["Infernal (2 of 2)"]
    _choose(_combo(bar, bf.FORM), "Corpus")
    assert page.cards() == ["Ghul"]
    assert page.headings() == ["Infernal (1 of 2)"]
    assert bar.count.text().startswith("1 of 4")
    bar.clear.click()
    _choose(_combo(bar, bf.REGION), "desert")
    assert page.cards() == ["Jinn"]
    bar.clear.click()
    bar.search.setText("packs")
    assert page.cards() == ["Hound"]
    assert page.headings() == ["Mundane Beasts (1 of 1)"]


@pytest.mark.usefixtures("app")
def test_group_by_none_draws_one_grid_and_is_kept_through_clear_filters() -> None:
    page = _Page(_saga())
    bar = page.bar()
    _choose(_combo(bar, bf.REALM), "Infernal")
    page.chip("None").click()
    assert page.headings() == []
    assert page.cards() == ["Demon", "Ghul"]
    assert bf.group_by() == bf.BY_NONE
    bar.clear.click()
    assert page.cards() == ["Demon", "Ghul", "Hound", "Jinn"]
    assert bf.group_by() == bf.BY_NONE
    # Opened again, the Bestiary opens as it was left.
    again = _Page(_saga())
    assert again.headings() == []
    again.chip("Realm").click()
    assert again.headings() == ["Mundane Beasts (1)", "Magic (1)", "Infernal (2)"]


@pytest.mark.usefixtures("app")
def test_a_card_is_made_once_and_moved_as_the_bar_changes() -> None:
    page = _Page(_saga())

    def drawn() -> dict[str, ClickableCard]:
        return {
            next(w for label in c.findChildren(QLabel) if (w := label.text())): c
            for c in page.findChildren(ClickableCard)
            if c.isVisibleTo(page)
        }

    first = drawn()
    page.bar().search.setText("ghul")
    assert list(drawn()) == ["Ghul"]
    page.bar().search.setText("")
    page.chip("None").click()
    assert drawn() == first
    assert len(page.findChildren(ClickableCard)) == 4


class _Hides(QObject):
    def __init__(self) -> None:
        super().__init__()
        self.count = 0

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Hide:
            self.count += 1
        return False


@pytest.mark.usefixtures("app")
def test_a_card_that_stays_is_neither_hidden_nor_read_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    page = _Page(_saga())
    page.show()
    [ghul] = [
        c
        for c in page.findChildren(ClickableCard)
        if any(label.text() == "Ghul" for label in c.findChildren(QLabel))
    ]
    hides = _Hides()
    ghul.installEventFilter(hides)
    reads: list[int] = []
    load = settings.load_settings
    monkeypatch.setattr(settings, "load_settings", lambda: reads.append(1) or load())
    page.bar().search.setText("g")
    page.bar().search.setText("gh")
    assert page.cards() == ["Ghul"]
    assert hides.count == 0
    # Typing keeps nothing and Group by is known: the file isn't read.
    assert reads == []
    page.close()


@pytest.mark.usefixtures("app")
def test_the_facts_count_the_whole_bestiary_while_filtered() -> None:
    page = _Page(_saga())

    def facts() -> list[str]:
        words = page.words()
        return words[: words.index("Group by")]

    before = facts()
    page.bar().search.setText("ghul")
    assert facts() == before
    assert "4" in before


@pytest.mark.usefixtures("app")
def test_a_bestiary_of_mundane_beasts_has_no_realm_or_form_filter() -> None:
    saga = Saga(id="s", name="S")
    saga.creatures += [Creature(id="h", name="Hound"), Creature(id="w", name="Wolf")]
    page = _Page(saga)
    bar = page.bar()
    assert _combo(bar, bf.REALM).isHidden()
    assert _combo(bar, bf.FORM).isHidden()


@pytest.mark.usefixtures("app")
def test_a_form_kept_with_mundane_opens_hidden_at_any() -> None:
    pls.keep(bf.PAGE, {bf.REALM: "Mundane", bf.FORM: "Corpus"})
    page = _Page(_saga())
    bar = page.bar()
    assert _combo(bar, bf.FORM).isHidden()
    assert page.cards() == ["Hound"]
    _combo(bar, bf.REALM).setCurrentIndex(0)
    assert _combo(bar, bf.FORM).currentText() == "Any Form"
    assert len(page.cards()) == 4


@pytest.mark.usefixtures("app")
def test_nothing_matches_keeps_the_new_card() -> None:
    new = QLabel("+ New Creature")
    page = _Page(_saga(), new)
    page.bar().search.setText("unicorn")
    assert page.cards() == []
    # Only the search narrows it: there is no filter to clear.
    assert "Nothing matches." in page.words()
    assert new.isVisibleTo(page)
    _choose(_combo(page.bar(), bf.REALM), "Magic")
    assert pls.nothing_matches(pls.BESTIARY, {bf.REALM: "Magic"}) in page.words()


@pytest.mark.usefixtures("app")
def test_a_bestiary_with_no_creatures_has_no_bar_or_group_by() -> None:
    page = _Page(Saga(id="s", name="S"), QLabel("+ New Creature"))
    assert page.findChildren(FilterBar) == []
    assert "Group by" not in page.words()
    assert "+ New Creature" in page.words()
