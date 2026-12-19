"""Saved Saga Settings: the storyguide's books, rule choices and Saga
Settings options, saved on this computer (in the app settings) for a new
saga to start from, or to load onto the open saga. One set per computer.

A saga's own things stay its own: its name, sources, house rules, Ruling
Templates, traditions and hidden entries aren't saved.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, TypedDict, get_args, get_type_hints

from . import book_content, sourcebooks
from .models import Saga
from .models.common import is_one_of
from .rules import options as rule_options
from .settings import load_settings, save_settings, update_settings

KEY = "saved_saga_settings"

SAVED_FIELDS = (
    "who_rolls",
    "puissant_limits",
    "keep_season_records",
    "harvest_vis_by_hand",
    "unplanned_magi",
    "unplanned_companions",
    "unplanned_grogs",
    "notify_npc_unplanned",
    "story_flaw_years",
    "medallions",
)


class SavedEntry(TypedDict):
    """The settings as app_settings.json keeps them; `saved` reads them
    into a `Saved`, checking each value."""

    saved_on: str
    books_in_play: list[str] | None
    content_only: list[str]
    book_content_off: dict[str, list[str]]
    rule_options: dict[str, bool]
    general: dict[str, Any]


@dataclass(frozen=True)
class Saved:
    saved_on: date
    books_in_play: list[str] | None
    content_only: list[str] = field(default_factory=list)
    book_content_off: dict[str, list[str]] = field(default_factory=dict)
    rule_options: dict[str, bool] = field(default_factory=dict)
    general: dict[str, Any] = field(default_factory=dict)


def save(saga: Saga, today: date) -> None:
    """Save `saga`'s settings as the ones new sagas start from."""
    books = None if saga.books_in_play is None else _supplements(saga.books_in_play)
    entry: SavedEntry = {
        "saved_on": today.isoformat(),
        "books_in_play": None if books == list(sourcebooks.SUPPLEMENTS) else books,
        "content_only": _supplements(saga.content_only),
        "book_content_off": {k: list(v) for k, v in saga.book_content_off.items()},
        "rule_options": dict(saga.rule_options),
        "general": {key: getattr(saga, key) for key in SAVED_FIELDS},
    }
    update_settings(**{KEY: entry})


def clear() -> None:
    """Forget the saved settings: new sagas start with the Definitive
    Edition alone."""
    save_settings({k: v for k, v in load_settings().items() if k != KEY})


def saved() -> Saved | None:
    """The saved settings, or None when there are none or they can't be
    read. A book, content list, rule or setting this copy of the app
    doesn't know is left out, as is a setting's value it can't take."""
    entry = load_settings().get(KEY)
    if not isinstance(entry, dict) or not isinstance(entry.get("saved_on"), str):
        return None
    try:
        saved_on = date.fromisoformat(entry["saved_on"])
    except ValueError:
        return None
    books = entry.get("books_in_play", [])
    off = entry.get("book_content_off")
    rules = entry.get("rule_options")
    general = entry.get("general")
    return Saved(
        saved_on=saved_on,
        books_in_play=None if books is None else _supplements(books),
        content_only=_supplements(entry.get("content_only")),
        book_content_off={
            book: lists
            for book, value in (off.items() if isinstance(off, dict) else ())
            if book in sourcebooks.SOURCEBOOKS
            and (lists := [k for k in book_content.LISTS if k in _strings(value)])
        },
        rule_options=rule_options.normalized(
            {k: v for k, v in rules.items() if isinstance(v, bool)}
            if isinstance(rules, dict)
            else {}
        ),
        general={
            key: value
            for key, value in (general.items() if isinstance(general, dict) else ())
            if key in SAVED_FIELDS and _takes(key, value)
        },
    )


def _strings(value: object) -> list[str]:
    return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []


def _supplements(value: object) -> list[str]:
    known = set(_strings(value))
    return [book for book in sourcebooks.SUPPLEMENTS if book in known]


_HINTS = get_type_hints(Saga)


def _takes(key: str, value: object) -> bool:
    hint = _HINTS[key]
    if words := get_args(hint):
        return is_one_of(value, words)
    if hint is int:
        return type(value) is int and value >= 0
    return type(value) is hint


def load(saga: Saga) -> None:
    """Put the saved settings, if there are any, on `saga`: a new saga
    starts from them, and Load Saved Settings puts them on the open one.
    The saga's own sources and a pack's books keep their place, with their
    content lists and rule choices."""
    found = saved()
    if found is not None:
        put(saga, found)


def put(saga: Saga, found: Saved) -> None:
    """Put the settings `found` on `saga`, as `load` says."""
    sources = sourcebooks.saga_sources(saga)
    chosen = sources if saga.books_in_play is None else saga.books_in_play
    own = [book for book in chosen if book in sources]
    books = (
        sourcebooks.SUPPLEMENTS if found.books_in_play is None else found.books_in_play
    )
    saga.books_in_play = sourcebooks.normalized(
        [*books, *saga.pack_books, *own], sources
    )
    kept = {*sources, *saga.pack_books}
    saga.content_only = [
        *(b for b in found.content_only if b not in saga.pack_books),
        *(b for b in saga.content_only if b in kept),
    ]
    saga.book_content_off = {
        **{k: v for k, v in saga.book_content_off.items() if k in kept},
        **{k: list(v) for k, v in found.book_content_off.items() if k not in kept},
    }
    saga.rule_options = {
        **{
            key: on
            for key, on in saga.rule_options.items()
            if key in rule_options.OPTIONS_BY_KEY
            and rule_options.OPTIONS_BY_KEY[key].book in kept
        },
        **{
            key: on
            for key, on in found.rule_options.items()
            if rule_options.OPTIONS_BY_KEY[key].book not in kept
        },
    }
    for key, value in found.general.items():
        setattr(saga, key, value)
