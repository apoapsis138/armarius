"""Each catalog's standard filters and headings, declared once and drawn
by the desktop as a filter bar over a catalog picker, with the words
every bar shares.

A filter is one of three kinds, each saying which entries pass it from
the entry's value for it (commands.Choice.facets) and what is wanted: a
`Facet` (one value per entry, chosen from those the entries have), a
`LevelRange` (from and to) and a `Tick` (only the entries that have it).
Show everything, the fourth, is the picker's own (commands.Choose.others).

`CATALOGS` is the registry: a catalog picker (commands.Choose of kind
CATALOG) takes its filters, in bar order, and its headings from its
catalog's entry here, and never names its own (Choose refuses them).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, ClassVar, NamedTuple

from .arts import FORMS, TECHNIQUES

#: A facet with at most this many values is drawn as chips; with more,
#: as a drop-down.
CHIPS_AT_MOST = 4

#: What a list says when its search and filters leave nothing.
NOTHING_MATCHES = "Nothing matches: clear the filters or tick Show everything."
#: What a list with no Show everything says when nothing is left.
NOTHING_MATCHES_ALL_SHOWN = "Nothing matches: clear the filters."
#: What a list with no filters says when its search leaves nothing.
NOTHING_MATCHES_UNFILTERED = "Nothing matches."
#: What a list with Show everything but no filters says.
NOTHING_MATCHES_SHOW_MORE = "Nothing matches: tick Show everything."


def nothing_matches(can_show_more: bool, filtered: bool = True) -> str:
    """What a list says when nothing is left, naming Show everything only
    where it would list more (the list has it, not yet ticked), and the
    filters only where one is chosen (`filtered`: not with every filter at
    any, nor on Find, which has none)."""
    if not filtered:
        return (
            NOTHING_MATCHES_SHOW_MORE if can_show_more else NOTHING_MATCHES_UNFILTERED
        )
    return NOTHING_MATCHES if can_show_more else NOTHING_MATCHES_ALL_SHOWN


def nothing_listed(
    *,
    narrowed: bool,
    can_show_more: bool,
    filtered: bool,
    own: str = "",
    listed: int = 0,
    records: int = 0,
    problem: str = "",
) -> str:
    """What a picker says under its list ("" for nothing). Nothing
    while a record is listed (`records`). Else the filters' `problem`
    where they have one (a level range from above its end: no filter
    cleared or Show everything ticked would mend it); with words typed or
    a filter chosen (`narrowed`), nothing_matches, naming the filters
    where one is chosen (`filtered`); else, where Show everything would
    list more, to tick it; else the list's `own` sentence naming what's
    missing ("Every entry is hidden already."). A list showing only actions
    (`listed`, no records) says its own sentence or nothing; an empty one
    without a sentence says NOTHING_MATCHES_UNFILTERED."""
    if records:
        return ""
    if problem:
        return problem
    if narrowed:
        return nothing_matches(can_show_more, filtered)
    if can_show_more:
        return NOTHING_MATCHES_SHOW_MORE
    if listed:
        return own
    return own or NOTHING_MATCHES_UNFILTERED


#: Why Show everything marks an entry: its book isn't in play.
OUT_OF_PLAY = "book not in play"
#: Why Show everything marks an entry: the saga hides it.
HIDDEN_HERE = "hidden in this saga"
#: Why Show everything marks an entry of the saga's own: it cites one of
#: the saga's own sources, out of play.
SOURCE_OUT_OF_PLAY = "source not in play"


class Option(NamedTuple):
    """One value a facet offers: the `words` a filter bar shows for it and
    the `value` chosen, the same but for a record's id ("Covenant:
    Fengheld" for "covenant:north")."""

    words: str
    value: str


@dataclass(frozen=True)
class Facet:
    """A filter with one value per entry, chosen from the values the
    entries have: `order` first, in its order, then the others A-Z if
    `alphabetical`, else in the order the entries first have them.
    `chips` False: always a drop-down, its values too long for chips (a
    book's whole title). `any_words`: its words with nothing chosen,
    where "Any" and its name read badly ("Any source", not "Any from")."""

    name: str
    order: tuple[str, ...] = ()
    alphabetical: bool = False
    chips: bool = True
    any_words: str = ""

    #: Nothing chosen: every entry passes.
    blank: ClassVar[Any] = None

    @property
    def prompt(self) -> str:
        """Its drop-down's words with nothing chosen: its own, else "Any"
        and its name (any_label)."""
        return self.any_words or any_label(self.name)

    def values(
        self, found: Iterable[str], words: Mapping[str, str] | None = None
    ) -> list[str]:
        """The values offered, from those the entries have (`found`), A-Z
        by their `words` where a value is an id (filter_state.facet_words)."""
        named = words or {}
        present = list(dict.fromkeys(v for v in found if v))
        ranked = [v for v in self.order if v in present]
        rest = [v for v in present if v not in ranked]
        if self.alphabetical:
            rest.sort(key=lambda v: named.get(v, v).lower())
        return ranked + rest

    def passes(self, value: str, wanted: str | None) -> bool:
        return wanted is None or value == wanted

    def problem(self, wanted: str | None) -> str:
        """What is wrong with what is wanted: nothing, for a facet."""
        return ""

    def shows(self, values: list[str]) -> bool:
        """Whether this facet, offering `values`, is drawn at all: one of
        a single value (every Virtue on Add a Virtue) is hidden, and wants
        any. Choosing it would narrow nothing where every entry has a value
        for it; it would only leave out an entry that has none."""
        return len(values) > 1

    def draws_as_chips(self, values: list[str]) -> bool:
        """Whether this facet, offering `values`, is drawn as chips
        rather than a drop-down: never if declared so, else by their
        number (as_chips)."""
        return self.chips and as_chips(values)

    def restore(self, saved: object, offered: Sequence[Option]) -> str | None:
        """What was wanted, read back (from the settings file or a
        picker's memory) over what is `offered` now: a value no longer
        offered (a book out of play) is any. A record's words, as a facet
        saved before it kept ids, find the one record they name, and none
        when two share them (each now told apart by its words)."""
        if not isinstance(saved, str):
            return None
        if any(option.value == saved for option in offered):
            return saved
        named = [option.value for option in offered if option.words == saved]
        return named[0] if len(named) == 1 else None


#: What a bar says, in place of its count, while a level range's lowest
#: level is above its highest.
REVERSED_RANGE = "The lowest level is above the highest."

#: The lowest and highest level either end of a level range takes: a
#: figure typed outside them is taken as the nearer.
LOWEST_LEVEL, HIGHEST_LEVEL = 0, 100


@dataclass(frozen=True)
class LevelRange:
    """A filter on a level from one figure to another, either end open
    (None), each end from `lowest` to `highest` (spell levels unless
    declared otherwise: a Diary's years), stepped by `step`. An entry
    with no level (a General spell, which "may be learned at any level",
    ArM5 DE p. 313) passes whatever is set, unless `any_level` is False: a
    spell known is known at one level alone (DE p. 314), so a known one
    with no level recorded passes only an open range. A range from above
    its end (`problem`, saying `backwards`) passes nothing. `fitted`: the
    bar's From and To run over the entries' own figures (a Diary's years),
    not from `lowest` to `highest`."""

    name: str
    any_level: bool = True
    lowest: int = LOWEST_LEVEL
    highest: int = HIGHEST_LEVEL
    step: int = 5
    backwards: str = REVERSED_RANGE
    fitted: bool = False

    blank: ClassVar[Any] = (None, None)

    def clamp(self, typed: int) -> int:
        """A figure typed for an end, kept to `lowest` to `highest`."""
        return max(self.lowest, min(self.highest, typed))

    def span(self, values: Iterable[str]) -> tuple[int, int]:
        """The lowest and highest figure the bar's From and To offer, given
        the entries' `values`: `lowest` to `highest`, or, `fitted`, the
        entries' own first and last (a Diary's years), kept to those."""
        found = [
            self.clamp(int(value))
            for value in values
            if self.fitted and value.lstrip("-").isdigit()
        ]
        return (min(found), max(found)) if found else (self.lowest, self.highest)

    def passes(self, value: str, wanted: tuple[int | None, int | None]) -> bool:
        low, high = wanted
        if self.problem(wanted):
            return False
        if not value.lstrip("-").isdigit():
            return self.any_level or wanted == self.blank
        level = int(value)
        return (low is None or level >= low) and (high is None or level <= high)

    def problem(self, wanted: tuple[int | None, int | None]) -> str:
        """What is wrong with what is wanted: its lowest figure above its
        highest (`backwards`), which passes nothing, a General spell
        neither; else nothing."""
        low, high = wanted
        return (
            self.backwards
            if low is not None and high is not None and low > high
            else ""
        )

    def restore(
        self, saved: object, offered: Sequence[Option]
    ) -> tuple[int | None, int | None]:
        """What was wanted, read back (a [from, to] pair, from the
        settings file or a picker's memory), an end outside `lowest` to
        `highest` taken as the nearer (clamp); anything else is any."""
        if not isinstance(saved, list | tuple) or len(saved) != 2:
            return self.blank
        low, high = saved
        if not all(_level_or_none(end) for end in (low, high)):
            return self.blank
        return (
            None if low is None else self.clamp(low),
            None if high is None else self.clamp(high),
        )


@dataclass(frozen=True)
class Tick:
    """A filter ticked to list only the entries that have it (a value
    for it at all): Ritual."""

    name: str

    blank: ClassVar[Any] = False

    def passes(self, value: str, wanted: bool) -> bool:
        return not wanted or bool(value)

    def problem(self, wanted: bool) -> str:
        """What is wrong with what is wanted: nothing, for a tick."""
        return ""

    def restore(self, saved: object, offered: Sequence[Option]) -> bool:
        """What was wanted, read back (from the settings file or a
        picker's memory)."""
        return saved if isinstance(saved, bool) else False


def _level_or_none(end: object) -> bool:
    """Whether a saved end of a level range is a level, or open (None)."""
    return end is None or (isinstance(end, int) and not isinstance(end, bool))


Filter = Facet | LevelRange | Tick


def problem(filters: Sequence[Filter], chosen: Mapping[str, Any]) -> str:
    """What is wrong with the filters chosen (each kind's `problem`; a bar
    says it where its count goes): the first filter's that has one, else
    ""."""
    for each in filters:
        said = each.problem(chosen.get(each.name, each.blank))
        if said:
            return said
    return ""


@dataclass(frozen=True)
class CatalogFilters:
    """A catalog's standard filters, in bar order, and the filter whose
    value heads its list ("" for A-Z with no headings)."""

    filters: tuple[Filter, ...]
    headings: str = ""


#: The spells catalog's filters (the names its entries' facets use; Type
#: as the Virtues & Flaws').
TECHNIQUE, FORM, LEVEL, BOOK = "Technique", "Form", "Level", "Book"

#: The filter a record picker offers when its entries mix kinds (a
#: magus, a companion and a grog), from each entry's value for it.
KIND = "Kind"

#: The Virtues & Flaws catalog's filters (the names its entries' facets
#: use; Book as the spells').
TYPE, TIER, CATEGORY = "Type", "Tier", "Category"

#: A spell's type: Ritual or Formulaic, "either type of spell" (ArM5 DE
#: p. 213; Errata p. 10), each its own chip so either can be listed alone.
RITUAL, FORMULAIC = "Ritual", "Formulaic"

#: The core book's Virtue and Flaw categories, in its order (DE Chapter
#: 4), offered before the supplements' own, A-Z.
CORE_CATEGORIES: tuple[str, ...] = (
    "General",
    "Hermetic",
    "Supernatural",
    "Social Status",
    "Personality",
    "Story",
    "Tainted",
)

#: The Ability categories in the book's order (DE p. 158), then Hedge
#: Magic's Hedge Arts.
ABILITY_CATEGORIES: tuple[str, ...] = (
    "General",
    "Academic",
    "Arcane",
    "Martial",
    "Supernatural",
    "Hedge Art",
)

#: The Boon and Hook categories in the book's order (Covenants p. 6).
BOON_HOOK_CATEGORIES: tuple[str, ...] = (
    "Site",
    "Fortifications",
    "Resources",
    "Residents",
    "External Relations",
    "Surroundings",
)

#: The laboratory Virtue and Flaw categories in the book's order:
#: Structure (Covenants p. 113), Outfittings (p. 115), Supernatural
#: (p. 117).
LAB_CATEGORIES: tuple[str, ...] = ("Structure", "Outfittings", "Supernatural")

#: Every catalog's Book filter: the books by title, A-Z, always a
#: drop-down, as a title is too long for a chip.
BOOK_FACET = Facet(BOOK, alphabetical=True, chips=False)

#: The spells' filters, in bar order: a spell picker's, and a spell
#: template picker's after From.
WITHIN_LAB = "Within their Lab Total"

SPELL_FILTERS: tuple[Filter, ...] = (
    Facet(TECHNIQUE, TECHNIQUES),
    Facet(FORM, FORMS),
    LevelRange(LEVEL),
    Facet(TYPE, (RITUAL, FORMULAIC)),
    BOOK_FACET,
)

#: A spell template picker's own filter, which heads it: whether the
#: magus knows the spell already or it is any other.
FROM = "From"

#: Each catalog's filters and headings, by the catalog a picker names
#: (commands.Choose.catalog): every catalog a picker names has an entry,
#: one with no filters too (a guard test checks).
CATALOGS: dict[str, CatalogFilters] = {
    "activities": CatalogFilters((Facet(TYPE), BOOK_FACET), headings=TYPE),
    "abilities": CatalogFilters(
        (Facet(CATEGORY, ABILITY_CATEGORIES, alphabetical=True), BOOK_FACET)
    ),
    "boons_hooks": CatalogFilters(
        (
            Facet(TIER, ("Minor", "Major", "Free")),
            Facet(CATEGORY, BOON_HOOK_CATEGORIES, alphabetical=True),
            BOOK_FACET,
        ),
    ),
    # A laboratory's are Virtues or Flaws (Covenants p. 113), Minor, Major
    # or Free as a character's (p. 109); its categories in the book's order.
    "lab_virtues_flaws": CatalogFilters(
        (
            Facet(TYPE, ("Virtue", "Flaw")),
            Facet(TIER, ("Minor", "Major", "Free")),
            Facet(CATEGORY, LAB_CATEGORIES),
            BOOK_FACET,
        ),
    ),
    "shapes_materials": CatalogFilters((BOOK_FACET,)),
    "virtues_flaws": CatalogFilters(
        (
            Facet(TYPE, ("Virtue", "Flaw", "Quality", "Inferiority")),
            Facet(TIER, ("Minor", "Major", "Free")),
            Facet(CATEGORY, CORE_CATEGORIES, alphabetical=True),
            BOOK_FACET,
        ),
    ),
    # Catalogs with no filters: A-Z, search alone.
    **{
        name: CatalogFilters(())
        for name in (
            "childhoods",
            "covenant_situations",
            "goods",
            "neighbour_kinds",
            "traditions",
            "training_packages",
        )
    },
    "creation_spells": CatalogFilters(
        (*SPELL_FILTERS, Tick(WITHIN_LAB)), headings=FORM
    ),
    "spells": CatalogFilters(SPELL_FILTERS, headings=FORM),
    "spell_templates": CatalogFilters(
        (Facet(FROM, any_words="Any source"), *SPELL_FILTERS), headings=FROM
    ),
    "spell_guidelines": CatalogFilters(
        (Facet(TECHNIQUE, TECHNIQUES), Facet(FORM, FORMS), BOOK_FACET),
        headings=FORM,
    ),
}


def as_chips(values: list[str]) -> bool:
    """Whether a facet offering `values` is drawn as chips (2 to
    CHIPS_AT_MOST of them) rather than a drop-down."""
    return 2 <= len(values) <= CHIPS_AT_MOST


#: The game's terms a filter may be named for, which keep their capital
#: in the bar's words ("Any Form", "Any Tribunal", "Any Book"); every
#: other word a filter is named for is lower case there ("Any region",
#: "Any type"). Art and House are listed though no filter is named for
#: them, so one that is keeps its capital from the start.
GAME_TERMS: frozenset[str] = frozenset(
    {TECHNIQUE, FORM, BOOK, "Art", "Tribunal", "House"}
)
_GAME_TERMS_BY_LOWER = {term.lower(): term for term in GAME_TERMS}


def any_label(name: str) -> str:
    """A filter's words with nothing chosen, capitalising only a game
    term (GAME_TERMS): "Any Form", "Any Tribunal", but "Any region"."""
    words = (_GAME_TERMS_BY_LOWER.get(w.lower(), w.lower()) for w in name.split())
    return " ".join(("Any", *words))


#: A label's part in brackets at its end, which tells two records of one
#: name apart ("Covenant: Rabenstein (2)").
_BRACKETED_END = re.compile(r" \([^()]*\)$")


def cut_label(words: str, width: int) -> str:
    """`words` cut to `width` characters where they are longer, by an
    ellipsis in the middle, so the start and the end both show; a part in
    brackets at the end (the "(2)" telling two of one name apart) is kept
    whole, and the words before it cut, where they keep 3 characters."""
    if len(words) <= width:
        return words
    end = _BRACKETED_END.search(words)
    if end is not None and width - len(end.group()) >= 3:
        return _cut_middle(words[: end.start()], width - len(end.group())) + end.group()
    return _cut_middle(words, width)


def _cut_middle(words: str, width: int) -> str:
    """`words` cut to `width` by an ellipsis in the middle."""
    if len(words) <= width:
        return words
    if width <= 0:
        return ""
    kept = width - 1
    left, right = (kept + 1) // 2, kept // 2
    return words[:left] + "…" + (words[-right:] if right else "")


def count(shown: int, total: int) -> str:
    """How many entries a list shows of those it has: "312 of 1,319"."""
    return f"{shown:,} of {total:,}"
