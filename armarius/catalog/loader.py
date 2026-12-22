"""Pydantic boundary schema and loader for authored catalog data (ADR 0049).

Every file is checked whole against one strict schema before any entry enters
the `Catalog`. Shipped catalogs require `verified: true`, a non-empty `book`
and a printed `page >= 1`, and refuse duplicate entry ids across files.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from ..records import PLAIN_ID
from .models import (
    Catalog,
    CatalogEntry,
    Citation,
    EntryKind,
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


class _ModifierData(_Strict):
    total: TotalKind
    amount: int


class _EntryData(_Strict):
    id: str
    kind: EntryKind
    name: str
    size: VirtueSize
    category: VirtueCategory
    book: str
    page: int = Field(ge=1)
    verified: bool
    modifiers: tuple[_ModifierData, ...] = ()

    @field_validator("id")
    @classmethod
    def _plain_id(cls, value: str) -> str:
        if not PLAIN_ID.fullmatch(value):
            raise ValueError(f"{value!r} is not a plain id")
        return value

    @field_validator("name", "book")
    @classmethod
    def _non_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        return value


class _CatalogFileData(_Strict):
    entries: tuple[_EntryData, ...]


def _problem(error: ValidationError) -> str:
    first = error.errors()[0]
    where = ".".join(str(part) for part in first["loc"]) or "file"
    return f"{where}: {first['msg']}"


def _to_entry(raw: _EntryData, source: str, *, require_verified: bool) -> CatalogEntry:
    if require_verified and not raw.verified:
        raise CatalogError(
            f"{source}: entry {raw.id!r} is not verified (verified: true required)."
        )
    return CatalogEntry(
        id=raw.id,
        kind=raw.kind,
        name=raw.name,
        size=raw.size,
        category=raw.category,
        citation=Citation(book=raw.book, page=raw.page),
        verified=raw.verified,
        modifiers=tuple(
            Modifier(total=mod.total, amount=mod.amount) for mod in raw.modifiers
        ),
    )


def load_catalog(directory: Path, *, require_verified: bool = True) -> Catalog:
    """Load and validate every `.json` catalog file in `directory`."""
    if not directory.is_dir():
        raise CatalogError(f"Catalog folder {directory} does not exist.")
    files = sorted(directory.glob("*.json"))
    if not files:
        raise CatalogError(f"Catalog folder {directory} holds no .json files.")
    loaded: dict[str, CatalogEntry] = {}
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as error:
            raise CatalogError(f"{path.name}: could not be read ({error}).") from None
        try:
            parsed = _CatalogFileData.model_validate_json(text)
        except ValidationError as error:
            raise CatalogError(f"{path.name}: {_problem(error)}") from None
        for raw in parsed.entries:
            if raw.id in loaded:
                raise CatalogError(
                    f"{path.name}: duplicate catalog entry id {raw.id!r}."
                )
            loaded[raw.id] = _to_entry(
                raw, path.name, require_verified=require_verified
            )
    return Catalog(loaded)


def load_definitive_edition() -> Catalog:
    """Load the shipped Definitive Edition catalog with no supplements."""
    return load_catalog(DATA_DE, require_verified=True)
