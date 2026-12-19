"""A book's sheet as plain figures: its rules by family and system, its
content lists by heading with their counts, and how many of its options
are in play."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from ars_magica_manager import (
    bestiary_book,
    book_content,
    catalog,
    sourcebooks,
    traditions,
)
from ars_magica_manager import saga_content as sc
from ars_magica_manager.forms import saga_content as scf
from ars_magica_manager.models import Saga
from ars_magica_manager.rules import options as rule_options
from ars_magica_manager.sheets import saga_content as scs


@pytest.fixture(autouse=True)
def _no_saga() -> Iterator[None]:
    yield
    catalog.use_saga(None)


def _saga() -> Saga:
    saga = Saga(id="s", name="S")
    catalog.use_saga(saga)
    return saga


def test_a_books_rules_come_by_family_then_system() -> None:
    sheet = scs.book_sheet(_saga(), "Covenants")
    systems = {
        o.system
        for o in rule_options.OPTIONS
        if (o.book or sourcebooks.CORE) == "Covenants" and not o.own_reading
    }
    assert {card.system for group in sheet.rules for card in group.cards} == systems
    families = [group.family for group in sheet.rules]
    assert families == [f for f in rule_options.FAMILIES if f in families]
    card = sheet.rules[0].cards[0]
    assert card.rules and all(r.system == card.system for r in card.rules)
    assert card.pages_text.startswith("1 rule") or "rules" in card.pages_text


def test_a_book_with_no_rules_sorted_has_no_rule_groups() -> None:
    sheet = scs.book_sheet(_saga(), "GotF")
    assert sheet.rules == ()


def test_content_cards_count_the_books_entries_and_those_hidden() -> None:
    saga = _saga()
    sheet = scs.book_sheet(saga, "Covenants")
    boons = sheet.content_card("boons_hooks")
    assert (
        boons is not None
        and boons.state == scs.ON
        and boons.heading == book_content.CHARACTERS
    )
    assert boons.count_text == f"{boons.total} entries"
    entry = next(
        e
        for e in catalog.load_covenant_boon_hook_catalog()
        if "Covenants" in sourcebooks.books_of(e.source)
    )
    sc.hide_entry(saga, "boons_hooks", entry.id)
    boons = scs.book_sheet(saga, "Covenants").content_card("boons_hooks")
    assert boons is not None
    assert boons.count_text == f"{boons.total - 1} of {boons.total} entries"
    assert scs.book_sheet(saga, "Covenants").content_card("bestiary") is None


def test_one_entry_reads_singular() -> None:
    assert scs.entries_text(1, 1) == "1 entry"
    assert scs.entries_text(0, 1) == "0 of 1 entry"


def test_a_list_off_shows_off_and_its_heading_mixed() -> None:
    saga = _saga()
    book_content.set_on(saga, "Covenants", ["spells"], False)
    sheet = scs.book_sheet(saga, "Covenants")
    spells = sheet.content_card("spells")
    assert spells is not None and spells.state == scs.OFF
    magic = sheet.heading_state(book_content.MAGIC)
    assert magic == scs.MIXED
    assert sheet.heading_state(book_content.CHARACTERS) == scs.ON
    book_content.set_on(
        saga, "Covenants", ["spells", "lab_virtues_flaws", "shapes_materials"], False
    )
    assert (
        scs.book_sheet(saga, "Covenants").heading_state(book_content.MAGIC) == scs.OFF
    )


def test_traditions_are_a_card_under_the_world() -> None:
    saga = _saga()
    book = next(
        b
        for b in sourcebooks.SUPPLEMENTS
        if any(traditions.book_of(t, saga) == b for t in traditions.listed(saga))
    )
    card = scs.book_sheet(saga, book).content_card(scs.TRADITIONS)
    assert card is not None and card.heading == book_content.WORLD
    assert card.state == scs.ON


def _traditions_book(saga: Saga) -> str:
    return next(
        b
        for b in sourcebooks.SUPPLEMENTS
        if sum(traditions.book_of(t, saga) == b for t in traditions.listed(saga)) > 1
    )


def test_some_traditions_offered_read_mixed_and_its_switch_offers_them_all() -> None:
    saga = _saga()
    book = _traditions_book(saga)
    first = next(
        t for t in traditions.listed(saga) if traditions.book_of(t, saga) == book
    )
    scf.toggle_tradition(saga, first.id).apply()
    card = scs.book_sheet(saga, book).content_card(scs.TRADITIONS)
    assert card is not None and card.state == scs.MIXED
    scf.toggle_book_list(saga, book, scs.TRADITIONS).apply()
    card = scs.book_sheet(saga, book).content_card(scs.TRADITIONS)
    assert card is not None and card.state == scs.ON


def test_an_unknown_book_has_no_sheet() -> None:
    assert scs.book_sheet(_saga(), "No Such Book") is None


def test_options_in_play_count_every_switch_on_the_sheet() -> None:
    saga = _saga()
    sheet = scs.book_sheet(saga, "Covenants")
    switches = sum(len(g.cards) for g in sheet.rules) + len(sheet.content)
    assert sheet.options_total == switches
    on = sum(c.on for g in sheet.rules for c in g.cards) + len(sheet.content)
    assert sheet.options_on == on
    book_content.set_on(saga, "Covenants", ["spells"], False)
    assert scs.book_sheet(saga, "Covenants").options_on == on - 1
    assert scs.options_line(scs.book_sheet(saga, "Covenants")) == (
        f"{on - 1} of {switches} options in play"
    )


def test_a_disabled_book_has_no_options_in_play_and_content_only_no_rules() -> None:
    saga = _saga()
    sc.set_book_states(saga, {"Covenants": sc.CONTENT_ONLY})
    sheet = scs.book_sheet(saga, "Covenants")
    assert sheet.options_on == len(sheet.content)
    sc.set_book_states(saga, {"Covenants": sc.OUT_OF_PLAY})
    assert scs.book_sheet(saga, "Covenants").options_on == 0


def _sheet(saga: Saga, book: str) -> scs.BookSheet:
    sheet = scs.book_sheet(saga, book)
    assert sheet is not None
    return sheet


def test_a_book_disabled_and_back_keeps_its_lists_off() -> None:
    saga = _saga()
    book_content.set_on(saga, "Covenants", ["spells"], False)
    sc.set_book_states(saga, {"Covenants": sc.OUT_OF_PLAY})
    sc.set_book_states(saga, {"Covenants": sc.IN_PLAY})
    assert saga.book_content_off == {"Covenants": ["spells"]}
    spells = _sheet(saga, "Covenants").content_card("spells")
    assert spells is not None and spells.state == scs.OFF


def test_the_sheet_says_why_its_groups_are_greyed() -> None:
    saga = _saga()
    assert _sheet(saga, "Covenants").why == ""
    sc.set_book_states(saga, {"Covenants": sc.CONTENT_ONLY})
    assert _sheet(saga, "Covenants").why == scs.WHY_CONTENT_ONLY
    sc.set_book_states(saga, {"Covenants": sc.OUT_OF_PLAY})
    assert _sheet(saga, "Covenants").why == scs.WHY_DISABLED


def test_a_heading_switch_sets_every_list_to_the_stop_picked() -> None:
    saga = _saga()
    book_content.set_on(saga, "Covenants", ["spells"], False)
    scf.set_heading(saga, _sheet(saga, "Covenants"), book_content.MAGIC, False).apply()
    assert _sheet(saga, "Covenants").heading_state(book_content.MAGIC) == scs.OFF
    scf.set_heading(saga, _sheet(saga, "Covenants"), book_content.MAGIC, True).apply()
    assert _sheet(saga, "Covenants").heading_state(book_content.MAGIC) == scs.ON
    assert saga.book_content_off == {}


def test_a_card_switch_turns_one_list_and_traditions_follow_their_switch() -> None:
    saga = _saga()
    scf.toggle_book_list(saga, "Covenants", "goods").apply()
    assert not book_content.is_on(saga, "Covenants", "goods")
    scf.toggle_book_list(saga, "Covenants", "goods").apply()
    assert book_content.is_on(saga, "Covenants", "goods")
    book = next(
        b
        for b in sourcebooks.SUPPLEMENTS
        if any(traditions.book_of(t, saga) == b for t in traditions.listed(saga))
    )
    scf.toggle_book_list(saga, book, scs.TRADITIONS).apply()
    card = scs.book_sheet(saga, book).content_card(scs.TRADITIONS)
    assert card is not None and card.state == scs.OFF


def test_a_rule_cards_text_lists_each_rule_with_its_pages() -> None:
    card = scs.book_sheet(_saga(), "Covenants").rules[0].cards[0]
    said = scs.rule_card_text(card)
    for rule in card.rules:
        assert rule.label in said and f"p. {rule.pages}" in said


def test_a_content_cards_text_lists_the_books_entries_marking_those_hidden() -> None:
    saga = _saga()
    entry = next(
        e
        for e in catalog.load_covenant_boon_hook_catalog()
        if sourcebooks.books_of(e.source) == {"Covenants"}
    )
    shown = scs.content_text(saga, "Covenants", "boons_hooks")
    assert entry.name in shown and "(hidden)" not in shown
    sc.hide_entry(saga, "boons_hooks", entry.id)
    assert f"{entry.name} (hidden)" in scs.content_text(
        saga, "Covenants", "boons_hooks"
    )
    creature = next(c for c in bestiary_book.catalog() if c.book == "LoM")
    assert creature.name in scs.content_text(saga, "LoM", book_content.BESTIARY)


def test_out_of_play_reads_disabled() -> None:
    assert scs.state_word(sc.OUT_OF_PLAY) == "Disabled"
    assert scs.state_word(sc.IN_PLAY) == sc.IN_PLAY
    assert scs.state_word(sc.CONTENT_ONLY) == sc.CONTENT_ONLY
