"""Deleting the saga's top-level records -- a covenant, character,
laboratory or Familiar -- and what happens to what they own or are linked to.

Nothing that can stand on its own is deleted with its owner: books become
unassigned, a covenant's characters and laboratories become unassigned, a
laboratory loses its owner. What only makes sense attached to the record goes
with it: a magus's Familiar, a magus's or companion's covenant-side extras on
the Inhabitants tab, a laboratory's sanctum extras on the Possessions tab.
An enchanted device held by a deleted character or laboratory passes to that
record's covenant, or (with none) is deleted with it, as are those a deleted
covenant holds; a deleted maker is kept on their devices as a typed name.
A magus's invented spells that anything else still uses (another character
knows one, or a Lab Text or Casting Tablet holds one) are kept as the saga's
own spells. A Familiar deleted on its own takes the bond with it: its
magus loses the True Friend Virtue and Loyal (Partner) Trait the bond gave
them, and their planned seasons of binding or empowering it.

Each `*_consequences` function says what deleting would do, for the
confirmation prompt; each `delete_*` does it. Nothing here saves."""

from __future__ import annotations

from . import catalog, record_links
from . import familiars as fam
from .models import (
    Character,
    Covenant,
    Familiar,
    Laboratory,
    Saga,
    SeasonPlan,
    Spell,
    VirtueFlawInstance,
)
from .rules import familiar_seasons as fs
from .rules import lab_items, library
from .rules.covenfolk import AUTO_KINDS
from .rules.enchantment import held_by


def _count(count: int, noun: str, plural: str | None = None) -> str:
    """ "1 book", "3 books"; `plural` for an irregular one."""
    return f"{count} {noun if count == 1 else plural or noun + 's'}"


def _becomes(count: int) -> str:
    return "becomes" if count == 1 else "become"


def _unassign_books(saga: Saga, kind: str, owner_id: str) -> None:
    for book in library.books_owned_by(saga, kind, owner_id):
        book.owner_kind = None
        book.owner_id = None


def _devices_line(
    saga: Saga, kind: str, holder_id: str, covenant_id: str | None, who: str
) -> list[str]:
    """What happens to the devices `kind` `holder_id` holds, for the
    confirmation: they pass to the covenant, or are named and deleted."""
    devices = held_by(saga, kind, holder_id)
    if not devices:
        return []
    n = len(devices)
    covenant = saga.covenant(covenant_id)
    what = f"{_count(n, 'enchanted device')} {who}"
    if covenant is not None:
        passes = "passes" if n == 1 else "pass"
        return [f"{what} {passes} to {covenant.name}."]
    names = ", ".join(d.name for d in devices)
    return [f"{what} {'is' if n == 1 else 'are'} deleted with it: {names}."]


def _rehome_devices(
    saga: Saga, kind: str, holder_id: str, covenant_id: str | None
) -> None:
    """Give the devices `kind` `holder_id` holds to the covenant, or (with
    none) delete them."""
    held = held_by(saga, kind, holder_id)
    if saga.covenant(covenant_id) is None:
        saga.enchanted_devices = [d for d in saga.enchanted_devices if d not in held]
        for device in held:
            lab_items.forget_device(saga, device.id)
        return
    for device in held:
        device.holder_kind = "covenant"
        device.holder_id = covenant_id


def _forget_maker(saga: Saga, character: Character) -> None:
    """Keep a deleted maker on their devices as a typed name."""
    for device in saga.enchanted_devices:
        if device.maker_id == character.id:
            device.maker_id = None
            device.maker_name = character.name


# ------------------------------------------------------------------ character


def spells_still_used(saga: Saga, character: Character) -> list[Spell]:
    """The character's invented spells that something other than the character
    uses: another character knows it, or any Lab Text or Casting Tablet (even
    one of the character's own, which outlives them) holds it."""
    invented = {id(s): s for s in character.invented_spells}
    used: dict[int, Spell] = {}
    for other in saga.characters:
        if other is character:
            continue
        for known in other.spells_known:
            spell = next(
                (s for s in character.invented_spells if s.id == known.spell_id), None
            )
            if spell is not None:
                used[id(spell)] = spell
    for book in saga.books:
        spell = library.book_spell(saga, book)
        if spell is not None and id(spell) in invented:
            used[id(spell)] = spell
    return [s for s in character.invented_spells if id(s) in used]


def character_consequences(saga: Saga, character: Character) -> list[str]:
    lines: list[str] = []
    familiar = saga.familiar_of(character.id)
    if familiar is not None:
        lines.append(f"Their Familiar, {familiar.name}, is deleted too.")
    labs = [lab for lab in saga.laboratories if lab.owner_id == character.id]
    for lab in labs:
        lines.append(f"{lab.name} no longer has an owner.")
    books = library.books_owned_by(saga, "character", character.id)
    if books:
        n = len(books)
        lines.append(f"{_count(n, 'book')} they own {_becomes(n)} unassigned.")
    lines += _devices_line(
        saga, "character", character.id, character.covenant_id, "they hold"
    )
    kept = spells_still_used(saga, character)
    if kept:
        n = len(kept)
        moves = "moves" if n == 1 else "move"
        lines.append(
            f"{_count(n, 'invented spell')} still in use {moves} to the saga's "
            "own spells."
        )
    return lines


def delete_character(saga: Saga, character: Character) -> list[record_links.Change]:
    bonded = [f for f in saga.familiars if f.character_id == character.id]
    saga.familiars = [f for f in saga.familiars if f.character_id != character.id]
    for lab in saga.laboratories:
        if lab.owner_id == character.id:
            lab.owner_id = None
    _unassign_books(saga, "character", character.id)
    for covenant in saga.covenants:
        # A magus's or companion's record only holds covenant-side extras for
        # their sheet; a grog's copied name and year born stand on their own.
        covenant.inhabitants = [
            r
            for r in covenant.inhabitants
            if not (r.character_id == character.id and r.kind in AUTO_KINDS)
        ]
        for record in covenant.inhabitants:
            if record.character_id == character.id:
                record.character_id = None
    saga.spells.extend(spells_still_used(saga, character))
    _rehome_devices(saga, "character", character.id, character.covenant_id)
    _forget_maker(saga, character)
    saga.characters = [c for c in saga.characters if c is not character]
    return record_links.forget(
        saga, record_links.CHARACTERS, character
    ) + record_links.forget(saga, record_links.FAMILIARS, *bonded)


# ------------------------------------------------------------------- familiar

LOYAL_PARTNER = "Loyal (Partner)"


def _bond_virtues(magus: Character) -> list[VirtueFlawInstance]:
    """The magus's Virtues the familiar bond grants (True Friend), one of
    each: what binding added."""
    granted = _bond_virtue_names()
    found: dict[str, VirtueFlawInstance] = {}
    for vf in magus.virtues_flaws:
        if vf.vf_id in granted:
            found.setdefault(vf.vf_id, vf)
    return list(found.values())


def _bond_virtue_names() -> dict[str, str]:
    return {
        entry.id: entry.name
        for entry in catalog.load_virtue_flaw_catalog()
        if "familiar_bond" in entry.granted_by
    }


def _familiar_plans(saga: Saga, magus: Character) -> list[SeasonPlan]:
    """The magus's planned seasons of binding or empowering their familiar."""
    return [
        p
        for p in saga.season_plans
        if p.character_id == magus.id and p.activity in fs.ACTIVITIES
    ]


def familiar_consequences(saga: Saga, familiar: Familiar) -> list[str]:
    magus = fam.magus_of(saga, familiar)
    if magus is None:
        return []
    names = _bond_virtue_names()
    lost = [names[vf.vf_id] for vf in _bond_virtues(magus)]
    if any(t.name == LOYAL_PARTNER for t in magus.personality_traits):
        lost.append(f"the {LOYAL_PARTNER} Trait")
    lines = [f"The bond with {magus.name} is broken."]
    if lost:
        lines.append(f"{magus.name} loses {' and '.join(lost)}.")
    plans = _familiar_plans(saga, magus)
    if plans:
        n = len(plans)
        lines.append(
            f"{_count(n, 'planned season')} of binding or empowering it "
            f"{'is' if n == 1 else 'are'} deleted."
        )
    return lines


def delete_familiar(saga: Saga, familiar: Familiar) -> list[record_links.Change]:
    magus = fam.magus_of(saga, familiar)
    if magus is not None:
        bond = _bond_virtues(magus)
        magus.virtues_flaws = [
            vf for vf in magus.virtues_flaws if not any(vf is b for b in bond)
        ]
        loyal = next(
            (t for t in magus.personality_traits if t.name == LOYAL_PARTNER), None
        )
        if loyal is not None:
            magus.personality_traits.remove(loyal)
        plans = _familiar_plans(saga, magus)
        saga.season_plans = [p for p in saga.season_plans if p not in plans]
    saga.familiars = [f for f in saga.familiars if f is not familiar]
    return record_links.forget(saga, record_links.FAMILIARS, familiar)


# ----------------------------------------------------------------- laboratory


def laboratory_consequences(saga: Saga, lab: Laboratory) -> list[str]:
    lines: list[str] = []
    owner = saga.character(lab.owner_id)
    if owner is not None:
        lines.append(f"{owner.name} no longer has a laboratory.")
    books = library.books_owned_by(saga, "laboratory", lab.id)
    if books:
        n = len(books)
        lines.append(f"{_count(n, 'book')} kept there {_becomes(n)} unassigned.")
    lines += _devices_line(saga, "laboratory", lab.id, lab.covenant_id, "kept there")
    return lines


def delete_laboratory(saga: Saga, lab: Laboratory) -> list[record_links.Change]:
    for character in saga.characters:
        if character.assigned_lab_id == lab.id:
            character.assigned_lab_id = None
    _unassign_books(saga, "laboratory", lab.id)
    _rehome_devices(saga, "laboratory", lab.id, lab.covenant_id)
    extras = [p for c in saga.covenants for p in c.possessions if p.lab_id == lab.id]
    for covenant in saga.covenants:
        covenant.possessions = [
            p for p in covenant.possessions if not any(p is e for e in extras)
        ]
    saga.laboratories = [x for x in saga.laboratories if x is not lab]
    return record_links.forget(
        saga, record_links.LABORATORIES, lab
    ) + record_links.forget(saga, record_links.POSSESSIONS, *extras)


# ------------------------------------------------------------------- covenant


def covenant_consequences(saga: Saga, covenant: Covenant) -> list[str]:
    lines: list[str] = []
    characters = [c for c in saga.characters if c.covenant_id == covenant.id]
    labs = [lab for lab in saga.laboratories if lab.covenant_id == covenant.id]
    books = library.books_owned_by(saga, "covenant", covenant.id)
    for count, noun, plural in (
        (len(characters), "character", None),
        (len(labs), "laboratory", "laboratories"),
    ):
        if count:
            lines.append(f"{_count(count, noun, plural)} {_becomes(count)} unassigned.")
    if books:
        n = len(books)
        lines.append(f"{_count(n, 'book')} it owns {_becomes(n)} unassigned.")
    lines.append(
        "Its Inhabitants, Possessions and Economics entries are deleted with it."
    )
    lines += _devices_line(saga, "covenant", covenant.id, None, "it holds")
    return lines


def delete_covenant(saga: Saga, covenant: Covenant) -> list[record_links.Change]:
    for character in saga.characters:
        if character.covenant_id == covenant.id:
            character.covenant_id = None
        # A guest there is a guest no more.
        if character.stay is not None and character.stay.host_id == covenant.id:
            character.stay = None
    for lab in saga.laboratories:
        if lab.covenant_id == covenant.id:
            lab.covenant_id = None
    _unassign_books(saga, "covenant", covenant.id)
    _rehome_devices(saga, "covenant", covenant.id, None)
    saga.covenants = [c for c in saga.covenants if c is not covenant]
    return record_links.forget(
        saga, record_links.COVENANTS, covenant
    ) + record_links.forget(saga, record_links.POSSESSIONS, *covenant.possessions)
