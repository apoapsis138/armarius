"""Loader for authored catalog data, checked at the boundary (ADR 0049).

Every file is checked whole against the shapes in this package, read strictly,
before any entry enters the `Catalog`. Any non-blank `book`, optional `page >= 1`,
and boolean `verified` pass the shared pack/catalog schema; shipped catalogs
loaded via `load_catalog()` additionally require a printed page (`page >= 1`)
on every entry and nested citation, and `load_definitive_edition()` requires
`verified: true` and listed sourcebooks. Duplicate entry ids
across all loaded files, subfolders and folders are refused.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from .. import DATA_DIR
from ..records import parse_catalog_id
from .abilities import Ability, AbilityTypeEntry
from .conditions import (
    BarsPositiveReputation,
    CreatedAsAnotherHouse,
    MayEnter,
    leaves,
    states_named,
)
from .contents import Catalog, PackInfo
from .effects import InCircumstance, OtherPersonIs
from .entries import ArtEntry, House, MagicalTradition
from .grants import OpenSlot
from .packs import DEFAULT_PACK_LIMITS, PACK_MANIFEST, PackLimits, os_error, read_pack
from .reading import CatalogError, citations_in, parse_entries
from .references import (
    REFERENCE_CHECKS,
    ReferenceExtractor,
    check_references,
    given_by,
    virtues_given,
)
from .same_as import with_copied
from .shapes import DE_BOOK, CatalogEntry
from .tables import CitedTable
from .virtues import VirtueFlawAllowance, VirtueOrFlaw
from .vocabulary import HouseSlotKey

DATA_DE = DATA_DIR / "de"
#: The books whose advice on what is gained in play an entry may quote, though
#: no entry comes from them.
ADVISING_BOOKS: Final = frozenset({"Grogs"})


def _check_source(
    entry: CatalogEntry,
    source: str,
    *,
    require_verified: bool,
    allowed_books: Collection[str] | None,
) -> None:
    if require_verified and not entry.verified:
        raise CatalogError(
            f"{source}: entry {entry.id!r} is not verified (verified: true required)."
        )
    for path, citation in citations_in(entry):
        if citation.page is None:
            where = ".".join(str(part) for part in path[:-1])
            at = f" {where}" if where else ""
            raise CatalogError(
                f"{source}: entry {entry.id!r}{at} requires a printed page."
            )
    if allowed_books is not None and entry.citation.book not in allowed_books:
        raise CatalogError(f"{source}: entry {entry.id!r} names an unlisted book.")
    advice = entry.gain_advice if isinstance(entry, VirtueFlawAllowance) else ()
    for index, each in enumerate(advice):
        listed = allowed_books is None or each.citation.book in allowed_books
        if not listed and each.citation.book not in ADVISING_BOOKS:
            raise CatalogError(
                f"{source}: entry {entry.id!r} gain_advice.{index} names an "
                "unlisted book."
            )


#: How many stages the increases of a catalog may be apart from in all. What
#: experience counts for is worked out for each lot of them, so one more
#: doubles the work.
MOST_STAGES_APART = 4


def _check_virtues_and_flaws(
    entries: Iterable[tuple[str, CatalogEntry]], catalog: Catalog
) -> None:
    """Refuse a Reputation of a type no table has, a Supernatural Ability that
    experience must be spent on, a state nothing lets a character be in, and an
    increase apart from one stage too many. What each needs may be in any file,
    so every one is loaded."""
    apart = {
        increase.apart_from
        for entry in catalog.entries.values()
        if isinstance(entry, VirtueOrFlaw)
        for increase in entry.creation.xp_increases
        if increase.apart_from
    }
    offered = {
        fact.target
        for entry in catalog.entries.values()
        if isinstance(entry, VirtueOrFlaw)
        for fact in entry.facts_of(MayEnter)
    }
    for rel, entry in entries:
        if not isinstance(entry, VirtueOrFlaw):
            continue
        increases = entry.creation.xp_increases
        if len(apart) > MOST_STAGES_APART and any(i.apart_from for i in increases):
            raise CatalogError(
                f"{rel}: entry {entry.id!r} creation.xp_increases: increases may be "
                f"apart from {MOST_STAGES_APART} creation stages in all."
            )
        for each in (
            each
            for given in entry.grants.reputations
            for each in entry.reputation_types(given)
        ):
            if catalog.table(each, measures="reputation_type") is None:
                raise CatalogError(
                    f"{rel}: entry {entry.id!r} gives a Reputation of a type "
                    f"no table has, {each!r}."
                )
        for bars in entry.facts_of(BarsPositiveReputation):
            if (
                bars.of_type is not None
                and catalog.table(bars.of_type, measures="reputation_type") is None
            ):
                raise CatalogError(
                    f"{rel}: entry {entry.id!r} bars a Reputation of a type no table "
                    f"has, {bars.of_type!r}."
                )
        for index, ref in enumerate(
            entry.must_spend.abilities if entry.must_spend else ()
        ):
            ability = catalog.get(ref.id)
            if isinstance(ability, Ability) and ability.type == "supernatural":
                raise CatalogError(
                    f"{rel}: entry {entry.id!r} must_spend.abilities.{index} names "
                    f"{ref.id!r}, a Supernatural Ability, which only a Virtue or "
                    "The Gift opens."
                )
        for what, items in (
            ("modifiers", entry.modifiers),
            ("facts", entry.facts),
            ("grants.reputations", entry.grants.reputations),
        ):
            for index, item in enumerate(items):
                when = item.when
                if when is None or isinstance(when, InCircumstance | OtherPersonIs):
                    continue
                if not offered.issuperset(states_named(leaves(when))):
                    raise CatalogError(
                        f"{rel}: entry {entry.id!r} {what}.{index}.when names a "
                        "state nothing offers."
                    )


def _read_plain_text(path: Path, rel: str) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise CatalogError(f"{rel}: could not be read as UTF-8.") from None
    except OSError as error:
        raise os_error(rel, error) from None


def _check_entry_prefix(raw_id: str, rel: str, expected_prefix: str | None) -> None:
    prefix = parse_catalog_id(raw_id, "entry id").prefix
    if expected_prefix is None:
        if prefix is not None:
            raise CatalogError(
                f"{rel}: shipped catalog entry {raw_id!r} must not carry a pack prefix."
            )
    elif prefix != expected_prefix:
        raise CatalogError(
            f"{rel}: entry {raw_id!r} must use pack prefix '{expected_prefix}:'."
        )


def _only_one(entry: CatalogEntry) -> tuple[str, str] | None:
    """`(slot_key, refusal)` if at most one entry may fill that slot."""
    match entry:
        case CitedTable() if entry.is_only_one:
            words = f"measure {entry.measures!r} already has a table"
            return (words, words)
        case VirtueFlawAllowance():
            words = f"a {entry.character_type} already has an allowance"
            return (words, words)
        case AbilityTypeEntry():
            words = f"the type {entry.type!r} already has an entry"
            return (words, words)
        case ArtEntry():
            slot = f"the Art {entry.art!r} already has an entry"
            return (slot, f"entry {entry.id!r} art: {slot}")
        case _:
            return None


@dataclass(slots=True)
class CatalogBuild:
    """Mutable working state for the making of one `Catalog`, discarded whole if
    any file or check fails."""

    loaded: dict[str, CatalogEntry]
    packs: dict[str, PackInfo]
    #: Unique slot keys taken by loaded entries.
    taken: set[str]
    new_entries: list[tuple[str, CatalogEntry]]

    @classmethod
    def from_base(cls, base: Catalog | None) -> CatalogBuild:
        loaded: dict[str, CatalogEntry] = {} if base is None else dict(base.entries)
        packs: dict[str, PackInfo] = {} if base is None else dict(base.packs)
        return cls(
            loaded=loaded,
            packs=packs,
            taken={slot[0] for entry in loaded.values() if (slot := _only_one(entry))},
            new_entries=[],
        )

    def add_files(
        self,
        directory: Path,
        files: Iterable[Path],
        *,
        require_verified: bool,
        allowed_books: Collection[str] | None,
    ) -> None:
        """Add a shipped book's entries from its files."""
        for path in files:
            label = path.relative_to(directory).as_posix()
            for entry in parse_entries(_read_plain_text(path, label), label):
                _check_entry_prefix(entry.id, label, None)
                _check_source(
                    entry,
                    label,
                    require_verified=require_verified,
                    allowed_books=allowed_books,
                )
                self.add(label, entry)

    def add_pack(
        self, info: PackInfo, entries: Iterable[tuple[str, CatalogEntry]]
    ) -> None:
        """Add a pack's entries, each with what a refusal is to call it."""
        self.packs[info.name] = info
        for label, entry in entries:
            _check_entry_prefix(entry.id, label, info.name)
            self.add(label, entry)

    def add(self, label: str, entry: CatalogEntry) -> None:
        if entry.id in self.loaded:
            raise CatalogError(f"{label}: duplicate catalog entry id {entry.id!r}.")
        if (slot := _only_one(entry)) is not None:
            key, words = slot
            if key in self.taken:
                raise CatalogError(f"{label}: {words}.")
            self.taken.add(key)
        self.loaded[entry.id] = entry
        self.new_entries.append((label, entry))

    def finish(
        self,
        base: Catalog | None,
        extra_reference_checks: Iterable[ReferenceExtractor] = (),
    ) -> Catalog:
        # Each from the entries as they are written, so in any order.
        self.new_entries = [
            (label, with_copied(label, entry, self.loaded))
            for label, entry in self.new_entries
        ]
        self.loaded |= {entry.id: entry for _, entry in self.new_entries}
        checks = (*REFERENCE_CHECKS, *extra_reference_checks)
        # Base entries are checked as well: a pack may supply what one of them
        # awaits.
        to_check: list[tuple[str, CatalogEntry]] = (
            self.new_entries
            if base is None
            else [*((("<base>", e)) for e in base.entries.values()), *self.new_entries]
        )
        new_sources = {entry.id: source for source, entry in self.new_entries}
        check_references(to_check, self.loaded, checks, new_sources)
        catalog = Catalog(self.loaded, self.packs)
        _check_virtues_and_flaws(self.new_entries, catalog)
        _check_gifts(catalog, new_sources)
        return catalog


def _check_gifts(catalog: Catalog, new_sources: Mapping[str, str]) -> None:
    """Refuse a gift or an option with a choice, which nobody could answer, one
    that doesn't fill each of its blanks with what may fill it, one from a
    Virtue or Flaw that gives more in turn, so that what one take gives has an
    end, and one from a House that names the House they were created in. It reads every entry, as a pack may add one the base only names, and
    says which file has the giver, or what is given if the base has the giver."""
    for giver in catalog.entries.values():
        for where, ref in virtues_given(giver):
            given = catalog.get(ref.id)
            if not isinstance(given, VirtueOrFlaw):
                continue
            source = new_sources.get(giver.id) or new_sources.get(ref.id, "<base>")
            said = f"{source}: entry {giver.id!r} {where} gives {ref.id!r}"
            try:
                catalog.check_choices(ref)
            except ValueError as error:
                raise CatalogError(f"{said}. {error}") from None
            if given.grants.choices:
                raise CatalogError(f"{said}, which has a choice to make.")
            if isinstance(giver, VirtueOrFlaw) and given.grants.entries:
                raise CatalogError(f"{said}, which gives more in turn.")
            origins = {fact.chosen for fact in given.facts_of(CreatedAsAnotherHouse)}
            if isinstance(giver, House) and any(
                chosen.blank in origins for chosen in ref.choices
            ):
                raise CatalogError(
                    f"{said} and names the House they were created in, which is "
                    "the one that gives it."
                )
        if isinstance(giver, MagicalTradition):
            _check_tradition_entries(catalog, giver, new_sources)
        for where, grants in given_by(giver).items():
            for index, slot in enumerate(grants.slots):
                given = catalog.get(slot.entry) if slot.entry else None
                if not isinstance(given, VirtueOrFlaw):
                    continue
                source = new_sources.get(giver.id) or new_sources.get(
                    given.id, "<base>"
                )
                said = f"{source}: entry {giver.id!r} {where}.slots.{index} names {given.id!r}"
                if given.grants.choices:
                    raise CatalogError(f"{said}, which has a choice to make.")
                if not given.fits_slot(slot):
                    raise CatalogError(f"{said}, which doesn't fit that slot.")


_TRADITION_SLOTS: Final[Mapping[HouseSlotKey, OpenSlot]] = {
    "minor_virtue": OpenSlot(
        key="minor_virtue",
        name="Minor Hermetic Virtue",
        kind="virtue",
        size="minor",
        category="hermetic",
    ),
    "major_virtue": OpenSlot(
        key="major_virtue",
        name="Major non-Hermetic Virtue",
        kind="virtue",
        size="major",
        outside_category="hermetic",
    ),
    "major_flaw": OpenSlot(
        key="major_flaw",
        name="Major Hermetic Flaw",
        kind="flaw",
        size="major",
        category="hermetic",
    ),
}


def _check_tradition_entries(
    catalog: Catalog,
    tradition: MagicalTradition,
    new_sources: Mapping[str, str],
) -> None:
    """Verify a magical tradition's House entries fit House Ex Miscellanea's
    slots and its suggested entries have valid choices."""
    for index, gift in enumerate(tradition.house_gifts):
        given = catalog.get(gift.entry.id)
        if not isinstance(given, VirtueOrFlaw):
            continue
        slot = _TRADITION_SLOTS[gift.slot]
        if not given.fits_slot(slot, gift.entry):
            source = new_sources.get(tradition.id) or new_sources.get(
                given.id, "<base>"
            )
            raise CatalogError(
                f"{source}: entry {tradition.id!r} house_gifts.{index}.entry "
                f"names {given.id!r}, which doesn't fit {slot.name}."
            )
    for index, ref in enumerate(tradition.suggested):
        given = catalog.get(ref.id)
        if not isinstance(given, VirtueOrFlaw):
            continue
        try:
            catalog.check_choices(ref, every=False)
        except ValueError as error:
            source = new_sources.get(tradition.id) or new_sources.get(
                given.id, "<base>"
            )
            raise CatalogError(
                f"{source}: entry {tradition.id!r} suggested.{index} names "
                f"{ref.id!r}. {error}"
            ) from None


def load_catalog(
    *directories: Path,
    base: Catalog | None = None,
    require_verified: bool = False,
    allowed_books: Collection[str] | None = None,
    extra_reference_checks: Iterable[ReferenceExtractor] = (),
) -> Catalog:
    """Load and validate every `.json` catalog file under `directories`
    (including subfolders), refusing duplicate or prefixed entry ids across all
    loaded files and folders. Shipped books stay unprefixed; Content packs
    load through `load_pack`."""
    if not directories:
        raise CatalogError("At least one catalog folder is required.")
    build = CatalogBuild.from_base(base)
    for directory in directories:
        if not directory.is_dir():
            raise CatalogError(f"Catalog folder {directory.name!r} does not exist.")
        files = sorted(path for path in directory.rglob("*.json") if path.is_file())
        if not files:
            raise CatalogError(
                f"Catalog folder {directory.name!r} holds no .json files."
            )
        build.add_files(
            directory,
            files,
            require_verified=require_verified,
            allowed_books=allowed_books,
        )
    return build.finish(base, extra_reference_checks)


def load_pack(
    *directories: Path,
    base: Catalog | None = None,
    extra_reference_checks: Iterable[ReferenceExtractor] = (),
    limits: PackLimits = DEFAULT_PACK_LIMITS,
) -> Catalog:
    """Load and validate one or more Content pack folders on top of `base`
    (ADR 0049). Each pack folder holds one `pack.json` manifest naming the pack
    and its `format_version`, plus entry `.json` files whose entry ids all carry
    `<pack>:` as prefix."""
    if not directories:
        raise CatalogError("At least one pack folder is required.")
    build = CatalogBuild.from_base(base)
    seen_prefixes: set[str] = set(build.packs) | {
        prefix
        for entry_id in build.loaded
        if (prefix := parse_catalog_id(entry_id, "entry id").prefix) is not None
    }
    for directory in directories:
        pack = read_pack(directory, limits=limits)
        name = pack.info.name
        if name in seen_prefixes:
            raise CatalogError(
                f"{pack.folder}/{PACK_MANIFEST}: pack {name!r} is already loaded."
            )
        seen_prefixes.add(name)
        build.add_pack(pack.info, pack.entries())
    return build.finish(base, extra_reference_checks)


def load_definitive_edition() -> Catalog:
    """Load the shipped Definitive Edition catalog with no supplements."""
    return load_catalog(DATA_DE, require_verified=True, allowed_books=(DE_BOOK,))
