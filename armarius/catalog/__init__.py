"""Authored catalog data: schema-checked entries citing book and printed page
(ADR 0049)."""

from .loader import DATA_DE, CatalogError, load_catalog, load_definitive_edition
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

__all__ = [
    "DATA_DE",
    "Catalog",
    "CatalogEntry",
    "CatalogError",
    "Citation",
    "EntryKind",
    "Modifier",
    "TotalKind",
    "VirtueCategory",
    "VirtueSize",
    "load_catalog",
    "load_definitive_edition",
]
