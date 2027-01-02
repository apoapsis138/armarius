"""Everything loaded, as one whole."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Iterator, Mapping
from contextlib import suppress
from dataclasses import dataclass, field, replace
from types import MappingProxyType

from ..records import (
    MAX_CHOICE_LENGTH,
    AbilityKey,
    AbilityXp,
    Art,
    CharacterType,
    Chosen,
    SupernaturalRealm,
    WoundCause,
    check_int,
    check_pack_name,
    parse_catalog_id,
)
from .abilities import Ability, AbilityGroup, AbilityTypeEntry
from .blanks import Blank, folded_choice
from .creation import CreationStage, GivenStage
from .entries import ArtEntry, House
from .events import Event
from .shapes import (
    BOOK_CODES,
    NAME_BLANK,
    Authored,
    BookCodes,
    CatalogEntry,
    Citation,
    EntryRef,
    Held,
    folded,
    naming,
)
from .tables import CitedTable, measure_spec
from .virtues import VirtueFlawAllowance, VirtueOrFlaw, ids_chosen
from .vocabulary import TYPE_BLANK, AbilityType, TableMeasure


@dataclass(frozen=True, slots=True, kw_only=True)
class PackInfo(Authored):
    """The manifest of one loaded Content pack (`pack.json`, ADR 0049)."""

    name: str
    format_version: int

    def __post_init__(self) -> None:
        with naming("name"):
            check_pack_name(self.name, "pack name")
        check_int(self.format_version, "format_version", minimum=1)


def _spelt_out(entry_id: str) -> str:
    """What an id no entry has is called: the name a Virtue or Flaw of the book
    is made from, and any other as it stands."""
    if not entry_id.startswith("vf_"):
        return entry_id
    words = entry_id.removeprefix("vf_").split("_")
    small = {"a", "and", "for", "in", "of", "the", "to", "with"}
    return " ".join(
        word if at and word in small else word.capitalize()
        for at, word in enumerate(words)
    )


def _bracketed(name: str, parts: Collection[str]) -> str:
    return f"{name} ({', '.join(parts)})" if parts else name


@dataclass(frozen=True, slots=True, kw_only=True)
class OutOfPlay:
    """A saga's own source as it stands while its entries take no part in play."""

    source_id: str
    prefix: str
    title: str
    #: Its entries by id, but for any this version can't read.
    entries: Mapping[str, CatalogEntry]
    #: Why it doesn't pass this version's checks; empty if it was only disabled.
    problem: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "entries", MappingProxyType(dict(self.entries)))


@dataclass(frozen=True, slots=True)
class Catalog:
    """Read-only lookup over loaded catalog entries, keyed by catalog id."""

    #: What is in play: all that may be taken, and all that has any effect.
    entries: Mapping[str, CatalogEntry]
    packs: Mapping[str, PackInfo] = field(default_factory=lambda: MappingProxyType({}))
    #: The saga's own sources that aren't. Only names and text are read from
    #: them, by `known`.
    out_of_play: tuple[OutOfPlay, ...] = ()
    #: Authored book and Saga source titles mapped to short codes; missing keys
    #: fall back to the authored title.
    book_codes: Mapping[str, str] = field(default_factory=lambda: BOOK_CODES)
    #: Saga source prefixes mapped to short codes so entries from distinct
    #: sources never collide on shared authored book titles.
    pack_codes: Mapping[str, str] = field(default_factory=dict[str, str])
    _codes: BookCodes = field(init=False, repr=False, compare=False)
    _hash: int = field(init=False, repr=False, compare=False)
    _tables_by_measure: Mapping[TableMeasure, tuple[CitedTable, ...]] = field(
        init=False, repr=False, compare=False
    )
    _allowances: Mapping[CharacterType, VirtueFlawAllowance] = field(
        init=False, repr=False, compare=False
    )
    _ability_types: Mapping[AbilityType, AbilityTypeEntry] = field(
        init=False, repr=False, compare=False
    )
    _arts: Mapping[Art, ArtEntry] = field(init=False, repr=False, compare=False)
    _ability_groups: tuple[AbilityGroup, ...] = field(
        init=False, repr=False, compare=False
    )
    _tends: Mapping[WoundCause, Ability] = field(init=False, repr=False, compare=False)
    #: The kind and name of each Virtue or Flaw that comes in more than one tier.
    _two_tiered: frozenset[tuple[str, str]] = field(
        init=False, repr=False, compare=False
    )
    #: Every creation stage, in the order they are loaded.
    creation_stages: tuple[CreationStage, ...] = field(
        init=False, repr=False, compare=False
    )
    #: Every event in play, in the order they are loaded.
    events: tuple[Event, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        frozen = MappingProxyType(dict(self.entries))
        frozen_packs = MappingProxyType(dict(self.packs))
        for pack_key, pack_info in frozen_packs.items():
            if pack_key != pack_info.name:
                raise ValueError(
                    f"Catalog pack key {pack_key!r} does not match pack name "
                    f"{pack_info.name!r}."
                )
        allowances: dict[CharacterType, VirtueFlawAllowance] = {}
        ability_types: dict[AbilityType, AbilityTypeEntry] = {}
        arts: dict[Art, ArtEntry] = {}
        tends: dict[WoundCause, Ability] = {}
        by_measure: dict[TableMeasure, list[CitedTable]] = {}
        for key, entry in frozen.items():
            if key != entry.id:
                raise ValueError(
                    f"Catalog key {key!r} does not match entry id {entry.id!r}."
                )
            if isinstance(entry, CitedTable):
                group = by_measure.setdefault(entry.measures, [])
                if entry.is_only_one and group:
                    raise ValueError(
                        f"Measure {entry.measures!r} holds only one table."
                    )
                group.append(entry)
            if isinstance(entry, VirtueFlawAllowance):
                if entry.character_type in allowances:
                    raise ValueError(
                        f"A {entry.character_type} has only one allowance."
                    )
                allowances[entry.character_type] = entry
            if isinstance(entry, AbilityTypeEntry):
                if entry.type in ability_types:
                    raise ValueError(f"The type {entry.type!r} has only one entry.")
                ability_types[entry.type] = entry
            if isinstance(entry, ArtEntry):
                if entry.art in arts:
                    raise ValueError(f"The Art {entry.art!r} has only one entry.")
                arts[entry.art] = entry
            if isinstance(entry, Ability):
                for cause in entry.tends:
                    tends.setdefault(cause, entry)
        object.__setattr__(self, "entries", frozen)
        object.__setattr__(self, "packs", frozen_packs)
        frozen_codes = MappingProxyType(dict(self.book_codes))
        frozen_pack_codes = MappingProxyType(dict(self.pack_codes))
        codes = BookCodes(
            books=tuple(sorted(frozen_codes.items())),
            packs=tuple(sorted(frozen_pack_codes.items())),
        )
        object.__setattr__(self, "book_codes", frozen_codes)
        object.__setattr__(self, "pack_codes", frozen_pack_codes)
        object.__setattr__(self, "_codes", codes)
        for name, found in (
            ("_allowances", MappingProxyType(allowances)),
            ("_ability_types", MappingProxyType(ability_types)),
            ("_arts", MappingProxyType(arts)),
            ("_tends", MappingProxyType(tends)),
        ):
            object.__setattr__(self, name, found)
        for name, shape in (
            ("_ability_groups", AbilityGroup),
            ("creation_stages", CreationStage),
            ("events", Event),
        ):
            of_shape = tuple(e for e in frozen.values() if isinstance(e, shape))
            object.__setattr__(self, name, of_shape)
        sizes: defaultdict[tuple[str, str], set[str]] = defaultdict(set)
        for source in (frozen, *(out.entries for out in self.out_of_play)):
            for entry in source.values():
                if isinstance(entry, VirtueOrFlaw):
                    sizes[entry.kind, entry.name].add(entry.size)
        two_tiered = frozenset(key for key, tiers in sizes.items() if len(tiers) > 1)
        object.__setattr__(self, "_two_tiered", two_tiered)
        object.__setattr__(
            self,
            "_tables_by_measure",
            MappingProxyType({key: tuple(items) for key, items in by_measure.items()}),
        )
        object.__setattr__(
            self,
            "_hash",
            hash(
                (
                    tuple(sorted(frozen.items())),
                    tuple(sorted(frozen_packs.items())),
                    codes,
                )
            ),
        )

    def __hash__(self) -> int:
        return self._hash

    @property
    def codes(self) -> BookCodes:
        """The immutable citation code lookup (by source prefix and book title)."""
        return self._codes

    def book_code(self, book: Citation | str) -> str:
        """The short code for `book` (a `Citation` or authored title), or the
        title itself when it has none."""
        if isinstance(book, Citation):
            return self._codes.code_for(book)
        return self.book_codes.get(book) or book

    def cite(self, citation: Citation) -> str:
        """`citation` in its compact form using source prefix and book codes."""
        return self._codes.cite(citation)

    def cite_book(self, citation: Citation) -> str:
        """`citation` shortened by book/source title alone, without substituting
        an entry's own source prefix for another authored book title."""
        return citation.printed_with(self.book_codes)

    def grant_citation(self, by: str, book: str, page: int | None) -> Citation:
        """The citation for a saved grant: the giver's current citation if
        known (keeping book, page and source prefix together), falling back to
        the saved `book` and `page`."""
        giver = self.known(by) if by else None
        if giver is not None:
            return replace(giver.citation, verified=False)
        return Citation(book=book, page=page, verified=False)

    def get(self, entry_id: str) -> CatalogEntry | None:
        """The entry in play with that id."""
        return self.entries.get(entry_id)

    def known(self, entry_id: str) -> CatalogEntry | None:
        """The entry with that id, in play or not: to say what a held one is
        called and what it reads, never for what it does."""
        if (entry := self.entries.get(entry_id)) is not None:
            return entry
        out = self.set_aside(entry_id)
        return None if out is None else out.entries.get(entry_id)

    def chosen_ids(self, held: Held) -> tuple[str, ...]:
        """The id of each entry that fills a blank of `held`. Words are no
        entry's id, whatever they say. While nothing says what `held` asks for,
        each answer may be one."""
        return ids_chosen(held, self.known(held.id))

    def set_aside(self, entry_id: str) -> OutOfPlay | None:
        """The source out of play that the id is from, if it is from one."""
        prefix = entry_id.partition(":")[0]
        return next(
            (out for out in self.out_of_play if out.prefix == prefix != entry_id), None
        )

    def without(self, prefixes: Collection[str]) -> Catalog:
        """The catalog as it is with none of the packs called `prefixes`."""
        return Catalog(
            {
                entry_id: entry
                for entry_id, entry in self.entries.items()
                if parse_catalog_id(entry_id).prefix not in prefixes
            },
            {name: info for name, info in self.packs.items() if name not in prefixes},
        )

    def budget(self, entry_id: str, held: Iterable[Held] = ()) -> CreationStage | None:
        """The creation budget with that id: a stage, or what the Virtue or Flaw
        gives its holders to spend, on what the copies of it in `held` chose as
        well. None if it is neither."""
        entry = self.get(entry_id)
        if isinstance(entry, VirtueOrFlaw) and (gives := entry.creation_xp):
            copies = (self.as_chosen(each) for each in held if each.id == entry_id)
            also = (ref for copy in copies for ref in self._also_for(entry, copy))
            named = {ref.ability_key: ref for ref in (*also, *gives.abilities)}
            gives = replace(gives, abilities=tuple(named.values()))
            return GivenStage(
                id=entry.id,
                name=self.with_tier(entry, NAME_BLANK.sub(r"\1", entry.name)),
                citation=entry.citation,
                xp=gives.most,
                gives=gives,
                grouped=self.grouped(*gives.ability_groups),
            )
        return entry if isinstance(entry, CreationStage) else None

    def _also_for(self, entry: VirtueOrFlaw, held: Held) -> Iterator[EntryRef]:
        """Each Ability that a choice of `held` lets its experience go to."""
        for more in entry.creation_xp.also if entry.creation_xp else ():
            if entry.was_chosen(more.if_chosen, held):
                yield from more.abilities
            for chosen in self.all_aimed_at(entry, held, more.chosen):
                yield EntryRef(id=chosen.value, detail=chosen.detail)

    def tends(self, cause: WoundCause) -> Ability | None:
        """The Ability a wound of that cause is tended with, the first loaded if
        several are."""
        return self._tends.get(cause)

    def magus_default(self) -> Ability | None:
        """The Ability a magus learns in a season nobody planned for them, the
        first loaded if several are."""
        found = (
            each
            for each in self.entries.values()
            if isinstance(each, Ability) and each.magus_default
        )
        return next(found, None)

    def teaching(self) -> Ability | None:
        """The Ability that teaching a class uses, the first loaded if several
        are."""
        return next(
            (
                e
                for e in self.entries.values()
                if isinstance(e, Ability) and e.is_teaching
            ),
            None,
        )

    def literacy(self) -> Ability | None:
        """The Ability that lets its holder read, the first loaded if several do."""
        return next(
            (
                e
                for e in self.entries.values()
                if isinstance(e, Ability) and e.is_literacy
            ),
            None,
        )

    def lore_of(self, realm: SupernaturalRealm) -> Ability | None:
        """The Realm Lore of that realm, the first loaded if several are."""
        return next(
            (
                e
                for e in self.entries.values()
                if isinstance(e, Ability) and e.lore_of == realm
            ),
            None,
        )

    def copying(self) -> AbilityKey | None:
        """The Ability that copying a book uses, the first loaded if several are."""
        return next(
            (
                AbilityKey(e.id, e.copying_detail)
                for e in self.entries.values()
                if isinstance(e, Ability) and e.copying_detail
            ),
            None,
        )

    def grouped(self, *groups: str) -> frozenset[str]:
        """The id of every Ability in those `AbilityGroup`s, with those of each
        group that adds to one of them."""
        inside = [*groups]
        found: set[str] = set()
        for name in inside:  # It grows as what adds to each is found.
            for group in self._ability_groups:
                if group.id == name:
                    found.update(group.abilities)
                elif group.adds_to == name and group.id not in inside:
                    inside.append(group.id)
        return frozenset(found)

    def with_tier(self, entry: VirtueOrFlaw, text: str) -> str:
        """`text`, that entry's name, followed by its tier where the name alone
        wouldn't say which of two is meant."""
        if (entry.kind, entry.name) not in self._two_tiered:
            return text
        return f"{text} ({entry.size.capitalize()})"

    def label(self, held: Held | AbilityXp, *, tiered: bool = True) -> str:
        """What a held thing is called, each of its blanks filled by what was
        chosen and by the blank's own word while nothing is. What fills a blank
        its name leaves out follows in brackets, but for its type, for several
        answers to one blank, for an answer that only led to another and for one
        the entry says to leave out. Its tier comes last where `with_tier` says
        it, unless it is not `tiered`, for where the tier is shown beside it."""
        entry = self.known(held.id)
        if entry is None:
            choices = () if isinstance(held, AbilityXp) else held.choices
            said = [held.detail, *(c.value for c in choices)]
            return _bracketed(_spelt_out(held.id), [each for each in said if each])
        if isinstance(held, AbilityXp) or not isinstance(entry, VirtueOrFlaw):
            return entry.label(held.detail)
        held = self.as_chosen(held)
        unsaid = {TYPE_BLANK, *NAME_BLANK.findall(entry.name)}
        asked = entry.asked_of(held)
        unsaid |= {blank.if_chosen.blank for blank in asked if blank.if_chosen}
        rest = [
            self._shown(entry, chosen)
            for blank in asked
            if blank.name not in unsaid
            and blank.name not in entry.beside_name
            and not blank.several
            and (chosen := entry.answer(held, blank.name))
        ]
        named = _bracketed(self.filled(entry, held, entry.name), rest)
        return self.with_tier(entry, named) if tiered else named

    def left_unsaid(self, held: Held) -> Iterator[tuple[str, str]]:
        """Each blank of `held` that its entry leaves out of what it is called,
        by the blank's own word, with what fills it, but for a House."""
        entry, held = self.known(held.id), self.as_chosen(held)
        if not isinstance(entry, VirtueOrFlaw):
            return
        for blank in entry.asked_of(held):
            if blank.kind == "house":
                continue
            said = [
                self._shown(entry, chosen)
                for chosen in held.choices
                if chosen.blank == blank.name and blank.name in entry.beside_name
            ]
            if said:
                yield blank.name, ", ".join(sorted(said))

    def filled(self, entry: VirtueOrFlaw, held: Held, text: str) -> str:
        """`text` of that entry with its blanks filled as `held` has them."""

        def fill(blank: re.Match[str]) -> str:
            chosen = entry.answer(held, blank[1])
            return self._shown(entry, chosen) if chosen else blank[1]

        return NAME_BLANK.sub(fill, text)

    def answered(self, entry: VirtueOrFlaw, held: Held, text: str) -> str | None:
        """As `filled`; None while a blank in `text` has no answer."""
        if all(entry.answer(held, blank) for blank in NAME_BLANK.findall(text)):
            return self.filled(entry, held, text)
        return None

    def _shown(self, entry: VirtueOrFlaw, chosen: Chosen) -> str:
        for blank in entry.asks:
            if blank.name == chosen.blank and not blank.asks_for_an_entry:
                return blank.shown(chosen.value)
        named = self.known(chosen.value)
        if not isinstance(named, Ability | House):
            return chosen.value
        return named.label(chosen.detail)

    def ref_of(self, held: Held) -> EntryRef:
        """What `held` is and what fills its blanks, however long ago it was
        saved, so that it can be told from what else may be taken or given."""
        now = self.as_chosen(held)
        return EntryRef(id=now.id, detail=now.detail, choices=now.choices)

    def as_chosen[H: Held](self, held: H) -> H:
        """`held` with its answers as choices. One saved before an entry said
        what its blank asks for has its one answer as its detail: words, which
        may be longer than a choice, or the name of what now has an id. Where it
        asks for more, that answers the one blank for the player's own words."""
        entry = self.known(held.id)
        if held.choices or not held.detail or not isinstance(entry, VirtueOrFlaw):
            return held
        blanks = entry.blanks
        if len(blanks) > 1:
            blanks = tuple(b for b in blanks if b.kind == "words" and not b.if_chosen)
        if len(blanks) != 1:
            return held
        [blank] = blanks
        value = self._id_named(blank, held.detail)
        if blank.kind == "house" and not value:
            return held
        value = (value or held.detail)[:MAX_CHOICE_LENGTH].strip()
        chosen = (Chosen(blank=blank.name, value=value),)
        return replace(held, detail="", choices=chosen)

    def _id_named(self, blank: Blank, name: str) -> str:
        """The id of the first thing of that name that may fill `blank`, if there
        is one: a book's own is loaded before what a pack adds. An Ability with a
        blank of its own isn't found by its name."""
        named = {each: blank.shown(each) for each in blank.ids}
        if blank.kind == "ability":
            named = {
                each.id: each.name
                for each in self.entries.values()
                if isinstance(each, Ability) and not each.has_blank
            }
        elif blank.kind == "house":
            named = {
                each.id: each.label()
                for each in self.entries.values()
                if isinstance(each, House) and blank.takes(each)
            }
        found = (each for each, said in named.items() if folded(said) == folded(name))
        return next(found, "")

    def are_alike(self, one: Held, other: Held) -> bool:
        """Whether both are of one entry and count as the same choice of it."""
        entry = self.get(one.id)
        if one.id != other.id:
            return False
        if isinstance(entry, VirtueOrFlaw):
            return entry.are_alike(self.as_chosen(one), self.as_chosen(other))
        return [*map(folded_choice, one.choices)] == [
            *map(folded_choice, other.choices)
        ]

    def check_choices(
        self, held: Held, *, every: bool = True, kept: Collection[Chosen] = ()
    ) -> None:
        """ValueError unless what `held` chooses are answers its Virtue or Flaw
        may have, one for each blank it asks as `held` has it, or different ones
        for a blank that takes several and no more than its count, and none is
        missing where `every` one is needed, but that one with a count, or that
        takes none, may have any fewer. Those `kept` as they were saved may
        be any. Of one the catalog lacks, only that no blank is filled twice can
        be checked."""
        entry = self.get(held.id)
        blanks = entry.asked_of(held) if isinstance(entry, VirtueOrFlaw) else ()
        asks = {blank.name: blank for blank in blanks}
        several = {blank.name for blank in blanks if blank.several}

        def told(chosen: Chosen) -> tuple[str, ...]:
            return folded_choice(chosen) if chosen.blank in several else (chosen.blank,)

        given = [chosen.blank for chosen in held.choices]
        said = Counter(map(told, held.choices))
        new = tuple(Counter(held.choices) - Counter(kept))
        if any(said[told(chosen)] > 1 for chosen in new):
            raise ValueError("Each choice is made once.")
        if not isinstance(entry, VirtueOrFlaw):
            return
        if held.detail or not asks.keys() >= {chosen.blank for chosen in new}:
            raise ValueError(
                "That Virtue or Flaw has no such choice."
                if asks
                else "That Virtue or Flaw has nothing to fill in."
            )
        for chosen in new:
            blank = asks[chosen.blank]
            self._check_choice(blank, chosen)
            if blank.count and given.count(blank.name) > blank.count:
                raise ValueError(f"They can choose no more than {blank.how_many}.")
        groups = list(entry.choice_groups)
        if entry.choices_differ:
            groups += [
                (b.name,) for b in entry.blanks if b.name in asks and not b.several
            ]
        if groups:
            by_blank = {c.blank: folded_choice(c)[1:] for c in held.choices}
            touched = {c.blank for c in new}
            filled = [
                (g, tuple(by_blank[n] for n in g))
                for g in groups
                if all(n in by_blank for n in g)
            ]
            values = [v for _, v in filled]
            if any(values.count(v) > 1 and touched.intersection(g) for g, v in filled):
                raise ValueError("Its choices must differ.")
        needed = [b.name for b in blanks if every and not b.may_be_short]
        if missing := [name for name in needed if name not in given]:
            raise ValueError(
                f"That Virtue or Flaw needs its {' and its '.join(missing)} chosen."
            )

    def aimed_at(self, entry: VirtueOrFlaw, held: Held, blank: str) -> Chosen | None:
        """What `held` chose for that blank, for a `Modifier` to change. None if
        it chose nothing, or what the blank may no longer be filled with."""
        return next(self.all_aimed_at(entry, held, blank), None)

    def all_aimed_at(
        self, entry: VirtueOrFlaw, held: Held, name: str
    ) -> Iterator[Chosen]:
        """Each answer of `held` to that blank, if it asks it, that may still
        fill it."""
        for blank in entry.asked_of(held):
            for chosen in held.choices:
                if blank.name == name == chosen.blank:
                    with suppress(ValueError):
                        self._check_choice(blank, chosen)
                        yield chosen

    def _check_choice(self, blank: Blank, chosen: Chosen) -> None:
        ability = self.get(chosen.value) if blank.kind == "ability" else None
        if isinstance(ability, Ability):
            if ability.id in blank.leaves_out:
                raise ValueError(f"{ability.unfilled()} is given already.")
            if not blank.takes(ability):
                if blank.no_languages and ability.is_language:
                    raise ValueError("Languages can't be chosen.")
                types = " or ".join(each.capitalize() for each in blank.types)
                raise ValueError(
                    f"Its {blank.name} must be an Ability of type {types}."
                )
            if ability.has_blank and not chosen.detail:
                raise ValueError(f"Say which {ability.blank} the Ability is of.")
            if chosen.detail and not ability.has_blank:
                raise ValueError("That Ability has nothing to fill in.")
        elif chosen.detail:
            raise ValueError("Only an Ability that is chosen has more to say.")
        elif blank.kind == "house" and blank.takes(self.get(chosen.value)):
            return
        elif blank.kind != "words" and chosen.value not in blank.ids:
            raise ValueError(f"What is chosen can't be its {blank.name}.")

    def allowance_for(self, kind: CharacterType) -> VirtueFlawAllowance | None:
        """What Virtues and Flaws that type may start with, or None if no
        entry says."""
        return self._allowances.get(kind)

    def ability_type(self, type: AbilityType) -> AbilityTypeEntry | None:
        """Who may learn that type of Ability, or None if no entry says."""
        return self._ability_types.get(type)

    def art(self, art: Art) -> ArtEntry | None:
        """The entry for that Hermetic Art, or None if unloaded."""
        return self._arts.get(art)

    def table_for(self, measures: TableMeasure) -> CitedTable | None:
        """The single table for a measure that holds one, or None if unloaded."""
        if measure_spec(measures).multiplicity != "one":
            raise ValueError(
                f"Measure {measures!r} holds several tables; look one up by id."
            )
        found = self._tables_by_measure.get(measures)
        return found[0] if found else None

    def table(self, entry_id: str, *, measures: TableMeasure) -> CitedTable | None:
        """A loaded table by id, for a measure that holds several."""
        if measure_spec(measures).multiplicity != "several":
            raise ValueError(
                f"Measure {measures!r} holds one table; look it up with table_for."
            )
        entry = self.entries.get(entry_id)
        if isinstance(entry, CitedTable) and entry.measures == measures:
            return entry
        return None

    def __contains__(self, entry_id: object) -> bool:
        return entry_id in self.entries

    def __len__(self) -> int:
        return len(self.entries)
