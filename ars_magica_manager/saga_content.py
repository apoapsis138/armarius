"""What the Saga Content view manages -- no UI in here: the books in play,
the saga's own sources, and the shared catalogs (or single entries) the
saga hides.

The catalogs a saga can hide are a registry, one entry per catalog in the
style of the activity registry: its label and how to list its shared
entries, so the view and the hide picker treat every catalog alike and a
new catalog is one entry. Which kind of entry each holds is
catalog.SAGA_CATALOG_KINDS, where the pickers' hidden() check lives.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from . import catalog, sourcebooks, traditions
from . import house_rules as hr
from .markup import escape, fit, markdown_text
from .models import Saga, SagaSource, TraditionDef


@dataclass(frozen=True)
class SagaCatalog:
    """One shared catalog a saga can hide, whole or entry by entry."""

    key: str
    label: str
    #: Every shared entry (the saga's own entries left out).
    shared: Callable[[], Sequence[Any]]


def _shared(load: Callable[[], Sequence[Any]]) -> Callable[[], list[Any]]:
    """The entries `load` lists, less the saga's own ones (the user-made
    entries use_saga merges into the Virtue/Flaw, Lab Virtue/Flaw and
    Boon/Hook catalogs)."""

    def shared() -> list[Any]:
        return [e for e in load() if not e.id.startswith("custom_")]

    return shared


CATALOGS: dict[str, SagaCatalog] = {
    c.key: c
    for c in (
        SagaCatalog(
            "virtues_flaws",
            "Virtues & Flaws",
            _shared(catalog.load_virtue_flaw_catalog),
        ),
        SagaCatalog(
            "lab_virtues_flaws",
            "Laboratory Virtues & Flaws",
            _shared(catalog.load_lab_virtue_flaw_catalog),
        ),
        SagaCatalog(
            "boons_hooks",
            "Boons & Hooks",
            _shared(catalog.load_covenant_boon_hook_catalog),
        ),
        SagaCatalog("abilities", "Abilities", _shared(catalog.load_ability_catalog)),
        SagaCatalog("spells", "Spells", catalog.load_spell_catalog),
        SagaCatalog(
            "shapes_materials",
            "Shapes & Materials",
            catalog.load_shape_material_catalog,
        ),
        SagaCatalog("goods", "Goods", _shared(catalog.load_goods_catalog)),
    )
}
assert CATALOGS.keys() == catalog.SAGA_CATALOG_KINDS.keys()


# -------------------------------------------------------------- books in play


def every_book(saga: Saga) -> list[str]:
    """Every book the saga can have in play, in order: the core book, the
    supplements, then the saga's own sources."""
    return [sourcebooks.CORE, *sourcebooks.SUPPLEMENTS, *sourcebooks.saga_sources(saga)]


def is_in_play(saga: Saga, book: str) -> bool:
    return sourcebooks.chosen(saga, book)


def set_books_in_play(saga: Saga, ticked: Iterable[str]) -> None:
    """Put the `ticked` supplements and sources in play, and every other
    one out (the core book is always in play)."""
    saga.books_in_play = sourcebooks.normalized(ticked, sourcebooks.saga_sources(saga))
    saga.content_only = [b for b in saga.content_only if is_in_play(saga, b)]
    catalog.use_saga(saga)


BookState = Literal["In play", "Content only", "Out of play"]
IN_PLAY: BookState = "In play"
CONTENT_ONLY: BookState = "Content only"
OUT_OF_PLAY: BookState = "Out of play"

#: Each state as the two saved flags (in `books_in_play`, in
#: `content_only`): its content offered and its rules applying, its
#: content offered alone, or neither.
_FLAGS: dict[BookState, tuple[bool, bool]] = {
    IN_PLAY: (True, False),
    CONTENT_ONLY: (True, True),
    OUT_OF_PLAY: (False, False),
}
_STATES: dict[tuple[bool, bool], BookState] = {
    flags: state for state, flags in _FLAGS.items()
}


def as_state(word: str) -> BookState:
    """The state named `word`; ValueError for any other word."""
    for state in _FLAGS:
        if state == word:
            return state
    raise ValueError(f"No book state {word!r}")


def book_state(saga: Saga, book: str) -> BookState:
    in_play = is_in_play(saga, book)
    return _STATES[in_play, in_play and book in saga.content_only]


def settled_state(own: bool, wanted: BookState) -> BookState:
    """The state a book goes to when set to `wanted`: a saga source (`own`)
    has no Content only, and goes In play."""
    return IN_PLAY if own and wanted == CONTENT_ONLY else wanted


def set_book_states(saga: Saga, states: Mapping[str, BookState]) -> None:
    """Set each book in `states` to its state, leaving the others as they
    are (the core book is always in play, and a pack's book stays so)."""
    own = sourcebooks.saga_sources(saga)
    every = [b for b in every_book(saga) if b != sourcebooks.CORE]
    flags = {
        b: _FLAGS[
            book_state(saga, b)
            if b in saga.pack_books or b not in states
            else settled_state(b in own, states[b])
        ]
        for b in every
    }
    saga.content_only = [b for b in every if flags[b][1]]
    set_books_in_play(saga, [b for b in every if flags[b][0]])


# ------------------------------------------------------------- saga sources


def source_problem(
    saga: Saga, values: dict[str, Any], existing: SagaSource | None = None
) -> str | None:
    """What's wrong with a source form's values, if anything."""
    taken = [s.abbreviation for s in saga.sources if s is not existing]
    return sourcebooks.source_problem(values.get("abbreviation") or "", taken) or None


def add_source(saga: Saga, values: dict[str, Any]) -> SagaSource:
    """Add a source of the saga's own; it starts in play."""
    source = SagaSource(
        abbreviation=values["abbreviation"].strip(),
        title=(values.get("title") or "").strip(),
    )
    saga.sources.append(source)
    if saga.books_in_play is not None:
        saga.books_in_play.append(source.abbreviation)
    catalog.use_saga(saga)
    return source


def update_source(saga: Saga, source: SagaSource, values: dict[str, Any]) -> None:
    """Change a source; a new abbreviation is carried to everything citing
    it (hr.recite: House Rules, spells, goods, cults) and to the books in
    play."""
    old = source.abbreviation
    new = values["abbreviation"].strip()
    source.title = (values.get("title") or "").strip()
    if new != old:
        hr.recite(saga, old, new)
        if saga.books_in_play is not None:
            saga.books_in_play = [new if b == old else b for b in saga.books_in_play]
        if old in saga.book_content_off:
            saga.book_content_off[new] = saga.book_content_off.pop(old)
        source.abbreviation = new
    catalog.use_saga(saga)


def remove_source(saga: Saga, source: SagaSource) -> None:
    """Remove a source nothing cites (see hr.citing)."""
    saga.sources.remove(source)
    if saga.books_in_play is not None:
        saga.books_in_play = [b for b in saga.books_in_play if b != source.abbreviation]
    saga.book_content_off.pop(source.abbreviation, None)
    catalog.use_saga(saga)


# ----------------------------------------------------------------- catalogs


def hidden_ids(saga: Saga, key: str) -> list[str]:
    return list(saga.hidden_entries.get(key, []))


def set_catalog_shown(saga: Saga, key: str, shown: bool) -> None:
    """Offer the shared catalog `key` in the saga's pickers, or not (its
    user-made entries are always offered)."""
    hidden = [k for k in saga.hidden_catalogs if k != key]
    if not shown:
        hidden.append(key)
    saga.hidden_catalogs = [k for k in CATALOGS if k in hidden]
    catalog.use_saga(saga)


def hide_entry(saga: Saga, key: str, entry_id: str) -> None:
    ids = hidden_ids(saga, key)
    if entry_id not in ids:
        saga.hidden_entries[key] = [*ids, entry_id]
    catalog.use_saga(saga)


def show_entry(saga: Saga, key: str, entry_id: str) -> None:
    ids = [i for i in hidden_ids(saga, key) if i != entry_id]
    if ids:
        saga.hidden_entries[key] = ids
    else:
        saga.hidden_entries.pop(key, None)
    catalog.use_saga(saga)


def hidden_entries(saga: Saga) -> list[tuple[str, Any]]:
    """The single entries the saga hides, as (catalog key, entry), by
    catalog then name. An id no longer in its catalog is left out."""
    found: list[tuple[str, Any]] = []
    for key, info in CATALOGS.items():
        ids = set(hidden_ids(saga, key))
        if ids:
            entries = [e for e in info.shared() if e.id in ids]
            found += [(key, e) for e in sorted(entries, key=lambda e: e.name)]
    return found


# --------------------------------------------------------------------- text

_ABBR_WIDTH = 10
_TITLE_WIDTH = 48
_LABEL_WIDTH = 28
_COUNT_WIDTH = 8


def _column(text: str, width: int) -> str:
    return text.ljust(width)


def _dim(text: str, width: int) -> str:
    """A column's text, dimmed (padded first, so the markup takes no room)."""
    return f"[dim]{text.ljust(width)}[/]"


def book_row(saga: Saga, book: str) -> str:
    """One row of the Books in Play list (markup)."""
    if book == sourcebooks.CORE:
        mark = _column("always", 8)
    else:
        mark = _column("yes", 8) if is_in_play(saga, book) else _dim("no", 8)
    title = sourcebooks.title_of(book, saga)
    own = book in sourcebooks.saga_sources(saga)
    return (
        f"{mark} {escape(fit(book, _ABBR_WIDTH))} "
        f"{escape(fit(title, _TITLE_WIDTH)).rstrip()}"
        + ("  [dim](the saga's own)[/]" if own else "")
    )


def book_detail(saga: Saga, book: str | None) -> str:
    if book is None:
        return "[dim]Choose a book or source for its details; e picks the books.[/]"
    title = sourcebooks.title_of(book, saga)
    lines = [f"[b]{escape(title)}[/] ({escape(book)})"]
    if book == sourcebooks.CORE:
        lines.append("The core book: always in play.")
    else:
        lines.append(f"{book_state(saga, book)}.")
    if book in sourcebooks.saga_sources(saga):
        cited = hr.citing(saga, book)
        lines.append(
            f"The saga's own source, cited by {len(cited)} House "
            f"Rule{'s' if len(cited) != 1 else ''}."
        )
    return "\n".join(lines)


def traditions_title(saga: Saga) -> str:
    """The section's title: how many traditions of the books in play the
    saga offers."""
    shown = traditions.in_play(saga)
    on = sum(1 for t in shown if traditions.is_on(saga, t.id))
    return f"Traditions Offered ({on} of {len(shown)})"


def _tradition_adds(tradition: TraditionDef) -> str:
    """What a tradition adds, in plain words ("35 Abilities and Arts, 1
    Virtue"), the zeros left out."""

    def counted(number: int, one: str, many: str) -> str:
        return f"{number} {one if number == 1 else many}"

    scripts = tradition.initiation.scripts if tradition.initiation else []
    parts = [
        (len(tradition.abilities), "Ability or Art", "Abilities and Arts"),
        (len(tradition.virtues), "Virtue", "Virtues"),
        (len(tradition.activities), "season of its own", "seasons of its own"),
        (len(scripts), "Initiation Script", "Initiation Scripts"),
    ]
    return ", ".join(counted(*part) for part in parts if part[0])


def tradition_text(saga: Saga, tradition: TraditionDef) -> str:
    """A tradition's details: what it is, what it adds, and whether it is
    offered."""
    book = traditions.book_of(tradition, saga)
    if not is_in_play(saga, book):
        offered = (
            f"Not offered while {sourcebooks.title_of(book, saga) or book} is "
            "out of play: put it in play on Books in Play."
        )
    elif traditions.is_on(saga, tradition.id):
        offered = "Offered: characters can join it."
    else:
        offered = "Not offered: turn it on to let characters join it."
    adds = _tradition_adds(tradition)
    note = tradition.realm_note
    return "\n".join(
        [
            f"[b]{escape(tradition.name)}[/] "
            f"({escape(sourcebooks.titles(tradition.source))}, "
            f"{traditions.type_line(tradition)})",
            escape(tradition.description),
            *([escape(note)] if note else []),
            *([f"[b]Adds:[/] {escape(adds)}"] if adds else []),
            offered,
        ]
    )


def source_detail(saga: Saga, source: SagaSource) -> str:
    cited = hr.citing(saga, source.abbreviation)
    state = book_state(saga, source.abbreviation)
    lines = [
        f"[b]{escape(source.title or source.abbreviation)}[/] "
        f"({escape(source.abbreviation)})",
        f"{state}. Cited by: "
        + (escape(hr.cited_names(cited)) if cited else "(no entry yet)"),
    ]
    return "\n".join(lines)


def catalog_row(saga: Saga, key: str) -> str:
    info = CATALOGS[key]
    shown = key not in saga.hidden_catalogs
    return (
        f"{escape(fit(info.label, _LABEL_WIDTH))} "
        f"{_column('yes', 8) if shown else _dim('no', 8)} "
        f"{len(info.shared()):>{_COUNT_WIDTH}} "
        f"{len(hidden_ids(saga, key)):>{_COUNT_WIDTH}}"
    )


def catalog_detail(saga: Saga, key: str) -> str:
    info = CATALOGS[key]
    shown = key not in saga.hidden_catalogs
    lines = [
        f"[b]{escape(info.label)}[/]",
        f"{len(info.shared())} shared entries; "
        + (
            "offered in this saga's pickers."
            if shown
            else "not offered: pickers list only the saga's own entries "
            "(F3 shows the others)."
        ),
        f"Single entries hidden: {len(hidden_ids(saga, key))}.",
    ]
    return "\n".join(lines)


def hidden_detail(chosen: tuple[str, Any]) -> str:
    key, entry = chosen
    lines = [
        f"[b]{escape(entry.name)}[/]",
        f"{CATALOGS[key].label}, from {escape(getattr(entry, 'source', '') or '?')}"
        ". Hidden in this saga.",
    ]
    description = getattr(entry, "description", "") or ""
    if description.strip():
        lines += ["", markdown_text(description.strip())]
    return "\n".join(lines)
