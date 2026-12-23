"""Pydantic boundary schema and loader for authored catalog data (ADR 0049).

Every file is checked whole against one strict schema before any entry enters
the `Catalog`. Any non-blank `book` and boolean `verified` pass the shared
pack/catalog schema; shipped catalogs additionally require `verified: true`
and listed sourcebooks via `load_definitive_edition()`. Duplicate entry ids
across all loaded files, subfolders and folders are refused.
"""

from __future__ import annotations

from collections.abc import Collection
from pathlib import Path
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    ValidationInfo,
    field_validator,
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
    Condition,
    HandlerName,
    HasState,
    Modifier,
    Spell,
    TotalKind,
    VirtueCategory,
    VirtueKind,
    VirtueOrFlaw,
    VirtueSize,
    check_target,
)

DATA_DE = DATA_DIR / "de"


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
    amount: int
    when: _ConditionData | None = None

    @field_validator("target")
    @classmethod
    def _known_target(cls, value: str | None, info: ValidationInfo) -> str | None:
        # A refused total isn't in `data`, and is reported by itself.
        if "total" in info.data:
            check_target(info.data["total"], value)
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


_AnyEntryData = Annotated[
    _VirtueOrFlawData | _AbilityData | _CharacteristicData | _SpellData,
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
            "kind should be 'ability', 'characteristic', 'flaw', 'spell' or 'virtue'"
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
) -> Catalog:
    """Load and validate every `.json` catalog file under `directories`
    (including subfolders), refusing duplicate entry ids across all loaded
    files and folders. A pack is loaded on top of `base`, whose entries were
    checked when it was loaded; the pack can't replace one of them."""
    if not directories:
        raise CatalogError("At least one catalog folder is required.")
    loaded: dict[str, CatalogEntry] = {} if base is None else dict(base.entries)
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
                loaded[raw.id] = _to_entry(
                    raw,
                    rel,
                    require_verified=require_verified,
                    allowed_books=allowed_books,
                )
    return Catalog(loaded)


def load_definitive_edition() -> Catalog:
    """Load the shipped Definitive Edition catalog with no supplements."""
    return load_catalog(DATA_DE, require_verified=True, allowed_books=(DE_BOOK,))
