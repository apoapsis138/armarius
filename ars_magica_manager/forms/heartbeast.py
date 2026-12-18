from __future__ import annotations

import random
from dataclasses import dataclass, replace
from typing import Any, Literal

from .. import (
    at_table,
    bestiary_book,
    catalog,
    chronicle,
    sourcebooks,
    table_rolls,
)
from .. import entered_dice as entering
from ..book_packs.builder import ability_from_block
from ..commands import Act, Command, Form, Picked, Refuse, notes
from ..form_spec import DialogField, attr, list_field
from ..markup import escape
from ..models import (
    IN_HEARTBEAST,
    Ability,
    Character,
    HeartbeastAnimal,
    Saga,
    VirtueFlawInstance,
)
from ..models.character import HeartbeastShape
from ..models.traits import CreatureAttack
from ..references import Fact
from ..rules import bjornaer as bj
from ..rules.casting import shape_penalty
from ..rules.characteristics import signed
from ..rules.scores import effective_ability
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
    take the whole penalty back), or None in their own shape."""
    if not bj.in_shape(magus):
        return None
    penalty = shape_penalty(magus)
    return (
        f"In {bj.form_name(magus).title()} Shape",
        f"casting at −{-penalty}" if penalty else "",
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


def view(magus: Character) -> Heartbeast | None:
    figures = bj.heartbeast_figures(magus)
    animal = magus.heartbeast
    if figures is None or animal is None or not shown(magus):
        return None
    species = animal.species or "Animal"
    size = signed(figures.size)
    trait = f"{figures.personality.name} {signed(figures.personality.score)}"
    score = bj.heartbeast_level(magus)
    notes = [
        Fact(
            f"{species}'s Abilities",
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
            _listed(list(dict.fromkeys(_virtue_name(v) for v in animal.virtues_flaws))),
        ),
        Fact("Personality Trait", escape(trait)),
        Fact("Casting in this shape", _CASTING),
    ]
    return Heartbeast(
        species=species,
        card_line=f"Heartbeast {score}  ·  Size {size}  ·  {trait}",
        inner_line=(
            f"{bj.INNER_MYSTERIES[mystery]}  ·  as the outer form"
            if (mystery := bj.inner_heartbeast(magus))
            else ""
        ),
        owner=f"{magus.name.split()[0] if magus.name else 'The magus'}'s heartbeast",
        facts=[
            Fact("Heartbeast", str(score)),
            Fact("Size", size),
            _total("Soak", figures.soak),
        ],
        shape=f"Characteristics in {species.lower()} shape",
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
    animal = magus.heartbeast or HeartbeastAnimal()
    return [
        DialogField(
            "from_book",
            "Start from the Bestiary",
            "select",
            None,
            options=bestiary_book.options(sourcebooks.content_books(saga), saga),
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


def heartbeast_form(saga: Saga, magus: Character) -> Form:
    def apply(values: dict[str, Any]) -> None:
        magus.heartbeast = HeartbeastAnimal(
            species=values["species"],
            characteristics=characteristics_from(values),
            size=values["size"],
            soak=values["soak"],
            attacks=list(values["attacks"]),
            abilities=list(values["abilities"]),
            virtues_flaws=list(values["virtues_flaws"]),
        )

    return Form("Heartbeast", lambda: heartbeast_fields(saga, magus), apply)
