"""The figures a graphical Saga Content page draws, with no UI in here.

The page's text (markup) is in saga_content.py; these are the same facts
as plain values (character_sheet.Fact, cards, covenant_sheet.Table), so
the desktop page can give each its own type.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any, NamedTuple

from .. import (
    bestiary_book,
    book_changes,
    book_content,
    book_kinds,
    book_overviews,
    sourcebooks,
    traditions,
    updates,
)
from .. import house_rules as hr
from .. import own_abilities as oa
from .. import players as pl
from .. import saga_content as sc
from .. import sessions as ss
from .. import spells as spl
from ..markup import and_list, escape, plural
from ..models import AbilityDef, Player, Saga, Spell
from ..models.mystery_cults import is_saga_cult
from ..references import Fact
from ..remote.devices import DeviceBook, devices_path
from ..remote.passcodes import RemotePasscodes, passcodes_path, readiness
from ..rules import activities
from ..rules import options as rule_options
from .covenant import Table

ALWAYS = "Always"
IN_PLAY, CONTENT_ONLY, OUT_OF_PLAY = sc.IN_PLAY, sc.CONTENT_ONLY, sc.OUT_OF_PLAY


def header_facts(saga: Saga) -> list[Fact]:
    every = sc.every_book(saga)
    in_play = sum(1 for b in every if sc.is_in_play(saga, b))
    return [
        Fact("Books in Play", f"{in_play} of {len(every)}"),
        Fact("House Rules", str(len(hr.all_entries(saga)))),
        Fact("The Saga's Spells", str(len(saga.spells))),
        Fact("Hidden Entries", str(len(sc.hidden_entries(saga)))),
    ]


@dataclass(frozen=True)
class BookCard:
    """A book the saga can have in play: its abbreviation, title, whether
    it is in play, whether it is one of the saga's own sources, and what
    it brings (brought), "" for nothing the app counts; `pack` names the
    pack that keeps it In play ("" for none)."""

    book: str
    title: str
    state: str
    own: bool
    brings: str = ""
    pack: str = ""
    in_clash: bool = False
    still_held: str = ""


CLASH_ON_CARD = "A rule clash to settle"
CLASH_NOTE = (
    "These rules are all on, so none of them applies until you untick the ones "
    "you don't want."
)
SHOW_MARKED, SHOW_EVERY = "Show only the marked books", "Show every book"
CLASH_COUNT_TIP = (
    "Rules on one subject are all on, so none of them applies until you untick "
    "the ones you don't want on their book's page."
)


def clashed_books(saga: Saga | None) -> list[str]:
    """The books with a rule in an undecided clash, in the list's order."""
    clashes = rule_options.clashes(saga)
    return list(
        dict.fromkeys(rule_options.book_of(r) for c in clashes for r in c.rules)
    )


def clash_count(saga: Saga) -> str:
    """The Books page's count: "1 rule clash to settle in 1 book"; "" for
    none."""
    to_settle = _to_settle(saga)
    return to_settle and f"{to_settle} in {plural(len(clashed_books(saga)), 'book')}"


def clash_notice(saga: Saga | None) -> str:
    """Settings' line while the open saga has a clash: "1 rule clash to
    settle, in Transforming Mythic Europe"; "" for none."""
    to_settle = _to_settle(saga)
    if saga is None or not to_settle:
        return ""
    titles = [sourcebooks.title_of(b, saga) for b in clashed_books(saga)]
    return f"{to_settle}, in {and_list(titles)}"


def gear_clashes(saga: Saga | None) -> str:
    """The gear's tooltip words while the open saga has a clash: "1 rule
    clash to settle in Ars Saga"; "" for none."""
    to_settle = _to_settle(saga)
    if saga is None or not to_settle:
        return ""
    return f"{to_settle} in {saga.name}"


def _to_settle(saga: Saga | None) -> str:
    clashes = len(rule_options.clashes(saga))
    if not clashes:
        return ""
    return f"{clashes} rule clash{'es' if clashes > 1 else ''} to settle"


@dataclass(frozen=True)
class ClashRule:
    label: str
    brief: str
    #: Its book's title and pages: "Transforming Mythic Europe · p. 103".
    cite: str


@dataclass(frozen=True)
class BookClash:
    heading: str
    rules: tuple[ClashRule, ...]
    #: "Also held: X (LoM p. 9)" for the rules waiting on it; "" for none.
    also_held: str


def book_clashes(saga: Saga, book: str) -> tuple[BookClash, ...]:
    """The undecided clashes a rule of `book` is in, each with every rule
    on its subject, whichever book it is from."""
    return tuple(
        BookClash(
            f"Undecided: {rule_options.SUBJECTS[clash.subject].description}",
            tuple(
                ClashRule(
                    r.label,
                    r.brief,
                    f"{sourcebooks.title_of(rule_options.book_of(r), saga)} · "
                    f"{rule_options.page_cite(r)}",
                )
                for r in clash.rules
            ),
            "Also held: " + ", ".join(rule_options.rule_cited(r) for r in clash.held)
            if clash.held
            else "",
        )
        for clash in rule_options.clashes(saga)
        if any(rule_options.book_of(r) == book for r in clash.rules)
    )


def clash_tip(saga: Saga, system: str) -> str:
    """A clashing rule's tooltip by its tick, naming the rules it clashes
    with; "" for a rule in no clash."""
    rivals = [
        rule
        for clash in rule_options.clashes(saga)
        if any(r.system == system for r in clash.rules)
        for rule in clash.rules
        if rule.system != system
    ]
    if not rivals:
        return ""
    named = and_list([rule_options.rule_cited(r) for r in rivals])
    return f"Clashes with {named}: neither applies until you untick one."


#: A card's line for a book that brings nothing the app counts.
NOTHING_COUNTED = "Nothing the app counts yet"

#: The books each thing that names one cites, one book-set per thing.
Cited = Callable[[Saga], Iterable[set[str]]]


def _catalog(key: str, own: Callable[[Saga], Sequence[Any]]) -> Cited:
    """A shared catalog's entries and the saga's own of that kind, by the
    books their `source` cites; the catalog is listed once a call."""

    def cited(saga: Saga) -> list[set[str]]:
        entries = (*sc.CATALOGS[key].shared(), *own(saga))
        return [sourcebooks.books_of(e.source) for e in entries]

    return cited


def _named(books: Callable[[], Iterable[str]]) -> Cited:
    """A rules registry whose entries each name one book ("" the core)."""
    return lambda _saga: [{book or sourcebooks.CORE} for book in books()]


#: What a book can bring, each as (one, many, the books its entries cite),
#: in the order a card lists them.
BRINGS: tuple[tuple[str, str, Cited], ...] = (
    (
        "Virtue or Flaw",
        "Virtues & Flaws",
        _catalog("virtues_flaws", lambda s: s.custom_virtues_flaws),
    ),
    (
        "Laboratory Virtue or Flaw",
        "Laboratory Virtues & Flaws",
        _catalog("lab_virtues_flaws", lambda s: s.custom_lab_virtues_flaws),
    ),
    (
        "Boon or Hook",
        "Boons & Hooks",
        _catalog("boons_hooks", lambda s: s.custom_boons_hooks),
    ),
    ("Ability", "Abilities", _catalog("abilities", lambda s: s.custom_abilities)),
    ("spell", "spells", _catalog("spells", lambda s: s.spells)),
    (
        "Shape or Material",
        "Shapes & Materials",
        _catalog("shapes_materials", lambda _s: ()),
    ),
    ("Good", "Goods", _catalog("goods", lambda s: s.custom_goods)),
    (
        "optional rule",
        "optional rules",
        _named(lambda: (o.book for o in rule_options.SWITCHES if not o.own_reading)),
    ),
    (
        "season activity",
        "season activities",
        _named(
            lambda: (a.book for a in activities.ACTIVITIES.values() if not a.hidden)
        ),
    ),
    (
        "kind of book",
        "kinds of book",
        _named(
            lambda: (
                k.book
                for kinds in (
                    book_kinds.OPUS_TYPES,
                    book_kinds.PHYSICAL_FORMS,
                    book_kinds.COLLECTIONS,
                )
                for k in kinds.values()
            )
        ),
    ),
    (
        "Mystery Cult",
        "Mystery Cults",
        lambda saga: [sourcebooks.books_of(c.source) for c in saga.custom_cults],
    ),
    (
        "tradition",
        "traditions",
        lambda _saga: [
            sourcebooks.books_of(t.source)
            for t in traditions.all_traditions()
            if not is_saga_cult(t.id)
        ],
    ),
)


def brought(saga: Saga) -> dict[str, str]:
    """What each book brings, in plain words ("27 Virtues & Flaws, 4
    Abilities"), the zeros left out; a book bringing nothing counted is
    missing. One pass over each catalog and registry for every book."""
    counts: dict[str, Counter[int]] = {}
    for index, (_one, _many, cited) in enumerate(BRINGS):
        for books in cited(saga):
            for book in books:
                counts.setdefault(book, Counter())[index] += 1
    return {
        book: ", ".join(
            f"{n} {BRINGS[i][0] if n == 1 else BRINGS[i][1]}"
            for i, n in sorted(counted.items())
        )
        for book, counted in counts.items()
    }


def _special_rules(book: str) -> list[str]:
    """What a book adds beyond its catalog entries, as lines (markup): its
    optional rules, and for a supplement its seasons, kinds of book and
    traditions, by name. The core book's seasons are the game's own."""
    named = [
        (
            "Optional rules",
            [
                o.label
                for o in rule_options.SWITCHES
                if (o.book or sourcebooks.CORE) == book and not o.own_reading
            ],
        ),
    ]
    if book != sourcebooks.CORE:
        kinds = (
            *book_kinds.OPUS_TYPES.values(),
            *book_kinds.PHYSICAL_FORMS.values(),
            *book_kinds.COLLECTIONS.values(),
        )
        named += [
            (
                "Season activities",
                [
                    a.label
                    for a in activities.ACTIVITIES.values()
                    if a.book == book and not a.hidden
                ],
            ),
            ("Kinds of book", [k.name for k in kinds if k.book == book]),
            (
                "Traditions",
                [
                    t.name
                    for t in traditions.all_traditions()
                    if not is_saga_cult(t.id) and book in sourcebooks.books_of(t.source)
                ],
            ),
        ]
    return [
        f"[b]{label}:[/] {escape(', '.join(names))}" for label, names in named if names
    ]


def book_text(saga: Saga, book: str | None) -> str:
    """A book's details (markup): whether it is in play, what it is, how
    much it holds and its special rules. A saga source: what cites it."""
    head = sc.book_detail(saga, book)
    if book is None:
        return head
    holds = brought(saga).get(book, NOTHING_COUNTED)
    held = (
        book_changes.still_held_inspector(book_changes.holders_of(saga, book))
        if book != sourcebooks.CORE
        and sc.book_state(saga, book) in (OUT_OF_PLAY, CONTENT_ONLY)
        else ""
    )
    held_lines = [held, ""] if held else []
    if book in sourcebooks.saga_sources(saga):
        cited = hr.cited_names(hr.citing(saga, book))
        lines = [head, *held_lines, f"[b]Holds:[/] {escape(holds)}"]
        return "\n".join(
            lines + ([f"[b]Cited by:[/] {escape(cited)}"] if cited else [])
        )
    return "\n".join(
        [
            head,
            *held_lines,
            escape(book_overviews.overview(book)),
            f"[b]Holds:[/] {escape(holds)}",
            *_special_rules(book),
        ]
    )


def book_cards(saga: Saga) -> list[BookCard]:
    own = sourcebooks.saga_sources(saga)
    brings = brought(saga)
    marked = set(clashed_books(saga))
    holders = book_changes.holders_by_book(saga)
    cards: list[BookCard] = []
    for book in sc.every_book(saga):
        state = ALWAYS if book == sourcebooks.CORE else sc.book_state(saga, book)
        still_held = (
            book_changes.still_held_line(holders.get(book, ()))
            if state in (OUT_OF_PLAY, CONTENT_ONLY)
            else ""
        )
        cards.append(
            BookCard(
                book,
                sourcebooks.title_of(book, saga),
                state,
                book in own,
                brings.get(book, ""),
                saga.pack_books.get(book, ""),
                book in marked,
                still_held,
            )
        )
    return cards


MIXED = "Mixed"


def switched(cards: Sequence[BookCard]) -> list[BookCard]:
    """The cards a group or All books switch sets: not the core book or a
    pack's book, which stay In play."""
    return [c for c in cards if c.state != ALWAYS and not c.pack]


def group_state(cards: Sequence[BookCard]) -> str:
    """The state a group or All books switch shows: the state that setting
    it would leave every book in, else MIXED; "" when it sets none."""
    books = switched(cards)
    if not books:
        return ""
    return next(
        (
            state
            for state in (IN_PLAY, CONTENT_ONLY, OUT_OF_PLAY)
            if all(c.state == sc.settled_state(c.own, state) for c in books)
        ),
        MIXED,
    )


@dataclass(frozen=True)
class BookGroup:
    """A heading of the Books chapter and its cards; consecutive groups
    with one `heading` (The Order) differ by `subheading`."""

    heading: str
    subheading: str
    cards: tuple[BookCard, ...]


def book_groups(saga: Saga, cards: Sequence[BookCard]) -> list[BookGroup]:
    """`cards` (book_cards) grouped: the core book, the supplements in
    sourcebooks.BOOK_GROUPS (a group with none of its books in the app
    left out), any supplement no group names, then the saga's own
    sources."""
    by_book = {card.book: card for card in cards}
    groups = [BookGroup("The Core Book", "", (by_book[sourcebooks.CORE],))]
    grouped: set[str] = {sourcebooks.CORE}
    for heading, subheading, books in sourcebooks.BOOK_GROUPS:
        shown = tuple(by_book[b] for b in books if b in by_book)
        grouped.update(books)
        if shown:
            groups.append(BookGroup(heading, subheading, shown))
    rest = tuple(
        by_book[b] for b in sourcebooks.SUPPLEMENTS if b not in grouped and b in by_book
    )
    if rest:
        groups.append(BookGroup("Other Books", "", rest))
    own = tuple(c for c in cards if c.own)
    if own:
        groups.append(BookGroup("The Saga's Own Sources", "", own))
    return groups


DISABLED = "Disabled"


def state_word(state: str) -> str:
    return DISABLED if state == OUT_OF_PLAY else state


ON, OFF = "On", "Off"
RULES_NOT_SORTED = "Rules not sorted yet: they work as now while the book is In play."
TRADITIONS = "traditions"
#: Beside a book's state on its sheet, when it can't be switched.
ALWAYS_REASON = "The core book is always in play"
#: Under a book's state on its sheet, saying why groups are greyed.
WHY_CONTENT_ONLY = (
    "Content only: Only content options are active. This book's special rules "
    "and other options are disabled for this Saga and are not in use."
)
WHY_DISABLED = (
    "Disabled: All content, rules, and other options in this book are disabled "
    "for this Saga and are not in use."
)


def pack_reason(pack: str) -> str:
    return f"In play while {pack} is in the saga"


@dataclass(frozen=True)
class RuleCard:
    system: str
    label: str
    brief: str
    on: bool
    rules: tuple[rule_options.RuleOption, ...]
    #: False for the core book's options, which are switched in Saga Settings.
    switchable: bool = True

    @property
    def pages_text(self) -> str:
        """ "2 rules · p. 87-90, 102", then what it does to the Definitive
        Edition's rule, if anything ("· Replaces DE rules")."""
        n = len(self.rules)
        pages = ", ".join(dict.fromkeys(r.pages for r in self.rules if r.pages))
        count = f"{n} rule" if n == 1 else f"{n} rules"
        line = f"{count} · p. {pages}" if pages else count
        return f"{line} · {self.de_note}" if self.de_note else line

    @property
    def de_note(self) -> str:
        """ "Replaces DE rule(s)" or "Extends DE rule(s)"; "" when every rule
        only adds, or the Definitive Edition has no rule on its subject."""
        kinds = {r.kind for r in self.rules if _de_cite(r)}
        many = "s" if len(self.rules) > 1 else ""
        for kind in ("replaces", "extends"):
            if kind in kinds:
                return f"{_DE_VERB[kind]} DE rule{many}"
        return ""

    @property
    def either(self) -> str:
        """ "Either this or X" for a rule its own book offers instead."""
        others = rule_options.alternatives(self.system)
        return (
            f"Either this or {' or '.join(o.label for o in others)}" if others else ""
        )


_DE_VERB: dict[rule_options.Kind, str] = {"replaces": "Replaces", "extends": "Extends"}


def _de_cite(rule: rule_options.RuleOption) -> str:
    de = rule_options.SUBJECTS[rule.subject].de
    if rule.kind == "adds" or not de:
        return ""
    return de.removeprefix("Ars Magica Definitive Edition, ")


@dataclass(frozen=True)
class RuleGroup:
    family: str
    cards: tuple[RuleCard, ...]

    @property
    def switchable(self) -> bool:
        return any(c.switchable for c in self.cards)


@dataclass(frozen=True)
class ContentCard:
    key: str
    label: str
    heading: str
    state: str
    shown: int
    total: int

    @property
    def count_text(self) -> str:
        return entries_text(self.shown, self.total)


def entries_text(shown: int, total: int) -> str:
    """ "40 entries", or "12 of 40 entries" when some are hidden."""
    noun = "entry" if total == 1 else "entries"
    return f"{total} {noun}" if shown == total else f"{shown} of {total} {noun}"


@dataclass(frozen=True)
class BookSheet:
    card: BookCard
    rules: tuple[RuleGroup, ...]
    content: tuple[ContentCard, ...]

    @property
    def why(self) -> str:
        """Why the sheet's groups are greyed, or "" when they aren't."""
        return {CONTENT_ONLY: WHY_CONTENT_ONLY, OUT_OF_PLAY: WHY_DISABLED}.get(
            self.card.state, ""
        )

    def content_card(self, key: str) -> ContentCard | None:
        return next((c for c in self.content if c.key == key), None)

    def heading_state(self, heading: str) -> str:
        """ON, OFF or MIXED for the cards under `heading`; "" for none."""
        return _switch_state([c.state for c in self.content if c.heading == heading])

    def family_state(self, group: RuleGroup) -> str:
        return _switch_state([ON if c.on else OFF for c in group.cards])

    @property
    def options_total(self) -> int:
        return sum(len(g.cards) for g in self.rules) + len(self.content)

    @property
    def options_on(self) -> int:
        state = self.card.state
        if state == OUT_OF_PLAY:
            return 0
        content = sum(c.state != OFF for c in self.content)
        if state == CONTENT_ONLY:
            return content
        return content + sum(c.on for g in self.rules for c in g.cards)


def _switch_state(states: Sequence[str]) -> str:
    """ON or OFF when every one of `states` is; MIXED otherwise; "" for
    none."""
    found = set(states)
    if not found:
        return ""
    return found.pop() if len(found) == 1 else MIXED


def options_line(sheet: BookSheet) -> str:
    """A Books card's line: "5 of 6 options in play"; "" for a book with
    none."""
    if not sheet.options_total:
        return ""
    return f"{sheet.options_on} of {sheet.options_total} options in play"


_OWN: dict[str, Callable[[Saga], Sequence[Any]]] = {
    "virtues_flaws": lambda s: s.custom_virtues_flaws,
    "lab_virtues_flaws": lambda s: s.custom_lab_virtues_flaws,
    "boons_hooks": lambda s: s.custom_boons_hooks,
    "abilities": lambda s: s.custom_abilities,
    "spells": lambda s: s.spells,
    "shapes_materials": lambda _s: (),
    "goods": lambda s: s.custom_goods,
}


class _Count(NamedTuple):
    total: int
    offered: int


def _content_counts(saga: Saga) -> dict[str, dict[str, _Count]]:
    counts: dict[str, dict[str, list[int]]] = {}

    def add(book: str, key: str, offered: bool) -> None:
        tally = counts.setdefault(book, {}).setdefault(key, [0, 0])
        tally[0] += 1
        tally[1] += offered

    for key, info in sc.CATALOGS.items():
        hidden = set(sc.hidden_ids(saga, key))
        whole = key in saga.hidden_catalogs
        for entry in info.shared():
            offered = not whole and entry.id not in hidden
            for book in sourcebooks.books_of(entry.source):
                add(book, key, offered)
        for entry in _OWN[key](saga):
            for book in sourcebooks.books_of(entry.source):
                add(book, key, True)
    creatures: dict[str, set[str]] = {}
    for c in bestiary_book.catalog():
        creatures.setdefault(c.book, set()).add(c.name.casefold())
    for creature in saga.creatures:
        book = book_content.creature_book(saga, creature.source)
        if book:
            creatures.setdefault(book, set()).add(creature.name.casefold())
    for book, names in creatures.items():
        counts.setdefault(book, {})[book_content.BESTIARY] = [len(names), len(names)]
    return {
        book: {key: _Count(*t) for key, t in lists.items()}
        for book, lists in counts.items()
    }


def _rule_groups(saga: Saga, book: str) -> tuple[RuleGroup, ...]:
    rules = [o for o in rule_options.OPTIONS if (o.book or sourcebooks.CORE) == book]
    cards: dict[str, list[RuleCard]] = {}
    for switch in rule_options.SWITCHES:
        if (switch.book or sourcebooks.CORE) != book or switch.own_reading:
            continue
        cards.setdefault(switch.family, []).append(
            RuleCard(
                switch.system,
                switch.label,
                switch.brief,
                rule_options.chosen(saga, switch.key),
                tuple(r for r in rules if r.system == switch.system),
                switch.on_sheet,
            )
        )
    return tuple(
        RuleGroup(family, tuple(cards[family]))
        for family in rule_options.FAMILIES
        if family in cards
    )


def _content(
    saga: Saga,
    book: str,
    counts: dict[str, _Count],
    tradition_group: TraditionGroup | None,
) -> tuple[ContentCard, ...]:
    cards = [
        ContentCard(
            key,
            info.label,
            info.heading,
            ON if book_content.is_on(saga, book, key) else OFF,
            shown=counts[key].offered,
            total=counts[key].total,
        )
        for key, info in book_content.LISTS.items()
        if key in counts
    ]
    if tradition_group is not None:
        rows = tradition_group.rows
        cards.append(
            ContentCard(
                TRADITIONS,
                "Traditions",
                book_content.WORLD,
                _switch_state([ON if row.on else OFF for row in rows]),
                sum(row.on for row in rows),
                len(rows),
            )
        )
    order = {heading: i for i, heading in enumerate(book_content.HEADINGS)}
    return tuple(sorted(cards, key=lambda c: order[c.heading]))


def rule_card_text(card: RuleCard) -> str:
    """A system's rules for the Inspector (markup): what the switch turns
    on, then each rule's name and pages, what it does, and the Definitive
    Edition's rule it replaces or extends, with its pages."""
    lead = "this rule:" if len(card.rules) == 1 else "these rules:"
    parts = [f"This switch turns on {lead}"]
    for r in card.rules:
        line = f"[b]{escape(r.label)}[/] (p. {escape(r.pages)})\n{escape(r.effect)}"
        if de := _de_cite(r):
            line += f"\n[i]{_DE_VERB[r.kind]} DE: {escape(de)}[/]"
        parts.append(line)
    return "\n\n".join(parts)


def sheet_facts(sheet: BookSheet) -> list[Fact]:
    systems = sum(len(g.cards) for g in sheet.rules)
    lists = len(sheet.content)
    return [
        Fact("State", state_word(sheet.card.state)),
        Fact("Options", f"{sheet.options_on} of {sheet.options_total} in play"),
        Fact("Rules", f"{systems} system" if systems == 1 else f"{systems} systems"),
        Fact("Content", f"{lists} list" if lists == 1 else f"{lists} lists"),
    ]


def sheet_line(book: str) -> str:
    """The line under a book's sheet's title: its abbreviation and the
    first sentence of its overview."""
    overview = book_overviews.overview(book)
    first = overview.split(". ")[0].rstrip(".")
    return f"{book} · {first}." if first else book


def _entry_names(saga: Saga, book: str, key: str) -> list[tuple[str, bool]]:
    if key == book_content.BESTIARY:
        names = {c.name for c in bestiary_book.catalog() if c.book == book}
        names.update(
            c.name
            for c in saga.creatures
            if book_content.creature_book(saga, c.source) == book
        )
        return [(name, True) for name in sorted(names, key=str.casefold)]
    if key == TRADITIONS:
        group = next((g for g in tradition_groups(saga) if g.book == book), None)
        return [(row.name, row.on) for row in group.rows] if group else []
    hidden = set(sc.hidden_ids(saga, key))
    whole = key in saga.hidden_catalogs
    entries = [
        (e.name, not whole and e.id not in hidden)
        for e in sc.CATALOGS[key].shared()
        if book in sourcebooks.books_of(e.source)
    ]
    entries += [
        (e.name, True)
        for e in _OWN[key](saga)
        if book in sourcebooks.books_of(e.source)
    ]
    return sorted(entries, key=lambda pair: pair[0].casefold())


def content_text(saga: Saga, book: str, key: str) -> str:
    off = "not offered" if key == TRADITIONS else "hidden"
    return "\n".join(
        escape(name) if offered else f"[dim]{escape(name)} ({off})[/]"
        for name, offered in _entry_names(saga, book, key)
    )


def book_sheets(saga: Saga, cards: Sequence[BookCard]) -> dict[str, BookSheet]:
    counts = _content_counts(saga)
    groups = {g.book: g for g in tradition_groups(saga)}
    return {
        card.book: BookSheet(
            card,
            _rule_groups(saga, card.book),
            _content(saga, card.book, counts.get(card.book, {}), groups.get(card.book)),
        )
        for card in cards
    }


def book_sheet(saga: Saga, book: str) -> BookSheet | None:
    """`book`'s sheet; None once the saga no longer has it (a source
    removed)."""
    card = next((c for c in book_cards(saga) if c.book == book), None)
    return book_sheets(saga, [card])[book] if card else None


def sources_table(saga: Saga) -> Table:
    return Table(
        ["Source", "Title", "Entries"],
        [
            [s.abbreviation, s.title, str(len(hr.citing(saga, s.abbreviation)))]
            for s in saga.sources
        ],
    )


#: A book heading's chip: whether the saga offers its traditions.
ALL_OFFERED, SOME_OFFERED, NONE_OFFERED = "All offered", "Some offered", "None offered"
#: A heading's chip while its book is out of play.
BOOK_OUT = "Book not in play"


@dataclass(frozen=True)
class TraditionRow:
    """A tradition under its book: what kind it is (traditions.type_line)
    and whether the saga offers it."""

    id: str
    name: str
    on: bool
    kind: str


@dataclass(frozen=True)
class TraditionGroup:
    """A book's traditions: its title, whether it is in play (its
    traditions greyed out when not) and how many the saga offers."""

    book: str
    title: str
    in_play: bool
    rows: tuple[TraditionRow, ...]

    @property
    def state(self) -> str:
        if not self.in_play:
            return BOOK_OUT
        on = sum(row.on for row in self.rows)
        if on == len(self.rows):
            return ALL_OFFERED
        return SOME_OFFERED if on else NONE_OFFERED


def tradition_groups(saga: Saga) -> list[TraditionGroup]:
    """Every non-Hermetic tradition under its book, in the Books chapter's
    order, books out of play too."""
    groups: dict[str, list[TraditionRow]] = {}
    for t in traditions.listed(saga):
        groups.setdefault(traditions.book_of(t, saga), []).append(
            TraditionRow(
                t.id, t.name, traditions.is_on(saga, t.id), traditions.type_line(t)
            )
        )
    return [
        TraditionGroup(
            book,
            sourcebooks.title_of(book, saga) or book,
            sourcebooks.rules_apply(saga, book),
            tuple(rows),
        )
        for book, rows in groups.items()
    ]


def catalogs_table(saga: Saga) -> Table:
    return Table(
        ["Catalog", "Offered", "Entries", "Hidden"],
        [
            [
                info.label,
                "No" if key in saga.hidden_catalogs else "Yes",
                str(len(info.shared())),
                str(len(sc.hidden_ids(saga, key))),
            ]
            for key, info in sc.CATALOGS.items()
        ],
    )


def hidden_table(saga: Saga) -> Table:
    return Table(
        ["Entry", "Catalog"],
        [
            [entry.name, sc.CATALOGS[key].label]
            for key, entry in sc.hidden_entries(saga)
        ],
    )


@dataclass(frozen=True)
class HouseRuleCard:
    """A user-made entry as a card: `index` into hr.all_entries, what it is
    for, and whether it gives points (a Flaw or Hook) or costs them."""

    index: int
    name: str
    kind: str
    type: str
    tier: str
    category: str
    points: str
    gives: bool


def house_rule_cards(saga: Saga) -> list[HouseRuleCard]:
    return [
        _ability_card(index, entry)
        if isinstance(entry, AbilityDef)
        else HouseRuleCard(
            index,
            entry.name,
            hr.KIND_SHORT[kind],
            entry.type,
            entry.tier,
            entry.category,
            hr.points_text(entry.type, entry.tier),
            entry.type in ("Flaw", "Hook"),
        )
        for index, (kind, entry) in enumerate(hr.all_entries(saga))
    ]


def _ability_card(index: int, ability: AbilityDef) -> HouseRuleCard:
    """One of the saga's own Abilities ("Supernatural Ability"): its realm
    where a Virtue's tier goes, and what it rolls where the points go."""
    return HouseRuleCard(
        index,
        ability.name,
        ability.category,
        "Ability",
        ability.realm or "Ability",
        oa.summary(ability),
        f"Rolls {oa.roll_text(ability)}",
        False,
    )


@dataclass(frozen=True)
class SpellRow:
    """One spell as a table row; `level` is None for a General spell, so
    the table sorts by number."""

    name: str
    arts: str
    form: str
    level: int | None
    rdt: str
    ritual: bool
    source: str

    @property
    def level_text(self) -> str:
        return "Gen" if self.level is None else str(self.level)


def spell_rows(saga: Saga, spells: Sequence[Spell]) -> list[SpellRow]:
    return [
        SpellRow(
            spell.name,
            spl.arts(spell),
            spell.form,
            spell.level,
            spl.rdt_text(spell),
            spell.ritual,
            spl.source_label(saga, spell),
        )
        for spell in spells
    ]


def players_table(saga: Saga, *, seats: bool = False) -> Table:
    """The Players as the list shows them; with `seats` (the desktop's
    Saga Management), whether each can sign in from a Remote seat."""
    allowed = RemotePasscodes(passcodes_path(saga.name)) if seats else None
    versions = _seat_versions(saga) if seats else {}

    def seat(player: Player) -> list[str]:
        if allowed is None:
            return []
        note = updates.seat_note(versions.get(player.id, ""))
        return [readiness(allowed, player) + (f" ({note})" if note else "")]

    return Table(
        ["Name", "Role", "Plays", *(["Remote seat"] if seats else [])],
        [
            [
                player.name,
                pl.ROLE_LABELS.get(player.role, player.role),
                ", ".join(c.name for c in pl.characters_of(saga, player)),
                *seat(player),
            ]
            for player in saga.players
        ],
    )


def _seat_versions(saga: Saga) -> dict[str, str]:
    """Each player's app version at their Remote seat, as their device last
    signed in; none when the devices file can't be read (the list still
    shows, and the storyguide's window says what's wrong elsewhere)."""
    try:
        return DeviceBook(devices_path(saga.name)).seat_versions()
    except ValueError:
        return {}


def sessions_table(saga: Saga) -> Table:
    """The Sessions as the list shows them: planned soonest first, then
    played newest first."""
    return Table(
        ["Date", "Game date", "Status", "Storyguide"],
        [ss.row_cells(saga, s) for s in ss.in_order(saga)],
    )
