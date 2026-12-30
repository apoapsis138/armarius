"""What every authored shape is made of: how it is read and refused, its
citation, and an entry's own id and name."""

from __future__ import annotations

import re
from collections.abc import Callable, Generator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from types import MappingProxyType
from typing import Annotated, Any, ClassVar, Final, cast, get_args

from ..records import (
    ARTS,
    BLANK_NAME,
    AbilityKey,
    Chosen,
    NonBlankText,
    TakenEntry,
    check_catalog_id,
    check_int,
    fold_text,
    in_order,
)


class Authored:
    """A shape an author writes in JSON, read as strictly as it is declared."""

    __slots__ = ()
    __pydantic_config__: ClassVar[dict[str, Any]] = {"extra": "forbid", "strict": True}


class BadField(ValueError):
    """A refusal that says which field it is about, as a path from the shape
    that refuses."""

    def __init__(self, words: str, *path: str | int) -> None:
        super().__init__(words)
        self.path = path


@contextmanager
def naming(*path: str | int) -> Generator[None]:
    """Say that whatever is refused inside is about the field at `path`."""
    try:
        yield
    except ValueError as error:
        inner = error.path if isinstance(error, BadField) else ()
        raise BadField(str(error), *path, *inner) from None


@dataclass(frozen=True, slots=True)
class AtLeast:
    """Marks an authored integer's least value, refused in pydantic's own words
    with no value repeated, as a wrong type is."""

    least: int

    def __get_pydantic_core_schema__(
        self, source: object, handler: Callable[[object], dict[str, Any]]
    ) -> dict[str, Any]:
        return {**handler(source), "ge": self.least}


@dataclass(frozen=True, slots=True)
class NotWritten:
    """Marks a shape whose field `key` an author can't write where it is used."""

    key: str

    def __get_pydantic_core_schema__(
        self, source: object, handler: Callable[[object], dict[str, Any]]
    ) -> dict[str, Any]:
        return {
            "type": "function-before",
            "function": {"type": "no-info", "function": self._refuse},
            "schema": handler(source),
        }

    def _refuse(self, raw: object) -> object:
        if isinstance(raw, dict) and self.key in raw:
            raise ValueError(f"{self.key} can't be written here")
        return cast(object, raw)


def written_kind(raw: object) -> str | None:
    """The `kind` an authored object says it is: None if it doesn't say, and
    empty, which is no kind, if what it says isn't text."""
    if not isinstance(raw, dict) or "kind" not in raw:
        return None
    kind = cast(dict[str, object], raw)["kind"]
    return kind if isinstance(kind, str) else ""


def _unlabelled(raw: Mapping[str, object]) -> dict[str, object]:
    return {key: value for key, value in raw.items() if key != "kind"}


@dataclass(frozen=True, slots=True)
class ByKind:
    """Marks a union of shapes, each written with its class's `kind`. The plain
    dict it answers with is how pydantic takes a schema."""

    #: The kind of one that doesn't say, if it needn't.
    unsaid: str | None = None

    def _written(self, raw: object) -> str | None:
        kind = written_kind(raw)
        return self.unsaid if kind is None and isinstance(raw, dict) else kind

    def __get_pydantic_core_schema__(
        self, source: object, handler: Callable[[object], dict[str, Any]]
    ) -> dict[str, Any]:
        shapes = get_args(source)
        choices = {
            shape.kind: {
                "type": "function-before",
                "function": {"type": "no-info", "function": _unlabelled},
                "schema": handler(shape),
            }
            for shape in shapes
        }
        if len(choices) != len(shapes):
            raise TypeError("two shapes are written with one kind")
        return {
            "type": "tagged-union",
            "discriminator": self._written,
            "choices": choices,
        }


BY_KIND: Final = ByKind()


DE_BOOK: Final[str] = "Ars Magica Fifth Edition: Definitive Edition"

#: Above this length, an entry carries a short summary beside its full text.
LONG_TEXT: Final = 750


#: Full display titles where a book's authored title is verbose.
BOOK_TITLES: Final[Mapping[str, str]] = MappingProxyType(
    {DE_BOOK: "Ars Magica Definitive Edition"}
)


#: Short codes for books, keyed by the exact title a pack writes. A title
#: not listed here is cited in full.
BOOK_CODES: Final[Mapping[str, str]] = MappingProxyType(
    {
        DE_BOOK: "DE",
        "Art & Academe": "A&A",
        "Ancient Magic": "AM",
        "Antagonists": "Ant",
        "Apprentices": "App",
        "Against the Dark: The Transylvanian Tribunal": "AtD",
        "Blood and Sand: The Levant Tribunal": "B&S",
        "Between Sand and Sea: Mythic Africa": "BS&S",
        "City & Guild": "C&G",
        "Calebais: The Broken Covenant": "Cal",
        "Covenants": "Covenants",
        "The Dragon and the Bear: The Novgorod Tribunal": "D&B",
        "Dies Irae": "DI",
        "Faith & Flame: The Provençal Tribunal": "F&F",
        "The Grand Grimoire of Hermetic Spells": "GGHS",
        "Guardians of the Forests: The Rhine Tribunal": "GotF",
        "Grogs": "Grogs",
        "Hedge Magic, Revised Edition": "HMRE",
        "Houses of Hermes: Mystery Cults": "HoH:MC",
        "Houses of Hermes: Societates": "HoH:S",
        "Houses of Hermes: True Lineages": "HoH:TL",
        "Hooks": "Hooks",
        "Hermetic Projects": "HP",
        "Heirs to Merlin: The Stonehenge Tribunal": "HtM",
        "The Lion and the Lily: The Normandy Tribunal": "L&L",
        "Legends of Hermes": "LoH",
        "Land of Fire and Ice": "LFI",
        "Lands of the Nile": "LotN",
        "Lords of Men": "LoM",
        "Mythic Locations": "ML",
        "Mythic Christianity": "MC",
        "Magi of Hermes": "MoH",
        "Rival Magic": "RM",
        "Realms of Power: The Divine": "RoP:D",
        "Realms of Power: Faerie": "RoP:F",
        "Realms of Power: The Infernal": "RoP:I",
        "Realms of Power: Magic": "RoP:M",
        "Secrets in Sand": "SiS",
        "Sanctuary of Ice: The Greater Alps Tribunal": "SoI",
        "The Church": "TC",
        "The Cradle and the Crescent": "TC&TC",
        "The Contested Isle: The Hibernian Tribunal": "TCI",
        "Transforming Mythic Europe": "TME",
        "The Mysteries, Revised Edition": "TMRE",
        "Tales of Mythic Europe": "ToME",
        "Tales of Power": "ToP",
        "The Sundered Eagle: The Theban Tribunal": "TSE",
        "Through the Aegis": "TtA",
        "Thrice-Told Tales": "TTT",
    }
)


NAME_BLANK: Final = re.compile(rf"\{{({BLANK_NAME.pattern})\}}")


def check_blank(text: str, *, several: bool = False) -> str:
    """`text`, holding at most one `{blank}` unless it may hold `several`.
    ValueError for any other brace."""
    rest = NAME_BLANK.sub("", text, count=0 if several else 1)
    if "{" in rest or "}" in rest:
        many = "only a" if several else "one"
        raise ValueError(f"may hold {many} {{blank}} in lower-case words")
    return text


def fill_blank(text: str, detail: str) -> str:
    """`text` with its blank filled by `detail`, or by the blank's own word
    while there is none."""
    return NAME_BLANK.sub(lambda blank: detail or blank[1], text)


def check_non_blank(value: object, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{what} must not be empty.")
    return value


def check_counts(shape: object, *names: str, least: int = 0) -> None:
    """Require each field named to be `least` or more, or None where it may be."""
    for name in names:
        if (value := getattr(shape, name)) is not None:
            with naming(name):
                check_int(value, name, minimum=least)


def check_texts(shape: object, *names: str) -> None:
    """Require each field named to be trimmed text."""
    for name in names:
        with naming(name):
            check_trimmed(getattr(shape, name), name)


def check_summary(text: str, summary: str) -> None:
    """Require a summary of a text over `LONG_TEXT`, and only of one."""
    with naming("summary"):
        if len(summary) > LONG_TEXT:
            raise ValueError(f"at most {LONG_TEXT} characters")
        if len(text) > LONG_TEXT and not summary:
            raise ValueError(f"a text over {LONG_TEXT} characters needs one")
        if len(text) <= LONG_TEXT and summary:
            raise ValueError(f"summary given for text within {LONG_TEXT} characters")


def folded(text: str) -> str:
    """`text` as it compares, whatever its spaces and case."""
    return fold_text(text)


def check_trimmed(value: object, what: str) -> str:
    """Require text with no leading or trailing spaces."""
    if not isinstance(value, str):
        raise ValueError(f"{what} must be text")
    if value != value.strip():
        raise ValueError(f"{what} must not start or end with spaces")
    return value


def check_bool(value: object, what: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{what} must be a bool.")
    return value


@dataclass(frozen=True, slots=True)
class BookCodes:
    """Short codes for books (by authored title) and Saga sources (by unique
    prefix). An entry's owning source prefix takes precedence over book title;
    anything absent falls back to its authored title."""

    books: tuple[tuple[str, str], ...] = tuple(BOOK_CODES.items())
    packs: tuple[tuple[str, str], ...] = ()

    def lookup(self, citation: Citation) -> str | None:
        if citation.pack:
            for prefix, abbr in self.packs:
                if prefix == citation.pack:
                    return abbr or None
        for book, code in self.books:
            if book == citation.book:
                return code or None
        return None

    def code_for(self, citation: Citation) -> str:
        return self.lookup(citation) or citation.book

    def cite(self, citation: Citation) -> str:
        code = self.lookup(citation)
        if citation.page is None:
            return code or citation.book
        book = code or f"{citation.book},"
        return f"{book} p. {citation.page}"


SHIPPED_CODES: Final[BookCodes] = BookCodes()


@dataclass(frozen=True, slots=True, kw_only=True)
class Citation(Authored):
    """Where a rule or catalog entry is printed, and whether it is verified."""

    book: str
    page: Annotated[int, AtLeast(1)] | None = None
    verified: bool
    #: Owning Saga source prefix stamped by `saga_catalog` when `book` is not a
    #: shipped book; empty for shipped entries and ad-hoc citations.
    pack: str = ""

    def __post_init__(self) -> None:
        with naming("book"):
            book = NonBlankText(self.book)
        object.__setattr__(self, "book", book.text)
        check_bool(self.verified, "Citation verified")
        if self.page is not None:
            with naming("page"):
                check_int(self.page, "Citation page", minimum=1)

    def printed_with(self, codes: BookCodes | Mapping[str, str]) -> str:
        """As a compact citation reads: the code in `codes` or full title,
        followed by the page when one is given."""
        if isinstance(codes, BookCodes):
            return codes.cite(self)
        code = codes.get(self.book)
        if self.page is None:
            return code or self.book
        book = code or f"{self.book},"
        return f"{book} p. {self.page}"

    @property
    def printed(self) -> str:
        """As a screen cites it from the shipped book codes alone."""
        return self.printed_with(BOOK_CODES)

    @property
    def in_full(self) -> str:
        """As an Inspector Source line reads: full display title, followed by
        the page when one is given."""
        title = BOOK_TITLES.get(self.book, self.book)
        return title if self.page is None else f"{title}, p. {self.page}"


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogEntry(Authored):
    """What every authored entry has. Its `name` may hold one `{blank}` that
    whoever holds the entry fills in, as `Area Lore: {region}` does."""

    id: str
    name: str
    citation: Citation

    #: Whether its name may hold several blanks, each of which it declares.
    several_blanks: ClassVar[bool] = False

    def __post_init__(self) -> None:
        with naming("id"):
            check_catalog_id(self.id, "entry id")
            if self.id in ARTS:  # A creation ledger names an Art by that.
                raise ValueError("an entry's id can't be the name of an Art")
        with naming("name"):
            check_blank(check_non_blank(self.name, "name"), several=self.several_blanks)

    @property
    def verified(self) -> bool:
        return self.citation.verified

    @property
    def has_blank(self) -> bool:
        return NAME_BLANK.search(self.name) is not None

    @property
    def blank(self) -> str:
        """The word in the name's blank; empty if it has none."""
        found = NAME_BLANK.search(self.name)
        return found[1] if found else ""

    def label(self, detail: str = "") -> str:
        """The name with its blank filled by `detail`."""
        return fill_blank(self.name, detail)

    def unfilled(self, word: str = "") -> str:
        """The name with its blank's own word, or `word`, in brackets, which
        some names have around the blank already."""
        word = word or self.blank
        return self.label(word if "({" in self.name else f"({word})")


@dataclass(frozen=True, slots=True, kw_only=True)
class EntryRef(Authored):
    """A catalog entry named by another, with what fills its name's blank: a
    `detail`, or for a Virtue or Flaw its `choices`."""

    id: str
    detail: str = ""
    choices: tuple[Chosen, ...] = ()

    def __post_init__(self) -> None:
        check_catalog_id(self.id, "entry id")
        if self.detail != self.detail.strip():
            raise ValueError("detail must not start or end with spaces.")
        object.__setattr__(self, "choices", in_order(self.choices))

    @property
    def ability_key(self) -> AbilityKey:
        return AbilityKey(self.id, self.detail)


#: A Virtue, a Flaw or a spell as someone holds it or is to be given it.
Held = TakenEntry | EntryRef


@dataclass(frozen=True, slots=True, kw_only=True)
class NotApplied(Authored):
    """An effect the entry has that nothing here works out: which moment of the
    app brings it and with which rules, or why it stays with the troupe."""

    effect: str
    moment: str = ""
    rules: str = ""
    at_table: str = ""

    def __post_init__(self) -> None:
        with naming("effect"):
            check_non_blank(self.effect, "effect")
        check_texts(self, "effect", "moment", "rules", "at_table")
        if bool(self.moment) != bool(self.rules):
            raise ValueError("an effect to come needs its moment and its rules")
        if bool(self.moment) == bool(self.at_table):
            raise ValueError("say what will apply it, or why it stays at the table")
