"""Loader for authored catalog data, checked at the boundary (ADR 0049).

Every file is checked whole against the shapes in `models.py`, read strictly,
before any entry enters the `Catalog`. Any non-blank `book` and boolean `verified` pass the shared
pack/catalog schema; shipped catalogs additionally require `verified: true`
and listed sourcebooks via `load_definitive_edition()`. Duplicate entry ids
across all loaded files, subfolders and folders are refused.
"""

from __future__ import annotations

import json
import os
import re
import stat
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass, fields, is_dataclass, replace
from functools import partial
from pathlib import Path
from typing import Annotated, Final, Literal, cast

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Discriminator,
    Tag,
    TypeAdapter,
    ValidationError,
)

from .. import DATA_DIR
from ..records import (
    check_int,
    check_plain_id,
    is_whole_number,
    parse_catalog_id,
)
from .models import (
    DE_BOOK,
    STAGE_TOTALS,
    TARGETS,
    Ability,
    AbilityGroup,
    AbilityTypeEntry,
    Answer,
    Asked,
    BadField,
    Catalog,
    CatalogEntry,
    CharacteristicEntry,
    Citation,
    CitedTable,
    CreationStage,
    Culture,
    EntryRef,
    Fact,
    Grants,
    HasFact,
    HasScore,
    Holds,
    House,
    InCircumstance,
    Measured,
    MythicCompanionKind,
    PackInfo,
    Spell,
    VirtueCategory,
    VirtueFlawAllowance,
    VirtueKind,
    VirtueOrFlaw,
    entries_named,
    houses_named,
    leaves,
    naming,
    states_named,
    written_kind,
)

DATA_DE = DATA_DIR / "de"

PACK_FORMAT_VERSION: Final[int] = 1
PACK_MANIFEST: Final[str] = "pack.json"


@dataclass(frozen=True, slots=True, kw_only=True)
class PackLimits:
    """Resource bounds enforced when reading an untrusted Content pack."""

    max_file_bytes: int = 10 * 1024 * 1024
    max_total_bytes: int = 50 * 1024 * 1024
    max_files: int = 500
    max_depth: int = 10

    def __post_init__(self) -> None:
        check_int(self.max_file_bytes, "max_file_bytes", minimum=1)
        check_int(self.max_total_bytes, "max_total_bytes", minimum=1)
        check_int(self.max_files, "max_files", minimum=1)
        check_int(self.max_depth, "max_depth", minimum=0)


DEFAULT_PACK_LIMITS: Final[PackLimits] = PackLimits()


@dataclass(frozen=True, slots=True, kw_only=True)
class EntryReference:
    """One cross-reference declared on a catalog entry, checked after all
    files in a `load_catalog` call have been loaded."""

    #: Where on the entry the reference sits, such as `"modifiers.0.target"`.
    where: str
    target_id: str
    #: Catalog entry type the referenced entry must have, or any of several.
    expected_kind: type[CatalogEntry] | tuple[type[CatalogEntry], ...]
    #: Optional detail that requires the referenced entry to have a `{blank}`.
    detail: str = ""
    #: The field under `where` that gave the detail; empty to name only `where`.
    detail_field: str = ""
    #: Whether an id no file has an entry for yet is allowed.
    may_await: bool = False
    #: Which of the two a Virtue or Flaw must be, if only one will do.
    virtue_kind: VirtueKind | None = None
    #: The type a Virtue or Flaw must be of, or be able to be of.
    category: VirtueCategory | None = None
    #: Whether nothing else can fill the referenced entry's blank.
    needs_detail: bool = False
    #: The answer one of its blanks must be able to have.
    answer: Answer | None = None
    #: Whether a creation stage must give its points a year at a time from an
    #: age, so that another can break into its years.
    counts_from_an_age: bool = False

    @property
    def expected(self) -> str:
        kinds = self.expected_kind
        kinds = kinds if isinstance(kinds, tuple) else (kinds,)
        return " or ".join(
            "entry" if kind is CatalogEntry else kind.__name__ for kind in kinds
        )


ReferenceExtractor = Callable[[CatalogEntry], Iterable[EntryReference]]


def _modifier_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if not isinstance(entry, VirtueOrFlaw):
        return ()
    refs: list[EntryReference] = []
    for index, mod in enumerate(entry.modifiers):
        if mod.total in STAGE_TOTALS and mod.target is not None:
            refs.append(
                EntryReference(
                    where=f"modifiers.{index}.target",
                    target_id=mod.target,
                    expected_kind=(CreationStage, VirtueOrFlaw),
                    may_await=True,
                )
            )
        spec = TARGETS.get(mod.total)
        if spec is not None and spec.entry_kind is not None and mod.target is not None:
            refs.append(
                EntryReference(
                    where=f"modifiers.{index}.target",
                    target_id=mod.target,
                    expected_kind=spec.entry_kind,
                    detail=mod.detail,
                )
            )
    return tuple(refs)


def _stage_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if not isinstance(entry, CreationStage):
        return ()
    named = [("minimums", need) for need in entry.minimums]
    if entry.advice:
        named += [("advice.recommended", need) for need in entry.advice.recommended]
        named += [("advice.seldom_above", need) for need in entry.advice.seldom_above]
    refs = [
        EntryReference(
            where=where, target_id=need.id, expected_kind=Ability, detail=need.detail
        )
        for where, need in named
    ]
    if entry.lab_ability:
        refs.append(
            EntryReference(
                where="lab_ability", target_id=entry.lab_ability, expected_kind=Ability
            )
        )
    refs += [
        EntryReference(
            where=where,
            target_id=stage,
            expected_kind=CreationStage,
            counts_from_an_age=where == "interrupts",
        )
        for where, stage in (
            ("until", entry.until),
            ("follows", entry.follows),
            ("interrupts", entry.interrupts),
        )
        if stage
    ]
    refs += [
        EntryReference(
            where="abilities", target_id=each, expected_kind=Ability, may_await=True
        )
        for each in entry.abilities
    ]
    if entry.apart_from:
        refs.append(
            EntryReference(
                where="apart_from",
                target_id=entry.apart_from,
                expected_kind=CreationStage,
                may_await=True,
            )
        )
    return refs


def given_by(entry: CatalogEntry) -> dict[str, Grants]:
    """What `entry` gives whoever has it, by where it says so."""
    match entry:
        case House() | VirtueOrFlaw():
            return {"grants": entry.grants}
        case MythicCompanionKind():
            return {"free": entry.free, "required": entry.required}
        case _:
            return {}


def virtues_given(entry: CatalogEntry) -> Iterator[tuple[str, EntryRef]]:
    """Each Virtue or Flaw `entry` gives or offers, after where it says so."""
    for where, grants in given_by(entry).items():
        for name, refs in (
            ("entries", grants.entries),
            ("flaws", [flaw.entry for flaw in grants.flaws]),
            ("picks", [ref for pick in grants.picks for ref in pick.options]),
        ):
            for ref in refs:
                yield f"{where}.{name}", ref


def _grant_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    """What is given, and what is offered to pick from."""
    # A book may grant what isn't written yet. A pack, the only source of a
    # prefixed id, has all of it to hand, so an unknown one is its mistake.
    may_await = ":" not in entry.id
    for where, grants in given_by(entry).items():
        for given in grants.reputations:
            yield EntryReference(
                where=f"{where}.reputations",
                target_id=given.type,
                expected_kind=CitedTable,
                may_await=True,
            )
        # An option is judged as it is picked.
        for ref in (ref for pick in grants.picks for ref in pick.options):
            yield EntryReference(
                where=f"{where}.picks",
                target_id=ref.id,
                expected_kind=CatalogEntry,
                may_await=may_await,
            )
        flaws = [flaw.entry for flaw in grants.flaws]
        for name, refs, expected in (
            ("entries", grants.entries, VirtueOrFlaw),
            ("flaws", flaws, VirtueOrFlaw),
        ):
            for ref in refs:
                yield EntryReference(
                    where=f"{where}.{name}",
                    target_id=ref.id,
                    expected_kind=expected,
                    detail=ref.detail,
                    may_await=may_await,
                    virtue_kind="flaw" if name == "flaws" else None,
                )
        for index, ref in enumerate(grants.abilities):
            yield EntryReference(
                where=f"{where}.abilities.{index}",
                target_id=ref.id,
                expected_kind=Ability,
                # A blank of the entry's says which kind, as a detail would.
                detail=ref.detail or ref.chosen,
                detail_field="chosen" if ref.chosen else "",
                may_await=may_await,
                needs_detail=True,
            )


def _kind_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if not isinstance(entry, MythicCompanionKind):
        return ()
    return (
        EntryReference(
            where="type_virtue",
            target_id=entry.type_virtue,
            expected_kind=VirtueOrFlaw,
            may_await=True,
            virtue_kind="virtue",
        ),
        *(
            EntryReference(
                where="minimums",
                target_id=need.id,
                expected_kind=Ability,
                detail=need.detail,
                may_await=True,
            )
            for need in entry.minimums
        ),
    )


def _condition_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    asked: list[tuple[str, Asked | Measured]] = []
    if isinstance(entry, VirtueOrFlaw | VirtueFlawAllowance):
        asked += ((f"requires.{i}", n.condition) for i, n in enumerate(entry.requires))
    if isinstance(entry, VirtueOrFlaw):
        asked += (
            (f"facts.{i}.when", fact.when)
            for i, fact in enumerate(entry.facts)
            if fact.when
        )
    for where, condition in asked:
        if isinstance(condition, HasScore):
            for need in condition.any_of:
                yield EntryReference(
                    where=where,
                    target_id=need.id,
                    expected_kind=Ability,
                    detail=need.detail,
                    may_await=True,
                )
        for ids, expected in (
            (entries_named(condition), VirtueOrFlaw),
            (houses_named(condition), House),
        ):
            for named in ids:
                yield EntryReference(
                    where=where, target_id=named, expected_kind=expected, may_await=True
                )
        for leaf in leaves(condition):
            if isinstance(leaf, Holds) and leaf.entry and leaf.if_chosen:
                yield EntryReference(
                    where=where,
                    target_id=leaf.entry,
                    expected_kind=VirtueOrFlaw,
                    may_await=True,
                    answer=leaf.if_chosen,
                )
            elif isinstance(leaf, HasFact):
                yield from _fact_references(f"{where}.fact", leaf.fact, may_await=True)


def _house_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if isinstance(entry, Ability) and entry.house:
        yield EntryReference(where="house", target_id=entry.house, expected_kind=House)


def _fact_references(
    where: str, fact: Fact, *, may_await: bool = False
) -> Iterable[EntryReference]:
    """What a fact opens, closes or botches, and the stages it names."""
    if fact.name == "may_enter":
        return
    for field, stage in (("stage", fact.stage), ("apart_from", fact.apart_from)):
        if stage:
            yield EntryReference(
                where=f"{where}.{field}",
                target_id=stage,
                expected_kind=CreationStage,
                may_await=may_await,
            )
    if fact.target is None:
        return
    expected: tuple[type[CatalogEntry], ...] = (Ability,)
    if not fact.detail and fact.name != "zero_always_botches":
        expected += (AbilityTypeEntry, AbilityGroup)
        if fact.name == "opens" and not fact.stage and not fact.most_score:
            expected += (House, MythicCompanionKind, CreationStage)
    yield EntryReference(
        where=f"{where}.target",
        target_id=fact.target,
        expected_kind=expected,
        detail=fact.detail,
        may_await=may_await,
    )


def _opening_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    """What an entry's facts open, close and botch, and the stages its own
    experience replaces. Only an Ability has kinds, and only one, or a whole type
    or group of them, is learned at a stage."""
    if not isinstance(entry, VirtueOrFlaw):
        return
    for index, fact in enumerate(entry.facts):
        yield from _fact_references(f"facts.{index}", fact)
    for index, stage in enumerate(entry.replaces_stages):
        yield EntryReference(
            where=f"replaces_stages.{index}",
            target_id=stage,
            expected_kind=CreationStage,
        )


def _creation_xp_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if not isinstance(entry, VirtueOrFlaw):
        return
    for field, spent in (
        ("creation_xp", entry.creation_xp),
        ("must_spend", entry.must_spend),
    ):
        for index, ref in enumerate(spent.abilities if spent else ()):
            yield EntryReference(
                where=f"{field}.abilities.{index}",
                target_id=ref.id,
                expected_kind=Ability,
                detail=ref.detail,
            )
    if entry.creation_xp is None:
        return
    for index, group in enumerate(entry.creation_xp.ability_groups):
        yield EntryReference(
            where=f"creation_xp.ability_groups.{index}",
            target_id=group,
            expected_kind=AbilityGroup,
        )


def _creation_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    """What the rules of creation an entry changes are about."""
    if not isinstance(entry, VirtueOrFlaw):
        return
    for name, index, change in entry.creation.changes:
        where = f"creation.{name}.{index}"
        for at, group in enumerate(change.ability_groups):
            yield EntryReference(
                where=f"{where}.ability_groups.{at}",
                target_id=group,
                expected_kind=AbilityGroup,
            )
        if change.apart_from:
            yield EntryReference(
                where=f"{where}.apart_from",
                target_id=change.apart_from,
                expected_kind=CreationStage,
            )


def _group_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if not isinstance(entry, AbilityGroup):
        return
    for index, ability in enumerate(entry.abilities):
        yield EntryReference(
            where=f"abilities.{index}", target_id=ability, expected_kind=Ability
        )
    if entry.adds_to:
        yield EntryReference(
            where="adds_to", target_id=entry.adds_to, expected_kind=AbilityGroup
        )


def _culture_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if not isinstance(entry, Culture):
        return
    for index, status in enumerate(entry.statuses):
        yield EntryReference(
            where=f"statuses.{index}",
            target_id=status,
            expected_kind=VirtueOrFlaw,
            category="social_status",
        )


#: Built-in cross-reference extractors run by `load_catalog`. New entry fields
#: that reference another catalog entry add their extractor here.
REFERENCE_CHECKS: Final[tuple[ReferenceExtractor, ...]] = (
    _modifier_references,
    _stage_references,
    _grant_references,
    _kind_references,
    _condition_references,
    _house_references,
    _opening_references,
    _creation_xp_references,
    _creation_references,
    _group_references,
    _culture_references,
)


def _may_answer(
    entry: VirtueOrFlaw, answer: Answer, loaded: Mapping[str, CatalogEntry]
) -> bool:
    """Whether a blank of `entry` may have that answer. One in the player's own
    words is none that can be asked for."""
    for blank in entry.asks:
        if blank.name == answer.blank:
            if blank.asks_for_an_entry:
                ability = loaded.get(answer.value)
                return isinstance(ability, Ability) and blank.takes(ability)
            return answer.value in blank.ids
    return False


def _check_references(
    entries: Iterable[tuple[str, CatalogEntry]],
    loaded: Mapping[str, CatalogEntry],
    checks: tuple[ReferenceExtractor, ...],
    new_sources: Mapping[str, str] = {},
) -> None:
    for source, entry in entries:
        for check in checks:
            for ref in check(entry):
                found = loaded.get(ref.target_id)
                if found is None and ref.may_await:
                    continue
                where_source = (
                    new_sources.get(ref.target_id, source)
                    if source == "<base>"
                    else source
                )
                if not isinstance(found, ref.expected_kind):
                    raise CatalogError(
                        f"{where_source}: entry {entry.id!r} {ref.where} names "
                        f"unknown {ref.expected} {ref.target_id!r}."
                    )
                if (
                    ref.virtue_kind
                    and isinstance(found, VirtueOrFlaw)
                    and found.kind != ref.virtue_kind
                ):
                    raise CatalogError(
                        f"{where_source}: entry {entry.id!r} {ref.where} names "
                        f"{found.id!r}, which is no {ref.virtue_kind.capitalize()}."
                    )
                if (
                    ref.category
                    and isinstance(found, VirtueOrFlaw)
                    and ref.category not in found.all_categories
                ):
                    raise CatalogError(
                        f"{where_source}: entry {entry.id!r} {ref.where} names "
                        f"{found.id!r}, which is no "
                        f"{ref.category.replace('_', ' ').title()}."
                    )
                if ref.detail and not found.has_blank:
                    at = ".".join(filter(None, (ref.where, ref.detail_field)))
                    raise CatalogError(
                        f"{where_source}: entry {entry.id!r} {at} names a "
                        f"detail for {found.id!r}, which has no blank."
                    )
                if (
                    ref.answer
                    and isinstance(found, VirtueOrFlaw)
                    and not _may_answer(found, ref.answer, loaded)
                ):
                    raise CatalogError(
                        f"{where_source}: entry {entry.id!r} {ref.where} asks for an "
                        f"answer that {found.id!r} can't have."
                    )
                if (
                    ref.counts_from_an_age
                    and isinstance(found, CreationStage)
                    and (found.follows or not found.yearly_xp)
                ):
                    raise CatalogError(
                        f"{where_source}: entry {entry.id!r} {ref.where} names "
                        f"{found.id!r}, which doesn't give points for each year "
                        "from an age."
                    )
                if ref.needs_detail and found.has_blank and not ref.detail:
                    raise CatalogError(
                        f"{where_source}: entry {entry.id!r} {ref.where} gives "
                        f"{found.id!r} and doesn't say which."
                    )


class CatalogError(ValueError):
    """Raised when an authored catalog file fails schema or integrity checks."""


class NewerPack(CatalogError):
    """Raised when a Content pack's `format_version` is newer than this
    Armarius knows how to read."""


class _PackVersionProbe(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, frozen=True)
    format_version: int


def _check_plain_keys(raw: object) -> None:
    """Refuse an author's own name for a column unless it is a plain id, so
    rejected text never enters where a later refusal points."""
    if isinstance(raw, dict):
        for key in cast(dict[object, object], raw):
            check_plain_id(key, "column name")


def _refuse_keys(raw: Mapping[str, object], *keys: str) -> None:
    """Refuse a field's own name where it is written another way."""
    if not raw.keys().isdisjoint(keys):
        raise ValueError(f"{' and '.join(keys)} can't be written here")


def _cited(raw: Mapping[str, object], entry: Mapping[str, object]) -> dict[str, object]:
    """`raw` with a `citation` made of its own page and its entry's book."""
    _refuse_keys(raw, "citation")
    citation = {key: entry[key] for key in ("book", "verified") if key in entry}
    if "page" in raw:
        citation["page"] = raw["page"]
    kept = {key: value for key, value in raw.items() if key != "page"}
    return {**kept, "citation": citation}


def _needing(raw: object, entry: Mapping[str, object]) -> object:
    """A requirement, on the entry's own page unless it says."""
    if not isinstance(raw, dict):
        return raw
    need = cast(dict[str, object], raw)
    if need.get("page") is None and "page" in entry:
        need = {**need, "page": entry["page"]}
    return _cited(need, entry)


def _bounded(raw: object) -> object:
    """A table's row, its `at`, or `min` and `max`, as inclusive bounds."""
    if not isinstance(raw, dict):
        return raw
    row = cast(dict[str, object], raw)
    _refuse_keys(row, "low", "high")
    with naming("values"):
        _check_plain_keys(row.get("values"))
    written = {
        key: row[key] for key in ("at", "min", "max") if row.get(key) is not None
    }
    for key, value in written.items():
        with naming(key):
            check_int(value, key)
    if "at" in written and len(written) > 1:
        raise ValueError("use 'at' alone, or 'min'/'max' for a range")
    kept = {key: row[key] for key in row if key not in ("at", "min", "max")}
    at = written.get("at")
    return {**kept, "low": written.get("min", at), "high": written.get("max", at)}


def _tupled(raw: object) -> object:
    """`raw` with a tuple for each list, as its dataclass keeps it."""
    if isinstance(raw, list):
        return tuple(_tupled(item) for item in cast(list[object], raw))
    if isinstance(raw, dict):
        written = cast(dict[object, object], raw)
        return {key: _tupled(value) for key, value in written.items()}
    return raw


def _as_kept(shape: type[CatalogEntry], raw: dict[str, object]) -> object:
    """An authored entry as `shape` keeps it. The two differ only in how an
    author writes a kind, a citation and a row's bounds. A key the shape doesn't
    have is left alone, to be refused as unknown."""
    has = {field.name for field in fields(shape)}
    entry = _cited(raw, raw)
    for key in ("book", "verified"):
        entry.pop(key, None)
    if "kind" not in has:
        del entry["kind"]
    for key in ("warping", "advice", "lab_work"):
        if key in has and isinstance(part := raw.get(key), dict):
            with naming(key):
                entry[key] = _cited(cast(dict[str, object], part), raw)
    for key, kept in (("requires", partial(_needing, entry=raw)), ("rows", _bounded)):
        if key in has and isinstance(parts := raw.get(key), list):
            made: list[object] = []
            for index, part in enumerate(cast(list[object], parts)):
                with naming(key, index):
                    made.append(kept(part))
            entry[key] = made
    if "columns" in has:
        with naming("columns"):
            _check_plain_keys(raw.get("columns"))
    return _tupled(entry)


def _kept(shape: type[CatalogEntry]) -> BeforeValidator:
    return BeforeValidator(partial(_as_kept, shape))


#: Each kind of entry, by the `kind` it is written with.
_AnyEntry = Annotated[
    Annotated[VirtueOrFlaw, _kept(VirtueOrFlaw), Tag("virtue")]
    | Annotated[VirtueOrFlaw, _kept(VirtueOrFlaw), Tag("flaw")]
    | Annotated[Ability, _kept(Ability), Tag("ability")]
    | Annotated[AbilityGroup, _kept(AbilityGroup), Tag("ability_group")]
    | Annotated[AbilityTypeEntry, _kept(AbilityTypeEntry), Tag("ability_type")]
    | Annotated[VirtueFlawAllowance, _kept(VirtueFlawAllowance), Tag("allowance")]
    | Annotated[CharacteristicEntry, _kept(CharacteristicEntry), Tag("characteristic")]
    | Annotated[CreationStage, _kept(CreationStage), Tag("creation_stage")]
    | Annotated[Culture, _kept(Culture), Tag("culture")]
    | Annotated[House, _kept(House), Tag("house")]
    | Annotated[
        MythicCompanionKind, _kept(MythicCompanionKind), Tag("mythic_companion_kind")
    ]
    | Annotated[Spell, _kept(Spell), Tag("spell")]
    | Annotated[CitedTable, _kept(CitedTable), Tag("table")],
    Discriminator(written_kind),
]


class _CatalogFile(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    entries: tuple[_AnyEntry, ...]


_PACK_INFO = TypeAdapter(PackInfo)
_ONE_ENTRY: TypeAdapter[CatalogEntry] = TypeAdapter(
    _AnyEntry, config=ConfigDict(strict=True)
)


_CITED_PARTS: Final = (("book",), ("page",), ("verified",))


#: A field an author misspelled, safe to say back to them.
_SHORT_WORD: Final = re.compile(r"[A-Za-z_]{1,32}")
#: What pydantic calls a key that a model, or a dataclass, has no field for.
_UNKNOWN_FIELD: Final = ("extra_forbidden", "unexpected_keyword_argument")


def _problem(error: ValidationError) -> str:
    """Where the first problem is and what, without the rejected text. An
    unknown field is named only if it is a short word."""
    first = error.errors()[0]
    loc, words = first["loc"], first["msg"]
    refusal = first.get("ctx", {}).get("error")
    if isinstance(refusal, BadField):
        loc += refusal.path
    if (
        first["type"] in _UNKNOWN_FIELD
        and loc
        and not _SHORT_WORD.fullmatch(str(loc[-1]))
    ):
        loc = loc[:-1]
    if first["type"] == "union_tag_invalid":
        words = f"kind should be one of {first.get('ctx', {}).get('expected_tags')}"
    elif first["type"] == "union_tag_not_found":
        an_object = isinstance(first["input"], dict)
        words = "it needs a kind" if an_object else "Input should be an object"
    # An author writes the parts of a citation beside it.
    where = ".".join(
        str(part)
        for index, part in enumerate(loc)
        if part != "citation" or loc[index + 1 :] not in _CITED_PARTS
    )
    return f"{where or 'file'}: {words}"


def parse_entries(text: str, label: str) -> tuple[CatalogEntry, ...]:
    """The entries of one file's text, each checked against its kind's shape.
    CatalogError, opening with `label`, if one doesn't fit."""
    try:
        return _CatalogFile.model_validate_json(text).entries
    except ValidationError as error:
        raise CatalogError(f"{label}: {_problem(error)}") from None


def unverified[T](written: T) -> T:
    """`written` with no page of it marked as checked against a book, which only
    an entry that comes with Armarius is, whatever its author says."""
    if isinstance(written, Citation):
        return replace(written, verified=False) if written.verified else written
    if isinstance(written, tuple):
        parts = cast("tuple[object, ...]", written)
        return cast(T, tuple(map(unverified, parts)))
    if not is_dataclass(written) or isinstance(written, type):
        return written
    now = {each.name: getattr(written, each.name) for each in fields(written)}
    changed = {
        name: after
        for name, before in now.items()
        if (after := unverified(before)) != before
    }
    return replace(written, **changed) if changed else written


def parse_entry(text: str, label: str) -> CatalogEntry:
    """One entry a saga kept, which an earlier version could read. CatalogError,
    in words for whoever plays by it, if this one can't."""
    try:
        return unverified(_ONE_ENTRY.validate_json(text))
    except ValidationError as error:
        first = error.errors()[0]
        if first["type"] in _UNKNOWN_FIELD:
            says = " has something this version doesn't know."
        elif first["type"] == "literal_error" and isinstance(first["loc"][-1], str):
            says = f" has a {first['loc'][-1]} this version doesn't know."
        else:
            says = f": {_problem(error)}"
        raise CatalogError(f"{label}{says}") from None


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
    if allowed_books is not None and entry.citation.book not in allowed_books:
        raise CatalogError(f"{source}: entry {entry.id!r} names an unlisted book.")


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
        for fact in entry.facts_named("may_enter")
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
        for given in entry.grants.reputations:
            if catalog.table(given.type, measures="reputation_type") is None:
                raise CatalogError(
                    f"{rel}: entry {entry.id!r} gives a Reputation of a type "
                    f"no table has, {given.type!r}."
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
        for what, items in (("modifiers", entry.modifiers), ("facts", entry.facts)):
            for index, item in enumerate(items):
                when = item.when
                if when is None or isinstance(when, InCircumstance):
                    continue
                if not offered.issuperset(states_named(leaves(when))):
                    raise CatalogError(
                        f"{rel}: entry {entry.id!r} {what}.{index}.when names a "
                        "state nothing offers."
                    )


def _os_error(where: str, error: OSError) -> CatalogError:
    reason = error.strerror or type(error).__name__
    return CatalogError(f"{where}: could not be read ({reason}).")


def _read_plain_text(path: Path, rel: str) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise CatalogError(f"{rel}: could not be read as UTF-8.") from None
    except OSError as error:
        raise _os_error(rel, error) from None


@dataclass(slots=True)
class _PackReader:
    """Bounded UTF-8 reader shared across one pack's manifest and entry files."""

    limits: PackLimits
    bytes_read: int = 0

    def read_text(self, path: Path, label: str) -> str:
        remaining = self.limits.max_total_bytes - self.bytes_read
        if remaining <= 0:
            raise CatalogError(f"{label}: pack exceeds the total size limit.")
        cap = min(self.limits.max_file_bytes, remaining)
        words = (
            "exceeds the file size limit"
            if self.limits.max_file_bytes <= remaining
            else "pack exceeds the total size limit"
        )
        raw = self._read_bounded_bytes(path, label, cap, words)
        self.bytes_read += len(raw)
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            raise CatalogError(f"{label}: could not be read as UTF-8.") from None

    def _read_bounded_bytes(
        self, path: Path, label: str, limit: int, limit_words: str
    ) -> bytes:
        try:
            info = path.stat(follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode):
                raise CatalogError(f"{label}: not a regular file.")
            if info.st_size > limit:
                raise CatalogError(f"{label}: {limit_words}.")
            with path.open("rb") as handle:
                chunks: list[bytes] = []
                read_total = 0
                while read_total <= limit:
                    chunk = handle.read(min(65_536, limit + 1 - read_total))
                    if not chunk:
                        break
                    chunks.append(chunk)
                    read_total += len(chunk)
                raw = b"".join(chunks)
        except CatalogError:
            raise
        except OSError as error:
            raise _os_error(label, error) from None
        if len(raw) > limit:
            raise CatalogError(f"{label}: {limit_words}.")
        return raw


_STDLIB_PROBE_MAX_BYTES = 64 * 1024
_PROBE_FALLBACK_PREFIXES = (
    "Invalid JSON: number out of range",
    "Invalid JSON: recursion limit exceeded",
)


def _parse_version_int(digits: str) -> int:
    # Avoid Python's int_max_str_digits limit when probing an untrusted version.
    if len(digits) > 18:
        return -1 if digits.startswith("-") else PACK_FORMAT_VERSION + 1
    return int(digits)


def _has_lone_surrogate(root: object) -> bool:
    stack: list[object] = [root]
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            try:
                item.encode("utf-8")
            except UnicodeEncodeError:
                return True
        elif isinstance(item, list):
            stack.extend(cast(list[object], item))
        elif isinstance(item, dict):
            mapping = cast(dict[object, object], item)
            stack.extend(mapping.keys())
            stack.extend(mapping.values())
    return False


def _probe_manifest_version(text: str) -> int | None:
    try:
        return _PackVersionProbe.model_validate_json(text).format_version
    except ValidationError as error:
        if len(text) > _STDLIB_PROBE_MAX_BYTES or not any(
            err["msg"].startswith(_PROBE_FALLBACK_PREFIXES) for err in error.errors()
        ):
            return None
    try:
        parsed: object = json.loads(text, parse_int=_parse_version_int)
    except ValueError, RecursionError:
        return None
    if not isinstance(parsed, dict):
        return None
    mapping = cast(dict[str, object], parsed)
    if _has_lone_surrogate(mapping):
        return None
    version = mapping.get("format_version")
    if not is_whole_number(version):
        return None
    return version


def _check_manifest_version(text: str, label: str) -> None:
    """Check `format_version` before v1 fields so a newer manifest with added,
    renamed, nested or arbitrarily large version values raises `NewerPack`
    (ADR 0043)."""
    version = _probe_manifest_version(text)
    if version is None:
        return
    if version > PACK_FORMAT_VERSION:
        raise NewerPack(
            f"{label}: this pack uses a newer format version than this "
            "Armarius supports; update Armarius to load it."
        )
    if version < 1:
        raise CatalogError(
            f"{label}: format_version must be a whole number starting at 1."
        )


def _parse_pack_manifest(
    manifest_path: Path, label: str, reader: _PackReader
) -> PackInfo:
    text = reader.read_text(manifest_path, label)
    _check_manifest_version(text, label)
    try:
        return _PACK_INFO.validate_json(text)
    except ValidationError as error:
        raise CatalogError(f"{label}: {_problem(error)}") from None


def _check_contained(path: Path, root: Path, label: str) -> None:
    """Containment must be established before any pack file is opened."""
    if path.is_symlink() or path.is_junction():
        raise CatalogError(f"{label}: links are not allowed in a pack.")
    try:
        resolved = path.resolve()
    except OSError as error:
        raise _os_error(label, error) from None
    if not resolved.is_relative_to(root):
        raise CatalogError(f"{label}: points outside the pack folder.")


def _classify_pack_file(
    name: str, label: str, *, in_root: bool
) -> Literal["manifest", "entry", "other"]:
    folded_name = name.casefold()
    if folded_name == PACK_MANIFEST:
        if not in_root:
            raise CatalogError(
                f"{label}: only one {PACK_MANIFEST} is allowed, at the pack "
                "folder's root."
            )
        if name != PACK_MANIFEST:
            raise CatalogError(
                f"{label}: manifest must be named '{PACK_MANIFEST}' in lower case."
            )
        return "manifest"
    if folded_name.endswith(".json"):
        if not name.endswith(".json"):
            raise CatalogError(
                f"{label}: entry file extension must be '.json' in lower case."
            )
        return "entry"
    return "other"


def _find_root_manifest(
    directory: Path, root: Path, limits: PackLimits
) -> tuple[Path, str]:
    """Locate the root `pack.json` in O(1) before scanning the pack tree so a
    newer `format_version` is refused with an update message without an
    unbounded directory scan."""
    candidate = directory / PACK_MANIFEST
    label = f"{directory.name}/{PACK_MANIFEST}"
    try:
        if candidate.is_symlink() or candidate.is_junction():
            _check_contained(candidate, root, label)
        info = candidate.stat(follow_symlinks=False)
    except FileNotFoundError:
        return _find_wrong_case_manifest(directory, root, limits)
    except OSError as error:
        raise _os_error(label, error) from None
    _check_contained(candidate, root, label)
    if stat.S_ISDIR(info.st_mode):
        raise CatalogError(f"Pack folder {directory.name!r} has no {PACK_MANIFEST}.")
    if not stat.S_ISREG(info.st_mode):
        raise CatalogError(f"{label}: not a regular file.")
    actual_name = candidate.resolve().name
    _classify_pack_file(actual_name, f"{directory.name}/{actual_name}", in_root=True)
    return candidate, label


def _find_wrong_case_manifest(
    directory: Path, root: Path, limits: PackLimits
) -> tuple[Path, str]:
    """Bounded root scan when exact `pack.json` is absent (case-sensitive OS)
    to report a wrong-case manifest file if present."""
    seen = 0
    try:
        with os.scandir(directory) as scanned:
            for item in scanned:
                seen += 1
                if seen > limits.max_files:
                    raise CatalogError(
                        f"Pack folder {directory.name!r} holds too many files "
                        "or folders."
                    )
                if item.name.casefold() != PACK_MANIFEST:
                    continue
                item_label = f"{directory.name}/{item.name}"
                path = Path(item.path)
                _check_contained(path, root, item_label)
                mode = item.stat(follow_symlinks=False).st_mode
                if stat.S_ISDIR(mode):
                    continue
                if not stat.S_ISREG(mode):
                    raise CatalogError(f"{item_label}: not a regular file.")
                _classify_pack_file(item.name, item_label, in_root=True)
    except CatalogError:
        raise
    except OSError as error:
        raise _os_error(directory.name, error) from None
    raise CatalogError(f"Pack folder {directory.name!r} has no {PACK_MANIFEST}.")


def _scan_pack_entries(directory: Path, root: Path, limits: PackLimits) -> list[Path]:
    """Find entry `.json` files while enforcing containment, lowercase naming,
    bounded directory-entry count (files and subfolders) and folder depth."""
    entry_files: list[Path] = []
    seen_entries = 0

    def walk(folder: Path, prefix: str, depth: int) -> None:
        nonlocal seen_entries
        where = f"{directory.name}/{prefix}" if prefix else directory.name
        items: list[os.DirEntry[str]] = []
        try:
            with os.scandir(folder) as scanned:
                for item in scanned:
                    seen_entries += 1
                    if seen_entries > limits.max_files:
                        raise CatalogError(
                            f"Pack folder {directory.name!r} holds too many files "
                            "or folders."
                        )
                    items.append(item)
        except CatalogError:
            raise
        except OSError as error:
            raise _os_error(where, error) from None
        items.sort(key=lambda item: item.name)
        for item in items:
            rel = f"{prefix}/{item.name}" if prefix else item.name
            label = f"{directory.name}/{rel}"
            path = Path(item.path)
            _check_contained(path, root, label)
            try:
                mode = item.stat(follow_symlinks=False).st_mode
            except OSError as error:
                raise _os_error(label, error) from None
            if stat.S_ISDIR(mode):
                if depth + 1 > limits.max_depth:
                    raise CatalogError(f"{label}: pack folder is too deeply nested.")
                walk(path, rel, depth + 1)
                continue
            if not stat.S_ISREG(mode):
                if item.name.casefold().endswith(".json"):
                    raise CatalogError(f"{label}: not a regular file.")
                continue
            kind = _classify_pack_file(item.name, label, in_root=not prefix)
            if kind == "entry":
                entry_files.append(path)

    walk(directory, "", 0)
    if not entry_files:
        raise CatalogError(
            f"Pack folder {directory.name!r} holds no entry .json files."
        )
    return entry_files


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


def _only_one(entry: CatalogEntry) -> str | None:
    """What to say of a second entry that does the same as `entry`, if there
    may be only one."""
    match entry:
        case CitedTable() if entry.is_only_one:
            return f"measure {entry.measures!r} already has a table"
        case VirtueFlawAllowance():
            return f"a {entry.character_type} already has an allowance"
        case AbilityTypeEntry():
            return f"the type {entry.type!r} already has an entry"
        case _:
            return None


@dataclass(slots=True)
class CatalogBuild:
    """Mutable working state for the making of one `Catalog`, discarded whole if
    any file or check fails."""

    loaded: dict[str, CatalogEntry]
    packs: dict[str, PackInfo]
    #: `_only_one` of each entry loaded.
    taken: set[str | None]
    new_entries: list[tuple[str, CatalogEntry]]

    @classmethod
    def from_base(cls, base: Catalog | None) -> CatalogBuild:
        loaded: dict[str, CatalogEntry] = {} if base is None else dict(base.entries)
        packs: dict[str, PackInfo] = {} if base is None else dict(base.packs)
        return cls(
            loaded=loaded,
            packs=packs,
            taken={_only_one(entry) for entry in loaded.values()},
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
        if (second := _only_one(entry)) and second in self.taken:
            raise CatalogError(f"{label}: {second}.")
        self.taken.add(second)
        self.loaded[entry.id] = entry
        self.new_entries.append((label, entry))

    def finish(
        self,
        base: Catalog | None,
        extra_reference_checks: Iterable[ReferenceExtractor] = (),
    ) -> Catalog:
        checks = (*REFERENCE_CHECKS, *extra_reference_checks)
        # Base entries are checked as well: a pack may supply what one of them
        # awaits.
        to_check: list[tuple[str, CatalogEntry]] = (
            self.new_entries
            if base is None
            else [*((("<base>", e)) for e in base.entries.values()), *self.new_entries]
        )
        new_sources = {entry.id: source for source, entry in self.new_entries}
        _check_references(to_check, self.loaded, checks, new_sources)
        catalog = Catalog(self.loaded, self.packs)
        _check_virtues_and_flaws(self.new_entries, catalog)
        _check_gifts(catalog, new_sources)
        return catalog


def _check_gifts(catalog: Catalog, new_sources: Mapping[str, str]) -> None:
    """Refuse a gift or an option with a choice, which nobody could answer, one
    that doesn't fill each of its blanks with what may fill it, and one from a
    Virtue or Flaw that gives more in turn, so that what one take gives has an
    end. It reads every entry, as a pack may add one the base only names, and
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


@dataclass(frozen=True, slots=True, kw_only=True)
class PackFile:
    """One entry file of a Content pack, read and not yet checked."""

    #: Where it is, from the pack's own folder down.
    label: str
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadPack:
    """What a Content pack's folder holds, read once and never again."""

    #: The folder's own name, for a refusal to say.
    folder: str
    info: PackInfo
    files: tuple[PackFile, ...]

    def entries(self) -> list[tuple[str, CatalogEntry]]:
        """Each entry with its file's label. CatalogError if one isn't one."""
        return [
            (file.label, unverified(entry))
            for file in self.files
            for entry in parse_entries(file.text, file.label)
        ]


def read_pack(directory: Path, *, limits: PackLimits = DEFAULT_PACK_LIMITS) -> ReadPack:
    """Read the Content pack in `directory`, an untrusted folder, checking what
    it is made of and how large it is but not its entries."""
    if not directory.is_dir():
        raise CatalogError(f"Pack folder {directory.name!r} does not exist.")
    root = directory.resolve()
    reader = _PackReader(limits)
    manifest_path, manifest_label = _find_root_manifest(directory, root, limits)
    info = _parse_pack_manifest(manifest_path, manifest_label, reader)
    files: list[PackFile] = []
    for path in _scan_pack_entries(directory, root, limits):
        label = f"{directory.name}/{path.relative_to(directory).as_posix()}"
        files.append(PackFile(label=label, text=reader.read_text(path, label)))
    return ReadPack(folder=directory.name, info=info, files=tuple(files))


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
