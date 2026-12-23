"""Pydantic boundary schema and loader for authored catalog data (ADR 0049).

Every file is checked whole against one strict schema before any entry enters
the `Catalog`. Any non-blank `book` and boolean `verified` pass the shared
pack/catalog schema; shipped catalogs additionally require `verified: true`
and listed sourcebooks via `load_definitive_edition()`. Duplicate entry ids
across all loaded files, subfolders and folders are refused.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Final, Literal, cast

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    ValidationInfo,
    field_validator,
    model_validator,
)

from .. import DATA_DIR
from ..records import CHARACTERISTICS, Art, Form, Technique, check_plain_id
from .models import (
    DE_BOOK,
    NAME_BLANK,
    Ability,
    AbilityType,
    Catalog,
    CatalogEntry,
    CharacteristicEntry,
    Citation,
    CitedTable,
    ColumnType,
    Condition,
    HandlerName,
    HasState,
    Modifier,
    ModifierAim,
    Spell,
    TableMeasure,
    TableRow,
    TotalKind,
    VirtueCategory,
    VirtueKind,
    VirtueOrFlaw,
    VirtueSize,
    check_modifier_aim,
    check_modifier_amount,
    check_target,
    validate_row_bounds,
    validate_row_values,
    validate_table,
)

DATA_DE = DATA_DIR / "de"


@dataclass(frozen=True, slots=True, kw_only=True)
class EntryReference:
    """One cross-reference declared on a catalog entry, checked after all
    files in a `load_catalog` call have been loaded."""

    #: Where on the entry the reference sits, such as `"modifiers.0.target"`.
    where: str
    target_id: str
    #: Catalog entry type the referenced entry must have.
    expected_kind: type[CatalogEntry]
    #: Optional detail that requires the referenced entry to have a `{blank}`.
    detail: str = ""


ReferenceExtractor = Callable[[CatalogEntry], Iterable[EntryReference]]


def _modifier_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if not isinstance(entry, VirtueOrFlaw):
        return ()
    return tuple(
        EntryReference(
            where=f"modifiers.{index}.target",
            target_id=mod.target,
            expected_kind=Ability,
            detail=mod.detail,
        )
        for index, mod in enumerate(entry.modifiers)
        if mod.total == "ability" and mod.target is not None
    )


#: Built-in cross-reference extractors run by `load_catalog`. New entry fields
#: that reference another catalog entry add their extractor here.
REFERENCE_CHECKS: Final[tuple[ReferenceExtractor, ...]] = (_modifier_references,)


def _check_references(
    entries: Iterable[tuple[str, CatalogEntry]],
    loaded: Mapping[str, CatalogEntry],
    checks: tuple[ReferenceExtractor, ...],
) -> None:
    for source, entry in entries:
        for check in checks:
            for ref in check(entry):
                found = loaded.get(ref.target_id)
                if not isinstance(found, ref.expected_kind):
                    raise CatalogError(
                        f"{source}: entry {entry.id!r} {ref.where} names "
                        f"unknown {ref.expected_kind.__name__} {ref.target_id!r}."
                    )
                if ref.detail and not found.has_blank:
                    raise CatalogError(
                        f"{source}: entry {entry.id!r} {ref.where} names a "
                        f"detail for {found.id!r}, which has no blank."
                    )


class CatalogError(ValueError):
    """Raised when an authored catalog file fails schema or integrity checks."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class _HasStateData(_Strict):
    kind: Literal["character_state"]
    state: str

    @field_validator("state")
    @classmethod
    def _plain_state(cls, value: str) -> str:
        return check_plain_id(value, "state")


_ConditionData = _HasStateData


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
    def _plain_id(cls, value: str) -> str:
        return check_plain_id(value, "entry id")

    @field_validator("name", "book", "description", check_fields=False)
    @classmethod
    def _non_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        return value

    @field_validator("name")
    @classmethod
    def _one_blank(cls, value: str) -> str:
        rest = NAME_BLANK.sub("", value, count=1)
        if "{" in rest or "}" in rest:
            raise ValueError("may hold one {blank} in lower-case words")
        return value


class _VirtueOrFlawData(_EntryData):
    kind: VirtueKind
    size: VirtueSize
    category: VirtueCategory
    repeatable: bool = False
    modifiers: tuple[_ModifierData, ...] = ()
    handler: HandlerName | None = None
    removes_confidence: bool = False


class _AbilityData(_EntryData):
    kind: Literal["ability"]
    type: AbilityType
    needs_experience: bool
    specialties: tuple[str, ...] = ()
    note: str = ""

    @field_validator("specialties")
    @classmethod
    def _valid_specialties(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        for item in value:
            if not item.strip() or item != item.strip():
                raise ValueError("each specialty must be non-empty and trimmed")
        if len(set(value)) != len(value):
            raise ValueError("specialties must not contain duplicates")
        return value

    @field_validator("note")
    @classmethod
    def _trimmed_note(cls, value: str) -> str:
        if value != value.strip():
            raise ValueError("must not start or end with spaces")
        return value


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
    _VirtueOrFlawData | _AbilityData | _CharacteristicData | _SpellData | _TableData,
    Field(discriminator="kind"),
]


class _CatalogFileData(_Strict):
    entries: tuple[_AnyEntryData, ...]


def _problem(error: ValidationError) -> str:
    """Where the first problem is and what, without the rejected text."""
    first = error.errors()[0]
    loc, words = first["loc"], first["msg"]
    if first["type"] == "extra_forbidden" and loc:
        loc = loc[:-1]
    if first["type"] in ("union_tag_invalid", "union_tag_not_found"):
        words = (
            "kind should be 'ability', 'characteristic', 'flaw', "
            "'spell', 'table' or 'virtue'"
        )
    where = ".".join(str(part) for part in loc) or "file"
    return f"{where}: {words}"


def _to_condition(raw: _ConditionData | None) -> Condition | None:
    if raw is None:
        return None
    return HasState(state=raw.state)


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
    if isinstance(raw, _AbilityData):
        return Ability(
            id=raw.id,
            name=raw.name,
            citation=citation,
            type=raw.type,
            needs_experience=raw.needs_experience,
            specialties=raw.specialties,
            note=raw.note,
        )
    if isinstance(raw, _CharacteristicData):
        return CharacteristicEntry(
            id=raw.id, name=raw.name, citation=citation, description=raw.description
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
        citation=citation,
        repeatable=raw.repeatable,
        handler=raw.handler,
        removes_confidence=raw.removes_confidence,
        modifiers=tuple(
            Modifier(
                total=mod.total,
                target=mod.target,
                detail=mod.detail,
                affects=mod.affects,
                amount=mod.amount,
                when=_to_condition(mod.when),
            )
            for mod in raw.modifiers
        ),
    )


def load_catalog(
    *directories: Path,
    base: Catalog | None = None,
    require_verified: bool = False,
    allowed_books: Collection[str] | None = None,
    reference_checks: Iterable[ReferenceExtractor] = REFERENCE_CHECKS,
) -> Catalog:
    """Load and validate every `.json` catalog file under `directories`
    (including subfolders), refusing duplicate entry ids across all loaded
    files and folders. A pack is loaded on top of `base`, whose entries were
    checked when it was loaded; the pack can't replace one of them."""
    if not directories:
        raise CatalogError("At least one catalog folder is required.")
    loaded: dict[str, CatalogEntry] = {} if base is None else dict(base.entries)
    new_entries: list[tuple[str, CatalogEntry]] = []
    single_measures: set[TableMeasure] = {
        entry.measures
        for entry in loaded.values()
        if isinstance(entry, CitedTable) and entry.is_only_one
    }
    for directory in directories:
        if not directory.is_dir():
            raise CatalogError(f"Catalog folder {directory.name!r} does not exist.")
        files = sorted(path for path in directory.rglob("*.json") if path.is_file())
        if not files:
            raise CatalogError(
                f"Catalog folder {directory.name!r} holds no .json files."
            )
        for path in files:
            rel = path.relative_to(directory).as_posix()
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                raise CatalogError(f"{rel}: could not be read as UTF-8.") from None
            except OSError as error:
                reason = error.strerror or type(error).__name__
                raise CatalogError(f"{rel}: could not be read ({reason}).") from None
            try:
                parsed = _CatalogFileData.model_validate_json(text)
            except ValidationError as error:
                raise CatalogError(f"{rel}: {_problem(error)}") from None
            for raw in parsed.entries:
                if raw.id in loaded:
                    raise CatalogError(f"{rel}: duplicate catalog entry id {raw.id!r}.")
                entry = _to_entry(
                    raw,
                    rel,
                    require_verified=require_verified,
                    allowed_books=allowed_books,
                )
                if isinstance(entry, CitedTable) and entry.is_only_one:
                    if entry.measures in single_measures:
                        raise CatalogError(
                            f"{rel}: measure {entry.measures!r} already has a table."
                        )
                    single_measures.add(entry.measures)
                loaded[raw.id] = entry
                new_entries.append((rel, entry))
    checks = tuple(reference_checks)
    to_check: list[tuple[str, CatalogEntry]] = (
        new_entries
        if reference_checks is REFERENCE_CHECKS or base is None
        else [*((("<base>", e)) for e in base.entries.values()), *new_entries]
    )
    _check_references(to_check, loaded, checks)
    return Catalog(loaded)


def load_definitive_edition() -> Catalog:
    """Load the shipped Definitive Edition catalog with no supplements."""
    return load_catalog(DATA_DE, require_verified=True, allowed_books=(DE_BOOK,))
