from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, replace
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
from ..book_packs.builder import ability_from_block
from ..commands import Act, Command, Form, Picked, Refuse, notes
from ..form_spec import DialogField, attr, list_field
from ..markup import escape
from ..models import (
    EPITOME_CHARACTERISTICS,
    IN_HEARTBEAST,
    Ability,
    Character,
    HeartbeastAnimal,
    InnerHeartbeast,
    Saga,
    VirtueFlawInstance,
)
from ..models.character import EpitomeCharacteristic, HeartbeastShape
from ..models.common import is_one_of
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


def _inner_card_line(magus: Character, mystery: str) -> str:
    if mystery == bj.EPITOME:
        chosen = bj.epitome_chosen(magus)
        inner = bj.inner_figures(magus)
        if chosen and inner is not None:
            score = signed(getattr(inner.characteristics, chosen))
            return (
                f"{bj.INNER_MYSTERIES[mystery]}  ·  {chosen.title()} {score} (+1 human)"
            )
    return f"{bj.INNER_MYSTERIES[mystery]}  ·  as the outer form"


def _heartbeast_view(
    magus: Character,
    figures: bj.HeartbeastFigures,
    animal: HeartbeastAnimal,
    *,
    species_title: str,
    owner: str,
    shape_heading: str,
    inner_line: str = "",
    extra_notes: list[Fact] | None = None,
) -> Heartbeast:
    species = animal.species or "Animal"
    size = signed(figures.size)
    trait = f"{figures.personality.name} {signed(figures.personality.score)}"
    score = bj.heartbeast_level(magus)
    notes = [
        *(extra_notes or []),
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
    )


def view(magus: Character) -> Heartbeast | None:
    figures = bj.heartbeast_figures(magus)
    animal = magus.heartbeast
    if figures is None or animal is None or not shown(magus):
        return None
    species = animal.species or "Animal"
    first = magus.name.split()[0] if magus.name else "The magus"
    mystery = bj.inner_heartbeast(magus)
    return _heartbeast_view(
        magus,
        figures,
        animal,
        species_title=species,
        owner=f"{first}'s heartbeast",
        shape_heading=f"Characteristics in {species.lower()} shape",
        inner_line=_inner_card_line(magus, mystery) if mystery else "",
    )


def inner_view(magus: Character) -> Heartbeast | None:
    """The inner heartbeast's figures for the Inner card's inspector."""
    figures = bj.inner_figures(magus)
    animal = magus.heartbeast
    mystery = bj.inner_heartbeast(magus)
    if figures is None or animal is None or not mystery or not shown(magus):
        return None
    species = animal.species or "Animal"
    first = magus.name.split()[0] if magus.name else "The magus"
    extra: list[Fact] = []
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
    return _heartbeast_view(
        magus,
        figures,
        animal,
        species_title=f"Inner {species}",
        owner=f"{first}'s inner heartbeast  ·  {bj.INNER_MYSTERIES[mystery]}",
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
    if not bj.has(magus, bj.EPITOME):
        return Refuse(
            MYTHIC_FEAT_TITLE,
            f"{escape(magus.name)} does not hold the Mystery of the Epitome.",
        )
    chosen = bj.epitome_chosen(magus)
    if not chosen:
        return Refuse(
            MYTHIC_FEAT_TITLE,
            f"Choose {escape(magus.name)}'s Epitome Characteristic first.",
        )
    if not bj.in_inner(magus):
        return Refuse(
            MYTHIC_FEAT_TITLE,
            f"{escape(magus.name)} must be in inner heartbeast form for a Mythic Feat.",
        )
    if book is None or chronicle.under_way(saga) is None:
        return Refuse(
            MYTHIC_FEAT_TITLE,
            "Begin a Session to record a Mythic Feat in the Chronicle.",
        )
    left = chronicle.confidence_left(book, magus)
    if left < bj.MYTHIC_FEAT_COST:
        return Refuse(
            MYTHIC_FEAT_TITLE,
            f"{escape(magus.name)} has {left} Confidence left.",
        )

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
