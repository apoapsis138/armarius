"""Authored catalog data: schema-checked entries citing book and printed page
(ADR 0049)."""

from .loader import DATA_DE, CatalogError, load_catalog, load_definitive_edition
from .models import (
    DE_BOOK,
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

__all__ = [
    "DATA_DE",
    "DE_BOOK",
    "Catalog",
    "CatalogEntry",
    "CatalogError",
    "Citation",
    "Condition",
    "EntryKind",
    "HasState",
    "Modifier",
    "TotalKind",
    "VirtueCategory",
    "VirtueSize",
    "load_catalog",
    "load_definitive_edition",
]
