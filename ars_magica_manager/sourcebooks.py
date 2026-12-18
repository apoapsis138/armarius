"""The Ars Magica sourcebooks the catalogs cite, and which ones a saga has in
play.

Every catalog entry names its book(s) in `source` ("DE", "RoP:F; TC&TC").
A saga keeps the supplements in play in `Saga.books_in_play` -- None means
every book, the default, so existing sagas don't change. The core book is
always in play. Pickers hide an entry whose books are all out of play (with
a toggle to show them); an entry already attached to a record stays shown.
An entry with no book (a user-made one) is always in play.

A book in play can be in play for its content alone (Saga.content_only):
its entries on Saga Content's lists are offered, and nothing else of it.

Callers ask one of two questions. Content (content_books, content_offered):
whether a book's catalog entries are offered, the ones a record holds once
picked (a Virtue, Flaw, spell, Ability, creature, piece of gear, Boon or
Hook; with `listed` False, a template, saint or miracle, which a Content
only book doesn't offer). Rules (rule_books, rules_apply): whether
anything else the book adds applies, a total, a roll, a season, a kind or
realm to choose, a package, a tradition, a spell guideline, an option, or
a field, tab or menu entry that runs one of its procedures. The Books
chapter reads the saved choice itself (chosen). A loop over many sources
takes the set once and asks it the same question: a ContentBooks's
`offers`, a RuleBooks's `apply_to`.

A saga can also have sources of its own (Saga.sources: a house-rules list,
a fan supplement), which its user-made entries cite like a book and which
are in or out of play like one."""

from __future__ import annotations

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from typing import ClassVar

from .models import Saga

#: The core book: always in play.
CORE = "DE"

#: Abbreviation -> title, the core book first.
SOURCEBOOKS: dict[str, str] = {
    CORE: "Ars Magica Definitive Edition",
    "A&A": "Art & Academe",
    "AM": "Ancient Magic",
    "Ant": "Antagonists",
    "App": "Apprentices",
    "AtD": "Against the Dark: The Transylvanian Tribunal",
    # Atlas Games, 2002: a Fourth Edition Tribunal book, converted by the
    # Definitive Edition's appendix when a pack uses it.
    "B&S": "Blood and Sand: The Levant Tribunal",
    "BS&S": "Between Sand and Sea: Mythic Africa",
    "C&G": "City & Guild",
    "Cal": "Calebais: The Broken Covenant",
    "Covenants": "Covenants",
    # A Fourth Edition Tribunal book, converted when a pack uses it.
    "D&B": "The Dragon and the Bear: The Novgorod Tribunal",
    "DI": "Dies Irae",
    "F&F": "Faith & Flame: The Provençal Tribunal",
    "GGHS": "The Grand Grimoire of Hermetic Spells",
    "GotF": "Guardians of the Forests: The Rhine Tribunal",
    "Grogs": "Grogs",
    "HMRE": "Hedge Magic, Revised Edition",
    "HoH:MC": "Houses of Hermes: Mystery Cults",
    "HoH:S": "Houses of Hermes: Societates",
    "HoH:TL": "Houses of Hermes: True Lineages",
    "Hooks": "Hooks",
    "HP": "Hermetic Projects",
    # A Fourth Edition Tribunal book, converted when a pack uses it.
    "HtM": "Heirs to Merlin: The Stonehenge Tribunal",
    "L&L": "The Lion and the Lily: The Normandy Tribunal",
    "LoH": "Legends of Hermes",
    # Atlas Games: a Fourth Edition region book, converted by the Definitive
    # Edition's appendix when a pack uses it.
    "LFI": "Land of Fire and Ice",
    "LotN": "Lands of the Nile",
    "LoM": "Lords of Men",
    "ML": "Mythic Locations",
    "MC": "Mythic Christianity",
    "MoH": "Magi of Hermes",
    "RM": "Rival Magic",
    "RoP:D": "Realms of Power: The Divine",
    "RoP:F": "Realms of Power: Faerie",
    "RoP:I": "Realms of Power: The Infernal",
    "RoP:M": "Realms of Power: Magic",
    # Atlas Games' free web supplement to Blood and Sand (Fourth Edition).
    "SiS": "Secrets in Sand",
    # A Fourth Edition Tribunal book, converted when a pack uses it.
    "SoI": "Sanctuary of Ice: The Greater Alps Tribunal",
    "TC": "The Church",
    "TC&TC": "The Cradle and the Crescent",
    "TCI": "The Contested Isle: The Hibernian Tribunal",
    "TME": "Transforming Mythic Europe",
    "TMRE": "The Mysteries, Revised Edition",
    "ToME": "Tales of Mythic Europe",
    "ToP": "Tales of Power",
    "TSE": "The Sundered Eagle: The Theban Tribunal",
    "TtA": "Through the Aegis",
    # Hedge traditions: the Saxon runes.
    "TTT": "Thrice-Told Tales",
}

#: Abbreviation -> (year, order): the year its credits' copyright line
#: gives for the first printing, and, to order books of the same year,
#: Atlas Games' product number (0 for a book whose credits print none).
PUBLISHED: dict[str, tuple[int, int]] = {
    CORE: (2025, 215),
    "A&A": (2011, 287),
    "AM": (2007, 284),
    "Ant": (2013, 303),
    "App": (2012, 300),
    "AtD": (2012, 302),
    "B&S": (2002, 269),
    "BS&S": (2014, 310),
    "C&G": (2006, 283),
    "Cal": (2004, 275),
    "Covenants": (2006, 280),
    "D&B": (1999, 260),
    "DI": (2016, 314),
    "F&F": (2014, 308),
    "GotF": (2005, 276),
    "Grogs": (2012, 301),
    "HMRE": (2011, 289),
    "HoH:MC": (2006, 281),
    "HoH:S": (2007, 285),
    "HoH:TL": (2005, 277),
    "Hooks": (2014, 307),
    "HP": (2012, 299),
    "HtM": (1999, 0),
    "L&L": (2011, 286),
    "LoH": (2012, 297),
    "LFI": (2003, 270),
    "LotN": (2015, 313),
    "LoM": (2011, 293),
    "ML": (2014, 309),
    "MoH": (2011, 292),
    "RM": (2011, 294),
    "RoP:D": (2005, 278),
    "RoP:F": (2011, 290),
    "RoP:I": (2006, 282),
    "RoP:M": (2011, 288),
    "SoI": (2003, 0),
    "TC": (2012, 296),
    "TC&TC": (2011, 298),
    "TCI": (2013, 305),
    "TME": (2013, 306),
    "TMRE": (2006, 279),
    "ToME": (2011, 291),
    "ToP": (2013, 304),
    "TSE": (2011, 295),
    "TtA": (2015, 311),
    "TTT": (2015, 312),
}

UNDATED = frozenset({"GGHS", "SiS", "MC"})

#: How Saga Content's Books chapter groups the supplements, in order, as
#: (group, subgroup, books): the book lines redcap.org sorts the line
#: into. A book the app doesn't have yet is listed by the abbreviation it
#: will take and skipped until SOURCEBOOKS gains it, so adding one puts it
#: in its group.
BOOK_GROUPS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("The Order", "Houses of Hermes", ("HoH:TL", "HoH:MC", "HoH:S")),
    (
        "The Order",
        "The Order at Large",
        # SE: Semita Errabunda, not yet in the app.
        ("TMRE", "Covenants", "Grogs", "App", "TtA", "SE", "MoH", "LoH", "HP", "GGHS"),
    ),
    ("Realms of Power", "", ("RoP:M", "RoP:F", "RoP:D", "RoP:I")),
    (
        "Tribunals",
        "",
        # Not yet in the app: ToH:I and ToH:R, the Third Edition's Tribunals
        # of Hermes: Iberia and Rome; LoN, Lion of the North.
        (
            "GotF",
            "L&L",
            "TSE",
            "F&F",
            "AtD",
            "TCI",
            "HtM",
            "D&B",
            "SoI",
            "ToH:I",
            "ToH:R",
            "LoN",
            "B&S",
            "SiS",
        ),
    ),
    ("Mythic Europe", "", ("TC", "LoM", "C&G", "A&A", "ML", "MC")),
    # Not yet in the app: UT, Ultima Thule.
    ("The Lands Beyond", "", ("TC&TC", "LotN", "BS&S", "LFI", "UT")),
    ("Non-Hermetic Magic", "", ("HMRE", "AM", "RM")),
    (
        "Scenarios",
        "",
        # Not yet in the app: Nig, Nigrasaxa; BMoG, The
        # Black Monks of Glastonbury.
        ("Cal", "ToME", "TTT", "Ant", "Hooks", "ToP", "DI", "Nig", "BMoG"),
    ),
    ("Transforming Mythic Europe", "", ("TME",)),
)

#: Other spellings the catalogs use for the same books (the spell catalog and
#: Boons & Hooks cite the core book as "ArM5").
_ALIASES: dict[str, str] = {
    "ArM5": CORE,
    "HoHTL": "HoH:TL",
    "HoHMC": "HoH:MC",
    "HoHS": "HoH:S",
}

#: The books a saga can take out of play: every one but the core book.
SUPPLEMENTS: tuple[str, ...] = tuple(b for b in SOURCEBOOKS if b != CORE)


def in_order(books: Iterable[str]) -> list[str]:
    """`books` in the Books chapter's order: the core book, then the book
    lines (BOOK_GROUPS), then any other supplement, then the rest (a
    saga's own sources) as given."""
    given = list(dict.fromkeys(books))
    order = [CORE, *(b for _, _, line in BOOK_GROUPS for b in line), *SUPPLEMENTS]
    rank = {book: i for i, book in reversed(list(enumerate(order)))}
    return sorted(given, key=lambda b: (rank.get(b, len(order)), given.index(b)))


def books_of(source: str) -> set[str]:
    """The books a `source` cites, as SOURCEBOOKS abbreviations
    ("ArM5; Covenants" -> {"DE", "Covenants"})."""
    return {
        _ALIASES.get(book.strip(), book.strip())
        for book in source.split(";")
        if book.strip()
    }


def first_book(source: str) -> str | None:
    """The first book a `source` cites ("RoP:F; HMRE" -> "RoP:F"), as a
    SOURCEBOOKS abbreviation; None if it cites none."""
    return next(iter(books_of(source.split(";")[0])), None)


def books_in_order(source: str) -> list[str]:
    """The books a `source` cites, by title, in the order it cites them
    ("RoP:F; HMRE" -> Realms of Power: Faerie's title, then HMRE's)."""
    cited = (first_book(part) for part in source.split(";"))
    return list(dict.fromkeys(SOURCEBOOKS.get(b, b) for b in cited if b))


def titles(source: str) -> str:
    """The books a `source` cites, by title ("ArM5; Covenants" -> "Ars
    Magica Definitive Edition; Covenants"); `source` itself if it cites
    none."""
    cited = books_of(source)
    known = [title for book, title in SOURCEBOOKS.items() if book in cited]
    return "; ".join(known + sorted(cited - SOURCEBOOKS.keys())) or source


@dataclass(frozen=True, slots=True)
class ContentBooks:
    """The books whose content a saga offers (content_books), asked only
    through `offers`: no `in`, no looping over it."""

    _books: frozenset[str] | None
    _without: frozenset[str] = frozenset()
    #: Every book: no saga, or a saga that hasn't narrowed them.
    ALL: ClassVar[ContentBooks]

    @classmethod
    def of(cls, *books: str) -> ContentBooks:
        """Only `books` (and the core book) in play."""
        return cls(frozenset({CORE, *books}))

    def offers(self, source: str) -> bool:
        """Whether an entry citing `source` is offered to pick."""
        return _in_play(source, self._books, self._without)


@dataclass(frozen=True, slots=True)
class RuleBooks:
    """The books whose rules apply in a saga (rule_books), asked only
    through `apply_to`: no `in`, no looping over it."""

    _books: frozenset[str] | None
    _without: frozenset[str] = frozenset()
    #: Every book: no saga, or a saga that hasn't narrowed them.
    ALL: ClassVar[RuleBooks]

    @classmethod
    def of(cls, *books: str) -> RuleBooks:
        """Only `books` (and the core book) in play."""
        return cls(frozenset({CORE, *books}))

    def apply_to(self, source: str) -> bool:
        """Whether the rules of the book(s) `source` cites apply."""
        return _in_play(source, self._books, self._without)


ContentBooks.ALL = ContentBooks(None)
RuleBooks.ALL = RuleBooks(None)

#: The core book's rules alone: what a total figured by the core book uses.
CORE_RULE_BOOKS = RuleBooks.of()


def _in_play(
    source: str, books: Collection[str] | None, without: frozenset[str] = frozenset()
) -> bool:
    """Whether an entry citing `source` is in play with `books` (None: every
    book) less `without`. In play if it cites no book, or any book in play."""
    cited = books_of(source)
    if not cited:
        return True
    if books is None:
        return bool(cited - without)
    return bool(cited & ({CORE, *books} - without))


def _books_in_play(saga: Saga | None) -> frozenset[str] | None:
    if saga is None or saga.books_in_play is None:
        return None
    return frozenset({CORE, *saga.books_in_play})


def _content_only(saga: Saga | None) -> frozenset[str]:
    return frozenset(saga.content_only) if saga else frozenset()


def content_books(saga: Saga | None, *, listed: bool = True) -> ContentBooks:
    """The books whose content `saga` offers: what is picked from a list
    (Virtues, Flaws, spells, Abilities, creatures). Core book included;
    ContentBooks.ALL for a saga that hasn't narrowed them, or none.
    `listed` False: content that isn't one of Saga Content's lists (a
    template, a saint or miracle, a childhood, a Covenant Situation, a
    neighbour's kind), which a Content only book doesn't offer."""
    books = _books_in_play(saga)
    without = frozenset() if listed else _content_only(saga)
    if books is None and not without:
        return ContentBooks.ALL
    return ContentBooks(books, without)


def rule_books(saga: Saga | None) -> RuleBooks:
    """The books whose rules apply in `saga`: a total, a roll, a season's
    result, an activity. Core book included, a Content only book left out;
    RuleBooks.ALL for a saga that hasn't narrowed them, or none."""
    books, without = _books_in_play(saga), _content_only(saga)
    if books is None and not without:
        return RuleBooks.ALL
    return RuleBooks(books, without)


def content_offered(saga: Saga | None, source: str, *, listed: bool = True) -> bool:
    """Whether `saga` offers an entry citing `source` to pick (`listed`:
    see content_books)."""
    return content_books(saga, listed=listed).offers(source)


def rules_apply(saga: Saga | None, source: str) -> bool:
    """Whether the rules of the book(s) `source` cites apply in `saga`."""
    return rule_books(saga).apply_to(source)


def chosen(saga: Saga | None, book: str) -> bool:
    """Whether `saga` has `book` ticked in play: the saved choice."""
    return _in_play(book, _books_in_play(saga))


def saga_sources(saga: Saga | None) -> tuple[str, ...]:
    """The abbreviations of the saga's own sources, in order."""
    return tuple(source.abbreviation for source in saga.sources) if saga else ()


def normalized(
    books_in_play: Iterable[str] | None, sources: Iterable[str] = ()
) -> list[str] | None:
    """What to store as `Saga.books_in_play`: the chosen supplements in
    SUPPLEMENTS order then the chosen saga `sources`, or None when every
    one is chosen (so a book added to the list later is in play too)."""
    if books_in_play is None:
        return None
    every = (*SUPPLEMENTS, *sources)
    chosen = set(books_in_play)
    if chosen >= set(every):
        return None
    return [book for book in every if book in chosen]


def put_in_play(saga: Saga, book: str | None) -> bool:
    """Put `book` (an abbreviation) in play for `saga`, if it is a known
    supplement the saga has out of play: whether anything changed."""
    if book not in SUPPLEMENTS or saga.books_in_play is None:
        return False
    if book in saga.books_in_play:
        return False
    saga.books_in_play = normalized([*saga.books_in_play, book], saga_sources(saga))
    return True


def summary(books_in_play: Iterable[str] | None, sources: Iterable[str] = ()) -> str:
    """A short description of a saga's books, for its detail ("All books",
    "Core book only", "Core book + 3 supplements"), and its own sources
    in play ("+ 1 saga source")."""
    if books_in_play is None:
        return "All books"
    chosen = set(books_in_play)
    count = len(chosen & set(SUPPLEMENTS))
    own = list(sources)
    own_count = len(chosen & set(own))
    if count == len(SUPPLEMENTS) and own_count == len(own):
        return "All books"
    if count == len(SUPPLEMENTS):
        text = "All books"
    elif count == 0:
        text = "Core book only"
    else:
        text = f"Core book + {count} supplement{'s' if count != 1 else ''}"
    if own_count:
        text += f" + {own_count} saga source{'s' if own_count != 1 else ''}"
    return text


def own_source_out(saga: Saga | None, source: str) -> bool:
    """Whether `source` is one of the saga's own sources and out of play:
    what takes the saga's own spells, goods and Mystery Cults citing it out
    of play (a book they cite doesn't)."""
    return (
        bool(source)
        and source in saga_sources(saga)
        and not content_offered(saga, source)
    )


def source_problem(abbreviation: str, taken: Iterable[str]) -> str:
    """Why `abbreviation` can't name a new saga source ("" if it can): it
    is blank, has a ";" (which separates books in a citation), or names a
    book or another source already."""
    abbreviation = abbreviation.strip()
    if not abbreviation:
        return "Give the source an abbreviation."
    if ";" in abbreviation:
        return "An abbreviation can't contain ';'."
    known = {b.lower() for b in (*SOURCEBOOKS, *_ALIASES)}
    if abbreviation.lower() in known:
        return f"{abbreviation} is already a book's abbreviation."
    if abbreviation.lower() in {t.lower() for t in taken}:
        return f"The saga already has a source called {abbreviation}."
    return ""


def title_of(book: str, saga: Saga | None = None) -> str:
    """A book's or saga source's title ("" if unknown)."""
    if book in SOURCEBOOKS:
        return SOURCEBOOKS[book]
    for source in saga.sources if saga else ():
        if source.abbreviation == book:
            return source.title or source.abbreviation
    return ""
