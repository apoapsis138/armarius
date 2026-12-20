from __future__ import annotations

import copy
import random
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import partial
from typing import Any, Literal

from .. import (
    at_table,
    bestiary_book,
    catalog,
    chronicle,
    host_table,
    sourcebooks,
    table_rolls,
)
from .. import entered_dice as entering
from ..arts import FORMS
from ..arts import Form as ArtForm
from ..book_packs.builder import ability_from_block
from ..commands import Act, Command, Form, Picked, Refuse, SectionOps, delete, notes
from ..form_spec import DialogField, attr, list_field
from ..markup import add_title, and_list, escape, plural
from ..models import (
    ANIMA_SAMPLES,
    EPITOME_CHARACTERISTICS,
    IN_HEARTBEAST,
    Ability,
    AnimaSample,
    Character,
    HeartbeastAnimal,
    InnerHeartbeast,
    InnerModifier,
    Saga,
    VirtueFlawInstance,
)
from ..models.character import (
    ChimeraPart,
    EpitomeCharacteristic,
    HeartbeastShape,
    chimera_parts,
    part_keys,
)
from ..models.common import is_one_of
from ..models.traits import CreatureAttack
from ..references import Fact
from ..rules import bjornaer as bj
from ..rules.casting import shape_penalty
from ..rules.characteristics import signed
from ..rules.scores import effective_ability
from ..sections import REFINEMENTS_SECTION
from ..tables import Table
from . import sheet_roll
from .character import characteristics_fields, characteristics_from
from .creature import attack_fields

_CHARACTERISTIC_LABELS = (
    ("Int", "intelligence"),
    ("Per", "perception"),
    ("Pre", "presence"),
    ("Com", "communication"),
    ("Str", "strength"),
    ("Sta", "stamina"),
    ("Dex", "dexterity"),
    ("Qui", "quickness"),
)

_CASTING = "-15, unless the spell is Quiet and Subtle"


def shown(character: Character) -> bool:
    """Whether the character's House Bjornaer page has a Heartbeast section."""
    return bj.heartbeast_level(character) > 0


def band_words(magus: Character) -> tuple[str, str] | None:
    """The state band's title and note for the shape the magus is in ("In
    Wolf Shape", "casting at −15"; no note once Quiet and Subtle Magic
    take the whole penalty back, and the Anima's affecting Form when in
    Anima inner form), or None in their own shape."""
    if not bj.in_shape(magus):
        return None
    penalty = shape_penalty(magus)
    parts: list[str] = []
    if penalty:
        parts.append(f"casting at −{-penalty}")
    if bj.in_inner(magus):
        elem = bj.anima_element_name(magus)
        form = bj.anima_form(magus)
        if elem and form:
            parts.append(f"{elem}: affected by {form}")
    return (
        f"In {bj.form_name(magus).title()} Shape",
        "  ·  ".join(parts),
    )


@dataclass(frozen=True)
class Weapon:
    name: str
    totals: list[Fact]


@dataclass(frozen=True)
class Heartbeast:
    """The words of the card and of the side pane it opens."""

    species: str
    card_line: str
    #: The inner heartbeast's card ("" without an Inner Mystery): it plays
    #: as the outer until refined (HoH:MC p. 32).
    inner_line: str
    owner: str
    facts: list[Fact]
    shape: str
    characteristics: list[Fact]
    weapons: list[Weapon]
    notes: list[Fact]
    #: The inner heartbeast card's title ("Inner Wolf", "Wolf-Bear Chimera").
    inner_title: str = ""


def _total(label: str, value: int | None) -> Fact:
    return Fact(label, "" if value is None else signed(value))


def _ability_line(ability: Ability, score: int | None = None) -> str:
    line = f"{ability.name} {ability.level if score is None else score}"
    return f"{line} ({ability.specialty})" if ability.specialty else line


def _virtue_name(instance: VirtueFlawInstance) -> str:
    return catalog.describe_virtue_flaw(
        instance, catalog.load_virtue_flaw_catalog_by_id()
    )


def _listed(words: list[str]) -> str:
    return escape(", ".join(words))


def _inner_card_line(magus: Character, mystery: str) -> str:
    inner = bj.inner_figures(magus)
    if mystery == bj.EPITOME:
        chosen = bj.epitome_chosen(magus)
        if chosen and inner is not None:
            score = signed(getattr(inner.characteristics, chosen))
            return (
                f"{bj.INNER_MYSTERIES[mystery]}  ·  {chosen.title()} {score} (+1 human)"
            )
    if (
        mystery == bj.CHIMERA
        and bj.chimera_animal(magus) is not None
        and inner is not None
    ):
        return f"{bj.INNER_MYSTERIES[mystery]}  ·  Size {signed(inner.size)}"
    if mystery == bj.ANIMA and inner is not None:
        elem = bj.anima_element_name(magus)
        form = bj.anima_form(magus)
        if elem and form:
            return (
                f"{bj.INNER_MYSTERIES[mystery]}  ·  {elem} ({form})"
                f"  ·  Size {signed(inner.size)}"
            )
    return f"{bj.INNER_MYSTERIES[mystery]}  ·  as the outer form"


def _part_label(part: ChimeraPart) -> str:
    if isinstance(part, CreatureAttack):
        return part.name
    if isinstance(part, Ability):
        return f"{part.name} {part.level}"
    return _virtue_name(part)


def _chimera_notes(magus: Character) -> list[Fact]:
    outer, inner = magus.heartbeast, magus.inner_heartbeast
    if outer is None or inner is None or inner.chimera_added is None:
        return []
    added = inner.chimera_added
    taken = ", ".join(
        c.title() for c in EPITOME_CHARACTERISTICS if c in inner.chimera_from_added
    )
    kept = ", ".join(dict.fromkeys(_part_label(p) for p in inner.kept_from_added()))
    why = bj.chimera_virtue_why(magus)
    virtue = bj.chimera_virtue(magus)
    return [
        Fact(
            "Parents",
            escape(f"{outer.species.lower()} (outer), {added.species.lower()} (added)"),
        ),
        Fact(
            f"From the {escape(added.species.lower())}",
            escape("; ".join(w for w in (taken, kept) if w)),
        ),
        Fact(
            "Temperament Virtue",
            escape(
                f"{_virtue_name(virtue)} ({why})"
                if virtue is not None
                else bj.chimera_virtue_wanted(magus)
            ),
        ),
    ]


def _owner_prefix(magus: Character) -> str:
    return magus.name.split()[0] if magus.name else "The magus"


def _species_name(animal: HeartbeastAnimal) -> str:
    return animal.species or "Animal"


def _heartbeast_view(
    magus: Character,
    figures: bj.HeartbeastFigures,
    animal: HeartbeastAnimal,
    *,
    species_title: str,
    owner: str,
    shape_heading: str,
    inner_line: str = "",
    inner_title: str = "",
    extra_notes: list[Fact] | None = None,
    abilities_of: str = "",
) -> Heartbeast:
    species = _species_name(animal)
    size = signed(figures.size)
    trait = f"{figures.personality.name} {signed(figures.personality.score)}"
    score = bj.heartbeast_level(magus)
    notes = [
        *(extra_notes or []),
        Fact(
            f"{abilities_of or species}'s Abilities",
            _listed([_ability_line(a) for a in figures.abilities]),
        ),
        Fact(
            "Yours that carry over",
            _listed(
                [
                    _ability_line(a, effective_ability(magus, a.name))
                    for a in figures.carried
                ]
            ),
        ),
        Fact(
            "Virtues, Flaws and Qualities",
            _listed(
                list(
                    dict.fromkeys(
                        _virtue_name(v)
                        for v in (*animal.virtues_flaws, *figures.extra_virtues)
                    )
                )
            ),
        ),
        Fact("Personality Trait", escape(trait)),
        Fact("Casting in this shape", _CASTING),
    ]
    return Heartbeast(
        species=species_title,
        card_line=f"Heartbeast {score}  ·  Size {size}  ·  {trait}",
        inner_line=inner_line,
        owner=owner,
        facts=[
            Fact("Heartbeast", str(score)),
            Fact("Size", size),
            _total("Soak", figures.soak),
        ],
        shape=shape_heading,
        characteristics=[
            Fact(label, signed(getattr(figures.characteristics, attribute)))
            for label, attribute in _CHARACTERISTIC_LABELS
        ],
        weapons=[
            Weapon(
                attack.name,
                [
                    _total("Init", attack.init),
                    _total("Atk", attack.attack),
                    _total("Def", attack.defense),
                    _total("Dam", attack.damage),
                ],
            )
            for attack in figures.attacks
        ],
        notes=[fact for fact in notes if fact.value],
        inner_title=inner_title,
    )


def view(magus: Character) -> Heartbeast | None:
    figures = bj.heartbeast_figures(magus)
    animal = magus.heartbeast
    if figures is None or animal is None or not shown(magus):
        return None
    species = _species_name(animal)
    mystery = bj.inner_heartbeast(magus)
    return _heartbeast_view(
        magus,
        figures,
        animal,
        species_title=species,
        owner=f"{_owner_prefix(magus)}'s heartbeast",
        shape_heading=f"Characteristics in {species.lower()} shape",
        inner_line=_inner_card_line(magus, mystery) if mystery else "",
        inner_title=bj.inner_name(magus) if mystery else "",
    )


def inner_view(magus: Character) -> Heartbeast | None:
    """The inner heartbeast's figures for the Inner card's inspector."""
    figures = bj.inner_figures(magus)
    animal = magus.heartbeast
    mystery = bj.inner_heartbeast(magus)
    if figures is None or animal is None or not mystery or not shown(magus):
        return None
    species = _species_name(animal)
    block = bj.chimera_animal(magus) if mystery == bj.CHIMERA else None
    inner = magus.inner_heartbeast
    ref_notes: list[Fact] = []
    if inner is not None and inner.refinements:
        ref_notes.append(
            Fact(
                "Refinements",
                _listed([modifier_change_text(m) for m in inner.refinements]),
            )
        )
    if block is not None and inner is not None and inner.chimera_added is not None:
        added = inner.chimera_added.species.lower()
        return _heartbeast_view(
            magus,
            figures,
            block,
            species_title=bj.chimera_name(magus),
            owner=f"{_owner_prefix(magus)}'s inner heartbeast: a chimera of "
            f"{species.lower()} and {added}",
            shape_heading="Characteristics in chimera shape",
            extra_notes=[*_chimera_notes(magus), *ref_notes],
            abilities_of=bj.chimera_name(magus),
        )
    extra: list[Fact] = []
    owner = (
        f"{_owner_prefix(magus)}'s inner heartbeast  ·  {bj.INNER_MYSTERIES[mystery]}"
    )
    if mystery == bj.EPITOME:
        if chosen := bj.epitome_chosen(magus):
            extra.append(
                Fact(
                    "Epitome",
                    f"{chosen.title()} (+{bj.EPITOME_BEAST} inner, +{bj.EPITOME_HUMAN} human)",
                )
            )
        if dropped := bj.dropped_physical_flaws(magus):
            names = _listed(list(dict.fromkeys(_virtue_name(v) for v in dropped)))
            extra.append(Fact("Physical Flaws", f"Not applied in inner form ({names})"))
    elif mystery == bj.ANIMA:
        elem = bj.anima_element_name(magus)
        form = bj.anima_form(magus)
        if elem and form:
            owner = (
                f"{_owner_prefix(magus)}'s inner heartbeast  ·  "
                f"Anima: {elem}  ·  affected by {form}"
            )
            extra.append(Fact("Anima", escape(elem)))
            extra.append(Fact("Form that affects you", escape(form)))
        if figures.constant_spells:
            extra.append(Fact("Constant spell", _listed(figures.constant_spells)))
        if figures.touch_damage:
            extra.append(Fact("Damage on touch", signed(figures.touch_damage)))
    extra += ref_notes
    return _heartbeast_view(
        magus,
        figures,
        animal,
        species_title=f"Inner {species}",
        owner=owner,
        shape_heading=f"Characteristics in inner {species.lower()} shape",
        extra_notes=extra,
    )


def _attack_entry(current: CreatureAttack | None) -> Command:
    def apply(values: dict[str, Any]) -> Picked:
        kept = current or CreatureAttack(name=values["name"])
        return Picked(replace(kept, **values))

    title = "Add weapon" if current is None else f"Edit {escape(current.name)}"
    return Form(title, lambda: attack_fields(current), apply)


def _ability_entry(current: Ability | None) -> Command:
    def fields() -> list[DialogField]:
        return [
            DialogField(
                "name", "Ability", "text", attr(current, "name", ""), required=True
            ),
            DialogField(
                "score", "Score", "int", current.level if current is not None else 1
            ),
            DialogField(
                "specialty", "Specialty", "text", attr(current, "specialty", "")
            ),
        ]

    def apply(values: dict[str, Any]) -> Picked:
        return Picked(
            ability_from_block(values["name"], values["score"], values["specialty"])
        )

    title = "Add Ability" if current is None else f"Edit {escape(current.name)}"
    return Form(title, fields, apply)


def _virtue_entry(current: VirtueFlawInstance | None) -> Command:
    def fields() -> list[DialogField]:
        known = catalog.load_virtue_flaw_catalog_by_id()
        held = current.vf_id if current is not None else None
        return [
            DialogField(
                "vf_id",
                "Virtue, Flaw or Quality",
                "select",
                current.vf_id if current is not None else None,
                options=sorted(
                    (escape(definition.name), vf_id)
                    for vf_id, definition in known.items()
                    if not definition.parameters or vf_id == held
                ),
                required=True,
                allow_blank=True,
            )
        ]

    def apply(values: dict[str, Any]) -> Picked:
        if current is not None and current.vf_id == values["vf_id"]:
            return Picked(current)
        return Picked(VirtueFlawInstance(values["vf_id"]))

    title = "Add Virtue or Flaw" if current is None else "Edit Virtue or Flaw"
    return Form(title, fields, apply)


def _copied(key: str) -> dict[str, Any]:
    book = bestiary_book.by_key(key)
    if book is None:
        return {}
    creature = bestiary_book.build(book)
    return {
        "species": book.name,
        **{
            attribute: getattr(creature.characteristics, attribute)
            for _, attribute in _CHARACTERISTIC_LABELS
        },
        "size": creature.size,
        "soak": creature.soak,
        "attacks": creature.attacks,
        "abilities": creature.abilities,
        "virtues_flaws": creature.virtues_flaws,
    }


def heartbeast_fields(saga: Saga, magus: Character) -> list[DialogField]:
    return _animal_fields(saga, magus.heartbeast or HeartbeastAnimal())


def _animal_fields(
    saga: Saga,
    animal: HeartbeastAnimal,
    groups: tuple[str, ...] = bestiary_book.GROUPS,
) -> list[DialogField]:
    return [
        DialogField(
            "from_book",
            "Start from the Bestiary",
            "select",
            None,
            options=bestiary_book.options(
                sourcebooks.content_books(saga), saga, groups
            ),
            allow_blank=True,
            placeholder="(type it in)",
            hint="Copies the creature's figures below, to change as you like.",
            fills=lambda values: _copied(values.get("from_book") or ""),
        ),
        DialogField("species", "Animal", "text", animal.species, required=True),
        *characteristics_fields(animal.characteristics),
        DialogField("size", "Size", "int", animal.size),
        DialogField("soak", "Soak", "int", animal.soak, hint="As the book prints it."),
        list_field(
            "attacks",
            "Weapons",
            list(animal.attacks),
            "Weapons",
            lambda a: a.name,
            _attack_entry,
        ),
        list_field(
            "abilities",
            "Abilities",
            list(animal.abilities),
            "Abilities",
            lambda a: escape(_ability_line(a)),
            _ability_entry,
        ),
        list_field(
            "virtues_flaws",
            "Virtues, Flaws and Qualities",
            list(animal.virtues_flaws),
            "Virtues, Flaws and Qualities",
            lambda v: escape(_virtue_name(v)),
            _virtue_entry,
        ),
    ]


def switch_shape(magus: Character, shape: HeartbeastShape | Literal[""]) -> Act:
    """Take `shape` with no roll: IN_HEARTBEAST (from the magus's own shape
    or back from the inner), or "" for the magus's own. The inner form is
    only rolled for (`take_inner`)."""

    def apply() -> None:
        magus.shape = shape

    return Act(apply, "Heartbeast")


TAKE_OUTER = "Take Heartbeast Form"
LEAVE_OUTER = "Leave Heartbeast Form"
TAKE_INNER = bj.TAKE_INNER
LEAVE_INNER = "Leave Inner Heartbeast Form"

_FROM_THE_OUTER = (
    "The inner heartbeast is taken from the outer heartbeast, by a magus "
    f"holding an Inner Mystery ({bj.MC} p. 32)."
)
_AT_A_SESSION = (
    "At a Remote seat the inner heartbeast is taken at a Session under way, "
    "with the host's dice."
)


def take_inner(
    saga: Saga, magus: Character, rng: random.Random | None = None
) -> Command:
    """From the outer heartbeast, Stamina + Heartbeast against 9 for the
    inner (HoH:MC p. 32): the host's dice, a seat's included."""
    if not bj.may_take_inner(magus):
        return Refuse(TAKE_INNER, _FROM_THE_OUTER)
    if at_table.seat() is not None and chronicle.under_way(saga) is None:
        return Refuse(TAKE_INNER, _AT_A_SESSION)
    character_id = magus.id
    total = bj.inner_total(magus)

    def build(on: Saga, source: random.Random) -> Form:
        found = entering.found(on.character(character_id))

        def back_to_the_outer() -> None:
            found.shape = IN_HEARTBEAST

        def apply(_values: dict[str, Any]) -> list[str]:
            if not bj.may_take_inner(found):
                return notes(_FROM_THE_OUTER)
            table_rolls.unless_kept(back_to_the_outer)
            return notes(bj.take_inner(found, source, on))

        return Form(
            f"{TAKE_INNER}: {escape(found.name)}",
            list,
            apply,
            live=lambda _values: escape(
                f"Stamina + Heartbeast ({total}) + a stress die against "
                f"{bj.INNER_EASE}; a round defending only."
            ),
        )

    return table_rolls.rolled(
        saga, build, rng=rng, character_id=character_id, where=magus.name
    )


def change_roll(saga: Saga, magus: Character) -> Command:
    """Stamina + Heartbeast, for when something tries to stop the change
    (DE pp. 233-234), with the Stamina of the shape the magus is in."""
    return sheet_roll.roll_form(
        saga, magus, ability=bj.ABILITY, characteristic="Stamina"
    )


def _animal_from(values: dict[str, Any]) -> HeartbeastAnimal:
    return HeartbeastAnimal(
        species=values["species"],
        characteristics=characteristics_from(values),
        size=values["size"],
        soak=values["soak"],
        attacks=list(values["attacks"]),
        abilities=list(values["abilities"]),
        virtues_flaws=list(values["virtues_flaws"]),
    )


def heartbeast_form(saga: Saga, magus: Character) -> Form:
    def apply(values: dict[str, Any]) -> None:
        magus.heartbeast = _animal_from(values)

    return Form("Heartbeast", lambda: heartbeast_fields(saga, magus), apply)


CHIMERA_TITLE = "Inner Heartbeast: Mystery of the Chimera"
#: The short citation the inspector's lines end with.
_MC = "HoH:MC"
_OUTER, _ADDED = "outer", "added"


def _parts_line(parts: list[ChimeraPart] | None) -> str:
    return escape(", ".join(dict.fromkeys(_part_label(p) for p in parts or []))) or (
        "(nothing)"
    )


def _added_line(animal: HeartbeastAnimal) -> str:
    return escape(
        f"{_species_name(animal)}  ·  Size {signed(animal.size)}"
        f"  ·  {plural(len(animal.attacks), 'weapon')}"
    )


def _added_name(animal: HeartbeastAnimal | None) -> str:
    return animal.species if animal is not None else "added creature"


def _added_entry(saga: Saga, current: HeartbeastAnimal | None) -> Command:
    """The added creature's form: a mundane beast, never a human or a
    creature of a Realm (HoH:MC p. 31)."""

    def apply(values: dict[str, Any]) -> Picked:
        return Picked(_animal_from(values))

    return Form(
        "Added creature",
        lambda: _animal_fields(
            saga, current or HeartbeastAnimal(), (bestiary_book.MUNDANE_BEASTS,)
        ),
        apply,
    )


def _still_kept(
    values: dict[str, Any], before: HeartbeastAnimal | None
) -> list[ChimeraPart]:
    """The added creature's kept parts that it still has, once changed
    from `before`: the second Claws kept stays the second."""
    now = values.get("added")
    if not now:
        return []
    kept = values.get("added_kept") or []
    wanted = set(_keys_of(kept, chimera_parts(before)) if before else part_keys(kept))
    parts = chimera_parts(now)
    return [p for p, k in zip(parts, part_keys(parts), strict=True) if k in wanted]


def _keys_of(chosen: list[ChimeraPart], parts: list[ChimeraPart]) -> list[str]:
    """The keys of the parts ticked, matched by identity so a repeated
    Virtue keeps only the copy ticked."""
    ticked = {id(p) for p in chosen}
    return [k for p, k in zip(parts, part_keys(parts), strict=True) if id(p) in ticked]


def _kept_entry(
    title: str, animal: HeartbeastAnimal | None, current: list[ChimeraPart] | None
) -> Command:
    """A tick list of a parent's attacks, Abilities, Virtues and Qualities:
    those ticked the chimera keeps (HoH:MC p. 31)."""
    if animal is None:
        return Refuse(title, "Write down the creature first.")
    parts = chimera_parts(animal)
    if not parts:
        return Refuse(
            title,
            escape(
                f"The {_species_name(animal).lower()} has no weapons, Abilities, "
                "Virtues or Qualities to keep."
            ),
        )
    kept = {id(p) for p in current or []}
    keys = [f"part{n}" for n in range(len(parts))]
    fields = [
        DialogField(key, escape(_part_label(part)), "check", id(part) in kept)
        for key, part in zip(keys, parts, strict=True)
    ]
    return Form(
        title,
        lambda: fields,
        lambda values: Picked(
            [p for key, p in zip(keys, parts, strict=True) if values.get(key)]
        ),
    )


def _from_added(values: dict[str, Any]) -> list[EpitomeCharacteristic]:
    return [c for c in EPITOME_CHARACTERISTICS if values.get(c) == _ADDED]


def _chimera_from(magus: Character, values: dict[str, Any]) -> InnerHeartbeast:
    """The Chimera record: the Characteristics set to the added creature,
    the outer's parts left unticked, and the added creature's ticked."""
    outer = chimera_parts(magus.heartbeast or HeartbeastAnimal())
    kept_outer = set(_keys_of(values.get("outer_kept") or [], outer))
    added = values.get("added")
    return replace(
        magus.inner_heartbeast or InnerHeartbeast(),
        chimera_added=added,
        chimera_from_added=_from_added(values),
        chimera_outer_dropped=[k for k in part_keys(outer) if k not in kept_outer],
        chimera_added_kept=(
            _keys_of(values.get("added_kept") or [], chimera_parts(added))
            if added
            else []
        ),
        chimera_virtue=str(values.get("virtue") or ""),
        chimera_virtue_detail=str(values.get("virtue_detail") or "").strip(),
    )


def _as_chosen(magus: Character, values: dict[str, Any]) -> Character:
    """The magus as the form's values would leave them, to read the rules
    from before saving."""
    trial = copy.copy(magus)
    trial.inner_heartbeast = _chimera_from(magus, values)
    return trial


def _minor_virtues() -> list[tuple[str, str]]:
    known = catalog.load_virtue_flaw_catalog_by_id()
    return sorted(
        (escape(d.name), vf_id)
        for vf_id, d in known.items()
        if d.side == "Virtue" and d.tier == "Minor"
    )


def chimera_fields(saga: Saga, magus: Character) -> list[DialogField]:
    """Fields for the Mystery of the Chimera (HoH:MC pp. 31-32)."""
    outer = magus.heartbeast or HeartbeastAnimal()
    inner = magus.inner_heartbeast or InnerHeartbeast()
    added = inner.chimera_added
    outer_name = _species_name(outer)

    def score(animal: HeartbeastAnimal, attribute: str) -> str:
        return escape(
            f"{_species_name(animal)} {getattr(animal.characteristics, attribute):+d}"
        )

    def options(attribute: str, values: dict[str, Any]) -> list[tuple[str, str]]:
        now = values.get("added")
        return [
            (score(outer, attribute), _OUTER),
            (score(now, attribute) if now else "Added creature", _ADDED),
        ]

    def added_kept_label(values: dict[str, Any]) -> str:
        now = values.get("added")
        return escape(f"Kept from the {_added_name(now).lower()}")

    opened = {"added": added}
    # The creature the kept parts were ticked on, to carry them over.
    ticked_on: list[HeartbeastAnimal | None] = [added]

    def refill(values: dict[str, Any]) -> dict[str, Any]:
        kept = _still_kept(values, ticked_on[0])
        ticked_on[0] = values.get("added")
        return {"added_kept": kept}

    return [
        DialogField(
            "added",
            "Added creature",
            "picker",
            added,
            display=_added_line,
            placeholder="(none yet)",
            choose=lambda current: _added_entry(saga, current),
            hint="Opens the creature's form, with Start from the Bestiary.",
            fills=refill,
        ),
        DialogField(
            "parents",
            "",
            "info",
            "Each Characteristic comes from one parent, as agreed with the storyguide.",
        ),
        *(
            DialogField(
                attribute,
                attribute.title(),
                "select",
                _ADDED if attribute in inner.chimera_from_added else _OUTER,
                options=options(attribute, opened),
                live_options=partial(options, attribute),
            )
            for attribute in EPITOME_CHARACTERISTICS
        ),
        DialogField(
            "outer_kept",
            escape(f"Kept from the {outer_name.lower()}"),
            "picker",
            inner.kept_from_outer(outer),
            display=_parts_line,
            choose=lambda current: _kept_entry(
                escape(f"Kept from the {outer_name.lower()}"), outer, current
            ),
        ),
        DialogField(
            "added_kept",
            added_kept_label(opened),
            "picker",
            inner.kept_from_added(),
            display=_parts_line,
            choose=lambda current, values: _kept_entry(
                added_kept_label(values), values.get("added"), current
            ),
            choose_with_values=True,
            live_label=added_kept_label,
        ),
        DialogField(
            "virtue",
            "Minor Virtue",
            "select",
            inner.chimera_virtue or None,
            options=_minor_virtues(),
            allow_blank=True,
            hint="The storyguide's pick (HoH:MC p. 32).",
            show_if=lambda values: bj.chimera_pick_needed(_as_chosen(magus, values)),
        ),
        DialogField(
            "virtue_detail",
            "Named",
            "text",
            inner.chimera_virtue_detail,
            live_hint=lambda values: escape(
                bj.chimera_virtue_wanted(_as_chosen(magus, values))
            ),
            show_if=lambda values: bool(
                bj.chimera_virtue_names(_as_chosen(magus, values))
            ),
        ),
    ]


def _chimera_live(magus: Character, values: dict[str, Any]) -> str:
    trial = _as_chosen(magus, values)
    outer, added = trial.heartbeast, values.get("added")
    block = bj.chimera_animal(trial)
    if outer is None or added is None or block is None:
        return escape("Write down the added creature.")
    outer_name, added_name = outer.species.lower(), added.species.lower()
    above = outer.size + 1
    size = (
        f"the {added_name}'s, larger than one above the {outer_name}'s ({above:+d})"
        if added.size > above
        else f"one above the {outer_name}'s ({outer.size:+d})"
    )
    lines = [f"[b]Size {block.size:+d}[/]: {escape(size)} ({_MC} p. 31)."]
    virtue = bj.chimera_virtue(trial)
    if virtue is not None:
        lines.append(
            f"[b]{escape(_virtue_name(virtue))}[/]: "
            f"{escape(bj.chimera_virtue_why(trial))} ({_MC} p. 32)."
        )
    else:
        lines.append(escape(bj.chimera_virtue_wanted(trial)))
    shared = [c.title() for c in _from_added(values)]
    lines.append(
        escape(
            f"{and_list(shared)} from the {added_name}, the rest from the {outer_name}."
            if shared
            else f"Every Characteristic from the {outer_name}."
        )
    )
    return "\n".join(lines)


def inner_form(saga: Saga, magus: Character) -> Form | None:
    """The inner heartbeast card's Edit: the form of the Inner Mystery the
    magus holds, None for one with nothing to write down."""
    mystery = bj.inner_heartbeast(magus)
    if mystery == bj.EPITOME:
        return epitome_form(magus)
    if mystery == bj.CHIMERA:
        return chimera_form(saga, magus)
    if mystery == bj.ANIMA:
        return anima_form(saga, magus)
    return None


def chimera_form(saga: Saga, magus: Character) -> Form:
    """The chimera's added creature and what each parent gives it (HoH:MC
    pp. 31-32)."""

    def apply(values: dict[str, Any]) -> None:
        magus.inner_heartbeast = _chimera_from(magus, values)

    return Form(
        CHIMERA_TITLE,
        lambda: chimera_fields(saga, magus),
        apply,
        validate=lambda values: (
            escape(bj.chimera_pick_refused(_as_chosen(magus, values))) or None
        ),
        live=lambda values: _chimera_live(magus, values),
        inspector="The chimera",
    )


def epitome_fields(magus: Character) -> list[DialogField]:
    """Fields for the Mystery of the Epitome (HoH:MC p. 30)."""
    inner = magus.inner_heartbeast
    chosen = inner.epitome_characteristic if inner is not None else ""
    fields: list[DialogField] = [
        DialogField(
            "characteristic",
            "Characteristic",
            "select",
            chosen or None,
            options=[(name.title(), name) for name in EPITOME_CHARACTERISTICS],
            required=True,
            allow_blank=True,
            hint="Not Intelligence. Inner form gets species +3; human form gets +1.",
        )
    ]
    if inner is None or not inner.epitome_checked:
        fields.append(
            DialogField(
                "already_entered",
                "My human score already includes the +1",
                "check",
                False,
                hint=(
                    "Tick if you already added +1 to your human score; Armarius "
                    "takes 1 back out so it isn't counted twice."
                ),
            )
        )
    return fields


def _epitome_live(magus: Character, values: dict[str, Any]) -> str:
    chosen = str(values.get("characteristic") or "")
    if not is_one_of(chosen, EPITOME_CHARACTERISTICS):
        return ""
    saved = getattr(magus.characteristics, chosen)
    already = bool(values.get("already_entered"))
    after_human = saved if already else saved + bj.EPITOME_HUMAN
    human_part = (
        f"human {signed(after_human)} (kept)"
        if already
        else f"human {signed(saved)} -> {signed(after_human)}"
    )
    animal = magus.heartbeast
    if animal is None:
        return f"{chosen.title()}: {human_part}"
    species_score = getattr(animal.characteristics, chosen)
    before_outer = bj.combine(saved, species_score)
    after_outer = bj.combine(after_human, species_score)
    inner_score = species_score + bj.EPITOME_BEAST
    outer_part = (
        f"outer {signed(after_outer)}"
        if before_outer == after_outer
        else f"outer {signed(before_outer)} -> {signed(after_outer)}"
    )
    return f"{chosen.title()}: {human_part}  ·  {outer_part}  ·  inner {signed(inner_score)}"


def epitome_form(magus: Character) -> Form:
    """Pick the Epitome's raised Characteristic (not Intelligence), asking
    once whether the human +1 was already entered by hand (HoH:MC p. 30)."""

    def apply(values: dict[str, Any]) -> None:
        chosen = str(values.get("characteristic") or "")
        if not is_one_of(chosen, EPITOME_CHARACTERISTICS):
            return
        typed_choice: EpitomeCharacteristic = chosen
        inner = magus.inner_heartbeast
        asking = inner is None or not inner.epitome_checked
        if asking and bool(values.get("already_entered")):
            saved = getattr(magus.characteristics, typed_choice)
            magus.characteristics = replace(
                magus.characteristics, **{typed_choice: saved - bj.EPITOME_HUMAN}
            )
        magus.inner_heartbeast = replace(
            inner or InnerHeartbeast(),
            epitome_characteristic=typed_choice,
            epitome_checked=True,
        )

    return Form(
        "Mystery of the Epitome",
        lambda: epitome_fields(magus),
        apply,
        live=lambda values: _epitome_live(magus, values),
    )


MYTHIC_FEAT_TITLE = "Mythic Feat"


def mythic_feat_fields(magus: Character) -> list[DialogField]:
    """Fields for an Epitome Mythic Feat (HoH:MC p. 31)."""
    chosen = bj.epitome_chosen(magus)
    samples: tuple[str, ...] = (
        bj.MYTHIC_FEAT_SAMPLES[chosen]
        if is_one_of(chosen, EPITOME_CHARACTERISTICS)
        else ()
    )
    return [
        DialogField(
            "sample",
            "Sample feat",
            "select",
            None,
            options=[(s, s) for s in samples],
            allow_blank=True,
            placeholder="(or enter your own)",
            hint=f"{bj.MC} p. 31 examples for {chosen.title()}." if chosen else "",
            fills=lambda values: (
                {"feat": str(values["sample"])} if values.get("sample") else {}
            ),
        ),
        DialogField(
            "feat",
            "Feat",
            "text",
            "",
            required=True,
            hint="Shown in the Chronicle for the table. Effects stay the storyguide's.",
        ),
    ]


def mythic_feat_form(
    saga: Saga,
    magus: Character,
    book: chronicle.HasEntries | None,
    spend: Callable[[str], str | None],
) -> Command:
    """Spend 1 Confidence on a Mythic Feat in an Epitome's inner heartbeast
    (HoH:MC p. 31)."""
    open_book = book if chronicle.under_way(saga) is not None else None
    if problem := chronicle.why_not_mythic_feat_character(open_book, magus):
        return Refuse(MYTHIC_FEAT_TITLE, escape(problem))
    assert open_book is not None
    chosen = bj.epitome_chosen(magus)
    left = chronicle.confidence_left(open_book, magus)

    def apply(values: dict[str, Any]) -> list[str]:
        feat = str(values.get("feat") or "").strip()
        problem = spend(feat)
        if problem:
            raise ValueError(problem)
        return notes(
            f"Mythic Feat ({chosen.title()}, {bj.MYTHIC_FEAT_COST} Confidence): {feat}"
        )

    return Form(
        f"{MYTHIC_FEAT_TITLE}: {escape(magus.name)}",
        lambda: mythic_feat_fields(magus),
        apply,
        live=lambda _values: (
            f"Epitome: {chosen.title()}  ·  Confidence left: {left} "
            f"(spends {bj.MYTHIC_FEAT_COST})"
        ),
    )


def mythic_feat_command(saga: Saga, magus: Character) -> Command:
    """Open the Mythic Feat form against the active Session's table (host
    Chronicle or Remote seat)."""
    session = chronicle.under_way(saga)
    if session is None:
        return Refuse(
            MYTHIC_FEAT_TITLE,
            "Begin a Session to record a Mythic Feat in the Chronicle.",
        )
    table = host_table.here(saga, session, chronicle.here())
    book = table.held()
    if isinstance(book, chronicle.SeatChronicle) and book.session_id != session.id:
        book = None
    return mythic_feat_form(
        saga, magus, book, lambda feat: table.mythic_feat(magus.id, feat)
    )


# -- Refinements & the Mystery of the Anima (HoH:MC pp. 32-33; DE p. 335) ------

_CUSTOM_ELEMENT = "custom"

_REFINEMENT_OPTIONS: list[tuple[str, str]] = [
    ("Size", "size"),
    ("A Characteristic", "characteristic"),
    ("A Quality", "quality"),
    ("A Virtue", "virtue"),
    ("A Minor Power", "minor_power"),
    ("A Major Power", "major_power"),
]

_ANIMA_MODIFIER_OPTIONS: list[tuple[str, str]] = [
    ("Size", "size"),
    ("Soak", "soak"),
    ("A Characteristic", "characteristic"),
    ("Damage on touch", "touch_damage"),
    ("Constant spell effect", "constant_spell"),
]


def _vf_param(vf_id: str) -> str:
    found = catalog.load_virtue_flaw_catalog_by_id().get(vf_id)
    return found.parameters[0] if found is not None and found.parameters else ""


def refinement_label(entry: InnerModifier) -> str:
    """The Refinement column label matching HoH:MC p. 33."""
    if entry.kind == "size":
        return bj.REFINEMENTS["size"].name
    if entry.kind == "characteristic":
        return bj.REFINEMENTS["characteristic"].name
    if entry.kind == "quality":
        return bj.REFINEMENTS["quality"].name
    if entry.kind == "virtue":
        found = catalog.load_virtue_flaw_catalog_by_id().get(entry.vf_id)
        key = "major_virtue" if found and found.tier == "Major" else "minor_virtue"
        return bj.REFINEMENTS[key].name
    key = "major_power" if entry.major else "minor_power"
    return bj.REFINEMENTS[key].name


def modifier_change_text(entry: InnerModifier) -> str:
    """Short human description of an InnerModifier ("Size +1", "Stamina +1",
    "Keen Vision", "Constant spell: Cloak of Mist")."""
    if entry.kind == "size":
        return f"Size {signed(entry.amount)}"
    if entry.kind == "soak":
        return f"Soak {signed(entry.amount)}"
    if entry.kind == "characteristic":
        return f"{entry.characteristic.title()} {signed(entry.amount)}"
    if entry.kind == "touch_damage":
        return f"Damage on touch {signed(entry.amount)}"
    if entry.kind in ("quality", "virtue"):
        param = _vf_param(entry.vf_id)
        params = {param: entry.detail} if param and entry.detail else {}
        return _virtue_name(VirtueFlawInstance(entry.vf_id, params))
    if entry.kind == "constant_spell":
        return f"Constant spell: {entry.text}"
    return entry.text


def refinements_table(magus: Character) -> Table:
    """The Refinements (n) table on the House Bjornaer chapter."""
    entries = magus.inner_heartbeast.refinements if magus.inner_heartbeast else []
    return Table(
        ["Refinement", "Change"],
        [
            [escape(refinement_label(m)), escape(modifier_change_text(m))]
            for m in entries
        ],
        markup=True,
    )


def refinement_info(magus: Character, index: int) -> tuple[str, str, str]:
    """Title, subtitle and body for the chosen Refinement in the Inspector."""
    entries = magus.inner_heartbeast.refinements if magus.inner_heartbeast else []
    if not 0 <= index < len(entries):
        return "", "", ""
    entry = entries[index]
    return (
        modifier_change_text(entry),
        refinement_label(entry),
        "Applies only in inner heartbeast form (HoH:MC p. 33).",
    )


def _catalog_options(kind: Literal["Quality", "Virtue"]) -> list[tuple[str, str]]:
    known = catalog.load_virtue_flaw_catalog_by_id()
    return sorted(
        (escape(d.name), vf_id) for vf_id, d in known.items() if d.type == kind
    )


def _refinement_form_kind(entry: InnerModifier | None) -> str:
    if entry is None:
        return "characteristic"
    if entry.kind == "power":
        return "major_power" if entry.major else "minor_power"
    return entry.kind


def refinement_fields(current: InnerModifier | None) -> list[DialogField]:
    """Fields for adding or editing a Refinement (HoH:MC p. 33)."""
    initial_kind = _refinement_form_kind(current)

    def needs_detail(values: dict[str, Any]) -> bool:
        k = values.get("kind")
        if k == "quality":
            return bool(_vf_param(str(values.get("quality_id") or "")))
        if k == "virtue":
            return bool(_vf_param(str(values.get("virtue_id") or "")))
        return False

    return [
        DialogField(
            "kind",
            "Refinement",
            "select",
            initial_kind,
            options=_REFINEMENT_OPTIONS,
        ),
        DialogField(
            "characteristic",
            "Characteristic",
            "select",
            (
                current.characteristic
                if current and current.characteristic
                else "stamina"
            ),
            options=[(c.title(), c) for c in EPITOME_CHARACTERISTICS],
            hint="Not Intelligence.",
            show_if=lambda values: values.get("kind") == "characteristic",
        ),
        DialogField(
            "amount",
            "Change",
            "int",
            current.amount
            if current and current.kind in ("size", "characteristic")
            else 1,
            show_if=lambda values: values.get("kind") in ("size", "characteristic"),
        ),
        DialogField(
            "quality_id",
            "Quality",
            "select",
            current.vf_id if current and current.kind == "quality" else None,
            options=_catalog_options("Quality"),
            allow_blank=True,
            show_if=lambda values: values.get("kind") == "quality",
        ),
        DialogField(
            "virtue_id",
            "Virtue",
            "select",
            current.vf_id if current and current.kind == "virtue" else None,
            options=_catalog_options("Virtue"),
            allow_blank=True,
            show_if=lambda values: values.get("kind") == "virtue",
        ),
        DialogField(
            "detail",
            "Named",
            "text",
            current.detail if current else "",
            show_if=needs_detail,
        ),
        DialogField(
            "text",
            "Power",
            "text",
            current.text if current and current.kind == "power" else "",
            placeholder="e.g. Speak as a man",
            show_if=lambda values: values.get("kind") in ("minor_power", "major_power"),
        ),
    ]


def _validate_refinement(values: dict[str, Any]) -> str | None:
    kind = str(values.get("kind") or "")
    if kind in ("size", "characteristic") and values.get("amount") != 1:
        return "Each Size or Characteristic Refinement adds +1 (HoH:MC p. 33)."
    if kind == "characteristic" and not is_one_of(
        str(values.get("characteristic") or ""), EPITOME_CHARACTERISTICS
    ):
        return "Choose a Characteristic (not Intelligence)."
    if kind == "quality" and not values.get("quality_id"):
        return "Choose a Quality."
    if kind == "virtue" and not values.get("virtue_id"):
        return "Choose a Virtue."
    if (
        kind in ("minor_power", "major_power")
        and not str(values.get("text") or "").strip()
    ):
        return "Describe the Power."
    return None


def _refinement_from(values: dict[str, Any]) -> InnerModifier:
    kind = str(values.get("kind") or "")
    if kind == "size":
        return InnerModifier("size", amount=int(values["amount"]))
    if kind == "characteristic":
        chosen = str(values.get("characteristic") or "")
        assert is_one_of(chosen, EPITOME_CHARACTERISTICS)
        return InnerModifier(
            "characteristic", characteristic=chosen, amount=int(values["amount"])
        )
    if kind == "quality":
        return InnerModifier(
            "quality",
            vf_id=str(values["quality_id"]),
            detail=str(values.get("detail") or "").strip(),
        )
    if kind == "virtue":
        return InnerModifier(
            "virtue",
            vf_id=str(values["virtue_id"]),
            detail=str(values.get("detail") or "").strip(),
        )
    return InnerModifier(
        "power",
        text=str(values.get("text") or "").strip(),
        major=(kind == "major_power"),
    )


def refinement_form(magus: Character, index: int | None = None) -> Form:
    """Add or edit one Refinement on `magus`'s inner heartbeast."""
    entries = magus.inner_heartbeast.refinements if magus.inner_heartbeast else []
    current = (
        entries[index] if index is not None and 0 <= index < len(entries) else None
    )

    def apply(values: dict[str, Any]) -> None:
        inner = magus.inner_heartbeast or InnerHeartbeast()
        updated = list(inner.refinements)
        entry = _refinement_from(values)
        if index is not None and 0 <= index < len(updated):
            updated[index] = entry
        else:
            updated.append(entry)
        magus.inner_heartbeast = replace(inner, refinements=updated)

    return Form(
        add_title("Refinement") if current is None else "Edit Refinement",
        lambda: refinement_fields(current),
        apply,
        save_label="Add" if current is None else "Save",
        validate=_validate_refinement,
    )


def refinements_ops(magus: Character) -> SectionOps:
    """Add, Edit and Delete for the inner heartbeast's Refinements section."""

    def remove(index: int) -> Command:
        inner = magus.inner_heartbeast
        if inner is None or not 0 <= index < len(inner.refinements):
            return Refuse("Delete Refinement", "Choose a Refinement first.")
        return delete(
            inner.refinements, index, modifier_change_text(inner.refinements[index])
        )

    return SectionOps(
        add=lambda: refinement_form(magus),
        edit=lambda index: refinement_form(magus, index),
        remove=remove,
        rows=lambda: [
            modifier_change_text(m)
            for m in (
                magus.inner_heartbeast.refinements if magus.inner_heartbeast else []
            )
        ],
        section=REFINEMENTS_SECTION,
    )


def _spell_options() -> list[tuple[str, str]]:
    return sorted(
        {(escape(s.name), s.name) for s in catalog.load_spell_catalog()},
        key=lambda pair: pair[0],
    )


def _anima_modifier_entry(current: InnerModifier | None) -> Command:
    """Add or edit one modifier on a homebrew Anima element, limited to the
    sample kinds (HoH:MC p. 32)."""

    def fields() -> list[DialogField]:
        kind = current.kind if current is not None else "characteristic"
        return [
            DialogField(
                "kind",
                "Modifier",
                "select",
                kind,
                options=_ANIMA_MODIFIER_OPTIONS,
            ),
            DialogField(
                "characteristic",
                "Characteristic",
                "select",
                (
                    current.characteristic
                    if current and current.characteristic
                    else "stamina"
                ),
                options=[(c.title(), c) for c in EPITOME_CHARACTERISTICS],
                hint="Not Intelligence.",
                show_if=lambda values: values.get("kind") == "characteristic",
            ),
            DialogField(
                "amount",
                "Change",
                "int",
                current.amount if current is not None else 1,
                show_if=lambda values: (
                    values.get("kind")
                    in ("size", "soak", "characteristic", "touch_damage")
                ),
            ),
            DialogField(
                "spell",
                "Spell",
                "select",
                current.text if current and current.kind == "constant_spell" else None,
                options=_spell_options(),
                allow_blank=True,
                show_if=lambda values: values.get("kind") == "constant_spell",
            ),
        ]

    def validate(values: dict[str, Any]) -> str | None:
        kind = str(values.get("kind") or "")
        if kind in (
            "size",
            "soak",
            "characteristic",
            "touch_damage",
        ) and not values.get("amount"):
            return "Enter a non-zero change."
        if kind == "constant_spell" and not values.get("spell"):
            return "Choose a spell."
        return None

    def apply(values: dict[str, Any]) -> Picked:
        kind = str(values.get("kind") or "")
        if kind == "size":
            return Picked(InnerModifier("size", amount=int(values["amount"])))
        if kind == "soak":
            return Picked(InnerModifier("soak", amount=int(values["amount"])))
        if kind == "touch_damage":
            return Picked(InnerModifier("touch_damage", amount=int(values["amount"])))
        if kind == "characteristic":
            chosen = str(values.get("characteristic") or "")
            assert is_one_of(chosen, EPITOME_CHARACTERISTICS)
            return Picked(
                InnerModifier(
                    "characteristic",
                    characteristic=chosen,
                    amount=int(values["amount"]),
                )
            )
        return Picked(InnerModifier("constant_spell", text=str(values["spell"])))

    return Form(
        "Add modifier" if current is None else "Edit modifier",
        fields,
        apply,
        validate=validate,
    )


def anima_fields(magus: Character) -> list[DialogField]:
    """Fields for the Mystery of the Anima (HoH:MC p. 32; DE p. 335)."""
    inner = magus.inner_heartbeast or InnerHeartbeast()
    raw = inner.anima_element.strip()
    is_sample = raw in ANIMA_SAMPLES
    initial_element = raw if is_sample else (_CUSTOM_ELEMENT if raw else "stone")
    initial_base: AnimaSample = (
        inner.anima_base if is_one_of(inner.anima_base, ANIMA_SAMPLES) else "air"
    )
    base_spec = bj.ANIMA_ELEMENT_SPECS[initial_base]
    initial_form = inner.anima_form or base_spec.form
    initial_mods = (
        list(inner.anima_modifiers)
        if not is_sample and raw
        else list(base_spec.modifiers)
    )

    def sample_summary(values: dict[str, Any]) -> str:
        el = str(values.get("element") or "")
        spec = bj.anima_sample_spec(el)
        return spec.summary if spec is not None else ""

    def fill_from_base(values: dict[str, Any]) -> dict[str, Any]:
        spec = bj.anima_sample_spec(str(values.get("base") or ""))
        if spec is None:
            return {}
        return {"form": spec.form, "modifiers": list(spec.modifiers)}

    return [
        DialogField(
            "element",
            "Element",
            "select",
            initial_element,
            options=[
                ("Stone", "stone"),
                ("Fire", "fire"),
                ("Air", "air"),
                ("Water", "water"),
                ("Your own element...", _CUSTOM_ELEMENT),
            ],
        ),
        DialogField(
            "gives",
            "Gives",
            "info",
            sample_summary({"element": initial_element}),
            live_info=sample_summary,
            show_if=lambda values: str(values.get("element") or "") in ANIMA_SAMPLES,
        ),
        DialogField(
            "name",
            "Name",
            "text",
            "" if is_sample else raw,
            placeholder="e.g. Smoke, Shadow",
            show_if=lambda values: values.get("element") == _CUSTOM_ELEMENT,
        ),
        DialogField(
            "base",
            "Starts from",
            "select",
            initial_base,
            options=[
                ("Stone", "stone"),
                ("Fire", "fire"),
                ("Air", "air"),
                ("Water", "water"),
            ],
            fills=fill_from_base,
            show_if=lambda values: values.get("element") == _CUSTOM_ELEMENT,
        ),
        DialogField(
            "form",
            "Form that affects you",
            "select",
            initial_form,
            options=[(f, f) for f in FORMS],
            show_if=lambda values: values.get("element") == _CUSTOM_ELEMENT,
        ),
        replace(
            list_field(
                "modifiers",
                "Modifiers",
                initial_mods,
                "Modifiers",
                lambda m: escape(modifier_change_text(m)),
                _anima_modifier_entry,
            ),
            show_if=lambda values: values.get("element") == _CUSTOM_ELEMENT,
        ),
    ]


def _validate_anima(values: dict[str, Any]) -> str | None:
    if values.get("element") == _CUSTOM_ELEMENT:
        name = str(values.get("name") or "").strip()
        if not name:
            return "Name the element."
        if name.lower() in ANIMA_SAMPLES:
            return "Choose that sample element from the list above."
    return None


def anima_form(saga: Saga, magus: Character) -> Form:
    """Pick a sample or homebrew element for the Mystery of the Anima
    (HoH:MC p. 32; DE p. 335)."""
    _ = saga

    def apply(values: dict[str, Any]) -> None:
        inner = magus.inner_heartbeast or InnerHeartbeast()
        el = str(values.get("element") or "")
        if is_one_of(el, ANIMA_SAMPLES):
            spec = bj.ANIMA_ELEMENT_SPECS[el]
            magus.inner_heartbeast = replace(
                inner,
                anima_element=el,
                anima_base=el,
                anima_form=spec.form,
                anima_modifiers=[],
            )
            return
        name = str(values.get("name") or "").strip()
        raw_base = str(values.get("base") or "")
        base: AnimaSample = raw_base if is_one_of(raw_base, ANIMA_SAMPLES) else "air"
        raw_form = str(values.get("form") or "")
        form: ArtForm = (
            raw_form
            if is_one_of(raw_form, FORMS)
            else bj.ANIMA_ELEMENT_SPECS[base].form
        )
        mods = list(values.get("modifiers") or [])
        magus.inner_heartbeast = replace(
            inner,
            anima_element=name,
            anima_base=base,
            anima_form=form,
            anima_modifiers=mods,
        )

    return Form(
        "Mystery of the Anima",
        lambda: anima_fields(magus),
        apply,
        validate=_validate_anima,
    )
