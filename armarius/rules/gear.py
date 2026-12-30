"""What someone's gear comes to: Load, Burden and Encumbrance (DE p. 403), and
what the suit of armor they wear adds to Soak (DE p. 394).

All of it is worked out and none saved (ADR 0003). A piece the catalog lacks,
or that is in a source out of play, stays on the sheet and counts for nothing.
"""

from __future__ import annotations

import secrets
from collections.abc import Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Final

from ..catalog import DE_BOOK, Armor, Catalog, Citation, Coverage, MayStartWith, Weapon
from ..records import Character, GearItem
from .breakdown import Breakdown, Line, entry_line
from .characteristics import characteristic_total
from .context import RuleContext
from .creation import Check, Concern
from .modifiers import collect_modifiers, facts_in_force

BURDEN_CITATION = Citation(book=DE_BOOK, page=403, verified=True)
#: The least Load that is each Burden (DE p. 403). The table ends at 10, so
#: 10 is the most.
BURDENS: Final[Mapping[int, int]] = MappingProxyType(
    {0: 0, 1: 1, 3: 2, 6: 3, 10: 4, 15: 5, 21: 6, 28: 7, 36: 8, 45: 9, 55: 10}
)


@dataclass(frozen=True, slots=True, kw_only=True)
class HeldGear:
    """One piece as it counts."""

    piece: GearItem
    label: str
    #: The Load of all it is of, wherever it is.
    load: int
    #: The weapon's or armor's catalog entry, while it is in play.
    entry: Weapon | Armor | None = None
    #: What armor gives, covering as much as this suit does.
    covers: Coverage | None = None
    #: The least Strength it needs, where theirs is below that.
    needs: int | None = None
    #: Why it counts for nothing; empty if it does count.
    uncounted: str = ""

    @property
    def several(self) -> str:
        """Its label, and how many it is of if more than one."""
        many = self.piece.quantity
        return self.label if many == 1 else f"{self.label} ({many})"


def gear_name(catalog: Catalog, piece: GearItem) -> str:
    """What a piece is called, the catalog having it or not: its own name, or
    else its entry's."""
    if piece.name or piece.entry is None:
        return piece.name
    entry = catalog.known(piece.entry)
    return piece.entry if entry is None else entry.name


def with_gear_ids(character: Character) -> Character:
    """The character with a new random id on each piece that has none."""
    if all(piece.id for piece in character.gear):
        return character
    return replace(
        character,
        gear=tuple(
            piece if piece.id else replace(piece, id=secrets.token_hex(16))
            for piece in character.gear
        ),
    )


def handed_over(
    giver: Character, piece: GearItem, quantity: int, receiver: Character
) -> tuple[Character, Character]:
    """Both of them once `quantity` of the giver's `piece` is the receiver's. It
    arrives carried and with an id of its own; what is left keeps its id and
    its place. ValueError unless the giver has the piece, saved with an id."""
    if not piece.id or piece not in giver.gear:
        raise ValueError("Only a saved piece that they have can be given.")
    left = piece.quantity - quantity
    kept = tuple(
        replace(each, quantity=left) if each.id == piece.id else each
        for each in giver.gear
        if left or each.id != piece.id
    )
    given = replace(piece, id="", quantity=quantity, place="carried")
    return (
        replace(giver, gear=kept),
        with_gear_ids(replace(receiver, gear=(*receiver.gear, given))),
    )


def held_gear(context: RuleContext) -> tuple[HeldGear, ...]:
    """Each piece they have as it counts, with why for one that doesn't. Those
    left behind are here too."""
    if not context.character.gear:
        return ()
    strength = characteristic_total(context, "strength").total
    return tuple(_held(context, piece, strength) for piece in context.character.gear)


def _held(context: RuleContext, piece: GearItem, strength: int) -> HeldGear:
    label = gear_name(context.catalog, piece)
    if piece.entry is None:
        return HeldGear(piece=piece, label=label, load=piece.load * piece.quantity)
    match entry := context.catalog.get(piece.entry):
        case Weapon(min_strength=least) if least is not None and entry.is_made_as(
            piece
        ):
            return HeldGear(
                piece=piece,
                label=label,
                load=entry.load * piece.quantity,
                entry=entry,
                needs=least if strength < least else None,
            )
        case Armor() if covers := entry.covering(piece):
            return HeldGear(
                piece=piece,
                label=label,
                load=covers.load * piece.quantity,
                entry=entry,
                covers=covers,
            )
        case None if context.catalog.known(piece.entry):
            why = "It is in a source that is out of play."
        case None:
            why = "The catalog doesn't have it."
        case _:
            why = "The catalog no longer has it in the form they have."
    return HeldGear(piece=piece, label=label, load=0, uncounted=why)


def load_total(context: RuleContext) -> Breakdown:
    """The Load of all they have but what is left behind (DE p. 403)."""
    held = [each for each in held_gear(context) if each.piece.place != "left_behind"]
    unknown = (
        each.piece.entry
        for each in held
        if each.piece.entry and not context.catalog.known(each.piece.entry)
    )
    return Breakdown(
        total_kind="load",
        lines=tuple(
            entry_line(each.entry, each.several, each.load)
            if each.entry
            else Line(
                source_id="gear",
                label=each.several,
                amount=each.load,
                citation=BURDEN_CITATION,
            )
            for each in held
            if not each.uncounted
        ),
        unknown=tuple(dict.fromkeys(unknown)),
        notes=tuple(
            f"{each.label}: {each.uncounted}" for each in held if each.uncounted
        ),
    )


def burden_total(context: RuleContext) -> Breakdown:
    """The Burden of that Load, and what they hold that changes it."""
    load = load_total(context)
    burden = max(worth for least, worth in BURDENS.items() if load.total >= least)
    changes, unknown = collect_modifiers(context, "burden")
    base = Line(
        source_id="load",
        label=f"Burden of Load {load.total}",
        amount=burden,
        citation=BURDEN_CITATION,
    )
    return Breakdown(
        total_kind="burden",
        lines=(base, *changes),
        unknown=tuple(dict.fromkeys((*load.unknown, *unknown))),
        notes=load.notes,
    )


def encumbrance_total(context: RuleContext) -> Breakdown:
    """Burden, less a Strength above 0, and never below 0 (DE p. 403)."""
    burden = burden_total(context)
    strength = characteristic_total(context, "strength", BURDEN_CITATION).total
    # Only a pack's own entry can bring Burden itself below 0.
    below = burden.total < 0
    relief = Line(
        source_id="least" if below else "strength",
        label="At least 0" if below else "Strength",
        amount=-burden.total if below else -max(0, min(strength, burden.total)),
        citation=BURDEN_CITATION,
    )
    return replace(
        burden,
        total_kind="encumbrance",
        lines=(*burden.lines, relief) if relief.amount else burden.lines,
    )


def worn_armor(context: RuleContext) -> HeldGear | None:
    """The suit of armor they wear, counted or not."""
    return next(
        (each for each in held_gear(context) if each.piece.place == "worn"), None
    )


def protection_total(context: RuleContext) -> Breakdown:
    """The Protection of the armor they wear, and what they hold that changes
    it: what armor adds to Soak (DE p. 394)."""
    worn = worn_armor(context)
    base: tuple[Line, ...] = ()
    notes: tuple[str, ...] = ()
    lacking: tuple[str, ...] = ()
    if worn and worn.uncounted:
        notes = (f"{worn.label}: {worn.uncounted}",)
        lacking = tuple(
            each
            for each in (worn.piece.entry,)
            if each and not context.catalog.known(each)
        )
    elif worn and worn.entry and worn.covers and worn.covers.protection:
        base = (entry_line(worn.entry, worn.label, worn.covers.protection),)
    changes, unknown = collect_modifiers(context, "protection")
    return Breakdown(
        total_kind="protection",
        lines=(*base, *changes),
        unknown=tuple(dict.fromkeys((*unknown, *lacking))),
        notes=notes,
    )


def check_starting_gear(context: RuleContext) -> tuple[Check, ...]:
    """What gear each Virtue or Flaw says they may start with, such as a
    Knight's arms and horse (DE p. 88). It is only advice: no points are spent
    on gear, and a character may start with whatever they might reasonably have
    acquired (DE p. 52)."""
    return tuple(
        Check(
            step=context.catalog.label(taken),
            mark="☞",
            words=fact.words,
            citation=entry.citation,
            about=(Concern(taken.copy_id, fact.words),),
        )
        for entry, taken, fact in facts_in_force(context, MayStartWith)
    )
