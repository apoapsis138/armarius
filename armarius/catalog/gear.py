"""Weapons, shields and armor (DE pp. 399-402)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from ..records import GearItem, check_catalog_id, check_int
from .shapes import (
    Authored,
    CatalogEntry,
    check_counts,
    check_summary,
    check_texts,
    naming,
)
from .vocabulary import CostClass, WeaponType

#: The furthest any figure of a weapon or of armor may be from 0, and the
#: longest Range in paces. The book has no limit; these keep a mistyped number
#: from being used.
MOST_GEAR_FIGURE: Final = 100
MOST_RANGE: Final = 1000


def _check_figures(shape: object, *names: str, least: int = -MOST_GEAR_FIGURE) -> None:
    """Require each field named to be from `least` to the most a figure may
    be, or None where it may be."""
    for name in names:
        if (value := getattr(shape, name)) is not None:
            with naming(name):
                if check_int(value, name, minimum=least) > MOST_GEAR_FIGURE:
                    raise ValueError(f"{name} must be at most {MOST_GEAR_FIGURE}")


def _check_no_blank(entry: CatalogEntry) -> None:
    with naming("name"):
        if entry.has_blank:
            raise ValueError("a piece of gear has no blank in its name")


@dataclass(frozen=True, slots=True, kw_only=True)
class Weapon(CatalogEntry):
    """A weapon or a shield, or a way to fight without one (DE pp. 400-402)."""

    type: WeaponType
    #: The Ability it is used with.
    ability: str
    initiative: int
    #: None for a way to fight that can't hurt anyone, as Dodge is.
    attack: int | None = None
    defense: int
    damage: int | None = None
    #: None for a way to fight unarmed, which anyone is strong enough for.
    min_strength: int | None = None
    load: int
    #: None for a way to fight unarmed, which can't be bought or carried.
    cost: CostClass | None = None
    #: Its range increment in paces.
    range: int | None = None
    #: The book's whole description, word for word, as Markdown.
    text: str = ""
    #: A short version of a long `text` to show first.
    summary: str = ""

    def __post_init__(self) -> None:
        CatalogEntry.__post_init__(self)
        _check_no_blank(self)
        with naming("ability"):
            check_catalog_id(self.ability, "ability")
        _check_figures(
            self, "initiative", "attack", "defense", "damage", "min_strength"
        )
        _check_figures(self, "load", least=0)
        self._check_range()
        self._check_unarmed()
        check_texts(self, "text", "summary")
        check_summary(self.text, self.summary)

    def _check_range(self) -> None:
        check_counts(self, "range", least=1)
        with naming("range"):
            if self.type == "missile" and self.range is None:
                raise ValueError("a missile weapon needs one")
            if self.type != "missile" and self.range is not None:
                raise ValueError("only a missile weapon has one")
            if self.range is not None and self.range > MOST_RANGE:
                raise ValueError(f"range must be at most {MOST_RANGE}")

    def _check_unarmed(self) -> None:
        with naming("cost" if self.cost is None else "min_strength"):
            if (self.cost is None) != (self.min_strength is None):
                raise ValueError(
                    "cost and min_strength go together: leave out both for a way "
                    "to fight unarmed"
                )
        if not self.is_unarmed:
            for name in ("attack", "damage"):
                with naming(name):
                    if getattr(self, name) is None:
                        raise ValueError("only a way to fight unarmed may leave it out")
            return
        with naming("type"):
            if self.type != "melee":
                raise ValueError("a way to fight unarmed is melee")
        with naming("load"):
            if self.load:
                raise ValueError("a way to fight unarmed has a load of 0")
        with naming("attack" if self.attack is None else "damage"):
            if (self.attack is None) != (self.damage is None):
                raise ValueError("attack and damage go together")

    @property
    def is_unarmed(self) -> bool:
        """Whether it is a way to fight rather than a thing someone may have."""
        return self.cost is None

    def is_made_as(self, piece: GearItem) -> bool:
        """Whether someone may have it in the form `piece` is of."""
        return not self.is_unarmed and piece.coverage is None


@dataclass(frozen=True, slots=True, kw_only=True)
class Coverage(Authored):
    """What armor gives and weighs when it covers so much of the body."""

    #: Added to Soak.
    protection: int
    #: Added to Burden.
    load: int

    def __post_init__(self) -> None:
        _check_figures(self, "protection", "load", least=0)


@dataclass(frozen=True, slots=True, kw_only=True)
class Armor(CatalogEntry):
    """Armor of one material (DE pp. 399-400)."""

    #: Each is None if the material isn't worn so.
    partial: Coverage | None = None
    full: Coverage | None = None
    cost: CostClass
    #: The book's whole description, word for word, as Markdown.
    text: str = ""
    #: A short version of a long `text` to show first.
    summary: str = ""

    def __post_init__(self) -> None:
        CatalogEntry.__post_init__(self)
        _check_no_blank(self)
        if self.partial is None and self.full is None:
            raise ValueError("armor needs partial, full or both")
        check_texts(self, "text", "summary")
        check_summary(self.text, self.summary)

    def covering(self, piece: GearItem) -> Coverage | None:
        """What it gives and weighs in the form `piece` is of; None if it isn't
        made so."""
        return {"partial": self.partial, "full": self.full, None: None}[piece.coverage]

    def is_made_as(self, piece: GearItem) -> bool:
        """Whether someone may have it in the form `piece` is of."""
        return self.covering(piece) is not None
