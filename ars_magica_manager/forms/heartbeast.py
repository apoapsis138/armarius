from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from .. import bestiary_book, catalog, sourcebooks
from ..book_packs.builder import ability_from_block
from ..commands import Command, Form, Picked
from ..form_spec import DialogField, ListEditor, attr
from ..markup import escape
from ..models import (
    Ability,
    Character,
    HeartbeastAnimal,
    Saga,
    VirtueFlawInstance,
)
from ..models.traits import CreatureAttack
from ..references import Fact
from ..rules import bjornaer as bj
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


@dataclass(frozen=True)
class Weapon:
    name: str
    totals: list[Fact]


@dataclass(frozen=True)
class Heartbeast:
    """The words of the card and of the side pane it opens."""

    species: str
    card_line: str
    owner: str
    facts: list[Fact]
    shape: str
    characteristics: list[Fact]
    weapons: list[Weapon]
    notes: list[Fact]


def _signed(value: int) -> str:
    return f"+{value}" if value > 0 else str(value)


def _total(label: str, value: int | None) -> Fact:
    return Fact(label, "" if value is None else _signed(value))


def _ability_line(ability: Ability) -> str:
    line = f"{ability.name} {ability.level}"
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
    size = _signed(figures.size)
    trait = f"{figures.personality.name} {_signed(figures.personality.score)}"
    score = bj.heartbeast_level(magus)
    notes = [
        Fact(
            f"{species}'s Abilities",
            _listed([_ability_line(a) for a in figures.abilities]),
        ),
        Fact(
            "Yours that carry over",
            _listed([_ability_line(a) for a in figures.carried]),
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
        owner=f"{magus.name.split()[0] if magus.name else 'The magus'}'s heartbeast",
        facts=[
            Fact("Heartbeast", str(score)),
            Fact("Size", size),
            _total("Soak", figures.soak),
        ],
        shape=f"Characteristics in {species.lower()} shape",
        characteristics=[
            Fact(label, _signed(getattr(figures.characteristics, attribute)))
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
        return [
            DialogField(
                "vf_id",
                "Virtue, Flaw or Quality",
                "select",
                current.vf_id if current is not None else None,
                options=sorted(
                    (escape(definition.name), vf_id)
                    for vf_id, definition in known.items()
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


def _list_field(
    key: str,
    label: str,
    value: list[Any],
    row: Callable[[Any], str],
    entry: Callable[[Any], Command],
) -> DialogField:
    return DialogField(key, label, "picker", value, items=ListEditor(row, entry, label))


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
            options=bestiary_book.options(sourcebooks.saga_books(saga)),
            allow_blank=True,
            placeholder="(type it in)",
            hint="Copies the creature's figures below, to change as you like.",
            fills=lambda values: _copied(values.get("from_book") or ""),
        ),
        DialogField("species", "Animal", "text", animal.species, required=True),
        *characteristics_fields(animal.characteristics),
        DialogField("size", "Size", "int", animal.size),
        DialogField("soak", "Soak", "int", animal.soak, hint="As the book prints it."),
        _list_field(
            "attacks", "Weapons", list(animal.attacks), lambda a: a.name, _attack_entry
        ),
        _list_field(
            "abilities",
            "Abilities",
            list(animal.abilities),
            lambda a: escape(_ability_line(a)),
            _ability_entry,
        ),
        _list_field(
            "virtues_flaws",
            "Virtues, Flaws and Qualities",
            list(animal.virtues_flaws),
            lambda v: escape(_virtue_name(v)),
            _virtue_entry,
        ),
    ]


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
