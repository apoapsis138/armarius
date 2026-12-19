"""Saved Saga Settings as Saga Settings shows them: the card's counts,
and the Inspector's list of the general settings and each book in play."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .. import saved_settings, sourcebooks
from ..models import Saga
from ..rules import options as rule_options
from . import saga_content as scs
from . import saga_settings as sss

NOTHING_SAVED = "Nothing saved yet. A new saga starts with the Definitive Edition only."

ALWAYS, IN_PLAY, CONTENT, PARTIAL = "Always", "In Play", "Content", "Partial"


@dataclass(frozen=True)
class BookRow:
    """A book in play: its title, its state, and a line for its rules and
    for each content list."""

    title: str
    state: str
    lines: tuple[str, ...]


@dataclass(frozen=True)
class SavedSheet:
    saved: str
    counts: tuple[str, ...]
    general: tuple[str, ...]
    books: tuple[BookRow, ...]


def sheet(found: saved_settings.Saved) -> SavedSheet:
    preset = Saga(id="saved", name="Saved Saga Settings")
    saved_settings.put(preset, found)
    general = _general(preset)
    books = _books(preset)
    changed = sum(
        line != plain for line, plain in zip(general, _general(Saga(id="", name="")))
    )
    core_on = sum(
        rule_options.is_on(preset, o.key) for o in rule_options.SETTINGS if not o.book
    )
    states = [row.state for row in books]
    return SavedSheet(
        saved=f"Saved {day_text(found.saved_on)}",
        counts=(
            f"Optional Saga Settings: {core_on + changed} enabled",
            f"Books (In play): {states.count(IN_PLAY)}",
            f"Books (Content Only): {states.count(CONTENT)}",
            f"Books (Partial): {states.count(PARTIAL)}",
        ),
        general=general,
        books=books,
    )


def day_text(day: date) -> str:
    """ "9 December 2026"."""
    return f"{day.day} {day:%B %Y}"


def _general(saga: Saga) -> tuple[str, ...]:
    cards = [
        sss.who_rolls_card(saga),
        sss.puissant_limits_card(saga),
        *sss.season_cards(saga),
    ]
    return tuple(
        f"{card.title}: {card.choice or ('On' if card.on else 'Off')}" for card in cards
    )


def _books(saga: Saga) -> tuple[BookRow, ...]:
    cards = scs.book_cards(saga)
    sheets = scs.book_sheets(saga, cards)
    rows = []
    for card in cards:
        book = sheets[card.book]
        state = _state(book)
        if state:
            rows.append(BookRow(card.title, state, _lines(book)))
    return tuple(rows)


def _state(book: scs.BookSheet) -> str:
    if book.card.state == scs.OUT_OF_PLAY:
        return ""
    if book.card.book == sourcebooks.CORE:
        return ALWAYS
    if any(c.state == scs.OFF for c in book.content):
        return PARTIAL
    rules, total = _rules_on(book), _rules_total(book)
    if book.card.state == scs.CONTENT_ONLY or (total and not rules):
        return CONTENT
    return IN_PLAY if rules == total else PARTIAL


def _rules_total(book: scs.BookSheet) -> int:
    return sum(len(group.cards) for group in book.rules)


def _rules_on(book: scs.BookSheet) -> int:
    if book.card.state == scs.CONTENT_ONLY:
        return 0
    return sum(card.on for group in book.rules for card in group.cards)


def _lines(book: scs.BookSheet) -> tuple[str, ...]:
    total = _rules_total(book)
    rules = [f"{_rules_on(book)} of {total} rules and systems on"] if total else []
    return (
        *rules,
        *(
            f"{c.label}: {c.count_text}{' (off)' if c.state == scs.OFF else ''}"
            for c in book.content
        ),
    )
