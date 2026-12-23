"""Authored catalog data: schema-checked entries citing book and printed page
(ADR 0049)."""

from .loader import DATA_DE, CatalogError, load_catalog, load_definitive_edition
from .models import (
    DE_BOOK,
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

__all__ = [
    "DATA_DE",
    "DE_BOOK",
    "Ability",
    "AbilityType",
    "Catalog",
    "CatalogEntry",
    "CatalogError",
    "CharacteristicEntry",
    "Citation",
    "Condition",
    "HandlerName",
    "HasState",
    "Modifier",
    "Spell",
    "TotalKind",
    "VirtueCategory",
    "VirtueKind",
    "VirtueOrFlaw",
    "VirtueSize",
    "check_target",
    "load_catalog",
    "load_definitive_edition",
]
