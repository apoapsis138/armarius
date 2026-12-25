"""Pydantic boundary schema and loader for authored catalog data (ADR 0049).

Every file is checked whole against one strict schema before any entry enters
the `Catalog`. Any non-blank `book` and boolean `verified` pass the shared
pack/catalog schema; shipped catalogs additionally require `verified: true`
and listed sourcebooks via `load_definitive_edition()`. Duplicate entry ids
across all loaded files, subfolders and folders are refused.
"""

from __future__ import annotations

import json
import os
import stat
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Annotated, Final, Literal, cast

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    ValidationInfo,
    field_validator,
    model_validator,
)

from .. import DATA_DIR
from ..records import (
    ARTS,
    CHARACTERISTICS,
    Art,
    CharacterType,
    Form,
    Purchase,
    SupernaturalRealm,
    Technique,
    check_catalog_id,
    check_int,
    check_pack_name,
    check_plain_id,
    parse_catalog_id,
)
from .models import (
    ABILITY_TYPES,
    DE_BOOK,
    NAME_BLANK,
    TARGETS,
    Ability,
    AbilityType,
    AbilityTypeEntry,
    AnyOf,
    Asked,
    Catalog,
    CatalogEntry,
    CharacteristicEntry,
    Citation,
    CitedTable,
    ColumnType,
    CreationStage,
    EntryRef,
    Fact,
    FactName,
    GivenReputation,
    Grants,
    HandlerName,
    HasFact,
    HasState,
    Holds,
    HoldsKindVirtue,
    House,
    InCircumstance,
    IsOfHouse,
    IsOfType,
    KindPoints,
    LabWork,
    Modifier,
    ModifierAim,
    MythicCompanionKind,
    Not,
    OpenSlot,
    PackInfo,
    PendingWarping,
    PickOne,
    RequiredFlaw,
    Requirement,
    ScoreOf,
    Spell,
    StageAdvice,
    StatusClass,
    Strength,
    TableMeasure,
    TableRow,
    TotalKind,
    VirtueCategory,
    VirtueFlawAllowance,
    VirtueKind,
    VirtueOrFlaw,
    VirtueSize,
    check_blank,
    check_copies,
    check_facts,
    check_given,
    check_languages,
    check_modifier_aim,
    check_modifier_amount,
    check_realm,
    check_status,
    check_steps,
    check_supernatural,
    check_target,
    check_trimmed,
    entries_named,
    houses_named,
    leaves,
    states_named,
    validate_row_bounds,
    validate_row_values,
    validate_specialties,
    validate_table,
)

DATA_DE = DATA_DIR / "de"

PACK_FORMAT_VERSION: Final[int] = 1
PACK_MANIFEST: Final[str] = "pack.json"


@dataclass(frozen=True, slots=True, kw_only=True)
class PackLimits:
    """Resource bounds enforced when loading an untrusted homebrew pack."""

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
    #: Whether an id no file has an entry for yet is allowed.
    may_await: bool = False
    #: Which of the two a Virtue or Flaw must be, if only one will do.
    virtue_kind: VirtueKind | None = None
    #: Whether nothing else can fill the referenced entry's blank.
    needs_detail: bool = False

    @property
    def expected(self) -> str:
        kinds = self.expected_kind
        kinds = kinds if isinstance(kinds, tuple) else (kinds,)
        return " or ".join(kind.__name__ for kind in kinds)


ReferenceExtractor = Callable[[CatalogEntry], Iterable[EntryReference]]


def _modifier_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if not isinstance(entry, VirtueOrFlaw):
        return ()
    refs: list[EntryReference] = []
    for index, mod in enumerate(entry.modifiers):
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
        EntryReference(where=where, target_id=stage, expected_kind=CreationStage)
        for where, stage in (("until", entry.until), ("follows", entry.follows))
        if stage
    ]
    return refs


def _grant_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    """What is given outright. An option is judged when it is picked."""
    match entry:
        case House() | VirtueOrFlaw():
            given = {"grants": entry.grants}
        case MythicCompanionKind():
            given = {"free": entry.free, "required": entry.required}
        case _:
            return
    # Only a Virtue or Flaw is taken with a detail, which then fills this.
    fills_blanks = isinstance(entry, VirtueOrFlaw) and entry.has_blank
    for where, grants in given.items():
        flaws = [flaw.entry for flaw in grants.flaws]
        for name, refs, expected in (
            ("entries", grants.entries, VirtueOrFlaw),
            ("flaws", flaws, VirtueOrFlaw),
            ("abilities", grants.abilities, Ability),
        ):
            for ref in refs:
                yield EntryReference(
                    where=f"{where}.{name}",
                    target_id=ref.id,
                    expected_kind=expected,
                    detail=ref.detail,
                    may_await=True,
                    virtue_kind="flaw" if name == "flaws" else None,
                    needs_detail=name == "abilities" and not fills_blanks,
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
    asked: list[tuple[str, Asked]] = []
    if isinstance(entry, VirtueOrFlaw | VirtueFlawAllowance):
        asked += ((f"requires.{i}", n.condition) for i, n in enumerate(entry.requires))
    if isinstance(entry, VirtueOrFlaw):
        asked += (
            (f"facts.{i}.when", fact.when)
            for i, fact in enumerate(entry.facts)
            if fact.when
        )
    for where, condition in asked:
        for ids, expected in (
            (entries_named(condition), VirtueOrFlaw),
            (houses_named(condition), House),
        ):
            for named in ids:
                yield EntryReference(
                    where=where, target_id=named, expected_kind=expected, may_await=True
                )


def _house_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if isinstance(entry, Ability) and entry.house:
        yield EntryReference(where="house", target_id=entry.house, expected_kind=House)


def _opening_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    """What an entry's facts open and close. Only an Ability has kinds, and only
    one or a whole type of them is learned at a stage."""
    if not isinstance(entry, VirtueOrFlaw):
        return
    others = (House, MythicCompanionKind, CreationStage)
    for index, fact in enumerate(entry.facts):
        if fact.name not in ("opens", "closes") or fact.target is None:
            continue
        expected: tuple[type[CatalogEntry], ...] = (Ability,)
        if not fact.detail:
            expected += (AbilityTypeEntry,)
            if fact.name == "opens" and not fact.stage:
                expected += others
        yield EntryReference(
            where=f"facts.{index}.target",
            target_id=fact.target,
            expected_kind=expected,
            detail=fact.detail,
        )
        if fact.stage:
            yield EntryReference(
                where=f"facts.{index}.stage",
                target_id=fact.stage,
                expected_kind=CreationStage,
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
)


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
                if ref.detail and not found.has_blank:
                    raise CatalogError(
                        f"{where_source}: entry {entry.id!r} {ref.where} names a "
                        f"detail for {found.id!r}, which has no blank."
                    )
                if ref.needs_detail and found.has_blank and not ref.detail:
                    raise CatalogError(
                        f"{where_source}: entry {entry.id!r} {ref.where} gives "
                        f"{found.id!r} and doesn't say which."
                    )


class CatalogError(ValueError):
    """Raised when an authored catalog file fails schema or integrity checks."""


class NewerPack(CatalogError):
    """Raised when a homebrew pack's `format_version` is newer than this
    Armarius knows how to read."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class _PackVersionProbe(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, frozen=True)
    format_version: int


class _PackManifestData(_Strict):
    name: str
    format_version: int

    @field_validator("name")
    @classmethod
    def _pack_name(cls, value: str) -> str:
        return check_pack_name(value, "pack name")


class _HasStateData(_Strict):
    kind: Literal["character_state"]
    state: str

    @field_validator("state")
    @classmethod
    def _plain_state(cls, value: str) -> str:
        return check_plain_id(value, "state")

    def build(self) -> HasState:
        return HasState(state=self.state)


class _InCircumstanceData(_Strict):
    kind: Literal["circumstance"]
    circumstance: str

    @field_validator("circumstance")
    @classmethod
    def _plain_circumstance(cls, value: str) -> str:
        return check_plain_id(value, "circumstance")

    def build(self) -> InCircumstance:
        return InCircumstance(circumstance=self.circumstance)


_ConditionData = Annotated[
    _HasStateData | _InCircumstanceData, Field(discriminator="kind")
]


class _IsOfTypeData(_Strict):
    kind: Literal["character_type"]
    type: CharacterType

    def build(self) -> IsOfType:
        return IsOfType(type=self.type)


class _NamedFactData(_Strict):
    name: FactName
    target: str | None = None
    detail: str = ""
    stage: str | None = None
    creation_only: bool = False

    @model_validator(mode="after")
    def _can_be_built(self) -> _NamedFactData:
        self.build()
        return self

    def build(self) -> Fact:
        return Fact(
            name=self.name,
            target=self.target,
            detail=self.detail,
            stage=self.stage,
            creation_only=self.creation_only,
        )


class _HasFactData(_Strict):
    kind: Literal["fact"]
    fact: _NamedFactData

    def build(self) -> HasFact:
        return HasFact(fact=self.fact.build())


class _IsOfHouseData(_Strict):
    kind: Literal["house"]
    house: str

    def build(self) -> IsOfHouse:
        return IsOfHouse(house=self.house)


class _HoldsData(_Strict):
    kind: Literal["holds"]
    entry: str | None = None
    of_kind: VirtueKind | None = None
    size: VirtueSize | None = None
    category: VirtueCategory | None = None
    status_class: StatusClass | None = None
    changes: TotalKind | None = None
    least: int = 0
    most: int | None = None

    def build(self) -> Holds:
        return Holds(**self.model_dump(exclude={"kind"}))


class _HoldsKindVirtueData(_Strict):
    kind: Literal["kind_virtue"]

    def build(self) -> HoldsKindVirtue:
        return HoldsKindVirtue()


_LeafData = (
    _HasStateData
    | _IsOfTypeData
    | _IsOfHouseData
    | _HasFactData
    | _HoldsData
    | _HoldsKindVirtueData
)


class _NotData(_Strict):
    kind: Literal["not"]
    condition: Annotated[_LeafData, Field(discriminator="kind")]

    def build(self) -> Not:
        return Not(condition=self.condition.build())


class _AnyOfData(_Strict):
    kind: Literal["any_of"]
    conditions: tuple[Annotated[_LeafData | _NotData, Field(discriminator="kind")], ...]

    def build(self) -> AnyOf:
        return AnyOf(conditions=tuple(each.build() for each in self.conditions))


_AskedData = Annotated[_LeafData | _NotData | _AnyOfData, Field(discriminator="kind")]


class _FactData(_NamedFactData):
    when: _AskedData | None = None

    def build(self) -> Fact:
        return replace(super().build(), when=self.when and self.when.build())


#: For building a requirement to see whether it can be.
ANY_PAGE = Citation(book="Any", page=1, verified=False)


class _RequirementData(_Strict):
    condition: _AskedData
    strength: Strength = "must"
    words: str = ""
    name: str = ""
    #: The entry's own, unless it says.
    page: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _can_be_built(self) -> _RequirementData:
        self.build(ANY_PAGE)
        return self

    def build(self, citation: Citation) -> Requirement:
        return Requirement(
            condition=self.condition.build(),
            strength=self.strength,
            words=self.words,
            name=self.name,
            citation=replace(citation, page=self.page or citation.page),
        )


class _ModifierData(_Strict):
    total: TotalKind
    target: str | None = Field(default=None, validate_default=True)
    detail: str = ""
    affects: ModifierAim = "total"
    amount: int
    when: _ConditionData | None = None

    @field_validator("target")
    @classmethod
    def _known_target(cls, value: str | None, info: ValidationInfo) -> str | None:
        # A refused total isn't in `data`, and is reported by itself.
        if "total" in info.data:
            check_target(info.data["total"], value)
        return value

    @field_validator("detail")
    @classmethod
    def _valid_detail(cls, value: str, info: ValidationInfo) -> str:
        if value and "total" in info.data and "target" in info.data:
            check_target(info.data["total"], info.data["target"], value)
        return value

    @field_validator("affects")
    @classmethod
    def _valid_affects(cls, value: ModifierAim, info: ValidationInfo) -> ModifierAim:
        if "total" in info.data:
            check_modifier_aim(info.data["total"], value)
        return value

    @field_validator("amount")
    @classmethod
    def _valid_amount(cls, value: int, info: ValidationInfo) -> int:
        if "affects" in info.data:
            check_modifier_amount(info.data["affects"], value)
        return value


class _EntryData(_Strict):
    id: str
    name: str
    book: str
    page: int = Field(ge=1)
    verified: bool

    @field_validator("id")
    @classmethod
    def _catalog_id(cls, value: str) -> str:
        if value in ARTS:  # A creation ledger names an Art by that.
            raise ValueError("an entry's id can't be the name of an Art")
        return check_catalog_id(value, "entry id")

    @field_validator("name", "book", "description", check_fields=False)
    @classmethod
    def _non_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        return value

    @field_validator("name")
    @classmethod
    def _one_blank(cls, value: str) -> str:
        return check_blank(value)


class _AllowanceData(_EntryData):
    kind: Literal["allowance"]
    character_type: CharacterType
    flaw_points: int = Field(ge=0)
    minor_flaws: int | None = Field(default=None, ge=0)
    virtue_points_per_flaw_point: int = Field(ge=0)
    virtue_points: int = Field(ge=0)
    tainted_flaw_points: int | None = Field(default=None, ge=0)
    tainted_virtue_points: int | None = Field(default=None, ge=0)
    barred_sizes: tuple[VirtueSize, ...] = ()
    barred_categories: tuple[VirtueCategory, ...] = ()
    requires: tuple[_RequirementData, ...] = ()

    @field_validator("requires")
    @classmethod
    def _steps_are_named(
        cls, value: tuple[_RequirementData, ...]
    ) -> tuple[_RequirementData, ...]:
        check_steps([need.name for need in value])
        check_status(None, None, [need.build(ANY_PAGE) for need in value])
        return value


class _AbilityData(_EntryData):
    kind: Literal["ability"]
    type: AbilityType
    needs_experience: bool
    specialties: tuple[str, ...] = ()
    takes_specialization: bool | None = None
    house: str | None = None
    realm: SupernaturalRealm | None = None
    is_language: bool = False
    may_penetrate: bool = False
    opened_by_penetrating: bool = False
    text: str = ""
    summary: str = ""

    @field_validator("specialties")
    @classmethod
    def _valid_specialties(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        return validate_specialties(value)

    @field_validator("text", "summary")
    @classmethod
    def _trimmed(cls, value: str, info: ValidationInfo) -> str:
        return check_trimmed(value, info.field_name or "text")

    @field_validator("house")
    @classmethod
    def _house_id(cls, value: str | None) -> str | None:
        return value if value is None else check_catalog_id(value, "House id")

    @model_validator(mode="after")
    def _only_a_supernatural_one_says_so(self) -> _AbilityData:
        check_supernatural(self.type, self.realm, may_penetrate=self.may_penetrate)
        return self

    def build(self) -> Ability:
        return Ability(
            id=self.id,
            name=self.name,
            citation=Citation(book=self.book, page=self.page, verified=self.verified),
            type=self.type,
            needs_experience=self.needs_experience,
            specialties=self.specialties,
            takes_specialization=self.takes_specialization,
            house=self.house,
            realm=self.realm,
            is_language=self.is_language,
            may_penetrate=self.may_penetrate,
            opened_by_penetrating=self.opened_by_penetrating,
            text=self.text,
            summary=self.summary,
        )


class _AbilityTypeData(_EntryData):
    kind: Literal["ability_type"]
    type: AbilityType
    character_types: tuple[CharacterType, ...] = ()
    languages: tuple[str, ...] = ()
    language_score: int = Field(default=0, ge=0)
    takes_specialization: bool = True
    text: str = ""
    summary: str = ""

    @field_validator("text", "summary")
    @classmethod
    def _trimmed(cls, value: str, info: ValidationInfo) -> str:
        return check_trimmed(value, info.field_name or "text")

    @model_validator(mode="after")
    def _languages_have_a_score(self) -> _AbilityTypeData:
        check_languages(self.languages, self.language_score)
        return self

    def build(self) -> AbilityTypeEntry:
        return AbilityTypeEntry(
            id=self.id,
            name=self.name,
            citation=Citation(book=self.book, page=self.page, verified=self.verified),
            type=self.type,
            character_types=self.character_types,
            languages=self.languages,
            language_score=self.language_score,
            takes_specialization=self.takes_specialization,
            text=self.text,
            summary=self.summary,
        )


class _CharacteristicData(_EntryData):
    kind: Literal["characteristic"]
    description: str

    @field_validator("id")
    @classmethod
    def _one_the_record_keeps(cls, value: str) -> str:
        if value not in CHARACTERISTICS:
            raise ValueError("should be one of the eight Characteristics")
        return value


class _SpellData(_EntryData):
    kind: Literal["spell"]
    technique: Technique
    form: Form
    requisites: tuple[Art, ...] = ()
    level: int = Field(ge=1)


class _EntryRefData(_Strict):
    id: str
    detail: str = ""

    def build(self) -> EntryRef:
        return EntryRef(id=self.id, detail=self.detail)


class _PickOneData(_Strict):
    key: str
    name: str
    options: tuple[_EntryRefData, ...]

    def build(self) -> PickOne:
        return PickOne(
            key=self.key,
            name=self.name,
            options=tuple(option.build() for option in self.options),
        )


class _OpenSlotData(_Strict):
    key: str
    name: str
    kind: VirtueKind
    size: VirtueSize
    category: VirtueCategory | None = None
    outside_category: VirtueCategory | None = None
    or_minors: int = 0
    about: str = ""

    def build(self) -> OpenSlot:
        return OpenSlot(
            key=self.key,
            name=self.name,
            kind=self.kind,
            size=self.size,
            category=self.category,
            outside_category=self.outside_category,
            or_minors=self.or_minors,
            about=self.about,
        )


class _RequiredFlawData(_Strict):
    key: str
    name: str
    entry: _EntryRefData
    size: VirtueSize
    substitute: bool = False

    def build(self) -> RequiredFlaw:
        return RequiredFlaw(
            key=self.key,
            name=self.name,
            entry=self.entry.build(),
            size=self.size,
            substitute=self.substitute,
        )


class _GrantsData(_Strict):
    entries: tuple[_EntryRefData, ...] = ()
    picks: tuple[_PickOneData, ...] = ()
    slots: tuple[_OpenSlotData, ...] = ()
    flaws: tuple[_RequiredFlawData, ...] = ()
    abilities: tuple[_EntryRefData, ...] = ()
    reputations: tuple[GivenReputation, ...] = ()

    @field_validator("reputations")
    @classmethod
    def _each_given_once(
        cls, value: tuple[GivenReputation, ...]
    ) -> tuple[GivenReputation, ...]:
        check_given(value)
        return value

    @model_validator(mode="after")
    def _buildable(self) -> _GrantsData:
        self.build()
        return self

    def build(self) -> Grants:
        return Grants(
            entries=tuple(entry.build() for entry in self.entries),
            picks=tuple(pick.build() for pick in self.picks),
            slots=tuple(slot.build() for slot in self.slots),
            flaws=tuple(flaw.build() for flaw in self.flaws),
            abilities=tuple(ability.build() for ability in self.abilities),
            reputations=self.reputations,
        )


def _without_reputations(value: _GrantsData) -> _GrantsData:
    if value.reputations:
        raise ValueError("only a Virtue or Flaw may give Reputations")
    return value


#: What a House or a kind of Mythic Companion gives.
_ChosenGrantsData = Annotated[_GrantsData, AfterValidator(_without_reputations)]


class _VirtueOrFlawData(_EntryData):
    kind: VirtueKind
    size: VirtueSize
    category: VirtueCategory
    status_class: StatusClass | None = None
    most_copies: int | None = 1
    most_alike: int | None = 1
    realm: SupernaturalRealm | None = None
    tainted: bool = False
    modifiers: tuple[_ModifierData, ...] = ()
    grants: _GrantsData = _GrantsData()
    facts: tuple[_FactData, ...] = ()
    requires: tuple[_RequirementData, ...] = ()
    handler: HandlerName | None = None

    @field_validator("grants")
    @classmethod
    def _no_flaw_that_counts(cls, value: _GrantsData) -> _GrantsData:
        if value.flaws:
            raise ValueError("a Flaw that comes with it and counts goes in requires")
        return value

    @field_validator("facts")
    @classmethod
    def _each_fact_once(cls, value: tuple[_FactData, ...]) -> tuple[_FactData, ...]:
        check_facts([fact.build() for fact in value])
        return value

    @model_validator(mode="after")
    def _possible_copies(self) -> _VirtueOrFlawData:
        blank = NAME_BLANK.search(self.name) is not None
        check_copies(self.most_copies, self.most_alike, blank=blank)
        return self

    @model_validator(mode="after")
    def _only_a_status_says_so(self) -> _VirtueOrFlawData:
        asks = [need.build(ANY_PAGE) for need in self.requires]
        check_status(self.category, self.status_class, asks)
        return self

    @model_validator(mode="after")
    def _of_one_realm(self) -> _VirtueOrFlawData:
        check_realm(self.realm, tainted=self.tainted)
        return self


class _PendingWarpingData(_Strict):
    points: int = Field(ge=1)
    condition: str = Field(pattern=r"\S")
    page: int = Field(ge=1)


class _HouseData(_EntryData):
    kind: Literal["house"]
    grants: _ChosenGrantsData = _GrantsData()
    warping: _PendingWarpingData | None = None


class _ScoreOfData(_Strict):
    id: str
    detail: str = ""
    score: int

    def build(self) -> ScoreOf:
        return ScoreOf(id=self.id, detail=self.detail, score=self.score)


class _KindPointsData(_Strict):
    free_virtue_points: int = 0
    flaws_owed: int = 0
    further_flaws: int = 0
    virtue_points_per_flaw_point: int = 2


class _MythicCompanionKindData(_EntryData):
    kind: Literal["mythic_companion_kind"]
    type_virtue: str
    free: _ChosenGrantsData
    required: _ChosenGrantsData = _GrantsData()
    minimums: tuple[_ScoreOfData, ...] = ()
    points: _KindPointsData | None = None
    text: str = ""
    summary: str = ""

    @model_validator(mode="after")
    def _buildable(self) -> _MythicCompanionKindData:
        self.build()
        return self

    def build(self) -> MythicCompanionKind:
        return MythicCompanionKind(
            id=self.id,
            name=self.name,
            citation=Citation(book=self.book, page=self.page, verified=self.verified),
            type_virtue=self.type_virtue,
            free=self.free.build(),
            required=self.required.build(),
            minimums=tuple(each.build() for each in self.minimums),
            points=self.points and KindPoints(**self.points.model_dump()),
            text=self.text,
            summary=self.summary,
        )


class _StageAdviceData(_Strict):
    page: int = Field(ge=1)
    recommended: tuple[_ScoreOfData, ...] = ()
    seldom_above: tuple[_ScoreOfData, ...] = ()


class _LabWorkData(_Strict):
    page: int = Field(ge=1)
    season_points: int
    vis_per_score: int


class _CreationStageData(_EntryData):
    kind: Literal["creation_stage"]
    character_types: tuple[CharacterType, ...] = ()
    buys: tuple[Purchase, ...] = ("abilities",)
    xp: int = 0
    yearly_xp: int = 0
    after_age: int = 0
    years: int = 0
    until: str | None = None
    follows: str | None = None
    lab_work: _LabWorkData | None = None
    abilities: tuple[str, ...] = ()
    ability_types: tuple[AbilityType, ...] = ABILITY_TYPES
    one_ability: bool = False
    apart_from: str | None = None
    refused_details: tuple[str, ...] = ()
    lab_ability: str | None = None
    lab_specialty: str = ""
    minimums: tuple[_ScoreOfData, ...] = ()
    advice: _StageAdviceData | None = None

    @model_validator(mode="after")
    def _buildable(self) -> _CreationStageData:
        self.build()
        return self

    def build(self) -> CreationStage:
        advice = self.advice and StageAdvice(
            citation=Citation(
                book=self.book, page=self.advice.page, verified=self.verified
            ),
            recommended=tuple(each.build() for each in self.advice.recommended),
            seldom_above=tuple(each.build() for each in self.advice.seldom_above),
        )
        lab_work = self.lab_work and LabWork(
            citation=Citation(
                book=self.book, page=self.lab_work.page, verified=self.verified
            ),
            season_points=self.lab_work.season_points,
            vis_per_score=self.lab_work.vis_per_score,
        )
        return CreationStage(
            id=self.id,
            name=self.name,
            citation=Citation(book=self.book, page=self.page, verified=self.verified),
            character_types=self.character_types,
            buys=self.buys,
            xp=self.xp,
            yearly_xp=self.yearly_xp,
            after_age=self.after_age,
            years=self.years,
            until=self.until,
            follows=self.follows,
            lab_work=lab_work,
            abilities=self.abilities,
            ability_types=self.ability_types,
            one_ability=self.one_ability,
            apart_from=self.apart_from,
            refused_details=self.refused_details,
            lab_ability=self.lab_ability,
            lab_specialty=self.lab_specialty,
            minimums=tuple(each.build() for each in self.minimums),
            advice=advice,
        )


def _check_plain_dict_keys(raw: object) -> object:
    """Reject non-plain dictionary keys before Pydantic validates values so
    rejected text never enters error locations."""
    if isinstance(raw, Mapping):
        mapping = cast(Mapping[object, object], raw)
        for key in mapping:
            check_plain_id(key, "column name")
        return mapping
    return raw


class _TableRowData(_Strict):
    at: int | None = None
    min: int | None = None
    max: int | None = None
    values: dict[str, str | int]

    @field_validator("values", mode="before")
    @classmethod
    def _plain_columns(cls, value: object) -> object:
        return _check_plain_dict_keys(value)

    @model_validator(mode="after")
    def _valid_bounds_and_values(self) -> _TableRowData:
        if self.at is not None and (self.min is not None or self.max is not None):
            raise ValueError("use 'at' alone, or 'min'/'max' for a range")
        validate_row_bounds(*self.bounds())
        validate_row_values(self.values)
        return self

    def bounds(self) -> tuple[int | None, int | None]:
        return (self.at, self.at) if self.at is not None else (self.min, self.max)


class _TableData(_EntryData):
    kind: Literal["table"]
    measures: TableMeasure
    columns: dict[str, ColumnType]
    rows: tuple[_TableRowData, ...]

    @field_validator("columns", mode="before")
    @classmethod
    def _plain_columns(cls, value: object) -> object:
        return _check_plain_dict_keys(value)

    @model_validator(mode="after")
    def _valid_table(self) -> _TableData:
        validate_table(
            self.measures,
            self.columns,
            ((row.bounds(), row.values) for row in self.rows),
        )
        return self


_AnyEntryData = Annotated[
    _VirtueOrFlawData
    | _AbilityData
    | _AbilityTypeData
    | _AllowanceData
    | _CharacteristicData
    | _CreationStageData
    | _HouseData
    | _MythicCompanionKindData
    | _SpellData
    | _TableData,
    Field(discriminator="kind"),
]


class _CatalogFileData(_Strict):
    entries: tuple[_AnyEntryData, ...]


def _problem(error: ValidationError) -> str:
    """Where the first problem is and what, without the rejected text."""
    first = error.errors()[0]
    loc, words = first["loc"], first["msg"]
    if first["type"] in ("extra_forbidden", "unexpected_keyword_argument") and loc:
        loc = loc[:-1]
    if first["type"] == "union_tag_invalid":
        words = f"kind should be one of {first.get('ctx', {}).get('expected_tags')}"
    elif first["type"] == "union_tag_not_found":
        words = "it needs a kind"
    where = ".".join(str(part) for part in loc) or "file"
    return f"{where}: {words}"


def _to_entry(
    raw: _AnyEntryData,
    source: str,
    *,
    require_verified: bool,
    allowed_books: Collection[str] | None,
) -> CatalogEntry:
    if require_verified and not raw.verified:
        raise CatalogError(
            f"{source}: entry {raw.id!r} is not verified (verified: true required)."
        )
    if allowed_books is not None and raw.book not in allowed_books:
        raise CatalogError(f"{source}: entry {raw.id!r} names an unlisted book.")
    citation = Citation(book=raw.book, page=raw.page, verified=raw.verified)
    if isinstance(
        raw,
        _AbilityData | _AbilityTypeData | _CreationStageData | _MythicCompanionKindData,
    ):
        return raw.build()
    if isinstance(raw, _AllowanceData):
        return VirtueFlawAllowance(
            id=raw.id,
            name=raw.name,
            citation=citation,
            character_type=raw.character_type,
            flaw_points=raw.flaw_points,
            minor_flaws=raw.minor_flaws,
            virtue_points_per_flaw_point=raw.virtue_points_per_flaw_point,
            virtue_points=raw.virtue_points,
            tainted_flaw_points=raw.tainted_flaw_points,
            tainted_virtue_points=raw.tainted_virtue_points,
            barred_sizes=raw.barred_sizes,
            barred_categories=raw.barred_categories,
            requires=tuple(each.build(citation) for each in raw.requires),
        )
    if isinstance(raw, _CharacteristicData):
        return CharacteristicEntry(
            id=raw.id, name=raw.name, citation=citation, description=raw.description
        )
    if isinstance(raw, _HouseData):
        return House(
            id=raw.id,
            name=raw.name,
            citation=citation,
            grants=raw.grants.build(),
            warping=raw.warping
            and PendingWarping(
                points=raw.warping.points,
                condition=raw.warping.condition,
                citation=replace(citation, page=raw.warping.page),
            ),
        )
    if isinstance(raw, _SpellData):
        return Spell(
            id=raw.id,
            name=raw.name,
            citation=citation,
            technique=raw.technique,
            form=raw.form,
            requisites=raw.requisites,
            level=raw.level,
        )
    if isinstance(raw, _TableData):
        return CitedTable(
            id=raw.id,
            name=raw.name,
            citation=citation,
            measures=raw.measures,
            columns=raw.columns,
            rows=tuple(
                TableRow(low=low, high=high, values=row.values)
                for row in raw.rows
                for low, high in (row.bounds(),)
            ),
        )
    return VirtueOrFlaw(
        id=raw.id,
        kind=raw.kind,
        name=raw.name,
        size=raw.size,
        category=raw.category,
        status_class=raw.status_class,
        citation=citation,
        most_copies=raw.most_copies,
        most_alike=raw.most_alike,
        realm=raw.realm,
        tainted=raw.tainted,
        handler=raw.handler,
        grants=raw.grants.build(),
        facts=tuple(fact.build() for fact in raw.facts),
        requires=tuple(each.build(citation) for each in raw.requires),
        modifiers=tuple(
            Modifier(
                total=mod.total,
                target=mod.target,
                detail=mod.detail,
                affects=mod.affects,
                amount=mod.amount,
                when=mod.when and mod.when.build(),
            )
            for mod in raw.modifiers
        ),
    )


def _check_virtues_and_flaws(
    entries: Iterable[tuple[str, CatalogEntry]], catalog: Catalog
) -> None:
    """Refuse a Reputation of a type no table has, and a state nothing lets a
    character be in. What each needs may be in any file, so every one is loaded."""
    offered = {
        fact.target
        for entry in catalog.entries.values()
        if isinstance(entry, VirtueOrFlaw)
        for fact in entry.facts_named("may_enter")
    }
    for rel, entry in entries:
        if not isinstance(entry, VirtueOrFlaw):
            continue
        for given in entry.grants.reputations:
            if catalog.table(given.type, measures="reputation_type") is None:
                raise CatalogError(
                    f"{rel}: entry {entry.id!r} gives a Reputation of a type "
                    f"no table has, {given.type!r}."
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
    if isinstance(version, bool) or not isinstance(version, int):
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
        raw = _PackManifestData.model_validate_json(text)
    except ValidationError as error:
        raise CatalogError(f"{label}: {_problem(error)}") from None
    return PackInfo(name=raw.name, format_version=raw.format_version)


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
class _CatalogBuild:
    """Mutable working state for one `load_catalog` or `load_pack` call,
    discarded whole if any file or check fails."""

    loaded: dict[str, CatalogEntry]
    packs: dict[str, PackInfo]
    #: `_only_one` of each entry loaded.
    taken: set[str | None]
    new_entries: list[tuple[str, CatalogEntry]]

    @classmethod
    def from_base(cls, base: Catalog | None) -> _CatalogBuild:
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
        expected_prefix: str | None,
        require_verified: bool,
        allowed_books: Collection[str] | None,
        reader: _PackReader | None = None,
    ) -> None:
        for path in files:
            rel = path.relative_to(directory).as_posix()
            label = f"{directory.name}/{rel}" if reader is not None else rel
            text = (
                reader.read_text(path, label)
                if reader is not None
                else _read_plain_text(path, label)
            )
            try:
                parsed = _CatalogFileData.model_validate_json(text)
            except ValidationError as error:
                raise CatalogError(f"{label}: {_problem(error)}") from None
            for raw in parsed.entries:
                _check_entry_prefix(raw.id, label, expected_prefix)
                if raw.id in self.loaded:
                    raise CatalogError(
                        f"{label}: duplicate catalog entry id {raw.id!r}."
                    )
                entry = _to_entry(
                    raw,
                    label,
                    require_verified=require_verified,
                    allowed_books=allowed_books,
                )
                if (second := _only_one(entry)) and second in self.taken:
                    raise CatalogError(f"{label}: {second}.")
                self.taken.add(second)
                self.loaded[raw.id] = entry
                self.new_entries.append((label, entry))

    def finish(
        self,
        base: Catalog | None,
        extra_reference_checks: Iterable[ReferenceExtractor],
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
        _check_gifts(catalog)
        return catalog


def _check_gifts(catalog: Catalog) -> None:
    """Refuse a gift or an option with a choice, which nobody could answer, and
    one from a Virtue or Flaw that gives more in turn, so that what one take
    gives has an end. It reads every entry, as a pack may add one the base only
    names."""
    for giver in catalog.entries.values():
        match giver:
            case House() | VirtueOrFlaw():
                every = (giver.grants,)
            case MythicCompanionKind():
                every = (giver.free, giver.required)
            case _:
                continue
        named = [ref for grants in every for ref in grants.entries]
        named += [flaw.entry for grants in every for flaw in grants.flaws]
        named += [
            ref for grants in every for pick in grants.picks for ref in pick.options
        ]
        for ref in named:
            given = catalog.get(ref.id)
            if not isinstance(given, VirtueOrFlaw):
                continue
            if given.grants.choices:
                raise CatalogError(
                    f"{giver.id!r} gives {ref.id!r}, which has a choice to make."
                )
            if isinstance(giver, VirtueOrFlaw) and given.grants.entries:
                raise CatalogError(
                    f"{giver.id!r} gives {ref.id!r}, which gives more in turn."
                )


def load_catalog(
    *directories: Path,
    base: Catalog | None = None,
    require_verified: bool = False,
    allowed_books: Collection[str] | None = None,
    extra_reference_checks: Iterable[ReferenceExtractor] = (),
) -> Catalog:
    """Load and validate every `.json` catalog file under `directories`
    (including subfolders), refusing duplicate or prefixed entry ids across all
    loaded files and folders. Shipped books stay unprefixed; homebrew packs
    load through `load_pack`."""
    if not directories:
        raise CatalogError("At least one catalog folder is required.")
    build = _CatalogBuild.from_base(base)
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
            expected_prefix=None,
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
    """Load and validate one or more homebrew pack folders on top of `base`
    (ADR 0049). Each pack folder holds one `pack.json` manifest naming the pack
    and its `format_version`, plus entry `.json` files whose entry ids all carry
    `<pack>:` as prefix."""
    if not directories:
        raise CatalogError("At least one pack folder is required.")
    build = _CatalogBuild.from_base(base)
    seen_prefixes: set[str] = set(build.packs) | {
        prefix
        for entry_id in build.loaded
        if (prefix := parse_catalog_id(entry_id, "entry id").prefix) is not None
    }
    for directory in directories:
        if not directory.is_dir():
            raise CatalogError(f"Pack folder {directory.name!r} does not exist.")
        root = directory.resolve()
        reader = _PackReader(limits)
        manifest_path, manifest_label = _find_root_manifest(directory, root, limits)
        manifest = _parse_pack_manifest(manifest_path, manifest_label, reader)
        if manifest.name in seen_prefixes:
            raise CatalogError(
                f"{manifest_label}: pack {manifest.name!r} is already loaded."
            )
        seen_prefixes.add(manifest.name)
        build.packs[manifest.name] = manifest
        entry_files = _scan_pack_entries(directory, root, limits)
        build.add_files(
            directory,
            entry_files,
            expected_prefix=manifest.name,
            require_verified=False,
            allowed_books=None,
            reader=reader,
        )
    return build.finish(base, extra_reference_checks)


def load_definitive_edition() -> Catalog:
    """Load the shipped Definitive Edition catalog with no supplements."""
    return load_catalog(DATA_DE, require_verified=True, allowed_books=(DE_BOOK,))
