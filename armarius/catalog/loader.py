"""Pydantic boundary schema and loader for authored catalog data (ADR 0049).

Every file is checked whole against one strict schema before any entry enters
the `Catalog`. Shipped catalogs require a known `book`, printed `page >= 1`
and `verified: true`, and refuse duplicate entry ids across all loaded folders.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from ..records import CharacterState, check_plain_id
from .models import (
    Book,
    Catalog,
    CatalogEntry,
    Citation,
    Condition,
    EntryKind,
    HasState,
    Modifier,
    TotalKind,
    VirtueCategory,
    VirtueSize,
)

DATA_DE = Path(__file__).resolve().parent.parent.parent / "data" / "de"


class CatalogError(ValueError):
    """Raised when an authored catalog file fails schema or integrity checks."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class _HasStateData(_Strict):
    kind: Literal["character_state"]
    state: CharacterState


_ConditionData = _HasStateData


class _ModifierData(_Strict):
    total: TotalKind
    amount: int
    when: _ConditionData | None = None


class _EntryData(_Strict):
    id: str
    kind: EntryKind
    name: str
    size: VirtueSize
    category: VirtueCategory
    book: Book
    page: int = Field(ge=1)
    verified: Literal[True]
    repeatable: bool = False
    modifiers: tuple[_ModifierData, ...] = ()

    @field_validator("id")
    @classmethod
    def _plain_id(cls, value: str) -> str:
        return check_plain_id(value, "entry id")

    @field_validator("name")
    @classmethod
    def _non_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        return value


class _CatalogFileData(_Strict):
    entries: tuple[_EntryData, ...]


def _problem(error: ValidationError) -> str:
    first = error.errors()[0]
    loc = first["loc"]
    if first["type"] == "extra_forbidden" and loc:
        loc = loc[:-1]
    where = ".".join(str(part) for part in loc) or "file"
    return f"{where}: {first['msg']}"


def _to_condition(raw: _ConditionData | None) -> Condition | None:
    if raw is None:
        return None
    return HasState(state=raw.state)


def _to_entry(raw: _EntryData) -> CatalogEntry:
    return CatalogEntry(
        id=raw.id,
        kind=raw.kind,
        name=raw.name,
        size=raw.size,
        category=raw.category,
        citation=Citation(book=raw.book, page=raw.page),
        verified=raw.verified,
        repeatable=raw.repeatable,
        modifiers=tuple(
            Modifier(
                total=mod.total,
                amount=mod.amount,
                when=_to_condition(mod.when),
            )
            for mod in raw.modifiers
        ),
    )


def load_catalog(*directories: Path) -> Catalog:
    """Load and validate every `.json` catalog file across `directories`,
    refusing duplicate entry ids across all loaded files and folders."""
    if not directories:
        raise CatalogError("At least one catalog folder is required.")
    loaded: dict[str, CatalogEntry] = {}
    for directory in directories:
        if not directory.is_dir():
            raise CatalogError(f"Catalog folder {directory.name!r} does not exist.")
        files = sorted(directory.glob("*.json"))
        if not files:
            raise CatalogError(
                f"Catalog folder {directory.name!r} holds no .json files."
            )
        for path in files:
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                raise CatalogError(
                    f"{path.name}: could not be read as UTF-8."
                ) from None
            except OSError as error:
                reason = error.strerror or type(error).__name__
                raise CatalogError(
                    f"{path.name}: could not be read ({reason})."
                ) from None
            try:
                parsed = _CatalogFileData.model_validate_json(text)
            except ValidationError as error:
                raise CatalogError(f"{path.name}: {_problem(error)}") from None
            for raw in parsed.entries:
                if raw.id in loaded:
                    raise CatalogError(
                        f"{path.name}: duplicate catalog entry id {raw.id!r}."
                    )
                loaded[raw.id] = _to_entry(raw)
    return Catalog(loaded)


def load_definitive_edition() -> Catalog:
    """Load the shipped Definitive Edition catalog with no supplements."""
    return load_catalog(DATA_DE)
